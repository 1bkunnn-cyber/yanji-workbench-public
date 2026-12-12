/* V0.4 adaptive Record & Object Editor mounted by workbench. */
(function () {
  'use strict';
  const Y = window.YanjiSupply = window.YanjiSupply || {};
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  const KIND_LABELS = {
    property: '材料与工艺参数',
    manufacturing_constraint: '制造约束 / DFM',
    engineering_verification: '初审 / 样机验证',
    design_intent: '设计意图与感性讲解',
    expert_judgement: '工程师专业判断',
    user_feedback: '已有用户反馈',
    requirement: '输入要求与约束',
    review_finding: '评审与待补事项',
    legacy: '旧版历史快照',
  };

  // Tab-local drafts never leave this browser. Keep an in-memory fallback if storage is unavailable.
  const drafts = new Map();
  let storageFailed = false;
  const draftPrefix = 'yanji:supply-draft:';
  function readDraft(key) {
    if (drafts.has(key)) return drafts.get(key);
    try { return JSON.parse(sessionStorage.getItem(draftPrefix + key) || 'null'); }
    catch (_) { return null; }
  }
  function writeDraft(key, value) {
    drafts.set(key, value);
    try { sessionStorage.setItem(draftPrefix + key, JSON.stringify(value)); }
    catch (_) { storageFailed = true; }
  }
  function clearDraft(key) {
    drafts.delete(key);
    try { sessionStorage.removeItem(draftPrefix + key); } catch (_) { storageFailed = true; }
  }
  window.addEventListener('beforeunload', event => {
    if (storageFailed && drafts.size) { event.preventDefault(); event.returnValue = ''; }
  });

  function mountRecordEditor(host, { context, selection, onSaved, onSelectObject, onRoleChange, prepareSelection }) {
    let disposed = false;
    let state = {
      context,
      selection: selection || null,
      records: [],
      evidences: [],
      objQuery: '',
      optionFilter: '',
      activeKind: context?.profile?.allowed_record_kinds?.[0] || 'property',
      editingRecord: null,
      loading: false,
      selectedMaterials: [],
      selectedProcesses: [],
      selectedSemantics: [],
      extraParams: [],
      pendingRole: '',
      saving: false,
    };

    const pid = () => state.context.package_id;
    const activeObj = () => (state.context.objects || []).find(o => o.id === state.context.activeObjectId) || null;
    const resolvedProfile = () => Y.profiles.resolveProfile(state.context, activeObj());
    const contextKey = () => JSON.stringify([pid(), state.context.asset?.id || 'objects', state.context.activeObjectId || '']);
    const formKey = kind => contextKey() + ':' + kind;
    const lastKind = readDraft(contextKey() + ':kind');
    if (typeof lastKind === 'string') state.activeKind = lastKind;

    function rememberDraft() {
      const form = host.querySelector('#v04RecordForm');
      if (!form || form.dataset.dirty !== '1') return;
      writeDraft(form.dataset.draftKey, {
        fields: Object.fromEntries(new FormData(form)),
        materials: [...state.selectedMaterials], processes: [...state.selectedProcesses], semantics: [...state.selectedSemantics],
      });
      writeDraft(form.dataset.contextKey + ':kind', form.dataset.kind);
    }

    function markDraft() {
      const form = host.querySelector('#v04RecordForm');
      if (form) form.dataset.dirty = '1';
      rememberDraft();
      const status = host.querySelector('#v04DraftStatus');
      if (status) status.textContent = storageFailed ? '草稿仅暂存在当前页面，关闭前请保存' : '草稿已暂存于本机当前标签页，尚未保存为正式记录';
    }

    function renderRecordItems() {
      const obj = activeObj();
      const visibleRecords = obj ? state.records.filter(r => r.object_id === obj.id) : state.records;
      return visibleRecords.map(r => `<article class="v04-rec-card ${r.review_state === 'legacy' ? 'legacy' : ''}" data-rec-id="${esc(r.id)}">
        <div class="v04-rec-top"><b>${esc(KIND_LABELS[r.record_kind] || r.record_kind)}</b><span>${esc(r.certainty)} · ${esc(r.source_kind)} · v${r.revision}</span></div>
        <div class="v04-rec-body">${esc(summarizeRecord(r))}</div>
        ${r.evidence_needs_review ? '<small class="v04-ocr-warn">依据区域已改变、删除或归档；旧定位保留，请补充新依据后再核实。</small>' : ''}
        <div class="v04-rec-foot"><small>依据 ${r.evidence_ids?.length || 0} 条${r.evidence_ids?.length ? '' : '（来源定位待补）'} · ${r.review_state === 'confirmed' ? '已核实' : r.review_state === 'legacy' ? '历史迁移(保留旧态)' : '待确认'}</small><div class="v04-rec-actions">${r.review_state !== 'confirmed' ? `<button type="button" class="link-btn" data-v04-confirm="${esc(r.id)}">标记确认</button>` : ''}${r.review_state !== 'legacy' ? `<button type="button" class="link-btn" data-v06-edit-rec="${esc(r.id)}">编辑</button>` : ''}<button type="button" class="link-btn" data-v04-history="${esc(r.id)}">修订历史</button>${r.content?.summary || r.content?.explanation || r.content?.note ? `<button type="button" class="link-btn" data-v04-correct="${esc(r.id)}">更正文案</button>` : ''}<button type="button" class="link-btn danger" data-v04-del-rec="${esc(r.id)}">归档</button></div></div>
        <div class="v04-rec-detail" hidden></div>
        ${r.evidence_needs_review ? `<button type="button" class="link-btn" data-v04-replace-evidence="${esc(r.id)}" title="以当前选区替换此记录的失效依据，保留其他依据和修订历史">用当前选区替换失效依据</button>` : ''}
      </article>`).join('') || '<p class="muted">暂无此类记录。</p>';
    }

    function renderObjectChips() {
      const obj = activeObj();
      const objs = (state.context.objects || []).filter(o => !state.objQuery || o.name.toLowerCase().includes(state.objQuery.toLowerCase()));
      return `<button type="button" class="chip-btn ${!obj ? 'active' : ''}" data-v04-obj="">全部 / 暂不绑定对象</button>` +
        objs.map(o => `<button type="button" class="chip-btn ${o.id === obj?.id ? 'active' : ''}" data-v04-obj="${esc(o.id)}">${esc(o.name)}${o.type_key === 'non_fridge' ? '<small>(通用)</small>' : ''}</button>`).join('');
    }

    let refreshSeq = 0;
    async function refreshData() {
      if (disposed || !pid()) return;
      const seq = ++refreshSeq;
      state.loading = true;
      if (!host.querySelector('.v04-editor')) render();
      try {
        const [recRes, evRes, objRes] = await Promise.all([
          Y.api.listRecords(pid(), state.context.activeObjectId ? { object_id: state.context.activeObjectId } : {}),
          Y.api.listEvidence(pid(), state.context.asset?.id ? { asset_id: state.context.asset.id } : {}),
          Y.api.listObjects(pid()),
        ]);
        if (disposed || seq !== refreshSeq) return;
        state.records = recRes.records || [];
        state.evidences = evRes.evidence || [];
        state.context.objects = objRes.objects || [];
      } finally {
        state.loading = false;
        if (!disposed && seq === refreshSeq) {
          const listEl = host.querySelector('.v04-record-list');
          const chipsEl = host.querySelector('.v04-obj-chips');
          const cntEl = host.querySelector('#v04RecCount');
          if (listEl && chipsEl) {
            const obj = activeObj();
            const cnt = (obj ? state.records.filter(r => r.object_id === obj.id) : state.records).length;
            if (cntEl) cntEl.textContent = String(cnt);
            chipsEl.innerHTML = renderObjectChips();
            listEl.innerHTML = renderRecordItems();
          } else {
            render();
          }
        }
      }
    }

    function renderOptionPicker(fieldKey, selectedList, targetName) {
      const fld = Y.profiles.getField(state.context, fieldKey);
      const opts = fld?.options || [];
      const q = state.optionFilter.trim().toLowerCase();
      const filtered = q ? opts.filter(o => o.toLowerCase().includes(q)) : opts;
      return `<div class="v04-opt-group" data-opt-field="${esc(fieldKey)}">
        <div class="v04-opt-head"><span>${esc(fld?.label || fieldKey)}（共${opts.length}项）</span>
          <div class="v04-opt-inline">
            <input type="text" class="v04-opt-add-input" data-add-opt-input="${esc(fieldKey)}" placeholder="搜索或输入新词回车">
            <button type="button" class="button small" data-add-opt-btn="${esc(fieldKey)}">＋ 新增</button>
          </div>
        </div>
        <div class="chip-grid">${filtered.map(o => `<button type="button" class="chip-btn ${selectedList.includes(o) ? 'active' : ''}" data-pick-opt="${esc(targetName)}" data-opt-val="${esc(o)}">${esc(o)}</button>`).join('') || '<small class="muted">无匹配项，可直接点击上方“＋ 新增”</small>'}</div>
      </div>`;
    }

    function render() {
      if (disposed) return;
      rememberDraft();
      const ctx = state.context;
      const profile = resolvedProfile();
      const obj = activeObj();
      const objs = (ctx.objects || []).filter(o => !state.objQuery || o.name.toLowerCase().includes(state.objQuery.toLowerCase()));
      const sel = state.selection;
      const caps = ctx.capabilities || {};
      const kinds = profile.allowed_record_kinds || ['property', 'design_intent', 'expert_judgement', 'user_feedback', 'requirement', 'review_finding'];
      if (!kinds.includes(state.activeKind)) state.activeKind = kinds[0] || 'property';
      const draft = readDraft(formKey(state.activeKind));
      state.selectedMaterials = draft?.materials || [];
      state.selectedProcesses = draft?.processes || [];
      state.selectedSemantics = draft?.semantics || [];

      const visibleRecords = obj
        ? state.records.filter(r => r.object_id === obj.id)
        : state.records;

      host.innerHTML = `<div class="v04-editor">
        <div class="v04-context-bar">
          <div><span class="v04-role-badge">${esc(profile.label)}</span><small class="muted">${profile.uses_fridge_preset ? ' · 冰箱场景' : ' · 中性自适应'}</small></div>
          <select id="v04RoleSelect" aria-label="资料用途">${Object.entries(ctx.role_labels || {}).map(([k, lbl]) => `<option value="${esc(k)}" ${k === (state.pendingRole || ctx.role || profile.profile_key) ? 'selected' : ''}>${esc(lbl)}</option>`).join('')}</select>
        </div>
        ${state.pendingRole ? '<div class="v04-role-pending"><span>用途尚未应用；应用后调整此文件的工作台，原记录保留。</span><button type="button" class="button small primary" data-v04="apply-role">应用用途</button><button type="button" class="button small" data-v04="cancel-role">取消</button></div>' : ''}

        <section class="v04-box">
          <div class="v04-box-head"><strong>1. 关联包级对象（跨图文表共用）</strong><input id="v04ObjSearch" class="v04-mini-input" placeholder="筛选对象…" value="${esc(state.objQuery)}"></div>
          <div class="v04-obj-create">
            <input id="v04NewObjName" placeholder="新建对象名（如：内胆风道盖）">
            <select id="v04NewObjType"><option value="component">产品部件</option><option value="non_fridge">非冰箱/通用对象</option><option value="material">材料资源</option></select>
            <button type="button" class="button small primary" data-v04="create-obj">＋ 建对象</button>
          </div>
          <div class="v04-obj-chips">
            ${renderObjectChips()}
          </div>
        </section>

        ${sel ? `<div class="v04-selection-banner"><span><b>当前定位：</b>${esc(sel.locator_kind)} · ${esc(sel.quote || JSON.stringify(sel.locator).slice(0, 60))}</span><button type="button" class="link-btn" data-v04="clear-sel">清除</button></div>` : `<div class="v04-hint-line muted">提示：在左侧圈画区域、划选原文或点选表格行，保存记录时自动绑定来源定位。</div>`}

        <section class="v04-box">
          <div class="v04-box-head"><strong>2. 记录专业与感性信息</strong></div>
          <div class="v04-kind-tabs">${kinds.map(k => `<button type="button" class="chip-btn ${state.activeKind === k ? 'active' : ''}" data-v04-kind="${esc(k)}">${esc(KIND_LABELS[k] || k)}</button>`).join('')}</div>
          <form id="v04RecordForm" class="v04-rec-form" data-draft-key="${esc(formKey(state.activeKind))}" data-context-key="${esc(contextKey())}" data-kind="${esc(state.activeKind)}" data-dirty="${draft ? '1' : '0'}">
            ${state.activeKind === 'property' ? `
              <input id="v04OptFilter" class="v04-mini-input" placeholder="搜索可用材料 / 工艺 / 选项…" value="${esc(state.optionFilter)}">
              ${renderOptionPicker('material', state.selectedMaterials, 'materials')}
              ${renderOptionPicker('process', state.selectedProcesses, 'processes')}
              <div class="v04-grid3">
                <label>色彩名称<input name="color_name" placeholder="如：星云灰 / 曜石黑"></label>
                <label>色号 / 色值<input name="color_code" placeholder="如：#2A2F35 / Pantone"></label>
                <label>表面质感<input name="finish_effect" list="v04FinishOpts" placeholder="如：哑光拉丝"><datalist id="v04FinishOpts">${(Y.profiles.getField(ctx, 'appearance')?.options || ['哑光', '高光', '拉丝纹理', '缎面', '透明']).map(x => `<option value="${esc(x)}">`).join('')}</datalist></label>
              </div>
              <div class="v04-grid2">
                <label>参数名称<input name="param_name" list="v04ParamOpts" placeholder="如：壁厚"><datalist id="v04ParamOpts">${(Y.profiles.getField(ctx, 'param')?.options || []).map(x => `<option value="${esc(x)}">`).join('')}</datalist></label>
                <label>数值与单位<div class="v04-inline2"><input name="param_value" placeholder="如：1.4"><select name="param_unit">${(Y.profiles.getField(ctx, 'param')?.unit_options || ['mm', '℃', '无']).map(u => `<option>${esc(u)}</option>`).join('')}</select></div></label>
              </div>
              <label>适用条件<input name="param_condition" placeholder="如温度、适用部位或测试前提"></label>
              <div class="v06-extra-params">
                ${(state.extraParams || []).map((ep, idx) => `<div class="v06-param-row" data-extra-param-row="${idx}">
                  <input data-ep-field="name" data-ep-idx="${idx}" list="v04ParamOpts" value="${esc(ep.name)}" placeholder="参数名（如：拔模斜度）">
                  <input data-ep-field="value" data-ep-idx="${idx}" value="${esc(ep.value)}" placeholder="数值（如：≥1.5）">
                  <select data-ep-field="unit" data-ep-idx="${idx}">${(Y.profiles.getField(ctx, 'param')?.unit_options || ['mm', '°', '℃', 'μm', '%', 'MPa', '无']).map(u => `<option ${u === ep.unit ? 'selected' : ''}>${esc(u)}</option>`).join('')}</select>
                  <input data-ep-field="condition" data-ep-idx="${idx}" value="${esc(ep.condition || '')}" placeholder="条件（可选）">
                  <button type="button" class="link-btn danger" data-v06-del-param="${idx}" title="移除该参数">×</button>
                </div>`).join('')}
                <button type="button" class="button small" data-v06-add-param="1">＋ 添加更多工艺参数</button>
              </div>
              <label>CMF 搭配 / 工艺备注<textarea name="note" rows="2" placeholder="记录色彩+材料+工艺搭配说明、适用部位或工艺条件"></textarea></label>
            ` : state.activeKind === 'manufacturing_constraint' ? `
              <div class="v04-grid2">
                <label>约束类别<select name="constraint_category"><option>注塑</option><option>钣金</option><option>涂装/表面处理</option><option>装配/公差</option><option>结构强度</option><option>BOM成本</option><option>安规/合规</option></select></label>
                <label>限制 / 公差指标<input name="limit_spec" required placeholder="如：壁厚 ≥1.8mm，拔模斜度 ≥1.5°"></label>
              </div>
              <label>触发条件 / 适用部位<input name="condition" placeholder="如：高光ABS门板大平面区域，模具流长比>120"></label>
              <label>违背后果 / DFM 风险<input name="consequence" placeholder="如：易缩痕、拉伤或脱模顶白"></label>
              <div class="v04-grid2">
                <label>整改 / 设计建议<input name="mitigation" placeholder="如：背面加强筋厚度控制在主壁厚0.6倍以内"></label>
                <label>BOM 成本影响<input name="bom_impact" placeholder="如：+3~5元/台（可选）"></label>
              </div>
              <label>补充摘要<textarea name="summary" rows="2" placeholder="补充制造约束依据或产线经验"></textarea></label>
            ` : state.activeKind === 'engineering_verification' ? `
              <div class="v04-grid3">
                <label>验证阶段<select name="stage"><option>工程初审</option><option>手板样机</option><option>试模验证</option><option>小批试产</option><option>量产复核</option></select></label>
                <label>验证结论<select name="verdict"><option>通过</option><option>有条件通过</option><option>驳回</option><option>待复测</option></select></label>
                <label>缺陷分类<select name="defect_type"><option value="">无缺陷</option><option>尺寸公差</option><option>外观/CMF</option><option>装配干涉</option><option>工艺可行性</option><option>功能/可靠性</option></select></label>
              </div>
              <div class="v04-grid2">
                <label>实测值 / 现象<input name="measured_value" placeholder="如：门体缝隙 2.6mm，右上角轻微缩痕"></label>
                <label>标准值 / 目标<input name="standard_value" placeholder="如：缝隙 ≤2.0±0.3mm"></label>
              </div>
              <label>整改措施 / 闭环要求<textarea name="action_plan" rows="2" placeholder="记录驳回原因、整改责任或复测条件"></textarea></label>
              <label>摘要备注<input name="summary" placeholder="简明验证结论摘要"></label>
            ` : state.activeKind === 'design_intent' || state.activeKind === 'user_feedback' || state.activeKind === 'expert_judgement' ? `
              ${renderOptionPicker('semantics', state.selectedSemantics, 'semantics')}
              <label>核心讲解 / 结论<textarea name="explanation" rows="2" required placeholder="例如：竖向拉丝配隐藏面板消除了视觉割裂感，或工程师专业判断依据"></textarea></label>
              <div class="v04-grid2">
                <label>适用人群 / 场景<input name="target_group" list="v04TargetOpts" placeholder="例如：品质中产厨房"><datalist id="v04TargetOpts">${(Y.profiles.getField(ctx, 'target_group')?.options || []).map(x => `<option value="${esc(x)}">`).join('')}</datalist></label>
                <label>感性倾向<select name="polarity"><option value="">无固定打分</option><option>加分亮点</option><option>一般</option><option>扣分痛点</option></select></label>
              </div>
            ` : `
              <label>要求 / 问题内容<textarea name="summary" rows="2" required placeholder="输入设计输入要求、缺陷说明或待确认问题"></textarea></label>
              <label>触发条件 / 适用阶段<input name="applicability_note" placeholder="如：仅限展示样机，量产前需实测"></label>
            `}
            <div class="v04-grid3">
              <label>信息来源<select name="source_kind"><option value="engineer">工程师整理/判断</option><option value="document">原文/报告提取</option><option value="user_feedback">真实用户反馈</option><option value="model">三维模型线索</option></select></label>
              <label>确定度<select name="certainty"><option>参考</option><option>展示</option><option>建议</option><option>实测</option><option>量产确认</option><option>待核实</option><option>未知</option></select></label>
              <label>审核语义<select name="review_state"><option value="unreviewed">待确认/草稿</option><option value="confirmed">本人核实确认</option></select></label>
            </div>
            <small id="v04DraftStatus" role="status" class="muted">${draft ? (storageFailed ? '草稿仅暂存在当前页面，关闭前请保存' : '已恢复本机草稿，尚未保存为正式记录') : '填写后暂存本机草稿；点击保存才生成正式记录'}</small>
            <div class="v04-form-foot"><small class="muted">${obj ? `将写入对象「${esc(obj.name)}」` : '暂不绑定对象，后续可随时归属'}</small><button type="submit" class="button small primary" ${state.saving ? 'disabled' : ''}>${state.saving ? '正在保存…' : '保存专业记录'}</button></div>
          </form>
        </section>

        <section class="v04-box">
          <div class="v04-box-head"><strong>3. 已存记录 (<span id="v04RecCount">${visibleRecords.length}</span>)</strong><small class="muted">${caps.can_play_media ? '音视频仅归档/基础播放' : ''}</small></div>
          <div class="v04-record-list">
            ${renderRecordItems()}
          </div>
        </section>
      </div>`;
      if (draft?.fields) {
        const form = host.querySelector('#v04RecordForm');
        Object.entries(draft.fields).forEach(([name, value]) => { const input = form.elements.namedItem(name); if (input) input.value = value; });
      }
    }

    function summarizeRecord(r) {
      const c = r.content || {};
      const parts = [];
      if (c.materials?.length) parts.push('材料:' + c.materials.join('/'));
      if (c.processes?.length) parts.push('工艺:' + c.processes.join('→'));
      if (c.color_name || c.color_code) parts.push(`色彩:${[c.color_name, c.color_code].filter(Boolean).join(' ')}`);
      if (c.finish_effect) parts.push('质感:' + c.finish_effect);
      if (Array.isArray(c.params) && c.params.length) {
        parts.push('参数:' + c.params.map(p => `${p.name || '参数'}:${p.value ?? ''}${p.unit || ''}${p.condition ? `(${p.condition})` : ''}`).join('，'));
      } else if (c.param_name) {
        parts.push(`${c.param_name}:${c.param_value ?? ''}${c.param_unit || ''}`);
      }
      if (c.constraint_category || c.limit_spec) parts.push(`[${c.constraint_category || 'DFM'}] ${c.limit_spec || ''}`);
      if (c.target_group) parts.push('人群或场景:' + c.target_group);
      if (c.polarity) parts.push('倾向:' + c.polarity);
      if (c.consequence) parts.push('后果:' + c.consequence);
      if (c.bom_impact) parts.push('成本影响:' + c.bom_impact);
      if (c.condition) parts.push('条件:' + c.condition);
      if (c.mitigation) parts.push('建议:' + c.mitigation);
      if (c.stage || c.verdict) parts.push(`[${c.stage || '验证'}·${c.verdict || ''}]${c.defect_type ? ' ' + c.defect_type : ''}`);
      if (c.measured_value === 0 || c.measured_value) parts.push(`实测:${c.measured_value}${c.standard_value === 0 || c.standard_value ? ' / 标准:' + c.standard_value : ''}`);
      if (c.action_plan) parts.push('整改:' + c.action_plan);
      if (c.semantics?.length) parts.push('感性:' + c.semantics.join('、'));
      if (c.explanation) parts.push(c.explanation);
      if (c.summary) parts.push(c.summary);
      if (c.note) parts.push(c.note);
      if (!parts.length && c.fields) parts.push(Object.entries(c.fields).filter(([, v]) => v && (!Array.isArray(v) || v.length)).map(([k, v]) => `${k}:${v}`).join('；'));
      return parts.join(' | ').slice(0, 260) || '(无摘要文本)';
    }

    const onClick = async event => {
      if (disposed) return;
      try {
        const objBtn = event.target.closest('[data-v04-obj]');
        if (objBtn) {
          onSelectObject?.(objBtn.dataset.v04Obj || '');
          return;
        }
        const kindBtn = event.target.closest('[data-v04-kind]');
        if (kindBtn) { state.activeKind = kindBtn.dataset.v04Kind; render(); return; }

        const pickOpt = event.target.closest('[data-pick-opt]');
        if (pickOpt) {
          const target = pickOpt.dataset.pickOpt, val = pickOpt.dataset.optVal;
          const key = target === 'materials' ? 'selectedMaterials' : (target === 'processes' ? 'selectedProcesses' : 'selectedSemantics');
          state[key] = state[key].includes(val) ? state[key].filter(x => x !== val) : [...state[key], val];
          markDraft();
          render(); return;
        }
        const addBtn = event.target.closest('[data-add-opt-btn]');
        if (addBtn) {
          const fk = addBtn.dataset.addOptBtn;
          const inp = host.querySelector(`[data-add-opt-input="${fk}"]`);
          const val = inp?.value.trim();
          if (!val) return toast('请输入新选项名称', true);
          await Y.profiles.addPackageOption(state.context, fk, val);
          if (fk === 'material' && !state.selectedMaterials.includes(val)) state.selectedMaterials.push(val);
          if (fk === 'process' && !state.selectedProcesses.includes(val)) state.selectedProcesses.push(val);
          if (fk === 'semantics' && !state.selectedSemantics.includes(val)) state.selectedSemantics.push(val);
          if (disposed) return;
          markDraft();
          toast(`已将「${val}」加入本资料包并选中`);
          render(); return;
        }
        const v04Btn = event.target.closest('[data-v04]');
        if (v04Btn) {
          const act = v04Btn.dataset.v04;
          if (act === 'cancel-role') { state.pendingRole = ''; render(); return; }
          if (act === 'apply-role') {
            v04Btn.disabled = true;
            try {
              const res = await Y.api.patchAssetContext(state.context.asset.id, { revision: state.context.context_revision || 0, role: state.pendingRole });
              if (disposed) return;
              rememberDraft(); state.pendingRole = '';
              state.context = { ...state.context, ...res };
              onRoleChange?.(res);
              render();
              toast('资料用途已应用，原记录与其他类型草稿保留');
            } finally { if (v04Btn.isConnected) v04Btn.disabled = false; }
            return;
          }
          if (act === 'create-obj') {
            const name = host.querySelector('#v04NewObjName')?.value.trim();
            const typeKey = host.querySelector('#v04NewObjType')?.value || 'component';
            if (!name) return toast('请输入对象名称', true);
            const res = await Y.api.createObject(pid(), { name, type_key: typeKey });
            state.context.objects = [...(state.context.objects || []), res.object];
            onSelectObject?.(res.object.id);
            toast(`已新建包级对象：${name}`);
            onSaved?.();
          }
          if (act === 'clear-sel') { state.selection = null; render(); }
          return;
        }
        const replaceBtn = event.target.closest('[data-v04-replace-evidence]');
        if (replaceBtn) {
          const rec = state.records.find(r => r.id === replaceBtn.dataset.v04ReplaceEvidence);
          const assetId = state.context.asset?.id;
          const selection = state.selection ? structuredClone(state.selection) : null;
          if (!rec || !assetId || !selection) throw new Error('请先在资料中重新选择有效区域、原文或表格行');
          replaceBtn.disabled = true;
          try {
            const ready = prepareSelection ? await prepareSelection(selection) : selection;
            if (!ready) throw new Error('请重新选择有效来源');
            await Y.api.patchRecord(rec.id, {
              revision: rec.revision,
              evidence_ids: rec.evidence_ids.filter(id => !(rec.stale_evidence_ids || []).includes(id)),
              evidence: { asset_id: assetId, object_id: rec.object_id || '', locator_kind: ready.locator_kind,
                locator: ready.locator || {}, quote: ready.quote || '', extraction_method: ready.extraction_method || 'manual' },
              correction_reason: '工程师重新选择来源，替换失效依据；旧依据保留在修订历史中',
            });
            await refreshData(); onSaved?.(); toast('已更新来源依据，请重新核实记录');
          } finally { replaceBtn.disabled = false; }
          return;
        }
        const confBtn = event.target.closest('[data-v04-confirm]');
        if (confBtn) {
          const rec = state.records.find(r => r.id === confBtn.dataset.v04Confirm);
          if (rec) { await Y.api.patchRecord(rec.id, { revision: rec.revision, review_state: 'confirmed' }); await refreshData(); onSaved?.(); toast('已标记确认'); }
          return;
        }
        const histBtn = event.target.closest('[data-v04-history]');
        if (histBtn) {
          const box = histBtn.closest('.v04-rec-card').querySelector('.v04-rec-detail');
          const res = await Y.api.recordHistory(histBtn.dataset.v04History);
          box.innerHTML = (res.history || []).map(h => {
            let content = {};
            try { content = JSON.parse(h.snapshot.content_json || '{}'); } catch (_) { /* older history */ }
            return `<div><b>原记录 v${esc(h.previous_revision)}</b> · ${esc(h.created)} · ${esc(h.author)}<p>${esc(summarizeRecord({ content }))}</p><small>更正原因：${esc(h.reason || '未说明')}</small></div>`;
          }).join('') || '<p class="muted">暂无修订历史。</p>';
          box.hidden = false;
          return;
        }
        if (event.target.closest('[data-add-parameter]')) {
          const list = event.target.closest('form').querySelector('[data-parameter-list]');
          list.insertAdjacentHTML('beforeend', parameterRow({}));
          list.lastElementChild.querySelector('textarea').focus();
          return;
        }
        if (event.target.closest('[data-remove-parameter]')) {
          event.target.closest('[data-parameter]').remove();
          return;
        }
        const addParamBtn = event.target.closest('[data-v06-add-param]');
        if (addParamBtn) {
          state.extraParams = [...(state.extraParams || []), { name: '', value: '', unit: 'mm', condition: '' }];
          markDraft();
          render();
          return;
        }
        const delParamBtn = event.target.closest('[data-v06-del-param]');
        if (delParamBtn) {
          const idx = Number(delParamBtn.dataset.v06DelParam);
          state.extraParams = (state.extraParams || []).filter((_, i) => i !== idx);
          markDraft();
          render();
          return;
        }
        const editRecBtn = event.target.closest('[data-v06-edit-rec]');
        if (editRecBtn) {
          const rec = state.records.find(r => r.id === editRecBtn.dataset.v06EditRec);
          if (!rec) return;
          const box = editRecBtn.closest('.v04-rec-card').querySelector('.v04-rec-detail');
          const c = rec.content || {};
          const existingParams = parametersOf(c);
          box.innerHTML = `<form class="v06-full-edit-form" data-v06-full-edit="${esc(rec.id)}">
            ${rec.record_kind === 'property' ? `
              <label>材料（逗号分隔）<input name="materials" value="${esc((c.materials || []).join(', '))}"></label>
              <label>工艺（逗号分隔）<input name="processes" value="${esc((c.processes || []).join(', '))}"></label>
              <div class="v04-grid3">
                <label>色彩名称<input name="color_name" value="${esc(c.color_name || '')}"></label>
                <label>色号/色值<input name="color_code" value="${esc(c.color_code || '')}"></label>
                <label>表面质感<input name="finish_effect" value="${esc(c.finish_effect || '')}"></label>
              </div>
              <div data-parameter-list>${existingParams.map(parameterRow).join('')}</div>
              <button type="button" class="button small" data-add-parameter>＋ 添加参数</button>
              <label>备注说明<textarea name="note" rows="2">${esc(c.note || '')}</textarea></label>
            ` : rec.record_kind === 'manufacturing_constraint' ? `
              <div class="v04-grid2">
                <label>约束类别<input name="constraint_category" value="${esc(c.constraint_category || '')}"></label>
                <label>限制/公差指标<input name="limit_spec" value="${esc(c.limit_spec || '')}"></label>
              </div>
              <label>触发条件<input name="condition" value="${esc(c.condition || '')}"></label>
              <label>违背后果<input name="consequence" value="${esc(c.consequence || '')}"></label>
              <label>整改建议<input name="mitigation" value="${esc(c.mitigation || '')}"></label>
              <label>补充摘要<textarea name="summary" rows="2">${esc(c.summary || '')}</textarea></label>
            ` : rec.record_kind === 'engineering_verification' ? `
              <div class="v04-grid3">
                <label>阶段<input name="stage" value="${esc(c.stage || '')}"></label>
                <label>结论<input name="verdict" value="${esc(c.verdict || '')}"></label>
                <label>缺陷分类<input name="defect_type" value="${esc(c.defect_type || '')}"></label>
              </div>
              <div class="v04-grid2">
                <label>实测值<input name="measured_value" value="${esc(c.measured_value ?? '')}"></label>
                <label>标准值<input name="standard_value" value="${esc(c.standard_value ?? '')}"></label>
              </div>
              <label>整改措施<textarea name="action_plan" rows="2">${esc(c.action_plan || '')}</textarea></label>
              <label>摘要<input name="summary" value="${esc(c.summary || '')}"></label>
            ` : `
              ${c.semantics ? `<label>感性词（逗号分隔）<input name="semantics" value="${esc((c.semantics || []).join(', '))}"></label>` : ''}
              <label>核心内容<textarea name="main_text" rows="2">${esc(c.explanation || c.summary || c.note || '')}</textarea></label>
            `}
            <div class="v04-grid2">
              <label>确定度<select name="certainty">${['参考', '展示', '建议', '实测', '量产确认', '待核实', '未知'].map(x => `<option ${x === rec.certainty ? 'selected' : ''}>${x}</option>`).join('')}</select></label>
              <label>更正原因 <em>*</em><input name="reason" required placeholder="说明本次修改原因"></label>
            </div>
            <div class="v04-rec-actions"><button type="submit" class="button small primary">保存全部修改</button><button type="button" class="button small" data-v06-cancel-edit="1">取消</button></div>
          </form>`;
          box.hidden = false;
          return;
        }
        if (event.target.closest('[data-v06-cancel-edit]')) {
          const box = event.target.closest('.v04-rec-detail');
          if (box) { box.hidden = true; box.innerHTML = ''; }
          return;
        }
        const correctBtn = event.target.closest('[data-v04-correct]');
        if (correctBtn) {
          const rec = state.records.find(r => r.id === correctBtn.dataset.v04Correct);
          if (!rec) return;
          const key = ['summary', 'explanation', 'note'].find(k => rec.content?.[k]);
          const box = correctBtn.closest('.v04-rec-card').querySelector('.v04-rec-detail');
          box.innerHTML = `<form data-v04-correction="${esc(rec.id)}"><label>更正内容<textarea name="corrected" required>${esc(rec.content[key])}</textarea></label><label>更正原因<textarea name="reason" required></textarea></label><button class="button small primary" type="submit">保存更正</button></form>`;
          box.hidden = false;
          return;
        }
        const delRecBtn = event.target.closest('[data-v04-del-rec]');
        if (delRecBtn) {
          const rec = state.records.find(r => r.id === delRecBtn.dataset.v04DelRec);
          if (rec) { await Y.api.archiveRecord(rec.id, rec.revision); await refreshData(); onSaved?.(); toast('已归档记录'); }
        }
      } catch (err) { toast(err.message, true); }
    };

    const onInput = event => {
      if (disposed) return;
      if (event.target.dataset.epField !== undefined) {
        const idx = Number(event.target.dataset.epIdx);
        if (state.extraParams?.[idx]) state.extraParams[idx][event.target.dataset.epField] = event.target.value;
        markDraft();
        return;
      }
      if (event.target.closest('#v04RecordForm') && event.target.name) markDraft();
      if (event.target.id === 'v04ObjSearch') { state.objQuery = event.target.value; render(); }
      if (event.target.id === 'v04OptFilter') { state.optionFilter = event.target.value; render(); }
    };

    const onChange = async event => {
      if (disposed) return;
      if (event.target.dataset.epField !== undefined) {
        const idx = Number(event.target.dataset.epIdx);
        if (state.extraParams?.[idx]) state.extraParams[idx][event.target.dataset.epField] = event.target.value;
        markDraft();
        return;
      }
      if (event.target.closest('#v04RecordForm') && event.target.name) markDraft();
      if (event.target.id === 'v04RoleSelect' && state.context.asset?.id) {
        state.pendingRole = event.target.value === state.context.role ? '' : event.target.value;
        render();
      }
    };

    const onSubmit = async event => {
      if (disposed) return;
      if (event.target.matches('[data-v06-full-edit]')) {
        event.preventDefault();
        try {
          const rec = state.records.find(r => r.id === event.target.dataset.v06FullEdit);
          if (!rec) throw new Error('记录已变化，请刷新后重试');
          const fd = new FormData(event.target);
          const reason = String(fd.get('reason') || '').trim();
          if (!reason) throw new Error('请填写更正原因');
          const nextContent = { ...(rec.content || {}) };
          const splitCsv = v => String(v || '').split(/[,，、]/).map(s => s.trim()).filter(Boolean);
          if (rec.record_kind === 'property') {
            nextContent.materials = splitCsv(fd.get('materials'));
            nextContent.processes = splitCsv(fd.get('processes'));
            nextContent.color_name = String(fd.get('color_name') || '').trim();
            nextContent.color_code = String(fd.get('color_code') || '').trim();
            nextContent.finish_effect = String(fd.get('finish_effect') || '').trim();
            const parsedParams = readParameters(event.target, rec.content);
            nextContent.params = parsedParams;
            if (parsedParams[0]) {
              nextContent.param_name = parsedParams[0].name;
              nextContent.param_value = parsedParams[0].value;
              nextContent.param_unit = parsedParams[0].unit;
            } else {
              delete nextContent.param_name; delete nextContent.param_value; delete nextContent.param_unit;
            }
            nextContent.note = String(fd.get('note') || '').trim();
          } else if (rec.record_kind === 'manufacturing_constraint') {
            for (const k of ['constraint_category', 'limit_spec', 'condition', 'consequence', 'mitigation', 'summary']) {
              nextContent[k] = String(fd.get(k) || '').trim();
            }
          } else if (rec.record_kind === 'engineering_verification') {
            for (const k of ['stage', 'verdict', 'defect_type', 'measured_value', 'standard_value', 'action_plan', 'summary']) {
              nextContent[k] = String(fd.get(k) || '').trim();
            }
          } else {
            if (fd.has('semantics')) nextContent.semantics = splitCsv(fd.get('semantics'));
            const txt = String(fd.get('main_text') || '').trim();
            if ('explanation' in nextContent || ['design_intent', 'user_feedback', 'expert_judgement'].includes(rec.record_kind)) nextContent.explanation = txt;
            else nextContent.summary = txt;
          }
          await Y.api.patchRecord(rec.id, {
            revision: rec.revision,
            content: nextContent,
            certainty: String(fd.get('certainty') || rec.certainty || '参考'),
            correction_reason: reason,
          });
          await refreshData(); onSaved?.(); toast('已保存全字段修改，需重新核实');
        } catch (err) { toast(err.message, true); }
        return;
      }
      if (event.target.matches('[data-v04-correction]')) {
        event.preventDefault();
        try {
          const rec = state.records.find(r => r.id === event.target.dataset.v04Correction);
          if (!rec) throw new Error('记录已变化，请刷新后重试');
          const fd = new FormData(event.target);
          const key = ['summary', 'explanation', 'note'].find(k => rec.content?.[k]);
          const reason = String(fd.get('reason') || '').trim();
          const corrected = String(fd.get('corrected') || '').trim();
          if (!reason || !corrected) throw new Error('请填写更正内容和原因');
          await Y.api.patchRecord(rec.id, { revision: rec.revision, content: { ...rec.content, [key]: corrected }, correction_reason: reason });
          await refreshData(); onSaved?.(); toast('已保存更正，需重新核实');
        } catch (err) { toast(err.message, true); }
        return;
      }
      if (event.target.id !== 'v04RecordForm') return;
      event.preventDefault();
      if (state.saving) return;
      state.saving = true;
      const form = event.target;
      const submittedKey = form.dataset.draftKey;
      const submittedDraft = JSON.stringify(readDraft(submittedKey));
      const button = form.querySelector('button[type="submit"]');
      button.disabled = true;
      try {
        const fd = new FormData(form);
        const recordPid = pid();
        const objectId = state.context.activeObjectId || '';
        const recordKind = state.activeKind;
        const assetId = state.context.asset?.id;
        const selected = state.selection ? structuredClone(state.selection) : null;
        const content = {};
        if (state.activeKind === 'property') {
          if (state.selectedMaterials.length) content.materials = [...state.selectedMaterials];
          if (state.selectedProcesses.length) content.processes = [...state.selectedProcesses];
          if (fd.get('color_name')) content.color_name = String(fd.get('color_name')).trim();
          if (fd.get('color_code')) content.color_code = String(fd.get('color_code')).trim();
          if (fd.get('finish_effect')) content.finish_effect = String(fd.get('finish_effect')).trim();
          const allParams = [];
          if (fd.get('param_condition') && !fd.get('param_name') && !fd.get('param_value')) throw new Error('请为适用条件填写参数名称或数值');
          if (fd.get('param_name') || fd.get('param_value')) {
            const p0 = {
              name: String(fd.get('param_name') || '参数').trim(),
              value: String(fd.get('param_value') || '').trim(),
              unit: String(fd.get('param_unit') || '').trim(),
              condition: String(fd.get('param_condition') || '').trim(),
            };
            allParams.push(p0);
          }
          for (const ep of (state.extraParams || [])) {
            if (String(ep.name || '').trim() || String(ep.value ?? '').trim()) {
              allParams.push({
                name: String(ep.name || '参数').trim(),
                value: String(ep.value ?? '').trim(),
                unit: String(ep.unit || '').trim(),
                condition: String(ep.condition || '').trim(),
              });
            }
          }
          if (allParams.length) {
            content.params = allParams;
            content.param_name = allParams[0].name;
            content.param_value = allParams[0].value;
            content.param_unit = allParams[0].unit;
          }
          if (fd.get('note')) content.note = String(fd.get('note')).trim();
        } else if (state.activeKind === 'manufacturing_constraint') {
          content.constraint_category = String(fd.get('constraint_category') || '注塑').trim();
          content.limit_spec = String(fd.get('limit_spec') || '').trim();
          if (fd.get('condition')) content.condition = String(fd.get('condition')).trim();
          if (fd.get('consequence')) content.consequence = String(fd.get('consequence')).trim();
          if (fd.get('mitigation')) content.mitigation = String(fd.get('mitigation')).trim();
          if (fd.get('bom_impact')) content.bom_impact = String(fd.get('bom_impact')).trim();
          if (fd.get('summary')) content.summary = String(fd.get('summary')).trim();
        } else if (state.activeKind === 'engineering_verification') {
          content.stage = String(fd.get('stage') || '工程初审').trim();
          content.verdict = String(fd.get('verdict') || '待复测').trim();
          if (fd.get('defect_type')) content.defect_type = String(fd.get('defect_type')).trim();
          if (fd.get('measured_value')) content.measured_value = String(fd.get('measured_value')).trim();
          if (fd.get('standard_value')) content.standard_value = String(fd.get('standard_value')).trim();
          if (fd.get('action_plan')) content.action_plan = String(fd.get('action_plan')).trim();
          if (fd.get('summary')) content.summary = String(fd.get('summary')).trim();
        } else if (['design_intent', 'user_feedback', 'expert_judgement'].includes(state.activeKind)) {
          if (state.selectedSemantics.length) content.semantics = [...state.selectedSemantics];
          content.explanation = String(fd.get('explanation') || '').trim();
          if (fd.get('target_group')) content.target_group = String(fd.get('target_group')).trim();
          if (fd.get('polarity')) content.polarity = String(fd.get('polarity')).trim();
        } else {
          content.summary = String(fd.get('summary') || '').trim();
        }
        if (!Object.keys(content).length) throw new Error('请先填写专业记录内容');

        let evidence;
        const selectedReady = prepareSelection ? await prepareSelection(selected) : selected;
        if (selectedReady && assetId) {
          evidence = {
            asset_id: assetId,
            object_id: objectId,
            locator_kind: selectedReady.locator_kind,
            locator: selectedReady.locator || {},
            quote: selectedReady.quote || '',
            extraction_method: selectedReady.extraction_method || 'manual',
          };
        }

        await Y.api.createRecord(recordPid, {
          object_id: objectId,
          record_kind: recordKind,
          content,
          source_kind: String(fd.get('source_kind') || 'engineer'),
          applicability: fd.get('applicability_note') ? { note: String(fd.get('applicability_note')).trim() } : {},
          certainty: String(fd.get('certainty') || '参考'),
          review_state: String(fd.get('review_state') || 'unreviewed'),
          ...(evidence ? { evidence } : {}),
        });
        // Do not erase edits made while the submitted snapshot was in flight.
        const unchanged = JSON.stringify(readDraft(submittedKey)) === submittedDraft;
        if (unchanged) clearDraft(submittedKey);
        if (disposed) return;
        if (unchanged && formKey(state.activeKind) === submittedKey) {
          const currentForm = host.querySelector('#v04RecordForm');
          currentForm.dataset.dirty = '0';
          currentForm.reset();
          state.selectedMaterials = []; state.selectedProcesses = []; state.selectedSemantics = []; state.extraParams = [];
          render();
        }
        toast('已保存专业记录与来源定位');
        await refreshData();
        onSaved?.();
      } catch (err) { toast(err.message, true); }
      finally {
        state.saving = false;
        if (!disposed) { const saveBtn = host.querySelector('#v04RecordForm button[type="submit"]'); if (saveBtn) { saveBtn.disabled = false; saveBtn.textContent = '保存专业记录'; } }
      }
    };

    host.addEventListener('click', onClick);
    host.addEventListener('input', onInput);
    host.addEventListener('change', onChange);
    host.addEventListener('submit', onSubmit);
    refreshData().catch(() => {});

    return {
      refresh: refreshData,
      updateContext(nextCtx) {
        rememberDraft();
        const previousKey = host.querySelector('#v04RecordForm')?.dataset.contextKey;
        state.context = nextCtx;
        if (previousKey !== contextKey()) { const kind = readDraft(contextKey() + ':kind'); if (typeof kind === 'string') state.activeKind = kind; render(); }
        refreshData().catch(() => {});
      },
      updateSelection(nextSel) { state.selection = nextSel; render(); },
      dispose() {
        rememberDraft();
        disposed = true;
        host.removeEventListener('click', onClick);
        host.removeEventListener('input', onInput);
        host.removeEventListener('change', onChange);
        host.removeEventListener('submit', onSubmit);
      },
    };
  }

  function parametersOf(c) {
    if (c.params?.length) return c.params;
    if (!c.param_name && c.param_value == null) return [];
    return [{ name: c.param_name, value: c.param_value, unit: c.param_unit, condition: c.param_condition ?? c.condition }];
  }

  const parameterLabels = {name: '参数名', value: '原值或公式', unit: '单位', condition: '适用条件'};
  function parameterRow(p, i = -1) {
    return `<div class="v063-param" data-parameter="${i}">
      ${Object.entries(parameterLabels).map(([key, label]) => `<label>${label}<textarea rows="1" data-param-key="${key}">${esc(p[key])}</textarea></label>`).join('')}
      <button type="button" class="link-btn danger" data-remove-parameter>移除</button></div>`;
  }

  function readParameters(form, content) {
    const original = parametersOf(content);
    return [...form.querySelectorAll('[data-parameter]')].map(row => {
      const p = { ...original[Number(row.dataset.parameter)] };
      for (const input of row.querySelectorAll('[data-param-key]')) {
        const k = input.dataset.paramKey;
        // No-op edits keep numeric zero, missing fields and source-specific metadata.
        if (input.value !== String(p[k] ?? '').replace(/\r\n?/g, '\n')) p[k] = input.value;
      }
      if (!String(p.name ?? '').trim() && !String(p.value ?? '').trim()) throw new Error('请填写参数名或数值，或移除空行');
      return p;
    });
  }

  Y.records = { mountRecordEditor, KIND_LABELS, parametersOf, parameterRow, readParameters };
})();
