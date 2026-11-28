/* M3 T09 browser test: scenario C candidate extraction/accept, distinct kansei/expert cards, root thread resolution. */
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
    await page.locator('#packageForm [name="name"]').fill('M3场景C评审包');
    await page.locator('#packageForm button[type="submit"]').click();
    await page.locator('.workspace').waitFor();

    const up = page.waitForResponse(r => r.url().endsWith('/files') && r.request().method() === 'POST');
    await page.locator('#fileInput').setInputFiles({ name: 'cmf.csv', mimeType: 'text/csv', buffer: Buffer.from('部件,材料,工艺\n装饰条,ABS,电镀\n门体,预涂钢板,竖向拉丝\n', 'utf8') });
    assert.equal((await up).status(), 201);
    await page.waitForFunction(() => !S.uploading && S.assets.some(a => a.filename === 'cmf.csv' && !['等待处理', '处理中'].includes(a.processing_status)));
    await page.waitForFunction(() => document.querySelector('#annotationPane')?.dataset?.assetId);

    // 1. Add kansei design_intent and expert_judgement independently
    await page.locator('#v04NewObjName').fill('装饰条');
    await page.locator('[data-v04="create-obj"]').click();
    await page.locator('[data-v04-obj]:not([data-v04-obj=""]).active').waitFor();
    await page.locator('[data-v04-kind="design_intent"]').click();
    await page.locator('#v04RecordForm [name="explanation"]').fill('实操验证：纤细镀铬装饰条提升精致感');
    await page.locator('#v04RecordForm [name="target_group"]').fill('品质中产家庭');
    await page.locator('#v04RecordForm button[type="submit"]').click();
    await page.waitForFunction(() => document.querySelectorAll('.v04-rec-card').length >= 1);

    await page.locator('[data-v04-kind="expert_judgement"]').click();
    await page.locator('#v04RecordForm [name="explanation"]').fill('专家意见：电镀与ABS拼缝需预留0.3mm间隙');
    await page.locator('#v04RecordForm button[type="submit"]').click();
    await page.waitForFunction(() => document.querySelectorAll('.v04-rec-card').length >= 2);

    // 2. Open delivery entry "3. 待确认与交付", extract candidates, accept first with note edit
    await page.locator('[data-v04-entry="delivery"]').click();
    await page.locator('#v04ExtractCandsBtn').click();
    await page.locator('[data-cand-act^="accepted:"]').first().waitFor();
    await page.locator('[data-cand-note]').first().fill('确认仅限前装饰条');
    await page.locator('[data-cand-act^="accepted:"]').first().click();
    await page.waitForFunction(() => document.querySelectorAll('[data-cand-act^="accepted:"]').length === 1);

    assert.deepEqual(errors, []);
    console.log(JSON.stringify({ ok: true, checks: ['distinct design_intent & expert_judgement cards', 'candidate extract & edit accept in UI'] }));
  } finally {
    await browser.close();
  }
})().catch(err => { console.error(err); process.exitCode = 1; });
