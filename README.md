# 研集 v0.7 · 工程设计知识工作台

[下载 Windows x64 安装程序](https://github.com/1bkunnn-cyber/yanji-workbench-public/releases/download/0.7.0/Yanji-0.7.0-Windows-x64-Setup.exe) · [发行说明与 SHA-256](https://github.com/1bkunnn-cyber/yanji-workbench-public/releases/tag/0.7.0)

研集帮助工程师把设计图上的位置、专业判断、方案取舍和原始依据放在一起。可以圈选细节、记录感性评价、检索经验，并在交接时追溯修订和复核意见。

## 首次使用

1. Windows 10 / 11 x64 上下载 Release 的 **Yanji-0.7.0-Windows-x64-Setup.exe**。请选安装程序，网页自动生成的 Source code 压缩包仅供开发。安装程序未做商业代码签名，建议先用 PowerShell 的 Get-FileHash 核对发布页校验值。
2. 双击安装。选择一个空的程序目录，另选独立项目目录，均使用当前账户可写的本机位置。安装后自动在默认浏览器打开。再次使用双击桌面「研集 v0.7」。内含 Python 和浏览器端依赖，无需另装 Python、Node 或数据库服务。
3. 首页选择「新手教程」观看 6 分 37 秒内嵌视频，或进入五章练习。00:44 画框，01:07 调整角点，03:09 方案比较，03:44 感性评价，05:00 交付与退回。练习与项目记录隔离。
4. 「导入项目」选择自己的文件，填写署名后开始标注。用「经验册」回看、交付或退回。署名用于本机协作演示，不提供身份认证和远程多人同步。

## 数据、迁移与卸载

程序默认位于 `%LOCALAPPDATA%\Programs\Yanji07`，项目默认位于 `%LOCALAPPDATA%\Yanji07\Projects`。本机服务仅监听 127.0.0.1。安装包包含已授权的脱敏教学预览、练习和视频，不含原件库、用户项目数据库、本机配置和开发验收记录。首次启动在所选目录新建数据库。教学预览不能代替工程原件。

- 打开安装目录中的「配置存储位置」可切换工作区。切换不会复制旧项目。更换目录会使用不同的本机端口，浏览器暂存的未归档文件可能需要重新关联。
- 迁移前先按权限归档需要保留的原件，另行备份未归档原件。保存并关闭页面，重启 Windows 后在再次启动研集前复制整个项目目录，再选择副本所在位置。请勿把项目目录提交到 Git。
- 关闭浏览器后服务可能仍在本机运行。重新启动 Windows 后如需卸载，可移除安装目录和桌面快捷方式。独立的项目目录请保留。不要直接套用早期版本的数据库。

## 能力边界

基础包支持图片、PDF、表格及常用 Office 文档预览，Office 重排可能与原版不同。样例材料查表使用内置转录和页面预览。普通文字识别依赖 Windows 已安装的 OCR 语言。旧版 Office 转换、BLEND、RapidOCR 与 Docling 双路离线核验需另配相应引擎及模型，未随基础安装包提供。没有核验结果时应查阅原件。个人感受与用户调研须区分，接收只确认交接。

## 开发与依赖

本版源码位于 [yanji-07](yanji-07)，启动器源码见 [Entry.cs](yanji-07/desktop/Entry.cs)。发布构建采用 Windows x64、.NET Framework 4.8、Python 3.13.12 embeddable。构建步骤见 [BUILD.md](yanji-07/BUILD.md)。本版保持历史目录独立。

PDF.js 的许可内嵌于软件。Python 和浏览器依赖的许可随安装文件保留。STEP 预览使用 [occt-import-js 0.0.23 源码](https://github.com/kovacsv/occt-import-js/tree/0.0.23)，可按上游说明重建并替换安装目录内 node_modules/occt-import-js/dist 的 JS 和 WASM。教学样例和视频仅用于配套演示，软件仓库不授予相关品牌和设计的其他许可。
