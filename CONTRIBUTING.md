# Contributing to ccf-agent

欢迎改进科研项目、阅读、证据整理和复现记录的实际工作流。提交问题或改动时，请说明具体场景、当前行为与期望行为。

## 开发环境

Python 3.11+；使用项目虚拟环境。下列命令假定虚拟环境已激活：

```text
python -m pip install -e ".[pdf,dev]"
python -m unittest discover -s tests -v
python tools/check_release.py
```

前端为原生 ES Modules，无需安装 npm 依赖。若安装了 Node，可检查全部模块语法：

```text
node --check ccf_agent/web/app.js
node --check ccf_agent/web/icons.js
node --check ccf_agent/web/markdown.js
```

启动合成演示：

```text
ccf-agent --root .demo demo
ccf-agent --root .demo serve --open
```

## 浏览器与打包检查

```text
python -m pip install -e ".[pdf,test-ui]"
python tools/ui_smoke.py --channel msedge
```

未安装 Edge 时，可安装 Playwright Chromium 并测试：

```text
python -m playwright install chromium
python tools/ui_smoke.py --channel chromium
```

打包：

```text
python -m build
python tools/package_smoke.py
python tools/source_archive.py
```

UI 检查在临时目录中运行，截图输出到已忽略的 `.qa-ui/`。`docs/screenshots/` 中的公开截图只使用合成演示数据。

## 提交约定

1. 从 `main` 创建自己的分支，聚焦一个可描述的问题。
2. 行为或接口变化应补充相应测试；文档修改检查本地链接与示例命令。
3. 使用合成材料、临时目录和模拟服务，不提交真实论文库、私人笔记或凭据。
4. 遵循 `.editorconfig` 与 `.gitattributes` 的 UTF-8/LF 约定。

`Library.generated.md` 是专用生成文件；`Project.md`、`Papers/` 与 `Notes/` 是用户内容。文件覆盖、迁移或删除改动应说明数据保留方式。新增依赖应说明它改善的科研环节，优先作为可选扩展。

PR 描述应给出问题、结果和验证情况；涉及数据格式、模型数据流或文件写入时说明影响。未执行的真实服务联调如实标注。

English contributions are welcome. Please describe the research workflow, the behavior change, and how you validated it. Use synthetic fixtures rather than personal libraries or credentials.
