<p align="center">
  <img src="docs/assets/logo.svg" width="72" height="72" alt="ccf-agent logo">
</p>

<h1 align="center">ccf-agent</h1>

<p align="center">面向计算机领域的个人科研工作台<br>让研究问题、论文证据与实验记录保持连贯。</p>

<p align="center">
  <img alt="Python 3.11 or newer" src="https://img.shields.io/badge/Python-3.11%2B-222222?logo=python&logoColor=white">
  <a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/License-MIT-222222"></a>
  <a href="CHANGELOG.md"><img alt="Preview v0.2.0" src="https://img.shields.io/badge/Preview-v0.2.0-555555"></a>
</p>

<p align="center"><b>简体中文</b> · <a href="README.en.md">English</a></p>

ccf-agent 将 **Zotero 文献、原文阅读、Agent 问答、证据矩阵、实验复现和 Obsidian 笔记** 串成按科研项目组织的工作流。你选择文献库、笔记仓库和模型，研究资料保存在自己的工作空间。

**研究问题 → 收集文献 → 阅读与证据 → 方法对比 → 实验复现 → 项目笔记**

![ccf-agent 项目概览](docs/screenshots/overview.png)

## 为什么使用 ccf-agent

- **以项目为中心**：记录研究问题、方向、阶段与下一步行动，文献和检索范围按项目隔离。
- **边读边讨论**：原文与 Agent 并排，支持选择证据、单篇/项目问答，以及方法精读、复现审查、实验批判和相关工作四类模板。
- **从结论回到原文**：保存来源类型、页码或位置及证据快照，区分摘要、论文原文和个人笔记。
- **面向计算机科研**：结构化比较方法、数据集、基线、指标、消融和局限，记录环境、种子及实际实验结果。
- **接入现有工具**：Zotero 本机/云 API、Obsidian Markdown、OpenAI 兼容服务与本地 Ollama。
- **保持轻量**：Python + SQLite + 原生前端，无需 Docker、前端构建或独立数据库服务；PDF 解析按需安装。

<details>
<summary>查看原文与 Agent 双栏工作区</summary>

![ccf-agent 阅读工作台](docs/screenshots/reader.png)

</details>

## 快速开始

需要 **Python 3.11+**。下载本仓库，或克隆你要使用的 ccf-agent 仓库后，在项目根目录打开终端。

### Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[pdf]"
.\.venv\Scripts\ccf-agent.exe --root .demo demo
.\.venv\Scripts\ccf-agent.exe --root .demo serve --open
```

### macOS / Linux

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[pdf]'
.venv/bin/ccf-agent --root .demo demo
.venv/bin/ccf-agent --root .demo serve --open
```

默认打开 **[http://127.0.0.1:8765](http://127.0.0.1:8765)**。演示不需要 API Key，使用明确标注的合成文档与实验计划；点击“导出材料”即可体验完整的笔记保存流程。生成 AI 阅读卡或提问前，需要在“连接设置”中配置模型。

正式使用时，去掉 `--root .demo` 并执行 `init`、`serve --open`，再创建自己的科研项目。仅处理 Markdown/TXT 时可安装 `pip install -e .`。

## 连接你的工具

| 工具 | 接入方式 | 需要配置 |
| --- | --- | --- |
| Zotero 本机 | 只读本地 API | 在 Zotero 高级设置允许本机通信，个人库 ID 为 `0` |
| Zotero 云端 | API v3，支持个人库/群组库 | 数字库 ID，私有库通过 `ZOTERO_API_KEY` 提供读取 Key |
| Obsidian | 原生 Markdown 文件与 URI | 选择仓库路径；新文件夹需在 Obsidian 中打开为仓库 |
| 本地模型 | Ollama 的兼容接口 | 本机服务地址、已安装模型名 |
| 远程模型 | `/v1/chat/completions` 兼容接口 | 服务地址、模型名、`CCF_AGENT_API_KEY` 环境变量 |

配置文件只保存环境变量名。阅读和提问会将证据包发送至你配置的模型服务；材料导出不调用模型。详见 [配置与使用指南](docs/GETTING_STARTED.md)。

## 工作空间

```text
<工作目录>/
  ccf-agent.json                  # 连接配置（不提交到 Git）
  .ccf-agent/catalog.sqlite       # 项目、来源、阅读、实验和任务

<Obsidian 仓库>/ccf-agent/Projects/<项目 ID>/
  Project.md                     # 项目首页
  Papers/                        # 论文笔记
  Notes/                         # 个人研究想法
  Readings/                      # 阅读草稿与证据快照
  Exports/                       # 方法矩阵和实验记录导出
```

已有手写内容保留；网页保存笔记时检测外部修改。原文文件不会被移动或复制，备份时应同时保留数据库、配置、笔记和原文。

## 当前状态

**v0.2.0 为预览版本**。已经实现项目管理、文献同步/导入、选段阅读、证据矩阵、实验记录、笔记编辑、arXiv 摘要发现及后台任务。

- 已有 **38 项后端测试**与 **12 类浏览器交互检查**通过的本地记录，详见 [验证记录](docs/VALIDATION.md)。GitHub Actions 的执行状态以仓库运行结果为准。
- Zotero 接入为只读；同步不递归子文献集、不自动删除已有项目文献。
- 云端全文索引不提供可靠页码；扫描 PDF 需先 OCR，复杂公式和表格应核对原文。
- 检索采用加权关键词匹配；长文按字符预算选段，尚无完整章节解析或跨语言语义检索。
- 引用编号检查保证来源可追溯，不代替结论的人工核验。
- 实验命令仅作文本记录。暂不提供 ACP/MCP、多用户协作、云同步或自动训练。

## 文档与参与

| 入口 | 内容 |
| --- | --- |
| [配置与使用](docs/GETTING_STARTED.md) | 安装、连接、阅读模板、CLI 和数据保留 |
| [项目方案与路线](docs/PROJECT_PLAN.md) | 产品定位、架构和后续里程碑 |
| [本地 API](docs/API.md) | 请求、项目边界和数据约定 |
| [贡献指南](CONTRIBUTING.md) | 开发环境、测试与提交说明 |
| [版本记录](CHANGELOG.md) | 已实现的版本变化 |
| [上传到 GitHub](docs/PUBLISHING.md) | 远端设置、首次推送与发布包 |

欢迎通过 Issue 提交可复现的问题或具体的科研使用场景，通过 Pull Request 参与改进。

## 致谢与许可

设计参考 [Agentero](https://github.com/poco-ai/Agentero) 的原文与 Agent 并排阅读、透明存储及上下文贯通思路。ccf-agent 独立实现，未复制其源代码或品牌资源。

本项目采用 [MIT License](LICENSE)。文献、模型与外部服务的使用遵循各自的条款。
