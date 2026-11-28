const { chromium } = require('playwright');
const assert = require('node:assert/strict');

(async () => {
  const base = process.env.TEST_BASE_URL || 'http://127.0.0.1:8891';
  assert.equal(new URL(base).port, '8891');
  const browser = await chromium.launch({ headless: true, executablePath: process.env.EDGE_PATH });
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  try {
    await page.goto(base, { waitUntil: 'networkidle' });
    await page.locator('[data-action="new-package"]').first().click();
    await page.locator('#packageForm [name="name"]').fill('V05隔离验收');
    await page.locator('#packageForm button[type="submit"]').click();
    await page.locator('.workspace').waitFor();
    assert.match(await page.locator('.package-summary').innerText(), /文件级标注/);
    for (const name of ['input.txt', 'design.txt']) {
      const response = page.waitForResponse(r => r.url().endsWith('/files') && r.request().method() === 'POST');
      await page.locator('#fileInput').setInputFiles({ name, mimeType: 'text/plain', buffer: Buffer.from('测试资料') });
      assert.equal((await response).status(), 201);
      await page.waitForFunction(n => !S.uploading && S.assets.some(a => a.filename === n && !['等待处理','处理中'].includes(a.processing_status)), name);
    }
    await page.locator('#fileSearch').fill('input.txt');
    await page.locator('[data-open-asset]').first().click();
    await page.locator('.v04-editor').waitFor();
    await page.locator('details:has(#v05ProgressForm) summary').click();
    await page.locator('#v05ProgressForm [name="inventory"]').selectOption('checked');
    await page.locator('#v05ProgressForm [name="readability"]').selectOption('readable');
    await page.locator('#v05ProgressForm button').click();
    await page.getByText('资料状态已保存', { exact: true }).waitFor();
    await page.locator('[data-v04-kind="requirement"]').click();
    await page.locator('#v04RecordForm [name="summary"]').fill('底部抽屉');
    await page.locator('#v04RecordForm button[type="submit"]').click();
    await page.locator('[data-v04-correct]').first().click();
    await page.locator('[data-v04-correction] [name="corrected"]').fill('底部通宽');
    await page.locator('[data-v04-correction] [name="reason"]').fill('复核原文');
    await page.locator('[data-v04-correction] button[type="submit"]').click();
    await page.getByText('底部通宽', { exact: true }).waitFor();
    await page.locator('[data-v04-history]').first().click();
    await page.getByText('复核原文', { exact: false }).first().waitFor();
    await page.locator('[data-v04-entry="delivery"]').click();
    await page.locator('#v05RelationForm [name="from_asset_id"]').selectOption({ label: 'input.txt · V1' });
    await page.locator('#v05RelationForm [name="to_asset_id"]').selectOption({ label: 'design.txt · V1' });
    await page.locator('#v05RelationForm [name="note"]').fill('版本待确认');
    await page.locator('#v05RelationForm button[type="submit"]').click();
    await page.getByText('版本待确认', { exact: false }).waitFor();
    await page.locator('[data-v05-confirm-relation]').click();
    await page.getByText(/已确认/).first().waitFor();
    assert.deepEqual(errors, []);
    console.log(JSON.stringify({ ok: true, checks: ['correction', 'history', 'relation', 'confirmation'] }));
  } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exitCode = 1; });
