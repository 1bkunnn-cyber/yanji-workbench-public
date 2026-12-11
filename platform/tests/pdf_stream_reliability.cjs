'use strict';
// Exercise the real large PDF without modifying the prepared acceptance library.
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs/promises');
const path=require('node:path');
const crypto=require('node:crypto');
(async()=>{
  const manifestPath=process.env.UAT_MANIFEST;
  const manifest=JSON.parse(await fs.readFile(manifestPath,'utf8'));
  assert.equal(manifest.purpose,'user-acceptance');
  const base=process.env.UAT_BASE_URL||'http://127.0.0.1:8892';
  assert(new URL(base).hostname==='127.0.0.1'&&['8892','8895'].includes(new URL(base).port));
  const pdf=manifest.files.find(f=>path.basename(f.path)==='设计报告.pdf');assert(pdf);
  const bytes=Buffer.from(await(await fetch(`${base}/api/assets/${pdf.asset_id}/document-pdf`)).arrayBuffer());
  assert.equal(crypto.createHash('sha256').update(bytes).digest('hex'),pdf.sha256);
  const browser=await chromium.launch({headless:true,executablePath:process.env.EDGE_PATH});
  const report={passed:false,source_sha256:pdf.sha256,bytes:bytes.length,runs:[],errors:[],range_requests:[]};
  const repetitions=Number(process.env.PDF_REPETITIONS||8);assert(Number.isInteger(repetitions)&&repetitions>=1&&repetitions<=64);
  try{
    for(const intercepted of [false,true]){
      const page=await browser.newPage();
      page.on('pageerror',e=>report.errors.push(e.message));
      page.on('requestfailed',r=>{if(r.url().endsWith('/document-pdf'))report.errors.push(r.failure()?.errorText)});
      page.on('request',r=>{if(r.url().endsWith('/document-pdf')&&r.headers().range)report.range_requests.push(r.headers().range)});
      await page.route('**/*',route=>{
        const u=new URL(route.request().url());
        if(['http:','https:'].includes(u.protocol)&&u.hostname!=='127.0.0.1')return route.abort();
        return intercepted?route.continue():route.fallback();
      });
      // Remove interception in the direct comparison while retaining local-only CSP.
      if(!intercepted)await page.unroute('**/*');
      await page.goto(base);await page.locator(`[data-open-package="${manifest.real_package_id}"]`).click();await page.locator('.workspace').waitFor();
      for(let i=0;i<repetitions;i++){
        await page.locator('#fileSearch').fill('设计报告.pdf');await page.locator('[data-open-asset]').first().click();
        await page.waitForFunction(id=>S.detail?.asset.id===id&&document.querySelector('#annotationPane')?.dataset.assetId===id,pdf.asset_id);
        await page.getByText('PDF页图阅览（无原生正文）',{exact:true}).waitFor();
        assert.equal(await page.locator('#v04DocStream canvas').count(),22);
        await page.locator('#v04DocPageSelect').selectOption('9');await page.locator('[data-doc-zoom="in"]').click();
        await page.waitForFunction(()=>document.querySelector('#v04DocScale')?.textContent==='150%');
        assert.equal(await page.locator('#v04DocPageSelect').inputValue(),'9');
        await page.locator('#v04EnterAnnotateBtn').click();await page.locator('#v04CanvasHost[data-ready="1"]').waitFor();
        await page.locator('#fileSearch').fill('方案2-正视图.jpg');await page.locator('[data-open-asset]').first().click();
        await page.waitForFunction(()=>S.detail?.asset.filename==='方案2-正视图.jpg');
        await page.waitForFunction(()=>S.detail?.asset.filename==='方案2-正视图.jpg'&&document.querySelector('#annotationPane')?.dataset.assetId===S.detail.asset.id);
        report.runs.push({intercepted,iteration:i,passed:true});
      }
      await page.close();
    }
    assert.deepEqual(report.errors,[]);assert.deepEqual(report.range_requests,[]);report.passed=true;
  }catch(error){report.failure=error.message;throw error;}finally{
    await browser.close();
    await fs.writeFile(path.join(path.dirname(manifestPath),'pdf-stream-reliability.json'),JSON.stringify(report,null,2));
  }
  console.log(JSON.stringify({passed:report.passed,runs:report.runs.length,errors:report.errors}));
})().catch(e=>{console.error(e);process.exitCode=1;});
