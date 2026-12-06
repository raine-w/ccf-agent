from __future__ import annotations

import json
from pathlib import Path

from .config import Config, ResearchError
from .db import Store
from .ingest import file_id, read_document
from .llm import LLM, SYSTEM
from .obsidian import Vault
from .zotero import Zotero
from .domain import TEMPLATES, AREAS
from .db import uid

READ_QUESTION = "请形成论文阅读卡：研究问题、方法、关键结果及其证据、局限、与本项目的关系、下一步可检验问题。"


class ResearchAgent:
    def __init__(self, root: Path):
        self.config = Config(root)
        self.store = Store(self.config.root)

    @property
    def vault(self) -> Vault:
        return Vault(self.config.vault)

    def create_project(self, name: str, question: str, collection_key: str = "", **extra) -> dict:
        project = self.store.create_project(name, question, collection_key, **extra)
        # The database remains authoritative even when the selected vault is temporarily offline.
        try:
            self.refresh_vault(project["id"])
        except (ResearchError, OSError) as exc:
            project["warning"] = f"项目已创建，笔记尚未写入。{exc}"
        return project

    def refresh_vault(self, project_id: str) -> dict:
        project = self.store.project(project_id)
        path = self.vault.project(project, self.store.papers(project_id))
        return {"path": str(path), "uri": self.vault.uri(path)}

    def update_project(self, project_id: str, name: str, question: str, collection_key: str = "", **extra) -> dict:
        project = self.store.update_project(project_id, name, question, collection_key, **extra)
        try:
            self.refresh_vault(project_id)
        except (ResearchError, OSError) as exc:
            project["warning"] = f"设置已保存，笔记导出失败：{exc}"
        return project

    def sync(self, project_id: str, *, all_library: bool = False) -> dict:
        result = Zotero(self.config.data["zotero"]).sync(self.store, self.store.project(project_id),
                                                        all_library=all_library)
        try:
            result["note"] = self.refresh_vault(project_id)
        except (ResearchError, OSError) as exc:
            result["warnings"].append(f"文献已导入，仓库导出失败：{exc}")
        return result

    def import_file(self, project_id: str, path: str, title: str = "") -> dict:
        self.store.project(project_id)
        target = Path(path).expanduser().resolve()
        chunks = read_document(target)
        if not chunks:
            raise ResearchError("文档为空，未导入。")
        paper_id = file_id(target)
        metadata = {"title": title.strip() or target.stem, "source": "file", "source_uri": target.as_uri(),
                    "local_path": str(target),
                    "pdf_status": "PDF 已按页提取" if target.suffix.lower() == ".pdf" else "已导入文本，无 PDF 页码",
                    "authors": [], "doi": "", "date": ""}
        self.store.upsert_paper(project_id, paper_id, metadata, chunks)
        return {"id": paper_id, "chunks": len(chunks), **self.refresh_vault(project_id)}

    def context(self, project_id: str, *, question: str = "", paper_id: str | None = None,
                template: str = "reading", source_ids: list[str] | None = None) -> dict:
        project = self.store.project(project_id)
        if paper_id and not any(p["id"] == paper_id for p in self.store.papers(project_id)):
            raise ResearchError("这篇论文不属于当前项目。")
        self.store.replace_notes(project_id, self.vault.read_notes(project))
        # Reading a selected paper follows its document order. Questions retrieve matching passages.
        evidence, coverage = self.store.evidence(project_id, question, paper_id,
                                               limit=100 if not question else 16,
                                               budget=self.config.data["llm"]["context_chars"])
        if source_ids:
            if not paper_id or not isinstance(source_ids, list) or len(source_ids) > 30 or not all(isinstance(s, str) for s in source_ids):
                raise ResearchError("手动材料需来自所选论文，最多选择 30 个片段。")
            passages = self.store.passages(project_id, paper_id)
            chosen = [c for c in passages if c["id"] in source_ids]
            if len(chosen) != len(set(source_ids)):
                raise ResearchError("材料片段已变化或不属于当前论文，请刷新重选。")
            evidence, used = [], 0
            title = self.store.paper(project_id, paper_id)["title"]
            for chunk in chosen:
                remaining = self.config.data["llm"]["context_chars"] - used
                if remaining <= 0:
                    break
                evidence.append(dict(chunk, citation=f"E{len(evidence) + 1}", title=title,
                                     text=chunk["text"][:remaining], truncated=len(chunk["text"]) > remaining))
                used += len(evidence[-1]["text"])
            coverage = {"available_chunks": len(passages), "selected_chunks": len(evidence), "characters": used,
                        "partial": len(evidence) < len(passages) or any(e["truncated"] for e in evidence),
                        "retrieval": "manual-selection", "paper_count": 1}
        if not evidence:
            raise ResearchError("项目中没有匹配的证据。请导入原文、换用原文中的关键词，或选择论文阅读。")
        if template not in TEMPLATES:
            raise ResearchError("未知的科研阅读模板。")
        task = question.strip() or TEMPLATES[template]["instruction"]
        packet = {"project": {"name": project["name"], "research_question": project["question"]},
                  "question": task, "coverage": coverage, "evidence": evidence}
        packet["project"].update(area=AREAS[project["area"]], phase=project["phase"], target_venue=project["venue"])
        packet["project"]["user_recorded_tasks"] = [{"title": t["title"], "status": t["status"]}
                                                   for t in self.store.tasks(project_id)[:10]]
        prompt = "请依据下面的数据包完成阅读任务。若为摘要或部分选段，开头说明证据范围。\n" + json.dumps(packet, ensure_ascii=False)
        return {"prompt": prompt, "evidence": evidence, "coverage": coverage, "question": task,
                "system": SYSTEM}

    def run(self, project_id: str, *, question: str = "", paper_id: str | None = None,
            context_only: bool = False, template: str = "reading", source_ids: list[str] | None = None) -> dict:
        if len(question) > 10000:
            raise ResearchError("问题过长，请控制在 10000 字符以内。")
        context = self.context(project_id, question=question, paper_id=paper_id, template=template, source_ids=source_ids)
        if context_only:
            answer = "## 阅读指令\n\n" + SYSTEM + "\n\n## 项目材料包\n\n```json\n" + context["prompt"] + "\n```"
            model = "context-export; no-model-called"
        else:
            answer = LLM(self.config.data["llm"]).complete(context["prompt"], {e["citation"] for e in context["evidence"]})
            scope = "部分选段" if context["coverage"]["partial"] else "本地已索引材料"
            answer = f"> 证据范围：{scope}，{context['coverage']['selected_chunks']} 个片段；不保证覆盖完整论文。\n\n" + answer
            model = self.config.data["llm"]["model"]
        record_question = question.strip() or TEMPLATES[template]["label"] + " · " + (
            self.store.paper(project_id, paper_id)["title"] if paper_id else "项目阅读")
        run = self.store.add_run(project_id, paper_id, record_question, answer, context["evidence"], model)
        run["coverage"] = context["coverage"]
        try:
            run.update(self.export_run(project_id, run["id"]))
        except (ResearchError, OSError) as exc:
            run["warning"] = f"阅读记录已保存在本地数据库，笔记导出失败，可稍后重试：{exc}"
        return run

    def project_view(self, project_id: str) -> dict:
        project = self.store.project(project_id)
        return {"project": project, "papers": self.store.papers(project_id), "runs": self.store.runs(project_id),
                "tasks": self.store.tasks(project_id), "experiments": self.store.experiments(project_id),
                "notes": self.vault.list_notes(project)}

    def save_note(self, project_id: str, content: str, path: str = "", revision: str = "") -> dict:
        project = self.store.project(project_id)
        path = path or f"Notes/{uid()}.md"
        return self.vault.save_document(project, path, content, revision)

    def document_file(self, project_id: str, paper_id: str) -> Path:
        paper = self.store.paper(project_id, paper_id)
        path = Path(paper.get("local_path", ""))
        if not paper.get("local_path") or path.suffix.lower() != ".pdf" or not path.is_file():
            raise ResearchError("该条目暂无可预览的本地 PDF，可使用文本选段或在 Zotero 中打开。")
        if path.stat().st_size > 100 * 1024 * 1024:
            raise ResearchError("PDF 超过预览大小限制。")
        return path

    def export_research(self, project_id: str) -> dict:
        project = self.store.project(project_id)
        lines = [f"# {project['name']} · 科研记录快照", "", f"研究问题：{project['question']}", "",
                 "## 文献对比", ""]
        for paper in self.store.papers(project_id):
            lines.extend([f"### {paper['title']}", f"阅读状态：{paper['reading_status']}", ""])
            for name, label in (("method", "方法"), ("datasets", "数据集"), ("baselines", "基线"),
                                ("metrics", "指标"), ("ablation", "消融"), ("claim", "待核对结论"), ("limitations", "局限")):
                if paper["profile"].get(name):
                    lines.extend([f"{label}：{paper['profile'][name]}", ""])
            support = paper["profile"].get("support")
            if support:
                lines.extend(["来源快照（未自动核验结论）：", "", *["> " + line for line in support["text"].splitlines()], "", support["link"], ""])
        lines.extend(["## 实验复现", ""])
        for experiment in self.store.experiments(project_id):
            lines.extend([f"### {experiment['title']}", "", *[f"- {key}: {value}" for key, value in experiment.items()
                          if key not in {"id", "created", "updated"} and value], ""])
        path = self.vault.path(self.vault.folder(project) + f"/Exports/research-{uid()}.md")
        self.vault.fresh_note(str(path.relative_to(self.vault.root)), "\n".join(lines))
        return {"path": str(path), "uri": self.vault.uri(path)}

    def export_run(self, project_id: str, run_id: str) -> dict:
        matches = [r for r in self.store.runs(project_id) if r["id"] == run_id]
        if not matches:
            raise ResearchError("未找到该项目的阅读记录。")
        self.refresh_vault(project_id)
        path = self.vault.export_run(self.store.project(project_id), matches[0])
        self.store.note_saved(run_id, str(path))
        return {"note_path": str(path), "uri": self.vault.uri(path)}

    def doctor(self) -> dict:
        import importlib.util
        result = {"pdf_available": importlib.util.find_spec("pypdf") is not None,
                  "vault": str(self.config.vault), "vault_exists": self.config.vault.is_dir(),
                  "model_configured": bool(self.config.data["llm"]["model"])}
        try:
            result["zotero_collections"] = len(Zotero(self.config.data["zotero"]).collections())
            result["zotero"] = "connected"
        except ResearchError as exc:
            result["zotero"] = str(exc)
        return result
