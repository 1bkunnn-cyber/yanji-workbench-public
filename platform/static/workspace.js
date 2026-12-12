/* V0.3.1 workspace: pdf.js continuous reader, text excerpting, pinned comparison, table header & row mapping, 4-layer object/process/params freedom, version lineage, and scoped export. */
'use strict';
const W = {
  group: 'stage', open: new Set(), closed: new Set(), selected: new Set(),
  selectedRegion: null, selectedObject: null, activeLabel: null, tagWidgets: [],
  split: null, ready: Promise.resolve(), busy: false, pendingPin: null, replyTo: null,
  paletteOpen: true, pdfRenderSeq: 0, excerptData: null
};
const STAGE_ORDER = ['设计输入', '项目立项', '项目企划', '概念草图', '方案效果图', '三维模型', '评审记录', '项目移交', '项目变更', '待归类'];
const SHAPES = { rect: '矩形', ellipse: '椭圆', polygon: '多边形', pen: '自由线' };
const TOOL_HINT = {
  select: '选择拖动框/椭圆或调整多边形顶点；双击边加点，右键顶点删点。',
  rect: '拖动画框 · R（选定标签可连续画框）',
  ellipse: '拖动绘制椭圆 · E',
  polygon: '单击落点，双击或Enter闭合；Escape取消 · P',
  pen: '按住拖动绘制自由线 · F',
  link: '依次点击两个区域建立有向关系连线 · L',
  pin: '点击画面或区域放下批注图钉 · C',
  move: '拖动平移画面 · H'
};

if (typeof pdfjsLib !== 'undefined') {
  pdfjsLib.GlobalWorkerOptions.workerSrc = '/static/vendor/pdfjs/pdf.worker.min.js';
}

const baseSetNav = setNav;
setNav = function(view) {
  baseSetNav(view);
  document.body.classList.toggle('working', view === 'package');
  if (view !== 'package') {
    document.body.classList.remove('focus-mode');
    W.split?.destroy();
    W.split = null;
    window.YanjiSupply?.workbench?.destroyTool?.();
    window.YanjiSupply?.workbench?.destroyEditor?.();
  }
};

const baseShowAsset = showAsset;
showAsset = async function(aid, force = false) {
  W.pendingPin = null;
  W.replyTo = null;
  W.selectedObject = null;
  W.excerptData = null;
  if (window.YanjiSupply?.workbench?.isActive?.()) {
    await window.YanjiSupply.workbench.mountAsset(aid);
    if (S.detail?.asset.id === aid) {
      $('#fileList .asset-row.active')?.scrollIntoView({ block: 'nearest' });
    }
    return;
  }
  await baseShowAsset(aid, force);
  if (S.detail?.asset.id === aid) {
    $('#fileList .asset-row.active')?.scrollIntoView({ block: 'nearest' });
  }
};

const baseRenderHelp = renderHelp;
renderHelp = function() {
  baseRenderHelp();
  const sub = $('.page-title p');
  if (sub) sub.textContent = 'V0.6.3 · 工程师供数与依据可追溯工作台';
  $('#main').innerHTML = `<div class="page-title"><div><span class="eyebrow">从混合资料到可回查专业数据</span><h1>使用与说明</h1><p>V0.6.3 · 中文本机供数工作台</p></div></div>
  <div class="content-columns">
    <section class="content-panel">
      <h2>日常供数顺序（工程师视角）</h2>
      <ol>
        <li><b>接收与初整</b>：建立资料包，支持单文件、文件夹（保留相对路径）以及 <b>ZIP 自动解包</b>。不完整资料允许先提交、后续补交同路径新版本。</li>
        <li><b>按格式使用对应工具</b>：文档支持连续阅读、页码跳转与划选原文摘录；表格支持<b>逐工作表独立校正表头</b>并按原始行位置关联对象；图像支持矩形/椭圆/多边形/自由线绑定同一对象；三维模型可搜全部对象/材质并拍视角截图补页。</li>
        <li><b>包级对象复用与专业/感性记录</b>：在任意图、文、表中新建“包级对象”，跨文件引用同一部件并附加<b>材料/工艺/参数/设计意图/专家判断/用户反馈/待补问题</b>，不必在每张图重填一遍。</li>
        <li><b>草稿与正式保存</b>：专业记录输入暂存在本机当前标签页，切换文件、对象或记录类型后可恢复，刷新也可保留；关闭标签页后不保证保留。点击“保存专业记录”才入库，有图像定位时一并保存几何。只圈画未建记录时请点击“保存几何”。资料用途更改需点击“应用用途”，也可取消。</li>
        <li><b>核对候选与导出交付</b>：在“待确认与交付”确认系统按行提取的候选、跟踪根问题线程，再通过“范围导出”预览1跳依据闭包并下载 <code>schema 0.4</code> 交付 ZIP。</li>
      </ol>
    </section>
    <section class="content-panel">
      <h2>当前能力与真实边界</h2>
      <p><b>原件保护</b>：原件只读校验 SHA-256，不会因转换、重新整理或跨版本迁移被静默覆盖。</p>
      <p><b>自适应模板</b>：默认提供内置规范与资料包内自定义选项（<code>＋ 新增</code> 留在当前包内不污染其他包）；通用资源与非冰箱对象不强套冰箱专用字段。</p>
      <p><b>提取与识别边界</b>：纯扫描件/无字符层 PDF 不捏造可选正文，只保留页图定位或标明 OCR 线索；音频仅支持归档与基础播放，不提供语音转写；专有 CAD/Blend 渲染材质名称不自动等同于量产材料结论。</p>
      <p><b>安全与快捷键</b>：本机回环运行（127.0.0.1），暂未启用多人账号权限。快捷键：V选择、R矩形、E椭圆、P多边形、F自由线、L连线、C留话、Ctrl+Z/Y 撤销重做、Ctrl+V 粘贴截图补页。</p>
    </section>
  </div>`;
};

function destroyTags() { W.tagWidgets.forEach(t => t.destroy()); W.tagWidgets = []; }
function vocabulary() { return S.tagDefinitions || []; }
function tplConfig() { return currentTemplate().config || {}; }
function tagColor(name) { return vocabulary().find(t => t.name === name)?.color || '#198679'; }
function coloredTag(name) { return `<span class="label-chip" style="--label-color:${tagColor(name)}">${esc(name)}</span>`; }

function tagInput(input, values, change, tracked = true) {
  input.value = JSON.stringify((values || []).map(value => ({ value })));
  const widget = new Tagify(input, {
    whitelist: vocabulary().map(t => t.name), maxTags: 60, delimiters: ',|，|;|；|\n',
    dropdown: { enabled: 0, maxItems: 30, closeOnSelect: false, highlightFirst: false, appendTarget: input.closest('dialog') || document.body },
    validate: data => data.value.length <= 60 || '标签最多60字',
    texts: { empty: '请输入标签', duplicate: '标签已存在', exceed: '最多60项', pattern: '标签格式无效', notAllowed: '不支持的标签' },
    placeholder: '选择或输入标签，回车添加'
  });
  widget.on('add remove edit:updated', () => { if (input.isConnected) change(widget.value.map(t => t.value)); });
  widget.DOM.input.addEventListener('input', () => {
    const typed = widget.DOM.input.textContent.trim();
    if (typed && widget.state.ddItemData?.value && !widget.state.ddItemData.value.toLowerCase().includes(typed.toLowerCase())) {
      widget.state.ddItemData = null;
    }
  });
  widget.DOM.input.addEventListener('keydown', event => {
    if (event.key !== 'Enter' || event.isComposing || widget.state.composing || widget.state.editing) return;
    event.preventDefault(); event.stopImmediatePropagation();
    const typed = widget.DOM.input.textContent.trim();
    const text = typed || widget.state.ddItemData?.value;
    if (text) widget.addTags([text], true);
    widget.state.ddItemData = null;
    widget.dropdown.hide();
  }, true);
  if (tracked) W.tagWidgets.push(widget);
  return widget;
}

filteredAssets = function() {
  return S.assets.filter(a =>
    (S.showAllVersions || a.is_current_version !== 0) &&
    (!S.query || [a.filename, a.relative_path, ...(a.tags || [])].join(' ').toLowerCase().includes(S.query.toLowerCase())) &&
    (!S.kind || a.kind === S.kind) &&
    (!S.recordFilter || (S.recordFilter === 'checked' ? a.checked : S.recordFilter === 'annotated' ? a.revision > 0 : a.revision === 0))
  );
};

function fileRow(a) {
  const verBadge = (a.version_number > 1 || a.is_current_version === 0) ? `<span class="ver-chip ${a.is_current_version === 0 ? 'old' : ''}">V${a.version_number || 1}${a.is_current_version === 0 ? '旧' : ''}</span>` : '';
  const draftBadge = hasDraft(a.id) ? `<span class="draft-chip">草稿</span>` : '';
  return `<div class="asset-row ${S.detail?.asset.id === a.id ? 'active' : ''}"><input type="checkbox" data-file-check="${a.id}" aria-label="选择${esc(a.filename)}" ${W.selected.has(a.id) ? 'checked' : ''}><button class="asset-open" data-open-asset="${a.id}" title="${esc(a.relative_path)}"><span class="asset-thumb">${a.thumbnail_url ? `<img src="${a.thumbnail_url}" alt="" loading="lazy">` : `<span>${esc(fileLabel(a))}</span>`}</span><span class="asset-description"><strong>${verBadge}${draftBadge}${esc(a.filename)}</strong><small>${esc(a.extension.slice(1).toUpperCase())} · ${humanSize(a.size)}${a.region_count ? ' · ' + a.region_count + '区' : ''}${a.object_count ? ' · ' + a.object_count + '对象' : ''}${a.comment_count ? ' · ' + a.comment_count + '言' : ''}</small><span class="asset-tags">${(a.tags || []).slice(0, 2).map(coloredTag).join('')}</span></span><span class="asset-status ${a.checked ? 'done' : ''}" title="${a.checked ? '已检查' : a.revision ? '已有记录' : '待整理'}">${a.checked ? '✓' : a.revision ? '●' : '○'}</span></button></div>`;
}

function groupBlock(key, label, assets, children = '') {
  const active = S.detail?.asset.id || filteredAssets()[0]?.id;
  const open = !!S.query || W.open.has(key) || (!W.closed.has(key) && assets.some(a => a.id === active));
  return `<details class="asset-group" data-group-key="${esc(key)}" ${open ? 'open' : ''}><summary><span class="folder-chevron">›</span><span class="folder-icon">▱</span><span>${esc(label)}</span><small>${assets.length}</small></summary><div class="group-contents">${children || assets.map(fileRow).join('')}</div></details>`;
}

function directoryTree(assets, prefix = '') {
  const roots = [], groups = new Map();
  for (const a of assets) {
    const rest = a.relative_path.slice(prefix.length), slash = rest.indexOf('/');
    if (slash < 0) roots.push(a);
    else {
      const name = rest.slice(0, slash);
      if (!groups.has(name)) groups.set(name, []);
      groups.get(name).push(a);
    }
  }
  return [...groups].sort(([a], [b]) => a.localeCompare(b, 'zh-CN', { numeric: true }))
    .map(([name, items]) => groupBlock('dir:' + prefix + name, name, items, directoryTree(items, prefix + name + '/'))).join('') +
    roots.map(fileRow).join('');
}

renderFileList = function() {
  const host = $('#fileList');
  if (!host) return;
  const assets = filteredAssets();
  let html = '';
  if (W.group === 'directory') html = directoryTree(assets);
  else {
    const groups = new Map();
    for (const a of assets) {
      const names = W.group === 'tag' ? (a.tags?.length ? a.tags : ['未打标签']) : [W.group === 'kind' ? a.kind : (a.display_stage || a.stage || '待归类')];
      for (const name of names) {
        if (!groups.has(name)) groups.set(name, []);
        groups.get(name).push(a);
      }
    }
    const names = [...groups.keys()].sort((a, b) => W.group === 'stage' ? (STAGE_ORDER.indexOf(a) < 0 ? 99 : STAGE_ORDER.indexOf(a)) - (STAGE_ORDER.indexOf(b) < 0 ? 99 : STAGE_ORDER.indexOf(b)) : a.localeCompare(b, 'zh-CN'));
    html = names.map(name => groupBlock(W.group + ':' + name, name, groups.get(name))).join('');
  }
  host.innerHTML = html || '<div class="workspace-empty">没有匹配资料<br><small>可清空搜索或切换筛选</small></div>';
  $('#visibleCount').textContent = assets.length;
  const batch = $('#batchCount');
  if (batch) batch.textContent = W.selected.size;
  const batchButton = $('[data-w-action="batch"]');
  if (batchButton) batchButton.disabled = !W.selected.size;
  const all = $('#selectVisible');
  if (all) { all.checked = assets.length > 0 && assets.every(a => W.selected.has(a.id)); all.indeterminate = assets.some(a => W.selected.has(a.id)) && !all.checked; }
};

updatePackageHeader = function() {
  if (S.view !== 'package') return;
  const p = S.package;
  const header = $('.package-header');
  if (!header) return;
  header.querySelector('h1').textContent = p.name;
  header.querySelector('.page-title p').textContent = [p.brand || '品牌待补', p.category || '品类待补', p.kind].join(' · ');
  header.querySelector('.package-summary').innerHTML = `<span><b>${p.file_count}</b> 个原件</span><span><b>${p.annotated_count}</b> 份文件级标注（不含专业记录）</span><span><b>${p.checked_count}</b> 份文件级标注已检查</span><span>${tag(p.status)}</span><a href="/api/packages/${p.id}/export?originals=1" download>导出资料包 ↗</a><button class="button small" data-w-action="export-dialog">范围导出 ▾</button>`;
};

renderPackage = function() {
  destroyTags(); W.split?.destroy(); W.split = null; W.selected.clear(); W.selectedRegion = null; W.open.clear(); W.closed.clear();
  const p = S.package;
  const tpl = currentTemplate();
  $('#main').innerHTML = `<div class="package-header"><div class="work-project"><a href="#library" class="back-link" data-nav="library">← 资料库</a><div class="work-project-title"><h1>${esc(p.name)}</h1><span class="version-badge">${window.YanjiSupply?.workbench?.isActive?.() ? '工作台 0.6.3' : '工作台 0.3.1'}</span><button class="version-badge template-pill" data-w-action="templates" title="点击查看已启用与预留品类">${esc(tpl.label)} · 多品类预留</button></div><div class="page-title"><p>${esc(p.brand || '品牌待补')} · ${esc(p.category || '品类待补')} · ${esc(p.kind)}</p><div class="actions"><button class="button small" data-w-action="render-office" title="将包内未转换的 .doc/.pptx 转为整页版式图">补齐文档整页</button><button class="button small" data-w-action="catalog">标签词库</button><button class="button small" data-action="package-info">资料包信息</button><button class="button small" data-w-action="upload-zip">上传ZIP解包</button><button class="button small" data-action="folder">上传文件夹</button><button class="button primary small" data-action="upload">＋ 上传资料</button></div></div></div><div class="package-summary"><span><b>${p.file_count}</b> 个原件</span><span><b>${p.annotated_count}</b> 份文件级标注（不含专业记录）</span><span><b>${p.checked_count}</b> 份文件级标注已检查</span><span>${tag(p.status)}</span><a href="/api/packages/${p.id}/export?originals=1" download>导出资料包 ↗</a><button class="button small" data-w-action="export-dialog">范围导出 ▾</button></div></div>
    <div class="workspace upgraded ${S.pinnedRef ? 'has-pinned' : ''}"><section class="file-pane" id="assetPane"><div class="pane-title">资料导航 <small id="visibleCount">${p.file_count}</small></div><div class="group-switch" role="group" aria-label="资料分组">${[['stage', '阶段'], ['directory', '目录'], ['kind', '类型'], ['tag', '标签']].map(([v, t]) => `<button data-group="${v}" class="${W.group === v ? 'active' : ''}">${t}</button>`).join('')}</div><div class="file-search"><input id="fileSearch" class="search-input" placeholder="搜索文件、目录或标签" aria-label="搜索文件"><div class="file-filters"><select id="kindFilter" aria-label="按文件类型筛选"><option value="">全部类型</option>${['图片', '文档', '表格', '模型', '文本', '音视频', '压缩包', '其他'].map(v => `<option>${v}</option>`).join('')}</select><select id="recordFilter" aria-label="按整理状态筛选"><option value="">全部状态</option><option value="annotated">已有记录</option><option value="checked">已检查</option><option value="empty">待整理</option></select></div></div><div class="batch-strip"><label><input type="checkbox" id="selectVisible">全选筛选</label><label><input type="checkbox" id="toggleHistoryVersions" ${S.showAllVersions ? 'checked' : ''}>含历史版</label><button data-w-action="batch" disabled>批量编辑 <b id="batchCount">0</b></button></div><div id="fileList" class="file-list"></div><div class="pane-footer">切文件自动存草稿 · 原件只读</div></section><section class="pinned-pane" id="pinnedPane" ${S.pinnedRef ? '' : 'hidden'}></section><section class="preview-pane" id="previewPane"><div class="workspace-empty">选择资料开始标注</div></section><aside class="annotation-pane" id="annotationPane"><div class="workspace-empty">对象、点选与感性留话</div></aside></div>`;
  renderFileList(); renderPinnedPane(); setupSplit();
  if (window.YanjiSupply?.workbench?.isActive?.()) {
    window.YanjiSupply.workbench.setupPackageShell();
    $('.pane-footer').textContent = '专业记录暂存本机标签页 · 几何需保存 · 原件只读';
  }
};

function setupSplit() {
  W.split?.destroy(); W.split = null;
  if (innerWidth < 1080 || S.view !== 'package' || !$('#assetPane') || S.focusMode) return;
  const cols = S.pinnedRef ? ['#assetPane', '#pinnedPane', '#previewPane', '#annotationPane'] : ['#assetPane', '#previewPane', '#annotationPane'];
  const sizes = S.pinnedRef ? [18, 24, 32, 26] : [22, 48, 30];
  const minSize = S.pinnedRef ? [180, 220, 260, 260] : [215, 300, 285];
  W.split = Split(cols, { sizes, minSize, gutterSize: 7, onDragEnd: () => { S.canvas?.fit(); S.viewer3d?.Resize(); } });
}
window.addEventListener('resize', () => {
  clearTimeout(W.resizeTimer);
  if (S.view !== 'package') return;
  W.resizeTimer = setTimeout(() => {
    if (S.view !== 'package') return;
    if (innerWidth < 1080 && W.split) { W.split.destroy(); W.split = null; }
    else if (innerWidth >= 1080 && !W.split && !S.focusMode) setupSplit();
    S.viewer3d?.Resize();
  }, 100);
});

function drawMetadata() {
  const t = W.activeLabel;
  return t ? { label: t.name, tags: [t.name], color: t.color } : { label: S.fields.part || '设计细节', tags: [], color: '#198679' };
}

function quickDrawParts() {
  const fromVocab = vocabulary().filter(t => t.group === '部件').map(t => ({ id: t.id, name: t.name, color: t.color }));
  const seen = new Set(fromVocab.map(x => x.name));
  const fromTpl = (tplConfig().parts || []).filter(n => !seen.has(n) && n !== '待确认').map(name => ({ id: 'tpl:' + name, name, color: '#198679' }));
  return [...fromVocab, ...fromTpl].slice(0, 9);
}

function renderPinnedPane() {
  const host = $('#pinnedPane');
  const ws = $('.workspace.upgraded');
  if (!host || !ws) return;
  if (!S.pinnedRef) {
    host.hidden = true;
    ws.classList.remove('has-pinned');
    return;
  }
  host.hidden = false;
  ws.classList.add('has-pinned');
  const ref = S.pinnedRef;
  const pg = ref.pages?.[ref.pageIndex || 0];
  host.innerHTML = `<div class="pinned-head"><div><span class="badge-kind">对照副窗</span><strong title="${esc(ref.asset.filename)}">${esc(ref.asset.filename)}</strong></div><div class="actions"><button class="button small" data-w-action="cite-pinned" title="引用到当前对象或区域的证据来源">📎 引用为证据</button><button class="icon-button" data-w-action="unpin-ref" title="关闭对照">×</button></div></div>
    ${ref.pages?.length > 1 ? `<div class="pinned-pager"><select id="pinnedPageSelect">${ref.pages.map((p, i) => `<option value="${i}" ${i === (ref.pageIndex || 0) ? 'selected' : ''}>${i + 1}. ${esc(p.label)}</option>`).join('')}</select></div>` : ''}
    <div class="pinned-body">${pg ? `<img src="${pg.url}" alt="${esc(pg.label)}" class="pinned-img">` : ref.tableData?.length ? `<div class="sheet-scroll"><table class="interactive-table"><thead><tr>${ref.tableData[0].headers.map(h => `<th>${esc(h)}</th>`).join('')}</tr></thead><tbody>${ref.tableData[0].rows.slice(0, 40).map(r => `<tr>${ref.tableData[0].headers.map((_, i) => `<td>${esc(r[i] || '')}</td>`).join('')}</tr>`).join('')}</tbody></table></div>` : `<pre class="text-preview">${esc(ref.text || '无文本预览')}</pre>`}</div>`;
}

function renderTablePreview() {
  if (!S.tableData.length) return `<div class="preview-placeholder"><div class="symbol">▤</div><p>暂无结构化表格数据</p></div>`;
  return `<div class="table-card-wrap">${S.tableData.map((sheet, si) => {
    const pre = sheet.preamble_rows || [];
    const hRow = sheet.header_row || 0;
    const sheetId = sheet.sheet_id || `sheet-${si}`;
    const rawIndices = sheet.raw_row_indices || [];
    return `<section class="sheet-card"><div class="sheet-head"><strong>${esc(sheet.name)}</strong><small>当前原第 ${(rawIndices[hRow] ?? hRow) + 1} 行为表头 · 共 ${sheet.rows.length} 行数据</small></div>
      ${pre.length ? `<div class="preamble-box"><span>已跳过上方 ${pre.length} 行说明：</span>${pre.map((r, ri) => `<button type="button" class="link-btn" data-table-sheet="${esc(sheetId)}" data-table-header="${ri}">设为表头(原第${(rawIndices[ri] ?? ri) + 1}行)</button> ${esc(r.filter(Boolean).join(' / '))}`).join('； ')}</div>` : ''}
      <div class="sheet-scroll"><table class="interactive-table"><thead><tr><th>原行/数据</th>${sheet.headers.map(h => `<th>${esc(h)}</th>`).join('')}<th>操作</th></tr></thead><tbody>${sheet.rows.slice(0, 120).map((row, ri) => {
        const trimmedIdx = hRow + 1 + ri;
        const origIdx = rawIndices[trimmedIdx] ?? trimmedIdx;
        return `<tr><td class="row-num" title="原文件第${origIdx + 1}行 · 数据第${ri + 1}行">原${origIdx + 1}<small>/数${ri + 1}</small></td>${sheet.headers.map((_, ci) => `<td>${esc(row[ci] || '')}</td>`).join('')}<td class="row-actions"><button class="button small" data-table-map="${si}:${ri}" title="按列映射生成独立对象与工艺参数">映射对象</button><button class="button small" data-table-apply="${si}:${ri}" title="摘录该行文字到补充说明">摘录原文</button><button class="button small" data-table-sheet="${esc(sheetId)}" data-table-header="${trimmedIdx}" title="仅把此工作表的这一行设为列头">设表头</button><button class="button small" data-table-comment="${si}:${ri}">留话</button></td></tr>`;
      }).join('')}</tbody></table></div></section>`;
  }).join('')}</div>`;
}

function renderDocReader() {
  const d = S.detail, a = d.asset;
  const pageCountOf = i => {
    const pid = d.pages[i]?.id;
    const rc = pid ? S.regions.filter(r => r.page_id === pid).length : 0;
    const cc = pid ? S.comments.filter(c => c.page_id === pid && !c.parent_id).length : 0;
    return `${rc ? rc + '区 ' : ''}${cc ? cc + '言' : ''}`.trim();
  };
  if (S.hasPdf && typeof pdfjsLib !== 'undefined') {
    return `<div class="doc-reader-toolbar"><span>连续阅览模式 · 可直接在版面上划选正文摘录</span>${d.pages.length ? `<small>共 ${d.pages.length} 页 · 点击单页右上角“✎ 圈画此页”可精细标框</small>` : ''}</div><div id="pdfStreamHost" class="doc-reader-stream"></div>`;
  }
  if (d.pages.length) {
    return `<div class="doc-reader-toolbar"><span>连续页图阅览（共 ${d.pages.length} 页）</span>${a.extension !== '.pdf' ? `<button class="button small" data-action="reprocess">重新转为整页版式</button>` : ''}</div>
      <div class="doc-reader-stream">${d.pages.map((p, i) => `<article class="doc-page-card"><div class="doc-page-head"><b>第 ${i + 1} 页 · ${esc(p.label)}</b><span>${esc(pageCountOf(i))}</span><button class="button small" data-annotate-page="${p.id}">✎ 圈画此页</button></div><img src="${p.url}" alt="${esc(p.label)}" loading="lazy"></article>`).join('')}${a.text ? `<details class="doc-text-drawer"><summary>查看提取文本流（支持划选摘录）</summary><pre class="text-preview readable">${esc(a.text)}</pre></details>` : ''}</div>`;
  }
  return `<div class="doc-reader-toolbar"><span>当前文档暂无版式页图</span><div class="actions"><button class="button primary small" data-action="reprocess">📄 转为整页版式预览</button><button class="button small" data-w-action="upload-snapshot">＋ 补充截图页</button></div></div>
    ${a.text ? `<div class="doc-reader-stream"><div class="doc-text-note">提示：以下为原始提取文本，可鼠标划选任意句子进行摘录或留话；点击上方“转为整页版式预览”可保留原Word/PPT排版。</div><pre class="text-preview readable">${esc(a.text)}</pre></div>` : `<div class="preview-placeholder"><div class="symbol">▤</div><p>${esc(a.processing_message || '可转为整页预览或粘贴截图')}</p></div>`}`;
}

async function mountPdfStream() {
  const host = $('#pdfStreamHost');
  if (!host || !S.hasPdf || !S.documentPdfUrl || typeof pdfjsLib === 'undefined') return;
  const seq = ++W.pdfRenderSeq;
  const d = S.detail;
  try {
    const pdf = await pdfjsLib.getDocument(S.documentPdfUrl).promise;
    if (seq !== W.pdfRenderSeq || !host.isConnected) return;
    host.innerHTML = '';
    const scale = Math.max(1.0, Math.min(1.6, (host.clientWidth - 48) / 680));
    for (let num = 1; num <= pdf.numPages; num++) {
      if (seq !== W.pdfRenderSeq || !host.isConnected) return;
      const pdfPage = await pdf.getPage(num);
      const viewport = pdfPage.getViewport({ scale });
      const card = document.createElement('article');
      card.className = 'doc-page-card';
      const mappedPage = d.pages[num - 1];
      const rc = mappedPage ? S.regions.filter(r => r.page_id === mappedPage.id).length : 0;
      const cc = mappedPage ? S.comments.filter(c => c.page_id === mappedPage.id && !c.parent_id).length : 0;
      const badge = `${rc ? rc + '区 ' : ''}${cc ? cc + '言' : ''}`.trim();
      card.innerHTML = `<div class="doc-page-head" data-doc-page-num="${num}"><b>第 ${num} / ${pdf.numPages} 页</b><span>${esc(badge)}</span>${mappedPage ? `<button class="button small" data-annotate-page="${mappedPage.id}">✎ 圈画此页</button>` : ''}</div><div class="pdf-page-box" style="width:${viewport.width}px;height:${viewport.height}px"><canvas></canvas><div class="textLayer"></div></div>`;
      host.appendChild(card);
      const canvas = card.querySelector('canvas');
      canvas.width = viewport.width;
      canvas.height = viewport.height;
      await pdfPage.render({ canvasContext: canvas.getContext('2d'), viewport }).promise;
      const textContent = await pdfPage.getTextContent();
      const textDiv = card.querySelector('.textLayer');
      textDiv.style.setProperty('--scale-factor', String(scale));
      pdfjsLib.renderTextLayer({ textContentSource: textContent, container: textDiv, viewport, textDivs: [] });
    }
  } catch (_err) {
    if (seq === W.pdfRenderSeq && host.isConnected) {
      host.innerHTML = d.pages.length
        ? d.pages.map((p, i) => `<article class="doc-page-card"><div class="doc-page-head"><b>第 ${i + 1} 页</b><button class="button small" data-annotate-page="${p.id}">✎ 圈画此页</button></div><img src="${p.url}"></article>`).join('')
        : `<div class="preview-placeholder"><p>PDF 渲染未完成，可切换“文字”模式查看或下载原件</p></div>`;
    }
  }
}

function renderModelPreview() {
  const m = S.modelMeta || {};
  const objs = (m.objects || []).slice(0, 100);
  const mats = (m.materials || []).slice(0, 80);
  return `<div class="model-preview-wrap">${m.web_3d ? `<div class="model-toolbar"><span>在线 3D 交互预览（${esc(m.format?.toUpperCase())}） · 左键旋转、滚轮缩放</span><button class="button primary small" data-w-action="snapshot-3d">📷 拍当前视角为可圈画页</button></div><div id="viewer3dHost" class="viewer3d-host"></div>` : `<div class="model-info-card"><h3>三维 / 工程文件（${esc((m.format || S.detail.asset.extension.slice(1)).toUpperCase())}）</h3><p class="muted">${esc(m.hint || '可直接粘贴本机三维软件截图补页并圈画讲解')}</p><div class="actions"><button class="button primary small" data-w-action="paste-btn">📋 粘贴剪贴板截图补页 (Ctrl+V)</button><button class="button small" data-w-action="upload-snapshot">🖼 选择截图图片补页</button></div></div>`}${(objs.length || mats.length) ? `<div class="model-meta-box">${objs.length ? `<div><b>解析出的部件对象 (共 ${m.mesh_object_count || objs.length} 个，点击建为当前对象)</b><div class="chip-grid">${objs.map(o => `<button class="chip-btn" data-model-obj="${esc(o)}">${esc(o)}</button>`).join('')}</div></div>` : ''}${mats.length ? `<div style="margin-top:10px"><b>解析出的材质 (${mats.length} 种，点击填入)</b><div class="chip-grid">${mats.map(mat => `<button class="chip-btn" data-set-field="material" data-chip-val="${esc(mat)}">${esc(mat)}</button>`).join('')}</div></div>` : ''}</div>` : ''}</div>`;
}

function mount3DViewer() {
  const host = $('#viewer3dHost');
  if (!host || !S.modelMeta?.web_3d || !S.modelMeta?.model_url) return;
  if (typeof OV === 'undefined') { host.innerHTML = '<div class="preview-placeholder"><p>三维组件未加载，请刷新或粘贴本机截图补页</p></div>'; return; }
  try {
    S.viewer3d = new OV.EmbeddedViewer(host, {
      backgroundColor: new OV.RGBAColor(243, 246, 244, 255),
      defaultColor: new OV.RGBColor(180, 195, 188),
      onModelLoadFailed: () => { if (host.isConnected) host.innerHTML = '<div class="preview-placeholder"><p>此模型未能直接渲染，请粘贴本机软件截图补页标注</p></div>'; }
    });
    S.viewer3d.LoadModelFromUrlList([S.modelMeta.model_url]);
  } catch (_err) {
    host.innerHTML = '<div class="preview-placeholder"><p>三维渲染初始化失败，请粘贴本机软件截图补页</p></div>';
  }
}

renderPreview = function() {
  destroyCanvas(); W.selectedRegion = null;
  const d = S.detail, a = d.asset, page = d.pages.find(p => p.id === S.pageId);
  const drawParts = quickDrawParts();
  const labelModeText = S.canvas?.labelMode === 'full' ? '全名' : S.canvas?.labelMode === 'hidden' ? '隐藏' : '精简';
  const verBar = S.versions.length > 1 ? `<div class="version-bar"><span>版本族：</span>${S.versions.map(v => `<button class="ver-tab ${v.id === a.id ? 'active' : ''}" data-open-asset="${v.id}">V${v.version_number}${v.is_current_version ? '(有效)' : ''}</button>`).join('')}${a.is_current_version === 0 ? `<button class="button small" data-w-action="set-active-ver">设为当前有效</button>` : ''}${S.versions.some(v => v.id !== a.id && v.revision > 0) ? `<button class="button small" data-w-action="migrate-ver" title="将上一版标注作为草稿迁移到此版">迁移上版标注</button>` : ''}</div>` : '';
  const ocrWarning = (a.kind === '文档' && a.text.includes('OCR')) ? ' · 含OCR识别文本（深色背景可能存在错字，请以原版面为准）' : '';

  $('#previewPane').innerHTML = `<div class="preview-heading"><div class="preview-title"><strong title="${esc(a.relative_path)}">${esc(a.filename)}</strong><small title="${esc(a.relative_path)}">${esc(a.relative_path)}</small></div><div class="preview-toggle">${a.kind === '文档' || S.hasPdf ? `<button class="${S.previewMode === 'read' ? 'active' : ''}" data-preview-mode="read">阅览</button>` : ''}${d.pages.length ? `<button class="${S.previewMode === 'image' ? 'active' : ''}" data-preview-mode="image">圈画(${d.pages.length})</button>` : ''}${S.tableData.length ? `<button class="${S.previewMode === 'table' ? 'active' : ''}" data-preview-mode="table">表格(${S.tableData.length})</button>` : ''}${S.modelMeta?.format ? `<button class="${S.previewMode === 'model' ? 'active' : ''}" data-preview-mode="model">3D</button>` : ''}<button class="${S.previewMode === 'text' ? 'active' : ''}" data-preview-mode="text">文本</button><button class="tool ${S.pinnedRef?.asset.id === a.id ? 'active' : ''}" data-w-action="pin-ref" title="把当前资料钉在旁侧做双窗对照">📌 对照</button><button class="tool" data-w-action="upload-snapshot" title="上传或粘贴(Ctrl+V)截图补页">＋补图</button><button class="tool ${S.focusMode ? 'active' : ''}" data-w-action="focus-mode" title="专注全屏模式">⛶</button><a class="tool" href="/api/assets/${a.id}/original" title="下载原件">↓</a></div></div>${verBar}
    ${S.previewMode === 'read' ? renderDocReader() : S.previewMode === 'image' && page ? `
    <div class="canvas-toolbar compact"><div class="draw-tools">${[['select', '↖', '选', 'V'], ['rect', '▢', '框', 'R'], ['ellipse', '◯', '圆', 'E'], ['polygon', '⬠', '多边', 'P'], ['pen', '∿', '画', 'F'], ['link', '☍', '连线', 'L'], ['pin', '⌖', '留话', 'C'], ['move', '✥', '移', 'H']].map(([v, i, t, k]) => `<button class="tool ${v === 'select' ? 'active' : ''}" data-tool="${v}" title="${t} (${k})"><span>${i}</span><small>${t}</small></button>`).join('')}<span class="tool-divider"></span><button class="tool" data-canvas="undo" title="撤销 Ctrl+Z">↶</button><button class="tool" data-canvas="redo" title="重做 Ctrl+Y">↷</button><button class="tool" data-canvas="duplicateSelected" title="复制 Ctrl+D">复制</button><button class="tool" data-canvas="removeSelected" title="删除 Delete">删</button><button class="tool" data-canvas="toggleAll" title="显隐区域">显隐</button><button class="tool" data-w-action="labels" title="切换标签显示：精简编号 / 全名 / 隐藏">标:${labelModeText}</button><button class="tool ${S.showResolvedPins ? 'active' : ''}" data-w-action="toggle-pins" title="显隐已解决留话">已解</button><button class="tool" data-zoom="out">−</button><button class="tool" data-zoom="in">＋</button><button class="tool" data-canvas="fit">适应</button><button class="tool" data-canvas="download">截图</button><button class="tool" data-w-action="toggle-palette" title="折叠或展开1-9快捷部件条">快捷</button></div></div>
    ${W.paletteOpen ? `<div class="label-palette"><span>1-9快选</span>${drawParts.map((t, idx) => `<button data-draw-label="${esc(t.id)}" data-draw-name="${esc(t.name)}" data-draw-color="${esc(t.color)}" style="--label-color:${t.color}" class="${W.activeLabel?.name === t.name ? 'active' : ''}"><b>${idx + 1}</b> ${esc(t.name)}</button>`).join('')}<button data-draw-label="none" class="${!W.activeLabel ? 'active' : ''}">按部件名</button></div>` : ''}<div id="canvasHost" class="canvas-host"></div><div class="canvas-hint" id="canvasHint">${TOOL_HINT.select}</div>` : S.previewMode === 'table' ? renderTablePreview() : S.previewMode === 'model' ? renderModelPreview() : a.text ? `<pre class="text-preview">${esc(a.text)}</pre>` : `<div class="preview-placeholder"><div class="symbol">▤</div><p>原件已接收<br>${esc(a.processing_message || '可点选字段、粘贴截图(Ctrl+V)或留话讲解')}</p><div class="actions"><button class="button" data-w-action="upload-snapshot">＋ 上传截图补页</button><button class="button" data-action="reprocess">重新整理</button></div></div>`}
    <div class="page-navigation"><button class="tool" data-w-action="previous" title="上一文件 Alt+↑">↑ 上一文件</button>${d.pages.length ? `<select id="pageSelect" class="page-select" aria-label="预览页">${d.pages.map((p, i) => `<option value="${p.id}" ${p.id === S.pageId ? 'selected' : ''}>${i + 1}. ${esc(p.label)}</option>`).join('')}</select>` : '<span>支持 Ctrl+V 粘贴截图补页</span>'}<button class="tool" data-w-action="next" title="下一文件 Alt+↓">下一文件 ↓</button></div><div class="preview-caption">${esc((page && S.previewMode === 'image' ? page.locator : a.relative_path) + ocrWarning)}<br>${esc(a.processing_message || a.processing_status)}</div><div id="excerptBar" class="excerpt-bar" hidden></div>`;

  if (S.previewMode === 'read' && S.hasPdf) mountPdfStream();
  else if (S.previewMode === 'image' && page) {
    const canvas = new AnnotationCanvas(
      $('#canvasHost'),
      regions => { S.regions = [...S.regions.filter(r => r.page_id !== page.id), ...regions]; markDirty(); renderRegions(); },
      drawMetadata,
      id => { W.selectedRegion = id; if (id) S.tab = 'regions'; renderForm(); },
      {
        onConnect: (fromId, toId) => {
          const rType = (tplConfig().relation_types || ['包含部件'])[0];
          S.relations.push({ id: crypto.randomUUID(), from_region_id: fromId, to_region_id: toId, relation_type: rType });
          S.canvas?.setRelations(S.relations); markDirty(); S.tab = 'regions'; renderForm();
          toast('已建立区域关系：' + rType);
        },
        onPinDrop: (nx, ny, regionId) => {
          W.pendingPin = { page_id: page.id, region_id: regionId || '', anchor_x: nx, anchor_y: ny };
          if (regionId) W.selectedRegion = regionId;
          S.tab = 'intent'; renderForm(); $('#commentInput')?.focus();
          toast('已定位图钉，请在右侧写下讲解或留话');
        },
        onPinClick: cid => { S.tab = 'intent'; renderForm(); $(`[data-comment-id="${cid}"]`)?.scrollIntoView({ behavior: 'smooth', block: 'nearest' }); }
      }
    );
    S.canvas = canvas;
    W.ready = canvas.load(page, S.regions.filter(r => r.page_id === page.id), S.relations, S.comments)
      .then(() => { canvas.showResolvedPins = S.showResolvedPins; canvas.render(); })
      .catch(() => toast('预览加载失败，原件与已保存记录保留', true));
  } else if (S.previewMode === 'model') {
    mount3DViewer();
  }
  if (S.tab === 'regions') renderForm();
};

function chipGroup(fieldKey, tplGroup, title, options, multi = false) {
  const current = String(S.fields[fieldKey] || '');
  const parts = multi ? current.split(/\s*\/\s*/).filter(Boolean) : [current];
  return `<div class="chip-section"><div class="chip-title"><span>${esc(title)}</span>${S.detail.suggestions[fieldKey] && !Object.hasOwn(S.detail.annotation.fields, fieldKey) ? '<span class="prefill-badge">预填</span>' : ''}</div><div class="chip-grid">${(options || []).map(opt => `<button type="button" class="chip-btn ${parts.includes(opt) ? 'active' : ''}" data-chip-field="${esc(fieldKey)}" data-chip-val="${esc(opt)}" data-chip-multi="${multi ? '1' : '0'}">${esc(opt)}</button>`).join('')}<button type="button" class="chip-btn chip-add" data-tpl-add="${esc(tplGroup)}" title="向当前模板新增常用词">＋</button></div></div>`;
}

function quickLabels() {
  return `<div class="quick-labels">${vocabulary().slice(0, 16).map(t => `<button type="button" data-quick-tag="${esc(t.name)}" style="--label-color:${t.color}">${esc(t.name)}</button>`).join('')}</div>`;
}

function renderParamsBlock(paramsList, scope, targetId = '') {
  const names = tplConfig().param_names || ['壁厚', '装配间隙', 'R角', '拔模斜度', 'DFM风险'];
  const list = paramsList || [];
  return `<div class="params-box"><div class="chip-title"><span>工艺参数 / 约束 (${list.length})</span></div>
    <div class="chip-grid" style="margin-bottom:6px">${names.slice(0, 8).map(n => `<button type="button" class="chip-btn" data-param-preset="${esc(scope)}" data-param-target="${esc(targetId)}" data-param-name="${esc(n)}">${esc(n)}</button>`).join('')}</div>
    ${list.map((pm, idx) => `<div class="param-row"><b>${esc(pm.name)}</b><span>${esc(pm.value || '待测')} ${esc(pm.unit || '')}</span>${pm.certainty ? `<small>${esc(pm.certainty)}</small>` : ''}<button type="button" data-param-del="${esc(scope)}:${esc(targetId)}:${idx}">×</button></div>`).join('')}
    <div class="param-add-row"><input id="pmName_${esc(scope)}" placeholder="参数名(如壁厚)" list="paramNameOpts"><input id="pmVal_${esc(scope)}" placeholder="值(如0.6)"><input id="pmUnit_${esc(scope)}" placeholder="单位(mm)"><select id="pmCert_${esc(scope)}"><option value="">确定度</option><option>展示设定</option><option>参考值</option><option>待核实</option><option>实测结果</option><option>量产确认</option></select><button type="button" class="button small" data-param-add="${esc(scope)}:${esc(targetId)}">＋</button></div>
    <datalist id="paramNameOpts">${names.map(n => `<option value="${esc(n)}">`).join('')}</datalist>
  </div>`;
}

function renderObjectsBox() {
  const cur = S.objects.find(o => o.id === W.selectedObject);
  const tpl = tplConfig();
  return `<section class="objects-box"><div class="chip-title"><span>对象自由记录 (${S.objects.length})</span><small class="muted">不限预设9项</small></div>
    <div class="obj-create-row"><input id="newObjInput" placeholder="输入任意部件或对象名（如内胆风道盖）" list="allObjNames"><button type="button" class="button small primary" data-w-action="create-object">＋ 新建对象</button></div>
    <datalist id="allObjNames">${(tpl.parts || []).map(p => `<option value="${esc(p)}">`).join('')}</datalist>
    ${S.objects.length ? `<div class="obj-chip-list">${S.objects.map(o => `<button type="button" class="chip-btn ${o.id === W.selectedObject ? 'active' : ''}" data-select-object="${esc(o.id)}">${esc(o.name)}${o.params?.length ? ` (${o.params.length}参)` : ''}</button>`).join('')}</div>` : ''}
    ${cur ? `<div class="obj-card"><div class="obj-card-head"><strong>${esc(cur.name)}</strong><select data-obj-parent="${esc(cur.id)}"><option value="">顶级对象</option>${S.objects.filter(x => x.id !== cur.id).map(x => `<option value="${esc(x.id)}" ${cur.parent_id === x.id ? 'selected' : ''}>属于：${esc(x.name)}</option>`).join('')}</select><button type="button" class="link-btn danger" data-obj-del="${esc(cur.id)}">删</button></div>
      <div class="chip-title"><span>材料组合</span></div><div class="chip-grid" style="margin-bottom:6px">${(tpl.materials || MATERIALS).map(m => `<button type="button" class="chip-btn ${(cur.materials || []).includes(m) ? 'active' : ''}" data-obj-multi="materials" data-chip-val="${esc(m)}">${esc(m)}</button>`).join('')}<button type="button" class="chip-btn chip-add" data-tpl-add="materials">＋</button></div>
      <div class="chip-title"><span>有序工序链</span></div><div class="chip-grid" style="margin-bottom:6px">${(tpl.processes || PROCESSES).map(p => `<button type="button" class="chip-btn ${(cur.processes || []).includes(p) ? 'active' : ''}" data-obj-multi="processes" data-chip-val="${esc(p)}">${esc(p)}</button>`).join('')}<button type="button" class="chip-btn chip-add" data-tpl-add="processes">＋</button></div>
      ${cur.processes?.length ? `<div class="seq-preview">工序顺序：${cur.processes.map((p, i) => `${i + 1}.${esc(p)}`).join(' → ')}</div>` : ''}
      <div class="chip-title"><span>对象确定度</span></div><div class="chip-grid" style="margin-bottom:6px">${(tpl.natures || ['参考资料', '展示设定', '待核实', '实测记录', '量产确认']).slice(0, 6).map(n => `<button type="button" class="chip-btn ${cur.certainty === n ? 'active' : ''}" data-obj-cert="${esc(n)}">${esc(n)}</button>`).join('')}</div>
      ${renderParamsBlock(cur.params, 'object', cur.id)}
      <div class="evidence-strip"><span>跨文件证据 (${(cur.evidence_refs || []).length})</span>${S.pinnedRef ? `<button type="button" class="button small" data-w-action="cite-to-obj">📎 引用已钉住页</button>` : ''}${(cur.evidence_refs || []).map((ev, ei) => `<span class="ev-pill">${esc(ev.asset_name || '')} ${esc(ev.locator || '')}<button type="button" data-ev-del="object:${esc(cur.id)}:${ei}">×</button></span>`).join('')}</div>
      <textarea data-obj-note="${esc(cur.id)}" rows="2" placeholder="对象工艺补充说明">${esc(cur.note || '')}</textarea>
    </div>` : ''}
  </section>`;
}

function regionEditor() {
  const r = S.regions.find(r => r.id === W.selectedRegion);
  const tpl = tplConfig();
  if (!r) return `<div class="region-empty">↖<strong>点选或圈画一个区域</strong><p>选中数字键 1–9 即可画框，也可在上方直接新建对象与工艺参数。</p></div>`;
  const f = r.fields || {};
  const ke = r.kansei_eval || {};
  const kTags = ke.tags || [];
  const matOpts = tpl.materials || MATERIALS;
  const procOpts = tpl.processes || PROCESSES;
  const rMats = r.materials || (f.material ? f.material.split(/\s*\/\s*/).filter(Boolean) : []);
  const rProcs = r.processes || (f.process ? f.process.split(/\s*\/\s*/).filter(Boolean) : []);
  return `<section class="region-editor"><div class="selected-region-title"><span class="object-color" style="background:${r.color || '#198679'}"></span><b>${SHAPES[r.type] || r.type}属性</b><small>第 ${S.detail.pages.findIndex(p => p.id === r.page_id) + 1} 页</small></div>
    <div class="region-actions" style="margin-top:0"><button class="button small" data-w-action="ocr-region">🔍 识字</button><button class="button small" data-w-action="pin-region">💬 留话</button>${S.pinnedRef ? `<button class="button small" data-w-action="cite-to-region">📎 引对照页</button>` : ''}</div>
    <div class="form-grid"><label>区域名称<input data-r-name value="${esc(r.label)}" maxlength="200"></label><label>关联对象<select data-r-object><option value="">未绑定对象</option>${S.objects.map(o => `<option value="${esc(o.id)}" ${r.object_id === o.id ? 'selected' : ''}>${esc(o.name)}</option>`).join('')}</select></label></div>
    <div class="kansei-card"><div class="chip-title"><span>局部感性评价与讲解</span></div>
      <div class="chip-grid">${['加分亮点', '一般', '扣分痛点'].map(pol => `<button type="button" class="chip-btn ${ke.polarity === pol ? 'active' : ''}" data-ke-polarity="${esc(pol)}">${esc(pol)}</button>`).join('')}</div>
      <div class="chip-grid" style="margin-top:5px">${(tpl.semantics || SEMANTICS).slice(0, 9).map(s => `<button type="button" class="chip-btn ${kTags.includes(s) ? 'active' : ''}" data-ke-tag="${esc(s)}">${esc(s)}</button>`).join('')}</div>
      <label style="margin-top:5px">为什么显高端 / 体验讲解<textarea data-ke-field="explanation" rows="2" placeholder="例如：竖向拉丝+暗色面板消除了拼缝割裂感">${esc(ke.explanation || '')}</textarea></label>
      <div class="chip-grid">${(tpl.perspectives || ['工程师自评', '方案设计意图', '评审或用户反馈', '原文描述']).map(p => `<button type="button" class="chip-btn ${ke.perspective === p ? 'active' : ''}" data-ke-perspective="${esc(p)}">${esc(p)}</button>`).join('')}</div>
    </div>
    <div class="chip-title"><span>材料多选（当前：${esc(rMats.join(' / ') || '未选')}）</span></div>
    <div class="chip-grid" style="margin-bottom:6px">${matOpts.map(v => `<button type="button" class="chip-btn ${rMats.includes(v) ? 'active' : ''}" data-r-multi="materials" data-chip-val="${esc(v)}">${esc(v)}</button>`).join('')}<button type="button" class="chip-btn chip-add" data-tpl-add="materials">＋</button></div>
    <div class="chip-title"><span>有序工序（当前：${esc(rProcs.join(' → ') || '未选')}）</span></div>
    <div class="chip-grid" style="margin-bottom:6px">${procOpts.map(v => `<button type="button" class="chip-btn ${rProcs.includes(v) ? 'active' : ''}" data-r-multi="processes" data-chip-val="${esc(v)}">${esc(v)}</button>`).join('')}<button type="button" class="chip-btn chip-add" data-tpl-add="processes">＋</button></div>
    <div class="chip-title"><span>区域确定度</span></div>
    <div class="chip-grid" style="margin-bottom:6px">${['展示设定', '方案建议', '待核实', '实测记录', '量产确认'].map(c => `<button type="button" class="chip-btn ${r.certainty === c ? 'active' : ''}" data-r-cert="${esc(c)}">${esc(c)}</button>`).join('')}</div>
    ${renderParamsBlock(r.params, 'region', r.id)}
    <details class="metadata-section" open><summary>标签与兼容细节字段</summary>
      <label>区域标签<input id="regionTagInput" aria-label="区域标签"></label>${quickLabels()}
      <div class="region-form-grid"><label>颜色<input type="color" data-r-color value="${r.color || '#198679'}"></label><label>材料文本<input data-r-field="material" value="${esc(f.material || '')}" list="regionMaterials"></label></div>
      <datalist id="regionMaterials">${matOpts.map(v => `<option value="${esc(v)}">`).join('')}</datalist>
      <label>工艺文本<input data-r-field="process" value="${esc(f.process || '')}" list="regionProcesses"></label>
      <datalist id="regionProcesses">${procOpts.map(v => `<option value="${esc(v)}">`).join('')}</datalist>
      <label>设计意图<textarea data-r-field="intent" rows="2">${esc(f.intent || '')}</textarea></label>
      <label>判断理由 / 支撑细节<textarea data-r-field="reason" rows="2">${esc(f.reason || '')}</textarea></label>
      <label>判断来源<input data-r-field="judgement_source" value="${esc(f.judgement_source || '')}" list="regionSources"></label>
      <datalist id="regionSources"><option>原始资料描述</option><option>本人补充/判断</option><option>他人评审意见</option><option>待确认</option></datalist>
    </details>
    <div class="region-actions"><button class="button small" data-r-operation="duplicateSelected">复制</button><button class="button small" data-region-hide="${r.id}">${r.hidden ? '显示' : '隐藏'}</button><button class="button small danger" data-r-operation="removeSelected">删除</button></div></section>`;
}

function renderRelationsBox() {
  const regions = S.regions;
  const types = tplConfig().relation_types || ['包含部件', '采用材料/工艺', '感性/讲解指向', '评审/修改指向'];
  const nameOf = id => regions.find(r => r.id === id)?.label || id.slice(0, 6);
  return `<div class="relations-box"><div class="object-list-title"><b>区域关系连线</b><small>${S.relations.length} 条</small></div>
    ${regions.length >= 2 ? `<div class="relation-builder"><select id="relFrom">${regions.map(r => `<option value="${esc(r.id)}">${esc(r.label || '未命名')}</option>`).join('')}</select><select id="relType">${types.map(t => `<option>${esc(t)}</option>`).join('')}</select><select id="relTo">${regions.map((r, i) => `<option value="${esc(r.id)}" ${i === 1 ? 'selected' : ''}>${esc(r.label || '未命名')}</option>`).join('')}</select><button type="button" class="button small" data-w-action="add-relation">连线</button></div>` : '<p class="muted">画满 2 个区域后可用“连线(L)”或在此建关系。</p>'}
    ${S.relations.map(rel => `<div class="object-row"><span class="rel-text"><b>${esc(nameOf(rel.from_region_id))}</b> <em>${esc(rel.relation_type)}</em> <b>${esc(nameOf(rel.to_region_id))}</b></span><button data-delete-relation="${esc(rel.id)}" title="删除关系">×</button></div>`).join('')}
  </div>`;
}

function renderCommentsPanel() {
  const roots = S.comments.filter(c => !c.parent_id);
  const replies = pid => S.comments.filter(c => c.parent_id === pid);
  const anchorText = W.pendingPin
    ? `锚点：当前页 (${Math.round(W.pendingPin.anchor_x * 100)}%, ${Math.round(W.pendingPin.anchor_y * 100)}%)${W.pendingPin.region_id ? ' · 已绑区域' : ''}`
    : W.selectedRegion
      ? `锚点：已选中区域「${S.regions.find(r => r.id === W.selectedRegion)?.label || ''}」`
      : S.pageId ? `锚点：当前预览页` : `锚点：整份文件`;
  return `<section class="comments-panel"><div class="object-list-title"><b>圈画留话与设计讲解</b><small>${roots.length} 条</small></div>
    <div class="comment-compose"><div class="comment-anchor-bar"><span>${esc(W.replyTo ? '正在回复留话' : anchorText)}</span>${W.pendingPin || W.replyTo ? '<button type="button" class="link-btn" data-w-action="clear-pin">取消锚点</button>' : ''}</div>
      <div class="chip-grid" style="margin-bottom:6px">${['设计讲解', '待补备忘', '疑问留话'].map((k, idx) => `<label class="radio-chip"><input type="radio" name="commentKind" value="${esc(k)}" ${idx === 0 ? 'checked' : ''}> ${esc(k)}</label>`).join('')}</div>
      <textarea id="commentInput" rows="2" placeholder="例如：卡萨帝这款门板用竖向拉丝配隐藏触摸，消除了割裂感…"></textarea>
      <div class="comment-compose-foot"><button type="button" class="button primary small" data-w-action="submit-comment">保存留话</button></div>
    </div>
    <div class="comment-list">${roots.map(c => `<article class="comment-item ${c.status === 'resolved' ? 'resolved' : ''} ${c.anchor_status === 'region_deleted' ? 'tombstone' : ''}" data-comment-id="${esc(c.id)}">
      <div class="comment-head"><span class="badge-kind">${esc(c.comment_kind)}</span><small>${esc(c.author)} · ${date(c.created)}</small><button type="button" data-comment-toggle="${esc(c.id)}">${c.status === 'resolved' ? '已解决 ✓' : '标为已解决'}</button></div>
      ${c.anchor_status === 'region_deleted' ? `<div class="tombstone-warn">⚠ 原区域「${esc(c.deleted_region_label || '已删除')}」已删除，已保留页面图钉坐标${W.selectedRegion ? ` <button type="button" class="link-btn" data-comment-rebind="${esc(c.id)}">改绑到当前选中区域</button>` : ''}</div>` : ''}
      <p class="comment-body" data-comment-locate="${esc(c.id)}">${esc(c.content)}</p>
      <div class="comment-foot"><button type="button" data-comment-reply="${esc(c.id)}">回复</button><button type="button" data-comment-delete="${esc(c.id)}">删除</button></div>
      ${replies(c.id).map(rep => `<div class="comment-reply"><small>${esc(rep.author)} 回复：</small>${esc(rep.content)}</div>`).join('')}
    </article>`).join('') || '<p class="muted">暂无留话。可用画布“留话(C)”图钉或在上方记录讲解。</p>'}</div>
  </section>`;
}

renderForm = function() {
  destroyTags();
  const d = S.detail;
  if (!d) return;
  S.fields.tags = S.fields.tags || [];
  const tpl = tplConfig();
  const isDocLike = d.asset.kind === '文档' || d.asset.kind === '表格';
  const hasLocalDraft = !!readDraft(d.asset.id, d.annotation.revision);
  $('#annotationPane').innerHTML = `<div class="form-tabs">${[['basic', '点选与档案'], ['regions', `对象与区域(${S.objects.length}/${S.regions.length})`], ['intent', `感性与留话(${S.comments.filter(c => !c.parent_id).length})`]].map(([v, t]) => `<button class="form-tab ${S.tab === v ? 'active' : ''}" data-tab="${v}">${t}</button>`).join('')}</div>
    <div class="form-body" id="formBody">
      ${hasLocalDraft ? `<div class="draft-banner"><span>当前显示本机暂存草稿（切文件不丢失）</span><button type="button" class="button small" data-w-action="discard-draft">丢弃草稿</button></div>` : ''}
      ${S.tab === 'basic' ? `
        <section class="tag-section"><div class="field-heading"><b>文件标签</b><button data-w-action="catalog">管理词库 ↗</button></div><input id="fileTagInput" aria-label="文件标签">${quickLabels()}</section>
        ${chipGroup('nature', 'natures', '资料确定度', tpl.natures || [])}
        ${chipGroup('part', 'parts', '关联部件', tpl.parts || [])}
        ${chipGroup('material', 'materials', '常用材料（可多选）', tpl.materials || [], true)}
        ${chipGroup('process', 'processes', '常用工艺（可多选）', tpl.processes || [], true)}
        ${isDocLike ? `<details class="adaptive-chips"><summary>展开图像视角 / 开关状态（文档类默认收起）</summary>${chipGroup('view', 'views', '视角点选', tpl.views || [])}${chipGroup('door_state', 'door_states', '开关状态', tpl.door_states || [])}</details>` : `${chipGroup('view', 'views', '视角点选', tpl.views || [])}${chipGroup('door_state', 'door_states', '开关状态', tpl.door_states || [])}`}
        ${renderParamsBlock(S.fields.params, 'file')}
        <details class="metadata-section" open><summary>文字补充与档案字段</summary>
          ${field('part', '部件 / 对象', tpl.parts || PARTS)}
          <div class="form-grid">${field('brand', '品牌', ['海尔', '卡萨帝', '统帅', 'CANDY', '待确认'])}${field('category', '品类', ['冰箱', '洗衣机', '空调', '通用资源'])}</div>
          ${field('stage', '归档阶段', STAGE_ORDER)}${field('version', '方案 / 版本')}
          ${field('material', '材料 / 牌号', tpl.materials || MATERIALS)}${field('process', '加工 / 表面处理', tpl.processes || PROCESSES)}${field('appearance', '外观 / 色彩效果')}
          ${field('description', '补充说明', [], true)}
        </details>
        <button class="button small" data-action="reuse">复用上一条空缺字段</button>
      ` : S.tab === 'intent' ? `
        <p class="small-note">整图设计意图可在此补充；局部细节推荐圈画部位后写感性评价或用“留话(C)”做讲解。</p>
        <label>整图意象词</label><div id="semanticTags" class="semantic-tags"></div>
        <div class="semantic-add"><input id="newSemantic" maxlength="60" placeholder="补充描述词"><button class="button small" data-action="add-semantic">添加</button></div>
        ${field('intent', '希望表达的设计意图', [], true)}${field('reason', '支撑这一描述的细节', [], true)}${field('judgement_source', '描述来源', tpl.perspectives || ['原始资料描述', '本人补充/判断', '他人评审意见', '待确认'])}
        ${renderCommentsPanel()}
      ` : `${renderObjectsBox()}${regionEditor()}${renderRelationsBox()}`}
      <div id="regionList" class="region-list"></div>
    </div>
    <div class="save-bar"><label class="checked-label"><input id="checked" type="checkbox" ${S.checked ? 'checked' : ''}> 已检查本文件技术信息与区域</label><button class="button primary" data-action="save">保存记录 <kbd>Ctrl S</kbd></button><div id="saveState" class="save-state ${S.dirty ? 'dirty' : ''}">${S.dirty ? '有未保存的修改（已暂存本机草稿）' : d.annotation.revision ? '已保存 · 修订 ' + d.annotation.revision : '尚未保存人工记录'}</div></div>`;
  if (S.tab === 'basic') {
    const aid = d.asset.id;
    W.fileTags = tagInput($('#fileTagInput'), S.fields.tags, values => { if (S.detail?.asset.id !== aid) return; S.fields.tags = values; markDirty(); });
  }
  if (S.tab === 'intent') renderSemantics();
  if (S.tab === 'regions' && W.selectedRegion) {
    const id = W.selectedRegion, r = S.regions.find(r => r.id === id);
    if (r && $('#regionTagInput')) W.regionTags = tagInput($('#regionTagInput'), r.tags || [], values => { if (S.canvas?.regions.some(r => r.id === id)) S.canvas.patchRegion(id, { tags: values }); });
  }
  renderRegions();
};

renderRegions = function() {
  const host = $('#regionList');
  if (!host) return;
  host.innerHTML = `<div class="object-list-title"><b>区域对象</b><small>${S.regions.length} 个</small></div>${S.regions.map((r, i) => `<div class="object-row ${r.id === W.selectedRegion ? 'selected' : ''} ${r.hidden ? 'is-hidden' : ''}"><button class="object-select" data-region-select="${r.id}" title="定位并编辑区域"><span class="object-color" style="background:${r.color || '#198679'}"></span><span><b>${esc(r.label || '区域 ' + (i + 1))}${r.kansei_eval?.polarity ? ' · ' + esc(r.kansei_eval.polarity) : ''}</b><small>${SHAPES[r.type] || r.type} · 第${S.detail.pages.findIndex(p => p.id === r.page_id) + 1}页${r.tags?.length ? ' · ' + r.tags.map(esc).join(' / ') : ''}</small></span></button><button data-region-hide="${r.id}" title="${r.hidden ? '显示' : '隐藏'}区域">${r.hidden ? '◌' : '◉'}</button><button data-region-delete="${r.id}" title="删除区域">×</button></div>`).join('') || '<p class="muted">尚无区域，可在画布上绘制。</p>'}`;
};

async function locateRegion(id) {
  const r = S.regions.find(r => r.id === id);
  if (!r) return;
  if (r.page_id !== S.pageId || S.previewMode !== 'image') { S.pageId = r.page_id; S.previewMode = 'image'; renderPreview(); await W.ready; }
  W.selectedRegion = id; S.canvas?.select(id);
}

async function nextAsset(direction) {
  const assets = filteredAssets(), index = assets.findIndex(a => a.id === S.detail?.asset.id), target = assets[index + direction];
  if (target) await showAsset(target.id);
  else toast(direction > 0 ? '已是筛选结果的最后一份' : '已是筛选结果的第一份');
}

function dialog(id, html) {
  let el = $('#' + id);
  if (!el) { el = document.createElement('dialog'); el.id = id; document.body.append(el); }
  el.innerHTML = html; el.showModal(); return el;
}

function templatesDialog() {
  dialog('templatesDialog', `<div class="dialog-title"><div><span class="eyebrow">多品类扩展架构</span><h2>品类点选模板</h2></div><button class="icon-button" data-close="templatesDialog" aria-label="关闭">×</button></div><p class="muted">当前首期完整启用“冰箱”点选模板（所有点选组均可点击 ＋ 原地新增常用词），其余家电品类已预留接口。</p><div class="catalog-items">${S.templates.map(t => `<div class="catalog-item"><span class="object-color" style="background:${t.enabled ? '#198679' : '#b7c4bc'}"></span><strong>${esc(t.label)}</strong><small>${t.enabled ? '已启用' : '接口预留'}</small></div>`).join('')}</div>`);
}

function catalogDialog() {
  const list = vocabulary();
  dialog('catalogDialog', `<div class="dialog-title"><div><span class="eyebrow">资料包共用 · 可自由扩展</span><h2>标签词库</h2></div><button class="icon-button" data-close="catalogDialog" aria-label="关闭">×</button></div><p class="muted">提供选项和颜色建议。移除词库项不会删除已标注的数据。</p><form id="catalogForm" class="catalog-form"><input name="name" aria-label="标签名称" placeholder="例如：一体化把手" required maxlength="60"><select name="group" aria-label="标签分组">${['部件', '材料', '工艺', '感性', '资料', '自定义'].map(v => `<option>${v}</option>`).join('')}</select><input name="color" aria-label="标签颜色" type="color" value="#198679"><button class="button primary" type="submit">添加 / 更新</button></form><div class="catalog-items">${list.map(t => `<div class="catalog-item"><span class="object-color" style="background:${t.color}"></span><strong>${esc(t.name)}</strong><small>${esc(t.group)}</small><button data-delete-definition="${t.id}" title="移除词库项">×</button></div>`).join('')}</div>`);
}

function batchDialog() {
  dialog('batchDialog', `<form id="batchForm"><div class="dialog-title"><div><span class="eyebrow">一次处理多份资料</span><h2>批量标签与分类 · ${W.selected.size} 份</h2></div><button class="icon-button" type="button" data-close="batchDialog">×</button></div><label>标签操作<select name="mode"><option value="add">添加标签</option><option value="remove">移除标签</option></select></label><label>选择或新建标签<input id="batchTagInput" aria-label="批量标签"></label><label>统一归档阶段<select name="stage"><option value="">保持原阶段</option>${STAGE_ORDER.map(v => `<option>${v}</option>`).join('')}</select></label><p class="muted">仅修改分组标签与阶段，保留其他字段与区域，且不重置既有技术“已检查”状态。</p><div class="dialog-footer"><button class="button" type="button" data-close="batchDialog">取消</button><button class="button primary" type="submit">应用到所选文件</button></div></form>`);
  W.batchTags?.destroy(); W.batchValues = []; W.batchTags = tagInput($('#batchTagInput'), [], values => W.batchValues = values, false);
}

async function exportDialog() {
  const pid = S.package.id;
  const visibleIds = filteredAssets().map(a => a.id);
  const checkedIds = [...W.selected];
  const fullPreview = await api(`packages/${pid}/export-preview`);
  const d = dialog('exportDialog', `<form id="exportForm"><div class="dialog-title"><div><span class="eyebrow">精准交付</span><h2>按范围导出资料包</h2></div><button type="button" class="icon-button" data-close="exportDialog">×</button></div>
    <label>导出范围<select name="scope" id="exportScope"><option value="all">整个资料包 (${fullPreview.total_files} 份)</option><option value="filtered" ${visibleIds.length < fullPreview.total_files ? 'selected' : ''}>当前筛选结果 (${visibleIds.length} 份)</option>${checkedIds.length ? `<option value="selected" selected>已勾选文件 (${checkedIds.length} 份)</option>` : ''}<option value="current">仅当前有效版本</option></select></label>
    <label class="checked-label"><input type="checkbox" name="originals" checked> 包含原件文件（不勾选仅导出清单与结构化记录）</label>
    <div id="exportSummaryBox" class="export-summary-box">已检查 ${fullPreview.checked_count} · 草稿 ${fullPreview.draft_count} · 未解决留话 ${fullPreview.open_comments} 条</div>
    <div class="dialog-footer"><button type="button" class="button" data-close="exportDialog">取消</button><button type="submit" class="button primary">立即下载 ZIP</button></div></form>`);
  const updateBox = async () => {
    const scope = $('#exportScope').value;
    const qs = new URLSearchParams();
    if (scope === 'filtered') qs.set('asset_ids', visibleIds.join(','));
    if (scope === 'selected') qs.set('asset_ids', checkedIds.join(','));
    if (scope === 'current') qs.set('current_only', '1');
    const pv = await api(`packages/${pid}/export-preview?` + qs.toString());
    $('#exportSummaryBox').textContent = `将导出 ${pv.selected_files} 份（已检查 ${pv.checked_count} · 草稿 ${pv.draft_count} · 未解决留话 ${pv.open_comments} 条）`;
  };
  $('#exportScope').addEventListener('change', () => updateBox().catch(() => {}));
  updateBox().catch(() => {});
  $('#exportForm').onsubmit = event => {
    event.preventDefault();
    const scope = $('#exportScope').value;
    const incOrig = event.target.originals.checked ? '1' : '0';
    const qs = new URLSearchParams({ originals: incOrig });
    if (scope === 'filtered') qs.set('asset_ids', visibleIds.join(','));
    if (scope === 'selected') qs.set('asset_ids', checkedIds.join(','));
    if (scope === 'current') qs.set('current_only', '1');
    d.close();
    triggerDownload(`/api/packages/${pid}/export?` + qs.toString());
  };
}

function rowMapDialog(si, ri) {
  const sheet = S.tableData[si], row = sheet?.rows[ri];
  if (!sheet || !row) return;
  const hRow = sheet.header_row || 0;
  const trimmedIdx = hRow + 1 + ri;
  const origIdx = sheet.raw_row_indices?.[trimmedIdx] ?? trimmedIdx;
  const cols = sheet.headers.map((h, i) => ({ i, h, v: row[i] || '' }));
  const guess = kw => (cols.find(c => kw.some(k => c.h.includes(k)))?.i ?? -1);
  const optHtml = (sel) => `<option value="-1">不映射</option>` + cols.map(c => `<option value="${c.i}" ${c.i === sel ? 'selected' : ''}>${esc(c.h)} (${esc(c.v.slice(0, 18))})</option>`).join('');
  const d = dialog('rowMapDialog', `<form id="rowMapForm"><div class="dialog-title"><div><span class="eyebrow">表格行转独立对象记录</span><h2>列映射确认 · 原第 ${origIdx + 1} 行 (数据第 ${ri + 1} 行)</h2></div><button type="button" class="icon-button" data-close="rowMapDialog">×</button></div>
    <div class="form-grid">
      <label>对象/部件名列<select name="objCol">${optHtml(guess(['部件', '对象', '名称']))}</select></label>
      <label>材料列<select name="matCol">${optHtml(guess(['材料', '材质']))}</select></label>
      <label>工艺列<select name="procCol">${optHtml(guess(['工艺', '工序', '处理']))}</select></label>
      <label>参数名列<select name="pmNameCol">${optHtml(guess(['参数', '指标']))}</select></label>
      <label>参数值列<select name="pmValCol">${optHtml(guess(['值', '数值', '厚度', '尺寸']))}</select></label>
      <label>单位列<select name="pmUnitCol">${optHtml(guess(['单位']))}</select></label>
      <label>确定度列<select name="certCol">${optHtml(guess(['确定', '状态', '性质']))}</select></label>
    </div>
    <div class="dialog-footer"><button type="button" class="button" data-close="rowMapDialog">取消</button><button type="submit" class="button primary">生成独立对象记录</button></div></form>`);
  $('#rowMapForm').onsubmit = event => {
    event.preventDefault();
    const f = new FormData(event.target);
    const valOf = key => { const idx = Number(f.get(key)); return idx >= 0 ? (row[idx] || '').trim() : ''; };
    const name = valOf('objCol') || `表格对象-${origIdx + 1}`;
    const mat = valOf('matCol'), proc = valOf('procCol'), cert = valOf('certCol');
    const pmName = valOf('pmNameCol'), pmVal = valOf('pmValCol'), pmUnit = valOf('pmUnitCol');
    const obj = {
      id: crypto.randomUUID(), name,
      materials: mat ? mat.split(/[\/、,，]/).map(s => s.trim()).filter(Boolean) : [],
      processes: proc ? proc.split(/[\/、,，＋+]/).map(s => s.trim()).filter(Boolean) : [],
      certainty: cert || '',
      source_row: `${sheet.name}#${origIdx}`,
      params: pmName ? [{ id: crypto.randomUUID(), name: pmName, value: pmVal, unit: pmUnit, certainty: cert || '' }] : [],
      evidence_refs: [{ id: crypto.randomUUID(), asset_id: S.detail.asset.id, asset_name: S.detail.asset.filename, row_index: origIdx, locator: `${sheet.sheet_id || sheet.name} 原第${origIdx + 1}行 (数据第${ri + 1}行)`, quote: row.filter(Boolean).join(' / ').slice(0, 300) }]
    };
    S.objects.push(obj); W.selectedObject = obj.id;
    markDirty(); d.close(); S.tab = 'regions'; renderForm();
    toast(`已为「${name}」生成独立对象记录`);
  };
}

async function uploadSnapshotPayload(body) {
  if (!S.detail) return;
  const aid = S.detail.asset.id;
  const res = await api(`assets/${aid}/pages/snapshot`, { method: 'POST', body });
  S.detail.pages = res.pages; S.pageId = res.page.id; S.previewMode = 'image';
  renderPreview();
  const local = S.assets.find(a => a.id === aid);
  if (local && !local.thumbnail_url) { local.thumbnail_url = res.page.url; renderFileList(); }
  toast('已添加新的可圈画预览页');
}

function patchKansei(patch) {
  if (!W.selectedRegion || !S.canvas) return;
  const r = S.regions.find(r => r.id === W.selectedRegion);
  if (!r) return;
  S.canvas.patchRegion(r.id, { kansei_eval: { ...(r.kansei_eval || {}), ...patch } });
}

document.addEventListener('toggle', event => {
  const el = event.target;
  if (el.matches?.('[data-group-key]')) { (el.open ? W.open : W.closed).add(el.dataset.groupKey); (el.open ? W.closed : W.open).delete(el.dataset.groupKey); }
}, true);

document.addEventListener('mouseup', event => {
  if (S.view !== 'package' || !['read', 'text'].includes(S.previewMode)) return;
  if (event.target?.closest?.('#excerptBar')) return;
  const sel = window.getSelection();
  const txt = sel?.toString().trim();
  const bar = $('#excerptBar');
  if (!bar) return;
  const anchorEl = sel?.anchorNode ? (sel.anchorNode.nodeType === 3 ? sel.anchorNode.parentElement : sel.anchorNode) : null;
  if (!txt || txt.length < 2 || !anchorEl?.closest?.('.doc-reader-stream,.text-preview')) {
    bar.hidden = true; return;
  }
  const pageEl = anchorEl.closest?.('.doc-page-card')?.querySelector('[data-doc-page-num]');
  const pageNum = pageEl ? Number(pageEl.dataset.docPageNum) : null;
  W.excerptData = { quote: txt.slice(0, 600), pageNum };
  bar.hidden = false;
  bar.innerHTML = `<span>已划选 ${txt.length} 字${pageNum ? ` (第${pageNum}页)` : ''}：</span><button type="button" class="button small" data-w-action="excerpt-desc">摘录到说明</button><button type="button" class="button small" data-w-action="excerpt-obj">建为对象/依据</button><button type="button" class="button small" data-w-action="excerpt-comment">发起留话</button>`;
});

document.addEventListener('click', async event => {
  try {
    const group = event.target.closest('[data-group]');
    if (group) { W.group = group.dataset.group; document.querySelectorAll('[data-group]').forEach(b => b.classList.toggle('active', b === group)); renderFileList(); return; }

    const annPage = event.target.closest('[data-annotate-page]');
    if (annPage) { S.pageId = annPage.dataset.annotatePage; S.previewMode = 'image'; renderPreview(); return; }

    const draw = event.target.closest('[data-draw-label]');
    if (draw) {
      if (draw.dataset.drawLabel === 'none') W.activeLabel = null;
      else {
        W.activeLabel = vocabulary().find(t => t.id === draw.dataset.drawLabel) || { id: draw.dataset.drawLabel, name: draw.dataset.drawName, color: draw.dataset.drawColor || '#198679' };
        if (S.canvas && !['rect', 'ellipse', 'polygon', 'pen'].includes(S.canvas.tool)) $('[data-tool="rect"]')?.click();
      }
      document.querySelectorAll('[data-draw-label]').forEach(b => b.classList.toggle('active', b === draw));
      return;
    }

    const tplAdd = event.target.closest('[data-tpl-add]');
    if (tplAdd) {
      const grp = tplAdd.dataset.tplAdd;
      const val = prompt('请输入要添加到常用点选组的新词（自动保存到当前模板）：')?.trim();
      if (!val) return;
      const res = await api(`templates/${encodeURIComponent(currentTemplate().category)}`, { method: 'PATCH', body: { action: 'add', group: grp, value: val } });
      const idx = S.templates.findIndex(t => t.category === res.template.category);
      if (idx >= 0) S.templates[idx] = res.template; else S.templates.push(res.template);
      renderPreview(); renderForm(); toast(`已将「${val}」加入点选模板`);
      return;
    }

    const chip = event.target.closest('[data-chip-field]');
    if (chip) {
      const k = chip.dataset.chipField, v = chip.dataset.chipVal, multi = chip.dataset.chipMulti === '1';
      if (multi) {
        const cur = String(S.fields[k] || '').split(/\s*\/\s*/).filter(Boolean);
        S.fields[k] = cur.includes(v) ? cur.filter(x => x !== v).join(' / ') : [...cur, v].join(' / ');
      } else { S.fields[k] = S.fields[k] === v ? '' : v; }
      markDirty(); renderForm(); return;
    }

    const setF = event.target.closest('[data-set-field]');
    if (setF) { S.fields[setF.dataset.setField] = setF.dataset.chipVal; markDirty(); renderForm(); toast(`已填入${setF.dataset.chipVal}`); return; }

    const modelObj = event.target.closest('[data-model-obj]');
    if (modelObj) {
      const name = modelObj.dataset.modelObj;
      let existing = S.objects.find(o => o.name === name);
      if (!existing) { existing = { id: crypto.randomUUID(), name, materials: [], processes: [], params: [] }; S.objects.push(existing); }
      W.selectedObject = existing.id; S.tab = 'regions'; markDirty(); renderForm(); toast(`已定位对象：${name}`); return;
    }

    const rMulti = event.target.closest('[data-r-multi]');
    if (rMulti && W.selectedRegion && S.canvas) {
      const r = S.regions.find(x => x.id === W.selectedRegion);
      if (r) {
        const key = rMulti.dataset.rMulti, val = rMulti.dataset.chipVal;
        const fieldKey = key === 'materials' ? 'material' : 'process';
        const cur = r[key] || (r.fields?.[fieldKey] ? r.fields[fieldKey].split(/\s*\/\s*/).filter(Boolean) : []);
        const next = cur.includes(val) ? cur.filter(x => x !== val) : [...cur, val];
        S.canvas.patchRegion(r.id, { [key]: next, fields: { ...(r.fields || {}), [fieldKey]: next.join(' / ') } });
        renderForm();
      }
      return;
    }

    const rCert = event.target.closest('[data-r-cert]');
    if (rCert && W.selectedRegion && S.canvas) {
      const r = S.regions.find(x => x.id === W.selectedRegion);
      if (r) { S.canvas.patchRegion(r.id, { certainty: r.certainty === rCert.dataset.rCert ? '' : rCert.dataset.rCert }); renderForm(); }
      return;
    }

    const selObj = event.target.closest('[data-select-object]');
    if (selObj) { W.selectedObject = W.selectedObject === selObj.dataset.selectObject ? null : selObj.dataset.selectObject; renderForm(); return; }
    const delObj = event.target.closest('[data-obj-del]');
    if (delObj) { S.objects = S.objects.filter(o => o.id !== delObj.dataset.objDel); if (W.selectedObject === delObj.dataset.objDel) W.selectedObject = null; markDirty(); renderForm(); return; }
    const objMulti = event.target.closest('[data-obj-multi]');
    if (objMulti && W.selectedObject) {
      const o = S.objects.find(x => x.id === W.selectedObject);
      if (o) {
        const k = objMulti.dataset.objMulti, v = objMulti.dataset.chipVal, arr = o[k] || [];
        o[k] = arr.includes(v) ? arr.filter(x => x !== v) : [...arr, v];
        markDirty(); renderForm();
      }
      return;
    }
    const objCert = event.target.closest('[data-obj-cert]');
    if (objCert && W.selectedObject) {
      const o = S.objects.find(x => x.id === W.selectedObject);
      if (o) { o.certainty = o.certainty === objCert.dataset.objCert ? '' : objCert.dataset.objCert; markDirty(); renderForm(); }
      return;
    }

    const pmPreset = event.target.closest('[data-param-preset]');
    if (pmPreset) { const box = $(`#pmName_${pmPreset.dataset.paramPreset}`); if (box) { box.value = pmPreset.dataset.paramName; $(`#pmVal_${pmPreset.dataset.paramPreset}`)?.focus(); } return; }
    const pmAdd = event.target.closest('[data-param-add]');
    if (pmAdd) {
      const [scope, targetId] = pmAdd.dataset.paramAdd.split(':');
      const name = $(`#pmName_${scope}`)?.value.trim(), value = $(`#pmVal_${scope}`)?.value.trim(), unit = $(`#pmUnit_${scope}`)?.value.trim(), certainty = $(`#pmCert_${scope}`)?.value || '';
      if (!name) return toast('请填写参数名称', true);
      const entry = { id: crypto.randomUUID(), name, value, unit, certainty };
      if (scope === 'file') { S.fields.params = [...(S.fields.params || []), entry]; markDirty(); }
      else if (scope === 'object') { const o = S.objects.find(x => x.id === targetId); if (o) { o.params = [...(o.params || []), entry]; markDirty(); } }
      else if (scope === 'region' && S.canvas) { const r = S.regions.find(x => x.id === targetId); if (r) S.canvas.patchRegion(r.id, { params: [...(r.params || []), entry] }); }
      renderForm(); return;
    }
    const pmDel = event.target.closest('[data-param-del]');
    if (pmDel) {
      const [scope, targetId, idxStr] = pmDel.dataset.paramDel.split(':');
      const idx = Number(idxStr);
      if (scope === 'file') { S.fields.params = (S.fields.params || []).filter((_, i) => i !== idx); markDirty(); }
      else if (scope === 'object') { const o = S.objects.find(x => x.id === targetId); if (o) { o.params = (o.params || []).filter((_, i) => i !== idx); markDirty(); } }
      else if (scope === 'region' && S.canvas) { const r = S.regions.find(x => x.id === targetId); if (r) S.canvas.patchRegion(r.id, { params: (r.params || []).filter((_, i) => i !== idx) }); }
      renderForm(); return;
    }

    const evDel = event.target.closest('[data-ev-del]');
    if (evDel) {
      const [scope, targetId, idxStr] = evDel.dataset.evDel.split(':');
      const o = S.objects.find(x => x.id === targetId);
      if (scope === 'object' && o) { o.evidence_refs = (o.evidence_refs || []).filter((_, i) => i !== Number(idxStr)); markDirty(); renderForm(); }
      return;
    }

    const kePol = event.target.closest('[data-ke-polarity]');
    if (kePol) { patchKansei({ polarity: (S.regions.find(r => r.id === W.selectedRegion)?.kansei_eval?.polarity === kePol.dataset.kePolarity) ? '' : kePol.dataset.kePolarity }); renderForm(); return; }
    const keTag = event.target.closest('[data-ke-tag]');
    if (keTag) { const cur = S.regions.find(r => r.id === W.selectedRegion)?.kansei_eval?.tags || []; const val = keTag.dataset.keTag; patchKansei({ tags: cur.includes(val) ? cur.filter(x => x !== val) : [...cur, val] }); renderForm(); return; }
    const kePers = event.target.closest('[data-ke-perspective]');
    if (kePers) { patchKansei({ perspective: (S.regions.find(r => r.id === W.selectedRegion)?.kansei_eval?.perspective === kePers.dataset.kePerspective) ? '' : kePers.dataset.kePerspective }); renderForm(); return; }

    const quick = event.target.closest('[data-quick-tag]');
    if (quick) { (S.tab === 'regions' ? W.regionTags : W.fileTags)?.addTags([quick.dataset.quickTag]); return; }
    const select = event.target.closest('[data-region-select]');
    if (select) return await locateRegion(select.dataset.regionSelect);
    const hide = event.target.closest('[data-region-hide]');
    if (hide) { await locateRegion(hide.dataset.regionHide); S.canvas?.toggleVisibility(hide.dataset.regionHide); renderForm(); return; }
    const remove = event.target.closest('[data-region-delete]');
    if (remove) { await locateRegion(remove.dataset.regionDelete); S.canvas?.removeRegion(remove.dataset.regionDelete); return; }
    const operation = event.target.closest('[data-r-operation]');
    if (operation) { S.canvas?.[operation.dataset.rOperation](); return; }
    const delRel = event.target.closest('[data-delete-relation]');
    if (delRel) { S.relations = S.relations.filter(x => x.id !== delRel.dataset.deleteRelation); S.canvas?.setRelations(S.relations); markDirty(); renderForm(); return; }

    const tHeader = event.target.closest('[data-table-header]');
    if (tHeader) {
      const sheetId = tHeader.dataset.tableSheet || '';
      const rowNum = Number(tHeader.dataset.tableHeader);
      const res = await api(`assets/${S.detail.asset.id}/table-header`, { method: 'PATCH', body: { header_row: rowNum, ...(sheetId ? { sheet_id: sheetId } : {}) } });
      S.tableData = res.table_data; renderPreview(); toast(`已校正该工作表第 ${rowNum + 1} 行为表头（其余工作表不变）`); return;
    }
    const tMap = event.target.closest('[data-table-map]');
    if (tMap) { const [si, ri] = tMap.dataset.tableMap.split(':').map(Number); rowMapDialog(si, ri); return; }
    const tApply = event.target.closest('[data-table-apply]');
    if (tApply) {
      const [si, ri] = tApply.dataset.tableApply.split(':').map(Number);
      const sheet = S.tableData[si], row = sheet?.rows[ri];
      if (row) {
        const line = sheet.headers.map((h, i) => row[i] ? `${h}:${row[i]}` : '').filter(Boolean).join('；');
        S.fields.description = S.fields.description ? S.fields.description + '\n' + line : line;
        markDirty(); renderForm(); toast('已摘录该行原文到补充说明');
      }
      return;
    }
    const tComment = event.target.closest('[data-table-comment]');
    if (tComment) {
      const [si, ri] = tComment.dataset.tableComment.split(':').map(Number);
      const sheet = S.tableData[si], row = sheet?.rows[ri];
      S.tab = 'intent'; renderForm();
      const box = $('#commentInput');
      if (box && row) { box.value = `[表格 ${sheet.name} 第${ri + 1}行] ` + row.filter(Boolean).join(' / ') + '：'; box.focus(); }
      return;
    }

    const cToggle = event.target.closest('[data-comment-toggle]');
    if (cToggle) {
      const target = S.comments.find(c => c.id === cToggle.dataset.commentToggle);
      await api(`comments/${cToggle.dataset.commentToggle}`, { method: 'PATCH', body: { status: target?.status === 'resolved' ? 'open' : 'resolved' } });
      S.comments = (await api(`assets/${S.detail.asset.id}/comments`)).comments;
      S.canvas?.setComments(S.comments, S.showResolvedPins); renderForm(); return;
    }
    const cRebind = event.target.closest('[data-comment-rebind]');
    if (cRebind && W.selectedRegion) {
      await api(`comments/${cRebind.dataset.commentRebind}`, { method: 'PATCH', body: { region_id: W.selectedRegion, page_id: S.pageId || '' } });
      S.comments = (await api(`assets/${S.detail.asset.id}/comments`)).comments;
      S.canvas?.setComments(S.comments, S.showResolvedPins); renderForm(); toast('已改绑到当前选中区域'); return;
    }
    const cReply = event.target.closest('[data-comment-reply]');
    if (cReply) { W.replyTo = cReply.dataset.commentReply; renderForm(); $('#commentInput')?.focus(); return; }
    const cDel = event.target.closest('[data-comment-delete]');
    if (cDel) {
      await api(`comments/${cDel.dataset.commentDelete}`, { method: 'DELETE' });
      S.comments = (await api(`assets/${S.detail.asset.id}/comments`)).comments;
      S.canvas?.setComments(S.comments, S.showResolvedPins); renderForm(); return;
    }
    const cLoc = event.target.closest('[data-comment-locate]');
    if (cLoc) {
      const c = S.comments.find(x => x.id === cLoc.dataset.commentLocate);
      if (c?.region_id) await locateRegion(c.region_id);
      else if (c?.page_id && c.page_id !== S.pageId) { S.pageId = c.page_id; S.previewMode = 'image'; renderPreview(); }
      return;
    }

    const action = event.target.closest('[data-w-action]');
    if (action) {
      const name = action.dataset.wAction;
      if (name === 'catalog') catalogDialog();
      if (name === 'templates') templatesDialog();
      if (name === 'batch') batchDialog();
      if (name === 'export-dialog') {
        if (window.YanjiSupply?.workbench?.isActive?.()) await window.YanjiSupply.workbench.openExportDialog();
        else await exportDialog();
      }
      if (name === 'previous') await nextAsset(-1);
      if (name === 'next') await nextAsset(1);
      if (name === 'upload-zip') { $('#zipInput').click(); }
      if (name === 'upload-snapshot') $('#snapshotFileInput').click();
      if (name === 'paste-btn') toast('请直接按 Ctrl+V 粘贴剪贴板截图，或点“选择截图图片补页”');
      if (name === 'render-office') {
        const res = await api(`packages/${S.package.id}/render-office`, { method: 'POST', body: {} });
        toast(res.count ? `已将 ${res.count} 份文档加入整页转换队列，请稍候刷新查看` : '当前文档均已有整页预览');
      }
      if (name === 'pin-ref' && S.detail) {
        const idx = Math.max(0, S.detail.pages.findIndex(p => p.id === S.pageId));
        S.pinnedRef = { asset: S.detail.asset, pages: S.detail.pages, pageIndex: idx, tableData: S.tableData, text: S.detail.asset.text };
        renderPinnedPane(); setupSplit(); renderPreview(); toast('已钉住当前资料，可切换其他图对照');
      }
      if (name === 'unpin-ref') { S.pinnedRef = null; renderPinnedPane(); setupSplit(); renderPreview(); }
      if ((name === 'cite-pinned' || name === 'cite-to-obj' || name === 'cite-to-region') && S.pinnedRef) {
        const ref = S.pinnedRef, pg = ref.pages?.[ref.pageIndex || 0];
        const ev = { id: crypto.randomUUID(), asset_id: ref.asset.id, asset_name: ref.asset.filename, page_id: pg?.id || '', locator: pg ? pg.locator : ref.asset.relative_path };
        if (W.selectedObject && (name === 'cite-to-obj' || !W.selectedRegion)) {
          const o = S.objects.find(x => x.id === W.selectedObject);
          if (o) { o.evidence_refs = [...(o.evidence_refs || []), ev]; markDirty(); renderForm(); toast('已引用为对象证据'); }
        } else if (W.selectedRegion && S.canvas) {
          const r = S.regions.find(x => x.id === W.selectedRegion);
          if (r) { S.canvas.patchRegion(r.id, { evidence_refs: [...(r.evidence_refs || []), ev] }); renderForm(); toast('已引用为区域证据'); }
        } else {
          S.fields.evidence_refs = [...(S.fields.evidence_refs || []), ev];
          S.fields.description = (S.fields.description ? S.fields.description + '\n' : '') + `[依据] ${ev.asset_name} ${ev.locator}`;
          markDirty(); renderForm(); toast('已引用对照资料到文件依据');
        }
      }
      if (name === 'focus-mode') { S.focusMode = !S.focusMode; document.body.classList.toggle('focus-mode', S.focusMode); if (S.focusMode) { W.split?.destroy(); W.split = null; } else setupSplit(); S.canvas?.fit(); S.viewer3d?.Resize(); renderPreview(); }
      if (name === 'toggle-palette') { W.paletteOpen = !W.paletteOpen; renderPreview(); }
      if (name === 'labels' && S.canvas) { const m = S.canvas.cycleLabelMode(); action.textContent = '标:' + (m === 'full' ? '全名' : m === 'hidden' ? '隐藏' : '精简'); }
      if (name === 'toggle-pins') { S.showResolvedPins = !S.showResolvedPins; S.canvas?.setComments(S.comments, S.showResolvedPins); action.classList.toggle('active', S.showResolvedPins); }
      if (name === 'snapshot-3d') {
        if (!S.viewer3d) return toast('三维视图尚未加载完成', true);
        await uploadSnapshotPayload({ image_data_url: S.viewer3d.GetViewer().GetImageAsDataUrl(1400, 900, false), label: '3D视角截图', source_origin: '3d_snapshot' });
      }
      if (name === 'create-object') {
        const input = $('#newObjInput'), val = input?.value.trim();
        if (!val) return toast('请输入对象名称', true);
        const obj = { id: crypto.randomUUID(), name: val, materials: [], processes: [], params: [] };
        S.objects.push(obj); W.selectedObject = obj.id;
        if (W.selectedRegion && S.canvas) S.canvas.patchRegion(W.selectedRegion, { object_id: obj.id, label: val });
        markDirty(); renderForm(); toast(`已新建对象「${val}」`);
      }
      if (name === 'ocr-region' && W.selectedRegion && S.canvas) {
        const r = S.regions.find(x => x.id === W.selectedRegion);
        if (!r) return;
        const box = S.canvas.regionBounds(r);
        const res = await api(`assets/${S.detail.asset.id}/ocr-region`, { method: 'POST', body: { page_id: r.page_id, ...box } });
        if (!res.text) return toast('未在该区域识别出清晰文字');
        const curExp = r.kansei_eval?.explanation || '';
        patchKansei({ explanation: curExp ? curExp + '\n' + res.text : res.text });
        renderForm(); toast('已识别框内文字并填入讲解');
      }
      if (name === 'pin-region' && W.selectedRegion) { W.pendingPin = { page_id: S.pageId || '', region_id: W.selectedRegion, anchor_x: null, anchor_y: null }; S.tab = 'intent'; renderForm(); $('#commentInput')?.focus(); }
      if (name === 'clear-pin') { W.pendingPin = null; W.replyTo = null; renderForm(); }
      if (name === 'submit-comment') {
        const text = $('#commentInput')?.value.trim();
        if (!text) return toast('请输入讲解或留话内容', true);
        const kind = W.replyTo ? '评审回复' : ($('input[name="commentKind"]:checked')?.value || '设计讲解');
        await api(`assets/${S.detail.asset.id}/comments`, {
          method: 'POST',
          body: { content: text, comment_kind: kind, page_id: W.pendingPin?.page_id || S.pageId || '', region_id: W.pendingPin?.region_id || W.selectedRegion || '', anchor_x: W.pendingPin?.anchor_x ?? null, anchor_y: W.pendingPin?.anchor_y ?? null, parent_id: W.replyTo || '' }
        });
        W.pendingPin = null; W.replyTo = null;
        S.comments = (await api(`assets/${S.detail.asset.id}/comments`)).comments;
        S.canvas?.setComments(S.comments, S.showResolvedPins); renderForm();
        const local = S.assets.find(x => x.id === S.detail.asset.id);
        if (local) { local.comment_count = S.comments.filter(c => c.status === 'open').length; renderFileList(); }
        toast('留话已保存');
      }
      if (name === 'add-relation') {
        const fromId = $('#relFrom')?.value, toId = $('#relTo')?.value, rType = $('#relType')?.value;
        if (!fromId || !toId || fromId === toId) return toast('请选择两个不同的区域进行连线', true);
        S.relations.push({ id: crypto.randomUUID(), from_region_id: fromId, to_region_id: toId, relation_type: rType });
        S.canvas?.setRelations(S.relations); markDirty(); renderForm();
      }
      if (name === 'set-active-ver') {
        const res = await api(`assets/${S.detail.asset.id}/version-active`, { method: 'PATCH', body: {} });
        S.assets = res.assets; await showAsset(S.detail.asset.id, true); toast('已设此版本为当前有效版');
      }
      if (name === 'migrate-ver') {
        if (S.dirty || hasDraft(S.detail.asset.id)) {
          toast('当前版本有未保存修改或本地草稿，请先保存或丢弃草稿后再执行迁移', true); return;
        }
        const prev = S.versions.find(v => v.id !== S.detail.asset.id && v.revision > 0);
        if (!prev) return;
        await api(`assets/${S.detail.asset.id}/migrate-annotation`, { method: 'POST', body: { source_asset_id: prev.id } });
        await showAsset(S.detail.asset.id, true); toast(`已将 V${prev.version_number} 标注迁移到空白本版，请核对`);
      }
      if (name === 'discard-draft') { clearDraft(S.detail.asset.id); await showAsset(S.detail.asset.id, true); toast('已丢弃草稿并还原服务端记录'); }
      if (name === 'excerpt-desc' && W.excerptData) {
        const q = (W.excerptData.pageNum ? `[第${W.excerptData.pageNum}页摘录] ` : '[摘录] ') + W.excerptData.quote;
        S.fields.description = S.fields.description ? S.fields.description + '\n' + q : q;
        markDirty(); renderForm(); $('#excerptBar').hidden = true; window.getSelection?.()?.removeAllRanges?.(); toast('已摘录到补充说明');
      }
      if (name === 'excerpt-obj' && W.excerptData) {
        const obj = { id: crypto.randomUUID(), name: W.excerptData.quote.slice(0, 24), materials: [], processes: [], params: [], evidence_refs: [{ id: crypto.randomUUID(), asset_id: S.detail.asset.id, asset_name: S.detail.asset.filename, locator: W.excerptData.pageNum ? `第${W.excerptData.pageNum}页` : '正文', quote: W.excerptData.quote }], note: W.excerptData.quote };
        S.objects.push(obj); W.selectedObject = obj.id; markDirty(); S.tab = 'regions'; renderForm(); $('#excerptBar').hidden = true; window.getSelection?.()?.removeAllRanges?.(); toast('已建为对象并保存原文证据');
      }
      if (name === 'excerpt-comment' && W.excerptData) {
        S.tab = 'intent'; renderForm(); $('#excerptBar').hidden = true; window.getSelection?.()?.removeAllRanges?.();
        const box = $('#commentInput');
        if (box) { box.value = `「${W.excerptData.quote}」：`; box.focus(); }
      }
      return;
    }

    const definition = event.target.closest('[data-delete-definition]');
    if (definition) {
      await api('packages/' + S.package.id + '/tags/' + definition.dataset.deleteDefinition, { method: 'DELETE' });
      S.tagDefinitions = (await api('packages/' + S.package.id + '/tags')).tags;
      $('#catalogDialog').close(); catalogDialog(); renderForm();
    }
    const tool = event.target.closest('[data-tool]');
    if (tool) { const hint = $('#canvasHint'); if (hint) hint.textContent = TOOL_HINT[tool.dataset.tool]; }
  } catch (err) { toast(err.message, true); }
});

document.addEventListener('change', async event => {
  try {
    const el = event.target;
    if (el.dataset.fileCheck) { if (el.checked) W.selected.add(el.dataset.fileCheck); else W.selected.delete(el.dataset.fileCheck); renderFileList(); }
    if (el.id === 'selectVisible') { for (const a of filteredAssets()) { if (el.checked) W.selected.add(a.id); else W.selected.delete(a.id); } renderFileList(); }
    if (el.id === 'toggleHistoryVersions') { S.showAllVersions = el.checked; renderFileList(); }
    if (el.id === 'pinnedPageSelect' && S.pinnedRef) { S.pinnedRef.pageIndex = Number(el.value); renderPinnedPane(); }
    if (el.hasAttribute('data-r-object') && W.selectedRegion && S.canvas) {
      const o = S.objects.find(x => x.id === el.value);
      S.canvas.patchRegion(W.selectedRegion, { object_id: el.value, ...(o ? { label: o.name } : {}) });
      renderForm();
    }
    if (el.dataset.objParent) {
      const o = S.objects.find(x => x.id === el.dataset.objParent);
      if (o) { o.parent_id = el.value; markDirty(); }
    }
    if (el.id === 'zipInput' && el.files[0]) {
      const form = new FormData(); form.append('file', el.files[0]);
      const pid = S.package.id;
      const res = await api(`packages/${pid}/upload-zip`, { method: 'POST', body: form });
      el.value = '';
      await loadState(); await openPackage(pid);
      toast(`ZIP已解包接收 ${res.assets.length} 个文件（复用 ${res.reused} 个重复项）`);
    }
    if (el.id === 'snapshotFileInput' && el.files[0] && S.detail) {
      const form = new FormData(); form.append('file', el.files[0]); form.append('label', el.files[0].name); form.append('source_origin', 'user_upload');
      const aid = S.detail.asset.id;
      const res = await api(`assets/${aid}/pages/snapshot`, { method: 'POST', body: form });
      el.value = '';
      S.detail.pages = res.pages; S.pageId = res.page.id; S.previewMode = 'image';
      renderPreview(); toast('已添加上传截图页，可以直接圈画');
    }
  } catch (err) { toast(err.message, true); }
});

document.addEventListener('input', event => {
  const el = event.target;
  if (el.dataset.objNote) {
    const o = S.objects.find(x => x.id === el.dataset.objNote);
    if (o) { o.note = el.value; markDirty(); }
    return;
  }
  if (!W.selectedRegion || !S.canvas) return;
  const r = S.regions.find(r => r.id === W.selectedRegion);
  if (!r) return;
  if (el.hasAttribute('data-r-name')) S.canvas.patchRegion(r.id, { label: el.value });
  if (el.hasAttribute('data-r-color')) S.canvas.patchRegion(r.id, { color: el.value });
  if (el.dataset.rField) S.canvas.patchRegion(r.id, { fields: { ...r.fields, [el.dataset.rField]: el.value } });
  if (el.dataset.keField) S.canvas.patchRegion(r.id, { kansei_eval: { ...(r.kansei_eval || {}), [el.dataset.keField]: el.value } });
});

document.addEventListener('paste', async event => {
  if (S.view !== 'package' || !S.detail) return;
  const editing = event.target.closest?.('input,textarea,select,[contenteditable="true"],.tagify');
  if (editing) return;
  const item = [...(event.clipboardData?.items || [])].find(i => i.type.startsWith('image/'));
  if (!item) return;
  event.preventDefault();
  const blob = item.getAsFile();
  if (!blob) return;
  try {
    const form = new FormData(); form.append('file', blob, 'clipboard.png'); form.append('label', '粘贴截图'); form.append('source_origin', 'user_paste');
    const res = await api(`assets/${S.detail.asset.id}/pages/snapshot`, { method: 'POST', body: form });
    S.detail.pages = res.pages; S.pageId = res.page.id; S.previewMode = 'image';
    renderPreview(); toast('已粘贴截图作为可圈画预览页');
  } catch (err) { toast(err.message, true); }
});

document.addEventListener('submit', async event => {
  const form = event.target;
  if (!['catalogForm', 'batchForm'].includes(form.id)) return;
  event.preventDefault();
  const button = event.submitter;
  button.disabled = true;
  try {
    if (form.id === 'catalogForm') {
      await api('packages/' + S.package.id + '/tags', { method: 'POST', body: Object.fromEntries(new FormData(form)) });
      S.tagDefinitions = (await api('packages/' + S.package.id + '/tags')).tags;
      $('#catalogDialog').close(); catalogDialog(); renderForm();
      toast('词库已更新，可用于文件与区域');
    } else {
      const values = Object.fromEntries(new FormData(form));
      const items = S.assets.filter(a => W.selected.has(a.id)).map(a => ({ id: a.id, revision: a.revision }));
      const payload = { items, [values.mode === 'remove' ? 'remove_tags' : 'add_tags']: W.batchValues, reset_checked: false };
      if (values.stage) payload.stage = values.stage;
      const aid = S.detail?.asset.id;
      const data = await api('packages/' + S.package.id + '/batch-annotate', { method: 'POST', body: payload });
      S.assets = data.assets; S.package = data.package;
      $('#batchDialog').close(); W.selected.clear(); updatePackageHeader(); renderFileList();
      if (aid && data.changed.includes(aid)) await showAsset(aid, true);
      toast('已更新 ' + data.changed.length + ' 份资料（保留技术已检查状态）');
    }
  } catch (err) { toast(err.message, true); } finally { if (button.isConnected) button.disabled = false; }
});

document.addEventListener('keydown', event => {
  if (S.view !== 'package' || event.defaultPrevented || document.querySelector('dialog[open]')) return;
  const editing = event.target.closest('input,textarea,select,[contenteditable="true"],.tagify');
  if (editing) return;
  const key = event.key.toLowerCase(), ctrl = event.ctrlKey || event.metaKey;
  let handled = true;
  if (ctrl && key === 'z') S.canvas?.[event.shiftKey ? 'redo' : 'undo']();
  else if (ctrl && key === 'y') S.canvas?.redo();
  else if (ctrl && key === 'd') S.canvas?.duplicateSelected();
  else if (key === 'delete' || key === 'backspace') S.canvas?.removeSelected();
  else if (key === 'escape') { S.canvas?.cancelDrawing(); if ($('#excerptBar')) $('#excerptBar').hidden = true; }
  else if (key === 'enter') S.canvas?.finishPolygon();
  else if (event.altKey && key === 'arrowdown') nextAsset(1);
  else if (event.altKey && key === 'arrowup') nextAsset(-1);
  else if (!ctrl && !event.altKey && /^[1-9]$/.test(key)) {
    const btns = document.querySelectorAll('.label-palette [data-draw-label]:not([data-draw-label="none"])');
    const target = btns[Number(key) - 1];
    if (target) target.click(); else handled = false;
  }
  else if (!ctrl && !event.altKey && { v: 'select', r: 'rect', e: 'ellipse', p: 'polygon', f: 'pen', l: 'link', c: 'pin', h: 'move' }[key]) {
    $(`[data-tool="${{ v: 'select', r: 'rect', e: 'ellipse', p: 'polygon', f: 'pen', l: 'link', c: 'pin', h: 'move' }[key]}"]`)?.click();
  }
  else handled = false;
  if (handled) event.preventDefault();
});
