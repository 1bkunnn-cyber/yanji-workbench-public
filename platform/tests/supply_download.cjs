/* M0 T04 browser export download reliability test on isolated service 8891. */
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const os = require('node:os');
const path = require('node:path');
const { execFileSync } = require('node:child_process');

(async () => {
  const base = process.env.TEST_BASE_URL || 'http://127.0.0.1:8891';
  assert(new URL(base).port === '8891', 'Browser test must run against isolated port 8891');
  const tmpDir = await fs.mkdtemp(path.join(os.tmpdir(), 'supply-dl-'));
  const browser = await chromium.launch({ headless: true, executablePath: process.env.EDGE_PATH });
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, acceptDownloads: true });
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  try {
    await page.goto(base, { waitUntil: 'networkidle' });
    await page.locator('.package-card', { hasText: '冰箱' }).first().click();
    await page.waitForFunction(() => typeof S !== 'undefined' && S.assets?.length > 10);

    // 1. Sequential header full-package download + scoped dialog download in real Edge
    for (const [idx, trigger] of [
      async () => { await page.locator('.package-summary a').click(); },
      async () => {
        await page.locator('[data-w-action="export-dialog"]').click();
        const modern = await page.locator('#v04ExportForm').isVisible();
        await page.locator(modern ? '#v04ExpScope' : '#exportScope').selectOption('current');
        await page.locator(modern ? '#v04ExportForm button[type="submit"]' : '#exportForm button[type="submit"]').click();
      },
      async () => { await page.locator('.package-summary a').click(); },
    ].entries()) {
      const dlPromise = page.waitForEvent('download', { timeout: 120000 });
      await trigger().catch(error => { dlPromise.catch(() => {}); throw error; });
      const dl = await dlPromise;
      const failMsg = await dl.failure();
      assert.equal(failMsg, null, `Download #${idx + 1} failed: ${failMsg}`);
      const savePath = path.join(tmpDir, `export-${idx}.zip`);
      await dl.saveAs(savePath);
      const stat = await fs.stat(savePath);
      assert(stat.size > 1000, `ZIP #${idx + 1} too small`);
      // Verify ZIP magic PK\x03\x04
      const head = await fs.readFile(savePath);
      assert.equal(head[0], 0x50); assert.equal(head[1], 0x4b);
      execFileSync(process.env.TEST_PYTHON || 'D:/Anaconda/python.exe', ['-c', 'import sys,zipfile; z=zipfile.ZipFile(sys.argv[1]); assert z.testzip() is None', savePath]);
    }
    assert.deepEqual(errors, []);
    console.log(JSON.stringify({ ok: true, downloads_verified: 3 }));
  } finally {
    await fs.rm(tmpDir, { recursive: true, force: true }).catch(() => {});
    await browser.close();
  }
})().catch(err => { console.error(err); process.exitCode = 1; });
