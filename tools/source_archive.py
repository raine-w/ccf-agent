"""Build a shareable source ZIP from an explicit allowlist, excluding personal state."""
from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path


ROOT_FILES = ("README.md", "README.en.md", "LICENSE", "CONTRIBUTING.md", "CHANGELOG.md",
              "pyproject.toml", "MANIFEST.in", "ccf-agent.example.json", ".gitignore",
              ".gitattributes", ".editorconfig")


def source_files(root: Path) -> list[Path]:
    files = [root / name for name in ROOT_FILES]
    for name in ("ccf_agent", "tests", "docs", "tools", ".github"):
        files.extend(p for p in (root / name).rglob("*") if p.is_file()
                     and "__pycache__" not in p.parts and p.suffix != ".pyc")
    return sorted(files)


def main():
    root = Path(__file__).resolve().parents[1]
    files = source_files(root)
    target = root / "dist" / "ccf-agent-0.2.0-source.zip"
    target.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in files:
            resolved = path.resolve()
            if not resolved.is_relative_to(root):
                raise RuntimeError("Source file escapes project directory")
            archive.write(resolved, "ccf-agent/" + path.relative_to(root).as_posix())
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    (target.parent / "source.sha256").write_text(f"{digest}  {target.name}\n", encoding="utf-8")
    print(json.dumps({"archive": target.name, "source_files": len(files), "bytes": target.stat().st_size,
                      "sha256": digest}))


if __name__ == "__main__":
    main()
