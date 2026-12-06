# 研集 · 工业设计资料整理工作台

**测试版：仍在持续迭代和验证，面向工业设计与工艺工程师的本机资料整理与专业知识标注工作台。**

## 获取与运行

- **Windows 安装版（推荐）**：前往 [Releases](https://github.com/1bkunnn-cyber/yanji-workbench-public/releases) 下载对应版本的 `Yanji-Workbench-<version>-Windows-x64-Setup.exe` 及 `SHA256SUMS.txt` 核对校验值。安装后双击桌面“研集工作台”快捷方式启动，无需安装 Python。
- **源码运行**：安装 Python 3.11+ 与 `platform/requirements.txt` 后，双击 `启动平台.bat` 或运行 `python -X utf8 -B platform/app.py --open`。

## 说明与边界

- 首次安装为空资料库，不包含任何业务原件或标注。
- 数据保存在本机（安装版位于 `%LOCALAPPDATA%\YanjiWorkbench\data`），卸载前请自行备份。软件不提供多人共享或自动同步。
- 安装程序尚未配置代码签名，Windows 可能提示发布者未知，请核对 Release 附带的 `SHA256SUMS.txt`。
- 完整版本变更见 [CHANGELOG.md](CHANGELOG.md)，第三方组件及许可见 [第三方说明](platform/THIRD_PARTY.md)。
