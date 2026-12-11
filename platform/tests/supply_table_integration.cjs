'use strict';
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
(async () => {
  const browser = await chromium.launch({ headless: true, executablePath: process.env.EDGE_PATH });
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  try {
    await page.goto(require('./isolated_base.cjs')());
    await page.evaluate(async () => {
      const host = document.createElement('div'); host.id = 'table-test'; host.style.cssText = 'position:fixed;inset:0;background:white;z-index:9999'; document.body.append(host);
      const sheets = [{ sheet_id: 'sheet-0', name: '参数表', header_row: 1, raw_row_indices: [2,4,7,9], headers: ['部件','值','单位','条件'], rows: [['Z部件',0,'mm','20℃'],['A部件','=1+1','mm','40℃']], raw_rows: [['说明'],['部件','值','单位','条件'],['Z部件',0,'mm','20℃'],['A部件','=1+1','mm','40℃']], cell_formulas: { '9:1': '=1+1' } }, { sheet_id: 'sheet-1', name: '其他表', header_row: 0, raw_row_indices: [0,1], headers:['部件'], rows:[['另一部件']], raw_rows:[['部件'],['另一部件']] }];
      window.tableSelections = [];
      window.tableTool = await YanjiSupply.tools.table.mount(host, { asset: { id: 'fixture' }, detail: { table_data: sheets } }, { onSelect: selection => tableSelections.push(selection) });
    });
    await page.locator('#v04TabulatorHost .tabulator-row').first().waitFor();
    await page.locator('.tabulator-col[tabulator-field="c0"] .tabulator-col-title').click();
    await page.locator('.tabulator-col[tabulator-field="c0"] input').fill('A部件');
    await page.locator('.tabulator-col[tabulator-field="c0"] input').press('End');
    await page.waitForFunction(() => Tabulator.findTable('#v04TabulatorHost')[0].getData('active').length === 1);
    await page.locator('.tabulator-row', { hasText: 'A部件' }).locator('button').click();
    await page.waitForFunction(() => tableSelections.length === 1);
    assert.equal(await page.evaluate(() => tableSelections.at(-1).locator.raw_row_index), 9);
    await page.evaluate(() => tableTool.locate({ sheet_id: 'sheet-0', raw_row_index: 7 }));
    await page.locator('.tabulator-row.tabulator-selected button').click();
    assert.match(await page.evaluate(() => tableSelections.at(-1).quote), /值:0/);
    await page.evaluate(() => tableTool.locate({ sheet_id: 'sheet-1', raw_row_index: 1 }));
    await page.locator('.tabulator-row.tabulator-selected button').click();
    assert.equal(await page.evaluate(() => tableSelections.at(-1).locator.sheet_id), 'sheet-1');
    assert.equal(await page.evaluate(() => tableSelections.at(-1).locator.raw_row_index), 1);
    await page.evaluate(() => tableTool.dispose());
    console.log(JSON.stringify({ ok: true, checks: ['sort/filter retain source row', 'locator clears filters and selects raw row', 'zero value preserved', 'multi-sheet locator'] }));
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
