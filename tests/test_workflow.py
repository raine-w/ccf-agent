from __future__ import annotations

import importlib.util
import json
import os
import tempfile
import threading
import unittest
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from ccf_agent.cli import main
from ccf_agent.config import Config, ResearchError
from ccf_agent.db import Store
from ccf_agent.demo import seed
from ccf_agent.ingest import plain_html, read_document
from ccf_agent.llm import LLM
from ccf_agent.obsidian import Vault
from ccf_agent.server import LocalServer
from ccf_agent.service import ResearchAgent
from ccf_agent.transport import request
from ccf_agent.zotero import Zotero


@contextmanager
def fake_service(route):
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.respond(None)

        def do_POST(self):
            self.respond(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))

        def respond(self, body):
            seen.append({"path": self.path, "headers": dict(self.headers), "body": body})
            status, value, headers = route(self.path, body)
            content = (value if isinstance(value, str) else json.dumps(value)).encode()
            self.send_response(status)
            self.send_header("Content-Type", "text/plain" if isinstance(value, str) else "application/json")
            self.send_header("Content-Length", str(len(content)))
            for k, v in headers.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(content)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", seen
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


def make_pdf(path: Path):
    from pypdf import PdfWriter
    from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject
    writer = PdfWriter()
    for text in ("Page one reproducibility evidence.", "Page two limitations and methods."):
        page = writer.add_blank_page(width=600, height=800)
        font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                                 NameObject("/Subtype"): NameObject("/Type1"),
                                 NameObject("/BaseFont"): NameObject("/Helvetica")})
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({
            NameObject("/F1"): writer._add_object(font)})})
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 12 Tf 40 700 Td ({text}) Tj ET".encode())
        page[NameObject("/Contents")] = writer._add_object(stream)
    writer.write(path)


class WorkspaceCase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.agent = ResearchAgent(self.root)
        self.project = self.agent.create_project("项目 A", "可复现的阅读证据", "COLLECT1")

    def tearDown(self):
        self.temp.cleanup()

    def import_text(self, project=None, content="Reproducibility evidence methods. 可复现方法与证据。"):
        path = self.root / "材料.md"
        path.write_text(content, encoding="utf-8")
        return self.agent.import_file((project or self.project)["id"], str(path))


class WorkflowTest(WorkspaceCase):
    def test_project_scoped_retrieval_and_chinese(self):
        self.import_text()
        other = self.agent.create_project("项目 B", "不可泄漏的研究")
        self.import_text(other, "Secret orchid biology. 秘密兰花研究。")
        context = self.agent.context(self.project["id"], question="可复现方法")
        self.assertTrue(context["evidence"])
        self.assertNotIn("orchid", context["prompt"])
        with self.assertRaises(ResearchError):
            self.agent.context(self.project["id"], question="orchid")

    def test_cannot_read_other_project_paper(self):
        paper = self.import_text()
        other = self.agent.create_project("Other", "Isolated")
        with self.assertRaises(ResearchError):
            self.agent.context(other["id"], paper_id=paper["id"])

    def test_import_idempotent_and_shared_paper(self):
        first = self.import_text()
        second = self.import_text()
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(len(self.agent.store.papers(self.project["id"])), 1)
        other = self.agent.create_project("B", "Another question")
        self.import_text(other)
        self.assertEqual(len(self.agent.store.papers(other["id"])), 1)

    def test_context_export_without_model_and_edit_preservation(self):
        self.import_text()
        run = self.agent.run(self.project["id"], context_only=True)
        path = Path(run["note_path"])
        self.assertIn("本次证据快照", path.read_text(encoding="utf-8"))
        self.assertIn("no-model-called", run["model"])
        path.write_text("我的手写修改", encoding="utf-8")
        self.agent.export_run(self.project["id"], run["id"])
        self.assertEqual(path.read_text(encoding="utf-8"), "我的手写修改")

    def test_obsidian_personal_notes_are_read_and_project_scoped(self):
        folder = self.agent.config.vault / Vault.folder(self.project)
        (folder / "Notes").mkdir()
        note = folder / "Notes" / "idea.md"
        note.write_text("Unusualquartz is my new hypothesis.", encoding="utf-8")
        ctx = self.agent.context(self.project["id"], question="Unusualquartz")
        self.assertEqual(ctx["evidence"][0]["kind"], "obsidian_note")
        note.write_text("Replacementhypothesis", encoding="utf-8")
        with self.assertRaises(ResearchError):
            self.agent.context(self.project["id"], question="Unusualquartz")
        self.assertIn("Replacementhypothesis", self.agent.context(self.project["id"], question="Replacementhypothesis")["prompt"])
        other = self.agent.create_project("B", "Another project")
        with self.assertRaises(ResearchError):
            self.agent.context(other["id"], question="Replacementhypothesis")

    def test_generated_readings_not_reingested_as_primary_evidence(self):
        self.import_text()
        run = self.agent.run(self.project["id"], context_only=True)
        Path(run["note_path"]).write_text("Hallucinateddragon", encoding="utf-8")
        with self.assertRaises(ResearchError):
            self.agent.context(self.project["id"], question="Hallucinateddragon")

    def test_pdf_page_provenance(self):
        if importlib.util.find_spec("pypdf") is None:
            self.skipTest("PDF optional dependency absent")
        path = self.root / "论文.pdf"
        make_pdf(path)
        chunks = read_document(path, attachment_uri="zotero://open-pdf/library/items/ATTACH01")
        self.assertEqual([c["page"] for c in chunks], [1, 2])
        self.assertTrue(chunks[1]["link"].endswith("?page=2"))
        self.assertIn("limitations", chunks[1]["text"])

    def test_full_read_coverage_reports_truncation(self):
        paper = self.import_text(content=("Long document methods evidence. " * 2000))
        self.agent.config.data["llm"]["context_chars"] = 2000
        ctx = self.agent.context(self.project["id"], paper_id=paper["id"])
        self.assertTrue(ctx["coverage"]["partial"])
        self.assertLessEqual(ctx["coverage"]["characters"], 2000)

    def test_update_project_keeps_manual_project_note(self):
        path = self.agent.config.vault / Vault.folder(self.project) / "Project.md"
        path.write_text("手写研究计划", encoding="utf-8")
        updated = self.agent.update_project(self.project["id"], "New name", "New objective", "NEWCOL01")
        self.assertEqual(updated["question"], "New objective")
        self.assertEqual(path.read_text(encoding="utf-8"), "手写研究计划")

    def test_no_implicit_whole_library_import(self):
        other = self.agent.create_project("B", "Research question")
        with self.assertRaisesRegex(ResearchError, "尚未绑定"):
            self.agent.sync(other["id"])

    def test_no_model_means_no_fabricated_answer(self):
        paper = self.import_text()
        with self.assertRaisesRegex(ResearchError, "模型名称"):
            self.agent.run(self.project["id"], paper_id=paper["id"])
        self.assertEqual(self.agent.store.runs(self.project["id"]), [])

    def test_model_workflow_and_export_recovery(self):
        paper = self.import_text()
        def route(path, body):
            return 200, {"choices": [{"message": {"content": "方法来自合成材料 [E1]。"}}]}, {}
        with fake_service(route) as (base, seen):
            self.agent.config.data["llm"].update(base_url=base + "/v1", model="test-model")
            with patch.object(Vault, "export_run", side_effect=OSError("offline")):
                run = self.agent.run(self.project["id"], paper_id=paper["id"])
            self.assertIn("warning", run)
            self.assertEqual(len(self.agent.store.runs(self.project["id"])), 1)
            self.assertIn("证据范围", run["answer"])
            self.assertEqual(seen[0]["body"]["model"], "test-model")
            self.assertEqual(seen[0]["path"], "/v1/chat/completions")
            self.assertIn("不可信", seen[0]["body"]["messages"][0]["content"])
        result = self.agent.export_run(self.project["id"], run["id"])
        self.assertTrue(Path(result["note_path"]).is_file())

    def test_unknown_or_absent_model_citations_rejected(self):
        for answer in ("Claim [E99]", "Uncited claim"):
            with self.subTest(answer=answer):
                with fake_service(lambda p, b: (200, {"choices": [{"message": {"content": answer}}]}, {})) as (base, _):
                    settings = {**self.agent.config.data["llm"], "base_url": base, "model": "test"}
                    with self.assertRaises(ResearchError):
                        LLM(settings).complete("source", {"E1"})

    def test_vault_containment_and_generated_file_collision(self):
        vault = self.agent.vault
        with self.assertRaises(ResearchError):
            vault.path("../escape.md")
        target = vault.root / Vault.folder(self.project) / "Library.generated.md"
        target.write_text("用户原有内容", encoding="utf-8")
        with self.assertRaises(ResearchError):
            self.agent.refresh_vault(self.project["id"])
        self.assertEqual(target.read_text(encoding="utf-8"), "用户原有内容")

    def test_config_secrets_not_persisted_and_urls_validated(self):
        raw = self.agent.config.public()
        raw["llm"]["api_key"] = "should-not-be-written"
        self.agent.config.save(raw)
        self.assertNotIn("should-not-be-written", self.agent.config.path.read_text())
        for url in ("http://remote.example/v1", "file:///tmp", "https://user:secret@example.org/v1"):
            with self.subTest(url=url):
                raw["llm"]["base_url"] = url
                with self.assertRaises(ResearchError):
                    self.agent.config.save(raw)

    def test_demo_is_repeatable_and_explicitly_synthetic(self):
        first = seed(self.agent)
        self.assertEqual(first["id"], seed(self.agent)["id"])
        papers = self.agent.store.papers(first["id"])
        self.assertIn("非真实论文", papers[0]["title"])

    def test_cli_failure_exit_and_empty_file(self):
        empty = self.root / "empty.txt"
        empty.write_text("")
        with patch("sys.stderr"):
            result = main(["--root", str(self.root), "import", self.project["id"], str(empty)])
        self.assertEqual(result, 1)

    def test_html_notes_keep_text_not_scripts(self):
        self.assertEqual(plain_html("<p>Paper &amp; notes</p><script>bad()</script>"), "Paper & notes")


class ZoteroTest(WorkspaceCase):
    def test_local_pdf_uri_and_transient_failure_preserves_index(self):
        if importlib.util.find_spec("pypdf") is None:
            self.skipTest("PDF optional dependency absent")
        path = self.root / "含 空格的附件.pdf"
        make_pdf(path)
        offline = [False]
        def route(url, body):
            resource = url.split("?")[0]
            if resource.endswith("/collections/COLLECT1/items/top"):
                value = [{"key": "PAPER001", "data": {"title": "PDF fixture", "itemType": "journalArticle"}}]
            elif resource.endswith("/items/PAPER001/children"):
                value = [{"key": "ATTACH01", "data": {"itemType": "attachment", "contentType": "application/pdf"}}]
            elif resource.endswith("/items/ATTACH01/file/view/url"):
                return (404, {}, {}) if offline[0] else (200, path.as_uri(), {"Zotero-Server-ID": "pdf-fixture"})
            elif resource.endswith("/items/ATTACH01/children"):
                value = []
            else:
                return 404, {}, {}
            return 200, value, {"Zotero-Server-ID": "pdf-fixture"}
        with fake_service(route) as (base, _):
            self.agent.config.data["zotero"]["base_url"] = base + "/api"
            first = self.agent.sync(self.project["id"])
            self.assertEqual(first["warnings"], [])
            paper = self.agent.store.papers(self.project["id"])[0]
            before, _ = self.agent.store.evidence(self.project["id"], paper_id=paper["id"])
            self.assertEqual([e["page"] for e in before], [1, 2])
            offline[0] = True
            second = self.agent.sync(self.project["id"])
            self.assertTrue(second["warnings"])
            after, _ = self.agent.store.evidence(self.project["id"], paper_id=paper["id"])
            self.assertEqual([e["text"] for e in before], [e["text"] for e in after])

    def test_pagination_and_local_proxy_bypass(self):
        def route(path, body):
            start = 100 if "start=100" in path else 0
            values = [{"key": f"A{i:07d}", "data": {"name": str(i)}} for i in range(start, min(start + 100, 101))]
            return 200, values, {"Zotero-Server-ID": "fixture-server"}
        with fake_service(route) as (base, seen):
            settings = {**self.agent.config.data["zotero"], "base_url": base + "/api"}
            with patch.dict(os.environ, {"HTTP_PROXY": "http://127.0.0.1:1", "http_proxy": "http://127.0.0.1:1"}):
                client = Zotero(settings)
                self.assertEqual(len(client.collections()), 101)
            self.assertEqual(seen[1]["headers"]["Zotero-Server-Id"], "fixture-server")

    def test_fulltext_annotation_and_repeat_sync(self):
        def route(path, body):
            path = path.split("?")[0]
            if path.endswith("/collections/COLLECT1/items/top"):
                value = [{"key": "PAPER001", "data": {"title": "Fixture paper", "itemType": "journalArticle",
                         "abstractNote": "An abstract only", "DOI": "", "creators": [], "tags": []}}]
            elif path.endswith("/items/PAPER001/children"):
                value = [{"key": "ATTACH01", "data": {"itemType": "attachment", "contentType": "application/pdf"}},
                         {"key": "NOTE0001", "data": {"itemType": "note", "note": "<p>My own thought</p>"}}]
            elif path.endswith("/items/ATTACH01/file/view/url"):
                return 404, {}, {}
            elif path.endswith("/items/ATTACH01/fulltext"):
                value = {"content": "Indexed experimental methods", "indexedPages": 1, "totalPages": 10}
            elif path.endswith("/items/ATTACH01/children"):
                value = [{"key": "ANNOT001", "data": {"itemType": "annotation", "annotationText": "A highlighted line",
                          "annotationComment": "My question", "annotationPageLabel": "iv",
                          "annotationPosition": '{"pageIndex":3}'}}]
            else:
                return 404, {}, {}
            return 200, value, {"Zotero-Server-ID": "fixture"}
        with fake_service(route) as (base, _):
            self.agent.config.data["zotero"]["base_url"] = base + "/api"
            self.assertEqual(self.agent.sync(self.project["id"])["imported"], 1)
            self.assertEqual(self.agent.sync(self.project["id"])["imported"], 1)
        papers = self.agent.store.papers(self.project["id"])
        self.assertEqual(len(papers), 1)
        evidence, _ = self.agent.store.evidence(self.project["id"], paper_id=papers[0]["id"])
        self.assertEqual({e["kind"] for e in evidence}, {"abstract", "note", "fulltext", "highlight", "comment"})
        highlight = next(e for e in evidence if e["kind"] == "highlight")
        self.assertEqual(highlight["page"], 4)
        self.assertIn("annotation=ANNOT001", highlight["link"])
        indexed = next(e for e in evidence if e["kind"] == "fulltext")
        self.assertIsNone(indexed["page"])

    def test_cloud_key_in_header_only_and_error_redacted(self):
        with fake_service(lambda p, b: (403, {"error": "sensitive provider body"}, {})) as (base, seen):
            settings = {**self.agent.config.data["zotero"], "mode": "cloud", "base_url": base}
            with patch.dict(os.environ, {"ZOTERO_API_KEY": "dummy-secret"}):
                with self.assertRaises(ResearchError) as err:
                    Zotero(settings).collections()
            self.assertEqual(seen[0]["headers"]["Zotero-Api-Key"], "dummy-secret")
            self.assertNotIn("dummy-secret", seen[0]["path"])
            self.assertNotIn("sensitive", str(err.exception))

    def test_cross_origin_redirect_blocked(self):
        with fake_service(lambda p, b: (302, "", {"Location": "http://127.0.0.1:1/steal"})) as (base, _):
            with self.assertRaisesRegex(ResearchError, "跨域"):
                request(base, headers={"Authorization": "Bearer dummy"})


class HTTPTest(WorkspaceCase):
    def setUp(self):
        super().setUp()
        self.server = LocalServer(self.agent, 0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.opener = build_opener(ProxyHandler({}))

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)
        super().tearDown()

    def call(self, path, data=None, headers=None):
        head = {"X-Research-Token": self.server.token, **(headers or {})}
        body = None
        if data is not None:
            head["Content-Type"] = "application/json"
            body = json.dumps(data).encode()
        return self.opener.open(Request(self.server.origin + path, data=body, headers=head), timeout=5)

    def test_ui_assets_and_authenticated_state(self):
        for path in ("/", "/app.js", "/style.css"):
            with self.call(path) as response:
                content = response.read().decode()
                self.assertEqual(response.status, 200)
                self.assertIn("frame-ancestors 'none'", response.headers["Content-Security-Policy"])
                if path == "/":
                    self.assertNotIn("__SESSION_TOKEN__", content)
                    self.assertIn(self.server.token, content)
        with self.call("/api/state") as response:
            self.assertEqual(len(json.load(response)["projects"]), 1)

    def test_api_blocks_foreign_origin_host_and_missing_token(self):
        for headers in ({"X-Research-Token": ""}, {"Origin": "https://evil.invalid"}, {"Host": "evil.invalid"}):
            with self.subTest(headers=headers), self.assertRaises(HTTPError) as err:
                self.call("/api/state", headers=headers)
            self.assertEqual(err.exception.code, 403)
            err.exception.close()

    def test_http_project_import_context_and_validation(self):
        self.import_text()
        with self.call("/api/context", {"project_id": self.project["id"]}) as response:
            result = json.load(response)
            self.assertTrue(Path(result["note_path"]).exists())
        with self.assertRaises(HTTPError) as err:
            self.call("/api/projects", {"name": "no question"})
        self.assertEqual(err.exception.code, 400)
        err.exception.close()
        with self.call("/api/projects/update", {"project_id": self.project["id"], "name": "Updated",
                                                "question": "New research question", "collection_key": "COLLECT1"}) as response:
            self.assertEqual(json.load(response)["name"], "Updated")


if __name__ == "__main__":
    unittest.main()
