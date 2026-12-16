# P0-08　交付契约与接口设计

状态为开发前提案。平台 v0.6.3 的 `platform/exports.py` 生成 schema 0.4、`yanji.delivery/1` 快照，`platform/supply_api.py` 提供 /api/v04 预览与导出。下文新接口与格式均待实现。旧包走独立只读识别入口，不按新包猜测缺失字段。成果用于课题组离线研究，交付包不能用于恢复工作库。

## 交付基本单元

一个 ZIP 对应一个项目的一次不可变快照。根目录固定 manifest.json、data.json、review.xlsx，另可包含逐件授权的 files/{asset_id}。文件名只用安全标识，无原路径。data.json 是交换依据，Excel 是同一投影的人工检查视图。可读页由接收端离线渲染 data.json，不另带 HTML。缺表、缺字段、截断、计数或值不一致均阻止交付。无历史、缓存、工作库、草稿、自动候选或隐式附带的原件。已保存且明确纳入的未核实意见可交付，必须保留其状态。

**manifest.json 字典**（全必填）

| 字段 | 类型与约束 |
|---|---|
| contract / package_id / created_at | 固定 yanji.delivery/2，随机批次 ID，生成时间 |
| project_id / snapshot_revision | 与 data.json 相同的 ID 和正整数，取预览冻结值 |
| scope / selection | full 或 partial，selection 为本次获准的记录 ID 数组，去重且与导出记录集合相等。full 指项目当前全部可交付记录，附件仍须单独批准 |
| reply_to? | 普通交付及无答案任务包为 null。受邀回包填原任务包的 package_id、snapshot_revision 和 sha256 三字段对象，接收端对照发包登记及授权范围，不匹配则隔离。回包采用 partial 交付，受邀方独立修订不能覆盖发送方基版 |
| counts | 以 data.json 每个数组名为键的非负整数对象，空表计 0 |
| files | 数组，每项含 path 字符串、bytes 非负整数、sha256 小写十六进制 64 位。覆盖除清单自身以外全部成员，摘要按原始字节计算 |

拒绝重名、路径穿越、链接、未声明成员、缺件及摘要不符。清单与内容一同被改写仍可能自洽，摘要不能认证来源。收件人通过批准渠道核对 ZIP 外部摘要和发件范围，再在隔离区校验。相同批次同摘要重复导入返回已有回执，异摘要隔离。不同批次相同记录 ID 与版本但内容不同，进入冲突队列，禁止覆盖。

## data.json 字段字典

UTF-8，无重复键。顶层含 project_id、snapshot_revision、project 对象和下表各数组，空集写 []。所有键必填，? 表示值允许 null。未另注明的文字为非空字符串，ID 为区分大小写的 ASCII 字母数字、下划线或短横线，1–64 位，生产新 ID 使用随机 UUID。时间为 UTC RFC 3339。序号、修订号均为正整数。禁止未知字段及枚举，未知契约暂停导入并报告版本。外键始终连同根 project_id 校验，禁止同名文件、相同哈希、相同编号自动跨项目匹配。

| 对象或表 | 字段及业务含义 |
|---|---|
| project | name 展示名，category 品类名，custom 布尔值标识自定义，background 本次允许分享的背景，nature 取 real、synthetic 或 unknown。来源混杂时分批，未知不得计真实验收 |
| actors | actor_id，alias 项目内化名，identity 取 declared 自报或 checked 已核对身份。身份核对人及凭据在受控本地登记，包内无凭据 |
| tasks | task_id，revision，question 主问题，completion? 任务完成说明，asset_ids 可参考的资料 ID 数组。每张卡通过项目外键读取 background，脱离项目展示时同步展示该背景 |
| assets | asset_id 唯一指向一版资料，version 版本标签，label 获准的展示名，sha256 原字节摘要，previous_id? 上一版资料 ID，included 布尔值与附件清单一一对应。换版新建 ID，旧证据不自动移位 |
| records | record_id，revision，actor_id 原讲解者，operator_id 实际录入者，editor_id? 整理人，均指向 actors，at 保存时间，sequence 项目内讲解顺序，text 专家原话，task_id? 主答题，reference_ids 仅供参考的题 ID 数组。序号可有间隔，允许无题、跳题、续讲 |
| objects | object_id，label 显式命名的对象，code? 编号。对象可供多条记录复用，标题不生成对象 |
| claims | claim_id，revision，record_id，kind 取 fact 事实陈述、judgment 判断、experience 感受或 hypothesis 假设，text 单条知识表述，condition? 适用条件，exception? 例外，span? 原话 Unicode 码点区间 [起,止)，从 0 计。概括改写不伪造原文区间 |
| evidence | evidence_id，revision，asset_id，locator 定位对象，checked 布尔值指人已核对该位置。多处依据分行，同处可复用。无资料依据的口述保留原话，禁止虚造证据 |
| links | link_id，revision，from_type、from_id、predicate、to_type、to_id 定向关系，note? 人工说明。两端类型和谓词见下表 |
| followups | followup_id，record_id，question? 后续问题，department? 建议咨询部门，requested 布尔值指主动勾选，reason? 未核实原因，status 取 open、assigned、closed，owner_id? 接手人指向 actors，result? 处理记录 |
| decisions | decision_id，record_id，revision 所针对记录修订，actor_id 决定人，at 时间，kind、value 见下文，basis? 人工依据，method? 验证方法，target_version? 所验对象版本，result? 验证结果说明。每次动作独立一行，历史保留本地，交付仅带当前修订各类有效末次动作 |

**定位与关系**

locator 按 type 严格选字段。page 用 page 正整数及 rect?，image 用 rect，sheet 用 sheet 工作表名和 range 单个 A1 矩形，text 用 start、end 码点区间及 rendition 提取版本，model 用 node 稳定节点标识与 camera 长度 16 的有限数数组（列主序世界到视图矩阵），file 仅用 type 并标为整件。rect 为左上原点的 [x,y,w,h]，均归一化，宽高为正且不越界。不可定位时允许标整件，不把整件计为精确位置。缺原件时接收方标为不可复核，保留发送方 checked 值。

| from_type | predicate | to_type | 规则 |
|---|---|---|---|
| record | supplements 或 differs | record | 续讲或不同意见，禁止自环，补充链不得成环 |
| record 或 claim | concerns | object | 显式指认对象，允许零到多个 |
| record 或 claim | cites | evidence | 整段引用不自动分配给每个知识点 |
| claim | supports 或 challenges | claim | 保留相反判断，禁止自环，不推断对错 |
| object | part_of | object | 显式组成关系，禁止环，note 记录限定条件 |

同一五元组只保留一条关系。记录原话、对象绑定、知识点、证据、相关关系或任务语境变更须使受影响记录修订递增，旧决定失效。不得仅用题号、显示序号或对象名关联。

**决定与跟进约束**

- kind=contribution 时 value 为 confirmed 或 withdrawn，默认仅本人可确认原话。此操作不改变核实或验证状态。
- kind=check 时取 checked 或 unchecked，kind=resolution 取 resolved 或 unresolved，kind=validation 取 passed、failed 或 pending。无决定分别视为未确认、未核实、未解决、待验证。只有授权人员可登记，核实、解决及通过或未通过验证必须有 basis。验证通过或未通过另须填 method、target_version 和 result。resolution 仅针对当前段对主问题的答复，须存在 task_id，记录级决定不得代替整题结论。
- resolved 或 passed 要求同版 check=checked 且所引位置已核对。passed 还须至少一处指向所验版本的已核对依据。决定的 basis 或验证 result 去首尾空白后仅为“未核实”“待核实”“未知”时，拒绝作为已核实、解决或通过的凭据。更复杂的语义矛盾交人工复核，未消除前不生效。撤销核实时同事务撤销冲突结论，否则整笔拒绝。系统不从短评、否定词、评分或勾选跟进推断决定。
- requested 为真，或 question、department 任一去空白后非空，即保存跟进行。纯空白归 null。存在多项就保留多行，assigned 必有 owner_id，closed 必有处理人及 result。关闭跟进不等于验证通过。无有效字段的空白新行不落库，已存在的行不可因取消勾选静默删除。

## 合成示例

以下是完整的 data.json 示例。资料摘要采用三个 ASCII 字节 abc 的 SHA-256，仅用于校验演示。任务可跳过，对象可以为空。本例有一段无对象原话、一个知识点、一处整件引用和一条未勾选的跟进。无验证结论。

```json
{
  "project_id":"p1","snapshot_revision":7,
  "project":{"name":"练习一","category":"收纳盒","custom":true,"background":"比较两种开启手感","nature":"synthetic"},
  "actors":[{"actor_id":"a1","alias":"讲解甲","identity":"declared"}],
  "tasks":[{"task_id":"t1","revision":1,"question":"开盖时有什么感受？","completion":null,"asset_ids":["s1"]}],
  "assets":[{"asset_id":"s1","version":"A","label":"练习文本","sha256":"ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad","previous_id":null,"included":false}],
  "records":[{"record_id":"r1","revision":2,"actor_id":"a1","operator_id":"a1","editor_id":null,"at":"2026-01-01T01:00:00Z","sequence":1,"text":"不算紧。","task_id":"t1","reference_ids":[]}],
  "objects":[],
  "claims":[{"claim_id":"c1","revision":1,"record_id":"r1","kind":"experience","text":"不算紧","condition":null,"exception":null,"span":[0,3]}],
  "evidence":[{"evidence_id":"e1","revision":1,"asset_id":"s1","locator":{"type":"file"},"checked":false}],
  "links":[{"link_id":"l1","revision":1,"from_type":"record","from_id":"r1","predicate":"cites","to_type":"evidence","to_id":"e1","note":null}],
  "followups":[{"followup_id":"f1","record_id":"r1","question":"戴手套呢？","department":"体验组","requested":false,"reason":null,"status":"open","owner_id":null,"result":null}],
  "decisions":[{"decision_id":"d1","record_id":"r1","revision":2,"actor_id":"a1","at":"2026-01-01T01:02:00Z","kind":"contribution","value":"confirmed","basis":null,"method":null,"target_version":null,"result":null}]
}
```

## 三种范围与接收规则

1. **无答案任务包**采用独立 `yanji.task/1`。ZIP 含 manifest.json、data.json 及获准的 files/{asset_id}，无工作簿。清单沿用上述字段，contract 改为任务契约，scope 固定 partial，selection 改存任务 ID。data.json 只含 project_id、snapshot_revision、project、tasks 和 assets。允许自由邀请时 tasks 与 selection 同为空，邀请说明写入获准背景。仅保留指定任务与授权参考资料，previous_id 一律置 null，背景须经发送者核准。缺背景时阻止发包，可改写为获准摘要。接收预览逐项核对项目、卡片修订和资料版本。相同项目 ID 仍需用户确认加入，选择另建则重发本地 ID 并保存私有映射。
2. **部分交付**从获准记录 ID 起算，只取这些记录的知识点与明确获准的对象、证据、资料、跟进、决定及必要化名。只保留双端均在范围内的关系。未授权题目从 tasks 与 reference_ids 移除，主答题越界置 null，若会使 resolution 失去上下文则阻断。越界 previous_id 置 null，过滤 asset_ids。不得沿补充链、共同对象、共用资料反查其他原话。含未授权信息的背景、自由文本、附件、引用或验证依据必须人工核对，不能安全分离时阻止发包或缩小选择。不得静默删掉选中记录的跟进、必要依据或变更专业结论。涉及其他题的同段原话默认整段排除，用户确认新范围后重新生成。排除详情只在本地展示。
3. **完整交付**仍须核对背景、全部内容与独立附件清单。交付可用于隔离暂存和人工汇交，不能直接覆盖项目。按项目、实体 ID、版本比较，变更或基础版本不匹配时保留双方，人工复核后新建修订。不同作者的同对象意见各自保留。缺失项不代表删除。任务包导入及交付汇交分入口，契约错用即拒绝。

## Excel 映射

工作表依次为 项目、贡献者、任务、资料、记录、对象、知识点、证据、关系、跟进、决定。项目表一行含 project_id、snapshot_revision 和 project 各字段，其余顺次对应字典的十个数组。首行按字典顺序写英文原键，每个元素一行，空表保留表头。跟进表固定 followup_id、record_id、question、department、requested、reason、status、owner_id、result，直接遍历 followups，包含关闭项。不得另按正文、勾选或提示过滤。

字符串以文本单元格写入，禁用公式、宏、外链、隐藏表和批注。ID 与时间始终为文本，布尔写逻辑值，整数超 15 位写十进制文本，null 留空，数组及定位对象写紧凑 JSON。超单元格或工作表容量时拒绝并建议拆包，禁止裁切。导出后独立回读按键对齐，比较类型、值、行数和唯一性，空表也须验列。

## 本地接口

创建入口 POST /api/v07/projects 接收 request_id 与 project 对象，按操作者去重，返回 201、project_id 和初始 snapshot_revision=1。加入外部任务前可先在隔离区读取清单，以原项目 ID 建立空接收空间，须确认来源且不可覆盖已有项目。以下为项目内操作。

拟定前缀 `/api/v07/projects/{project_id}/`。本机同源、会话校验、项目权限检查适用于所有路由。所有 POST 含 request_id 和 snapshot_revision，前者按项目和调用者去重（操作名参与载荷比较），同键不同载荷拒绝。预览与导出登记只写技术回执，不推进业务修订。先在已授权范围内查同键回执，再校验修订。同键同载荷已提交则复用原回执，即使此时修订已前进。业务写入与命令回执同事务。写入成功返回最新 snapshot_revision，失败不推进修订。身份取已选且获准的本地操作者，禁止请求体冒充决定人或实际录入者。导入先选目标工作区，另建时使用新项目 ID。

| 方法与相对路径 | 请求补充字段 | 成功结果 |
|---|---|---|
| POST tasks | task_id?、base_revision?、question、completion?、asset_ids | 201 新建或 200 修订，返回 task_id、revision。排序独立于任务内容 |
| POST assets | multipart 原件、label、version、previous_id? | 201，返回 asset_id、sha256、预览状态 |
| GET requests/{request_id} | 无 | 200 原回执，202 处理中，404 未登记。断线先查，未登记按原键及原载荷重试 |
| GET snapshot | 无 | 200，当前授权视图和 snapshot_revision |
| POST records | record_id?、base_revision?、text、actor_id、editor_id?、task_id?、reference_ids 及本段关联的 objects、claims、evidence、links、followups 数组 | 201 新建或 200 更新，返回 record_id、revision。更新要求基版匹配，整段事务保存 |
| POST decisions | record_id、revision、kind、value、basis?、method?、target_version?、result? | 201，返回服务端登记的 decision_id、actor_id、at |
| POST exports/preview | contract、scope、selection、获准 task_ids 和 asset_ids、附件 original_ids、核准 background、接收范围 recipient（本地保留）、reply_to? | 200，返回 preview_id、counts、拟交付投影、排除原因和附件清单，预览仅本地可见 |
| POST exports | preview_id、approved=true | 201，返回 package_id、sha256。预览绑定操作者、接收人、范围、摘要和修订，资料或授权变化须重审 |
| GET exports/{package_id} | 无 | 200，授权有效期内下载已校验 ZIP |
| POST imports/preview | multipart 上传包、expected_contract、外部 sha256 | 200，返回 preview_id、差异、冲突和缺失依赖，不写业务表 |
| POST imports | preview_id、mode 取 join、fork 或 stage | 201，返回 receipt_id 与暂存项数。任务包限前两种，交付只允许 stage |

错误体固定 code、field?、request_id、retryable 布尔值，不回显敏感文本。400 MALFORMED 格式损坏，403 SCOPE 越权，409 STALE 修订或预览过期，409 CONFLICT 同键异值，422 INVALID 引用、状态或摘要错误，503 BUSY 数据库忙，507 STORAGE 空间不足。过期先刷新并人工比较，存储错误保留未保存的编辑缓冲并阻止静默切换，恢复空间后按原请求重试。成功回执必须在落盘并复验后返回。

## T08 验收与责任

契约开发负责人维护字典与读写器，测试负责人用独立读取工具交叉检查，企业资料负责人确认可发送范围，课题组接收人核对可研究性。以下均为待执行用例。

| 编号 | 操作与验收判据 |
|---|---|
| T08-1 | 按示例导出，十张明细表合计 9 行，跟进 1 行，决定仅本人确认。再分别只留 question 或 department，均仍为 1 行，短评不得产生验证结论 |
| T08-2 | 新增另一题及专属标记字符串，建立跨题补充关系。只发第一题，解包检查全部成员、工作簿共享字符串及元数据，标记命中数为 0。任务包必须带批准背景且无答案 |
| T08-3 | 同一材料导入另一项目，伪造跨项目证据、失效修订、未核实却通过或已解决，逐项拒绝且库状态不变。改原话后旧决定不可随新版本导出 |
| T08-4 | 分别破坏附件摘要、工作簿一行、清单计数和版本号，逐项阻止接收。重传同包只生成一份回执。预览后更换资料，提交返回 409 |
| T08-5 | 两人对同一对象给出不同感受，保留两条记录，无自动错误判定。输入以等号开头的原话，回读为原文本且无公式 |

待导师确认知识类型与关系词表、整题结论是否需另行交换，默认按本文最小词表、仅交换记录级决定。待企业确认化名规则、附件审批人、可共享背景和身份核验方式，默认自报、无附件、未经授权不出包。待接收人确认 Excel 列名及大包拆分方式，默认稳定英文键、超限人工分批。以上建议不构成签字确认。
