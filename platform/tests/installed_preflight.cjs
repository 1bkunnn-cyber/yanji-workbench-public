'use strict';
// Run only against an installer sandbox whose data identity is supplied explicitly.
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const path = require('node:path');
const crypto = require('node:crypto');
const {execFileSync} = require('node:child_process');
(async () => {
  const root = process.env.INSTALL_SANDBOX;
  assert(root && root.includes('package-install-smoke'));
  const data = path.resolve(root, 'profile/YanjiWorkbench/data');
  const base = 'http://127.0.0.1:8898';
  const marker = crypto.createHash('sha256').update(data.toLowerCase()).digest('hex');
  assert.equal((await (await fetch(base+'/api/desktop-instance')).json()).instance, marker);
  const browser = await chromium.launch({headless:true, executablePath:process.env.EDGE_PATH});
  const page = await browser.newPage();
  const external=[], errors=[];
  page.on('pageerror', e=>{errors.push(e.message);console.error(e.stack);});
  await page.route('**/*', route=>{
    const u=new URL(route.request().url());
    if(['http:','https:'].includes(u.protocol)&&u.hostname!=='127.0.0.1') {external.push(u.href);return route.abort();}
    return route.continue();
  });
  try {
    await page.goto(base, {waitUntil:'networkidle'});
    if(process.env.VERIFY_RESTART==='1') {
      await page.getByText('安装版离线持久化演练', {exact:true}).first().click();
      await page.locator('.workspace').waitFor();
      await page.locator('[data-open-asset]').first().click();
      await page.locator('#v04DocStream [data-doc-page]').first().waitFor();
    } else {
      assert.equal(await page.locator('[data-open-package]').count(),0);
      await page.locator('[data-action="new-package"]').first().click();
      await page.locator('#packageForm [name="name"]').fill('安装版离线持久化演练');
      await page.locator('#packageForm button[type="submit"]').click();
      await page.locator('.workspace').waitFor();
      const uploaded=page.waitForResponse(r=>r.url().endsWith('/files')&&r.request().method()==='POST');
      await page.locator('#fileInput').setInputFiles(process.env.TEST_PDF);
      assert.equal((await uploaded).status(),201);
      await page.waitForFunction(()=>!S.uploading && S.assets.some(a=>a.filename.endsWith('.pdf')&&!['等待处理','处理中'].includes(a.processing_status)),null,{timeout:60000});
      await page.locator('[data-open-asset]').first().click();
      await page.locator('#v04DocStream [data-doc-page]').first().waitFor({timeout:60000});
    }
    // Reopening while PDF.js is still reading must not leak worker rejections.
    for(let i=0;i<5;i++) {
      await page.locator('[data-open-asset]').first().click();
      await page.locator('#v04DocStream [data-doc-page]').first().waitFor();
    }
    await page.waitForFunction(()=>document.querySelector('.doc-badge')?.textContent.includes('PDF页图阅览（无原生正文）'),null,{timeout:60000});
    await page.locator('[data-w-action="export-dialog"]').click();
    await page.locator('#v04ExpSummary[data-ready="1"]').waitFor();
    const downloadEvent=page.waitForEvent('download');
    await page.locator('#v04ExportForm button[type="submit"]').click();
    const download=await downloadEvent;assert.equal(await download.failure(),null);
    const delivered=path.join(root,'installed-delivery.zip');await download.saveAs(delivered);
    const validation=JSON.parse(execFileSync(process.env.TEST_PYTHON||'D:/Anaconda/python.exe',['-X','utf8','scripts/validate_delivery.py',delivered],{encoding:'utf8'}));
    assert(validation.valid);
    assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
    await page.screenshot({path:path.join(root,process.env.VERIFY_RESTART==='1'?'restart.png':'first-run.png')});
    const report={passed:true,phase:process.env.VERIFY_RESTART==='1'?'restart':'first-run',data,delivery_validation:validation,external_requests:external,page_errors:errors};
    await fs.writeFile(path.join(root,report.phase+'.json'),JSON.stringify(report,null,2));
    console.log(report);
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
