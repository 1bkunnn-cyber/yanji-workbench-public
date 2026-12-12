'use strict';
// Real browser bytes must match the completed archive, beyond ZIP magic/HTTP 200.
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs/promises');
const path=require('node:path');
const crypto=require('node:crypto');
const {execFileSync}=require('node:child_process');
const sha=b=>crypto.createHash('sha256').update(b).digest('hex');
(async()=>{
  const manifestPath=process.env.UAT_MANIFEST;
  const manifest=JSON.parse(await fs.readFile(manifestPath,'utf8'));
  assert.equal(manifest.purpose,'user-acceptance');
  const buttonsOnly=process.env.BUTTONS_ONLY==='1';
  const output=path.join(path.dirname(manifestPath),buttonsOnly?'button-downloads':'CRC-investigation');await fs.mkdir(output,{recursive:true});
  const base=process.env.UAT_BASE_URL||'http://127.0.0.1:8892', pid=manifest.real_package_id;
  assert(new URL(base).hostname==='127.0.0.1'&&['8892','8895'].includes(new URL(base).port));
  const token=(await(await fetch(base+'/api/state')).json()).csrf_token;
  const api=async(url,body)=>{
    const r=await fetch(base+url,body?{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-Token':token},body:JSON.stringify(body)}:{});
    assert(r.ok,await r.clone().text());return r.json();
  };
  const originals=process.env.INCLUDE_ORIGINALS==='1';
  const preview=await api(`/api/v04/packages/${pid}/export-preview`,{scope:'all',originals,dependency_mode:'include'});
  const built=await api(`/api/v04/packages/${pid}/export`,{preview_id:preview.preview_id,snapshot_revision:preview.snapshot_revision});
  const exportPath=path.join(path.dirname(manifestPath),'data/exports',`v04-${pid.slice(0,8)}-${built.export_id.slice(0,10)}.zip`);
  const source=await fs.readFile(exportPath);
  const report={export_id:built.export_id,originals,buttonsOnly,source_sha256:sha(source),source_size:source.length,downloads:[]};
  const browser=await chromium.launch({headless:true,executablePath:process.env.EDGE_PATH,args:['--log-net-log='+path.join(output,'netlog.json'),...(process.env.TRACE_DOWNLOAD==='1'?['--net-log-capture-mode=Everything']:[])]});
  try{
    const repetitions=Number(process.env.DOWNLOAD_REPETITIONS||3);assert(repetitions>=1&&repetitions<=12);
    for(let i=0;i<repetitions;i++){
      const intercepted=buttonsOnly ? i%2===1 : i%4>=2, button=buttonsOnly || i%2===1;
      const page=await browser.newPage({acceptDownloads:true});
      page.on('requestfailed',r=>console.log('REQUEST FAILED',r.url(),r.failure()?.errorText));
      if(intercepted)await page.route('**/*',r=>r.continue());
      // Direct URLs start in a blank tab. Loading the library first and instantly
      // navigating away cancels unrelated preview responses and tests browser
      // navigation cancellation instead of the archive download.
      if(button){await page.goto(base);await page.waitForFunction(()=>typeof S!=='undefined'&&S.data?.packages);await page.waitForLoadState('networkidle');}
      if(button)await page.evaluate(url=>{const b=document.createElement('button');b.id='integrity-download';b.textContent='下载完整性验证';b.style='position:fixed;top:10px;right:10px;z-index:99999';b.onclick=()=>triggerDownload(url);document.body.append(b);},built.download_url);
      const event=page.waitForEvent('download',{timeout:10000});event.catch(()=>{});
      try {
      if(button)await page.locator('#integrity-download').click();
      else await page.goto(base+built.download_url).catch(e=>{if(!e.message.includes('ERR_ABORTED')&&!e.message.includes('Download is starting'))throw e;});
      const download=await event;
      assert.equal(await download.failure(),null);
      const file=path.join(output,`${built.export_id.slice(0,8)}-${i}-${intercepted?'routed':'direct'}.zip`);await download.saveAs(file);
      const bytes=await fs.readFile(file);
      const entry={file,intercepted,button,size:bytes.length,sha256:sha(bytes),matches:source.equals(bytes)};
      if(!entry.matches){entry.first_difference=bytes.findIndex((b,i)=>b!==source[i]);entry.differences=bytes.reduce((n,b,i)=>n+(b!==source[i]?1:0),0);}
      try{entry.validation=JSON.parse(execFileSync(process.env.TEST_PYTHON||'D:/Anaconda/python.exe',['-X','utf8','scripts/validate_delivery.py',file],{encoding:'utf8'}));}catch(e){entry.validation={valid:false,details:String(e.stdout)};}
      report.downloads.push(entry);console.log(entry);
      }catch(e){report.downloads.push({intercepted,button,matches:false,error:e.message});console.error('DOWNLOAD FAILED',intercepted,button,e.message);}
      await page.close();
    }
    const direct=Buffer.from(await(await fetch(base+built.download_url)).arrayBuffer());
    report.node_fetch_matches=source.equals(direct);
    report.passed=report.downloads.every(d=>d.matches&&d.validation?.valid)&&report.node_fetch_matches;
    await fs.writeFile(path.join(output,originals?'download-integrity-originals.json':'download-integrity.json'),JSON.stringify(report,null,2));
    assert(report.passed,'Browser/HTTP download differs from server archive');
  }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
