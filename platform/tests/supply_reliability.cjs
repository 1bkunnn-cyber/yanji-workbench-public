/* Acceptance regressions: lost drafts, stale selection, explicit role changes and load races. */
'use strict';
const { chromium } = require('playwright');
const { test, before, after } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const path = require('node:path');
const zlib = require('node:zlib');
const base = process.env.TEST_BASE_URL || 'http://127.0.0.1:8893';
assert.equal(new URL(base).hostname, '127.0.0.1');
assert(['8893', '8894'].includes(new URL(base).port), 'Use the dedicated reliability test service');
let browser;
const pageErrors = [];
const output = process.env.VERIFY_DIR || path.resolve(__dirname, '../data/reliability-check');

function png() {
  const crc = b => { let c = -1; for (const v of b) { c ^= v; for (let i = 0; i < 8; i++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; } return (c ^ -1) >>> 0; };
  const chunk = (t, d) => { const b = Buffer.from(t), n = Buffer.alloc(4), c = Buffer.alloc(4); n.writeUInt32BE(d.length); c.writeUInt32BE(crc(Buffer.concat([b, d]))); return Buffer.concat([n, b, d, c]); };
  const ihdr = Buffer.alloc(13); ihdr.writeUInt32BE(240); ihdr.writeUInt32BE(180, 4); ihdr[8] = 8; ihdr[9] = 2;
  const pixels = Buffer.alloc(721 * 180, 180); for (let y = 0; y < 180; y++) pixels[y * 721] = 0;
  return Buffer.concat([Buffer.from([137,80,78,71,13,10,26,10]), chunk('IHDR', ihdr), chunk('IDAT', zlib.deflateSync(pixels)), chunk('IEND', Buffer.alloc(0))]);
}

function pdf() {
  const text = 'BT /F1 12 Tf 30 700 Td (' + 'Synthetic acceptance text. '.repeat(8) + ') Tj ET';
  const objects = ['<< /Type /Catalog /Pages 2 0 R >>', '<< /Type /Pages /Count 3 /Kids [3 0 R 4 0 R 5 0 R] >>',
    ...Array(3).fill('<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 800] /Resources << /Font << /F1 6 0 R >> >> /Contents 7 0 R >>'),
    '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>', `<< /Length ${text.length} >>\nstream\n${text}\nendstream`];
  let result = '%PDF-1.4\n'; const offsets = [0];
  objects.forEach((obj, i) => { offsets.push(Buffer.byteLength(result)); result += `${i + 1} 0 obj\n${obj}\nendobj\n`; });
  const start = Buffer.byteLength(result);
  result += `xref\n0 8\n0000000000 65535 f \n${offsets.slice(1).map(n => String(n).padStart(10, '0') + ' 00000 n \n').join('')}trailer\n<< /Size 8 /Root 1 0 R >>\nstartxref\n${start}\n%%EOF`;
  return Buffer.from(result);
}

async function setup(name) {
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  page.on('pageerror', error => pageErrors.push(error.message));
  await page.goto(base);
  await page.locator('[data-action="new-package"]').first().click();
  await page.locator('#packageForm [name="name"]').fill('合成回归-' + name);
  await page.locator('#packageForm button[type="submit"]').click();
  await page.locator('.workspace').waitFor();
  const uploaded = page.waitForResponse(r => r.url().endsWith('/files') && r.request().method() === 'POST');
  await page.locator('#fileInput').setInputFiles({ name: 'a.png', mimeType: 'image/png', buffer: png() });
  assert.equal((await uploaded).status(), 201);
  await page.waitForFunction(() => !S.uploading && S.assets.some(a => a.filename === 'a.png' && !['等待处理','处理中'].includes(a.processing_status)));
  const uploadedText = page.waitForResponse(r => r.url().endsWith('/files') && r.request().method() === 'POST');
  await page.locator('#fileInput').setInputFiles({ name: 'b.txt', mimeType: 'text/plain', buffer: Buffer.from('合成测试对象使用ABS；此句仅为验收夹具。') });
  assert.equal((await uploadedText).status(), 201);
  await page.waitForFunction(() => !S.uploading && S.assets.length === 2);
  await open(page, 'a.png');
  return page;
}
async function open(page, name) {
  await page.locator('#fileSearch').fill(name);
  await page.locator('[data-open-asset]').first().click();
  await page.waitForFunction(n => S.detail?.asset.filename === n && document.querySelector('#annotationPane')?.dataset.assetId === S.detail.asset.id, name);
}
async function recordKind(page) { await page.locator('[data-v04-kind="expert_judgement"]').click(); }
async function draw(page) {
  await page.locator('#v04CanvasHost[data-ready="1"]').waitFor();
  await page.locator('[data-v04-tool="ellipse"]').click();
  const box = await page.locator('#v04CanvasHost').boundingBox();
  await page.mouse.move(box.x + box.width * .35, box.y + box.height * .35);
  await page.mouse.down(); await page.mouse.move(box.x + box.width * .65, box.y + box.height * .65, { steps: 8 }); await page.mouse.up();
  await page.locator('.v04-selection-banner').waitFor();
}
before(async () => { await fs.mkdir(output, { recursive: true }); browser = await chromium.launch({ headless: true, executablePath: process.env.EDGE_PATH }); });
after(async () => { await browser?.close(); assert.deepEqual(pageErrors, [], 'Browser code must not raise unhandled errors'); });

test('canvas keyboard cancels polygons and preserves undo redo identity', async () => {
  const page = await setup('画布键盘');
  try {
    await page.locator('#v04CanvasHost[data-ready="1"]').waitFor();
    await page.locator('[data-v04-tool="polygon"]').click();
    const box = await page.locator('#v04CanvasHost').boundingBox();
    const point = async (x, y) => page.mouse.click(box.x + box.width * x, box.y + box.height * y);
    await point(.35, .35); await point(.55, .35);
    await page.keyboard.press('Escape');
    await page.keyboard.press('Enter');
    assert.equal(await page.locator('#v04CanvasHost').getAttribute('data-region-count'), '0');
    await point(.35, .35); await point(.55, .35); await point(.55, .55);
    await page.keyboard.press('Enter');
    assert.equal(await page.locator('#v04CanvasHost').getAttribute('data-region-count'), '1');
    const id = await page.locator('#v04CanvasHost').getAttribute('data-selected-region');
    await page.keyboard.press('Control+z');
    assert.equal(await page.locator('#v04CanvasHost').getAttribute('data-region-count'), '0');
    await page.keyboard.press('Control+Shift+z');
    assert.equal(await page.locator('#v04CanvasHost').getAttribute('data-region-count'), '1');
    await page.locator('#v04SaveGeomBtn').click();
    await page.getByText('画框几何已保存', { exact: true }).waitFor();
    await page.reload(); await open(page, 'a.png');
    assert.equal(await page.locator('#v04CanvasHost').getAttribute('data-region-count'), '1');
    assert.equal(await page.evaluate(id => S.detail.annotation.regions.some(r => r.id === id), id), true);
  } finally { await page.close(); }
});

test('one interrupted document response recovers without losing native selection', async () => {
  const page = await setup('PDF重读');
  try {
    const uploaded = page.waitForResponse(r => r.url().endsWith('/files') && r.request().method() === 'POST');
    await page.locator('#fileInput').setInputFiles({ name: 'retry.pdf', mimeType: 'application/pdf', buffer: pdf() });
    assert.equal((await uploaded).status(), 201);
    await page.waitForFunction(() => !S.uploading && S.assets.some(a => a.filename === 'retry.pdf' && !['等待处理','处理中'].includes(a.processing_status)));
    const requests = [];
    await page.route('**/api/assets/*/document-pdf*', route => {
      requests.push(route.request().url());
      return requests.length === 1 ? route.abort('failed') : route.continue();
    });
    await open(page, 'retry.pdf');
    await page.locator('#v04DocStream .textLayer span').first().waitFor();
    assert.equal(requests.length, 2);
    assert.equal(requests[1], requests[0] + '?retry=1');
    assert.equal(await page.locator('[data-pdf-fallback]').count(), 0);
  } finally { await page.close(); }
});

test('undo clears the record locator and cannot save a phantom region', async () => {
  const page = await setup('撤销');
  try {
    await recordKind(page); await page.locator('[name="explanation"]').fill('撤销后只保存无依据的测试观察');
    await draw(page); await page.locator('[data-v04-canvas="undo"]').click();
    assert.equal(await page.locator('.v04-selection-banner').count(), 0);
    assert.equal(await page.locator('[name="explanation"]').inputValue(), '撤销后只保存无依据的测试观察');
    await page.locator('#v04RecordForm button[type="submit"]').click();
    await page.waitForFunction(() => document.querySelectorAll('.v04-rec-card').length === 1);
    assert.match(await page.locator('.v04-rec-card').innerText(), /依据 0 条/);
    await page.screenshot({ path: path.join(output, 'undo.png') });
  } finally { await page.close(); }
});

test('unsaved forms survive selection, option chips, file switches and reload', async () => {
  const page = await setup('草稿');
  try {
    await recordKind(page); await page.locator('[name="explanation"]').fill('保留此草稿，不应被新选区或标签清空');
    await page.locator('[name="source_kind"]').selectOption('document');
    await page.locator('[name="certainty"]').selectOption('展示');
    await draw(page);
    assert.equal(await page.locator('[name="explanation"]').inputValue(), '保留此草稿，不应被新选区或标签清空');
    await page.locator('[data-opt-val="简洁"]').click();
    assert.equal(await page.locator('[name="explanation"]').inputValue(), '保留此草稿，不应被新选区或标签清空');
    await open(page, 'b.txt'); await open(page, 'a.png');
    assert.equal(await page.locator('[name="explanation"]').inputValue(), '保留此草稿，不应被新选区或标签清空');
    assert.equal(await page.locator('[name="source_kind"]').inputValue(), 'document');
    await page.reload(); await open(page, 'a.png');
    assert.equal(await page.locator('[name="explanation"]').inputValue(), '保留此草稿，不应被新选区或标签清空');
    assert.equal(await page.locator('[name="certainty"]').inputValue(), '展示');
    assert.equal(await page.locator('.v04-selection-banner').count(), 0, 'An unsaved geometry locator must not be restored as evidence');
    await page.screenshot({ path: path.join(output, 'draft-restored.png') });
  } finally { await page.close(); }
});

test('role selection is provisional until applied and supports cancellation', async () => {
  const page = await setup('用途');
  try {
    await recordKind(page); await page.locator('[name="explanation"]').fill('用途切换也应保留未保存输入');
    const prior = await page.locator('#v04RoleSelect').inputValue();
    await page.locator('#v04RoleSelect').selectOption('review_finding');
    await open(page, 'b.txt'); await open(page, 'a.png');
    assert.equal(await page.locator('#v04RoleSelect').inputValue(), prior);
    await page.locator('#v04RoleSelect').selectOption('review_finding');
    await page.locator('[data-v04="cancel-role"]').click();
    assert.equal(await page.locator('#v04RoleSelect').inputValue(), prior);
    await page.locator('#v04RoleSelect').selectOption('review_finding');
    await page.locator('[data-v04="apply-role"]').click();
    await page.waitForFunction(() => !document.querySelector('[data-v04="apply-role"]'));
    await open(page, 'b.txt'); await open(page, 'a.png');
    assert.equal(await page.locator('#v04RoleSelect').inputValue(), 'review_finding');
    await recordKind(page);
    assert.equal(await page.locator('[name="explanation"]').inputValue(), '用途切换也应保留未保存输入');
    await page.screenshot({ path: path.join(output, 'role-applied.png') });
  } finally { await page.close(); }
});

test('failed role application leaves the original role and can be retried', async () => {
  const page = await setup('用途重试');
  try {
    const prior = await page.locator('#v04RoleSelect').inputValue();
    let first = true;
    await page.route('**/api/v04/assets/*/context', async route => {
      if (route.request().method() === 'PATCH' && first) { first = false; await route.fulfill({ status: 503, contentType: 'application/json', body: '{"error":"合成网络故障"}' }); }
      else await route.continue();
    });
    await page.locator('#v04RoleSelect').selectOption('review_finding');
    await page.locator('[data-v04="apply-role"]').click();
    await page.getByText('合成网络故障', { exact: true }).waitFor();
    assert(await page.locator('[data-v04="apply-role"]').isEnabled());
    await open(page, 'b.txt'); await open(page, 'a.png');
    assert.equal(await page.locator('#v04RoleSelect').inputValue(), prior);
    await page.locator('#v04RoleSelect').selectOption('review_finding');
    await page.locator('[data-v04="apply-role"]').click();
    await page.waitForFunction(() => !document.querySelector('[data-v04="apply-role"]'));
    assert.equal(await page.locator('#v04RoleSelect').inputValue(), 'review_finding');
  } finally { await page.close(); }
});

test('saving a record also saves its region and prevents duplicate submit', async () => {
  const page = await setup('保存');
  try {
    await recordKind(page); await draw(page);
    await page.locator('[name="explanation"]').fill('仅按保存专业记录也应可回查几何');
    await page.route('**/api/v04/packages/*/records', async route => {
      if (route.request().method() === 'POST') await new Promise(r => setTimeout(r, 180));
      await route.continue();
    });
    await page.locator('#v04RecordForm button[type="submit"]').dblclick();
    await page.waitForFunction(() => document.querySelectorAll('.v04-rec-card').length === 1);
    assert.equal(await page.locator('#v04RecordForm [name="explanation"]').inputValue(), '');
    await page.reload(); await open(page, 'a.png');
    assert.equal(await page.locator('#v04CanvasHost').getAttribute('data-region-count'), '1');
    await page.locator('.v04-rec-card').waitFor();
    assert.equal(await page.locator('.v04-rec-card').count(), 1);
    assert.match(await page.locator('.v04-rec-card').innerText(), /依据 1 条/);
    await page.screenshot({ path: path.join(output, 'region-restored.png') });
  } catch (error) {
    await fs.writeFile(path.join(output, 'save-failure.html'), await page.content());
    await page.screenshot({ path: path.join(output, 'save-failure.png') });
    throw error;
  } finally { await page.close(); }
});

test('a slow previous tool cannot dispose the newly opened tool', async () => {
  const page = await setup('异步切换');
  try {
    await open(page, 'b.txt');
    // Bypass the thumbnail's memory-cache entry so the intended slow canvas load actually occurs.
    await page.route('**/api/assets/*', async route => {
      const response = await route.fetch();
      const data = await response.json();
      if (data.asset?.filename === 'a.png') for (const p of data.pages) p.url += '?slow-mount=1';
      await route.fulfill({ response, json: data });
    });
    await page.route('**/api/pages/*/image?slow-mount=1', async route => { await new Promise(r => setTimeout(r, 450)); await route.continue(); });
    await page.locator('#fileSearch').fill('');
    const imageRequest = page.waitForRequest(r => r.url().endsWith('?slow-mount=1'));
    await page.locator('[data-open-asset]', { hasText: 'a.png' }).click();
    await imageRequest;
    await page.locator('[data-open-asset]', { hasText: 'b.txt' }).click();
    await page.waitForFunction(() => S.detail?.asset.filename === 'b.txt' && document.querySelector('#v04DocStream'));
    await page.waitForLoadState('networkidle');
    assert.equal(await page.locator('#v04DocStream').count(), 1);
    const text = await page.locator('#v04DocStream pre').evaluate(el => { const range = document.createRange(); range.selectNodeContents(el); const rect = range.getBoundingClientRect(); return { x: rect.x, y: rect.y, height: rect.height }; });
    await page.mouse.move(text.x + 2, text.y + text.height / 2); await page.mouse.down();
    await page.mouse.move(text.x + 175, text.y + text.height / 2, { steps: 8 }); await page.mouse.up();
    await page.locator('[data-doc-excerpt="select"]').waitFor();
    await recordKind(page); await page.locator('[name="explanation"]').fill('后打开的文本工具仍可保存');
    await page.locator('#v04RecordForm button[type="submit"]').click();
    await page.waitForFunction(() => document.querySelectorAll('.v04-rec-card').length === 1);
  } finally { await page.close(); }
});

test('changing saved geometry refreshes record confirmation and preserves history', async () => {
  const page = await setup('依据变化');
  try {
    await recordKind(page); await draw(page);
    await page.locator('[name="explanation"]').fill('合成记录：保存后改变来源区域');
    await page.locator('[name="review_state"]').selectOption('confirmed');
    await page.locator('#v04RecordForm button[type="submit"]').click();
    await page.locator('.v04-rec-card', { hasText: '已核实' }).waitFor();
    await page.locator('[data-v04-canvas="undo"]').click();
    await page.locator('#v04SaveGeomBtn').click();
    await page.locator('.v04-rec-card', { hasText: '待确认' }).waitFor();
    assert.match(await page.locator('.v04-rec-card').innerText(), /旧定位保留/);
    await page.locator('[data-v04-confirm]').click();
    await page.locator('#toast', { hasText: '依据区域已改变或删除' }).waitFor();
    assert.match(await page.locator('.v04-rec-card').innerText(), /待确认/);
    await page.locator('[data-v04-history]').click();
    await page.locator('.v04-rec-detail', { hasText: '需重新核实' }).waitFor();
    await page.screenshot({ path: path.join(output, 'evidence-invalidation.png') });
    await draw(page);
    await page.locator('[data-v04-replace-evidence]').click();
    await page.waitForFunction(() => !document.querySelector('[data-v04-replace-evidence]'));
    assert.equal(await page.locator('.v04-rec-card').count(), 1);
    await page.locator('[data-v04-confirm]').click();
    await page.locator('.v04-rec-card', { hasText: '已核实' }).waitFor();
    await page.screenshot({ path: path.join(output, 'evidence-reconfirmed.png') });
  } finally { await page.close(); }
});

test('drafts remain separate for different objects and record kinds', async () => {
  const page = await setup('草稿作用域');
  try {
    await recordKind(page); await page.locator('[name="explanation"]').fill('未归属对象的判断');
    await page.locator('[data-v04-kind="property"]').click();
    await page.locator('#v04RecordForm [name="note"]').fill('未归属的材料说明');
    await page.locator('#v04NewObjName').fill('独立对象');
    await page.locator('[data-v04="create-obj"]').click();
    await page.locator('[data-v04-obj].active', { hasText: '独立对象' }).waitFor();
    assert.equal(await page.locator('#v04RecordForm [name="note"]').inputValue(), '');
    await page.locator('#v04RecordForm [name="note"]').fill('仅限独立对象');
    await page.locator('[data-v04-obj=""]').click();
    assert.equal(await page.locator('#v04RecordForm [name="note"]').inputValue(), '未归属的材料说明');
    await recordKind(page);
    assert.equal(await page.locator('[name="explanation"]').inputValue(), '未归属对象的判断');
    await page.locator('[data-v04-obj]', { hasText: '独立对象' }).click();
    assert.equal(await page.locator('#v04RecordForm [name="note"]').inputValue(), '仅限独立对象');
  } finally { await page.close(); }
});

test('edits typed during save survive while the submitted snapshot is recorded', async () => {
  const page = await setup('保存期间编辑');
  try {
    await recordKind(page); await page.locator('[name="explanation"]').fill('本次提交内容');
    let release;
    const blocked = new Promise(resolve => { release = resolve; });
    await page.route('**/api/v04/packages/*/records', async route => {
      if (route.request().method() === 'POST') await blocked;
      await route.continue();
    });
    const submitted = page.waitForRequest(r => r.url().endsWith('/records') && r.method() === 'POST');
    await page.locator('#v04RecordForm button[type="submit"]').click(); await submitted;
    await page.locator('[name="explanation"]').fill('提交后的新草稿');
    release(); await page.locator('.v04-rec-card').waitFor();
    assert.match(await page.locator('.v04-rec-card').innerText(), /本次提交内容/);
    assert.equal(await page.locator('[name="explanation"]').inputValue(), '提交后的新草稿');
    await open(page, 'b.txt'); await open(page, 'a.png');
    assert.equal(await page.locator('[name="explanation"]').inputValue(), '提交后的新草稿');
  } finally { await page.close(); }
});

test('selection rerender during save cannot resurrect the submitted draft', async () => {
  const page = await setup('提交期间重绘');
  let release;
  try {
    await recordKind(page); await draw(page); await page.locator('[name="explanation"]').fill('提交后应清空，选区重绘不应复活');
    const blocked = new Promise(resolve => { release = resolve; });
    await page.route('**/api/v04/packages/*/records', async route => { if (route.request().method() === 'POST') await blocked; await route.continue(); });
    const submitted = page.waitForRequest(r => r.url().endsWith('/records') && r.method() === 'POST');
    await page.locator('#v04RecordForm button[type="submit"]').click(); await submitted;
    await page.locator('[data-v04="clear-sel"]').click();
    release(); await page.locator('.v04-rec-card').waitFor();
    assert.equal(await page.locator('[name="explanation"]').inputValue(), '');
    await open(page, 'b.txt'); await open(page, 'a.png');
    assert.equal(await page.locator('[name="explanation"]').inputValue(), '');
  } finally { release?.(); await page.close(); }
});

test('an empty new package cannot inherit another package object count', async () => {
  const page = await setup('空包状态');
  try {
    await page.locator('#v04NewObjName').fill('仅属于前一个包');
    await page.locator('[data-v04="create-obj"]').click();
    await page.locator('[data-v04-obj].active', { hasText: '仅属于前一个包' }).waitFor();
    await page.locator('[data-nav="library"]').first().click();
    await page.locator('[data-action="new-package"]').first().click();
    await page.locator('#packageForm [name="name"]').fill('合成回归-全新空包');
    await page.locator('#packageForm button[type="submit"]').click();
    await page.locator('.workspace').waitFor();
    assert.match(await page.locator('[data-v04-entry="objects"]').innerText(), /\(0\)/);
  } finally { await page.close(); }
});

test('failed PDF stream is honestly labelled and still supports page navigation', async () => {
  const page = await setup('PDF降级');
  try {
    const uploaded = page.waitForResponse(r => r.url().endsWith('/files') && r.request().method() === 'POST');
    await page.locator('#fileInput').setInputFiles({ name: 'fallback.pdf', mimeType: 'application/pdf', buffer: pdf() });
    assert.equal((await uploaded).status(), 201);
    await page.waitForFunction(() => !S.uploading && S.assets.some(a => a.filename === 'fallback.pdf' && !['等待处理','处理中'].includes(a.processing_status)));
    await page.route('**/api/assets/*/document-pdf', route => route.fulfill({ status: 503, contentType: 'text/plain', body: 'Synthetic PDF failure' }));
    await open(page, 'fallback.pdf');
    assert.match(await page.locator('.doc-badge').innerText(), /页图/);
    await page.locator('[data-pdf-fallback]').waitFor();
    assert.equal(await page.locator('#v04DocStream [data-doc-page]').count(), 3);
    await page.locator('#v04DocPageSelect').selectOption('3');
    const visible = await page.locator('#v04DocStream').evaluate(el => { const card = el.querySelector('[data-doc-page="3"]').getBoundingClientRect(); const box = el.getBoundingClientRect(); return card.top < box.bottom && card.bottom > box.top; });
    assert(visible);
    await page.locator('#v04DocStream [data-doc-page="3"] header').click({ clickCount: 3 });
    assert.equal(await page.locator('[data-doc-excerpt="select"]').count(), 0, 'Page labels are not PDF original text');
    await page.screenshot({ path: path.join(output, 'pdf-fallback.png') });
  } finally { await page.close(); }
});

test('clearing PDF text selection removes the previous excerpt action', async () => {
  const page = await setup('PDF选区清除');
  try {
    const uploaded = page.waitForResponse(r => r.url().endsWith('/files') && r.request().method() === 'POST');
    await page.locator('#fileInput').setInputFiles({ name: 'select.pdf', mimeType: 'application/pdf', buffer: pdf() });
    assert.equal((await uploaded).status(), 201);
    await page.waitForFunction(() => !S.uploading && S.assets.some(a => a.filename === 'select.pdf' && !['等待处理','处理中'].includes(a.processing_status)));
    await open(page, 'select.pdf');
    await page.locator('#v04DocStream .textLayer span').first().waitFor();
    await page.locator('[data-doc-zoom="in"]').click();
    await page.waitForFunction(() => document.querySelector('#v04DocScale')?.textContent === '150%');
    await page.locator('#v04DocPageSelect').selectOption('2');
    await page.locator('[data-doc-zoom="out"]').click();
    await page.waitForFunction(() => document.querySelector('#v04DocScale')?.textContent === '125%');
    assert.equal(await page.locator('#v04DocPageSelect').inputValue(), '2');
    await page.locator('#v04DocPageSelect').selectOption('1');
    const text = await page.locator('#v04DocStream .textLayer span').first().boundingBox();
    await page.mouse.move(text.x + 2, text.y + text.height / 2); await page.mouse.down();
    await page.mouse.move(text.x + 160, text.y + text.height / 2, { steps: 8 }); await page.mouse.up();
    await page.locator('[data-doc-excerpt="select"]').waitFor();
    await page.locator('#v04DocStream [data-doc-page="1"] header').click();
    assert.equal(await page.locator('[data-doc-excerpt="select"]').isVisible(), false);
    await page.evaluate(() => {
      const nodes = [...document.querySelectorAll('#v04DocStream .textLayer span')];
      const range = document.createRange();
      range.setStart(nodes[0].firstChild, 0);
      range.setEnd(nodes[nodes.length - 1].firstChild, 5);
      const selection = window.getSelection();
      selection.removeAllRanges(); selection.addRange(range);
      document.querySelector('#v04DocStream').dispatchEvent(new MouseEvent('mouseup', { bubbles: true }));
    });
    assert.equal(await page.locator('[data-doc-excerpt="select"]').isVisible(), false, 'Cross-page text cannot be attached to one page');
  } finally { await page.close(); }
});
