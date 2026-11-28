/* V0.4 adaptive Record & Object Editor mounted by workbench. */
(function () {
  'use strict';
  const Y = window.YanjiSupply = window.YanjiSupply || {};
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  const KIND_LABELS = {
    property: '材料与工艺参数',
    design_intent: '设计意图与感性讲解',
    expert_judgement: '工程师专业判断',
    user_feedback: '已有用户反馈',
    requirement: '输入要求与约束',
    review_finding: '评审与待补事项',
    legacy: '旧版历史快照',
  };

  function mountRecordEditor(host, { context, selection, onSaved, onSelectObject, onRoleChange }) {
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
    };

    const pid = () => state.context.package_id;
    const activeObj = () => (state.context.objects || []).find(o => o.id === state.context.activeObjectId) || null;
    const resolvedProfile = () => Y.profiles.resolveProfile(state.context, activeObj());

    function renderRecordItems() {
      const obj = activeObj();
      const visibleRecords = obj ? state.records.filter(r => r.object_id === obj.id) : state.records;
      return visibleRecords.map(r => `<article class="v04-rec-card ${r.review_state === 'legacy' ? 'legacy' : ''}" data-rec-id="${esc(r.id)}">
        <div class="v04-rec-top"><b>${esc(KIND_LABELS[r.record_kind] || r.record_kind)}</b><span>${esc(r.certainty)} · ${esc(r.source_kind)} · v${r.revision}</span></div>
        <div class="v04-rec-body">${esc(summarizeRecord(r))}</div>
        <div class="v04-rec-foot"><small>依据 ${r.evidence_ids?.length || 0} 条${r.evidence_ids?.length ? '' : '（来源定位待补）'} · ${r.review_state === 'confirmed' ? '已核实' : r.review_state === 'legacy' ? '历史迁移(保留旧态)' : '待确认'}</small><div class="v04-rec-actions">${r.review_state !== 'confirmed' ? `<button type="button" class="link-btn" data-v04-confirm="${esc(r.id)}">标记确认</button>` : ''}<button type="button" class="link-btn" data-v04-history="${esc(r.id)}">修订历史</button>${r.content?.summary || r.content?.explanation || r.content?.note ? `<button type="button" class="link-btn" data-v04-correct="${esc(r.id)}">更正文案</button>` : ''}<button type="button" class="link-btn danger" data-v04-del-rec="${esc(r.id)}">归档</button></div></div>
        <div class="v04-rec-detail" hidden></div>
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
      const ctx = state.context;
      const profile = resolvedProfile();
      const obj = activeObj();
      const objs = (ctx.objects || []).filter(o => !state.objQuery || o.name.toLowerCase().includes(state.objQuery.toLowerCase()));
      const sel = state.selection;
      const caps = ctx.capabilities || {};
      const kinds = profile.allowed_record_kinds || ['property', 'design_intent', 'expert_judgement', 'user_feedback', 'requirement', 'review_finding'];
      if (!kinds.includes(state.activeKind)) state.activeKind = kinds[0] || 'property';

      const visibleRecords = obj
        ? state.records.filter(r => r.object_id === obj.id)
        : state.records;

      host.innerHTML = `<div class="v04-editor">
        <div class="v04-context-bar">
          <div><span class="v04-role-badge">${esc(profile.label)}</span><small class="muted">${profile.uses_fridge_preset ? ' · 冰箱场景' : ' · 中性自适应'}</small></div>
          <select id="v04RoleSelect" aria-label="资料用途">${Object.entries(ctx.role_labels || {}).map(([k, lbl]) => `<option value="${esc(k)}" ${k === (ctx.role || profile.profile_key) ? 'selected' : ''}>${esc(lbl)}</option>`).join('')}</select>
        </div>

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
          <form id="v04RecordForm" class="v04-rec-form">
            ${state.activeKind === 'property' ? `
              <input id="v04OptFilter" class="v04-mini-input" placeholder="搜索可用材料 / 工艺 / 选项…" value="${esc(state.optionFilter)}">
              ${renderOptionPicker('material', state.selectedMaterials, 'materials')}
              ${renderOptionPicker('process', state.selectedProcesses, 'processes')}
              <div class="v04-grid2">
                <label>参数名称<input name="param_name" list="v04ParamOpts" placeholder="如：壁厚"><datalist id="v04ParamOpts">${(Y.profiles.getField(ctx, 'param')?.options || []).map(x => `<option value="${esc(x)}">`).join('')}</datalist></label>
                <label>数值与单位<div class="v04-inline2"><input name="param_value" placeholder="如：1.4"><select name="param_unit">${(Y.profiles.getField(ctx, 'param')?.unit_options || ['mm', '℃', '无']).map(u => `<option>${esc(u)}</option>`).join('')}</select></div></label>
              </div>
              <label>说明备注<textarea name="note" rows="2" placeholder="记录适用部位或工艺条件"></textarea></label>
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
            <div class="v04-form-foot"><small class="muted">${obj ? `将写入对象「${esc(obj.name)}」` : '暂不绑定对象，后续可随时归属'}</small><button type="submit" class="button small primary">保存专业记录</button></div>
          </form>
        </section>

        <section class="v04-box">
          <div class="v04-box-head"><strong>3. 已存记录 (<span id="v04RecCount">${visibleRecords.length}</span>)</strong><small class="muted">${caps.can_play_media ? '音视频仅归档/基础播放' : ''}</small></div>
          <div class="v04-record-list">
            ${renderRecordItems()}
          </div>
        </section>
      </div>`;
    }

    function summarizeRecord(r) {
      const c = r.content || {};
      const parts = [];
      if (c.materials?.length) parts.push('材料:' + c.materials.join('/'));
      if (c.processes?.length) parts.push('工艺:' + c.processes.join('→'));
      if (c.param_name) parts.push(`${c.param_name}:${c.param_value || ''}${c.param_unit || ''}`);
      if (c.semantics?.length) parts.push('感性:' + c.semantics.join('、'));
      if (c.explanation) parts.push(c.explanation);
      if (c.summary) parts.push(c.summary);
      if (c.note) parts.push(c.note);
      if (!parts.length && c.fields) parts.push(Object.entries(c.fields).filter(([, v]) => v && (!Array.isArray(v) || v.length)).map(([k, v]) => `${k}:${v}`).join('；'));
      return parts.join(' | ').slice(0, 200) || '(无摘要文本)';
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
          toast(`已将「${val}」加入本资料包并选中`);
          render(); return;
        }
        const v04Btn = event.target.closest('[data-v04]');
        if (v04Btn) {
          const act = v04Btn.dataset.v04;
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
      if (event.target.id === 'v04ObjSearch') { state.objQuery = event.target.value; render(); }
      if (event.target.id === 'v04OptFilter') { state.optionFilter = event.target.value; render(); }
    };

    const onChange = async event => {
      if (disposed) return;
      if (event.target.id === 'v04RoleSelect' && state.context.asset?.id) {
        try {
          const res = await Y.api.patchAssetContext(state.context.asset.id, { revision: state.context.context_revision || 0, role: event.target.value });
          onRoleChange?.(res);
          toast('已切换此资料的任务工作台配置');
        } catch (err) { toast(err.message, true); }
      }
    };

    const onSubmit = async event => {
      if (disposed) return;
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
      try {
        const fd = new FormData(event.target);
        const content = {};
        if (state.activeKind === 'property') {
          if (state.selectedMaterials.length) content.materials = [...state.selectedMaterials];
          if (state.selectedProcesses.length) content.processes = [...state.selectedProcesses];
          if (fd.get('param_name')) {
            content.param_name = String(fd.get('param_name')).trim();
            content.param_value = String(fd.get('param_value') || '').trim();
            content.param_unit = String(fd.get('param_unit') || '').trim();
          }
          if (fd.get('note')) content.note = String(fd.get('note')).trim();
        } else if (['design_intent', 'user_feedback', 'expert_judgement'].includes(state.activeKind)) {
          if (state.selectedSemantics.length) content.semantics = [...state.selectedSemantics];
          content.explanation = String(fd.get('explanation') || '').trim();
          if (fd.get('target_group')) content.target_group = String(fd.get('target_group')).trim();
          if (fd.get('polarity')) content.polarity = String(fd.get('polarity')).trim();
        } else {
          content.summary = String(fd.get('summary') || '').trim();
        }

        const evidenceIds = [];
        if (state.selection && state.context.asset?.id) {
          const ev = await Y.api.createEvidence(pid(), {
            asset_id: state.context.asset.id,
            object_id: state.context.activeObjectId || '',
            locator_kind: state.selection.locator_kind,
            locator: state.selection.locator || {},
            quote: state.selection.quote || '',
            extraction_method: state.selection.extraction_method || 'manual',
          });
          evidenceIds.push(ev.evidence.id);
        }

        await Y.api.createRecord(pid(), {
          object_id: state.context.activeObjectId || '',
          record_kind: state.activeKind,
          content,
          source_kind: String(fd.get('source_kind') || 'engineer'),
          applicability: fd.get('applicability_note') ? { note: String(fd.get('applicability_note')).trim() } : {},
          certainty: String(fd.get('certainty') || '参考'),
          review_state: String(fd.get('review_state') || 'unreviewed'),
          evidence_ids: evidenceIds,
        });
        state.selectedMaterials = []; state.selectedProcesses = []; state.selectedSemantics = [];
        toast('已保存专业记录与来源定位');
        await refreshData();
        onSaved?.();
      } catch (err) { toast(err.message, true); }
    };

    host.addEventListener('click', onClick);
    host.addEventListener('input', onInput);
    host.addEventListener('change', onChange);
    host.addEventListener('submit', onSubmit);
    refreshData().catch(() => {});

    return {
      updateContext(nextCtx) { state.context = nextCtx; refreshData().catch(() => {}); },
      updateSelection(nextSel) { state.selection = nextSel; render(); },
      dispose() {
        disposed = true;
        host.removeEventListener('click', onClick);
        host.removeEventListener('input', onInput);
        host.removeEventListener('change', onChange);
        host.removeEventListener('submit', onSubmit);
      },
    };
  }

  Y.records = { mountRecordEditor, KIND_LABELS };
})();
