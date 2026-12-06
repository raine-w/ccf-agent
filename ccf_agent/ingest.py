from __future__ import annotations

import hashlib
from html.parser import HTMLParser
from pathlib import Path

from .config import ResearchError


class PlainHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.hidden += 1
        if tag in {"p", "br", "div", "li"}:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in {"script", "style"}:
            self.hidden = max(0, self.hidden - 1)

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def plain_html(raw: str) -> str:
    parser = PlainHTML()
    parser.feed(raw)
    return "".join(parser.parts).strip()


def split_text(text: str, *, kind: str, page: int | None = None,
               link: str = "", locator: str = "", size: int = 1800) -> list[dict]:
    text = text.replace("\x00", "").strip()
    return [{"page": page, "kind": kind, "locator": locator, "text": text[i:i + size], "link": link}
            for i in range(0, len(text), size - 180) if text[i:i + size].strip()]


def read_document(path: Path, *, attachment_uri: str = "") -> list[dict]:
    path = Path(path).resolve()
    if not path.is_file():
        raise ResearchError("原文文件不存在，可能尚未在 Zotero 下载。")
    if path.stat().st_size > 100 * 1024 * 1024:
        raise ResearchError("第一版仅解析 100 MB 以内的文档。")
    if path.suffix.lower() in {".md", ".txt"}:
        return split_text(path.read_text(encoding="utf-8-sig"), kind="text",
                          locator="文本段落，无 PDF 页码", link=path.as_uri())
    if path.suffix.lower() != ".pdf":
        raise ResearchError("支持 PDF、Markdown 和 UTF-8 TXT。")
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise ResearchError('读取 PDF 需安装：pip install -e ".[pdf]"。') from exc
    try:
        reader = PdfReader(path)
        if reader.is_encrypted and not reader.decrypt(""):
            raise ResearchError("PDF 已加密，请使用有权读取的解密副本。")
        result = []
        for index, page in enumerate(reader.pages, 1):
            text = page.extract_text() or ""
            link = (f"{attachment_uri}?page={index}" if attachment_uri
                    else f"{path.as_uri()}#page={index}")
            result.extend(split_text(text, kind="pdf", page=index,
                                     locator=f"PDF 第 {index} 页", link=link))
    except ResearchError:
        raise
    except Exception as exc:
        raise ResearchError("PDF 解析失败，请检查文件，或先转换为 Markdown 导入。") from exc
    if not result:
        raise ResearchError("未提取到 PDF 文本；扫描件需要先执行 OCR。")
    return result


def file_id(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for part in iter(lambda: stream.read(65536), b""):
            digest.update(part)
    return "file:" + digest.hexdigest()[:24]
