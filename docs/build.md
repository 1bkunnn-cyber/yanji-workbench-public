# Windows 发行构建

使用全新的 Windows x64 构建目录。运行 PowerShell 7，在仓库根目录下准备独立 deps 目录。不要放入任何用户项目、数据库、凭据或个人配置。

1. 从 python.org 获取 Python 3.13.12 embeddable x64，验证发行方签名，解压至 deps/runtime。以独立 Python 3.13 执行 `py -3.13 -m pip install --only-binary=:all: --no-compile -r src/backend/requirements.txt -t deps/runtime/Lib/site-packages`。将 runtime/python313._pth 逐行设为 python313.zip、.、Lib/site-packages、..。保留发行许可。
2. 在干净的临时目录复制 src/frontend/package.json 和 package-lock.json，运行 npm ci --ignore-scripts。将 fflate、konva、three、occt-import-js 的许可、package.json 及 src/backend/local.py 中 assets 所列文件和 konva/konva.min.js 按原有结构复制到 deps/node_modules。无需嵌入 npm。
3. 用 PowerShell 7 执行 `./src/desktop/build.ps1 -Dependencies "$PWD/deps" -Output "$PWD/out"`。只发布 Setup.exe 与 SHA256SUMS.txt。不要上传任何构建目录。编译器使用系统 .NET Framework 4.x，安装及应用均以当前用户权限运行。
4. 在两个不同的空白目录验证安装和存储。安装包参数 `--check "程序绝对路径" "数据绝对路径"` 用于无桌面快捷方式的解包验收，安装后的程序用 --check 验证服务可启动并响应预期存储标识。首次启动浏览器前 /api/session 应为空。交互安装默认创建桌面、安装与存储两个快捷方式。

模型、原件库和现场数据库不参与构建。双路核验另需在主运行时提供 rapidocr_onnxruntime，在 engines/docling/Scripts/python.exe 提供适配的 Docling 环境，并按 src/backend/docling_worker.py 配置本机模型。

0.7.1 的图标来自 src/assets/yanji.ico。安装后请在空白测试目录验收程序迁移、数据库备份校验、归档复制、非空目标拒绝覆盖和工作区切换。

源码按职责分组。请用 src/desktop/files.json 映射到运行目录后再启动服务。打包时保持已发布的运行文件名，避免破坏引用。
