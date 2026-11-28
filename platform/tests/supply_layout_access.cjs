/* Essential workspace controls must remain visible and clickable at common window widths. */
const { chromium } = require('playwright');
const assert = require('node:assert/strict');

(async () => {
  const base = process.env.TEST_BASE_URL || 'http://127.0.0.1:8891';
  const url = new URL(base);
  assert(url.hostname === '127.0.0.1' && url.port === '8891', 'Use the isolated service');
  const browser = await chromium.launch({ headless: true, executablePath: process.env.EDGE_PATH });
  const page = await browser.newPage();
  try {
    await page.goto(base, { waitUntil: 'networkidle' });
    await page.locator('.package-card', { hasText: '示例冰箱设计资料' }).first().click();
    await page.locator('.v04-editor').waitFor();
    for (const width of [1440, 1280, 1100, 1024]) {
      await page.setViewportSize({ width, height: 900 });
      for (const entry of ['files', 'objects', 'delivery']) {
        await page.locator(`[data-v04-entry="${entry}"]`).click();
      }
      await page.locator('[data-v04-entry="files"]').click();
      await page.locator('.v04-editor').waitFor();
      const dims = await page.locator('.v04-obj-create').evaluate(el => ({
        content: el.scrollWidth, available: el.clientWidth,
        button: el.querySelector('button').getBoundingClientRect().toJSON(),
        pane: el.closest('.v04-editor').getBoundingClientRect().toJSON(),
      }));
      assert(dims.content <= dims.available + 1, `Object controls overflow at ${width}px`);
      assert(dims.button.right <= dims.pane.right + 1, `Create button is clipped at ${width}px`);
      console.log(`PASS workspace controls ${width}px`);
    }
  } finally { await browser.close(); }
})().catch(err => { console.error(err); process.exitCode = 1; });
