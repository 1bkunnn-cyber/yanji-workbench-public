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
              <summary>批量列映射 → 一键生成待确认候选（共 ${sheet.rows.length} 行）</summary>
              <form id="v06TableBatchForm" class="v06-batch-map-form">
                <div class="v04-grid3">
                  <label>目标记录类型<select name="record_kind"><option value="property">材料与工艺参数</option><option value="manufacturing_constraint">制造约束 / DFM</option><option value="engineering_verification">初审 / 样机验证</option><option value="requirement">输入要求与约束</option></select></label>
                  <label>部件/对象列<select name="object_name"><option value="">不映射</option>${sheet.headers.map((h, ci) => `<option value="${ci}">${esc(h)}</option>`).join('')}</select></label>
                  <label>材料列<select name="material"><option value="">不映射</option>${sheet.headers.map((h, ci) => `<option value="${ci}">${esc(h)}</option>`).join('')}</select></label>
                  <label>工艺列<select name="process"><option value="">不映射</option>${sheet.headers.map((h, ci) => `<option value="${ci}">${esc(h)}</option>`).join('')}</select></label>
                  <label>色号/色值列<select name="color_code"><option value="">不映射</option>${sheet.headers.map((h, ci) => `<option value="${ci}">${esc(h)}</option>`).join('')}</select></label>
                  <label>参数值/指标列<select name="param_value"><option value="">不映射</option>${sheet.headers.map((h, ci) => `<option value="${ci}">${esc(h)}</option>`).join('')}</select></label>
                  <label>参数名称列<select name="param_name"><option value="">不映射</option>${sheet.headers.map((h, ci) => `<option value="${ci}">${esc(h)}</option>`).join('')}</select></label>
                  <label>单位列<select name="param_unit"><option value="">不映射</option>${sheet.headers.map((h, ci) => `<option value="${ci}">${esc(h)}</option>`).join('')}</select></label>
                  <label>适用条件列<select name="condition"><option value="">不映射</option>${sheet.headers.map((h, ci) => `<option value="${ci}">${esc(h)}</option>`).join('')}</select></label>
                  <label>结论/状态列<select name="verdict"><option value="">不映射</option>${sheet.headers.map((h, ci) => `<option value="${ci}">${esc(h)}</option>`).join('')}</select></label>
                  <label>摘要/备注列<select name="summary"><option value="">不映射</option>${sheet.headers.map((h, ci) => `<option value="${ci}">${esc(h)}</option>`).join('')}</select></label>
                </div>
                <div id="v06MappingPreview" class="preamble-box" aria-live="polite">请选择来源列，核对映射和样例后再生成。</div>
                <div class="v04-form-foot"><small class="muted">生成后进入「3. 待确认与交付」批量审核，不覆盖人工记录。</small><button type="submit" class="button small primary">批量生成候选</button></div>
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

        const tHost = host.querySelector('#v04TabulatorHost');
        if (typeof window.Tabulator !== 'undefined' && tHost) {
          const tbl = new window.Tabulator(tHost, {
            data: rowData,
            index: '_rawIdx',
            selectableRows: 1,
            columns: cols,
            layout: 'fitDataStretch',
            height: '420px',
            placeholder: '该工作表暂无数据行',
          });
          tables.push(tbl);
          tableReady = new Promise(resolve => tbl.on('tableBuilt', resolve));
        }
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
        const preview = host.querySelector('#v06MappingPreview');
        const sheet = sheets[activeIdx];
        const fields = [...form.querySelectorAll('select[name]:not([name="record_kind"])')].filter(el => el.value !== '');
        preview.textContent = fields.length ? fields.map(el => {
          const col = Number(el.value);
          const value = sheet.rows.find(row => row[col] !== undefined && row[col] !== null && row[col] !== '')?.[col];
          return `${el.closest('label').childNodes[0].textContent} ← ${sheet.headers[col]}（样例：${value ?? '空'}）`;
        }).join('；') : '请选择来源列，核对映射和样例后再生成。';
      };
      const onSubmit = async e => {
        if (e.target.id !== 'v06TableBatchForm') return;
        e.preventDefault();
        try {
          const sheet = sheets[activeIdx];
          const sid = sheet?.sheet_id || `sheet-${activeIdx}`;
          const fd = new FormData(e.target);
          const column_map = {};
          for (const k of ['object_name', 'material', 'process', 'color_code', 'param_name', 'param_value', 'param_unit', 'condition', 'verdict', 'summary']) {
            const v = fd.get(k);
            if (v !== null && v !== '') column_map[k] = Number(v);
          }
          const res = await Y.api.tableBatchCandidates(ctx.asset.id, {
            sheet_id: sid,
            record_kind: String(fd.get('record_kind') || 'property'),
            column_map,
            auto_create_objects: true,
          });
          toast(`已批量生成 ${res.created_count} 条待确认候选（可在「3. 待确认与交付」批量审核）`);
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
