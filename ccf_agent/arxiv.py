from __future__ import annotations

import hashlib
import json
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urlencode

from .config import ResearchError, atomic_text
from .ingest import split_text
from .transport import request

NS = {"a": "http://www.w3.org/2005/Atom", "x": "http://arxiv.org/schemas/atom"}
CATEGORIES = {"cs.AI", "cs.LG", "cs.CL", "cs.CV", "cs.CR", "cs.SE", "cs.DB", "cs.DC", "cs.NI", "cs.DS", "cs.HC", "cs.IR"}


class Arxiv:
    def __init__(self, store, endpoint="https://export.arxiv.org/api/query"):
        self.store = store
        self.endpoint = endpoint
        self.cache = store.path.parent / "arxiv"

    def search(self, query: str, category: str = "cs.AI") -> dict:
        query = query.strip()
        if not query or len(query) > 500 or category not in CATEGORIES:
            raise ResearchError("请填写 1–500 字符的关键词，并选择有效的计算机分类。")
        # Treat keywords as literals; category filtering cannot be overridden by injected query operators.
        words = query.replace('"', ' ').split()
        expression = f"cat:{category} AND (" + " AND ".join(f'all:"{w}"' for w in words) + ")"
        digest = hashlib.sha256((expression + self.endpoint).encode()).hexdigest()
        cache = self.cache / (digest + ".json")
        if cache.is_file() and time.time() - cache.stat().st_mtime < 6 * 3600:
            return {"papers": json.loads(cache.read_text(encoding="utf-8")), "cached": True}
        # Reserve request times transactionally across processes sharing this workspace.
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            previous = db.execute("SELECT last_request FROM network_limits WHERE name='arxiv'").fetchone()
            reserved = max(time.time(), (previous[0] + 3.1) if previous else 0)
            db.execute("INSERT OR REPLACE INTO network_limits VALUES ('arxiv',?)", (reserved,))
        delay = reserved - time.time()
        if delay > 15:
            raise ResearchError("arXiv 请求较多，请稍后重试。")
        if delay > 0:
            time.sleep(delay)
        url = self.endpoint + "?" + urlencode({"search_query": expression, "start": 0, "max_results": 12,
                                                "sortBy": "relevance", "sortOrder": "descending"})
        raw, _ = request(url, headers={"Accept": "application/atom+xml", "User-Agent": "ccf-agent/0.2 (personal research client)"},
                         timeout=30, json_result=False)
        papers = self.parse(raw)
        atomic_text(cache, json.dumps(papers, ensure_ascii=False))
        return {"papers": papers, "cached": False}

    @staticmethod
    def parse(raw: str) -> list[dict]:
        if "<!DOCTYPE" in raw.upper() or "<!ENTITY" in raw.upper():
            raise ResearchError("arXiv 响应包含不支持的 XML 声明。")
        try:
            root = ET.fromstring(raw)
        except ET.ParseError as exc:
            raise ResearchError("arXiv 返回了无法解析的结果。") from exc
        papers = []
        for entry in root.findall("a:entry", NS):
            identifier = entry.findtext("a:id", "", NS).split("/abs/")[-1]
            if identifier.startswith("http") or not identifier:
                raise ResearchError("arXiv 返回了查询错误，请调整关键词。")
            title = " ".join(entry.findtext("a:title", "", NS).split())
            abstract = " ".join(entry.findtext("a:summary", "", NS).split())
            papers.append({"arxiv_id": identifier, "title": title, "abstract": abstract,
                           "authors": [a.findtext("a:name", "", NS) for a in entry.findall("a:author", NS)],
                           "date": entry.findtext("a:published", "", NS)[:10],
                           "doi": entry.findtext("x:doi", "", NS),
                           "venue": entry.findtext("x:journal_ref", "", NS),
                           "categories": [c.attrib.get("term", "") for c in entry.findall("a:category", NS)],
                           "source_uri": "https://arxiv.org/abs/" + identifier, "source": "arxiv",
                           "pdf_status": "仅摘要；尚未导入全文"})
        return papers

    def collect(self, project_id: str, arxiv_id: str) -> dict:
        # Only collect metadata that was actually returned and cached by this client.
        self.store.project(project_id)
        for path in self.cache.glob("*.json"):
            for paper in json.loads(path.read_text(encoding="utf-8")):
                if paper["arxiv_id"] == arxiv_id:
                    paper_id = "arxiv:" + arxiv_id
                    chunks = split_text(paper["abstract"], kind="abstract", locator="arXiv 摘要，非全文", link=paper["source_uri"])
                    self.store.upsert_paper(project_id, paper_id, paper, chunks)
                    return {"id": paper_id, "title": paper["title"]}
        raise ResearchError("未找到该检索结果，请重新搜索后再加入项目。")
