"""Check public source files, documentation links, YAML, and optionally staged Git blobs."""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path
from urllib.parse import unquote, urlsplit

import yaml

from source_archive import source_files

ROOT = Path(__file__).resolve().parents[1]
TEXT_TYPES = {".py", ".md", ".toml", ".json", ".yml", ".yaml", ".svg", ".html", ".css", ".js", ".in"}
SECRET = re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{50,}|sk-(?:proj-)?[A-Za-z0-9_-]{24,})\b|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")
PRIVATE_PATH = re.compile(r"[A-Za-z]:[\\/]Users[\\/][^\s\"'<>]+")


def git(*args: str) -> bytes:
    result = subprocess.run(["git", "-c", f"safe.directory={ROOT.as_posix()}", *args],
                            cwd=ROOT, check=True, capture_output=True)
    return result.stdout


def check_text(relative: str, raw: bytes) -> None:
    path = Path(relative)
    if path.suffix.lower() not in TEXT_TYPES and path.name not in {"LICENSE", ".gitignore", ".gitattributes", ".editorconfig"}:
        return
    text = raw.decode("utf-8")
    if SECRET.search(text):
        raise ValueError(f"Possible credential material in {relative}; content withheld")
    if PRIVATE_PATH.search(text):
        raise ValueError(f"Personal Windows path in {relative}; content withheld")


def check_links(path: Path, text: str) -> int:
    links = re.findall(r"!?\[[^\]]*\]\(([^\s)]+)(?:\s+[^)]*)?\)", text)
    links += re.findall(r'(?:src|href)="([^\"]+)"', text)
    checked = 0
    for value in links:
        parts = urlsplit(value)
        if parts.scheme or parts.netloc or not parts.path:
            continue
        target = (path.parent / unquote(parts.path)).resolve()
        if not target.is_relative_to(ROOT) or not target.exists():
            raise ValueError(f"Broken local link in {path.relative_to(ROOT)}: {value}")
        checked += 1
    return checked


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--staged", action="store_true", help="Also inspect actual staged Git blobs")
    args = parser.parse_args()
    files = source_files(ROOT)
    allowed = {p.relative_to(ROOT).as_posix() for p in files}
    links = 0
    yaml_count = 0
    for path in files:
        if not path.is_file() or not path.resolve().is_relative_to(ROOT):
            raise ValueError(f"Missing or escaping release source: {path.name}")
        check_text(path.relative_to(ROOT).as_posix(), path.read_bytes())
        if path.suffix == ".md":
            links += check_links(path, path.read_text(encoding="utf-8"))
        if path.suffix in {".yml", ".yaml"}:
            document = yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
            if not isinstance(document, dict):
                raise ValueError(f"Invalid YAML object: {path.name}")
            if path.parent.name == "workflows" and not {"name", "on", "jobs"}.issubset(document):
                raise ValueError(f"Incomplete workflow: {path.name}")
            yaml_count += 1
    metadata = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    sys.path.insert(0, str(ROOT))
    from ccf_agent import __version__
    from ccf_agent.config import Config
    assert metadata["project"]["version"] == __version__, "Version mismatch"
    Config.validate(json.loads((ROOT / "ccf-agent.example.json").read_text(encoding="utf-8")))
    staged = []
    if args.staged:
        staged = [name.decode("utf-8") for name in git("diff", "--cached", "--name-only", "-z", "--diff-filter=ACMR").split(b"\0") if name]
        if not staged:
            raise ValueError("No staged source files to inspect")
        for name in staged:
            if name not in allowed:
                raise ValueError(f"Unexpected file in Git index: {name}")
            check_text(name, git("show", f":{name}"))
        git("diff", "--cached", "--check")
    print(json.dumps({"public_files": len(files), "local_links": links, "yaml_files": yaml_count,
                      "version": __version__, "staged_files": len(staged), "checks": "passed"}))


if __name__ == "__main__":
    main()
