from __future__ import annotations

import hashlib
import json
from pathlib import Path
from urllib.parse import quote

from .config import ResearchError, atomic_text
from .ingest import split_text


def one_line(text: str) -> str:
    return " ".join(str(text).split()).replace("[", "（").replace("]", "）").replace("|", "／")


def paper_name(paper_id: str) -> str:
    return hashlib.sha256(paper_id.encode()).hexdigest()[:16]


class Vault:
    def __init__(self, root: Path):
        self.root = Path(root).resolve()

    def path(self, relative: str) -> Path:
        result = (self.root / relative).resolve()
        if not result.is_relative_to(self.root):
            raise ResearchError("笔记路径超出所选仓库。")
        return result

    @staticmethod
    def folder(project: dict) -> str:
        return f"ccf-agent/Projects/{project['id']}"

    def fresh_note(self, relative: str, content: str) -> Path:
        path = self.path(relative)
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with path.open("x", encoding="utf-8", newline="\n") as file:
                file.write(content)
        except FileExistsError:
            pass  # Existing notes are owned by the user and never overwritten.
        return path

    def project(self, project: dict, papers: list[dict]) -> Path:
        folder = self.folder(project)
        self.fresh_note(folder + "/Project.md", "---\n" +
                        f"project_id: {json.dumps(project['id'])}\ntype: research-project\n---\n\n" +
                        f"# {one_line(project['name'])}\n\n## 研究问题\n\n{project['question']}\n\n" +
                        "## 文献\n\n[[Library.generated]]\n\n## 项目进展\n\n- [ ] 明确纳入标准\n- [ ] 阅读关键文献\n- [ ] 形成可检验假设\n\n## 我的思考\n\n")
        rows = ["<!-- ccf-agent:generated -->", f"# {one_line(project['name'])} · 文献索引", "",
                "此文件由助手更新。个人思考请写在 Project.md 或论文笔记中。", ""]
        for paper in papers:
            stem = paper_name(paper["id"])
            title = one_line(paper["title"])
            self.fresh_note(f"{folder}/Papers/{stem}.md", "---\n" +
                            f"paper_id: {json.dumps(paper['id'])}\ntype: paper-note\n---\n\n" +
                            f"# {title}\n\n[[../Project|所属项目]]\n\n" +
                            f"来源：{paper.get('source_uri', '')}\n\n## 我的阅读笔记\n\n" +
                            "## 方法与证据\n\n## 局限与疑问\n\n## 与项目的关系\n\n")
            rows.append(f"- [[Papers/{stem}|{title}]] — {paper.get('pdf_status', '本地文档')}")
        path = self.path(folder + "/Library.generated.md")
        if path.exists() and not path.read_text(encoding="utf-8").startswith("<!-- ccf-agent:generated -->"):
            raise ResearchError("文献索引文件已被替换，已保留原文件。请重命名后重试。")
        atomic_text(path, "\n".join(rows) + "\n")
        return self.path(folder + "/Project.md")

    def export_run(self, project: dict, run: dict) -> Path:
        folder = self.folder(project)
        front = {"type": "agent-reading", "project_id": project["id"], "run_id": run["id"],
                 "created": run["created"], "model": run["model"], "review_status": "needs-human-review"}
        lines = ["---", *[f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in front.items()], "---", "",
                 f"# {one_line(run['question'])}", "", "[[../Project|所属项目]]", "",
                 "> AI 阅读草稿，需回原文核对。编号有效不代表每个结论已被语义核验。", "",
                 run["answer"], "", "## 本次证据快照", ""]
        for item in run["evidence"]:
            # Quotes keep evidence separate from generated claims, including in Obsidian.
            lines.extend([f"### [{item['citation']}] {one_line(item['title'])}", "",
                          f"类型：{item['kind']}；位置：{one_line(item['locator'])}", "",
                          f"[打开来源]({item['link']})", "",
                          *["> " + x for x in item["text"].splitlines()], ""])
        return self.fresh_note(f"{folder}/Readings/{run['id']}.md", "\n".join(lines) + "\n")

    def read_notes(self, project: dict) -> list[dict]:
        base = self.path(self.folder(project))
        paths = [base / "Project.md"]
        paths.extend(sorted((base / "Papers").glob("*.md")))
        paths.extend(sorted((base / "Notes").rglob("*.md")))
        notes, total = [], 0
        for path in paths:
            if not path.is_file():
                continue
            resolved = path.resolve()
            if not resolved.is_relative_to(base) or not resolved.is_relative_to(self.root):
                raise ResearchError("项目笔记包含指向项目目录外的链接，请移除链接后重试。")
            total += path.stat().st_size
            if total > 10 * 1024 * 1024:
                raise ResearchError("项目笔记超过 10 MB，请精简 Notes 或 Papers 文件夹。")
            try:
                content = path.read_text(encoding="utf-8-sig")
            except UnicodeError as exc:
                raise ResearchError("Obsidian 笔记须使用 UTF-8 编码。") from exc
            for chunk in split_text(content, kind="obsidian_note", link=self.uri(path)):
                notes.append({"title": str(path.relative_to(base)), "text": chunk["text"], "link": chunk["link"]})
        return notes

    def list_notes(self, project: dict) -> list[dict]:
        base = self.path(self.folder(project))
        candidates = [base / "Project.md", *sorted((base / "Papers").glob("*.md")), *sorted((base / "Notes").rglob("*.md"))]
        result = []
        for path in candidates:
            if path.is_file() and path.resolve().is_relative_to(base):
                result.append({"path": path.relative_to(base).as_posix(), "name": path.stem,
                               "modified": path.stat().st_mtime, "bytes": path.stat().st_size})
        return result

    def note_path(self, project: dict, relative: str) -> Path:
        if not isinstance(relative, str) or "\\" in relative:
            raise ResearchError("笔记路径无效。")
        pieces = Path(relative).parts
        if not pieces or ".." in pieces or Path(relative).is_absolute():
            raise ResearchError("笔记路径无效。")
        if relative != "Project.md" and not (relative.startswith("Papers/") or relative.startswith("Notes/")):
            raise ResearchError("只能编辑项目首页、论文笔记与 Notes 中的 Markdown。")
        base = self.path(self.folder(project))
        result = (base / relative).resolve()
        if result.suffix.lower() != ".md" or not result.is_relative_to(base):
            raise ResearchError("笔记路径超出当前项目或格式无效。")
        return result

    def document(self, project: dict, relative: str) -> dict:
        path = self.note_path(project, relative)
        if not path.is_file() or path.stat().st_size > 1024 * 1024:
            raise ResearchError("笔记不存在或超过 1 MB。")
        content = path.read_text(encoding="utf-8")
        return {"path": relative, "content": content, "revision": hashlib.sha256(path.read_bytes()).hexdigest(),
                "uri": self.uri(path)}

    def save_document(self, project: dict, relative: str, content: str, revision: str) -> dict:
        if not isinstance(content, str) or len(content.encode("utf-8")) > 1024 * 1024:
            raise ResearchError("笔记内容过长或格式无效。")
        path = self.note_path(project, relative)
        if path.exists():
            actual = hashlib.sha256(path.read_bytes()).hexdigest()
            if not revision or actual != revision:
                raise ResearchError("笔记已在其他编辑器中修改，请重新载入后再保存。当前编辑内容已保留在界面。")
        elif revision:
            raise ResearchError("原笔记已移动或删除，请另存为新笔记。")
        atomic_text(path, content)
        return self.document(project, relative)

    @staticmethod
    def uri(path: Path) -> str:
        return "obsidian://open?path=" + quote(str(path.resolve()), safe="")
