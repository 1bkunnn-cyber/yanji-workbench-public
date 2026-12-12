/* V0.4 adaptive workbench orchestrator: Context, AbortSignal lifecycle, 3-entry package navigation, and tool coordination. */
(function () {
  'use strict';
  const Y = window.YanjiSupply = window.YanjiSupply || {};
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  const WB = {
    pid: '',
    entry: 'files', // 'files' | 'objects' | 'delivery'
    context: null,
    activeTool: null,
    editor: null,
    abortCtrl: null,
    selection: null,
    activeObjectId: '',
    forceImage: false,
    pinnedAssetId: '',
    objectsCache: [],
    deliveryPositions: new Map(),
  };

  function rememberDeliveryPosition() {
    const pane = $('#previewPane');
    if (pane?.querySelector('[data-review-package]')?.dataset.reviewPackage === S.package?.id) WB.deliveryPositions.set(S.package.id, pane.scrollTop);
  }

  function isActive() {
    return Boolean(typeof S !== 'undefined' && S.data?.enable_supply_v04 && S.data?.v04_migrated);
  }

  function destroyTool() {
    if (WB.abortCtrl) { try { WB.abortCtrl.abort(); } catch (_err) {} WB.abortCtrl = null; }
    if (WB.activeTool) { try { WB.activeTool.dispose?.(); } catch (_err) {} WB.activeTool = null; }
  }

  function destroyEditor() {
    if (WB.editor) { try { WB.editor.dispose?.(); } catch (_err) {} WB.editor = null; }
  }

  function selectTool(ctx) {
    const ordered = [Y.tools?.image, Y.tools?.table, Y.tools?.model, Y.tools?.document, Y.tools?.fallback].filter(Boolean);
    if (ctx.forceImage && Y.tools?.image?.canOpen(ctx)) return Y.tools.image;
    return ordered.find(t => t.canOpen(ctx)) || Y.tools.fallback;
  }

  function renderEntryTabs() {
    const navHost = $('#v04EntryNav');
    if (!navHost) return;
    const tabs = [
      ['files', '1. 资料阅览与定位'],
      ['objects', `2. 对象与专业记录 (${WB.objectsCache.length})`],
      ['delivery', '3. 待确认与交付'],
    ];
    navHost.innerHTML = tabs.map(([k, lbl]) => `<button type="button" class="v04-entry-btn ${WB.entry === k ? 'active' : ''}" data-v04-entry="${k}">${esc(lbl)}</button>`).join('');
  }

  async function mountAsset(aid, { forceImage = false, locator = null } = {}) {
    rememberDeliveryPosition();
    destroyTool();
    destroyEditor();
    WB.entry = 'files';
    WB.forceImage = forceImage;
    WB.selection = null;
    renderEntryTabs();

    const pPane = $('#previewPane');
    const aPane = $('#annotationPane');
    if (pPane) pPane.innerHTML = '<div class="workspace-empty">正在加载资料预览…</div>';
    if (aPane) { aPane.dataset.assetId = ''; aPane.innerHTML = '<div class="workspace-empty">正在加载专业记录上下文…</div>'; }

    const ctrl = new AbortController();
    WB.abortCtrl = ctrl;
    const { signal } = ctrl;
    const pid = S.package.id;
    const current = () => !signal.aborted && WB.abortCtrl === ctrl && S.view === 'package' && S.package?.id === pid;

    let detail, ctxData, progressRes;
    try {
      [detail, ctxData, progressRes] = await Promise.all([
        api('assets/' + aid, { signal }),
        Y.api.getContext(pid, aid, '', '', { signal }),
        Y.api.getProgress(aid, { signal }),
      ]);
    } catch (error) {
      if (!current()) return;
      throw error;
    }
    if (!current()) return;

    S.detail = detail;
    S.versions = detail.versions || [];
    S.tableData = detail.table_data || [];
    S.modelMeta = detail.model_meta || {};
    S.comments = detail.comments || [];
    WB.objectsCache = ctxData.objects || [];
    if (!WB.objectsCache.some(o => o.id === WB.activeObjectId)) WB.activeObjectId = '';
    renderEntryTabs();
    renderFileList();

    const fullCtx = {
      ...ctxData,
      package: S.package,
      asset: detail.asset,
      detail,
      activeObjectId: WB.activeObjectId || '',
      forceImage,
      pageId: locator?.page_id || detail.pages?.[0]?.id || '',
    };
    WB.context = fullCtx;

    const pPaneNow = $('#previewPane');
    const aPaneNow = $('#annotationPane');
    if (!pPaneNow || !aPaneNow) return;

    const progress = progressRes.progress;
    const option = (value, current, label) => `<option value="${esc(value)}" ${value === current ? 'selected' : ''}>${esc(label)}</option>`;
    pPaneNow.innerHTML = `<div class="preview-heading">
      <div class="preview-title"><strong>${esc(detail.asset.filename)}</strong><small>${esc(detail.asset.relative_path)}</small></div>
      <div class="preview-toggle">
        ${forceImage ? '<button type="button" class="button small" id="v04BackReadBtn">← 返回文档/原生工具</button>' : ''}
        ${detail.pages?.length && !forceImage && detail.asset.kind !== '图片' ? '<button type="button" class="button small" id="v04OpenCanvasBtn">✎ 圈画页图</button>' : ''}
        <a class="tool" href="/api/assets/${detail.asset.id}/original" download>↓ 原件</a>
      </div>
    </div><details class="v05-progress"><summary>资料整理状态（与专业记录分别统计）</summary><form id="v05ProgressForm" data-asset="${esc(aid)}" data-revision="${progress.revision}">
      <label>清点<select name="inventory">${option('pending', progress.inventory, '未清点')}${option('checked', progress.inventory, '已清点')}</select></label>
      <label>可读性<select name="readability">${option('unknown', progress.readability, '未检查')}${option('readable', progress.readability, '可读')}${option('unreadable', progress.readability, '无法读取')}</select></label>
      <label>专业整理<select name="professional">${option('unreviewed', progress.professional, '未确认')}${option('in_progress', progress.professional, '整理中')}${option('confirmed', progress.professional, '本人已核实')}</select></label>
      <label>说明<input name="note" value="${esc(progress.note)}" placeholder="例如：缺少可读导出"></label><button class="button small" type="submit">保存资料状态</button></form></details><div id="v04ToolHost" class="v04-tool-host"></div>`;

    const toolHost = $('#v04ToolHost');
    const tool = selectTool(fullCtx);
    const mountedTool = await tool.mount(toolHost, fullCtx, {
      signal,
      onGeometrySaved: async () => {
        if (!current()) return;
        await WB.editor?.refresh();
        const result = await Y.api.getProgress(aid);
        if (!current()) return;
        const form = document.querySelector('#v05ProgressForm');
        if (form?.dataset.asset === aid) {
          form.dataset.revision = result.progress.revision;
          form.querySelector('[name="professional"]').value = result.progress.professional;
        }
      },
      onSelect: sel => {
        if (!current()) return;
        WB.selection = sel;
        WB.editor?.updateSelection(sel);
      },
    });
    if (!current()) { mountedTool?.dispose?.(); return; }
    WB.activeTool = mountedTool;
    if (locator && mountedTool?.locate) {
      await mountedTool.locate(locator);
    }
    if (!current()) return;

    aPaneNow.innerHTML = `<div id="v04EditorHost"></div>`;
    WB.editor = Y.records.mountRecordEditor($('#v04EditorHost'), {
      context: fullCtx,
      selection: WB.selection,
      prepareSelection: selected => mountedTool?.prepareSelection ? mountedTool.prepareSelection(selected) : selected,
      onSelectObject: oid => {
        WB.activeObjectId = oid || '';
        fullCtx.activeObjectId = WB.activeObjectId;
        WB.editor?.updateContext(fullCtx);
      },
      onRoleChange: nextCtx => {
        if (!current()) return;
        Object.assign(fullCtx, nextCtx);
        WB.context = fullCtx;
        WB.editor?.updateContext(fullCtx);
      },
      onSaved: async () => {
        if (!current()) return;
        const objs = await Y.api.listObjects(pid).catch(() => ({ objects: WB.objectsCache }));
        if (!current()) return;
        WB.objectsCache = objs.objects || [];
        fullCtx.objects = WB.objectsCache;
        renderEntryTabs();
        const form = document.querySelector('#v05ProgressForm');
        if (form && form.dataset.asset === aid) {
          const latest = await Y.api.getProgress(aid).catch(() => null);
          if (latest && Number(form.dataset.revision) !== latest.progress.revision && form.elements.professional.value === 'confirmed' && latest.progress.professional === 'in_progress') {
            form.elements.professional.value = 'in_progress';
            form.dataset.revision = latest.progress.revision;
            toast('关联记录发生变化，资料专业状态已转为整理中');
          }
        }
      },
    });
    aPaneNow.dataset.assetId = aid;
  }

  async function renderObjectsEntry() {
    if (WB.entry !== 'objects') return;
    rememberDeliveryPosition();
    destroyTool();
    destroyEditor();
    renderEntryTabs();
    const pid = S.package.id;
    const ctrl = new AbortController();
    WB.abortCtrl = ctrl;
    const current = () => !ctrl.signal.aborted && WB.abortCtrl === ctrl && S.view === 'package' && S.package?.id === pid;
    const [objRes, recRes, evRes, objRelRes] = await Promise.all([
      Y.api.listObjects(pid),
      Y.api.listRecords(pid),
      Y.api.listEvidence(pid),
      Y.api.listObjectRelations(pid).catch(() => ({ object_relations: [] })),
    ]);
    if (!current()) return;
    WB.objectsCache = objRes.objects || [];
    renderEntryTabs();
    const objs = WB.objectsCache;
    const recs = recRes.records || [];
    const evs = evRes.evidence || [];
    const objRels = objRelRes.object_relations || [];
    const objName = id => objs.find(o => o.id === id)?.name || id;
    const OBJ_REL_LABELS = { uses: '采用', fits: '适配', constrains: '约束', replaces: '替代', evolves_from: '版本演进自' };
    const pPane = $('#previewPane');
    const aPane = $('#annotationPane');
    if (!pPane || !aPane) return;

    pPane.innerHTML = `<div class="v04-dir-pane">
      <div class="v04-box-head"><h2>包级对象档案（共 ${objs.length} 个）</h2><button type="button" class="button small primary" id="v04DirCreateObj">＋ 新建对象</button></div>
      <div class="v04-dir-grid">${objs.map(o => {
        const oRecs = recs.filter(r => r.object_id === o.id);
        const oEvs = evs.filter(e => e.object_id === o.id);
        return `<article class="v04-obj-dir-card ${WB.activeObjectId === o.id ? 'active' : ''}" data-dir-obj="${esc(o.id)}">
          <div class="v04-rec-top"><strong>${esc(o.name)}</strong><small>${esc(o.type_key)}</small></div>
          <p class="muted">记录 ${oRecs.length} 条 · 跨文件依据 ${oEvs.length} 处</p>
          <div class="v04-ev-chips">${oEvs.map(e => `<button type="button" class="link-btn" data-jump-ev="${esc(e.id)}">[${esc(e.locator_kind)}] ${esc(e.quote || '查看定位')}</button>`).join('') || '<small class="muted">暂无关联证据</small>'}</div>
        </article>`;
      }).join('') || '<p class="muted">还没有包级对象，可点击右上角新建，或从任意图/文/表中创建后共用。</p>'}</div>
      <section class="v04-box">
        <div class="v04-box-head"><strong>对象级业务语义关系（采用 / 适配 / 约束 / 替代 / 版本演进）</strong><small class="muted">用业务语言记录部件、材料与方案的关联</small></div>
        ${objs.length >= 2 ? `<form id="v06ObjRelationForm" class="v06-obj-rel-form">
          <div class="v04-grid3">
            <select name="source_object_id" required><option value="">源对象</option>${objs.map(o => `<option value="${esc(o.id)}">${esc(o.name)}</option>`).join('')}</select>
            <select name="relation_type"><option value="uses">采用</option><option value="fits">适配</option><option value="constrains">约束</option><option value="replaces">替代</option><option value="evolves_from">版本演进自</option></select>
            <select name="target_object_id" required><option value="">目标对象</option>${objs.map(o => `<option value="${esc(o.id)}">${esc(o.name)}</option>`).join('')}</select>
          </div>
          <div class="v04-inline2"><input name="note" placeholder="业务说明（如：门板采用拉丝不锈钢；V2把手替代V1解决刮手）"><button type="submit" class="button small primary">添加对象关系</button></div>
        </form>` : '<p class="muted">建立至少 2 个包级对象后，可在此记录对象间“采用/适配/约束/替代”关系。</p>'}
        <div class="v04-record-list">${objRels.map(r => `<div class="event"><span><b>${esc(objName(r.source_object_id))}</b> → <em>${esc(OBJ_REL_LABELS[r.relation_type] || r.relation_type)}</em> → <b>${esc(objName(r.target_object_id))}</b> · ${r.review_state === 'confirmed' ? '已确认' : '待确认'}${r.note ? '<br><small>' + esc(r.note) + '</small>' : ''}</span><div>${r.review_state !== 'confirmed' ? `<button type="button" class="button small" data-v06-confirm-objrel="${esc(r.id)}" data-revision="${r.revision}">确认</button> ` : ''}<button type="button" class="button small danger" data-v06-archive-objrel="${esc(r.id)}" data-revision="${r.revision}">归档</button></div></div>`).join('') || '<p class="muted">暂无对象级语义关系。</p>'}</div>
      </section>
    </div>`;

    const selObj = objs.find(o => o.id === WB.activeObjectId) || objs[0];
    WB.activeObjectId = selObj?.id || '';
    const ctx = await Y.api.getContext(pid, S.detail?.asset?.id || '', '', selObj?.type_key || '');
    if (!current()) return;
    ctx.package = S.package;
    ctx.activeObjectId = WB.activeObjectId;
    ctx.objects = objs;
    aPane.innerHTML = `<div id="v04EditorHost"></div>`;
    WB.editor = Y.records.mountRecordEditor($('#v04EditorHost'), {
      context: ctx,
      selection: null,
      onSelectObject: oid => { WB.activeObjectId = oid; renderObjectsEntry().catch(() => {}); },
      onSaved: () => renderObjectsEntry().catch(() => {}),
    });
  }

  const states = {pending:'待确认', accepted:'已采纳', rejected:'已拒绝', deferred:'已暂缓'};
  const reviewFilters = new Map();
  const reviewDrafts = new Map();

  function describeProposal(content) {
    const labels = {object_clue:'对象线索', materials:'材料', processes:'工艺', color_name:'颜色', color_code:'色号',
      finish_effect:'表面', summary:'摘要', note:'备注', explanation:'说明', condition:'条件', stage:'阶段',
      verdict:'结论', measured_value:'实测', standard_value:'标准', limit_spec:'限制', constraint_category:'约束类别',
      consequence:'后果', mitigation:'建议', action_plan:'整改', defect_type:'缺陷', bom_impact:'成本影响',
      param_value:'参数值', param_unit:'单位', param_name:'参数名', semantics:'感性词'};
    const lines = Object.entries(content).filter(([k,v]) => labels[k] && v != null && v !== '' &&
      !(content.params?.length && k.startsWith('param_'))).map(([k,v]) => labels[k] + ' · ' + (Array.isArray(v) ? v.join('、') : v));
    for (const p of content.params || []) lines.push(`${p.name || '参数'} · ${p.value ?? ''} ${p.unit ?? ''}${p.condition ? '（'+p.condition+'）' : ''}`);
    return `<div class="v063-values">${lines.map(v => '<span>'+esc(v)+'</span>').join('')}</div>
      <details><summary>完整字段</summary><code>${esc(JSON.stringify(content))}</code></details>`;
  }

  function correctionFields(content) {
    const keys = { materials:'材料', processes:'工艺', color_name:'色彩', color_code:'色号', finish_effect:'表面',
      summary:'摘要', explanation:'说明', stage:'阶段', verdict:'结论', measured_value:'实测值', standard_value:'标准值',
      condition:'条件', constraint_category:'约束类别', limit_spec:'限制', consequence:'后果', mitigation:'建议', action_plan:'整改' };
    const inputs = Object.entries(keys).filter(([k]) => k in content).map(([k, label]) => {
      const values = Array.isArray(content[k]) ? content[k] : [content[k]];
      return values.map((value,i) => `<label>${label}<textarea rows="1" data-fix="${k}" data-item="${i}">${esc(value)}</textarea></label>`).join('');
    }).join('');
    const params = content.params?.map(Y.records.parameterRow).join('') || '';
    if (!inputs && !params) return '';
    return `<details class="v063-fix"><summary>采纳前修正字段</summary>
      <div class="v04-grid2">${inputs}</div>${params}<small>只修改采纳结果，原始候选保留。请填写处置说明。</small></details>`;
  }

  function editedFields(card) {
    return [...card.querySelectorAll('.v063-fix textarea')].filter(el => el.defaultValue !== el.value);
  }

  function correctedContent(card, original) {
    const changes = {};
    for (const el of editedFields(card)) {
      const key = el.dataset.fix;
      if (!key) {
        changes.params = Y.records.readParameters(card, original);
        const first = changes.params[0];
        Object.assign(changes, {param_name:first.name, param_value:first.value, param_unit:first.unit});
      } else if (Array.isArray(original[key])) {
        changes[key] ||= [...original[key]];
        changes[key][Number(el.dataset.item)] = el.value;
      } else {
        changes[key] = el.value;
        if (['limit_spec','measured_value'].includes(key) && original.param_value === original[key]) changes.param_value = el.value;
      }
    }
    return changes;
  }

  function reviewControls(pane, pid) {
    const search = pane.querySelector('#candidateSearch');
    if (!search) return;
    const state = pane.querySelector('#candidateState');
    const quick = pane.querySelector('#candidateSource');
    const all = pane.querySelector('#v06SelectAllCands');
    const cards = [...pane.querySelectorAll('[data-cand-id]')];
    const prior = reviewFilters.get(pid);
    if (prior) {
      search.value = prior.text;
      state.value = prior.state;
      quick.value = prior.source;
      if (!quick.value) quick.value = '';
    }
    function filter() {
      const query = search.value.trim().toLowerCase();
      reviewFilters.set(pid, {text:search.value, state:state.value, source:quick.value});
      let count = 0;
      for (const card of cards) {
        card.hidden = Boolean((state.value && card.dataset.state !== state.value) ||
          (quick.value && card.dataset.asset !== quick.value) || ![...card.querySelectorAll('.v04-candidate-source,.v063-quote,.v063-values,.v063-decision,code')].some(el => el.textContent.toLowerCase().includes(query)));
        if (!card.hidden) count++;
        const check = card.querySelector('.v06-cand-chk');
        if (check && card.hidden) check.checked = false;
      }
      pane.querySelector('#candidateCount').textContent = `匹配 ${count} / ${cards.length} 条`;
      selection();
    }
    function selection() {
      if (!all) return;
      const checks = [...pane.querySelectorAll('[data-cand-id]:not([hidden]) .v06-cand-chk')];
      const n = checks.filter(x => x.checked).length;
      all.disabled = !checks.length;
      all.checked = n > 0 && n === checks.length;
      all.indeterminate = n > 0 && n < checks.length;
      pane.querySelector('#selectedCount').textContent = `已选 ${n}`;
    }
    for (const card of cards) {
      const reason = card.querySelector('[data-cand-note]');
      if (!reason) continue;
      const object = card.querySelector('select');
      const key = card.dataset.candId + ':' + card.dataset.rev;
      const draft = reviewDrafts.get(key);
      if (draft) { reason.value = draft.reason; object.value = draft.object; }
      const fields = [...card.querySelectorAll('.v063-fix textarea')];
      if (draft?.fields) fields.forEach((el,i) => { el.value = draft.fields[i] ?? el.value; });
      const remember = () => reviewDrafts.set(key, {reason:reason.value, object:object.value, fields:fields.map(el=>el.value)});
      fields.forEach(el=>el.addEventListener('input', remember));
      reason.addEventListener('input', remember);
      object.addEventListener('change', remember);
      card.querySelector('.v06-cand-chk').addEventListener('change', selection);
    }
    all?.addEventListener('change', () => {
      pane.querySelectorAll('[data-cand-id]:not([hidden]) .v06-cand-chk').forEach(c => { c.checked = all.checked; });
      selection();
    });
    search.addEventListener('input', filter);
    quick.addEventListener('change', filter);
    state.addEventListener('change', filter);
    filter();
  }

  async function renderDeliveryEntry() {
    if (WB.entry !== 'delivery') return;
    rememberDeliveryPosition();
    destroyTool();
    destroyEditor();
    renderEntryTabs();
    const pid = S.package.id;
    const ctrl = new AbortController();
    WB.abortCtrl = ctrl;
    const current = () => !ctrl.signal.aborted && WB.abortCtrl === ctrl && S.view === 'package' && S.package?.id === pid;
    const [candRes, issRes, objRes, relationRes, evidenceRes, progressRes, exportsRes, recRes] = await Promise.all([
      Y.api.listCandidates(pid),
      Y.api.getIssues(pid, WB.showHistoryIssues),
      Y.api.listObjects(pid).catch(() => ({ objects: WB.objectsCache })),
      Y.api.listRelations(pid),
      Y.api.listEvidence(pid),
      Y.api.getPackageProgress(pid),
      Y.api.listExports(pid),
      Y.api.listRecords(pid),
    ]);
    if (!current()) return;
    const cands = candRes.candidates || [];
    const candidateRecords = new Map((recRes.records || []).map(record => [record.id, record]));
    const objs = objRes.objects || [];
    WB.objectsCache = objs;
    renderEntryTabs();
    const threads = issRes.threads || [];
    const openThreads = issRes.open_threads || [];
    const relations = relationRes.relations || [];
    const relationEvidence = evidenceRes.evidence || [];
    const evidenceIndex = new Map(relationEvidence.map(ev => [ev.id, ev]));
    const counts = progressRes.counts;
    const snapshots = (exportsRes.exports || []).filter(x => x.expires_at * 1000 > Date.now());
    const assetName = id => { const a = (S.assets || []).find(x => x.id === id); return a ? `${a.relative_path} · V${a.version_number || 1}` : id; };
    const pPane = $('#previewPane');
    const aPane = $('#annotationPane');
    if (!pPane || !aPane) return;

    const relationOpen = pPane.querySelector('#v05RelationDetails')?.open || false;
    const progressOpen = pPane.querySelector('#v05ProgressDetails')?.open || false;
    pPane.innerHTML = `<div class="v04-dir-pane" data-review-package="${esc(pid)}">
      <div class="v04-box-head"><h2>待确认候选与根问题台账 (${cands.filter(c => c.state === 'pending').length} 条待确认候选 · ${openThreads.length} 个未解决根问题)</h2>
        <div class="actions"><label style="font-size:12px"><input type="checkbox" id="v04HistIssuesToggle" ${WB.showHistoryIssues ? 'checked' : ''}> 含历史版问题</label><details><summary>候选生成与模型设置</summary><button type="button" class="button small" id="v04ExtractCandsBtn">规则提取全包候选</button><button type="button" class="button small" id="v06LlmConfigBtn">⚙ 本地/私有模型配置</button><button type="button" class="button small primary" id="v06LlmExtractBtn">✦ 模型预抽取当前文件</button></details></div>
      </div>
      <p class="muted" id="v04ReviewCounts">另有 ${(recRes.records || []).filter(r => r.review_state !== 'confirmed').length} 条专业记录待核实、${relations.filter(r => r.review_state !== 'confirmed').length} 条资料对应待确认。候选、记录与根问题分别统计，不代表业务事实已确认。</p>
      <details class="v04-box" id="v05ProgressDetails" ${progressOpen ? 'open' : ''}><summary><strong>本批整理进度（当前有效版本）</strong> · 资料 ${counts.total} 份 · 已清点 ${counts.inventory_checked} 份 · 可读 ${counts.readable} 份 · 无法读取 ${counts.unreadable} 份 · 本人已核实 ${counts.professional_confirmed} 份</summary><small>清点、可读性和专业确认分别记录；接收原件不代表已核实。</small>
      ${(progressRes.items || []).filter(a => a.inventory !== 'checked' || a.readability === 'unreadable' || a.professional !== 'confirmed').map(a => `<div class="event"><span>${esc(a.relative_path)} · ${a.inventory === 'checked' ? '已清点' : '未清点'} · ${a.readability === 'readable' ? '可读' : a.readability === 'unreadable' ? '无法读取' : '可读性未检查'} · ${a.professional === 'confirmed' ? '本人已核实' : a.professional === 'in_progress' ? '整理中' : '专业未确认'} ${esc(a.note)}</span><button class="button small" data-v04-jump-asset="${esc(a.id)}">查看</button></div>`).join('') || '<p class="muted">当前有效资料均已标记核实。</p>'}</details>
      <details class="v04-box" id="v05RelationDetails" ${relationOpen ? 'open' : ''}><summary><strong>资料之间的对应（${relations.length} 条）</strong></summary><p class="muted">按方向说明两份资料的业务关系，创建后默认为待确认；同一对象不代表同一版本。</p>
        <form id="v05RelationForm"><label>这份资料<select name="from_asset_id" required><option value="">请选择</option>${(S.assets || []).map(a => `<option value="${esc(a.id)}">${esc(assetName(a.id))}</option>`).join('')}</select></label>
        <label>关系<select name="relation_kind"><option value="responds_to">回应或依据</option><option value="same_scheme_view">同方案不同视角</option><option value="reviews">评审针对</option><option value="adopts">采用</option><option value="supersedes">替代</option><option value="related">其他关联</option></select></label>
        <label>另一份资料<select name="to_asset_id" required><option value="">请选择</option>${(S.assets || []).map(a => `<option value="${esc(a.id)}">${esc(assetName(a.id))}</option>`).join('')}</select></label>
        <label>涉及对象（可选）<select name="object_id"><option value="">暂不绑定对象</option>${objs.map(o => `<option value="${esc(o.id)}">${esc(o.name)}</option>`).join('')}</select></label>
        <label>关联依据（可选；须属于上面两份资料）<select name="evidence_id"><option value="">暂不绑定依据</option>${relationEvidence.map(ev => `<option value="${esc(ev.id)}">${esc(assetName(ev.asset_id))} · ${esc(ev.quote || ev.locator_kind)}</option>`).join('')}</select></label>
        <label>说明与确认依据<input name="note" placeholder="例如：版本对应尚待项目方确认"></label><button class="button small primary" type="submit">保存待确认对应</button></form>
        ${relations.map(r => `<div class="event"><span>${esc(assetName(r.from_asset_id))} → ${esc(({responds_to:'回应或依据',same_scheme_view:'同方案不同视角',reviews:'评审针对',adopts:'采用',supersedes:'替代',related:'其他关联'})[r.relation_kind])} → ${esc(assetName(r.to_asset_id))} · ${r.review_state === 'confirmed' ? '已确认' : '待确认'}<br>${esc(r.note)} · 对象：${esc(objs.find(o => o.id === r.object_id)?.name || '未绑定')} · 依据 ${r.evidence_ids.length} 处</span><div>${r.review_state !== 'confirmed' ? `<button class="button small" data-v05-confirm-relation="${esc(r.id)}" data-revision="${r.revision}">本人确认</button>` : ''}<button class="button small" data-v05-archive-relation="${esc(r.id)}" data-revision="${r.revision}">归档</button></div></div>`).join('') || '<p class="muted">尚无对应关系。</p>'}
      </details>
      <section class="v04-box">
        <strong>候选核对 · 暂缓 ${cands.filter(c => c.state === 'deferred').length} 条</strong>
        ${cands.length ? `<div class="v063-filters">
          <select id="candidateState" aria-label="候选状态"><option value="">全部状态</option>${Object.entries(states).map(([k,v]) => `<option value="${k}">${v} (${cands.filter(c=>c.state===k).length})</option>`).join('')}</select>
          <select id="candidateSource" aria-label="来源文件"><option value="">全包来源</option>${[...new Set(cands.map(c=>c.asset_id))].map(id=>`<option value="${esc(id)}">${esc(assetName(id))}</option>`).join('')}</select>
          <input id="candidateSearch" type="search" aria-label="查找候选" placeholder="查找原文、参数或说明">
          <small id="candidateCount" role="status"></small></div>` : ''}
        <div class="v04-box-head">
          ${cands.some(c => ['pending', 'deferred'].includes(c.state)) ? `<div class="v06-batch-bar"><label style="font-size:12px"><input type="checkbox" id="v06SelectAllCands"> 全选匹配项 · <span id="selectedCount"></span></label><button type="button" class="button small primary" data-v06-batch-cand="accepted">批量采纳</button><button type="button" class="button small" data-v06-batch-cand="deferred">批量暂缓</button><button type="button" class="button small danger" data-v06-batch-cand="rejected">批量拒绝</button></div>` : ''}
        </div>
        ${cands.map(c => `<div class="v04-rec-card" data-cand-id="${esc(c.id)}" data-state="${esc(c.state)}" data-rev="${c.revision}" data-asset="${esc(c.asset_id)}">
          <div class="v04-rec-top"><b>${['pending', 'deferred'].includes(c.state) ? `<input type="checkbox" class="v06-cand-chk" value="${esc(c.id)}" style="margin-right:6px">` : ''}${esc(Y.records.KIND_LABELS[c.proposed_kind] || c.proposed_kind)}</b><span>${esc(states[c.state])} · v${c.revision}</span></div>
          <div class="v04-candidate-source">来源：${esc(assetName(c.asset_id))} ${(c.evidence_ids || []).map(id => `<button type="button" class="link-btn" data-jump-ev="${esc(id)}">查看原文定位</button>`).join('')}</div>
          ${(c.evidence_ids || []).map(id => evidenceIndex.get(id)).filter(Boolean).map(ev => `<blockquote class="v063-quote">${esc(ev.quote || ev.locator_kind)}</blockquote>`).join('')}
          <div class="v04-rec-body">${describeProposal(c.proposed_content)}</div>
          ${(c.decisions || []).map(d => `<small class="v063-decision">v${d.revision} · ${esc(states[d.decision])} ${esc(d.reason)}</small>`).join('')}
          ${candidateRecords.has(c.accepted_record_id) ? `<div class="v04-rec-body"><small class="muted">人工采纳结果 · ${candidateRecords.get(c.accepted_record_id).review_state === 'confirmed' ? '已核实' : '待核实'}</small><div>${describeProposal(Object.fromEntries(Object.entries(candidateRecords.get(c.accepted_record_id).content).filter(([key]) => !['raw_proposed', 'candidate_id'].includes(key))))}</div></div>` : ''}
          ${['pending', 'deferred'].includes(c.state) ? `${correctionFields(c.proposed_content)}<div class="v04-grid2" style="margin-top:6px"><select data-cand-obj="${esc(c.id)}"><option value="">暂不绑定对象</option>${objs.map(o => `<option value="${esc(o.id)}" ${o.id === c.object_id ? 'selected' : ''}>${esc(o.name)}</option>`).join('')}</select><input data-cand-note="${esc(c.id)}" maxlength="2000" placeholder="处置说明（可选，暂缓和拒绝也保留）"></div>
            <div class="v04-rec-actions" style="margin-top:6px"><button type="button" class="button small primary" data-cand-act="accepted:${esc(c.id)}">采纳为待核实记录</button><button type="button" class="button small" data-cand-act="deferred:${esc(c.id)}">暂缓</button><button type="button" class="button small danger" data-cand-act="rejected:${esc(c.id)}">拒绝</button></div>` : ''}
        </div>`).join('') || '<p class="muted">暂无系统候选；点击上方“提取当前包候选”可按原文/表格行生成。</p>'}
      </section>
      <section class="v04-box"><strong>根问题线程（按当前有效版聚合并折算回复）</strong>
        ${threads.map(th => `<div class="event"><span>[${esc(th.comment_kind)}] (${th.status === 'resolved' ? '已解决' : '待处理'} · ${th.reply_count}条回复) ${esc(th.filename)} V${th.version_number}：${esc(th.content)}</span><div>${th.status === 'open' ? `<button type="button" class="button small" data-v04-resolve-thread="${esc(th.id)}">标记解决</button> ` : ''}<button type="button" class="button small" data-v04-jump-asset="${esc(th.asset_id)}">定位处理</button></div></div>`).join('') || '<p class="muted">无根问题线程。</p>'}
      </section>
    </div>`;

    aPane.innerHTML = `<div class="v04-editor">
      <section class="v04-box"><strong>本批供数交付检查</strong>
        <p class="muted">允许资料包尚有缺项时提交。缺失说明：${esc(issRes.missing || '无记录')}</p>
        <div class="actions"><button type="button" class="button primary" data-w-action="export-dialog">打开范围导出面板</button><button type="button" class="button" data-action="package-info">维护缺项与提交状态</button></div>
      </section>
      ${snapshots.length ? `<details class="v04-box" id="deliveryCopies">
        <summary>重新下载交付快照（${snapshots.length}）</summary>
        <p class="muted">若浏览器未保存，请重下同一批次，或从资料目录的 exports 文件夹取出下列 ZIP。请在过期前另存。</p>
        ${snapshots.map(s => `<div class="v04-rec-card">
          <b>${esc(s.created)} · ${s.manifest.includes_originals ? '含原件' : '不含原件'}</b>
          <span> · ${esc(s.manifest.counts?.assets ?? '—')} 份资料 · ${esc(s.manifest.counts?.records ?? '—')} 条记录</span>
          <p><code>v04-${esc(pid.slice(0,8))}-${esc(s.id.slice(0,10))}.zip</code></p>
          <a download href="/api/v04/exports/${encodeURIComponent(s.id)}/download">重新下载</a> · ${esc(new Date(s.expires_at*1000).toLocaleTimeString())} 前有效
        </div>`).join('')}
      </details>` : ''}
      <section class="v04-box"><strong>交付批次变化</strong><p class="muted">比较尚未过期的本机快照；导出范围不同也会造成增减，结果需要结合各自清单判断。</p>
      ${snapshots.length >= 2 ? `<form id="v05DiffForm"><label>较早批次<select name="before">${snapshots.map((s, i) => `<option value="${esc(s.id)}" ${i === 1 ? 'selected' : ''}>${esc(s.created)} · ${esc(s.manifest.scope || '')} · ${esc(s.id.slice(0,8))}</option>`).join('')}</select></label><label>较新批次<select name="after">${snapshots.map((s, i) => `<option value="${esc(s.id)}" ${i === 0 ? 'selected' : ''}>${esc(s.created)} · ${esc(s.manifest.scope || '')} · ${esc(s.id.slice(0,8))}</option>`).join('')}</select></label><button type="submit" class="button small">比较批次</button></form><div id="v05DiffResult"></div>` : '<p class="muted">至少需要两次未过期的快照。</p>'}</section>
    </div>`;
    const originals = new Map(cands.map(c => [c.id, c.proposed_content]));
    pPane.querySelectorAll('[data-cand-id]').forEach(card => { card.proposal = originals.get(card.dataset.candId); });
    reviewControls(pPane, pid);
    pPane.scrollTop = WB.deliveryPositions.get(pid) || 0;
  }

  function setupPackageShell() {
    if (WB.pid !== S.package?.id) {
      destroyTool(); destroyEditor();
      WB.pid = S.package?.id || '';
      WB.entry = 'files'; WB.context = null; WB.selection = null;
      WB.activeObjectId = ''; WB.objectsCache = []; WB.showHistoryIssues = false;
    }
    const hdr = $('.package-header .work-project-title');
    if (hdr && !$('#v04EntryNav')) {
      const nav = document.createElement('div');
      nav.id = 'v04EntryNav';
      nav.className = 'v04-entry-nav';
      hdr.appendChild(nav);
    }
    renderEntryTabs();
  }

  document.addEventListener('click', async e => {
    if (!isActive() || S.view !== 'package') return;
    try {
      const entryBtn = e.target.closest('[data-v04-entry]');
      if (entryBtn) {
        rememberDeliveryPosition();
        WB.entry = entryBtn.dataset.v04Entry;
        if (WB.entry === 'files') {
          const aid = S.detail?.asset?.id || S.assets?.[0]?.id;
          if (aid) await mountAsset(aid);
        } else if (WB.entry === 'objects') {
          await renderObjectsEntry();
        } else {
          await renderDeliveryEntry();
        }
        return;
      }
      if (e.target.id === 'v04OpenCanvasBtn' && S.detail?.asset?.id) {
        await mountAsset(S.detail.asset.id, { forceImage: true });
        return;
      }
      if (e.target.id === 'v04BackReadBtn' && S.detail?.asset?.id) {
        await mountAsset(S.detail.asset.id, { forceImage: false });
        return;
      }
      if (e.target.id === 'v04DirCreateObj') {
        const name = prompt('请输入新对象名称（如：内胆风道盖）：')?.trim();
        if (!name) return;
        const res = await Y.api.createObject(S.package.id, { name });
        WB.activeObjectId = res.object.id;
        await renderObjectsEntry();
        return;
      }
      const dirObj = e.target.closest('[data-dir-obj]');
      if (dirObj && !e.target.closest('[data-jump-ev]')) {
        WB.activeObjectId = dirObj.dataset.dirObj;
        await renderObjectsEntry();
        return;
      }
      const jumpEv = e.target.closest('[data-jump-ev]');
      if (jumpEv) {
        const evs = (await Y.api.listEvidence(S.package.id)).evidence || [];
        const ev = evs.find(x => x.id === jumpEv.dataset.jumpEv);
        if (ev) {
          WB.activeObjectId = ev.object_id || WB.activeObjectId;
          await mountAsset(ev.asset_id, { forceImage: ev.locator_kind === 'region', locator: ev.locator });
        }
        return;
      }
      const jumpA = e.target.closest('[data-v04-jump-asset]');
      if (jumpA) {
        await mountAsset(jumpA.dataset.v04JumpAsset);
        return;
      }
      const relationBtn = e.target.closest('[data-v05-confirm-relation]');
      if (relationBtn) {
        await Y.api.patchRelation(relationBtn.dataset.v05ConfirmRelation, { revision: Number(relationBtn.dataset.revision), review_state: 'confirmed' });
        await renderDeliveryEntry(); toast('已确认资料对应'); return;
      }
      const archiveRelation = e.target.closest('[data-v05-archive-relation]');
      if (archiveRelation) {
        await Y.api.patchRelation(archiveRelation.dataset.v05ArchiveRelation, { revision: Number(archiveRelation.dataset.revision), archived: true });
        await renderDeliveryEntry(); toast('对应关系已归档，历史保留'); return;
      }
      const candAct = e.target.closest('[data-cand-act]');
      if (candAct) {
        const [decision, cid] = candAct.dataset.candAct.split(':');
        const card = candAct.closest('[data-cand-id]');
        if (card) {
          const objSel = document.querySelector(`[data-cand-obj="${cid}"]`)?.value || '';
          const noteEdit = document.querySelector(`[data-cand-note="${cid}"]`)?.value.trim() || '';
          const content = correctedContent(card, card.proposal);
          if (editedFields(card).length && (decision !== 'accepted' || !noteEdit)) {
            return toast('已修正字段，请写明原因后采纳，或恢复原值再暂缓或拒绝', true);
          }
          if (noteEdit) content.note = [card.proposal.note, noteEdit].filter(Boolean).join('\n');
          const patch = { object_id: objSel, content };
          const scrollTop = document.querySelector('#previewPane')?.scrollTop || 0;
          await Y.api.resolveCandidate(cid, { revision: Number(card.dataset.rev), decision, reason: noteEdit, request_id: crypto.randomUUID(), record_patch: patch });
          reviewDrafts.delete(cid + ':' + card.dataset.rev);
          if (!card.isConnected) return;
          await renderDeliveryEntry();
          const pane = document.querySelector('#previewPane');
          if (pane) pane.scrollTop = scrollTop;
          toast('候选处理已保存');
        }
        return;
      }
      if (e.target.id === 'v04ExtractCandsBtn') {
        e.target.disabled = true;
        let created = 0;
        const failures = [];
        try {
          for (const a of (S.assets || [])) {
            try { created += (await Y.api.extractCandidates(a.id)).created?.length || 0; }
            catch (error) { failures.push(`${a.filename}：${error.message}`); }
          }
          await renderDeliveryEntry();
          toast(`候选提取：新增 ${created} 条，失败 ${failures.length} 份${failures.length ? '；' + failures.slice(0, 3).join('；') : '；原有人工决策保留'}`, Boolean(failures.length));
        } finally { if (e.target.isConnected) e.target.disabled = false; }
        return;
      }
      const resTh = e.target.closest('[data-v04-resolve-thread]');
      if (resTh) {
        await api(`comments/${resTh.dataset.v04ResolveThread}`, { method: 'PATCH', body: { status: 'resolved' } });
        await renderDeliveryEntry();
        toast('根问题已标记解决');
        return;
      }
      const confObjRel = e.target.closest('[data-v06-confirm-objrel]');
      if (confObjRel) {
        await Y.api.patchObjectRelation(confObjRel.dataset.v06ConfirmObjrel, { revision: Number(confObjRel.dataset.revision), review_state: 'confirmed' });
        await renderObjectsEntry(); toast('已确认对象语义关系'); return;
      }
      const archObjRel = e.target.closest('[data-v06-archive-objrel]');
      if (archObjRel) {
        await Y.api.patchObjectRelation(archObjRel.dataset.v06ArchiveObjrel, { revision: Number(archObjRel.dataset.revision), archived: true });
        await renderObjectsEntry(); toast('对象语义关系已归档'); return;
      }
      const batchCandBtn = e.target.closest('[data-v06-batch-cand]');
      if (batchCandBtn) {
        const cards = [...document.querySelectorAll('[data-cand-id]:not([hidden]) .v06-cand-chk:checked')].map(el => el.closest('[data-cand-id]'));
        const ids = cards.map(el => el.dataset.candId);
        const revisions = Object.fromEntries(cards.map(el => [el.dataset.candId, Number(el.dataset.rev)]));
        if (cards.some(el => editedFields(el).length || el.querySelector('[data-cand-note]').value.trim() || el.querySelector('select').selectedOptions[0] !== (el.querySelector('option[selected]') || el.querySelector('option')))) {
          return toast('已选项包含单独说明或对象更改，请逐条处理这些候选', true);
        }
        if (!ids.length) return toast('请先勾选至少一条待确认候选', true);
        const decision = batchCandBtn.dataset.v06BatchCand;
        if (!confirm(`确认对选中的 ${ids.length} 条候选执行「${batchCandBtn.textContent}」？`)) return;
        const res = await Y.api.batchResolveCandidates(S.package.id, { candidate_ids: ids, revisions, decision });
        if (!batchCandBtn.isConnected) return;
        await renderDeliveryEntry();
        toast(`批量处置完成：成功 ${res.resolved_count} 条${res.error_count ? `，跳过 ${res.error_count} 条` : ''}`);
        return;
      }
      if (e.target.id === 'v06LlmConfigBtn') {
        const res = await Y.api.getLlmConfig();
        const cfg = res.config || {};
        const d = dialog('v06LlmDialog', `<form id="v06LlmForm">
          <div class="dialog-title"><div><span class="eyebrow">离线安全 · 按需开启</span><h2>本地 / 私有大模型预抽取配置</h2></div><button type="button" class="icon-button" data-close="v06LlmDialog">×</button></div>
          <p class="muted">默认关闭。仅当您配置本地 Ollama 或内网 OpenAI 兼容端点并勾选启用后才发起请求；模型输出仅写入待确认候选，绝不覆盖人工记录。</p>
          <label class="checked-label"><input type="checkbox" name="enabled" ${cfg.enabled ? 'checked' : ''}> 启用本地 / 私有模型预抽取</label>
          <div class="form-grid">
            <label>协议类型<select name="provider"><option value="openai_compatible" ${cfg.provider === 'openai_compatible' ? 'selected' : ''}>OpenAI 兼容（vLLM / 网关 / Ollama v1）</option><option value="ollama" ${cfg.provider === 'ollama' ? 'selected' : ''}>Ollama 原生（/api/chat）</option></select></label>
            <label>模型名称<input name="model" value="${esc(cfg.model || 'qwen2.5:7b')}" placeholder="如：qwen2.5:7b"></label>
          </div>
          <label>服务地址（Endpoint）<input name="endpoint" value="${esc(cfg.endpoint || 'http://127.0.0.1:11434/v1/chat/completions')}" placeholder="http://127.0.0.1:11434/v1/chat/completions"></label>
          <div class="form-grid">
            <label>API Key（本机 Ollama 可留空）<input name="api_key" type="password" value="${cfg.api_key_configured ? '__KEEP__' : ''}" placeholder="${cfg.api_key_configured ? '已配置（留原值不变）' : '可选'}"></label>
            <label>超时（秒）<input name="timeout_sec" type="number" min="5" max="120" value="${esc(cfg.timeout_sec || 30)}"></label>
          </div>
          <div id="v06LlmTestResult" class="muted"></div>
          <div class="dialog-footer"><button type="button" class="button" id="v06LlmTestBtn">测试连通</button><button type="button" class="button" data-close="v06LlmDialog">取消</button><button type="submit" class="button primary">保存配置</button></div>
        </form>`);
        d.querySelector('#v06LlmTestBtn').onclick = async () => {
          const fd = new FormData(d.querySelector('#v06LlmForm'));
          const out = d.querySelector('#v06LlmTestResult');
          out.textContent = '正在测试模型连通性…';
          try {
            const tr = await Y.api.testLlmConnection({
              provider: String(fd.get('provider') || 'openai_compatible'),
              endpoint: String(fd.get('endpoint') || '').trim(),
              model: String(fd.get('model') || '').trim(),
              api_key: String(fd.get('api_key') || ''),
              timeout_sec: Number(fd.get('timeout_sec') || 30),
            });
            out.textContent = `连通成功（模型：${tr.model}）`;
          } catch (err) { out.textContent = `连通失败：${err.message}`; }
        };
        d.querySelector('#v06LlmForm').onsubmit = async ev => {
          ev.preventDefault();
          const fd = new FormData(ev.target);
          await Y.api.patchLlmConfig({
            enabled: fd.get('enabled') === 'on',
            provider: String(fd.get('provider') || 'openai_compatible'),
            endpoint: String(fd.get('endpoint') || '').trim(),
            model: String(fd.get('model') || '').trim(),
            api_key: String(fd.get('api_key') || ''),
            timeout_sec: Number(fd.get('timeout_sec') || 30),
          });
          d.close();
          toast('本地/私有模型配置已保存');
        };
        return;
      }
      if (e.target.id === 'v06LlmExtractBtn') {
        const aid = S.detail?.asset?.id || S.assets?.[0]?.id;
        if (!aid) return toast('请先选择或上传文件', true);
        e.target.disabled = true;
        try {
          const res = await Y.api.extractLlmCandidates(aid);
          await renderDeliveryEntry();
          toast(`模型预抽取完成：新增 ${res.created_count} 条待确认候选（未改动人工记录）`);
        } finally { if (e.target.isConnected) e.target.disabled = false; }
        return;
      }
    } catch (err) { toast(err.message, true); }
  });

  document.addEventListener('submit', async e => {
    if (!isActive()) return;
    if (e.target.id === 'v05DiffForm') {
      e.preventDefault();
      try {
        const fd = new FormData(e.target);
        const diff = await Y.api.compareExports(S.package.id, String(fd.get('before')), String(fd.get('after')));
        const labels = { assets: '资料', objects: '对象', records: '记录', evidence: '依据', relations: '对应' };
        document.querySelector('#v05DiffResult').innerHTML = `<p>${esc(diff.warning)}</p>` + Object.entries(labels).map(([key, label]) => `<div>${esc(label)}：新增 ${diff[key].added.length} · 更改 ${diff[key].changed.length} · 移出 ${diff[key].removed.length}<small> ${esc([...diff[key].added, ...diff[key].changed, ...diff[key].removed].join('、'))}</small></div>`).join('');
      } catch (err) { toast(err.message, true); }
      return;
    }
    if (e.target.id === 'v05ProgressForm') {
      e.preventDefault();
      try {
        const body = Object.fromEntries(new FormData(e.target).entries());
        body.revision = Number(e.target.dataset.revision);
        const result = await Y.api.patchProgress(e.target.dataset.asset, body);
        e.target.dataset.revision = result.progress.revision;
        toast('资料状态已保存');
      } catch (err) { toast(err.message, true); }
      return;
    }
    if (e.target.id === 'v06ObjRelationForm') {
      e.preventDefault();
      try {
        const body = Object.fromEntries(new FormData(e.target).entries());
        await Y.api.createObjectRelation(S.package.id, body);
        await renderObjectsEntry(); toast('已添加对象级语义关系（默认待确认）');
      } catch (err) { toast(err.message, true); }
      return;
    }
    if (e.target.id !== 'v05RelationForm') return;
    e.preventDefault();
    try {
      const fd = new FormData(e.target);
      const body = Object.fromEntries(fd.entries());
      body.evidence_ids = body.evidence_id ? [body.evidence_id] : [];
      delete body.evidence_id;
      await Y.api.createRelation(S.package.id, body);
      await renderDeliveryEntry(); toast('已保存待确认对应');
    } catch (err) { toast(err.message, true); }
  });

  document.addEventListener('change', async e => {
    if (!isActive() || S.view !== 'package') return;
    if (e.target.id === 'v04HistIssuesToggle') {
      WB.showHistoryIssues = e.target.checked;
      await renderDeliveryEntry().catch(() => {});
    }

  });

  document.addEventListener('yanji:request-image-mode', async e => {
    if (!isActive() || !S.detail?.asset?.id) return;
    await mountAsset(S.detail.asset.id, { forceImage: true, locator: { page_id: e.detail?.pageId } });
  });

  async function openExportDialog({ originals = true } = {}) {
    const pid = S.package.id;
    const visibleIds = filteredAssets().map(a => a.id);
    const checkedIds = [...W.selected];
    const d = dialog('v04ExportDialog', `<form id="v04ExportForm">
      <div class="dialog-title"><div><span class="eyebrow">结构化交付（兼容 Schema 0.4）</span><h2>按范围与来源导出</h2></div><button type="button" class="icon-button" data-close="v04ExportDialog">×</button></div>
      <div class="v04-grid2">
        <label>导出范围<select name="scope" id="v04ExpScope"><option value="all">整个资料包（含全部对象与记录）</option><option value="current">仅当前有效版本</option><option value="filtered" ${visibleIds.length < S.assets.length ? 'selected' : ''}>当前筛选 (${visibleIds.length} 份)</option>${checkedIds.length ? `<option value="selected" selected>已勾选 (${checkedIds.length} 份)</option>` : ''}</select></label>
        <label>引用资料的处理<select name="dependency_mode" id="v04ExpDep"><option value="include">一并带上引用的资料</option><option value="declare">仅在清单中列出缺少的资料</option></select></label>
      </div>
      <label class="checked-label"><input type="checkbox" name="originals" id="v04ExpOrig" ${originals ? 'checked' : ''}> 包含原件文件</label>
      <p class="muted">不包含原件时仍会包含预览页图、摘录和标注；交付前请核对资料范围。</p>
      <p class="muted">本机研究端 ZIP 比较与合并最多接收单包 256MB，网页上传还受请求体积限制。大型原件建议另行交接，或按范围分批导出。</p>
      <details><summary>旧版文件标注交付</summary><p class="muted">仅供旧版消费者读取文件级标注，不包含当前专业记录和修订交付契约。</p><a data-legacy-export href="/api/packages/${pid}/export?originals=0" download>下载旧版文件标注包</a></details>
      <div id="v04ExpSummary" class="export-summary-box">正在计算依赖闭包与修订快照…</div>
      <div class="dialog-footer"><button type="button" class="button" data-close="v04ExportDialog">取消</button><button type="submit" class="button primary">生成并下载交付快照</button></div>
    </form>`);
    let latestPreview = null;
    let previewSeq = 0;
    let building = false;
    const summaryEl = d.querySelector('#v04ExpSummary');
    const submitBtn = d.querySelector('#v04ExportForm button[type="submit"]');
    if (submitBtn) submitBtn.disabled = true;
    const refreshPreview = async () => {
      const seq = ++previewSeq;
      latestPreview = null;
      if (summaryEl) summaryEl.dataset.ready = '0';
      if (submitBtn) submitBtn.disabled = true;
      const scope = d.querySelector('#v04ExpScope').value;
      const depMode = d.querySelector('#v04ExpDep').value;
      const orig = d.querySelector('#v04ExpOrig').checked;
      const preview = await Y.api.previewExport(pid, {
        scope,
        dependency_mode: depMode,
        originals: orig,
        asset_ids: scope === 'selected' ? checkedIds : (scope === 'filtered' ? visibleIds : []),
      });
      if (seq !== previewSeq || !d.open) return;
      latestPreview = preview;
      if (summaryEl) {
        summaryEl.innerHTML = `<div>将交付 <b>${latestPreview.final_file_count}</b> 份文件（目标 ${latestPreview.selected_file_count} + 补充依赖 ${latestPreview.included_dependency_asset_ids.length}）、<b>${latestPreview.object_count}</b> 个对象、<b>${latestPreview.record_count}</b> 条记录、<b>${latestPreview.evidence_count}</b> 份依据。</div><small>待确认记录 ${latestPreview.records_unreviewed} 条 · 无来源定位 ${latestPreview.records_without_evidence} 条 · 包外依据 ${latestPreview.declared_dependencies.length} 份 · 历史来源未随包 ${latestPreview.historical_evidence_outside_scope.length} 处 · 跨范围未导出关系 ${latestPreview.excluded_relation_count} 条</small>${latestPreview.subset_warning ? `<small style="color:#8c6323;display:block;margin-top:4px">⚠ ${esc(latestPreview.subset_warning)} (未归属记录 ${latestPreview.unattached_record_count} · 同对象未选记录 ${latestPreview.excluded_related_record_count})</small>` : ''}`;
        summaryEl.dataset.ready = '1';
        if (latestPreview.historical_dependencies.length) {
          summaryEl.insertAdjacentHTML('beforeend', `<div class="muted">历史依据未随包：${latestPreview.historical_dependencies.map(d => esc(d.relative_path || d.evidence_id)).join('、')}</div>`);
        }
      }
      if (submitBtn) submitBtn.disabled = false;
    };
    d.querySelector('#v04ExportForm').onsubmit = async ev => {
      ev.preventDefault();
      if (building || submitBtn.disabled || !latestPreview) return;
      building = true; submitBtn.disabled = true;
      try {
        const built = await Y.api.buildExport(pid, latestPreview.preview_id, latestPreview.snapshot_revision);
        d.close();
        triggerDownload(built.download_url);
        toast('已生成快照并请求下载。未保存时可在「待确认与交付」重新下载。');
        if (S.package?.id === pid && WB.entry === 'delivery') {
          await renderDeliveryEntry().catch(() => toast('快照已生成，请重开交付页查看', true));
        }
      } catch (err) { toast(err.message, true); }
      finally { building = false; if (d.open) submitBtn.disabled = !latestPreview; }
    };
    d.querySelector('#v04ExpScope').addEventListener('change', () => refreshPreview().catch(err => toast(err.message, true)));
    d.querySelector('#v04ExpDep').addEventListener('change', () => refreshPreview().catch(err => toast(err.message, true)));
    d.querySelector('#v04ExpOrig').addEventListener('change', () => refreshPreview().catch(err => toast(err.message, true)));
    await refreshPreview();
  }

  // Keep legacy HTTP consumers compatible while sending every current UI export entry
  // through the same scope/dependency preview and professional-record contract.
  document.addEventListener('click', async event => {
    const link = event.target.closest('a[href]');
    if (!isActive() || !link || link.hasAttribute('data-legacy-export')) return;
    const url = new URL(link.href, location.href);
    const match = url.origin === location.origin && url.pathname.match(/^\/api\/packages\/([^/]+)\/export$/);
    if (!match) return;
    event.preventDefault(); event.stopImmediatePropagation();
    try {
      if (S.view !== 'package' || S.package?.id !== match[1]) await openPackage(match[1]);
      await openExportDialog({ originals: url.searchParams.get('originals') !== '0' });
    } catch (error) { toast(error.message, true); }
  }, true);
  Y.workbench = { isActive, setupPackageShell, mountAsset, destroyTool, destroyEditor, openExportDialog };
})();
