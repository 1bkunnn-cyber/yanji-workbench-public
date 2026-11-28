/* M2 T07 browser test: neutral profile for generic package, immediate package-scoped custom option. */
const { chromium } = require('playwright');
const assert = require('node:assert/strict');

(async () => {
  const base = process.env.TEST_BASE_URL || 'http://127.0.0.1:8891';
  assert(new URL(base).port === '8891', 'Run against isolated port 8891');
  const browser = await chromium.launch({ headless: true, executablePath: process.env.EDGE_PATH });
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  try {
    await page.goto(base, { waitUntil: 'networkidle' });
    await page.locator('[data-action="new-package"]').first().click();
    await page.locator('#packageForm [name="name"]').fill('通用资源M2验证包');
    await page.locator('#packageForm [name="category"]').fill('通用资源');
    await page.locator('#packageForm button[type="submit"]').click();
    await page.locator('.workspace').waitFor();

    const up = page.waitForResponse(r => r.url().endsWith('/files') && r.request().method() === 'POST');
    await page.locator('#fileInput').setInputFiles({ name: 'generic.txt', mimeType: 'text/plain', buffer: Buffer.from('表面材质需要低反光涂层', 'utf8') });
    assert.equal((await up).status(), 201);
    await page.waitForFunction(() => !S.uploading && S.assets.some(a => a.filename === 'generic.txt' && !['等待处理', '处理中'].includes(a.processing_status)));
    await page.locator('.v04-editor').waitFor();
    assert((await page.locator('.v04-context-bar').innerText()).includes('中性自适应'));

    await page.locator('[data-add-opt-input="material"]').fill('VIP真空绝热板');
    const patchField = page.waitForResponse(r => r.url().includes('/api/v04/fields/') && r.request().method() === 'PATCH');
    await page.locator('[data-add-opt-btn="material"]').click();
    assert.equal((await patchField).status(), 200);
    await page.locator('[data-opt-val="VIP真空绝热板"].active').waitFor();

    // Open a second package and verify package-scoped isolation in UI
    await page.locator('[data-nav="library"]').first().click();
    await page.locator('[data-action="new-package"]').first().click();
    await page.locator('#packageForm [name="name"]').fill('对照组包B');
    await page.locator('#packageForm button[type="submit"]').click();
    await page.locator('.workspace').waitFor();
    const upB = page.waitForResponse(r => r.url().endsWith('/files') && r.request().method() === 'POST');
    await page.locator('#fileInput').setInputFiles({ name: 'b.txt', mimeType: 'text/plain', buffer: Buffer.from('B包文件', 'utf8') });
    assert.equal((await upB).status(), 201);
    await page.locator('.v04-editor').waitFor();
    assert.equal(await page.locator('[data-opt-val="VIP真空绝热板"]').count(), 0);

    assert.deepEqual(errors, []);
    console.log(JSON.stringify({ ok: true, checks: ['neutral profile active', 'VIP material added & selected', 'package B isolated'] }));
  } finally {
    await browser.close();
  }
})().catch(err => { console.error(err); process.exitCode = 1; });
