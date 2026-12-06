"""Verify a built wheel without importing the source tree or changing the Python environment."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path


def main():
    project = Path(__file__).resolve().parents[1]
    wheel = sorted((project / "dist").glob("*.whl"))[-1]
    with zipfile.ZipFile(wheel) as archive:
        names = archive.namelist()
        for asset in ("index.html", "app.js", "style.css", "icons.js", "markdown.js"):
            assert f"ccf_agent/web/{asset}" in names, asset
        assert not any("catalog.sqlite" in n or "ccf-agent.json" in n or ".demo/" in n for n in names)
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary)
            archive.extractall(target / "installed")
            script = target / "verify.py"
            script.write_text('''import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent / "installed"))
from ccf_agent.service import ResearchAgent
from ccf_agent.demo import seed
from ccf_agent.server import WEB
assert "installed" in str(WEB)
assert all((WEB / p).is_file() for p in ("index.html", "app.js", "style.css", "icons.js", "markdown.js"))
agent = ResearchAgent(Path(__file__).parent / "workspace")
project = seed(agent)
run = agent.run(project["id"], context_only=True)
assert Path(run["note_path"]).is_file()
assert run["evidence"]
print(json.dumps({"wheel_import": True, "web_assets": True, "context_export": True}))
''', encoding="utf-8")
            subprocess.run([sys.executable, "-I", str(script)], cwd=target, check=True)
    print(json.dumps({"wheel": wheel.name, "files": len(names), "private_data_included": False}))


if __name__ == "__main__":
    main()
