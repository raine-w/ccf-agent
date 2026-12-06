from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import url2pathname

from .config import ResearchError
from .ingest import plain_html, read_document, split_text
from .transport import request


def key(value: str) -> str:
    if not re.fullmatch(r"[A-Z0-9]{8}", value):
        raise ResearchError("Zotero 条目或文献集 Key 无效。")
    return value


class Zotero:
    """Read-only API v3 adapter; deliberately never opens Zotero's SQLite database."""

    def __init__(self, settings: dict):
        self.settings = settings
        self.base = settings["base_url"].rstrip("/")
        self.prefix = f"{settings['library_type']}/{settings['library_id']}"
        self.local = settings["mode"] == "local"
        self.headers = {"Zotero-API-Version": "3"}
        if not self.local and os.getenv(settings["api_key_env"]):
            self.headers["Zotero-API-Key"] = os.environ[settings["api_key_env"]]
        self.server_id = ""

    def get(self, resource: str, params: dict | None = None, *, raw: bool = False):
        suffix = "?" + urlencode(params) if params else ""
        headers = dict(self.headers)
        if self.server_id:
            headers["Zotero-Server-ID"] = self.server_id
        data, response_headers = request(f"{self.base}/{self.prefix}/{resource}{suffix}",
                                         headers=headers, json_result=not raw)
        response_headers = {k.lower(): v for k, v in response_headers.items()}
        server = response_headers.get("zotero-server-id", "")
        if self.server_id and server and server != self.server_id:
            raise ResearchError("Zotero 数据库在导入中切换，请重新同步。")
        self.server_id = server or self.server_id
        return data

    def all(self, resource: str) -> list[dict]:
        result, start = [], 0
        while True:
            page = self.get(resource, {"format": "json", "limit": 100, "start": start})
            if not isinstance(page, list):
                raise ResearchError("Zotero 未返回条目列表。")
            result.extend(page)
            if len(page) < 100:
                return result
            start += len(page)
            if start > 100000:
                raise ResearchError("文献集过大，请选择更小的文献集。")

    def collections(self) -> list[dict]:
        return [{"key": x["key"], "name": x["data"]["name"],
                 "parent": x["data"].get("parentCollection", False)} for x in self.all("collections")]

    @property
    def namespace(self) -> str:
        identity = f"{self.base}|{self.prefix}|{self.server_id}"
        return "zotero:" + hashlib.sha256(identity.encode()).hexdigest()[:16]

    def select_uri(self, item_key: str, *, pdf: bool = False) -> str:
        kind = "open-pdf" if pdf else "select"
        library = (f"groups/{self.settings['library_id']}" if self.settings["library_type"] == "groups"
                   else "library")
        return f"zotero://{kind}/{library}/items/{key(item_key)}"

    def item(self, raw: dict) -> tuple[str, dict, list[dict], list[str]]:
        data = raw["data"]
        item_key = key(raw["key"])
        uri = self.select_uri(item_key)
        metadata = {"title": data.get("title") or "Untitled", "zotero_key": item_key,
                    "doi": data.get("DOI", ""), "date": data.get("date", ""),
                    "authors": [x.get("name") or " ".join(filter(None, [x.get("firstName"), x.get("lastName")]))
                                for x in data.get("creators", [])],
                    "tags": [x["tag"] for x in data.get("tags", [])], "source": "zotero",
                    "source_uri": uri, "abstract": plain_html(data.get("abstractNote", "")),
                    "library": self.prefix, "pdf_status": "无可用 PDF"}
        chunks = split_text(metadata["abstract"], kind="abstract", locator="摘要，无全文页码", link=uri)
        warnings = []
        children = self.all(f"items/{item_key}/children")
        for child in children:
            value = child["data"]
            child_key = key(child["key"])
            item_type = value.get("itemType")
            if item_type == "note":
                chunks.extend(split_text(plain_html(value.get("note", "")), kind="note",
                                         locator="Zotero 用户笔记，非论文原文", link=self.select_uri(child_key)))
            if item_type != "attachment" or value.get("contentType") != "application/pdf":
                continue
            attachment_uri = self.select_uri(child_key, pdf=True)
            extracted = False
            if self.local:
                try:
                    file_url = self.get(f"items/{child_key}/file/view/url", raw=True).strip()
                    parsed = urlsplit(file_url)
                    if parsed.scheme != "file" or parsed.netloc not in {"", "localhost"}:
                        raise ResearchError("附件未返回本机文件路径。")
                    path = Path(url2pathname(parsed.path))
                    chunks.extend(read_document(path, attachment_uri=attachment_uri))
                    metadata["pdf_status"] = "PDF 已按页提取"
                    metadata["local_path"] = str(path)
                    extracted = True
                except ResearchError as exc:
                    warnings.append(f"{metadata['title']}：{exc}")
            if not extracted:
                try:
                    fulltext = self.get(f"items/{child_key}/fulltext")
                    if not fulltext.get("content", "").strip():
                        raise ResearchError("全文索引为空。")
                    chunks.extend(split_text(fulltext.get("content", ""), kind="fulltext",
                                             locator="Zotero 全文索引，无页码且可能不完整", link=attachment_uri))
                    metadata["pdf_status"] = "使用 Zotero 全文索引（无页码）"
                except ResearchError as exc:
                    warnings.append(f"{metadata['title']}：全文索引不可用。{exc}")
            try:
                annotations = self.all(f"items/{child_key}/children")
                for annotation in annotations:
                    ann = annotation["data"]
                    if ann.get("itemType") != "annotation":
                        continue
                    label = str(ann.get("annotationPageLabel", ""))
                    page = None
                    try:
                        page = int(json.loads(ann.get("annotationPosition", "{}"))["pageIndex"]) + 1
                    except (KeyError, ValueError, TypeError):
                        pass
                    anchor = attachment_uri + (f"?page={page}" if page else "")
                    annotation_key = key(annotation["key"])
                    anchor += ("&" if "?" in anchor else "?") + "annotation=" + annotation_key
                    for field, kind in (("annotationText", "highlight"), ("annotationComment", "comment")):
                        chunks.extend(split_text(ann.get(field, ""), kind=kind, page=page,
                                                 locator=f"Zotero 批注；显示页码 {label}", link=anchor))
            except ResearchError as exc:
                warnings.append(f"{metadata['title']}：批注读取失败。{exc}")
        return f"{self.namespace}:{item_key}", metadata, chunks, warnings

    def sync(self, store, project: dict, *, all_library: bool = False) -> dict:
        collection = project["collection_key"]
        if not collection and not all_library:
            raise ResearchError("该项目尚未绑定文献集。请新建并选择文献集，或在 CLI 明确使用 --all-library。")
        resource = f"collections/{key(collection)}/items/top" if collection else "items/top"
        items = self.all(resource)
        count, warnings = 0, []
        for raw in items:
            if raw["data"].get("itemType") in {"attachment", "note", "annotation"}:
                continue
            try:
                paper_id, metadata, chunks, notes = self.item(raw)
                # A failed attachment refresh must not delete previously indexed pages.
                if notes:
                    with store.connect() as db:
                        has_pdf = db.execute("SELECT 1 FROM chunks WHERE paper_id=? AND kind='pdf' LIMIT 1",
                                             (paper_id,)).fetchone()
                    if has_pdf and not any(c["kind"] == "pdf" for c in chunks):
                        chunks = None
                        metadata["pdf_status"] = "保留上次 PDF 索引；本次读取失败"
                store.upsert_paper(project["id"], paper_id, metadata, chunks)
                count += 1
                warnings.extend(notes)
            except (ResearchError, KeyError, TypeError) as exc:
                warnings.append(f"条目 {raw.get('key', '?')} 导入失败：{exc}")
        return {"imported": count, "warnings": warnings,
                "policy": "增量添加和更新；不会因上游移除而删除已有项目文献；不含子文献集。"}
