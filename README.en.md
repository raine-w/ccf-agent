<p align="center"><img src="docs/assets/logo.svg" width="72" height="72" alt="ccf-agent logo"></p>

<h1 align="center">ccf-agent</h1>

<p align="center">A local-first research workspace for computer science.<br>Keep research questions, paper evidence, and experiment records connected.</p>

<p align="center"><a href="README.md">简体中文</a> · <b>English</b></p>

ccf-agent connects **Zotero, paper reading, evidence-grounded conversations, method comparisons, reproduction records, and Obsidian notes** around individual research projects. Choose your own library, vault, and model provider.

**Question → Literature → Reading & evidence → Method comparison → Reproduction → Notes**

![Project overview](docs/screenshots/overview.png)

## Features

- Project-scoped literature, research questions, stages, tasks, and reading history.
- Side-by-side source reading and Agent conversations, with manual passage selection and source snapshots.
- Computer science reading templates for methods, reproducibility, experimental critique, and related work.
- Structured comparisons of methods, datasets, baselines, metrics, ablations, and limitations.
- Experiment records for hypotheses, environments, seeds, commands, and actual results. Commands are never executed.
- Read-only Zotero local/cloud APIs, native Obsidian Markdown, OpenAI-compatible model services, and local Ollama.
- A monochrome interface with desktop and mobile layouts. No Docker, frontend build step, or standalone database server required.

<details>
<summary>Reading workspace</summary>

![Reading workspace](docs/screenshots/reader.png)

</details>

## Quick start

Requires **Python 3.11+**. Download or clone the repository, then open a terminal in its root directory.

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[pdf]"
.\.venv\Scripts\ccf-agent.exe --root .demo demo
.\.venv\Scripts\ccf-agent.exe --root .demo serve --open
```

macOS / Linux:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[pdf]'
.venv/bin/ccf-agent --root .demo demo
.venv/bin/ccf-agent --root .demo serve --open
```

Open **[http://127.0.0.1:8765](http://127.0.0.1:8765)**. The demo uses explicitly synthetic documents and experiment plans. It does not fabricate published papers, measurements, or model responses. Export a reading packet without configuring a model; configure a model before generating a reading card or asking questions.

For a regular workspace, omit `--root .demo`, run `init` and `serve --open`, then create your project. Use `pip install -e .` if you only need Markdown/TXT support.

## Connections

| Tool | Configuration |
| --- | --- |
| Local Zotero | Enable communication with local applications in Zotero settings; personal library ID is `0` |
| Cloud Zotero | Numeric user/group ID; `ZOTERO_API_KEY` for a private library |
| Obsidian | Choose a vault path; open newly created folders as vaults in Obsidian |
| Local Ollama | Local compatible API URL and an installed model name |
| Hosted models | A `/v1/chat/completions` compatible service, model name, and `CCF_AGENT_API_KEY` |

Credentials are read from environment variables. Reading and questions send selected evidence to your configured provider. Packet export makes no model request. Most of the interface and documentation are currently in Chinese.

## Data and limits

Configuration lives in `ccf-agent.json`; SQLite state lives in `.ccf-agent/`. Notes are Markdown files in the selected vault. Imported source files are left in place. Back up configuration, state, notes, and source documents together.

**v0.2.0 is a preview.** Local validation records cover 38 backend tests and 12 browser workflow checks; GitHub Actions results depend on the actual repository runs.

- Zotero integration is read-only. Collection sync does not recurse or automatically remove project papers.
- Cloud full-text indexes have no reliable page mapping. Scanned PDFs require OCR; complex layouts need source review.
- Retrieval uses weighted keywords, not cross-language embeddings. Long documents are sampled within a character budget.
- Citation ID validation does not prove that every claim is supported by its cited source.
- No ACP/MCP server, multi-user collaboration, cloud sync, or automatic experiment execution yet.
- Real account/provider integration remains user-configured; tests use fixtures and temporary workspaces.

## Documentation and development

- [Setup and usage (Chinese)](docs/GETTING_STARTED.md)
- [Architecture and roadmap (Chinese)](docs/PROJECT_PLAN.md)
- [API reference (Chinese)](docs/API.md)
- [Validation record (Chinese)](docs/VALIDATION.md)
- [Contributing](CONTRIBUTING.md)
- [Changelog](CHANGELOG.md)

```text
python -m pip install -e ".[pdf,dev]"
python -m unittest discover -s tests -v
python tools/check_release.py
python -m build
python tools/package_smoke.py
```

Browser QA is optional: install `.[pdf,test-ui]`, then run `python tools/ui_smoke.py --channel msedge`, or install Playwright Chromium and use `--channel chromium`.

## Acknowledgments and license

Inspired by [Agentero](https://github.com/poco-ai/Agentero)'s connected source-reading and Agent workflow. This is an independent implementation without copied upstream code or brand assets.

Released under the [MIT License](LICENSE). Papers, models, and external services retain their own terms.
