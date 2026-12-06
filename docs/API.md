# 本地接口与数据约定

服务只绑定 `127.0.0.1`。静态页面注入会话 token，API 通过 `X-Research-Token` 头校验；同时核验 Host 与 Origin，不开放跨来源访问。此接口面向本机个人使用，不作为公网部署服务。

## 读取

| 接口 | 返回 |
| --- | --- |
| `GET /api/state` | 项目列表、公开配置（不含 Key）、领域枚举、任务 |
| `GET /api/projects/{id}` | 项目、论文、阅读、任务、实验与笔记目录 |
| `GET /api/paper?project_id=…&paper_id=…` | 项目范围内论文与来源片段 |
| `GET /api/note?project_id=…&path=…` | 允许编辑的 Markdown 内容与 revision |
| `GET /api/document?project_id=…&paper_id=…` | 经项目验证的本地 PDF 二进制 |
| `GET /api/jobs` | 最近后台任务 |

PDF 不接受任意磁盘路径，只有已导入当前项目的 PDF 可预览。前端使用认证请求获取 Blob，不在 URL 中传播 token。

## 写入与任务

POST 使用 JSON；字段格式、大小与项目归属均在后端检查。

| 接口 | 主要字段与效果 |
| --- | --- |
| `/api/projects` | name、question、collection_key、area、phase、venue，创建项目 |
| `/api/projects/update` | project_id 与上述字段，更新研究目标 |
| `/api/import` | project_id、path、title，提取本地原文 |
| `/api/paper/review` | project_id、paper_id、status、profile，保存方法与来源快照 |
| `/api/tasks` | project_id、title、status，可附 id 更新任务 |
| `/api/experiments` | project_id、title、状态及实验字段，可附 id 更新 |
| `/api/notes` | project_id、path、content、revision；无 path 创建 Notes 新文件 |
| `/api/research-export` | project_id，导出方法矩阵与实验快照 |
| `/api/jobs` | action、project_id 与任务参数，立即返回排队任务 |
| `/api/arxiv/collect` | project_id、arxiv_id，仅可采集已检索缓存中的条目 |
| `/api/config` | vault、zotero、llm，保存端点与环境变量名 |
| `/api/collections` | 读取 Zotero 集合 |
| `/api/model-check` | 使用已保存模型服务的 models 接口 |
| `/api/doctor` | 连接与可选依赖检查 |

后台 action：read、ask、context、sync、discover。阅读参数：paper_id、question、template、source_ids。手动 source_ids 必须属于所选项目论文；项目级阅读可不指定 paper_id。template 为 reading、reproduction、critique、synthesis。

## 数据保留

`.ccf-agent/catalog.sqlite` 使用 schema version 2，启动时添加缺失字段，保留已有表数据。项目与论文通过关联表连接，方法记录与阅读状态按关联保存。实验及任务通过项目外键关联；所有更新同时匹配对象 ID 与项目 ID。

`Library.generated.md` 允许刷新；Project/Papers 首次写入后归使用者维护。网页编辑 Notes 使用 revision 检测外部修改；Readings 与 Exports 是独立快照。Zotero 同步不删除项目中已有论文。

模型引用编号校验是结构检查；来源存在不构成语义正确性的证明。用户笔记、批注评论与论文原文的来源类型分别记录。
