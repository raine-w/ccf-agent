from __future__ import annotations

import json
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

from .config import ResearchError
from .service import ResearchAgent
from .zotero import Zotero
from .domain import vocabulary
from .jobs import Jobs
from .lock import WorkspaceLock
from .arxiv import Arxiv
from .transport import request
import os

WEB = Path(__file__).parent / "web"


class LocalServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, agent: ResearchAgent, port: int = 8765):
        self.agent = agent
        self.token = secrets.token_urlsafe(32)
        self.mutation = threading.Lock()
        self.workspace_lock = WorkspaceLock(agent.store.path.parent / "server.lock")
        try:
            super().__init__(("127.0.0.1", port), Handler)
            self.jobs = Jobs(agent)
        except Exception:
            self.workspace_lock.close()
            raise

    def server_close(self):
        if hasattr(self, "jobs"):
            self.jobs.close()
        super().server_close()
        self.workspace_lock.close()

    @property
    def origin(self) -> str:
        return f"http://127.0.0.1:{self.server_port}"


class Handler(BaseHTTPRequestHandler):
    server: LocalServer

    def setup(self):
        super().setup()
        self.connection.settimeout(30)

    def log_message(self, format, *args):
        pass

    def reply(self, status: int, value, content_type="application/json; charset=utf-8"):
        body = (json.dumps(value, ensure_ascii=False).encode("utf-8")
                if isinstance(value, (dict, list)) else value.encode("utf-8"))
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; "
                         "img-src 'self' data:; connect-src 'self'; frame-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(body)

    def trusted_host(self) -> bool:
        expected = self.server.origin.removeprefix("http://")
        if self.headers.get("Host") != expected:
            self.reply(403, {"error": "请通过终端显示的 127.0.0.1 地址打开工作台。"})
            return False
        return True

    def authorized(self) -> bool:
        if not self.trusted_host():
            return False
        origin = self.headers.get("Origin")
        token = self.headers.get("X-Research-Token", "")
        if (origin and origin != self.server.origin) or not secrets.compare_digest(token, self.server.token):
            self.reply(403, {"error": "请求未获本地工作台授权，请刷新页面。"})
            return False
        return True

    def do_GET(self):
        if not self.trusted_host():
            return
        path = urlsplit(self.path).path
        files = {"/": ("index.html", "text/html; charset=utf-8"),
                 "/app.js": ("app.js", "text/javascript; charset=utf-8"),
                 "/icons.js": ("icons.js", "text/javascript; charset=utf-8"),
                 "/markdown.js": ("markdown.js", "text/javascript; charset=utf-8"),
                 "/style.css": ("style.css", "text/css; charset=utf-8")}
        if path in files:
            filename, mime = files[path]
            content = (WEB / filename).read_text(encoding="utf-8")
            if path == "/":
                content = content.replace("__SESSION_TOKEN__", self.server.token)
            self.reply(200, content, mime)
            return
        if not self.authorized():
            return
        try:
            agent = self.server.agent
            if path == "/api/state":
                self.reply(200, {"projects": agent.store.projects(), "config": agent.config.public(),
                                 "vocabulary": vocabulary(), "jobs": agent.store.jobs()})
            elif path == "/api/jobs":
                self.reply(200, {"jobs": agent.store.jobs()})
            elif path == "/api/paper":
                params = parse_qs(urlsplit(self.path).query)
                project_id, paper_id = params.get("project_id", [""])[0], params.get("paper_id", [""])[0]
                self.reply(200, {"paper": agent.store.paper(project_id, paper_id),
                                 "passages": agent.store.passages(project_id, paper_id)})
            elif path == "/api/note":
                params = parse_qs(urlsplit(self.path).query)
                project_id, relative = params.get("project_id", [""])[0], params.get("path", [""])[0]
                self.reply(200, agent.vault.document(agent.store.project(project_id), relative))
            elif path == "/api/document":
                params = parse_qs(urlsplit(self.path).query)
                target = agent.document_file(params.get("project_id", [""])[0], params.get("paper_id", [""])[0])
                self.send_response(200)
                self.send_header("Content-Type", "application/pdf")
                self.send_header("Content-Length", str(target.stat().st_size))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                with target.open("rb") as file:
                    for part in iter(lambda: file.read(65536), b""):
                        self.wfile.write(part)
            elif path.startswith("/api/projects/"):
                project_id = path.removeprefix("/api/projects/")
                self.reply(200, agent.project_view(project_id))
            else:
                self.reply(404, {"error": "未找到接口。"})
        except ResearchError as exc:
            self.reply(400, {"error": str(exc)})
        except (OSError, UnicodeError):
            self.reply(400, {"error": "无法读取所选文档或文件编码无效。"})

    def do_POST(self):
        if not self.authorized():
            return
        if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
            self.reply(415, {"error": "请求必须使用 JSON。"})
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 1024 * 1024:
                self.reply(413, {"error": "请求为空或过大。"})
                return
            data = json.loads(self.rfile.read(size).decode("utf-8"))
            if not isinstance(data, dict):
                raise ResearchError("请求须为对象。")
        except (ValueError, UnicodeError, ResearchError) as exc:
            self.reply(400, {"error": str(exc) if isinstance(exc, ResearchError) else "JSON 格式无效。"})
            return
        if not self.server.mutation.acquire(blocking=False):
            self.reply(409, {"error": "上一个操作尚未结束，请稍候。"})
            return
        try:
            agent, path = self.server.agent, urlsplit(self.path).path
            project_id = data.get("project_id", "")
            if path == "/api/config":
                result = agent.config.save(data)
            elif path == "/api/projects":
                result = agent.create_project(data["name"], data["question"], data.get("collection_key", ""),
                                              **{k: data[k] for k in ("area", "phase", "venue") if k in data})
            elif path == "/api/projects/update":
                result = agent.update_project(project_id, data["name"], data["question"], data.get("collection_key", ""),
                                              **{k: data[k] for k in ("area", "phase", "venue") if k in data})
            elif path == "/api/jobs":
                result = self.server.jobs.submit(data["action"], data)
            elif path == "/api/paper/review":
                result = agent.store.review_paper(project_id, data["paper_id"], data["status"], data.get("profile"))
            elif path == "/api/tasks":
                result = agent.store.save_task(project_id, data["title"], data.get("status", "todo"), data.get("id", ""))
            elif path == "/api/experiments":
                result = agent.store.save_experiment(project_id, data, data.get("id", ""))
            elif path == "/api/notes":
                result = agent.save_note(project_id, data["content"], data.get("path", ""), data.get("revision", ""))
            elif path == "/api/research-export":
                result = agent.export_research(project_id)
            elif path == "/api/arxiv/collect":
                result = Arxiv(agent.store).collect(project_id, data["arxiv_id"])
                result["note"] = agent.refresh_vault(project_id)
            elif path == "/api/model-check":
                llm = agent.config.data["llm"]
                headers = {"Authorization": "Bearer " + os.environ[llm["api_key_env"]]} if os.getenv(llm["api_key_env"]) else {}
                response, _ = request(llm["base_url"] + "/models", headers=headers)
                result = {"models": [m["id"] for m in response.get("data", []) if isinstance(m, dict) and "id" in m]}
            elif path == "/api/collections":
                result = {"collections": Zotero(agent.config.data["zotero"]).collections()}
            elif path == "/api/doctor":
                result = agent.doctor()
            elif path == "/api/sync":
                result = agent.sync(project_id)
            elif path == "/api/import":
                result = agent.import_file(project_id, data["path"], data.get("title", ""))
            elif path in {"/api/read", "/api/ask", "/api/context"}:
                if path == "/api/ask" and not data.get("question", "").strip():
                    raise ResearchError("请输入想了解的研究问题。")
                result = agent.run(project_id, question=data.get("question", ""),
                                   paper_id=data.get("paper_id") or None, context_only=path == "/api/context",
                                   template=data.get("template", "reading"))
            elif path == "/api/export":
                result = agent.export_run(project_id, data["run_id"])
            elif path == "/api/vault":
                result = agent.refresh_vault(project_id)
            else:
                self.reply(404, {"error": "未找到接口。"})
                return
            self.reply(200, result)
        except ResearchError as exc:
            self.reply(400, {"error": str(exc)})
        except (KeyError, TypeError, AttributeError, ValueError):
            self.reply(400, {"error": "请求字段缺失或格式无效。"})
        except OSError:
            self.reply(400, {"error": "无法读写所选文件或仓库，请检查路径与权限。"})
        except Exception:
            self.reply(500, {"error": "本地操作失败。请使用 CLI 检查项目状态。"})
        finally:
            self.server.mutation.release()
