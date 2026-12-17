# G1-F 文档阅读、解析与表格交付选型评审

**结论**　企业端用 PDF.js 本地阅读，XLSX 采用 openpyxl 与 defusedxml，导出另做 OOXML 独立反读。原生渲染、Office 转换与 OCR 按需隔离，企业基础包无需安装模型。课题组先用可定位的原件准备任务，复杂版面解析另行试验。此处为设计预选，尚未替换依赖、锁定新版本或验证运行性能。

## F-DOC-01　证据与边界

[既有依赖登记](../../THIRD_PARTY.md)、[Python 约束](../../requirements.txt)和[处理实现](../../processing.py)可证明旧版登记 PDF.js 3.11.174、PyMuPDF 1.28.2、openpyxl 3.0.10，已有 PDF 页图、文本、Office 转换及表格读取路径。既往重排和系统 OCR 探索只支撑“转换可能换页、识别须可改、失败可手录”三条设计要求。现有[超大表拒绝测试](../../tests/test_platform.py)不能证明新版工作簿全量可往返。以下上游记录用于核对组件能力和分发风险，未据此推断本机速度、识别准确率或企业认可。

**升级阻断**　旧 PDF.js 版本落在 [GHSA-wgrm-67xf-hhpq](https://github.com/advisories/GHSA-wgrm-67xf-hhpq) 公告所列 ≤4.1.392 范围。4.2.67 是该公告列明的修复版。禁止把旧静态文件复制进新包；锁版时选含该修复且仍维护的稳定版本，重新查全部适用公告并做离线回归。版本命中仅表示需处置，未对运行环境做漏洞复现。

## F-DOC-02　组件裁定与替代路径

|职责与裁定|上游依据与维护线索|接入、分发与失败边界|
|---|---|---|
|企业 PDF 阅读，采用 PDF.js|[Mozilla 仓库](https://github.com/mozilla/pdf.js)、[发行记录](https://github.com/mozilla/pdf.js/releases)、[主库与 Worker 版本](https://github.com/mozilla/pdf.js/wiki/Frequently-Asked-Questions)。Apache-2.0|主库、Worker 与阅读样式锁同版，本地打包所需字符映射、标准字体、解码资源及其声明。以目标 WebView 实测模块、中文和离线资源路径；禁用文档脚本、自动外链、远程字体和附件启动。保留研集工具条、证据层和权限判断。失败时只读已核准页图，缺映射则不作原版精确定位|
|后端缩略图与按需提取，优先验证 pypdfium2|[Python 绑定与许可](https://github.com/pypdfium2-team/pypdfium2#licensing)、[发布记录](https://github.com/pypdfium2-team/pypdfium2/releases)、[PDFium 许可](https://pdfium.googlesource.com/pdfium/+/refs/heads/main/LICENSE)。绑定 Apache-2.0 或 BSD-3-Clause，PDFium 及其依赖另计|仅在确认需后端渲染时引入。选择对应 Windows 架构的稳定 wheel，记录绑定与 PDFium 构建号，逐项核对随包许可、运行库与字体。PDFium 非线程安全，每个受限子进程串行打开、渲染和关闭。超时或异常终止该任务，前台仍可单独阅读|
|旧 PyMuPDF，限旧版对照|[PyMuPDF 上游许可说明](https://github.com/pymupdf/PyMuPDF#license)。AGPL-3.0 或商业许可|已有页图能力可作兼容性参照。新企业安装包默认不携带。分发如需保留须独立核实适用授权与履约路径。拆成子进程不自动解决许可问题；旧缓存仍按原渲染版本识别|
|Office 可选转换，优先获准定稿 PDF，其次外置 LibreOffice|[上游镜像](https://github.com/LibreOffice/core)、[命令行文档](https://help.libreoffice.org/latest/en-US/text/shared/guide/start_parameters.html)、[许可](https://www.libreoffice.org/about-us/licenses/)。核对 MPL-2.0 及发行版附带组件|只调用已核准的本机安装，独立用户配置和临时目录，受限账户、无网、禁宏与外链，逐件限时。无头运行本身不提供隔离。记录转换版本及字体环境，不捆绑未授权字体。版式失真时请准备端补正式 PDF，仍可保留整件说明|
|XLSX 读写，采用 openpyxl 与 defusedxml|[正式发布及 XML 风险](https://pypi.org/project/openpyxl/)、[版本记录](https://openpyxl.readthedocs.io/en/stable/changes.html)、[读取选项](https://openpyxl.readthedocs.io/en/stable/tutorial.html)、[defusedxml](https://github.com/tiran/defusedxml)。openpyxl 为 MIT|以 3.1.5 为已查到的升级对照点，锁版前检查后续维护、安全公告、Python 兼容性和 et_xmlfile 依赖。拒绝只用 data_only 读取公式缓存作为实测值。源表读取与成果新建分开，禁止把源工作簿另存为交付文件|
|扫描文字，按需验证 Tesseract|[引擎](https://github.com/tesseract-ocr/tesseract)、[版本](https://github.com/tesseract-ocr/tesseract/releases)、[快速语言数据](https://github.com/tesseract-ocr/tessdata_fast)。引擎及该数据仓库标示 Apache-2.0|以 5.x 引擎、Leptonica、图像编解码依赖及 chi_sim、eng 语言数据组成可移除离线组件。分别记录 Windows 构建来源、二进制与语言数据摘要，不从第三方安装器推定许可齐备。先试指定区域和页，缺语言数据时直接提供手录|
|复杂版面与表格，Docling 限准备端对照|[仓库及模型许可提示](https://github.com/docling-project/docling#license)、[实际依赖分组](https://github.com/docling-project/docling/blob/main/pyproject.toml)。代码 MIT，模型各有条款|按固定标签核对 PDF、布局、表格、OCR 及推理后端实现。优先仅试最小功能组，隔离 Python 环境和模型缓存；禁远端服务及运行时下载，断网冷启动失败则退出。只导出带原页定位的候选，不以重排 Markdown 替换原件|
|MinerU 暂不引入|[上游源码](https://github.com/opendatalab/MinerU)、[许可正文](https://github.com/opendatalab/MinerU/blob/master/LICENSE.md)、[依赖声明](https://github.com/opendatalab/MinerU/blob/master/pyproject.toml)|所查主线含 Apache-2.0 之外的商业使用门槛和署名条件，不按无附加条件的宽松许可放行。模型与工具链另审。可见依赖含 PDFium 绑定、模型仓库客户端及推理组件，不推定必然联网。仅在固定版本许可、离线成本和版面定位收益均有独立证据时重评|

版本号用于复核已见记录。上游主线会变化，进入构建前将引用换成所选标签或提交，冻结制品摘要、传递依赖、模型卡、版权与再分发材料。不得把版本示例称为最新安全版。版本升级后重跑下列场景，旧版若命中安全阻断则关闭该能力，不能自动回退至受影响组件。

## F-DOC-03　从阅读到交付

**跨组件边界**　配合[运行时](F-runtime.md)和[交互组件](F-components.md)。WebView2 只按授权资源标识读取本地内容，禁止传原始路径或把任意文件接口暴露给资料页。FastAPI 与 Uvicorn 的选用本身不能保证全程流式；multipart 解析时须逐块累计并在超限前停止继续写入，禁止先把整个上传读入内存再检查。收完并验证后才交隔离进程处理。SQLite 短事务登记版本与定位，不能让解析占住写锁。页图与识别缓存按空间、项目、授权、资料版和引擎版隔离，换人及撤权后先复验权限。表格保留原始 sheet、range 和版本，行属性键使用 row_id、asset_id、field。

1. **原件与位置**　按[定位契约](contracts.md)保存一基物理页与左上原点归一化矩形。以固定裁切区和文档固有旋转后的页面为坐标基准，撤销用户临时缩放、平移和旋转后记录。文字选择保存码点范围和提取版本，换引擎产生新提取版本。双引擎坐标不一致时并列显示并要求重新定位。Office 输出作为独立派生资料，转换页码不能冒充原稿页码。无文本层可直接框选，不要求先做 OCR。
2. **识别与专业判断**　准备端在指定区域识别，记录引擎版本、语言包、区域、原始结果与修改痕迹。疑似小数点、负号、上下偏差或单位由人回看。按 [D02](g1a/schema.md) 仅在 review 下分发获准候选，blind 移除识别提示、候选、缩略图批注与缓存线索。OCR 成功不写 checked，不自动生成专业核实。允许同一贡献同时引用图中区域和表格范围。
3. **表格**　先查 ZIP 目录、累计实际解压量、成员类型、关系目标和 XML 预算，再进入只读解析。defusedxml 不能代替 ZIP 限额。拒绝执行公式、宏或外部连接。标记合并单元格主格、隐藏区域和公式缓存来源。排序、过滤使用冻结行键，不按屏幕序号回写；前导零、精度、日期系统与显示格式存在歧义时核对原件。旧式二进制工作簿先由准备端提供可核副本，禁止仅改扩展名读取。
4. **交付**　由同一获准投影生成 data.json 和全新 review.xlsx，按 D02 固定 20 表及列序。将公式前缀原文显式写作字符串，禁自动超链接。用独立 ZIP 与受限 XML 读取路径核对表关系、共享与内联文本、字段类型、主键、空值、数组、计数和禁止成员。限额、隐藏内容或反读不符均阻断交付。仅知识授权排除未准原值与可还原位置；仅内部禁止生成外发文件。

## F-DOC-04　进入开发和验收的条件

|对照设计|合成试验与通过判据|
|---|---|
|[B05–B07](g1a/pages.md)、[C04](g1a/visual.md)|带旋转、非零裁切区、中文字体和扫描页的文档。跨缩放、重启和另一终端回看同一选区。记录页号与各角偏差，错页、错版、错误沿用直接失败|
|B08、D05、[E04](g1a/verification.md)|一万行含前导零、公式、异单位和隐藏列的表。选中 2400，明确排除 120，分五组写入 2280。第三组中断时保留前两组，禁止重复标注；新表逐键核对、公式零执行、排除内容零带出|
|A11、D04、E05|接收端无源件，分别测试仅引用、已批准副本、撤权和盲核。禁止检索旧缩略图、临时文本或其他项目资料。断网冷启动监测外联尝试，缺模型可手录，转换进程崩溃不丢草稿|
|准备端选配比较|以同一批合成扫描表与跨页说明分别做纯手录、区域 OCR、版面解析。记录正确回指比例、关键参数误识别、纠错总工时、冷启动、峰值内存、包大小和离线依赖。无法回指、未授权外带或未核先入正式记录均淘汰。只有实际降低复核工作量才扩大部署|

前端负责人复核阅读器及资源清单，后端负责人复核隔离、解析与工作簿，交付负责人逐项核对许可和二进制来源，测试人员独立回读。以上均为待执行试验，不含产品验收结果。
