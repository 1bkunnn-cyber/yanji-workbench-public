/* V0.6 Playwright E2E: multi-param + CMF + full edit, DFM/verification forms, object relations, LLM dialog, and research IAA panel. */
const { chromium } = require('playwright');
const assert = require('node:assert/strict');

(async () => {
  const base = require('./isolated_base.cjs')();
  const browser = await chromium.launch({ headless: true, executablePath: process.env.EDGE_PATH });
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  try {
    await page.goto(base, { waitUntil: 'networkidle' });
    // 1. Verify Research IAA panel on Data Overview
    await page.locator('[data-nav="data"]').click();
    await page.locator('#v06ResearchZipInput').waitFor();
    assert(await page.locator('[data-v06-iaa="compare"]').isVisible(), 'IAA compare button visible');

    // 2. Open package workbench
    await page.locator('[data-nav="library"]').click();
    await page.locator('.package-card').first().click();
    await page.locator('.v04-editor').waitFor();

    // Create two objects for semantic relation test
    await page.fill('#v04NewObjName', '门板组件');
    await page.click('[data-v04="create-obj"]');
    await page.locator('[data-v04-obj]', { hasText: '门板组件' }).waitFor();
    await page.fill('#v04NewObjName', '拉丝不锈钢料');
    await page.click('[data-v04="create-obj"]');
    await page.locator('[data-v04-obj]', { hasText: '拉丝不锈钢料' }).waitFor();

    // 3. Multi-param + CMF color + full-field inline edit
    await page.click('[data-v04-kind="property"]');
    await page.fill('#v04RecordForm input[name="color_name"]', '星云灰');
    await page.fill('#v04RecordForm input[name="color_code"]', '#2A2F35');
    await page.fill('#v04RecordForm input[name="param_name"]', '壁厚');
    await page.fill('#v04RecordForm input[name="param_value"]', '1.6');
    await page.click('[data-v06-add-param]');
    await page.fill('[data-ep-field="name"][data-ep-idx="0"]', '拔模斜度');
    await page.fill('[data-ep-field="value"][data-ep-idx="0"]', '1.5');
    await page.click('#v04RecordForm button[type="submit"]');
    await page.locator('.v04-rec-card', { hasText: '拔模斜度:1.5' }).waitFor();

    // Full-field inline edit
    await page.locator('.v04-rec-card [data-v06-edit-rec]').first().click();
    await page.fill('[data-v06-full-edit] input[name="color_code"]', '#1F2429');
    await page.fill('[data-v06-full-edit] input[name="reason"]', '核对色卡修正');
    await page.click('[data-v06-full-edit] button[type="submit"]');
    await page.locator('.v04-rec-card', { hasText: '#1F2429' }).waitFor();

    // 4. Manufacturing constraint & Engineering verification forms
    await page.click('[data-v04-kind="manufacturing_constraint"]');
    await page.fill('#v04RecordForm input[name="limit_spec"]', '筋厚≤0.6T');
    await page.click('#v04RecordForm button[type="submit"]');
    await page.locator('.v04-rec-card', { hasText: '筋厚≤0.6T' }).waitFor();

    await page.click('[data-v04-kind="engineering_verification"]');
    await page.fill('#v04RecordForm input[name="measured_value"]', '间隙2.4mm');
    await page.click('#v04RecordForm button[type="submit"]');
    await page.locator('.v04-rec-card', { hasText: '间隙2.4mm' }).waitFor();

    // 5. Object-level semantic relation in Entry 2
    await page.click('[data-v04-entry="objects"]');
    await page.locator('#v06ObjRelationForm').waitFor();
    const opts = await page.locator('#v06ObjRelationForm select[name="source_object_id"] option').evaluateAll(els => els.map(e => e.value).filter(Boolean));
    await page.selectOption('#v06ObjRelationForm select[name="source_object_id"]', opts[0]);
    await page.selectOption('#v06ObjRelationForm select[name="relation_type"]', 'uses');
    await page.selectOption('#v06ObjRelationForm select[name="target_object_id"]', opts[1]);
    await page.fill('#v06ObjRelationForm input[name="note"]', '门板采用拉丝不锈钢料');
    await page.click('#v06ObjRelationForm button[type="submit"]');
    await page.locator('[data-v06-confirm-objrel]').first().click();

    // 6. Local LLM config dialog in Entry 3
    await page.click('[data-v04-entry="delivery"]');
    await page.locator('details:has(#v06LlmConfigBtn) summary').click();
    await page.locator('#v06LlmConfigBtn').click();
    await page.locator('#v06LlmForm').waitFor();
    await page.click('#v06LlmDialog [data-close="v06LlmDialog"]');

    console.log(JSON.stringify({ ok: true, checks: ['iaa_panel', 'multi_param_cmf_full_edit', 'dfm_and_verification', 'object_relations', 'llm_dialog'] }));
  } finally {
    await browser.close();
  }
})().catch(err => { console.error(err); process.exitCode = 1; });
