# G1-F · 桌面、前后端与工程工具选型

评审基线 2026-12-17。本文记录设计选择和上游证据，版本链接是可追查的比对样本，不是已验证的兼容组合。依赖清单、锁文件及可执行程序本轮均未变更。总裁定见 [G1-F](G1-F.md)。

## F-R1　先满足使用方式，再比较框架

[页面规格 B01–B05](g1a/pages.md)要求 Windows 双击任务包、独立空间、离线启动、回到本人现场。[D05](g1a/schema.md)要求真正的流式接收、限额、明确预览和逐项回执。发布目标为无开发环境的企业终端。对每个候选都考察冷启动、文件关联、换人隔离、中文输入、离线更新、原生轮子和故障定位。体积和速度均待同机比较。

|宿主候选与上游证据|最佳适用条件|本版裁定|
|---|---|---|
|[pywebview 6.2.1](https://github.com/r0x0r/pywebview/releases/tag/6.2.1)，[BSD-3-Clause](https://github.com/r0x0r/pywebview)；[引擎选择](https://pywebview.flowrl.com/guide/web_engine)、[会话参数](https://pywebview.flowrl.com/api/)|单机 Python 业务服务与受控窗口共用安装包，可显式指定 Edge Chromium。无需为窗口再维护一套业务协议|**首选**。新增 .NET 互操作和 WebView2 前置条件。禁止降级为旧 MSHTML；若不能隔离站点数据或保障文件入口，则重评下列备选|
|[Tauri 2](https://github.com/tauri-apps/tauri)，MIT / Apache-2.0；[Windows 离线安装](https://v2.tauri.app/distribute/windows-installer/)、[外部程序](https://v2.tauri.app/develop/sidecar/)|希望使用 Rust 原生外壳、细分系统权限，或团队已有成熟的安装和签发流水线|可行备选。若保留 Python，需按目标架构打包伴随进程，并管理启动握手、故障和退出。与首选同受 WebView2 可用性制约|
|[Electron](https://github.com/electron/electron)，MIT，另核 Chromium 等随附许可；[进程模型](https://www.electronjs.org/docs/latest/tutorial/process-model)|必须随应用提供可控浏览引擎且企业允许自行维护 Chromium 补丁|无可批准的 WebView2 部署路径时优先复评。需新增主进程、预加载边界、引擎分发与升级验证，禁止向资料呈现页开放 Node 能力|
|现有 desktop.py、浏览器与本机服务|试运行成本低，有旧版安装经验|保留旧版及隔离的开发诊断入口。普通浏览器配置、扩展、下载目录及会话生命周期由用户环境控制，不能作为共享终端默认交付面|

**运行边界**　启动器先校验已安装的 [WebView2 Runtime 及离线部署方式](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/distribution)，缺失时提供经批准的本地安装说明，禁止静默联网。WebView2 属于另行核准的微软运行时，开源外壳许可不涵盖它。企业离线更新须登记引擎版本、补丁来源、回退点及下次检查时间。断网环境实测运行时的外联尝试，若违反现场策略则阻断该构建。

- 启动器把显式文件交给受控暂存入口；已运行时只向同一系统用户、同一环境中经验证的实例转交打开意图。路径不进入 URL、历史或业务日志。实例归属无法确认时停止转交。新文件优先于自动恢复，首包只读预览遵守 B05。
- 仅打开本机应用同源地址。私密模式、按会话隔离的资料目录及退出清理配合使用，不能只依赖窗口关闭。换人重建会话并撤销旧凭据；现场恢复仅取已授权的本地草稿。检查缓存、下载、打印、剪贴板策略、拖放和导航。阻断非受控弹窗、外链、任意文件访问与通用脚本桥。
- 安装包自带静态资源、字体回退、图标、PDF 工作线程与已批准的模型加载器。断网、无管理员权、非 ASCII 路径、重复双击、进程崩溃、运行时缺失分别验证。生产禁调试端口与开发服务器。

## F-R2　界面组合与替代成本

**选定 Vue 3 + TypeScript + Vite + Element Plus 按需引入**。原因是 B04 的多面板共用一个任务上下文，B07 连续修改、B08 批次例外与 B12 逐项核收都有复杂的异步状态；专业画布和表格可各自持有 DOM。选择声明式页面组件承载可见状态，保留原生专业控件生命周期。该结论是维护边界判断，未声称框架速度更快。

|候选|复用位置|代价或不采用原因|
|---|---|---|
|[Vue 3.5.47](https://github.com/vuejs/core/releases/tag/v3.5.47)、[Element Plus 2.14.9](https://github.com/element-plus/element-plus/releases/tag/2.14.9)，均 MIT；[按需导入](https://element-plus.org/en-US/guide/quickstart.html)|页框、抽屉、对话框、树、选择器、表单、通知和进度。保留原生文本输入和独立专业控件|组件默认密度、焦点与弹层挂载须按 C01–08 逐项修正。基础表格仅用于短清单，批量工作台只用一种数据网格|
|[React](https://github.com/facebook/react) + [Ant Design](https://github.com/ant-design/ant-design)，MIT；[官方定位](https://ant.design/docs/react/introduce/)|复杂业务表单与企业组件的同等级备选。若必须直接复用 React 专属工具，可减少桥接|当前未选中必须依赖 React 的业务核心。禁止两套框架共存；若关键工具只在 React 有受支持集成且节省大量维护，可整体切换后复跑同组测试|
|原生 JS 模块 + 现有 Split.js、Tagify|局部小工具与快速原型可少引依赖|完整工作台需自行协调弹层、订阅和跨页失效。新页优先用布局规则与已有组件，旧标签工具仅旧版保留，不把旧全局状态搬入新页|

[TypeScript](https://github.com/microsoft/TypeScript)（Apache-2.0）负责编辑期契约约束，[Vite 8.4.4](https://github.com/vitejs/vite/releases/tag/v8.4.4)（MIT）负责[静态生产构建](https://vite.dev/guide/build.html)。类型检查另作构建门禁。Node 和开发服务器不进入终端。初始不引全局持久化插件；当多路由重复维护相同状态时优先评估 [Pinia](https://github.com/vuejs/pinia)（MIT）。缓存仅持有当前获准投影，不在浏览器本地存储原件、签名材料或独立任务数据库。

**组件替换接口**　宿主输入不可变的资产版本、获准视图、选择及只读策略，输出定位变化、显式引用、编辑、取消等意图。组件销毁时取消异步读取、解除监听、释放资源；过期响应按会话、资产和请求代次丢弃。画布、表格与正文编辑区不交叉改写。切换主题或关闭侧栏不触发专业决定。详见[专业组件评审](F-components.md)。

## F-R3　业务服务与存储

### ADR-F1　新版独立 ASGI 应用

保留 [Flask 3.1.3](https://github.com/pallets/flask/releases/tag/3.1.3)（BSD-3-Clause）与 [Waitress](https://github.com/Pylons/waitress)（ZPL）作为旧版路径。选型的关键差别来自 G1-D 的包体接收。[Waitress 文档](https://docs.pylonsproject.org/projects/waitress/en/stable/arguments.html)给出默认请求体上限 1,073,741,824 字节，[Flask 部署说明](https://flask.palletsprojects.com/en/stable/deploying/waitress/)说明请求会先完整缓冲。提高限额仍不解决应用层尽早计数、取消与受控暂存问题。没有据此推断本机旧版实际失败。

新程序选择 [FastAPI 0.168.1](https://github.com/fastapi/fastapi/releases/tag/0.168.1)（MIT）与 [Uvicorn 0.58.0](https://github.com/Kludex/uvicorn/releases/tag/0.58.0)（BSD-3-Clause）。[Starlette](https://github.com/Kludex/starlette)（BSD-3-Clause）已提供[请求字节流](https://starlette.dev/requests/)，Uvicorn 有[读取流量控制](https://uvicorn.dev/server-behavior/)。直接使用 Starlette 也是可行备选；选择 FastAPI 的增量收益是统一普通命令模型与接口文档。禁用随生产服务公开的调试文档、自动重载和外部资源。保留 D05 路由及错误结构，不接受框架默认响应改变契约。

1. 单进程、单服务、仅回环监听，禁止旧应用挂载到新写库。先校验主机、来源、本机短期会话和授权。请求大小校验不信任声明长度；对非文件字段、附件、归档展开分别计数。大包入口显式消费流，交给 [python-multipart 0.0.34](https://github.com/Kludex/python-multipart/releases/tag/0.0.34)（Apache-2.0）处理边界。不得先走全量请求体日志或常规表单绑定，再宣称流式接收。
2. 文件分段计算摘要，写同卷受控暂存。2 GiB 限额指归档文件本体，另计表单字段与传输封装；按 D05 验证单件、成员数及总量。取消、磁盘不足及中断都要关闭句柄、清理或隔离残片。预览不能直接推进业务修订。耗时解析移到可终止的受限进程，不在数据库写锁内运行。
3. [Pydantic 2.14.4](https://github.com/pydantic/pydantic/releases/tag/v2.14.4)（MIT）承担字段、枚举和[严格模式](https://docs.pydantic.dev/latest/concepts/strict_mode/)检查。先拒绝重复键、非有限值和过大输入，禁止默默丢弃额外字段，区分缺失和显式空值。跨表授权、基版、引用、核实和回执约束由领域服务复验。FastAPI 默认参数转换和错误详情不得绕过 D01、D05。
4. 对比完全改用 Node 服务或 Rust 核心，需重新验证表格解析、Python 预处理接口和迁移工具。现有选择让桌面和文档服务共享一套发行环境。若流式门禁失败，先区分宿主、代理、解析器、存储瓶颈。允许评估直接 Starlette 或受控本地文件句柄适配；接口语义变化先复审 D05。

### ADR-F2　复用数据库与标准算法

|职责|选型和可追查依据|研集负责的边界|
|---|---|---|
|单机存储与备份|[SQLite WAL](https://sqlite.org/wal.html) 和[在线备份](https://www.sqlite.org/backup.html)。核验打包后实际引擎含 [WAL-reset 修复](https://sqlite.org/releaselog/3_51_3.html)或上游相应修订|写入串行，文件按版本固定，备份含原件和清单；恢复核查业务修订及回执。禁止把 WAL 数据库放共享盘充当多人服务。跨机实时协作出现后再评估服务端数据库|
|规范化与摘要|[rfc8785.py 0.1.4](https://github.com/trailofbits/rfc8785.py/releases/tag/v0.1.4)，[Apache-2.0](https://pypi.org/project/rfc8785/)，配合标准库 SHA-256|先校验 D01 再按 D03 构造输入，键顺序、码点、数字字符串和字节边界对照独立向量。不用一般 JSON 键排序代替 JCS|
|离线签名|[pyca/cryptography](https://github.com/pyca/cryptography)，[Apache-2.0 或 BSD-3-Clause](https://pypi.org/project/cryptography/)，调用 [Ed25519 接口](https://cryptography.io/en/latest/hazmat/primitives/asymmetric/ed25519/)|D04 签发者范围、轮换、撤销时效及事件链由本地授权服务维护。Windows 私钥保管实现需与部署方批准的凭据设施匹配。无可信配置禁止外发。签名与传输保密分别验收|

## F-R4　构建与独立验证

- [PyInstaller 6.22.3](https://github.com/pyinstaller/pyinstaller/releases/tag/v6.22.3) 采用目录式构建，核查[打包例外](https://pyinstaller.org/en/stable/license.html)和所有收集项。[Inno Setup](https://github.com/jrsoftware/issrc)负责安装、文件关联及卸载，核对[实际版本许可](https://github.com/jrsoftware/issrc/blob/main/license.txt)。不得隐式收集旧模块、模型、无关 GUI 后端或私钥。新旧目录、应用标识、工作区与卸载范围独立，卸载不得删用户资料。
- 复用 [pytest](https://github.com/pytest-dev/pytest)（MIT）执行契约与故障用例。[Playwright](https://github.com/microsoft/playwright/releases/tag/v1.66.0)（Apache-2.0）执行页面和[隔离 WebView2 测试](https://playwright.dev/docs/webview2)；测试调试连接仅限专用构建和合成数据。配合 [axe-core](https://github.com/dequelabs/axe-core)（MPL-2.0）检查基础无障碍，再人工检查中文输入法、键盘次序、读屏和专业画布。普通浏览器通过不能替代宿主内验证。
- [Syft](https://github.com/anchore/syft)（Apache-2.0）作为物料清单辅助工具，另将前端锁文件、复制的静态文件、工作线程、字体、Python 二进制轮子、原生 DLL 和外置运行时逐一对齐。工具扫描遗漏由发布人员补录。仅从本地待发产物生成清单，不上传企业文件。

所有新增工具以正式发布标签或发行工件复核。锁定构建环境、依赖散列与许可证副本后才允许分发；开发版文档、主分支或单个发布标签均不能证明整包兼容。
