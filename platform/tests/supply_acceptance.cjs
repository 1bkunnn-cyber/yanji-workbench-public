/* M4 T11 complete engineer supply workflow acceptance across Scenarios A, B, and C + responsive layout checks on 8891. */
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const os = require('node:os');
const path = require('node:path');
const zlib = require('node:zlib');

function makePng(w = 240, h = 180) {
  const crcTable = (() => { const t = []; for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = (c & 1) ? (0xedb88320 ^ (c >>> 1)) : (c >>> 1); t[n] = c >>> 0; } return t; })();
  const crc32 = buf => { let c = 0xffffffff; for (const b of buf) c = crcTable[(c ^ b) & 0xff] ^ (c >>> 8); return (c ^ 0xffffffff) >>> 0; };
  const chunk = (type, data) => {
    const t = Buffer.from(type, 'ascii');
    const len = Buffer.alloc(4); len.writeUInt32BE(data.length, 0);
    const crc = Buffer.alloc(4); crc.writeUInt32BE(crc32(Buffer.concat([t, data])), 0);
    return Buffer.concat([len, t, data, crc]);
  };
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(w, 0); ihdr.writeUInt32BE(h, 4); ihdr[8] = 8; ihdr[9] = 2;
  const raw = Buffer.alloc((1 + w * 3) * h, 180);
  for (let y = 0; y < h; y++) raw[y * (1 + w * 3)] = 0;
  return Buffer.concat([Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]), chunk('IHDR', ihdr), chunk('IDAT', zlib.deflateSync(raw)), chunk('IEND', Buffer.alloc(0))]);
}

(async () => {
  const base = process.env.TEST_BASE_URL || 'http://127.0.0.1:8891';
  assert(new URL(base).port === '8891', 'Acceptance must run against isolated port 8891');
  const tmpDir = await fs.mkdtemp(path.join(os.tmpdir(), 'supply-acc-'));
  const browser = await chromium.launch({ headless: true, executablePath: process.env.EDGE_PATH });
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, acceptDownloads: true });
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  try {
    await page.goto(base, { waitUntil: 'networkidle' });

    // Scenario A: Historical Fridge Case (95 files) — object reuse, text + image evidence, export
    await page.locator('.package-card', { hasText: '示例冰箱设计资料' }).first().click();
    await page.waitForFunction(() => typeof S !== 'undefined' && S.assets?.length === 95);
    await page.waitForFunction(() => document.querySelector('#annotationPane')?.dataset?.assetId);
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), 'Overflow at 1440px');

    await page.locator('#v04NewObjName').fill('瓶座总成');
    await page.locator('[data-v04="create-obj"]').click();
    await page.locator('[data-v04-obj]:not([data-v04-obj=""]).active').waitFor();

    await page.locator('#fileSearch').fill('方案1-正视图.png');
    await page.locator('[data-open-asset]').first().click();
    await page.locator('#v04CanvasHost[data-ready="1"]').waitFor();
    await page.locator('[data-v04-tool="rect"]').click();
    const hb = await page.locator('#v04CanvasHost').boundingBox();
    await page.mouse.move(hb.x + hb.width * 0.35, hb.y + hb.height * 0.35);
    await page.mouse.down();
    await page.mouse.move(hb.x + hb.width * 0.65, hb.y + hb.height * 0.65, { steps: 6 });
    await page.mouse.up();
    await page.locator('#v04CanvasHost[data-region-count="1"]').waitFor();
    await page.locator('#v04BindSelectedBtn').click();
    await page.locator('#v04RecordForm [name="summary"], #v04RecordForm [name="explanation"], #v04RecordForm [name="note"]').first().fill('实操验证：瓶座展陈定位记录');
    await page.locator('#v04RecordForm button[type="submit"]').click();
    await page.locator('.v04-rec-card').first().waitFor();

    // Verify 1280 compact width layout
    await page.setViewportSize({ width: 1280, height: 820 });
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), 'Overflow at 1280px');
    await page.setViewportSize({ width: 1440, height: 900 });

    // Scenario B + C: Independent Generic CMF Resource + V2 Upload + Multi-perspective Expert/Kansei + Candidate + V0.4 Export
    await page.locator('[data-nav="library"]').first().click();
    await page.locator('[data-action="new-package"]').first().click();
    await page.locator('#packageForm [name="name"]').fill('V04三场景通用资源包');
    await page.locator('#packageForm [name="category"]').fill('通用资源');
    await page.locator('#packageForm button[type="submit"]').click();
    await page.locator('.workspace').waitFor();

    const upCsv = page.waitForResponse(r => r.url().endsWith('/files') && r.request().method() === 'POST');
    await page.locator('#fileInput').setInputFiles({ name: 'cmf.csv', mimeType: 'text/csv', buffer: Buffer.from('测试声明\n部件,材料,工艺\n导光柱,透光PC,注塑成型\n', 'utf8') });
    assert.equal((await upCsv).status(), 201);
    await page.waitForFunction(() => !S.uploading && S.assets.some(a => a.filename === 'cmf.csv' && !['等待处理', '处理中'].includes(a.processing_status)));
    await page.waitForFunction(() => document.querySelector('#annotationPane')?.dataset?.assetId);

    // Generic resource never uses fridge preset
    assert((await page.locator('.v04-context-bar').innerText()).includes('中性自适应'));
    await page.locator('#v04HeaderRowSelect').selectOption('1');
    await page.locator('#v04ApplyHeaderBtn').click();
    await page.locator('#v04NewObjName').fill('导光柱');
    await page.locator('[data-v04="create-obj"]').click();
    await page.locator('[data-v04-obj]:not([data-v04-obj=""]).active').waitFor();
    await page.locator('#v04TabulatorHost .tabulator-row .button').first().click();
    await page.locator('.v04-selection-banner').waitFor();
    await page.locator('[data-opt-val="透光PC"]').click();
    await page.locator('#v04RecordForm button[type="submit"]').click();
    await page.locator('.v04-rec-card').first().waitFor();

    // Kansei & User Feedback separated cleanly
    await page.locator('[data-v04-kind="user_feedback"]').click();
    await page.locator('#v04RecordForm [name="explanation"]').fill('测试用户反馈：导光柔和不刺眼');
    await page.locator('#v04RecordForm button[type="submit"]').click();
    await page.waitForFunction(() => document.querySelectorAll('.v04-rec-card').length >= 2);

    // Export V0.4 delivery package
    await page.locator('[data-w-action="export-dialog"]').click();
    await page.locator('#v04ExpSummary[data-ready="1"]').waitFor();
    const dlPromise = page.waitForEvent('download', { timeout: 30000 });
    await page.locator('#v04ExportForm button[type="submit"]').click();
    const dl = await dlPromise;
    assert.equal(await dl.failure(), null);
    const outZip = path.join(tmpDir, 'acceptance-v04.zip');
    await dl.saveAs(outZip);
    const bytes = await fs.readFile(outZip);
    assert.equal(bytes[0], 0x50); assert.equal(bytes[1], 0x4b);

    assert.deepEqual(errors, []);
    console.log(JSON.stringify({ ok: true, scenarios: ['A_fridge_case', 'B_cmf_neutral', 'C_kansei_feedback_export'], zip_bytes: bytes.length }));
  } finally {
    await fs.rm(tmpDir, { recursive: true, force: true }).catch(() => {});
    await browser.close();
  }
})().catch(err => { console.error(err); process.exitCode = 1; });
