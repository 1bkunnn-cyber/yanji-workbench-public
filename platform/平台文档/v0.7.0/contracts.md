# P0-08　交付契约与接口设计

G0 业务边界已确认，字段与接口为详细设计输入。平台 v0.6.3 的 `platform/exports.py` 生成 schema 0.4、`yanji.delivery/1` 快照，`platform/supply_api.py` 提供 /api/v04 预览与导出。下文新接口与格式均待实现。旧包走独立只读识别入口，不按新包猜测缺失字段。正式软件的拟定契约尚未获验收。企业人员从任务进入统一项目，可自由切换讲解、答疑、核实和补充。课题组仅在平台内准备任务和接收成果，抽取建图、样本去重、独立统计及研究评议均在平台外完成。成果用于课题组离线研究，交付包不能用于恢复工作库。

## 交付基本单元

以下为交付包。一个 ZIP 对应一个项目的一次不可变快照。根目录固定 manifest.json、data.json、review.xlsx，另可包含逐件授权的 files/{asset_id}。文件名只用安全标识，无原路径。data.json 是交换依据，Excel 是同一投影的人工检查视图。可读页由接收端离线渲染 data.json，不另带 HTML。缺表、缺字段、截断、计数或值不一致均阻止交付。无历史、缓存、工作库、草稿、未经人工处理的候选或隐式附带的原件。已保存且明确纳入的未核实意见可交付，必须保留其状态。

**manifest.json 字典**（全必填）

| 字段 | 类型与约束 |
|---|---|
| contract / package_id / created_at | 固定 yanji.delivery/2，随机包 ID，生成时间 |
| project_id / snapshot_revision | 与 data.json 相同的 ID 和正整数，取预览冻结值 |
| scope / selection | full 或 partial。selection 为含 asset_ids、task_ids、record_ids、annotation_ids 四个去重 ID 数组的对象，分别等于投影内资料、任务、讲解段、标注的键集合。四类独立选取，成果包至少一类非空，开放邀请任务包可全空。full 仅指本批获准全量，未选附件不随包 |
| grant | grant_id 授权代号、recipient 接收方代号、purpose 用途、expires_at? 截止时间、mode 权限上限。一个包仅对应一个有效授权，真实身份及批准凭据只存本地 |
| reply_to? | 普通交付及全部任务包为 null。受邀回包填原任务包的 package_id、snapshot_revision、sha256、batch_id 和 round 五字段对象，接收端对照发包登记及授权范围，不匹配则隔离。回包采用 partial 交付，受邀方独立修订不能覆盖发送方基版 |
| counts | 以 data.json 每个数组名为键的非负整数对象，空表计 0 |
| files | 数组，每项含 path 字符串、bytes 非负整数、sha256 小写十六进制 64 位。覆盖除清单自身以外全部成员，摘要按原始字节计算 |

拒绝重名、路径穿越、链接、未声明成员、缺件及摘要不符。清单与内容一同被改写仍可能自洽，摘要不能认证来源。收件人通过批准渠道核对 ZIP 外部摘要和发件范围，再在隔离区校验。授权复验后，相同 package_id 同摘要重复导入返回已有回执，异摘要隔离。不同包相同记录 ID 与版本但内容不同，进入冲突队列，禁止覆盖。

## data.json 字段字典

UTF-8，无重复键。顶层含 project_id、snapshot_revision、project 对象和下表各数组，空集写 []。所有键必填，? 表示值允许 null。未另注明的文字为非空字符串，ID 为区分大小写的 ASCII 字母数字、下划线或短横线，1–64 位，生产新 ID 使用随机 UUID。时间为 UTC RFC 3339。序号、修订号均为正整数。禁止未知字段及枚举，未知契约暂停导入并报告版本。外键始终连同根 project_id 校验，禁止同名文件、相同哈希、相同编号自动跨项目匹配。

| 对象或表 | 字段及业务含义 |
|---|---|
| project | name 展示名，category 品类名，custom 布尔值标识自定义，background 本次允许分享的背景，nature 取 real、synthetic 或 unknown。来源混杂时分批，未知不得计真实验收 |
| actors | actor_id，alias 项目内化名，identity 取 declared 自报或 checked 已核对身份。身份核对人及凭据在受控本地登记，包内无凭据 |
| batches | batch_id，round 正整数轮次，previous_package_id? 上轮关联批次包，instruction 已批准的任务说明，mode 取 supply 资料提供、open 自由处理、review 候选核实或 blind 独立盲核，codebook? 规则版本。每包恰好一行，纯资料只需批次说明，无须建题 |
| tasks | task_id，revision，batch_id，question 任务提示或主问题，completion? 任务完成说明，asset_ids 可参考的资料 ID 数组。每张卡通过项目外键读取 background，脱离项目展示时同步展示该背景 |
| assets | asset_id 唯一指向一版资料，version 版本标签，label 获准的展示名，source 取 case 设计案例、cmf 色彩材料工艺、feedback 用户反馈或 other 其他获准来源（用 label 写明规范、验证资料等具体类别），library_id? 独立库代号，source_key 获准的来源项代号，form 取 original 原件、copy 独立副本或 reference 仅引用，sha256? 对应版本字节摘要，previous_id? 上一版资料 ID，included 布尔值与附件清单一一对应。换版新建 ID，旧证据不自动移位 |
| records | record_id，revision，actor_id 原讲解者，operator_id 实际录入者，editor_id? 整理人，均指向 actors，at 保存时间，sequence 项目内讲解顺序，text 专家原话，task_id? 主答题，reference_ids 仅供参考的题 ID 数组。序号可有间隔，允许无题、跳题、续讲 |
| objects | object_id，label 显式命名的对象，code? 编号。对象可供多条记录复用，标题不生成对象 |
| claims | claim_id，revision，record_id，kind 取 fact 事实陈述、judgment 判断、experience 感受或 hypothesis 假设，text 单条知识表述，condition? 适用条件，exception? 例外，span? 原话 Unicode 码点区间 [起,止)，从 0 计。概括改写不伪造原文区间 |
| evidence | evidence_id，revision，asset_id，locator 定位对象，checked 布尔值指人已核对该位置。多处依据分行，同处可复用。无资料依据的口述保留原话，禁止虚造证据 |
| links | link_id，revision，from_type、from_id、predicate、to_type、to_id 定向关系，note? 人工说明。两端类型和谓词见下表 |
| annotations | annotation_id，revision，task_id?，record_id? 可选关联讲解，object_id?，evidence_id 定位原始项，actor_id 人工标注人，at 时间，field 属性，raw 原值文本，unit? 原单位，condition? 适用条件，exception? 例外，action 取 entered 手填、accepted 采纳、corrected 改正、rejected 驳回、deferred 待核，value? 人工结果文本，candidate_id? 候选代号，note? 理由 |
| followups | followup_id，record_id?、annotation_id?、task_id? 三选一，question? 后续问题，department? 建议咨询部门，requested 布尔值指主动勾选，reason? 未核实原因，status 取 open、assigned、closed，owner_id? 接手人指向 actors，result? 处理记录 |
| decisions | decision_id，record_id? 与 annotation_id? 二选一，revision 所针对实体修订，actor_id 决定人，at 时间，kind、value 见下文，basis? 人工依据，method? 验证方法，target_version? 所验对象版本，result? 验证结果说明。每次动作独立一行，历史保留本地，交付仅带当前修订各类有效末次动作 |

**独立资料与标注**

- 独立库以统一项目容器管理，project.name 可为库名，category 可为“跨品类”或“待分类”，不得虚构产品项目。不同来源可复用同一个库的获准版本，跨项目重新登记本地 asset_id 和授权映射。source_key、文件摘要或名称不能单独证明同一项目。每个资料版本在本地保留供方、入库来源批次、授权依据、接收时间和校验结果。
- 一项结构化标注针对一个来源位置、一个属性及一组适用条件。record_id 可空，无需伪造原话。数值保留原始精度及单位，value 沿用原单位，禁止静默换算。无量纲明确写“1”。缺必要单位或条件、混用量纲、区间不明时只能待核或驳回。entered、accepted、corrected 必填 value，驳回和待核留 null 并填原因，改正也须理由。人工处理不等于验证通过。
- 候选是独立待办，字段为 candidate_id、task_id、evidence_id、field、raw、unit?、condition?、suggestion 建议文本、origin 生成途径及版本。仅 review 任务包可另带 candidates 与其 evidence 数组（定位字段同 blind 模式，不带 checked）。候选不充当人工结果，回包用 candidate_id 对照发包台账，不能据此反查其他内容。新建手填项不引用候选。批量操作须先展示同属性、同单位、同条件和同版本的逐行清单，用户明确选择后分别写入定位与人工结果。排除例外行、未选行和冲突行，禁止默认全选。对同一位置的多方结果保留不同 ID。
- 本地保存原件、衍生版本与裁切位置映射。仅引用时 form=reference、included=false，可隐去 sha256。原件和副本必须 included=true 且摘要非空。副本独立编号、重算摘要、按副本重定位，不能通过 previous_id 泄露未授权版本。无法提供获准定位时阻止发出要求可复核的标注。

**定位与关系**

locator 按 type 严格选字段。page 用 page 正整数及 rect?，image 用 rect，sheet 用 sheet 工作表名和 range 单个 A1 矩形，text 用 start、end 码点区间及 rendition 提取版本，model 用 node 稳定节点标识与 camera 长度 16 的有限数数组（列主序世界到视图矩阵），file 仅用 type 并标为整件。rect 为左上原点的 [x,y,w,h]，均归一化，宽高为正且不越界。不可定位时允许标整件，不把整件计为精确位置。缺原件时接收方标为不可复核，保留发送方 checked 值。

| from_type | predicate | to_type | 规则 |
|---|---|---|---|
| record | supplements 或 differs | record | 续讲或不同意见，禁止自环，补充链不得成环 |
| record 或 claim | concerns | object | 显式指认对象，允许零到多个 |
| record 或 claim | cites | evidence | 整段引用不自动分配给每个知识点 |
| claim | supports 或 challenges | claim | 保留相反判断，禁止自环，不推断对错 |
| object | part_of | object | 显式组成关系，禁止环，note 记录限定条件 |

标注关联的依据、条件或值变化时新建修订，旧决定失效。同一五元组只保留一条关系。记录原话、对象绑定、知识点、证据、相关关系或任务语境变更须使受影响记录修订递增，旧决定失效。不得仅用题号、显示序号或对象名关联。

**决定与跟进约束**

- kind=contribution 时 value 为 confirmed 或 withdrawn，默认仅本人可确认原话或本人填报的标注。此操作不改变核实或验证状态。
- kind=check 时取 checked 或 unchecked，kind=resolution 取 resolved 或 unresolved，kind=validation 取 passed、failed 或 pending。无决定分别视为未确认、未核实、未解决、待验证。只有授权人员可登记，核实、解决及通过或未通过验证必须有 basis。验证通过或未通过另须填 method、target_version 和 result。resolution 仅针对当前段或标注对主问题的答复，须存在 task_id，单项决定不得代替整题结论。
- resolved 或 passed 要求同版 check=checked 且所引位置已核对。passed 还须至少一处指向所验版本的已核对依据。决定的 basis 或验证 result 去首尾空白后仅为“未核实”“待核实”“未知”时，拒绝作为已核实、解决或通过的凭据。更复杂的语义矛盾交人工复核，未消除前不生效。撤销核实时同事务撤销冲突结论，否则整笔拒绝。系统不从短评、否定词、评分或勾选跟进推断决定。
- requested 为真，或 question、department 任一去空白后非空，即保存跟进行。纯空白归 null。存在多项就保留多行，assigned 必有 owner_id，closed 必有处理人及 result。关闭跟进不等于验证通过。无有效字段的空白新行不落库，已存在的行不可因取消勾选静默删除。

## 合成示例

以下是完整的 data.json 示例。资料摘要采用三个 ASCII 字节 abc 的 SHA-256，仅用于校验演示。任务可跳过，对象可以为空。本例有一段无对象原话、一个知识点、一处整件引用和一条未勾选的跟进。无验证结论。

```json
{
  "project_id":"p1","snapshot_revision":7,
  "project":{"name":"练习一","category":"收纳盒","custom":true,"background":"比较两种开启手感","nature":"synthetic"},
  "actors":[{"actor_id":"a1","alias":"讲解甲","identity":"declared"}],
  "batches":[{"batch_id":"b1","round":1,"previous_package_id":null,"instruction":"自由说明开启体验","mode":"open","codebook":null}],
  "tasks":[{"task_id":"t1","revision":1,"batch_id":"b1","question":"开盖时有什么感受？","completion":null,"asset_ids":["s1"]}],
  "assets":[{"asset_id":"s1","version":"A","label":"练习文本","source":"case","library_id":null,"source_key":"item1","form":"reference","sha256":"ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad","previous_id":null,"included":false}],
  "records":[{"record_id":"r1","revision":2,"actor_id":"a1","operator_id":"a1","editor_id":null,"at":"2026-01-01T01:00:00Z","sequence":1,"text":"不算紧。","task_id":"t1","reference_ids":[]}],
  "objects":[],
  "claims":[{"claim_id":"c1","revision":1,"record_id":"r1","kind":"experience","text":"不算紧","condition":null,"exception":null,"span":[0,3]}],
  "evidence":[{"evidence_id":"e1","revision":1,"asset_id":"s1","locator":{"type":"file"},"checked":false}],
  "links":[{"link_id":"l1","revision":1,"from_type":"record","from_id":"r1","predicate":"cites","to_type":"evidence","to_id":"e1","note":null}],
  "annotations":[],
  "followups":[{"followup_id":"f1","record_id":"r1","annotation_id":null,"task_id":null,"question":"戴手套呢？","department":"体验组","requested":false,"reason":null,"status":"open","owner_id":null,"result":null}],
  "decisions":[{"decision_id":"d1","record_id":"r1","annotation_id":null,"revision":2,"actor_id":"a1","at":"2026-01-01T01:02:00Z","kind":"contribution","value":"confirmed","basis":null,"method":null,"target_version":null,"result":null}]
}
```

另一个合成场景是独立材料库供数。以下是两次部分交付的 selection 及第二次新增标注的行示例，非完整包。第一包只有获准副本，第二包引用同版资料和获准定位。第二包的 actors、evidence 分别包含 a2 和 e2，e2 指向 s2 的工作表“参数”B7:B7。两次 records、claims 均为空。

```json
{
  "first":{"asset_ids":["s2"],"task_ids":[],"record_ids":[],"annotation_ids":[]},
  "second":{"asset_ids":["s2"],"task_ids":[],"record_ids":[],"annotation_ids":["n1"]},
  "row":{"annotation_id":"n1","revision":1,"task_id":null,"record_id":null,"object_id":null,"evidence_id":"e2","actor_id":"a2","at":"2026-01-02T01:00:00Z","field":"厚度","raw":"1.20","unit":"mm","condition":"未涂覆","exception":null,"action":"entered","value":"1.20","candidate_id":null,"note":null}
}
```

## 授权与批次

按项目、接收人、用途、有效期和授权范围分包。grant.mode 为 original 时仅逐件批准的原件可随包，也可降为副本或引用。copy 只许经审查的副本或引用，需检查隐藏表、批注、元数据及嵌入对象。knowledge 只许核准知识、结构化结果和最少引用，禁附件、未经许可的原话、原始值与可还原原文的定位。若 raw 未获准，不得输出该标注，改由企业另行编写获准摘要并复核。internal 只供内部处理，禁止生成外发包。无有效授权默认 internal。到期或撤回后停发、停下载并通知已收方登记处置回执。离线副本无法远程销毁，重入必须按当前授权复核。

只交知识如需脱离讲解原话，须由企业另建独立手填标注，使用获准引用与获准原值，不能直接剪断既有知识点的原话外键。无可共享引用时另作独立授权讲解摘要，须由讲解人重新表述并确认可共享，不能伪造历史原话。

每轮准备固定 batch_id、round 和资料版本。首轮 round=1，previous_package_id=null。追问沿用 batch_id，轮次递增，指向触发追问的上轮包。一次发包可收到多次部分回传，各自分配 package_id，reply_to 均指本轮原始发包。同轮新增项须符合预先允许的来源和范围。超范围补件隔离待重新授权，不得因录入人有权查看即准予带出。接收方逐包保留差异，不用上传顺序判新旧。跨轮旧回复隔离待比较，禁止覆盖。未返回的项仍开放，无自动催办或整批完成推断。独立供数无邀请时 reply_to=null。

盲核材料以 blind 模式分别准备，绑定同一获准资料版本、定位清单与 codebook，隔离接收人和任务标识，本地保存对应表。仅给中性问题、必要来源和定位，不含候选、任何已有答案、核实状态、他人身份或含提示的文件名。盲核专用 evidence 只含 evidence_id、revision、asset_id、locator。脱敏后无法独立判断则阻止发出。平台支持企业独立填写、分包回传及收件对照。研究编码、配对分析、裁决和一致率计算均在平台外。候选核实结果不得当作独立盲核。

## 三种范围与接收规则

1. **任务包**采用独立 `yanji.task/1`。ZIP 含 manifest.json、data.json 及获准的 files/{asset_id}，无工作簿。清单沿用上述字段，contract 改为任务契约，scope 固定 partial，record_ids、annotation_ids 为空。data.json 默认只含 project_id、snapshot_revision、project、batches、tasks 和 assets，review 和 blind 按上文增加各自允许的数组。允许自由邀请时 tasks 与 task_ids 同为空，邀请说明写入获准背景。仅保留指定任务与授权参考资料，previous_id 一律置 null，背景须经发送者核准。缺背景时阻止发包，可改写为获准摘要。接收预览逐项核对项目、卡片修订和资料版本。相同项目 ID 仍需用户确认加入，选择另建则重发本地 ID 并保存私有映射。
2. **部分交付**从四类获准集合起算，逐项核准其必要依赖后再冻结 selection。无讲解时仍可仅交资料、任务或结构化标注。按所选目标带出获准知识点、对象、证据、跟进、决定及必要化名，不沿资料反向抓取答案。只保留双端均在范围内的关系。未授权题目从 tasks 与 reference_ids 移除，非必需的主答题越界置 null，若会使 resolution 失去上下文则阻断。越界 previous_id 置 null，过滤 asset_ids。标注若失去必要定位、所指对象或原话依赖亦阻断，不能虚构替代项。不得沿补充链、共同对象、共用资料反查其他原话。含未授权信息的背景、自由文本、附件、引用或验证依据必须人工核对，不能安全分离时阻止发包或缩小选择。不得静默删掉选中目标的跟进、必要依据或变更专业结论。涉及其他题的同段原话默认整段排除，用户确认新范围后重新生成。排除详情只在本地展示。
3. **完整交付**仍须核对背景、全部内容与独立附件清单。交付可用于隔离暂存和人工汇交，不能直接覆盖项目。按项目、实体 ID、版本比较，变更或基础版本不匹配时保留双方，人工复核后新建修订。不同作者的同对象意见各自保留。缺失项不代表删除。任务包导入及交付汇交分入口，契约错用即拒绝。

接收时分别记录收件、隔离、接纳或拒绝。回执字段为 receipt_id、package_id、sha256、batch_id、round、at、状态 status（received、quarantined、accepted、rejected 或 disposed）、接收方代号 recipient、逐项结果 items（type、id、revision?、outcome 和 reason?）。outcome 取 new、duplicate、conflict、excluded。接纳指接收已授权交付，不表示通过专业核实。回执追加、不可改写，原包重传复用首次收件回执。经授权可另导出无原话回执，禁止自动外发。

## Excel 映射

工作表依次为 项目、贡献者、批次、任务、资料、记录、对象、知识点、证据、关系、标注、跟进、决定。项目表一行含 project_id、snapshot_revision 和 project 各字段，其余顺次对应字典的十二个数组。首行按字典顺序写英文原键，每个元素一行，空表保留表头。跟进表固定 followup_id、record_id、annotation_id、task_id、question、department、requested、reason、status、owner_id、result，直接遍历 followups，包含关闭项。不得另按正文、勾选或提示过滤。

字符串以文本单元格写入，禁用公式、宏、外链、隐藏表和批注。ID 与时间始终为文本，布尔写逻辑值，整数超 15 位写十进制文本，null 留空，数组及定位对象写紧凑 JSON。超单元格或工作表容量时拒绝并建议拆包，禁止裁切。导出后独立回读按键对齐，比较类型、值、行数和唯一性，空表也须验列。

离线可读视图按批次列出任务背景、授权及可见项，资料可单独打开，标注按行显示来源位置、原值、单位、条件和处理结果，讲解可切换原话及引用，跟进按目标回查。缺原件、未核实与不可定位分别标记。接收回执从本地台账独立展示。不得按关联扩展包外内容，原文按文本渲染，禁止执行附件脚本。

## 本地接口

创建入口 POST /api/v07/projects 接收 request_id 与 project 对象，按操作者去重，返回 201、project_id 和初始 snapshot_revision=1。加入外部任务前可先在隔离区读取清单，以原项目 ID 建立空接收空间，须确认来源且不可覆盖已有项目。以下为项目内操作。

拟定前缀 `/api/v07/projects/{project_id}/`。本机同源、会话校验、项目权限检查适用于所有路由。所有 POST 含 request_id 和 snapshot_revision，前者按项目和调用者去重（操作名参与载荷比较），同键不同载荷拒绝。预览与导出登记只写技术回执，不推进业务修订。先在已授权范围内查同键回执，再校验修订。同键同载荷已提交则复用原回执，即使此时修订已前进。业务写入与命令回执同事务。写入成功返回最新 snapshot_revision，失败不推进修订。身份取已选且获准的本地操作者，禁止请求体冒充决定人或实际录入者。导入先选目标工作区，另建时使用新项目 ID。

| 方法与相对路径 | 请求补充字段 | 成功结果 |
|---|---|---|
| POST batches | batch_id?、round、previous_package_id?、instruction、mode、codebook? | 201，返回 batch_id 和轮次，追问只增新轮 |
| POST tasks | batch_id、task_id?、base_revision?、question、completion?、asset_ids | 201 新建或 200 修订，返回 task_id、revision。排序独立于任务内容 |
| POST assets | multipart 获准文件、label、version、previous_id?、source、library_id?、source_key、form、grant_id | 201，返回 asset_id、sha256、预览状态 |
| GET requests/{request_id} | 无 | 200 原回执，202 处理中，404 未登记。断线先查，未登记按原键及原载荷重试 |
| GET snapshot | 无 | 200，当前授权视图和 snapshot_revision |
| POST records | record_id?、base_revision?、text、actor_id、editor_id?、task_id?、reference_ids 及本段关联的 objects、claims、evidence、links、followups 数组 | 201 新建或 200 更新，返回 record_id、revision。更新要求基版匹配，整段事务保存 |
| POST annotations/preview | batch_id、evidence 数组、候选或手填 rows、共享条件、排除项 | 200，返回 preview_id 与逐项位置、差异、冲突及可选项，不产生人工判断 |
| POST annotations | preview_id、显式选中的逐行结果 rows（标注字段，服务端登记身份时间，修订附基版） | 201，原子写入选中项并逐行返回 annotation_id、revision，过期或越界整批拒绝，允许缩小范围重试 |
| POST decisions | record_id?、annotation_id?、revision、kind、value、basis?、method?、target_version?、result? | 201，返回服务端登记的 decision_id、actor_id、at |
| POST exports/preview | contract、batch_id、round、scope、selection、逐件 forms 映射、核准 background、grant_id、reply_to? | 200，返回 preview_id、counts、拟交付投影、排除原因和附件清单，预览仅本地可见 |
| POST exports | preview_id、approved=true | 201，返回 package_id、sha256。预览绑定操作者、接收人、范围、摘要和修订，资料或授权变化须重审 |
| GET exports/{package_id} | 无 | 200，授权有效期内下载已校验 ZIP |
| POST imports/preview | multipart 上传包、expected_contract、外部 sha256 | 200，返回 preview_id、差异、冲突和缺失依赖，不写业务表 |
| GET receipts/{receipt_id} | 无 | 200，返回获准回执与逐项结果 |
| POST receipts | package_id、status、items | 201，追加授权处置回执，返回 receipt_id，已隔离未消除冲突不得接纳 |
| POST imports | preview_id、mode 取 join、fork 或 stage | 201，返回 receipt_id 与暂存项数。任务包限前两种，交付只允许 stage |

错误体固定 code、field?、request_id、retryable 布尔值，不回显敏感文本。400 MALFORMED 格式损坏，403 SCOPE 越权，409 STALE 修订或预览过期，409 CONFLICT 同键异值，422 INVALID 引用、状态或摘要错误，503 BUSY 数据库忙，507 STORAGE 空间不足。过期先刷新并人工比较，存储错误保留未保存的编辑缓冲并阻止静默切换，恢复空间后按原请求重试。成功回执必须在落盘并复验后返回。

## T08 验收与责任

契约开发负责人维护字典与读写器，测试负责人用独立读取工具交叉检查，企业资料负责人确认可发送范围，课题组接收人核对可研究性。以下均为待执行用例。

| 编号 | 操作与验收判据 |
|---|---|
| T08-1 | 按示例导出，十二张明细表合计 10 行，跟进 1 行，决定仅本人确认。再分别只留 question 或 department，均仍为 1 行，短评不得产生验证结论 |
| T08-2 | 新增另一题及专属标记字符串，建立跨题补充关系。只发第一题，解包检查全部成员、工作簿共享字符串及元数据，标记命中数为 0。普通任务包必须带批准背景且无答案 |
| T08-3 | 同一材料导入另一项目，伪造跨项目证据、失效修订、未核实却通过或已解决，逐项拒绝且库状态不变。改原话后旧决定不可随新版本导出 |
| T08-4 | 分别破坏附件摘要、工作簿一行、清单计数和版本号，逐项阻止接收。重传同包只生成一份回执。预览后更换资料，提交返回 409 |
| T08-5 | 两人对同一对象给出不同感受，保留两条记录，无自动错误判定。输入以等号开头的原话，回读为原文本且无公式 |
| T08-6 | 按独立库示例先交资料再补标注。首包一份副本、零讲解、零作者，次包一条标注可回指 B7。仅引用时显示原件缺口。把同一包改为 internal 后应拒绝外发，knowledge 模式夹带附件亦拒绝 |
| T08-7 | 预览同表 4 行，分别为同条件可采纳、单位缺失、例外、未选。仅采纳第一行。采纳本身不登记核实决定，显式核实第一行后其余行仍未核实。篡改基版后整批拒绝，不新增结果 |
| T08-8 | 一轮分两包回传，重送第一包，保留两份独立收件回执。下一轮再收旧轮新答复须隔离。撤销授权后拒绝旧包再入库 |
| T08-9 | 分发两份盲核材料，比较来源定位和规则版本应一致。检查候选、他人结果、提示文字与身份标记零泄露，独立评分不进入平台 |

待导师确认知识类型与关系词表、整题结论是否需另行交换，默认按本文最小词表、仅交换记录或标注级决定。待企业确认化名规则、附件审批人、可共享背景和身份核验方式，默认自报、无附件、未经授权不出包。待接收人确认 Excel 列名及大包拆分方式，默认稳定英文键、超限人工分批。以上建议不构成签字确认。
