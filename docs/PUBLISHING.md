# 上传到 GitHub

本文面向本地 ccf-agent 仓库。命令应在项目根目录执行，不需要上传上级目录中的其他项目。

## 首次上传

1. 在 GitHub 创建名为 `ccf-agent` 的空仓库，选择所需可见性。首次上传时不要初始化 README、License 或 `.gitignore`，这些文件已经在本地仓库中。
2. 检查本地 `main` 分支和提交：

```text
git status
git log -1 --oneline
```

3. 把下面地址替换成你刚创建的仓库地址：

```text
git remote add origin https://github.com/YOUR_USERNAME/ccf-agent.git
git remote -v
git push -u origin main
```

也可以使用 SSH 地址 `git@github.com:YOUR_USERNAME/ccf-agent.git`。身份验证由本机 Git 凭据管理或 SSH 配置完成，不把令牌写入 remote URL。

如果已有 `origin`，先检查其地址；需要修改时使用：

```text
git remote set-url origin https://github.com/YOUR_USERNAME/ccf-agent.git
```

已有远端提交时，先获取并查看远端历史，按实际情况合并；不要用强制推送覆盖已有仓库。

## GitHub 首页设置

建议 Description：

> Local-first computer science research workspace connecting Zotero, Obsidian, evidence-grounded reading, and reproduction records.

建议 Topics：`research-assistant`、`computer-science`、`zotero`、`obsidian`、`llm`、`local-first`、`reproducibility`。

中文首页使用 `README.md`，英文入口为 `README.en.md`。公开截图已放入 `docs/screenshots/`，默认 `.gitignore` 排除真实运行配置、文献库、虚拟环境、测试截图和构建产物。

## 检查自动化

上传后查看 Actions：

- Windows/Linux × Python 3.11/3.14 的后端测试。
- 所有前端模块的 Node 语法检查与公开文件检查。
- Chromium 中的合成浏览器工作流。
- sdist/wheel 构建与独立导入检查。

本地通过记录与 GitHub Actions 是两类结果；首次上传后，以实际 CI 运行结果为准。工作流仅请求读取仓库的权限，不会自动发布到 PyPI 或创建 GitHub Release。

## 发布下载包（可选）

在虚拟环境中安装开发扩展并执行：

```text
python -m pip install -e ".[pdf,dev]"
python tools/check_release.py
python -m build
python tools/package_smoke.py
python tools/source_archive.py
```

`dist/` 中生成 Python 安装包、源码包和校验文件；它不进入 Git 历史，可作为 GitHub Release 附件上传。

准备正式发布 `v0.2.0` 时，先核对 CHANGELOG 与 CI，再在 GitHub 创建对应标签/Release。当前 README 中的版本标识仅表示源码版本，不代表已经公开发布。

官方参考：[将本地代码添加到 GitHub](https://docs.github.com/en/migrations/importing-source-code/using-the-command-line-to-import-source-code/adding-locally-hosted-code-to-github)。
