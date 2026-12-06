# Changelog

本项目遵循语义化版本（Semantic Versioning）与按版本发版规范，所有重要变更均记录于此。

## [v0.5.1] - 2026-12-06

### 前端视觉与交互升级
- 统一设计令牌系统（`style.css` / `workspace.css` / `supply/workbench.css`），切换为**现代工业精工风**（瓷白/冷灰底 + 工业深青蓝主色 + 深青灰工作态窄轨侧栏）。
- 全面提升可读字号（基础控件与记录 12–14px，消除原先过小的 8–10px 文本）并启用等宽对齐数字（`tabular-nums`），减轻工艺工程师长时间阅览图纸与规格书的视觉疲劳。
- 将侧栏导航、顶栏操作及首页 KPI 指标卡的 Unicode 占位符替换为内联 SVG 图标（保持 100% 离线运行，无外部 CDN）。
- 优化三栏工作台视觉层级、顶部三入口分段胶囊导航、选区绑定横幅、对象/材料/工艺点选芯片及已存记录卡片状态区分。

### 工程与发布流水线
- 参数化 `windows_setup.iss` 与 `build_windows.ps1` 的版本号，并自动生成 `SHA256SUMS.txt`。
- 新增 `.github/workflows/release-windows.yml`，推送 `v*` 标签后自动执行回归测试、打包 `Yanji-Workbench-<version>-Windows-x64-Setup.exe` 并发布至 GitHub Releases。
- 扩展 `.github/workflows/checks.yml` 覆盖全量后端 `pytest` 与全部 `supply/` 前端脚本语法校验。

## [v0.5.0-test.1] - 2026-11-27

- 首个公开测试版发布：支持本机资料库管理、图文表/三维多模态阅览与定位、包级对象复用、专业与感性记录采集、资料整理状态、修订历史与受控交付快照导出。
