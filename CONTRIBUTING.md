# 课题组开发与发版规范（Contributing Guide）

本仓库采用企业级单主干 + 分支保护 + 标签自动发版流程，确保公开下载版本可追溯、可复现、防污染。

## 1. 分支与提交规范

- **`main` 分支**：受保护稳定分支，禁止直接强推（force push）与删除。
- **开发分支命名**：
  - 新功能：`feat/<简短英文名>`
  - 缺陷修复：`fix/<简短英文名>`
  - 文档与规范：`docs/<简短英文名>`
- **提交信息（Conventional Commits）**：
  - 例如：`feat(supply): add multi-parameter editor`、`fix(ci): pin installer script encoding`、`docs(readme): update v0.6.0 workflow`。

## 2. 提交前本地必检清单

每次提交或发起 PR 前，必须在本地通过以下检查：

```powershell
python platform/scripts/check_repository.py
python -m pytest platform/tests -q -p no:cacheprovider
node platform/tests/frontend_integrity.cjs
```

严禁将任何企业原件、运行库（`platform/data`）、脱敏前业务名称或个人 API 密钥带入仓库。

## 3. 审查与合并规则

- 课题组成员通过 Pull Request 提交至 `main`，必须通过 CI 自动化测试（`Source and regression checks`）并由 `CODEOWNERS`（仓库负责人）审查批准后方可合并。
- 外部非成员提交的 PR 不会自动触发任何 GitHub Actions 工作流。

## 4. 语义化版本发版流程

1. 在 `CHANGELOG.md` 中整理新版本变更说明，并同步更新版本号。
2. 合并至 `main` 且 CI 全绿后，由仓库负责人打带注释的版本标签并推送：
   ```powershell
   git tag -a v0.6.1 -m "Release v0.6.1: ..."
   git push origin refs/tags/v0.6.1
   ```
3. GitHub Actions（`Build and Release Windows Installer`）将自动完成回归测试、Windows 安装包打包、`SHA256SUMS.txt` 生成与 Release 发布。
