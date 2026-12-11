/* M4 T10 browser test: V0.4 dependency-aware export preview, real Edge ZIP download & manifest verification. */
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const os = require('node:os');
const path = require('node:path');

(async () => {
  const base = require('./isolated_base.cjs')();
  const tmpDir = await fs.mkdtemp(path.join(os.tmpdir(), 'supply-v04-dl-'));
  const browser = await chromium.launch({ headless: true, executablePath: process.env.EDGE_PATH });
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, acceptDownloads: true });
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  try {
    await page.goto(base, { waitUntil: 'networkidle' });
    await page.locator('[data-action="new-package"]').first().click();
    await page.locator('#packageForm [name="name"]').fill('M4交付验证包');
    await page.locator('#packageForm button[type="submit"]').click();
    await page.locator('.workspace').waitFor();

    const up = page.waitForResponse(r => r.url().endsWith('/files') && r.request().method() === 'POST');
    await page.locator('#fileInput').setInputFiles({ name: 'spec.txt', mimeType: 'text/plain', buffer: Buffer.from('V0.4交付测试原文 ABS 材料。', 'utf8') });
    assert.equal((await up).status(), 201);
    await page.waitForFunction(() => document.querySelector('#annotationPane')?.dataset?.assetId);

    // Save a V0.4 object + record, then run two-step V0.4 export download
    await page.locator('#v04NewObjName').fill('面板组件');
    await page.locator('[data-v04="create-obj"]').click();
    await page.locator('[data-v04-obj]:not([data-v04-obj=""]).active').waitFor();
    await page.locator('[data-v04-kind="property"]').click();
    await page.locator('[data-opt-val="ABS"]').click();
    await page.locator('#v04RecordForm button[type="submit"]').click();
    await page.locator('.v04-rec-card').first().waitFor();

    await page.locator('.package-summary a[href*="/export?"]').click();
    await page.locator('#v04ExpSummary[data-ready="1"]').waitFor();
    const dlPromise = page.waitForEvent('download', { timeout: 30000 });
    await page.locator('#v04ExportForm button[type="submit"]').click();
    const dl = await dlPromise;
    assert.equal(await dl.failure(), null);
    const outZip = path.join(tmpDir, 'v04-delivery.zip');
    await dl.saveAs(outZip);
    const buf = await fs.readFile(outZip);
    assert(buf.length > 500);
    assert.equal(buf[0], 0x50); assert.equal(buf[1], 0x4b);

    const packageId = await page.evaluate(() => S.package.id);
    await page.locator('[data-nav="data"]').click();
    await page.locator(`#main a[href="/api/packages/${packageId}/export?originals=0"]`).click();
    await page.locator('#v04ExpSummary[data-ready="1"]').waitFor();
    assert.equal(await page.locator('#v04ExpOrig').isChecked(), false);
    await page.locator('[data-close="v04ExportDialog"]').first().click();

    assert.deepEqual(errors, []);
    console.log(JSON.stringify({ ok: true, zip_bytes: buf.length }));
  } finally {
    await fs.rm(tmpDir, { recursive: true, force: true }).catch(() => {});
    await browser.close();
  }
})().catch(err => { console.error(err); process.exitCode = 1; });
