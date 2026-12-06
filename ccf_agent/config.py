from __future__ import annotations

import json
import os
import tempfile
from copy import deepcopy
from pathlib import Path
from urllib.parse import urlsplit

DEFAULTS = {
    "vault": "./vault",
    "zotero": {"mode": "local", "base_url": "http://127.0.0.1:23119/api",
               "library_type": "users", "library_id": "0", "api_key_env": "ZOTERO_API_KEY"},
    "llm": {"base_url": "http://127.0.0.1:11434/v1", "model": "",
            "api_key_env": "CCF_AGENT_API_KEY", "context_chars": 24000, "timeout": 180},
}


class ResearchError(Exception):
    """An actionable error safe to show without credentials or response bodies."""


def validate_url(value: str, *, local_only: bool = False) -> str:
    parts = urlsplit(value)
    loopback = parts.hostname in {"localhost", "127.0.0.1", "::1"}
    if parts.username or parts.password or parts.query or parts.fragment or not parts.hostname:
        raise ResearchError("服务地址须为完整 URL，不能包含密码、查询参数或片段。")
    if parts.scheme != "https" and not (parts.scheme == "http" and loopback):
        raise ResearchError("远程服务必须使用 HTTPS；本地服务可使用 HTTP。")
    if local_only and not loopback:
        raise ResearchError("Zotero 本地模式只允许连接本机地址。")
    try:
        parts.port
    except ValueError as exc:
        raise ResearchError("服务端口无效。") from exc
    return value.rstrip("/")


def atomic_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".ra-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(content)
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


class Config:
    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        self.path = self.root / "ccf-agent.json"
        self.data = deepcopy(DEFAULTS)
        if self.path.exists():
            try:
                self.data = self.validate(json.loads(self.path.read_text(encoding="utf-8")))
            except (ValueError, TypeError, AttributeError) as exc:
                raise ResearchError("配置文件格式无效，请参考 ccf-agent.example.json。") from exc

    @staticmethod
    def validate(raw: dict) -> dict:
        if not isinstance(raw, dict):
            raise ResearchError("配置须为 JSON 对象。")
        result = deepcopy(DEFAULTS)
        for section in ("zotero", "llm"):
            value = raw.get(section, {})
            if not isinstance(value, dict):
                raise ResearchError(f"{section} 配置须为对象。")
            for key in result[section]:
                if key in value:
                    result[section][key] = value[key]
        result["vault"] = raw.get("vault", result["vault"])
        if not isinstance(result["vault"], str) or not result["vault"].strip():
            raise ResearchError("请选择 Obsidian 仓库路径。")
        z, llm = result["zotero"], result["llm"]
        if z["mode"] not in {"local", "cloud"} or z["library_type"] not in {"users", "groups"}:
            raise ResearchError("Zotero 模式或文献库类型无效。")
        z["library_id"] = str(z["library_id"])
        if not z["library_id"].isdigit() or (z["mode"] == "cloud" and z["library_id"] == "0"):
            raise ResearchError("云端模式需要实际的数字用户 ID 或群组 ID。")
        for obj in (z, llm):
            if not all(isinstance(obj[k], str) for k in ("base_url", "api_key_env")):
                raise ResearchError("服务地址和环境变量名须为文本。")
            if not obj["api_key_env"].isidentifier():
                raise ResearchError("API Key 环境变量名无效。")
        z["base_url"] = validate_url(z["base_url"], local_only=z["mode"] == "local")
        if z["mode"] == "cloud" and urlsplit(z["base_url"]).netloc != "api.zotero.org":
            raise ResearchError("Zotero 云端模式使用 https://api.zotero.org。")
        llm["base_url"] = validate_url(llm["base_url"])
        if not isinstance(llm["model"], str):
            raise ResearchError("模型名须为文本。")
        if not isinstance(llm["context_chars"], int) or not 2000 <= llm["context_chars"] <= 200000:
            raise ResearchError("上下文字符预算须在 2000 到 200000 之间。")
        if not isinstance(llm["timeout"], int) or not 1 <= llm["timeout"] <= 600:
            raise ResearchError("模型超时须在 1 到 600 秒之间。")
        return result

    @property
    def vault(self) -> Path:
        target = Path(self.data["vault"]).expanduser()
        return (target if target.is_absolute() else self.root / target).resolve()

    def save(self, raw: dict) -> dict:
        self.data = self.validate(raw)
        atomic_text(self.path, json.dumps(self.data, ensure_ascii=False, indent=2) + "\n")
        return self.public()

    def public(self) -> dict:
        # Persist only environment variable names, never API keys.
        result = deepcopy(self.data)
        result["key_status"] = {s: bool(os.getenv(result[s]["api_key_env"])) for s in ("zotero", "llm")}
        result["resolved_vault"] = str(self.vault)
        return result
