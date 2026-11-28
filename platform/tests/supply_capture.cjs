/* M0 T02 browser reliability test against isolated service on 8891. */
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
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
  return Buffer.concat([
    Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]),
    chunk('IHDR', ihdr),
    chunk('IDAT', zlib.deflateSync(raw)),
    chunk('IEND', Buffer.alloc(0)),
  ]);
}

(async () => {
  const base = process.env.TEST_BASE_URL || 'http://127.0.0.1:8891';
  assert(new URL(base).port === '8891', 'Browser test must run against isolated port 8891');
  const browser = await chromium.launch({ headless: true, executablePath: process.env.EDGE_PATH });
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  try {
    await page.goto(base, { waitUntil: 'networkidle' });
    await page.locator('[data-action="new-package"]').first().click();
    await page.locator('#packageForm [name="name"]').fill('M0交互回归包');
    await page.locator('#packageForm button[type="submit"]').click();
    await page.locator('.workspace').waitFor();

    // 1. Upload valid PNG, create object, extend material template (+), select new material, bind region to object_id, save, switch, return
    const upPng = page.waitForResponse(r => r.url().endsWith('/files') && r.request().method() === 'POST');
    await page.locator('#fileInput').setInputFiles({ name: 'test-part.png', mimeType: 'image/png', buffer: makePng(240, 180) });
    assert.equal((await upPng).status(), 201);
    await page.waitForFunction(() => !S.uploading && S.canvas?.image, null, { timeout: 20000 });

    await page.locator('[data-tab="regions"]').click();
    await page.locator('#newObjInput').fill('内胆风道盖');
    await page.locator('[data-w-action="create-object"]').click();
    await page.waitForFunction(() => S.objects.length === 1);

    // Add custom template material and confirm it is immediately visible without .slice(0,8) truncation
    page.once('dialog', d => d.accept('VIP真空绝热板'));
    await page.locator('.obj-card [data-tpl-add="materials"]').click();
    await page.locator('.obj-card [data-chip-val="VIP真空绝热板"]').click();
    await page.waitForFunction(() => S.objects[0].materials.includes('VIP真空绝热板'));

    const rect = await page.evaluate(() => ({ r: S.canvas.image.getClientRect(), h: S.canvas.host.getBoundingClientRect() }));
    const x1 = rect.h.x + rect.r.x + rect.r.width * 0.2, y1 = rect.h.y + rect.r.y + rect.r.height * 0.2;
    await page.locator('[data-tool="rect"]').click();
    await page.mouse.move(x1, y1); await page.mouse.down(); await page.mouse.move(x1 + 80, y1 + 60, { steps: 6 }); await page.mouse.up();
    await page.waitForFunction(() => S.regions.length === 1);

    const objId = await page.evaluate(() => S.objects[0].id);
    await page.locator('[data-r-object]').selectOption(objId);
    await page.waitForFunction(id => S.regions[0]?.object_id === id, objId);
    await page.locator('[data-action="save"]').click();
    await page.waitForFunction(() => !S.dirty);

    // 2. Upload TXT and verify excerpt floating bar clicks actually populate desc, create object, and prefill comment
    const upTxt = page.waitForResponse(r => r.url().endsWith('/files') && r.request().method() === 'POST');
    await page.locator('#fileInput').setInputFiles({ name: 'note.txt', mimeType: 'text/plain', buffer: Buffer.from('实操测试：门体采用高光泽预涂钢板工艺。\n第二行补充说明测试文本。', 'utf8') });
    assert.equal((await upTxt).status(), 201);
    await page.waitForFunction(() => !S.uploading && S.assets.some(a => a.filename === 'note.txt'));

    // Switch back to test-part.png and verify object_id persisted
    await page.locator('#fileSearch').fill('test-part.png');
    await page.locator('[data-open-asset]').first().click();
    await page.waitForFunction(() => S.detail?.asset.filename === 'test-part.png');
    assert.equal(await page.evaluate(() => S.regions[0].object_id), objId);

    // Back to note.txt and test real text selection + mouse click on excerpt buttons
    await page.locator('#fileSearch').fill('note.txt');
    await page.locator('[data-open-asset]').first().click();
    await page.locator('.text-preview').waitFor();
    const selectLine = async () => {
      const box = await page.locator('.text-preview').boundingBox();
      await page.mouse.move(box.x + 12, box.y + 12);
      await page.mouse.down();
      await page.mouse.move(box.x + 220, box.y + 16, { steps: 8 });
      await page.mouse.up();
      await page.locator('#excerptBar').waitFor({ state: 'visible' });
    };
    await selectLine();
    await page.locator('[data-w-action="excerpt-obj"]').click();
    await page.waitForFunction(() => S.objects.length === 1 && S.objects[0].evidence_refs?.length === 1);

    await selectLine();
    await page.locator('[data-w-action="excerpt-desc"]').click();
    await page.waitForFunction(() => (S.fields.description || '').includes('[摘录]'));

    await selectLine();
    await page.locator('[data-w-action="excerpt-comment"]').click();
    assert((await page.locator('#commentInput').inputValue()).length > 4);
    assert.deepEqual(errors, []);
    console.log(JSON.stringify({ ok: true, checks: ['object_id persisted', 'custom template selectable', 'excerpt bar actions (obj/desc/comment)'] }));
  } finally {
    await browser.close();
  }
})().catch(err => { console.error(err); process.exitCode = 1; });
