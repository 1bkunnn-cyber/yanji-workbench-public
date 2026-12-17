# G1-D　数据模型、交换格式与本地接口

**冻结范围**　v0.7.0 的设计基线。实现和验收尚未完成。以 [G0 字段字典](../contracts.md) 及 [G1-A 契约增量](delta.md) 为规范性输入。本文列出完整表集合、继承字段的变更和冲突裁定。新格式按本文执行，旧格式保持原义。面向用户的办理步骤见[工作台](workbench.md)与[协作流程](flows.md)。

## D01　类型、键与关系

JSON 必须为 UTF-8 无 BOM，不接受重复键、未声明字段、无效 Unicode、非有限数或隐式类型转换。以下字段均须出现，? 允许 null，数组为空写 []。ID 按 G0 字符集及长度，生成用随机 UUID v4。时间为 UTC 秒精度 YYYY-MM-DDThh:mm:ssZ。整数限 0 至 9007199254740991，修订、代次、轮次、序号从 1 起。布尔只取 true 或 false。用于测量的原值、公差、上下界及单位均为字符串，保持精度与原文。摘要均为小写 64 位十六进制 SHA-256。

**本地持久化**　项目内键一律加 project_id，关联键同时包含项目。实体标识终身不复用，历史按（标识、revision）追加，当前指针唯一。资料每版新 asset_id。外部项目只经已授权的项目映射进入，外部同名、同摘要均不自动合并。索引至少覆盖目标与版本、授权接收方与有效期、轮次与分派、来源行、回执目标及请求去重键。收件暂存区与正式实体分离，迁移、冲突或隔离不得改变当前指针。

- 本地保留 delta 的 focus、object_matches、operations、父子分派映射、accepted_items、lineage、授权凭据及历史。代录身份内联于每个贡献修订，禁止另存一个可覆盖本人的署名。草稿按空间、操作者、项目和 draft_id 隔离，显式保存才产生正式修订。
- 批次主键（batch_id、round），分派主键（assignment_id、generation），每个代次仅属一个轮次、一个接收方。转交原子停用原代次并生成下一代。子分派使用新 ID 和有效授权交集。分派祖先、改派原因和旧轮多个前序关系只存本地。每项映射保留来源包、来源项、题目与修订，禁止用单个前包号代替图中的多条引用。
- 交付项与应收要求为多对多。一个版本的业务实体在同一包内至多一个当前值。各明细外键必须恰好命中一个包内实体，明确允许的外部依赖除外。资料位置、条件、原话、知识点、对象配对、题意或关联变化须按影响链递增相关修订并使旧决定失效。采纳、核对原文、专业核实、验证、接纳分别存储。

## D02　交换格式与工作簿

### 封套

三个格式均为 ZIP，根目录只含 manifest.json、data.json 和下表允许的附加成员。无目录占位、绝对路径、反斜线、点段、重名、链接、嵌套归档或加密成员。仅允许存储与 Deflate，读取时同时核对实际解压长度和摘要。开放邀请可以没有题目，纯供数可以没有讲解。

| contract | data.json 顶层键 | 附加成员 |
|---|---|---|
| yanji.task/2 | project_id、snapshot_revision、project、batches、tasks、assets、requirements、positions、rows、candidates | 逐件批准的 files/{asset_id} |
| yanji.delivery/3 | project_id、snapshot_revision、project 及下列工作簿全部明细数组 | review.xlsx 必有，另可带逐件批准的 files/{asset_id} |
| yanji.receipt/1 | project_id、snapshot_revision、events、results、notices | 无 |

manifest.json 对任务与成果继承 G0 的 contract、package_id、created_at、project_id、snapshot_revision、scope、selection、grant、reply_to、counts、files。增加 sender（签发端代号）、assignment、signature。grant 增加 revision、can_delegate 布尔值。assignment 为 {assignment_id,generation,batch_id,round}，自主供数可 null，任务必填。任务 scope=partial，record_ids 与 annotation_ids 为空。受邀成果 reply_to 在原五字段上增加 assignment_id、generation，须与本包直接分派匹配。任务及自主供数 reply_to=null。回执封套只含 contract、package_id、created_at、project_id、snapshot_revision、sender、grant、assignment、counts、files、signature，关联目标包写入事件。每包单一接收方及授权，不通过嵌入历史包交换回执。

三类包的 project_id、snapshot_revision 与正文一致，修订是签发端快照号，不跨设备比较大小。counts 覆盖正文每个顶层数组，files 覆盖所有非清单成员。selection 仍以四个数组反映包内实际投影，包含为解释所选目标而显式批准的资料引用。全量、部分和增量按 G0 与 delta 组合，增量通过 items 中的基版体现，禁止凭缺席删除。

### 字段裁定

下表中用“沿用”时，逐字段采用 G0 同名表的字段、类型和枚举。每项按首个 ID 唯一，组合键另列。除明列变动外不改字段名。

| 表 | 冻结字段及引用 |
|---|---|
| project、actors、objects、evidence、links、followups、decisions | 沿用。project 是单个对象。evidence 只进成果，按 G0 locator 定位。各决定的 revision 指向记录或标注目标，新增决定不覆盖旧记录。纯供数允许 actors 为空 |
| batches、tasks | batches 沿用并移除 previous_package_id，每包一行。tasks 沿用并增加 theme? 主题文本，归属本轮。参考资料均须有可见资料行 |
| assets | 沿用。reference 不得有附件，original 或 copy 要求附件存在、摘要一致。裁切副本重新编号和定位，原版映射只存本地 |
| requirements | requirement_id、task_id?、task_revision?、instruction、asset_ids、must_review 布尔值。题目及修订同空或同在。由任务下发，回件按直接分派登记引用，未约定的自主供数不伪造应收项 |
| positions | position_id、revision、asset_id、locator。任务中的中性定位，无判断字段。盲核只允许获准原始材料与中性说明，不能携带预标、答案或推断作者的附加字段 |
| rows | row_id、asset_id、field、source_key、sheet、range、source_sha256。前三者联合唯一。同版排序或过滤不改变行标识。跨版仅当来源、经批准业务键、字段和行对应均唯一且无冲突时沿用 row_id，否则人工配对。拆并行另取新键。摘要覆盖该单元的 {raw,unit,condition,field}，禁止以行号充当身份 |
| candidates | candidate_id、revision、task_id、position_id、position_revision、row_id?、field、raw、unit?、condition?、suggestion、nature、origin、rule_version。nature 沿用 quantities 的性质枚举，非数值取 unknown，origin 为获准的生成途径文本，rule_version 为非空规则版本。仅 review 模式可非空。准备方预标与企业供给分别存储，缺位置不可出包 |
| records、claims | records 沿用，代录与实际署名分别保存。claims 沿用。只交正式修订。多题直答时 records.task_id 为首要直答题或 null，reference_ids 不与直答重叠 |
| answer_spans | record_id、revision、start、end、task_id、task_revision，前五项联合唯一。0 ≤ start < end ≤ 原话码点长度。相同区间可答多题，不按参考推算完成 |
| annotations | 沿用并增加 operator_id、editor_id?、row_id?、candidate_revision?、answer_task_ids。候选键及修订同空或同在，指向本分派冻结的建议。手填无候选。来源为表格时按 row_id、来源 asset_id 和 field 指向 rows。answer_task_ids 去重且包含非空主答题，同一标注可答多题 |
| bindings、comparisons | 按 delta 第 2 节的字段及枚举。bindings 键（binding_id、revision），comparisons 键（claim_id、revision）。比较条件与知识点相同。角色未确定只保留普通讲解；已明确两端角色但未表述高低偏好时可取 unspecified。标注唯一 source 和 annotations.evidence_id 一致，其他获准依据以 basis 追加 |
| quantities | annotation_id、revision、nature、operator、lower?、upper?、lower_inclusive?、upper_inclusive?、nominal?、minus?、plus?。复合键为前两项，枚举见 delta 第 3 节。原值和条件取标注。区间四字段同时填或空，公差后三字段同填或空，不得把标称值当作实测 |
| source_checks | check_id、target_type、target_id、target_revision、evidence_id、evidence_revision、actor_id、at、result。目标为 record 或 annotation，结果 matched、different、unclear，仅核对原文 |
| items | item_id、target_type、target_id、revision?、payload_sha256、base_revision?、base_sha256?、depends_on、requirement_ids、members。目标为 asset、task、record 或 annotation。成员引用 {table,key}，key 为按主键顺序的值数组。依赖为 {target_type,target_id,revision,payload_sha256} 数组，资料 revision=null。基版字段同空或同在，资料另版另项，无基版。 |

每个成果根项须能在相应实体表定位。members 包含自身及其获准的必要上下文，允许共享，不含 items 自身。除项目及批次外，每条明细都须至少被一个根项覆盖。依赖图禁止自环和循环。外部依赖只允许指向同一接收范围已接纳的同版项，不能借此外接包内必需外键。对端缺基线则挂起受影响项。新增题或附件若超过原授权，须重新批准才能输出。

### 成果工作簿

固定顺序为 项目、贡献者、批次、任务、资料、记录、对象、知识点、证据、关系、标注、跟进、决定、答复片段、来源行、位置绑定、比较、数值说明、原文核对、交付项。首表一行含 project_id、snapshot_revision 和展平的 project。其余 19 张表按顺序对应 actors、batches、tasks、assets、records、objects、claims、evidence、links、annotations、followups、decisions、answer_spans、rows、bindings、comparisons、quantities、source_checks、items。无数据也须保留表头。首行英文原键，先 G0 顺序再追加新字段，新表按本页或 delta 列举顺序。只比较键和值，不按行号关联。

沿用 G0 文本、逻辑值、整数与空值映射。数组和对象写 D03 规范文本。拒绝超长单元格、静默截断、公式、外链、隐藏行列、批注、缩略图和宏。反读检查列集合、主键、值、类型与计数。review.xlsx 不承载未选内容和本地台账。文件超限必须重新缩小选择，禁止用多张无键工作表接续一项。

## D03　可互验摘要

1. 数据值用 [RFC 8785 JSON 规范化方案](https://www.rfc-editor.org/rfc/rfc8785.html) 编码为 UTF-8。拒绝孤立代理项，原话不修剪、不归一化。集合字段（ID 集、members、depends_on、files）按单项规范化字节升序且无重复，数组区间、坐标、矩阵、主键元组和有序比较保持原顺序。顶层表数组按主键元组的规范化字节升序。小数测量按原字符串，坐标用有限 binary64。规范化后超出可表达范围拒绝。
2. 文件摘要为实际成员原字节的 SHA-256。包摘要为最终 ZIP 全部字节的 SHA-256，存本地台账及对端回执，不嵌入本包。重传必须取原 ZIP，不重压。安全解析后还须独立核对长度、清单、签名及语义。
3. 条目摘要输入固定为 {contract,project_id,target_type,target_id,revision,content}。content 是按 members 顺序取出的 {table,key,row} 数组，row 为该业务行完整获准字段。对 assets 行只去除传输状态 form、included，保留版本与获准摘要。禁止把 items、回执、包号、导出时间、工作簿或人员私有映射放入 content。对该对象规范化后取 SHA-256。依赖和要求映射由整包签名保护。不同授权投影不能互认等价。依赖、身份或可见语境改变须重新核对，不能只比较正文。
4. 请求摘要为规范化的 {method,path,body} 的 SHA-256，body 不含 request_id 和会话凭据，二进制字段替换为 {bytes,sha256}。先鉴权，后按项目、操作者和 request_id 查重，同键同摘要复用原结果，同键异摘要拒绝。

**互验向量**　以下为规范化层的最小字节样例，非完整条目。输入可任意调换对象键，输出须与下列单行完全一致，不含换行。其 SHA-256 为 `e0add506a618ab034cd0018acb8a3035eb85e8654a2e9eb8c3795681e773dfeb`。将字符串 1.20 改为 1.2 后必须不同。

```json
{"contract":"yanji.delivery/3","id":"r1","type":"record","value":"1.20"}
```

## D04　授权、签发与回执

**信任边界**　离线双方由各自授权管理员通过独立批准渠道预置对端签发公钥、指纹、机构代号、用途、项目范围、许可期间和撤销清单版本。首次使用必须核对指纹，不采用包内自报公钥。签发端用成熟密码库的 [RFC 8032 Ed25519](https://www.rfc-editor.org/rfc/rfc8032.html)，私钥由受控本机凭据存储保护，不进项目、包、普通备份和日志。密钥轮换须重新核准新指纹，旧钥保留只读验证记录。设备身份不能替代专家本人确认，也不能证明材料真实。签名不加密文件，带离须使用组织批准的介质与保密措施。

signature 固定为 {alg,key_id,value}，alg 为 Ed25519，key_id 为 32 字节公钥的 SHA-256 十六进制值，value 为 64 字节签名的标准 Base64（带填充无换行）。签名输入依次拼接 ASCII 文本 yanji-manifest-v1、单个 0x00 字节、去掉顶层 signature 后的完整清单规范化字节。先验证清单签名，再逐件对照被签名的 files 并校验受信发送者与授权范围。签发密钥权限区分任务、成果、回执和撤回。未授权设备即使数学验签通过也隔离。首次部署须用 RFC 8032 第 7.1 节测试向量和两端真实导出文件交叉验证。

本地权限取人员操作权限、当前授权台账、父分派上限和接收方许可的交集。生成、下载、复制、导入、接纳和发回执分别复验。过期、撤销、用途不符、时钟异常、可用授权或撤销清单已超管理员批准的有效期，一律暂停并提示更新。离线环境不能保证即时获知远端撤销。授权未配置时只允许本地内部准备，严格盲核隔离失败则不得按盲核发出。

**回执正文**　每包只针对一个原包及同一分派。允许批量签发多个独立回执文件。接收端先验证原包及本方台账匹配。发出撤回通知则由原发件方签发，接收处置结果由原收件人签发。三表固定如下。

| 表 | 键与字段 |
|---|---|
| events | receipt_id 唯一，package_id、sha256 为原包号及 ZIP 摘要，batch_id、round、at、status、previous_receipt_id?。status 取 received、quarantined、accepted、rejected、withdrawn、disposed。首事件前序为空，后续事件关联同签发方对该原包的前一事件。包级 accepted 要求所有拟接纳项已有最终处置，部分待定时仍为 received |
| results | （receipt_id、item_id）联合唯一，target_type、target_id、revision?、payload_sha256、outcome、acceptance、reason_code?。对照冻结项，outcome 取 new、duplicate、conflict、excluded，acceptance 取 pending、needs_dependency、accepted、rejected。原因仅用 scope、missing、stale、conflict、withdrawn、invalid 或 other，不含原话。冲突未消除不得接纳 |
| notices | notice_id 唯一，receipt_id、item_id、revision?、payload_sha256、action、replacement_id?、prior_notice_id?。action 取 correct、suspend、withdraw、disposed，替代项须经授权，处置回复必指原通知。未回执状态保留处置未知 |

原包损坏或身份不可信时隔离于本地，禁止按包内地址自动回复。任务收件可仅发 received 且无结果明细。接收回执按事件 ID 及规范内容去重，事件同号异内容、签发方错误、前序分叉或倒序先隔离核对，缺前序只暂存。签发与接收保存不可变事件和当前投影，收到合法回执不自动执行其附件或覆盖本地内容。撤销个人贡献确认不能代替撤回交付。

**回执明细片段**　以下合成 ID 和摘要仅展示格式，真实接收须逐字匹配原包。示例项收到但需补齐事先约定的依据，不能用作增量基线。

```json
{"receipt_id":"rc2","item_id":"i7","target_type":"annotation","target_id":"an7","revision":2,"payload_sha256":"0000000000000000000000000000000000000000000000000000000000000000","outcome":"new","acceptance":"needs_dependency","reason_code":"missing"}
```

增量基线按 delta 的接收范围与目标键逐项取最近有效接纳，签收整包或重复到达均不自行推进。旧版晚到不倒退。同版异内容在同一授权投影内挂起冲突。相同对象上不同人员的意见并列。合法仅引用且不要求复核者可接纳，明示“本机不可复核”。清单声明附件却缺件时整包拒收。对端恢复旧备份后缺少基线，发送方补交获准依赖，不重计已接纳项。

## D05　事务、接口与故障

### 边界值

| 限制 | 设计值与超限行为 |
|---|---|
| 文件传输 | ZIP 本体 ≤2 GiB，成员 ≤10,000，实际解压合计 ≤2 GiB，单成员 ≤512 MiB，含清单及工作簿。附件独立入库同样 ≤512 MiB。办公格式内部由专用解析器逐件独立执行相同成员与解压限制，禁止通用递归解包 |
| 命令与预览 | 普通 JSON 命令正文 ≤8 MiB，上传走 multipart 流式文件，非文件字段合计 ≤8 MiB。预览最多 15 分钟，达到截止点即无效。超过普通正文容量的选择用服务端冻结筛选引用 selection_id，不靠截短 ID 列表 |
| 业务批处理 | 每条写命令最多 500 个独立处理项，同时受 8 MiB 限制。导入先只读暂存，按授权批次接纳。冻结、预览和成包读取整批，不受 500 项写入数约束，不能借整包导入绕过接纳限制。忙等上限 5 秒，超时不落部分业务数据 |

以上含等号的数值为设计上限，容量与耗时需在目标终端实测。跨页选中 2,280 项，可一次预览全部，明示分为 500、500、500、500、280。每组独立确认并取新请求号。组内原子提交，后组失败不回滚前组。预览记录已提交组号及回执。只允许同计划内已确认且不改变剩余项依赖的前序组推进后组基版，仍须提交最新 snapshot_revision。其他写入、授权变化、过滤变化或过期均重新预览剩余项，禁止自动续写。

### 路由与命令

前端与本地服务共用 G0 的 /api/v07/projects/{project_id}/ 前缀。项目创建、查询、导入隔离、同源会话及基础字段沿用 G0。所有项目内 POST 均带 request_id、snapshot_revision；下表仅列补充字段。POST 成功返回 request_id、snapshot_revision 与表中结果。新建 201，预览、查询和更新 200。操作者、角色和权限由会话确定。文档中的包级契约号不改变旧版 /api/v04 路由。

| 动作 | 请求及结果 |
|---|---|
| GET snapshot、GET requests/{request_id} | G0 授权视图与原命令回执。处理中 202，未登记 404。仅本人或获授权审计人员可见 |
| POST drafts、POST records | 草稿传 draft_id、base_revision?、context、content，返回 draft_revision。正式保存沿用 G0 记录命令，增加 answer_spans、bindings、comparisons 数组，返回 record_id 和 revision。context 仅存本人任务、资产版本、定位和筛选，不进入交付 |
| POST tasks、POST assets、POST decisions | 沿用 G0，任务增加 theme?。核对原文单用 POST source-checks，传 D02 核对行中除身份、时间、主键以外的字段，返回 check_id |
| POST batches、POST assignments | 批次请求以 previous_items 数组替代单前序字段，成员含 package_id、item_id、task_id。分派传 batch_id、round、recipient、grant_id、action、parent?、requirement_ids，action 取 issue、supplement、transfer、revoke，parent 为原分派键，首次为空。返回分派键及状态 |
| POST annotations/preview、POST annotations | 预览传 batch_id、selection_id、output_mode、column_map、shared_condition?，返回 preview_id、到期时间、分组和逐项排除理由。提交传 preview_id、group_no、rows。每行含选择项代号、目标基版、动作与结果，回执含逐项目标 ID 和修订。撤销用 POST operations/{operation_id}/undo-preview 后 POST operations/{operation_id}/undo，传 preview_id 和 item_ids，返回反向修订与冲突 |
| POST selections | 传资产版本、过滤条件、选择范围 page 或 filtered、明确排除项和排序，返回 selection_id、冻结行键摘要、总数和过期点。预览引用失效则拒绝提交 |
| POST exports/preview、POST exports、GET exports/{package_id} | 沿用 G0，预览加 assignment、base_receipt_ids，服务端从已验回执核对基版。提交成功返回 package_id、sha256、counts，下载重新鉴权。禁止以浏览器临时状态判交付成功 |
| POST imports/preview、POST imports | G0 入参，任务允许 join 或 fork，成果与回执只能 stage。预览只读，正式导入才创建收件回执，返回值见下文。fork 另建本地项目并保留私有映射，不能冒用原分派回传 |
| POST receipts、GET receipts/{receipt_id} | 成果处置传 staging_id、package_id、status、items，校验逐项基版、权限与依赖，返回 receipt_id 和互斥计数。回执输出走 exports/preview 和 exports，选择 receipt_ids 替代成果选择，导入经 POST receipts/reconcile 传 staging_id、event_ids，返回新增、重复、待核明细 |
| POST rounds/close | 传 batch_id、round、open_requirements、reason、next_action，须与当前缺口一致，返回关闭事件号和限制清单。仅授权轮次责任人可执行 |

预览、草稿和技术回执不推进业务快照。正式写入在同一短事务校验基础修订、逐项版本、权限与引用，提交业务行、审计、项目修订及命令回执。项目内串行写，多窗口旧基版返回 409。对文件先暂存、反读、原子改名再登记，重启隔离未登记成品。网络中断先查原请求，原键重试前先核对权限及已提交结果，再校验修订。旧备份恢复后出现回执缺口先对账。禁止把回执恢复当作重新生成业务意见。

错误体采用 G0 的 code、field?、request_id、retryable。400 MALFORMED 格式错误，403 SCOPE 权限或信任不成立，409 STALE 预览或基版过期，409 CONFLICT 同键异内容，413 LIMIT 超容量，422 INVALID 签名或数据不一致，422 UNSUPPORTED 未支持版本，503 BUSY 写锁超时，507 STORAGE 空间不足。仅忙锁及恢复空间后的原命令可在条件恢复后按原键重试。其余先更正、重新预览或人工核准，不在错误信息中泄露原文。

### 空间引导与命令互验

首次进入从已授权本地会话取得空间。GET /api/v07/projects 只返回当前操作者有权查看的项目摘要（project_id、label、snapshot_revision）。POST /api/v07/projects 取 request_id、label 和 kind（project 或 library），在当前空间内按操作者与请求号去重，校验创建权限，返回 201 和新项目摘要、请求号，初始修订为 1。创建前无项目修订。无归属速记只在本机以空间、操作者与临时代号暂存，不创建占位项目；选定目标后经显式保存再写入项目，业务回执落盘后才标记临时内容已转入。

POST imports/preview 只返回 preview_id、expires_at、差异和依赖清单，尚未收件。POST imports 成功才返回 staging_id、receipt_id、staged_count 和差异，另含通用请求号及快照号。stage 仅暂存，不推进项目业务修订。取消只读预览或丢弃过期预览均不生成收件回执。join 写入已核准任务；fork 创建独立项目，响应另给目标项目标识。新收到的原始包按包号与原始摘要判重，不能仅按批次或文件名复用。

**固定夹具 I01**　合成项目 p1 修订 9，当前操作者已授权，pv7 指向首收、未过期且含三个合法交付项的成果包。POST /api/v07/projects/p1/imports 请求体如下。

```json
{"request_id":"req7","snapshot_revision":9,"preview_id":"pv7","mode":"stage"}
```

本例摘要输入为下列单行 120 个 UTF-8 字节，摘要 `71a531d2b56052e48cc4c9bfd52c45ab8612a221bc59069d24eac0d4eacff00f`。方法用大写，路径为实际本地路由的绝对路径，不含协议、主机或查询串。写命令禁止用查询参数传递业务字段。

```json
{"body":{"mode":"stage","preview_id":"pv7","snapshot_revision":9},"method":"POST","path":"/api/v07/projects/p1/imports"}
```

预期 201，响应样例如下。动态标识首次分配后按原回执重用。重放同请求不新增收件、贡献或接纳，当前快照仍为 9。

```json
{"request_id":"req7","snapshot_revision":9,"staging_id":"st7","receipt_id":"rc7","staged_count":3,"differences":[]}
```

**I02–I05**　从 I01 成功态分别重置。沿用 req7 改为另一个有效预览则 409 CONFLICT；原请求撤权后重放则 403 SCOPE；改用新请求号并让预览到期则 409 STALE；改用新请求号和新的合法预览再次暂存同包则返回原收件标识，新增项为零。失败不推进修订或暴露暂存正文。首个失败响应示例如下。

```json
{"code":"CONFLICT","field":"request_id","request_id":"req7","retryable":false}
```

## D06　历史兼容与迁移

1. 识别旧平台 schema 0.3、0.4 和 yanji.delivery/1 时走原有只读适配。G0 的 yanji.task/1 与 yanji.delivery/2 是前置设计格式，若遇匹配样件只读校验，不假设存在正式部署数据。未知格式不按字段猜测版本。旧包不能当作可验证的新包或恢复备份。
2. 冻结旧写入，备份库、资料和回执并验证可恢复性。在新工作区按项目、来源版本、对象、定位、贡献、关系及历史顺序迁移，私存旧键到新键的映射。旧单主答只映射一题，旧前序号只映射已知一条。无可靠业务键的行保持待配对。不从旧审核标记推定专业验证、盲核资格、再分派权或逐项接纳。
3. 对每表核对源数、映射数、隔离数和拆并清单，逐件核摘要及跨项目外键。重复试迁同一源快照不新增记录。缺背景、无授权、版本歧义等须列出阻断范围。历史成果如需再交由授权人员重新核准、生成新包，禁止静默降级。
4. 切换前须在隔离目录通过 [T11](../architecture.md) 和接收方互验。切换后故障先停写并封存新增修订及出入包，再恢复旧入口与旧目录，不向旧库逆写。按回执与原件对账后再迁移。未完成真实端签名、篡改拒绝、两端摘要一致、断电恢复、容量边界和旧库回滚演练前，只能报告设计冻结。
