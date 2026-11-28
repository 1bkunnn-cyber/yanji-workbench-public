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
  };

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

    const [detail, ctxData, progressRes] = await Promise.all([
      api('assets/' + aid),
      Y.api.getContext(S.package.id, aid, '', '', { signal }),
      Y.api.getProgress(aid, { signal }),
    ]);
    if (signal.aborted || S.view !== 'package') return;

    S.detail = detail;
    S.versions = detail.versions || [];
    S.tableData = detail.table_data || [];
    S.modelMeta = detail.model_meta || {};
    S.comments = detail.comments || [];
    WB.objectsCache = ctxData.objects || [];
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
    WB.activeTool = await tool.mount(toolHost, fullCtx, {
      signal,
      onSelect: sel => {
        WB.selection = sel;
        WB.editor?.updateSelection(sel);
      },
    });
    if (signal.aborted) { destroyTool(); return; }
    if (locator && WB.activeTool?.locate) {
      await WB.activeTool.locate(locator);
    }

    aPaneNow.innerHTML = `<div id="v04EditorHost"></div>`;
    WB.editor = Y.records.mountRecordEditor($('#v04EditorHost'), {
      context: fullCtx,
      selection: WB.selection,
      onSelectObject: oid => {
        WB.activeObjectId = oid || '';
        fullCtx.activeObjectId = WB.activeObjectId;
        WB.editor?.updateContext(fullCtx);
      },
      onRoleChange: nextCtx => {
        const merged = { ...fullCtx, ...nextCtx };
        WB.context = merged;
        WB.editor?.updateContext(merged);
      },
      onSaved: async () => {
        const objs = await Y.api.listObjects(S.package.id).catch(() => ({ objects: WB.objectsCache }));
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
    destroyTool();
    destroyEditor();
    renderEntryTabs();
    const pid = S.package.id;
    const [objRes, recRes, evRes] = await Promise.all([
      Y.api.listObjects(pid),
      Y.api.listRecords(pid),
      Y.api.listEvidence(pid),
    ]);
    WB.objectsCache = objRes.objects || [];
    const objs = WB.objectsCache;
    const recs = recRes.records || [];
    const evs = evRes.evidence || [];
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
    </div>`;

    const selObj = objs.find(o => o.id === WB.activeObjectId) || objs[0];
    if (selObj) WB.activeObjectId = selObj.id;
    const ctx = await Y.api.getContext(pid, S.detail?.asset?.id || '', '', selObj?.type_key || '');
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

  async function renderDeliveryEntry() {
    destroyTool();
    destroyEditor();
    renderEntryTabs();
    const pid = S.package.id;
    const [candRes, issRes, objRes, relationRes, evidenceRes, progressRes, exportsRes] = await Promise.all([
      Y.api.listCandidates(pid).catch(() => ({ candidates: [] })),
      Y.api.getIssues(pid, WB.showHistoryIssues).catch(() => ({ open_threads: [], threads: [], missing: '' })),
      Y.api.listObjects(pid).catch(() => ({ objects: WB.objectsCache })),
      Y.api.listRelations(pid),
      Y.api.listEvidence(pid),
      Y.api.getPackageProgress(pid),
      Y.api.listExports(pid),
    ]);
    const cands = candRes.candidates || [];
    const objs = objRes.objects || [];
    WB.objectsCache = objs;
    const threads = issRes.threads || [];
    const openThreads = issRes.open_threads || [];
    const relations = relationRes.relations || [];
    const relationEvidence = evidenceRes.evidence || [];
    const counts = progressRes.counts;
    const snapshots = (exportsRes.exports || []).filter(x => x.expires_at * 1000 > Date.now());
    const assetName = id => { const a = (S.assets || []).find(x => x.id === id); return a ? `${a.relative_path} · V${a.version_number || 1}` : id; };
    const pPane = $('#previewPane');
    const aPane = $('#annotationPane');
    if (!pPane || !aPane) return;

    pPane.innerHTML = `<div class="v04-dir-pane">
      <div class="v04-box-head"><h2>待确认候选与根问题台账 (${cands.filter(c => c.state === 'pending').length} 条待确认候选 · ${openThreads.length} 个未解决根问题)</h2>
        <div class="actions"><label style="font-size:12px"><input type="checkbox" id="v04HistIssuesToggle" ${WB.showHistoryIssues ? 'checked' : ''}> 含历史版问题</label><button type="button" class="button small" id="v04ExtractCandsBtn">🔍 提取当前包候选</button></div>
      </div>
      <section class="v04-box"><strong>本批整理进度（当前有效版本）</strong><p>资料 ${counts.total} 份 · 已清点 ${counts.inventory_checked} 份 · 可读 ${counts.readable} 份 · 无法读取 ${counts.unreadable} 份 · 本人已核实 ${counts.professional_confirmed} 份</p><small>清点、可读性和专业确认分别记录；接收原件不代表已核实。</small>
      ${(progressRes.items || []).filter(a => a.inventory !== 'checked' || a.readability === 'unreadable' || a.professional !== 'confirmed').map(a => `<div class="event"><span>${esc(a.relative_path)} · ${a.inventory === 'checked' ? '已清点' : '未清点'} · ${a.readability === 'readable' ? '可读' : a.readability === 'unreadable' ? '无法读取' : '可读性未检查'} · ${a.professional === 'confirmed' ? '本人已核实' : a.professional === 'in_progress' ? '整理中' : '专业未确认'} ${esc(a.note)}</span><button class="button small" data-v04-jump-asset="${esc(a.id)}">查看</button></div>`).join('') || '<p class="muted">当前有效资料均已标记核实。</p>'}</section>
      <section class="v04-box"><strong>资料之间的对应</strong><p class="muted">按方向说明两份资料的业务关系，创建后默认为待确认；同一对象不代表同一版本。</p>
        <form id="v05RelationForm"><label>这份资料<select name="from_asset_id" required><option value="">请选择</option>${(S.assets || []).map(a => `<option value="${esc(a.id)}">${esc(assetName(a.id))}</option>`).join('')}</select></label>
        <label>关系<select name="relation_kind"><option value="responds_to">回应或依据</option><option value="same_scheme_view">同方案不同视角</option><option value="reviews">评审针对</option><option value="adopts">采用</option><option value="supersedes">替代</option><option value="related">其他关联</option></select></label>
        <label>另一份资料<select name="to_asset_id" required><option value="">请选择</option>${(S.assets || []).map(a => `<option value="${esc(a.id)}">${esc(assetName(a.id))}</option>`).join('')}</select></label>
        <label>涉及对象（可选）<select name="object_id"><option value="">暂不绑定对象</option>${objs.map(o => `<option value="${esc(o.id)}">${esc(o.name)}</option>`).join('')}</select></label>
        <label>关联依据（可选；须属于上面两份资料）<select name="evidence_id"><option value="">暂不绑定依据</option>${relationEvidence.map(ev => `<option value="${esc(ev.id)}">${esc(assetName(ev.asset_id))} · ${esc(ev.quote || ev.locator_kind)}</option>`).join('')}</select></label>
        <label>说明与确认依据<input name="note" placeholder="例如：版本对应尚待项目方确认"></label><button class="button small primary" type="submit">保存待确认对应</button></form>
        ${relations.map(r => `<div class="event"><span>${esc(assetName(r.from_asset_id))} → ${esc(({responds_to:'回应或依据',same_scheme_view:'同方案不同视角',reviews:'评审针对',adopts:'采用',supersedes:'替代',related:'其他关联'})[r.relation_kind])} → ${esc(assetName(r.to_asset_id))} · ${r.review_state === 'confirmed' ? '已确认' : '待确认'}<br>${esc(r.note)} · 对象：${esc(objs.find(o => o.id === r.object_id)?.name || '未绑定')} · 依据 ${r.evidence_ids.length} 处</span><div>${r.review_state !== 'confirmed' ? `<button class="button small" data-v05-confirm-relation="${esc(r.id)}" data-revision="${r.revision}">本人确认</button>` : ''}<button class="button small" data-v05-archive-relation="${esc(r.id)}" data-revision="${r.revision}">归档</button></div></div>`).join('') || '<p class="muted">尚无对应关系。</p>'}
      </section>
      <section class="v04-box"><strong>系统候选队列（带来源行/引文分组，采纳后生成正式记录）</strong>
        ${cands.map(c => `<div class="v04-rec-card" data-cand-id="${esc(c.id)}">
          <div class="v04-rec-top"><b>${esc(c.proposed_kind)}</b><span>${esc(c.state)} · v${c.revision}</span></div>
          <div class="v04-rec-body">${esc(JSON.stringify(c.proposed_content))}</div>
          ${c.state === 'pending' ? `<div class="v04-grid2" style="margin-top:6px"><select data-cand-obj="${esc(c.id)}"><option value="">暂不绑定对象</option>${objs.map(o => `<option value="${esc(o.id)}" ${o.id === c.object_id ? 'selected' : ''}>${esc(o.name)}</option>`).join('')}</select><input data-cand-note="${esc(c.id)}" placeholder="采纳修正说明（可选，保留原候选值）"></div>
            <div class="v04-rec-actions" style="margin-top:6px"><button type="button" class="button small primary" data-cand-act="accepted:${esc(c.id)}">接受 / 修正采纳</button><button type="button" class="button small" data-cand-act="deferred:${esc(c.id)}">暂缓</button><button type="button" class="button small danger" data-cand-act="rejected:${esc(c.id)}">拒绝</button></div>` : ''}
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
      <section class="v04-box"><strong>交付批次变化</strong><p class="muted">比较尚未过期的本机快照；导出范围不同也会造成增减，结果需要结合各自清单判断。</p>
      ${snapshots.length >= 2 ? `<form id="v05DiffForm"><label>较早批次<select name="before">${snapshots.map((s, i) => `<option value="${esc(s.id)}" ${i === 1 ? 'selected' : ''}>${esc(s.created)} · ${esc(s.manifest.scope || '')} · ${esc(s.id.slice(0,8))}</option>`).join('')}</select></label><label>较新批次<select name="after">${snapshots.map((s, i) => `<option value="${esc(s.id)}" ${i === 0 ? 'selected' : ''}>${esc(s.created)} · ${esc(s.manifest.scope || '')} · ${esc(s.id.slice(0,8))}</option>`).join('')}</select></label><button type="submit" class="button small">比较批次</button></form><div id="v05DiffResult"></div>` : '<p class="muted">至少需要两次未过期的快照。</p>'}</section>
    </div>`;
  }

  function setupPackageShell() {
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
        const cands = (await Y.api.listCandidates(S.package.id)).candidates || [];
        const cand = cands.find(c => c.id === cid);
        if (cand) {
          const objSel = document.querySelector(`[data-cand-obj="${cid}"]`)?.value || '';
          const noteEdit = document.querySelector(`[data-cand-note="${cid}"]`)?.value.trim() || '';
          const patch = { ...(objSel ? { object_id: objSel } : {}), ...(noteEdit ? { content: { note: noteEdit } } : {}) };
          await Y.api.resolveCandidate(cid, { revision: cand.revision, decision, request_id: crypto.randomUUID(), record_patch: patch });
          await renderDeliveryEntry();
          toast('候选处理已保存');
        }
        return;
      }
      if (e.target.id === 'v04ExtractCandsBtn') {
        for (const a of (S.assets || [])) {
          await Y.api.extractCandidates(a.id).catch(() => {});
        }
        await renderDeliveryEntry();
        toast('已完成本包候选提取');
        return;
      }
      const resTh = e.target.closest('[data-v04-resolve-thread]');
      if (resTh) {
        await api(`comments/${resTh.dataset.v04ResolveThread}`, { method: 'PATCH', body: { status: 'resolved' } });
        await renderDeliveryEntry();
        toast('根问题已标记解决');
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

  async function openExportDialog() {
    const pid = S.package.id;
    const visibleIds = filteredAssets().map(a => a.id);
    const checkedIds = [...W.selected];
    const d = dialog('v04ExportDialog', `<form id="v04ExportForm">
      <div class="dialog-title"><div><span class="eyebrow">结构化交付（兼容 Schema 0.4）</span><h2>按范围与来源导出</h2></div><button type="button" class="icon-button" data-close="v04ExportDialog">×</button></div>
      <div class="v04-grid2">
        <label>导出范围<select name="scope" id="v04ExpScope"><option value="all">整个资料包（含全部对象与记录）</option><option value="current">仅当前有效版本</option><option value="filtered" ${visibleIds.length < S.assets.length ? 'selected' : ''}>当前筛选 (${visibleIds.length} 份)</option>${checkedIds.length ? `<option value="selected" selected>已勾选 (${checkedIds.length} 份)</option>` : ''}</select></label>
        <label>引用资料的处理<select name="dependency_mode" id="v04ExpDep"><option value="include">一并带上引用的资料</option><option value="declare">仅在清单中列出缺少的资料</option></select></label>
      </div>
      <label class="checked-label"><input type="checkbox" name="originals" id="v04ExpOrig" checked> 包含原件文件</label>
      <div id="v04ExpSummary" class="export-summary-box">正在计算依赖闭包与修订快照…</div>
      <div class="dialog-footer"><button type="button" class="button" data-close="v04ExportDialog">取消</button><button type="submit" class="button primary">生成并下载交付快照</button></div>
    </form>`);
    let latestPreview = null;
    const summaryEl = d.querySelector('#v04ExpSummary');
    const submitBtn = d.querySelector('#v04ExportForm button[type="submit"]');
    if (submitBtn) submitBtn.disabled = true;
    const refreshPreview = async () => {
      if (summaryEl) summaryEl.dataset.ready = '0';
      if (submitBtn) submitBtn.disabled = true;
      const scope = d.querySelector('#v04ExpScope').value;
      const depMode = d.querySelector('#v04ExpDep').value;
      const orig = d.querySelector('#v04ExpOrig').checked;
      latestPreview = await Y.api.previewExport(pid, {
        scope,
        dependency_mode: depMode,
        originals: orig,
        asset_ids: scope === 'selected' ? checkedIds : (scope === 'filtered' ? visibleIds : []),
      });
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
      try {
        if (!latestPreview) await refreshPreview();
        const built = await Y.api.buildExport(pid, latestPreview.preview_id, latestPreview.snapshot_revision);
        d.close();
        triggerDownload(built.download_url);
        toast('已生成交付快照，开始下载');
      } catch (err) { toast(err.message, true); }
    };
    d.querySelector('#v04ExpScope').addEventListener('change', () => refreshPreview().catch(err => toast(err.message, true)));
    d.querySelector('#v04ExpDep').addEventListener('change', () => refreshPreview().catch(err => toast(err.message, true)));
    d.querySelector('#v04ExpOrig').addEventListener('change', () => refreshPreview().catch(err => toast(err.message, true)));
    await refreshPreview();
  }

  Y.workbench = { isActive, setupPackageShell, mountAsset, destroyTool, destroyEditor, openExportDialog };
})();
