/* V0.4 Table tool: mounts Tabulator per sheet, supports per-sheet header calibration and raw row mapping. */
(function () {
  'use strict';
  const Y = window.YanjiSupply = window.YanjiSupply || {};
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  const tool = {
    key: 'table',
    canOpen(ctx) {
      return Boolean(ctx?.capabilities?.can_table_map && ctx?.detail?.table_data?.length);
    },
    async mount(host, ctx, { onSelect, signal }) {
      let disposed = false;
      let tables = [];
      let sheets = structuredClone(ctx.detail?.table_data || []);
      let activeIdx = 0;
      const mappings = new Map();
      const fieldsByKind = {
        property: {material:'材料',process:'工艺',color_name:'色彩名称',color_code:'色号/色值',finish_effect:'表面质感',param_name:'参数名称',param_value:'参数值',param_unit:'单位',condition:'适用条件'},
        manufacturing_constraint: {constraint_category:'约束类别',param_value:'限制/公差',param_unit:'单位',condition:'触发条件',consequence:'违背后果',mitigation:'整改建议',bom_impact:'成本影响'},
        engineering_verification: {stage:'阶段',verdict:'结论',defect_type:'缺陷分类',param_value:'实测值',param_unit:'单位',standard_value:'标准值',condition:'测试条件',action_plan:'整改措施'},
        requirement: {condition:'适用条件'},
      };
      const mappingKey = sheet => JSON.stringify([activeIdx, sheet.header_row, sheet.headers]);
      function mappingControls(sheet, form) {
        const saved = mappings.get(mappingKey(sheet)) || {};
        const kind = form.elements.record_kind.value;
        const labels = {object_name:'部件/对象', ...fieldsByKind[kind], summary:'摘要/备注'};
        form.querySelector('[data-map-columns]').innerHTML = Object.entries(labels).map(([key, label]) =>
          `<label>${label}列<select name="${key}"><option value="">不映射</option>${sheet.headers.map((h, i) =>
            `<option value="${i}" ${saved[key] === String(i) ? 'selected' : ''}>${esc(h)}</option>`).join('')}</select></label>`).join('');
      }
      let tableReady = Promise.resolve();

      const destroyTabulators = () => {
        for (const t of tables) { try { t.destroy(); } catch (_err) {} }
        tables = [];
      };

      function renderSheet() {
        if (disposed || signal?.aborted) return;
        destroyTabulators();
        const sheet = sheets[activeIdx];
        if (!sheet) { host.innerHTML = '<div class="preview-placeholder"><p>暂无表格数据</p></div>'; return; }
        const sheetId = sheet.sheet_id || `sheet-${activeIdx}`;
        const hRow = sheet.header_row || 0;
        const pre = sheet.preamble_rows || [];
        const rawIndices = sheet.raw_row_indices || [];

        host.innerHTML = `<div class="v04-table-shell">
          <div class="v04-sheet-tabs">${sheets.map((s, si) => `<button type="button" class="chip-btn ${si === activeIdx ? 'active' : ''}" data-v04-sheet-tab="${si}">${esc(s.name)} (${s.rows.length}行)</button>`).join('')}</div>
          <div class="sheet-card">
            <div class="sheet-head"><strong>${esc(sheet.name)}</strong><small>仅影响本工作表 · 当前原文件第 ${(rawIndices[hRow] ?? hRow) + 1} 行为表头 · 共 ${sheet.rows.length} 行数据</small></div>
            ${pre.length ? `<div class="preamble-box"><span>已跳过前导行：</span>${pre.map((r, ri) => `<button type="button" class="link-btn" data-v04-set-header="${ri}">设为表头(原第${(rawIndices[ri] ?? ri) + 1}行)</button> ${esc(r.filter(Boolean).join(' / '))}`).join('； ')}</div>` : ''}
            <div class="v04-row-header-bar"><span>校正表头行：</span><select id="v04HeaderRowSelect">${(sheet.raw_rows || []).slice(0, 20).map((r, idx) => `<option value="${idx}" ${idx === hRow ? 'selected' : ''}>原第 ${(rawIndices[idx] ?? idx) + 1} 行：${esc(r.filter(Boolean).slice(0, 4).join(' / ').slice(0, 40))}</option>`).join('')}</select><button type="button" class="button small" id="v04ApplyHeaderBtn">应用到此表</button></div>
            <details class="v06-batch-map">
              <summary>列映射 · 仅生成筛选结果（共 ${sheet.rows.length} 行）</summary>
              <form id="v06TableBatchForm" class="v06-batch-map-form">
                <div class="v04-grid3">
                  <label>目标记录类型<select name="record_kind"><option value="property">材料与工艺参数</option><option value="manufacturing_constraint">制造约束 / DFM</option><option value="engineering_verification">初审 / 样机验证</option><option value="requirement">输入要求与约束</option></select></label>
                </div>
                <div class="v04-grid3" data-map-columns></div>
                <strong id="v063Scope" role="status">正在核对行范围…</strong>
                <div id="v06MappingPreview" class="preamble-box" aria-live="polite">请选择来源列，核对映射和样例后再生成。</div>
                <div class="v04-form-foot"><small class="muted">按对象名复用或新建对象。相同映射可重复提交，自动跳过重复项。</small><button type="submit" class="button small primary">批量生成候选</button></div>
              </form>
            </details>
            <div id="v04TabulatorHost"></div>
          </div>
        </div>`;

        const rowData = sheet.rows.map((row, ri) => {
          const trimmedIdx = hRow + 1 + ri;
          const origIdx = rawIndices[trimmedIdx] ?? trimmedIdx;
          const item = { _origRow: origIdx + 1, _rawIdx: origIdx, _dataIdx: ri + 1, _rowArr: row };
          sheet.headers.forEach((h, ci) => { item[`c${ci}`] = row[ci] ?? ''; });
          return item;
        });

        const cols = [
          { title: '原行', field: '_origRow', width: 64, headerSort: true },
          ...sheet.headers.map((h, ci) => ({ title: esc(h), field: `c${ci}`, minWidth: 90, headerSort: true, headerFilter: 'input', formatter: 'plaintext', tooltip: (_e, cell) => {
            const text = document.createElement('span');
            text.textContent = sheet.cell_formulas?.[`${cell.getRow().getData()._rawIdx}:${ci}`] || String(cell.getValue() ?? '');
            return text;
          } })),
          {
            title: '操作', field: '_op', width: 110, headerSort: false,
            formatter: () => '<button type="button" class="button small">引用此行</button>',
            cellClick: (_ev, cell) => {
              const d = cell.getRow().getData();
              const line = sheet.headers.map((h, ci) => d[`c${ci}`] !== '' ? `${h}:${d[`c${ci}`]}` : '').filter(Boolean).join('；');
              onSelect?.({
                locator_kind: 'table_row',
                locator: { sheet_id: sheetId, sheet_name: sheet.name, raw_row_index: d._rawIdx, header_row_index: rawIndices[hRow] ?? hRow, columns: sheet.headers },
                quote: `${sheet.name} 原第${d._origRow}行：${line.slice(0, 300)}`,
                extraction_method: 'table_row_pick',
              });
              toast(`已选中 ${sheet.name} 原第 ${d._origRow} 行（可在右侧写入对象或记录）`);
            },
          },
        ];

        const form = host.querySelector('#v06TableBatchForm');
        form.elements.record_kind.value = mappings.get(mappingKey(sheet))?.record_kind || 'property';
        mappingControls(sheet, form);
        form.querySelector('button[type=submit]').disabled = true;
        const tHost = host.querySelector('#v04TabulatorHost');
        if (typeof window.Tabulator !== 'undefined' && tHost) {
          const tbl = new window.Tabulator(tHost, {
            data: rowData,
            index: '_rawIdx',
            headerFilterLiveFilterDelay: 0,
            selectableRows: 1,
            columns: cols,
            layout: 'fitDataStretch',
            height: '420px',
            placeholder: '该工作表暂无数据行',
          });
          tables.push(tbl);
          const refresh = () => {
            if (!disposed && tables[0] === tbl) updatePreview(form, tbl.getData('active'));
          };
          tbl.on('dataFiltered', () => queueMicrotask(refresh));
          tbl.on('dataSorted', () => queueMicrotask(refresh));
          tableReady = new Promise(resolve => tbl.on('tableBuilt', () => { refresh(); resolve(); }));
        } else {
          form.querySelector('#v063Scope').textContent = '表格组件未加载，无法核对行范围';
        }
      }

      function updatePreview(form, data) {
        const sheet = sheets[activeIdx];
        const fields = [...form.querySelectorAll('[data-map-columns] select')].filter(el => el.value !== '');
        const valid = data.length > 0 && data.length <= 500;
        form.querySelector('#v063Scope').textContent = `匹配 ${data.length} / ${sheet.rows.length} 行` +
          (data.length > 500 ? ' · 请筛选至 500 行以内' : data.length ? ' · 原行 ' + data.slice(0, 5).map(r => r._origRow).join('、') + (data.length > 5 ? '…' : '') : ' · 请调整筛选');
        const useful = fields.some(el => !['object_name','param_unit','condition'].includes(el.name));
        form.querySelector('button[type=submit]').disabled = !valid || !useful;
        form.querySelector('#v06MappingPreview').textContent = fields.map(el => {
          const col = Number(el.value);
          const value = data.map(r => r._rowArr[col]).find(v => v != null && v !== '');
          return `${el.closest('label').firstChild.textContent} ← ${sheet.headers[col]}（样例：${value ?? '空'}）`;
        }).join('；') || '请选择来源列，核对映射和样例后再生成。';
      }
      renderSheet();

      const onClick = async e => {
        const tabBtn = e.target.closest('[data-v04-sheet-tab]');
        if (tabBtn) { activeIdx = Number(tabBtn.dataset.v04SheetTab); renderSheet(); return; }
        const hdrBtn = e.target.closest('[data-v04-set-header]');
        if (hdrBtn) {
          const sheet = sheets[activeIdx];
          const sid = sheet?.sheet_id || `sheet-${activeIdx}`;
          const res = await api(`assets/${ctx.asset.id}/table-header`, { method: 'PATCH', body: { header_row: Number(hdrBtn.dataset.v04SetHeader), sheet_id: sid } });
          sheets = res.table_data;
          if (ctx.detail) ctx.detail.table_data = sheets;
          renderSheet(); toast(`已校正「${sheet.name}」表头行`); return;
        }
        if (e.target.id === 'v04ApplyHeaderBtn') {
          const sheet = sheets[activeIdx];
          const sid = sheet?.sheet_id || `sheet-${activeIdx}`;
          const hr = Number(host.querySelector('#v04HeaderRowSelect')?.value || 0);
          const res = await api(`assets/${ctx.asset.id}/table-header`, { method: 'PATCH', body: { header_row: hr, sheet_id: sid } });
          sheets = res.table_data;
          if (ctx.detail) ctx.detail.table_data = sheets;
          renderSheet(); toast(`已校正「${sheet.name}」表头行`);
        }
      };
      const onChange = e => {
        if (!e.target.closest('#v06TableBatchForm')) return;
        const form = host.querySelector('#v06TableBatchForm');
        const sheet = sheets[activeIdx];
        const key = mappingKey(sheet);
        mappings.set(key, {...mappings.get(key), ...Object.fromEntries(new FormData(form))});
        if (e.target.name === 'record_kind') mappingControls(sheet, form);
        if (tables[0]) updatePreview(form, tables[0].getData('active'));
      };
      const onSubmit = async e => {
        if (e.target.id !== 'v06TableBatchForm') return;
        e.preventDefault();
        try {
          const sheet = sheets[activeIdx];
          const sid = sheet?.sheet_id || `sheet-${activeIdx}`;
          const fd = new FormData(e.target);
          const table = tables[0];
          const row_indices = table.getData('active').map(r => r._dataIdx - 1);
          if (!row_indices.length) return toast('筛选范围为空', true);
          const column_map = Object.fromEntries([...fd].filter(([key, v]) => key !== 'record_kind' && v !== '').map(([key,v]) => [key, Number(v)]));
          const res = await Y.api.tableBatchCandidates(ctx.asset.id, {
            header_row: sheet.header_row || 0, row_indices,
            sheet_id: sid,
            record_kind: String(fd.get('record_kind') || 'property'),
            column_map,
            auto_create_objects: true,
          });
          toast(`已批量生成 ${res.created_count} 条待确认候选，跳过重复或空行 ${res.skipped_count || 0} 条`);
        } catch (err) { toast(err.message, true); }
      };
      host.addEventListener('click', onClick);
      host.addEventListener('change', onChange);
      host.addEventListener('submit', onSubmit);

      return {
        async locate(locator) {
          if (locator?.sheet_id) {
            const idx = sheets.findIndex(s => s.sheet_id === locator.sheet_id || s.name === locator.sheet_id);
            if (idx < 0) return toast('原工作表已不存在，请重新核对来源', true);
            if (idx >= 0 && idx !== activeIdx) { activeIdx = idx; renderSheet(); }
          }
          if (Number.isInteger(locator?.raw_row_index)) {
            await tableReady;
            if (disposed || signal?.aborted) return;
            const table = tables[0];
            const row = table?.getRow(locator.raw_row_index);
            if (!row) return toast('原工作表行已不存在，请重新核对来源', true);
            table.clearFilter(true);
            table.deselectRow(); table.selectRow(locator.raw_row_index);
            await table.scrollToRow(locator.raw_row_index, 'center', false);
          }
        },
        dispose() {
          disposed = true;
          host.removeEventListener('click', onClick);
          host.removeEventListener('change', onChange);
          host.removeEventListener('submit', onSubmit);
          destroyTabulators();
        },
      };
    },
  };

  Y.tools = Y.tools || {};
  Y.tools.table = tool;
})();
