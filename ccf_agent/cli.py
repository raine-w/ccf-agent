from __future__ import annotations

import argparse
import json
import sys
import webbrowser
from pathlib import Path

from . import __version__
from .config import ResearchError
from .demo import seed
from .server import LocalServer
from .service import ResearchAgent
from .zotero import Zotero


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description="ccf-agent — 面向科研项目的本地研究助手")
    root.add_argument("--version", action="version", version=__version__)
    root.add_argument("--root", type=Path, default=Path.cwd(), help="配置与数据库所在目录")
    commands = root.add_subparsers(dest="command", required=True)
    commands.add_parser("init", help="生成配置文件")
    commands.add_parser("doctor", help="检查本地连接")
    commands.add_parser("collections", help="列出 Zotero 文献集")
    commands.add_parser("projects", help="列出科研项目")
    commands.add_parser("demo", help="创建合成演示材料，不调用模型")
    create = commands.add_parser("create", help="创建科研项目")
    create.add_argument("name")
    create.add_argument("--question", required=True)
    create.add_argument("--collection", default="")
    update = commands.add_parser("update", help="修改项目目标或绑定文献集")
    update.add_argument("project_id")
    update.add_argument("--name", required=True)
    update.add_argument("--question", required=True)
    update.add_argument("--collection", default="")
    for name in ("sync", "papers", "history", "vault"):
        sub = commands.add_parser(name)
        sub.add_argument("project_id")
        if name == "sync":
            sub.add_argument("--all-library", action="store_true", help="明确导入整个文献库")
    local = commands.add_parser("import", help="导入本地 PDF、Markdown 或 TXT")
    local.add_argument("project_id")
    local.add_argument("path")
    local.add_argument("--title", default="")
    for name in ("read", "ask", "context"):
        sub = commands.add_parser(name)
        sub.add_argument("project_id")
        sub.add_argument("--paper", default=None)
        sub.add_argument("--question", default="", required=name == "ask")
    export = commands.add_parser("export")
    export.add_argument("project_id")
    export.add_argument("run_id")
    serve = commands.add_parser("serve", help="打开本地科研工作台")
    serve.add_argument("--port", type=int, default=8765)
    serve.add_argument("--open", action="store_true")
    return root


def main(argv=None) -> int:
    args = parser().parse_args(argv)
    try:
        agent = ResearchAgent(args.root)
        command = args.command
        if command == "serve":
            if not 0 <= args.port <= 65535:
                raise ResearchError("端口必须在 0 到 65535 之间。")
            with LocalServer(agent, args.port) as server:
                print(f"ccf-agent工作台：{server.origin}\n按 Ctrl+C 结束。", flush=True)
                if args.open:
                    webbrowser.open(server.origin)
                try:
                    server.serve_forever()
                except KeyboardInterrupt:
                    pass
            return 0
        if command == "init":
            if not agent.config.path.exists():
                agent.config.save(agent.config.data)
            result = agent.config.public()
        elif command == "doctor":
            result = agent.doctor()
        elif command == "collections":
            result = Zotero(agent.config.data["zotero"]).collections()
        elif command == "projects":
            result = agent.store.projects()
        elif command == "demo":
            result = seed(agent)
        elif command == "create":
            result = agent.create_project(args.name, args.question, args.collection)
        elif command == "update":
            result = agent.update_project(args.project_id, args.name, args.question, args.collection)
        elif command == "sync":
            result = agent.sync(args.project_id, all_library=args.all_library)
        elif command == "papers":
            result = agent.store.papers(args.project_id)
        elif command == "history":
            result = agent.store.runs(args.project_id)
        elif command == "vault":
            result = agent.refresh_vault(args.project_id)
        elif command == "import":
            result = agent.import_file(args.project_id, args.path, args.title)
        elif command in {"read", "ask", "context"}:
            if command == "ask" and not args.question.strip():
                raise ResearchError("问题不能为空。")
            result = agent.run(args.project_id, question=args.question, paper_id=args.paper,
                               context_only=command == "context")
        elif command == "export":
            result = agent.export_run(args.project_id, args.run_id)
        else:
            raise ResearchError("未知命令。")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (ResearchError, OSError) as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
