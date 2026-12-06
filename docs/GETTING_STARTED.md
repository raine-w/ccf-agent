# 配置与使用指南

面向计算机领域科研的个人开源工作台。项目问题、文献阅读、证据矩阵、实验复现与 Obsidian 笔记在一个本地工作空间中连接。

Python 3.11+。安装：`python -m pip install -e ".[pdf]"`。

演示：`ccf-agent --root .demo demo`，随后 `ccf-agent --root .demo serve --open`。

支持 Zotero 本机/云 API、OpenAI 兼容模型接口与本地 Ollama。仓库、文献库和模型由使用者配置。

当前 v0.2.0，MIT License。参考 [Agentero](https://github.com/poco-ai/Agentero) 的来源与上下文贯通思路，独立实现。

## 工作流

**研究问题 → 项目文献 → 原文与 Agent 伴读 → 方法证据矩阵 → 实验复现 → 项目笔记。**

科研项目是顶层实体。每个项目有方向、阶段、目标会议、Zotero 文献集、阅读状态、笔记、任务与实验；检索和证据选择限定在当前项目。

## 工作台

| 页面 | 已实现能力 |
| --- | --- |
| 项目概览 | 实时统计、研究问题、研究阶段、下一步任务、近期阅读、工具配置状态 |
| 项目文献 | 本地 PDF/Markdown/TXT 导入，Zotero 同步，标题/作者搜索，阅读状态筛选 |
| 阅读工作台 | 原文片段、受控本地 PDF 预览、手动选段、项目/单篇范围、四类阅读模板、带来源问答 |
| 证据矩阵 | 方法、数据集、基线、指标、消融、局限和待核对结论，关联不可变来源快照 |
| 实验复现 | 假设、数据、基线、指标、种子、环境、代码版本、命令文本与实际结果 |
| 项目笔记 | 原生 Markdown 编辑/预览，读取 Obsidian 手写笔记，保存时检测外部修改 |
| 论文发现 | arXiv 计算机分类检索、结果缓存、真实摘要入库，明确区分摘要与全文 |
| 连接设置 | 用户自选 Zotero、Obsidian、兼容模型；检查连接、列模型、设置上下文预算 |

黑白配色、深色导航、白色面板、细边框与灰阶选中态。桌面使用原文/Agent 双栏布局，窄屏改为纵向布局。按钮与状态保留文字说明，不依赖颜色识别。

![项目概览](screenshots/overview.png)

![原文与 Agent 工作区](screenshots/reader.png)

## 安装与试用

Windows PowerShell，在本项目目录执行：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[pdf]"
.\.venv\Scripts\ccf-agent.exe --root .demo demo
.\.venv\Scripts\ccf-agent.exe --root .demo serve --open
```

Linux / macOS：

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[pdf]'
.venv/bin/ccf-agent --root .demo demo
.venv/bin/ccf-agent --root .demo serve --open
```

默认访问 `http://127.0.0.1:8765`。演示使用三个明确标注的合成材料、任务和一项计划中的实验，不含真实论文、虚构测量结果或模型回答。核心文本流程可安装 `pip install -e .`，PDF 扩展按需安装。

建立正式工作空间时去掉 `--root .demo`，执行 `ccf-agent init` 后启动服务。一个工作目录仅运行一个 Web 服务实例，防止重复处理后台任务。

## 连接自己的工具

### Zotero

本机模式：打开 Zotero，在“设置 → 高级”允许本机其他应用与 Zotero 通信；个人库 ID 为 `0`，默认地址 `http://127.0.0.1:23119/api`。创建/编辑项目时读取并选择文献集，然后同步。

云端模式：地址 `https://api.zotero.org`，填写数字用户 ID 或群组 ID；私有库在启动前设置 `ZOTERO_API_KEY`，授权相应文献库的读取权限。

接入只读，不直接操作 Zotero 数据库、不回写标签或笔记。同步添加/更新当前文献集直属条目，不自动删除既有项目文献、不递归子集合。读取本机 PDF 时按页提取；云端使用 Zotero 全文索引，明确标为无页码、可能不完整。未下载附件、解析失败与批注失败单独报告。

### Obsidian

在连接设置中填入仓库路径，或使用默认 `./vault` 建立新文件夹。新文件夹需在 Obsidian 中打开为仓库。

```text
<vault>/ccf-agent/Projects/<project-id>/
  Project.md                    项目首页，可手写
  Library.generated.md          专用生成索引
  Papers/<hash>.md              论文笔记，可手写
  Notes/<id>.md                 项目想法，可在工作台编辑
  Readings/<id>.md              阅读草稿或材料包，保留证据快照
  Exports/research-<id>.md       方法对比与实验记录的导出快照
```

已有 Project/Papers 不自动覆盖。手写笔记会在每次项目级阅读前重新读取；单篇阅读限定论文来源。Readings 与 Exports 不自动成为论文证据。编辑笔记时若 Obsidian 已修改同一文件，拒绝覆盖并保留界面中的编辑内容。

### 模型

填写兼容 `/v1/chat/completions` 的地址与服务端已有模型名。本机 Ollama 示例地址 `http://127.0.0.1:11434/v1`，模型由使用者安装与选择。

远程 Key 通过启动进程环境传入，配置文件只保存环境变量名：

```powershell
$env:CCF_AGENT_API_KEY = '自己的 Key'
ccf-agent serve --open
```

修改环境变量后重启助手。模型列表检测使用 `/models`，服务不支持时可手动填模型名。点击阅读或提问会把证据包发往所配置的服务；导出材料不调用模型。后台任务固定使用提交时的设置，修改连接不会让已提交任务意外切换服务。

## 计算机领域阅读

- **方法精读**：任务、机制、算法/系统假设、复杂度、数据集、基线、指标与消融。
- **复现审查**：代码版本、划分、超参数、种子、硬件、依赖、评价协议、数据泄漏。
- **实验批判**：公平比较、消融充分性、统计重复、泛化、成本、有效性威胁。
- **相关工作**：在项目范围比较问题设定、方法、协议和相互矛盾的结果。

手动选段保存其来源；未选段时按预算从文档不同位置采样，避免只截取开头。关键词问答采用加权词匹配（英文词、中文双字），尚无跨语言 embedding 检索。证据预算以字符计算，不等同于模型 token 上限。

回答引用 `[E1]` 等编号，拒绝不存在的编号或完全没有引用的回答。系统保存证据快照和位置，但不自动证明每个结论都被该证据支持。材料不足时保留为不足。扫描件需 OCR，复杂表格与公式需原文核对。

## 后台任务与实验

阅读、问答、材料导出、Zotero 同步和 arXiv 检索进入本机队列。右上角可查看排队、处理、完成或失败；页面可继续浏览。服务异常结束的未完成任务在重启时标为失败，不伪装成已完成。

实验中的命令仅作为文本记录，**不会执行**。完成状态需要填写实际结果；模型草稿不会自动填充实验测量结果。证据矩阵与实验可导出到 Obsidian。

## CLI

激活虚拟环境后：

```text
ccf-agent init
ccf-agent doctor
ccf-agent collections
ccf-agent create "课题名称" --question "研究问题" --collection ABCD1234
ccf-agent projects
ccf-agent sync PROJECT_ID
ccf-agent import PROJECT_ID "/path/to/paper.pdf"
ccf-agent papers PROJECT_ID
ccf-agent read PROJECT_ID --paper PAPER_ID
ccf-agent context PROJECT_ID --paper PAPER_ID
ccf-agent ask PROJECT_ID --question "retrieval evaluation"
ccf-agent history PROJECT_ID
ccf-agent export PROJECT_ID RUN_ID
```

列表命令返回 ID，CLI 输出 JSON，失败返回非零退出码。未绑定集合时，只有显式 `sync PROJECT_ID --all-library` 才会导入全库。材料包可以交给其他 Agent；首版尚无 ACP/MCP 服务。

## 开发与验证

```text
python -m pip install -e ".[pdf,dev]"
python -m unittest discover -s tests -v
python tools/check_release.py
node --check ccf_agent/web/app.js
node --check ccf_agent/web/icons.js
node --check ccf_agent/web/markdown.js
python -m pip install -e ".[pdf,test-ui]"
python tools/ui_smoke.py --channel msedge
python -m build
python tools/package_smoke.py
python tools/source_archive.py
```

浏览器测试只使用临时工作空间与独立浏览器配置，不操作真实笔记库。Linux CI 安装 Chromium 后使用 `--channel chromium`。开发依赖与浏览器均不是核心运行必需。

实现方案：[项目架构与路线](PROJECT_PLAN.md) · [API 与数据约定](API.md) · [验证记录](VALIDATION.md)。

## 存储与边界

工作目录中 `ccf-agent.json` 保存配置，`.ccf-agent/catalog.sqlite` 保存项目、来源、结构化研究记录与后台任务，笔记写入所选仓库。备份需同时保留数据库、配置、笔记与原文文件。

目前是个人本机工作台：不提供多用户协作、云同步、后台训练、自动投稿或向量服务。会议/期刊名称由用户填写，未内置分级或截止日期。真实 Zotero/模型/Obsidian 应用联调以使用者配置为准。

## 设计参考

参考 [Agentero](https://github.com/poco-ai/Agentero) 的原文与 Agent 并排阅读、透明文件存储和上下文贯通思路；本项目没有复制其源代码或品牌资源。界面按用户指定的黑白方向独立实现。

协议依据：[Zotero 本地 API](https://www.zotero.org/support/dev/web_api/v3/local_api)、[Zotero 全文索引](https://www.zotero.org/support/dev/web_api/v3/fulltext_content)、[Obsidian URI](https://obsidian.md/help/Extending%2BObsidian/Obsidian%2BURI)、[arXiv API](https://info.arxiv.org/help/api/user-manual.html)、[arXiv 速率要求](https://info.arxiv.org/help/api/tou.html)、[Ollama 兼容接口](https://docs.ollama.com/api/openai-compatibility)。

代码以 MIT 许可提供。当前支持从源码安装，公开分发版本以仓库发布记录为准。
