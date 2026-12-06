from __future__ import annotations

import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from .config import ResearchError


class SafeRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # API credentials must never follow redirects to another origin or a local file.
        old, new = urlsplit(req.full_url), urlsplit(newurl)
        if (old.scheme, old.netloc) != (new.scheme, new.netloc):
            raise ResearchError("API 返回跨域重定向，已停止请求。请检查服务地址。")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def request(url: str, *, headers: dict | None = None, payload: dict | None = None,
            timeout: int = 20, json_result: bool = True):
    hdr = {"Accept": "application/json", **(headers or {})}
    data = None
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        hdr["Content-Type"] = "application/json"
    parts = urlsplit(url)
    handlers = [SafeRedirect()]
    if parts.hostname in {"localhost", "127.0.0.1", "::1"}:
        handlers.append(ProxyHandler({}))
    try:
        with build_opener(*handlers).open(Request(url, data=data, headers=hdr), timeout=timeout) as res:
            content = res.read(16 * 1024 * 1024 + 1)
            if len(content) > 16 * 1024 * 1024:
                raise ResearchError("API 响应超过 16 MB，请缩小导入批次。")
            text = content.decode("utf-8")
            return (json.loads(text) if json_result else text), dict(res.headers)
    except HTTPError as exc:
        exc.close()
        hints = {401: "请检查 API Key。", 403: "请检查权限；Zotero 本地模式需启用高级设置中的本机通信。",
                 404: "未找到资源，请检查文献库、集合或模型地址。",
                 429: "请求过于频繁，请稍后重试。"}
        raise ResearchError(f"服务返回 HTTP {exc.code}。{hints.get(exc.code, '请稍后重试或检查服务。')}") from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise ResearchError("无法连接服务或请求超时，请确认服务正在运行、地址和网络可用。") from exc
    except (ValueError, UnicodeError) as exc:
        raise ResearchError("服务返回了无法解析的数据。") from exc
