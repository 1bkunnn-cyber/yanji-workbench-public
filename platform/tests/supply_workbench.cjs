/* M2 T08 browser test: image/doc/table tools mount, Tabulator active, single shared object across text+image+table. */
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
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
  const base = require('./isolated_base.cjs')();
  const browser = await chromium.launch({ headless: true, executablePath: process.env.EDGE_PATH });
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  try {
    await page.goto(base, { waitUntil: 'networkidle' });
    await page.locator('[data-action="new-package"]').first().click();
    await page.locator('#packageForm [name="name"]').fill('M2工作台联通包');
    await page.locator('#packageForm [name="category"]').fill('冰箱');
    await page.locator('#packageForm button[type="submit"]').click();
    await page.locator('.workspace').waitFor();

    const uploadOne = async (name, mime, buf) => {
      const r = page.waitForResponse(res => res.url().endsWith('/files') && res.request().method() === 'POST');
      await page.locator('#fileInput').setInputFiles({ name, mimeType: mime, buffer: buf });
      assert.equal((await r).status(), 201);
      await page.waitForFunction(fn => !S.uploading && S.assets.some(a => a.filename === fn && !['等待处理', '处理中'].includes(a.processing_status)), name);
    };

    await uploadOne('1_spec.txt', 'text/plain', Buffer.from('内胆风道盖采用ABS材料，实操验证壁厚1.4mm。', 'utf8'));
    await uploadOne('2_part.png', 'image/png', makePng());
    await uploadOne('3_bom.csv', 'text/csv', Buffer.from('测试声明行\n部件,材料,厚度\n内胆风道盖,ABS,1.4mm\n', 'utf8'));

    // 1. In text doc tool: create shared object and save excerpt record
    await page.locator('#fileSearch').fill('1_spec.txt');
    await page.locator('[data-open-asset]').first().click();
    await page.locator('.v04-editor').waitFor();
    await page.waitForFunction(() => document.querySelector('#annotationPane')?.dataset?.assetId);
    await page.locator('#v04NewObjName').fill('内胆风道盖');
    const createObjResp = page.waitForResponse(res => res.url().includes('/api/v04/packages/') && res.url().endsWith('/objects') && res.request().method() === 'POST');
    await page.locator('[data-v04="create-obj"]').click();
    assert.equal((await createObjResp).status(), 201);
    await page.locator('[data-v04-obj]:not([data-v04-obj=""]).active').waitFor();

    const box = await page.locator('#v04DocStream').boundingBox();
    await page.mouse.move(box.x + 12, box.y + 12);
    await page.mouse.down();
    await page.mouse.move(box.x + 220, box.y + 16, { steps: 6 });
    await page.mouse.up();
    await page.locator('[data-doc-excerpt="select"]').click();
    await page.locator('.v04-selection-banner').waitFor();
    await page.locator('[data-v04-kind="property"]').click();
    await page.locator('[data-opt-val="ABS"]').click();
    await page.locator('#v04RecordForm button[type="submit"]').click();
    await page.locator('.v04-rec-card').first().waitFor();

    // 2. Switch to table tool: confirm Tabulator mounted, calibrate header to row 1, select row into SAME object
    await page.locator('#fileSearch').fill('3_bom.csv');
    await page.locator('[data-open-asset]').first().click();
    await page.locator('#v04TabulatorHost.tabulator').waitFor();
    await page.locator('#v04HeaderRowSelect').selectOption('1');
    await page.locator('#v04ApplyHeaderBtn').click();
    await page.locator('.v06-batch-map summary').click();
    await page.locator('#v06TableBatchForm [name="material"]').selectOption('1');
    assert.match(await page.locator('#v06MappingPreview').innerText(), /ABS/);
    await page.locator('.v06-batch-map summary').click();
    await page.locator('#v04TabulatorHost .tabulator-row .button').first().click();
    await page.locator('.v04-selection-banner').waitFor();
    await page.locator('#v04RecordForm [name="param_name"]').fill('壁厚');
    await page.locator('#v04RecordForm [name="param_value"]').fill('1.4');
    await page.locator('#v04RecordForm button[type="submit"]').click();
    await page.waitForFunction(() => document.querySelectorAll('.v04-rec-card').length >= 2);

    // 3. Switch to image tool: draw rect and atomically bind to SAME object
    await page.locator('#fileSearch').fill('2_part.png');
    await page.locator('[data-open-asset]').first().click();
    await page.locator('#v04CanvasHost[data-ready="1"]').waitFor();
    await page.locator('[data-v04-tool="rect"]').click();
    const hb = await page.locator('#v04CanvasHost').boundingBox();
    await page.mouse.move(hb.x + hb.width * 0.35, hb.y + hb.height * 0.35);
    await page.mouse.down();
    await page.mouse.move(hb.x + hb.width * 0.65, hb.y + hb.height * 0.65, { steps: 6 });
    await page.mouse.up();
    await page.locator('#v04CanvasHost[data-region-count="1"]').waitFor({ timeout: 5000 });
    const toastBefore = await page.locator('#toast').innerText();
    await page.locator('#v04BindSelectedBtn').click();
    await page.waitForTimeout(800);
    const dbg = await page.evaluate(() => ({ toast: $('#toast')?.textContent, ctxObj: document.querySelector('.v04-obj-chips .active')?.textContent, regionCount: document.querySelector('#v04CanvasHost')?.dataset?.regionCount, selRegion: document.querySelector('#v04CanvasHost')?.dataset?.selectedRegion }));
    if (!dbg.toast.includes('原子绑定')) throw new Error('Bind click did not succeed: ' + JSON.stringify({ toastBefore, ...dbg }));
    const evCheck = await page.evaluate(async () => (await YanjiSupply.api.listEvidence(S.package.id)).evidence);
    assert(evCheck.some(e => e.locator_kind === 'region'));

    // 4. Open Object Entry "2. 对象与专业记录" and verify 1 object has all 3 evidence types (text, table_row, region)
    await page.locator('[data-v04-entry="objects"]').click();
    await page.locator('.v04-obj-dir-card').first().waitFor();
    const cardText = await page.locator('.v04-obj-dir-card').first().innerText();
    assert(cardText.includes('内胆风道盖'));
    assert(cardText.includes('依据 3 处') || cardText.includes('跨文件依据 3 处'));
    assert(cardText.includes('[text]') && cardText.includes('[table_row]') && cardText.includes('[region]'));

    assert.deepEqual(errors, []);
    console.log(JSON.stringify({ ok: true, checks: ['text excerpt + record', 'Tabulator mount + header + row cite', 'atomic image region bind', '3 evidences unified on single object'] }));
  } finally {
    await browser.close();
  }
})().catch(err => { console.error(err); process.exitCode = 1; });
