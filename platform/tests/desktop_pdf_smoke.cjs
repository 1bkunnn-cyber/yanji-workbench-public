/* Exercise PDF processing inside the installed application against an isolated data directory. */
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');

(async () => {
  const base = process.env.TEST_BASE_URL || 'http://127.0.0.1:8891';
  const url = new URL(base);
  assert(url.hostname === '127.0.0.1' && url.port === '8891', 'Use the isolated service');
  assert(process.env.TEST_PDF && fs.existsSync(process.env.TEST_PDF), 'TEST_PDF fixture is required');
  const browser = await chromium.launch({ headless: true, executablePath: process.env.EDGE_PATH });
  const page = await browser.newPage({ viewport: { width: 1280, height: 820 } });
  try {
    await page.goto(base, { waitUntil: 'networkidle' });
    await page.locator('[data-action="new-package"]').first().click();
    await page.locator('#packageForm [name="name"]').fill('安装版 PDF 测试');
    await page.locator('#packageForm button[type="submit"]').click();
    await page.locator('.workspace').waitFor();
    const uploaded = page.waitForResponse(r => r.url().endsWith('/files') && r.request().method() === 'POST');
    await page.locator('#fileInput').setInputFiles(process.env.TEST_PDF);
    assert.equal((await uploaded).status(), 201);
    await page.waitForFunction(() => !S.uploading && S.assets.some(a => a.filename.endsWith('.pdf') && !['等待处理', '处理中'].includes(a.processing_status)), null, { timeout: 60000 });
    await page.locator('[data-open-asset]').first().click();
    await page.locator('#v04DocStream [data-doc-page]').first().waitFor({ timeout: 60000 });
    const content = await page.locator('#v04DocStream').innerText();
    assert.match(content, /第 1 页/);
    console.log('PASS installed PDF import and document preview');
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
