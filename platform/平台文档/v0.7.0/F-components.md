# G1-F · 工程组件复用评审

**范围**　按 [G1 详细设计](G1.md) 的业务边界，评估交互组件能否在本机离线运行、稳定输出证据、交还焦点和销毁现场。复核对象为 [v0.6.3 随包登记](../../THIRD_PARTY.md)、仓库源码、公开上游资料。本文是设计评审，没有安装候选、运行性能对比或完成分发授权。各版本是本次可查的维护证据样本，不代表当前最新版或要求升级。

## F-C1　组件与宿主的责任

保留现有画布、表格、模型预览的组件基础，重审宿主交互。原有界面、快捷键、业务状态与新流程分开验收。组件只读获准的资料投影，临时选择不创建证据。研集负责身份、资料版本、引用、保存、核实、撤销与交付。出现格式不兼容时必须先提示丢失的语义，再提供可选降级，禁止静默改变原意。

- **加载**　宿主交给适配器当前资产版本、获准内容、显示模式、只读范围和本次挂载代号。切换人、项目或盲核范围时撤销旧文件访问，释放事件、对象 URL、工作线程和图形资源。迟到回调按挂载代号丢弃。盲核端不得先取得答案再用样式隐藏。
- **交互**　视图变动、选择变化、明确引用、请求保存分开传递。宿主接收原始位置与来源版本，按 [定位字典](contracts.md) 及 [D01–D05](g1a/schema.md) 校验。只传稳定业务键，禁止把组件对象、文档树或界面行号当作交换契约。
- **恢复**　先核权，再用授权视图恢复选择和光标。未确认事务先按原请求查询，草稿和业务修订分开。编辑区局部撤销与正式反向修订区分，Ctrl+Enter、Esc 和输入法组合态遵循 [B 页规格](g1a/pages.md)。
- **宿主框架**　下列判断不依赖整站采用 React、Vue 或原生模块。原生接入需明确卸载和焦点归还。声明式框架将组件挂入独立容器，只让一个所有者更新画布或表体，防止重新渲染重建编辑实例。按类型声明校验适配边界，避免同时维护两个框架运行时。原生库与框架绑定包分别审查版本及许可证。

**Vue 3 + TypeScript + Element Plus 的采用条件**　按需构建仅承担壳层、表单与通用提示，主表仍由一个 Tabulator 实例负责。若 Vue 将图形对象深度代理、列表重排触发组件重建，可能造成对象身份不一致或选区丢失。对照 [Vue 外部实例处理](https://vuejs.org/api/reactivity-advanced.html)，保留独立实例引用，仅同步必要的普通数据。按 [Element Plus 弹窗说明](https://element-plus.org/en-US/component/dialog.html) 核对挂载目标、销毁条件与焦点，避免离开授权区域后浮层仍显示旧内容。全局快捷键与弹窗不能重复响应 Esc。以原生实例为对照，验证切换栏宽、编辑中打开确认框、关闭及重登后的实例数量、输入法、读屏、时延与资源占用。若外壳导致必要条件不通过，先移除冲突的封装或通用控件，保留原生专业视图。

## F-C2　图像和区域标注

|候选与公开证据|可复用能力与依赖|取舍及反例|
|---|---|---|
|[Konva](https://github.com/konvajs/konva) MIT，[发布记录](https://github.com/konvajs/konva/releases)含 10.11.0、10.14.0|当前固定 10.11.0。Canvas 场景图、事件、变换与拖动可直接挂载，框架包装可选。[官方状态建议](https://konvajs.org/docs/data_and_serialization/Best_Practices.html)支持把业务数据和绘制对象分开|首选复用。保留 [画布操作参考](../../static/canvas.js)，重做版本绑定、键盘调框与覆盖层。切图后旧拖动事件不能更新下一张|
|[Fabric.js](https://github.com/fabricjs/fabric.js) MIT，[7.4.0 发布记录](https://github.com/fabricjs/fabric.js/releases)|[对象与画布模型](https://fabricjs.com/docs/core-concepts/)适合对象变换、矢量图形编辑。浏览器可独立使用，需另接选区控件、坐标与历史|当用户确有矢量对象编辑需求时对照。仅为圈出隔板替换现有画布，会重做缩放、命中、撤销和旧标记映射|
|[LabelU-Kit](https://github.com/opendatalab/labelU-Kit) Apache-2.0，[核心包清单](https://github.com/opendatalab/labelU-Kit/blob/main/packages/image/package.json)观察到 1.4.0；[LabelU 服务发布](https://github.com/opendatalab/labelU/releases)含 1.5.8|核心 @labelu/image 提供 UMD 和 ESM，包含几何运算、空间索引等依赖。React 套件另列。服务、核心包、历史试验登记 1.5.2 分别核实，不能混用版本|多边形精修若成为高频工作，单独试核心包。先核实制品、事件与导出几何，不引入整套任务服务，也不为绑定包强制改变宿主框架|

**选区约束**　以已统一方向的原件为参照，撤销用户临时平移、缩放、旋转与显示偏移，再按基准尺寸归一化。文档保留固定裁切区与固有旋转，遵循[文档评审](F-documents.md)。保留原件版本和页码。G0 的 image、page 仅支持矩形。多边形和自由圈转为外接框前必须预览并明确选择“按矩形引用”。若轮廓本身有专业含义，暂停该精确位置交付并提出契约变更，不能声称已无损交换。用倾斜分割线旁紧邻其他对象的图验证这一点。

原始自由几何仅在本机获准范围按资料版本与草稿或修订保存。外接矩形另行确认，保留原形，禁止将原始顶点塞入备注、附件或未声明字段。若矩形无法忠实表达专业判断则阻断该项交付，本轮不改变 D 格式。

## F-C3　表格与批量核实

|候选与公开证据|可复用能力与依赖|取舍及反例|
|---|---|---|
|[Tabulator](https://github.com/tabulator-tables/tabulator) MIT，[6.7.1](https://github.com/tabulator-tables/tabulator/releases)|现有 6.7.1，独立 JS 与 CSS。[现有工具](../../static/supply/tools/table.js)已包含表头校准、工作表切换、源行映射及实例销毁|首选。组件做查看、筛选和本页勾选。跨页选择和提交交给 D05。排序后的第三行不能直接标成来源表第三行|
|[AG Grid](https://github.com/ag-grid/ag-grid) [37.0.0 发布记录](https://github.com/ag-grid/ag-grid/releases)|Community 核心 MIT，可原生挂载，支持[稳定行标识](https://www.ag-grid.com/javascript-data-grid/row-ids/)。[单元格范围选择](https://www.ag-grid.com/javascript-data-grid/cell-selection/)在官方页面标为 Enterprise|仅当 Tabulator 的键盘、读屏或容量测试未通过时，先测 Community 同口径能力。若依赖付费区域操作，单独核准授权或保留宿主选区，不能从示例推定免费|
|[Univer](https://github.com/dream-num/univer) Apache-2.0 开源核心，[1.6.3 发布记录](https://github.com/dream-num/univer/releases)|工作簿模型、命令、公式、渲染和插件体系；同系列包需协调版本，商业扩展单列|暂缓。修改工作簿、运算公式会引入另一套状态和导出路径。若未来确需工作簿创作，另设隔离编辑副本，禁止用运算结果覆盖原始字符串|

**接口约束**　表格交付原始 sheet、range 和版本。定位关联以 row_id、asset_id、field 区分。相同数值、重复行、前导零、隐藏列、空值和 0 都要单测。筛选先由宿主生成 selection_id，预览按输出模式给出数量。选择 2400 项时排除 120 项，2280 项分别生成按 500、500、500、500、280 执行。第三组失败时只能报告已写 1000 项。不可把表格选中、采纳或编辑成功解释为已核实。

## F-C4　原话编辑与资料定位

|候选与公开证据|可复用能力与依赖|取舍及反例|
|---|---|---|
|[Tiptap](https://github.com/ueberdosis/tiptap) 开源编辑核心 MIT，[3.35.2](https://github.com/ueberdosis/tiptap/releases)|基于 ProseMirror 的无界面编辑核心，可独立接入，需配置扩展、粘贴清洗与事务映射。额外服务独立评估|若真实场景需要行内多段明确引用，作为首个富文本备选。编辑器文档位置不能直接写入 answer_spans|
|[Lexical](https://github.com/facebook/lexical) MIT，[0.54.0](https://github.com/facebook/lexical/releases)|核心独立，官方另有 React 绑定。需要维护节点、选择、序列化和编辑器异常恢复|有复杂自定义节点且团队能维护映射时对照。节点拆并后原光标键不保证对应旧版证据|
|[Hypothesis 客户端](https://github.com/hypothesis/client) BSD-2-Clause，另含第三方许可，[1.1772.0](https://github.com/hypothesis/client/releases)|沿用 [W3C 定位模型](https://www.w3.org/TR/annotation-model/) 中的文本位置、引文和上下文组合思路。项目已有[文档适配器](../../static/supply/document_adapter.js)|只借鉴定位，保留原生纯文本输入。整客户端的账户、侧栏及存储接口会重复宿主职责。引文含敏感原文时不得随定位一并外发|

**迁移反例**　现有适配器使用 JavaScript 字符串 slice 与 length。对“甲𠮷乙”选中间一个字，UTF-16 码元区间为 [1,3)，码点区间为 [1,2)。适配器须在 DOM 与业务数据之间双向转换，按原提取版本校验，不能先改空格、换行或 Unicode 再沿用偏移。资料 text 的偏移相对 rendition，answer_spans 相对该修订本人原话。旧引文出现两次且上下文不足时让人重新指认。扫描件无文本层时回到页与区域。上下文仅供获准本地复核。

## F-C5　三维资料

|候选与公开证据|可复用能力与依赖|取舍及反例|
|---|---|---|
|[Online3DViewer](https://github.com/kovacsv/Online3DViewer) MIT，[0.18.0 发布记录](https://github.com/kovacsv/Online3DViewer/releases)|当前固定 0.18.0。[本地查看工具](../../static/supply/tools/model.js)提供模型预览起点。上游依赖 Three.js 及多种格式解析器，按实装格式逐项核对解码资源|首选预览。若无法稳定取节点与相机，提供整件引用或另存获准的视图图片。截图不能充当精确三维节点证明|
|[Three.js](https://github.com/mrdoob/three.js) MIT，[r187](https://github.com/mrdoob/three.js/releases)|[Raycaster](https://threejs.org/docs/pages/Raycaster.html)提供射线交点、对象和面索引。直接接入须管理加载器、矩阵、显存和上下文恢复|有稳定部件指认需求且现有适配器无法提供时再验证。运行期对象 ID 和重导出后变化的面序号均不能作为跨版部件号。避免两套渲染器同时常驻|

精确 model 定位要求同一版本稳定 node 及列主序、世界到视图方向的 16 个有限数。验证相机移动、模型重开、同名部件、镜像实例、导出重排以及图形能力不足的退路。该矩阵不含投影方式与视场角，不保证像素级画面复现；若需复现截图范围，另存获准图片或评审新增参数。模型与外部材质须按授权清单本地解析，缺件显式标记，禁止回源外网。

## F-C6　替换门槛与复验

与 [E 测试设计](g1a/verification.md) 共用同一设备、同一合成资料和权限快照。先运行现有组件的适配版本，再跑备选，记录冷启、峰值内存、交互耗时、求助、键盘操作、离线请求、打包增量、维护人力与许可条件。不用仓库热度替代实测。

|验收入口|必须提供的证据|阻断条件|
|---|---|---|
|E03-06、07，E04|十次圈选与跨页引用回放，959 至 1280 宽度往返，码点样例与中文输入法记录|误引用、选区漂移、重复保存或无键盘路径|
|E03-08，E05-05|一万行筛选、跨页去重和故障恢复的原始键集合、逐批回执|错行、静默批量执行、重写成功组或误核实|
|E05-03、04、10|断网加载、切换身份、盲核与资源释放记录，组件完整依赖清单和包摘要|未经许可外联、旧内容残留、跨人泄露或原件被改写|
|E03-11，E05-01|无源接收端反读矩形、文本、表格与三维位置，并区分精确定位和整件引用|格式降级无提示、外部地址被自动加载或位置不可核却标为已核|

进入产品前逐个锁定实际制品版本、来源提交、摘要、运行依赖、字体及解码器许可。公开发布记录只用于证明存在可核对的版本和升级路径。现有组件满足必要判据则沿用；不满足时先区分宿主缺陷与组件限制，再决定是否引入备选。上游升级另行回归，无新增依赖自动获准。
