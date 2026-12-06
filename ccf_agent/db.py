from __future__ import annotations

import json
import math
import re
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .config import ResearchError
from .domain import AREAS, PHASES, READING_STATES, TASK_STATES, EXPERIMENT_STATES


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def uid() -> str:
    return uuid.uuid4().hex[:12]


def tokens(text: str) -> set[str]:
    words = set(re.findall(r"[a-z0-9_]{2,}", text.lower()))
    for run in re.findall(r"[\u3400-\u9fff]+", text):
        words.update(run[i:i + 2] for i in range(max(1, len(run) - 1)))
    return words


class Store:
    def __init__(self, root: Path):
        self.path = Path(root) / ".ccf-agent" / "catalog.sqlite"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS projects (
                  id TEXT PRIMARY KEY, name TEXT NOT NULL, question TEXT NOT NULL,
                  collection_key TEXT NOT NULL DEFAULT '', created TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS papers (
                  id TEXT PRIMARY KEY, title TEXT NOT NULL, metadata TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS project_papers (
                  project_id TEXT NOT NULL REFERENCES projects(id),
                  paper_id TEXT NOT NULL REFERENCES papers(id),
                  PRIMARY KEY(project_id, paper_id));
                CREATE TABLE IF NOT EXISTS chunks (
                  id TEXT PRIMARY KEY, paper_id TEXT NOT NULL REFERENCES papers(id),
                  page INTEGER, kind TEXT NOT NULL, locator TEXT NOT NULL,
                  text TEXT NOT NULL, link TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS chunks_paper ON chunks(paper_id);
                CREATE TABLE IF NOT EXISTS project_notes (
                  id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id),
                  title TEXT NOT NULL, text TEXT NOT NULL, link TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS runs (
                  id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id),
                  paper_id TEXT, question TEXT NOT NULL, answer TEXT NOT NULL,
                  evidence TEXT NOT NULL, model TEXT NOT NULL, created TEXT NOT NULL,
                  note_path TEXT NOT NULL DEFAULT '');
                CREATE TABLE IF NOT EXISTS tasks (
                  id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id),
                  title TEXT NOT NULL, status TEXT NOT NULL, created TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS experiments (
                  id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id),
                  data TEXT NOT NULL, created TEXT NOT NULL, updated TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS jobs (
                  id TEXT PRIMARY KEY, action TEXT NOT NULL, project_id TEXT NOT NULL,
                  status TEXT NOT NULL, message TEXT NOT NULL, result TEXT NOT NULL,
                  created TEXT NOT NULL, updated TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS network_limits (name TEXT PRIMARY KEY, last_request REAL NOT NULL);
            """)
            for table, additions in {
                "projects": {"area": "TEXT NOT NULL DEFAULT 'ai'", "phase": "TEXT NOT NULL DEFAULT 'explore'", "venue": "TEXT NOT NULL DEFAULT ''"},
                "project_papers": {"reading_status": "TEXT NOT NULL DEFAULT 'inbox'", "profile": "TEXT NOT NULL DEFAULT '{}'"},
            }.items():
                existing = {row["name"] for row in db.execute(f"PRAGMA table_info({table})")}
                for column, declaration in additions.items():
                    if column not in existing:
                        db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {declaration}")
            db.execute("PRAGMA user_version=2")

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def create_project(self, name: str, question: str, collection_key: str = "", *,
                       area: str = "ai", phase: str = "explore", venue: str = "") -> dict:
        name, question = name.strip(), question.strip()
        if not name or not question:
            raise ResearchError("项目需要名称和研究问题。")
        if len(name) > 200 or len(question) > 10000:
            raise ResearchError("项目名或研究问题过长。")
        if collection_key and not re.fullmatch(r"[A-Z0-9]{8}", collection_key):
            raise ResearchError("文献集 Key 应为 Zotero 的 8 位大写字母或数字。")
        row = {"id": uid(), "name": name, "question": question,
               "collection_key": collection_key, "created": now(), "area": area, "phase": phase, "venue": venue.strip()}
        if area not in AREAS or phase not in PHASES or len(venue) > 200:
            raise ResearchError("研究方向、项目阶段或目标会议格式无效。")
        with self.connect() as db:
            db.execute("""INSERT INTO projects (id,name,question,collection_key,created,area,phase,venue)
                       VALUES (:id,:name,:question,:collection_key,:created,:area,:phase,:venue)""", row)
        return row

    def projects(self) -> list[dict]:
        with self.connect() as db:
            return [dict(x) for x in db.execute("""SELECT p.*, COUNT(pp.paper_id) AS paper_count
                FROM projects p LEFT JOIN project_papers pp ON p.id=pp.project_id
                GROUP BY p.id ORDER BY p.created DESC, p.id""")]

    def update_project(self, project_id: str, name: str, question: str, collection_key: str = "", **extra) -> dict:
        previous = self.project(project_id)
        if not name.strip() or not question.strip() or len(name) > 200 or len(question) > 10000:
            raise ResearchError("请填写有效的项目名与研究问题。")
        if collection_key and not re.fullmatch(r"[A-Z0-9]{8}", collection_key):
            raise ResearchError("文献集 Key 无效。")
        area, phase, venue = (extra.get(k, previous[k]) for k in ("area", "phase", "venue"))
        if area not in AREAS or phase not in PHASES or not isinstance(venue, str) or len(venue) > 200:
            raise ResearchError("研究方向、项目阶段或目标会议无效。")
        with self.connect() as db:
            db.execute("UPDATE projects SET name=?, question=?, collection_key=?, area=?, phase=?, venue=? WHERE id=?",
                       (name.strip(), question.strip(), collection_key, area, phase, venue.strip(), project_id))
        return self.project(project_id)

    def replace_notes(self, project_id: str, notes: list[dict]) -> None:
        self.project(project_id)
        with self.connect() as db:
            db.execute("DELETE FROM project_notes WHERE project_id=?", (project_id,))
            db.executemany("INSERT INTO project_notes VALUES (?,?,?,?,?)", [
                (f"{project_id}:note:{i}", project_id, note["title"], note["text"], note["link"])
                for i, note in enumerate(notes)])

    def project(self, project_id: str) -> dict:
        with self.connect() as db:
            row = db.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
        if not row:
            raise ResearchError("未找到项目。")
        return dict(row)

    def upsert_paper(self, project_id: str, paper_id: str, metadata: dict,
                     chunks: list[dict] | None = None) -> None:
        self.project(project_id)
        with self.connect() as db:
            db.execute("""INSERT INTO papers VALUES (?,?,?) ON CONFLICT(id) DO UPDATE
                SET title=excluded.title, metadata=excluded.metadata""",
                       (paper_id, metadata.get("title", "Untitled"), json.dumps(metadata, ensure_ascii=False)))
            db.execute("INSERT OR IGNORE INTO project_papers (project_id,paper_id) VALUES (?,?)", (project_id, paper_id))
            # None preserves a previous successfully indexed full text after a transient sync failure.
            if chunks is not None:
                db.execute("DELETE FROM chunks WHERE paper_id=?", (paper_id,))
                db.executemany("INSERT INTO chunks VALUES (?,?,?,?,?,?,?)", [
                    (f"{paper_id}:{i}", paper_id, c.get("page"), c["kind"],
                     c.get("locator", ""), c["text"], c.get("link", "")) for i, c in enumerate(chunks)])

    def papers(self, project_id: str) -> list[dict]:
        self.project(project_id)
        with self.connect() as db:
            rows = db.execute("""SELECT p.*, pp.reading_status, pp.profile, COUNT(c.id) AS chunk_count FROM papers p
                JOIN project_papers pp ON pp.paper_id=p.id LEFT JOIN chunks c ON c.paper_id=p.id
                WHERE pp.project_id=? GROUP BY p.id ORDER BY p.title""", (project_id,)).fetchall()
        return [dict(json.loads(r["metadata"]), id=r["id"], chunk_count=r["chunk_count"],
                     reading_status=r["reading_status"], profile=json.loads(r["profile"])) for r in rows]

    def paper(self, project_id: str, paper_id: str) -> dict:
        found = [p for p in self.papers(project_id) if p["id"] == paper_id]
        if not found:
            raise ResearchError("这篇论文不属于当前项目。")
        return found[0]

    def passages(self, project_id: str, paper_id: str) -> list[dict]:
        self.paper(project_id, paper_id)
        with self.connect() as db:
            return [dict(row) for row in db.execute("SELECT * FROM chunks WHERE paper_id=? ORDER BY rowid", (paper_id,))]

    def review_paper(self, project_id: str, paper_id: str, status: str, profile: dict | None = None) -> dict:
        paper = self.paper(project_id, paper_id)
        if status not in READING_STATES:
            raise ResearchError("阅读状态无效。")
        result = paper["profile"] if profile is None else {}
        if profile is not None:
            for field in ("method", "datasets", "baselines", "metrics", "ablation", "code_url", "limitations", "claim"):
                value = profile.get(field, "")
                if not isinstance(value, str) or len(value) > 10000:
                    raise ResearchError("文献对比字段格式无效或过长。")
                result[field] = value.strip()
            support_id = profile.get("support_id", "")
            if support_id:
                matches = [c for c in self.passages(project_id, paper_id) if c["id"] == support_id]
                if not matches:
                    raise ResearchError("支持片段不属于所选论文，请刷新后重选。")
                result["support"] = dict(matches[0], captured=now())
            elif profile.get("keep_support") and paper["profile"].get("support"):
                result["support"] = paper["profile"]["support"]
        with self.connect() as db:
            db.execute("UPDATE project_papers SET reading_status=?,profile=? WHERE project_id=? AND paper_id=?",
                       (status, json.dumps(result, ensure_ascii=False), project_id, paper_id))
        return self.paper(project_id, paper_id)

    def tasks(self, project_id: str) -> list[dict]:
        self.project(project_id)
        with self.connect() as db:
            return [dict(r) for r in db.execute("SELECT * FROM tasks WHERE project_id=? ORDER BY created,id", (project_id,))]

    def save_task(self, project_id: str, title: str, status: str = "todo", task_id: str = "") -> dict:
        self.project(project_id)
        if not isinstance(title, str) or not title.strip() or len(title) > 500 or status not in TASK_STATES:
            raise ResearchError("请填写任务标题和有效状态。")
        with self.connect() as db:
            if task_id:
                changed = db.execute("UPDATE tasks SET title=?,status=? WHERE id=? AND project_id=?",
                                     (title.strip(), status, task_id, project_id)).rowcount
                if not changed:
                    raise ResearchError("当前项目中未找到任务。")
            else:
                task_id = uid()
                db.execute("INSERT INTO tasks VALUES (?,?,?,?,?)", (task_id, project_id, title.strip(), status, now()))
        return next(t for t in self.tasks(project_id) if t["id"] == task_id)

    def experiments(self, project_id: str) -> list[dict]:
        self.project(project_id)
        with self.connect() as db:
            rows = db.execute("SELECT * FROM experiments WHERE project_id=? ORDER BY updated DESC,id", (project_id,)).fetchall()
        return [dict(json.loads(r["data"]), id=r["id"], created=r["created"], updated=r["updated"]) for r in rows]

    def save_experiment(self, project_id: str, raw: dict, experiment_id: str = "") -> dict:
        self.project(project_id)
        data = {}
        for name in ("title", "hypothesis", "dataset", "baseline", "metric", "result", "seeds", "environment", "code_url", "command", "notes", "paper_id", "status"):
            value = raw.get(name, "planned" if name == "status" else "")
            if not isinstance(value, str) or len(value) > 20000:
                raise ResearchError("实验字段格式无效或过长。")
            data[name] = value.strip()
        if not data["title"] or data["status"] not in EXPERIMENT_STATES:
            raise ResearchError("请填写实验标题与有效状态。")
        if data["paper_id"]:
            self.paper(project_id, data["paper_id"])
        if data["status"] == "completed" and not data["result"]:
            raise ResearchError("完成的实验需要填写实际结果。")
        with self.connect() as db:
            if experiment_id:
                changed = db.execute("UPDATE experiments SET data=?,updated=? WHERE id=? AND project_id=?",
                                     (json.dumps(data, ensure_ascii=False), now(), experiment_id, project_id)).rowcount
                if not changed:
                    raise ResearchError("未找到当前项目的实验。")
            else:
                experiment_id = uid()
                db.execute("INSERT INTO experiments VALUES (?,?,?,?,?)", (experiment_id, project_id,
                           json.dumps(data, ensure_ascii=False), now(), now()))
        return next(e for e in self.experiments(project_id) if e["id"] == experiment_id)

    def jobs(self) -> list[dict]:
        with self.connect() as db:
            rows = db.execute("SELECT * FROM jobs ORDER BY created DESC,rowid DESC LIMIT 30").fetchall()
        return [dict(r, result=json.loads(r["result"])) for r in rows]

    def evidence(self, project_id: str, query: str = "", paper_id: str | None = None,
                 *, limit: int = 16, budget: int = 24000) -> tuple[list[dict], dict]:
        self.project(project_id)
        args = [project_id]
        clause = ""
        if paper_id:
            clause = " AND c.paper_id=?"
            args.append(paper_id)
        with self.connect() as db:
            rows = [dict(r) for r in db.execute("""SELECT c.*, p.title FROM chunks c
                JOIN papers p ON c.paper_id=p.id JOIN project_papers pp ON pp.paper_id=p.id
                WHERE pp.project_id=?""" + clause + " ORDER BY c.paper_id, c.rowid", args)]
            if not paper_id:
                for note in db.execute("SELECT * FROM project_notes WHERE project_id=? ORDER BY id", (project_id,)):
                    rows.append({"id": note["id"], "paper_id": None, "page": None,
                                 "kind": "obsidian_note", "locator": "Obsidian 项目笔记，非论文原文",
                                 "title": note["title"], "text": note["text"], "link": note["link"]})
        original_count = len(rows)
        terms = tokens(query)
        if terms:
            scored = []
            documents = [tokens(row["text"]) for row in rows]
            frequencies = {term: sum(term in doc for doc in documents) for term in terms}
            for row, body in zip(rows, documents):
                title = tokens(row["title"])
                score = sum(math.log(1 + (len(rows) - frequencies[t] + .5) / (frequencies[t] + .5))
                            for t in terms & body) / (1 + .2 * len(body) / 300)
                score += .25 * len(terms & title)
                if score:
                    row["score"] = round(score, 3)
                    scored.append((score, row))
            rows = [r for _, r in sorted(scored, key=lambda x: -x[0])]
        else:
            # Spread a bounded reading packet across the indexed document, including its end.
            count = min(limit, max(1, budget // 1800))
            if len(rows) > count:
                indexes = [round(i * (len(rows) - 1) / max(1, count - 1)) for i in range(count)]
                rows = [rows[i] for i in indexes]
        selected, used = [], 0
        for row in rows[:limit]:
            remaining = budget - used
            if remaining < 100:
                break
            chunk = dict(row)
            chunk["text"] = chunk["text"][:remaining]
            chunk["truncated"] = len(chunk["text"]) < len(row["text"])
            chunk["citation"] = f"E{len(selected) + 1}"
            selected.append(chunk)
            used += len(chunk["text"])
        return selected, {"available_chunks": original_count, "selected_chunks": len(selected),
                          "characters": used, "partial": len(selected) < original_count
                          or any(c["truncated"] for c in selected), "retrieval": "weighted-lexical" if terms else "document-sampling",
                          "paper_count": len({c["paper_id"] for c in selected if c["paper_id"]})}

    def add_run(self, project_id: str, paper_id: str | None, question: str,
                answer: str, evidence: list[dict], model: str) -> dict:
        row = {"id": uid(), "project_id": project_id, "paper_id": paper_id,
               "question": question, "answer": answer, "evidence": json.dumps(evidence, ensure_ascii=False),
               "model": model, "created": now(), "note_path": ""}
        with self.connect() as db:
            db.execute("""INSERT INTO runs VALUES (:id,:project_id,:paper_id,:question,:answer,
                :evidence,:model,:created,:note_path)""", row)
        row["evidence"] = evidence
        return row

    def runs(self, project_id: str) -> list[dict]:
        self.project(project_id)
        with self.connect() as db:
            rows = db.execute("SELECT * FROM runs WHERE project_id=? ORDER BY created DESC, rowid DESC",
                              (project_id,)).fetchall()
        return [dict(r, evidence=json.loads(r["evidence"])) for r in rows]

    def note_saved(self, run_id: str, path: str) -> None:
        with self.connect() as db:
            db.execute("UPDATE runs SET note_path=? WHERE id=?", (path, run_id))
