'use strict';
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const path = require('node:path');
const { execFileSync } = require('node:child_process');
(async () => {
  const manifestPath=process.env.UAT_MANIFEST;
  assert(manifestPath);
  const manifest=JSON.parse(await fs.readFile(manifestPath,'utf8'));
  assert.equal(manifest.purpose,'user-acceptance');
  const output=path.join(path.dirname(manifestPath),'代理验收结果');await fs.mkdir(output,{recursive:true});
  const base=process.env.UAT_BASE_URL||'http://127.0.0.1:8892';
  assert(new URL(base).hostname==='127.0.0.1'&&['8892','8895'].includes(new URL(base).port));
  const browser=await chromium.launch({headless:true,executablePath:process.env.EDGE_PATH});
  const page=await browser.newPage({viewport:{width:1440,height:900},acceptDownloads:true});
  const errors=[],remote=[];
  const report={kind:'代理操作验收',approval:'awaiting user confirmation',target_version:'0.6.3',cases:[]};
  if (process.env.RESUME_UAT==='1') {
    const prior=JSON.parse(await fs.readFile(path.join(output,'代理UAT结果.json'),'utf8'));
    report.cases=prior.cases.filter(item=>item.passed);
  }
  page.on('pageerror',e=>errors.push(e.message));
  page.on('requestfailed',request=>console.log('REQUEST FAILED',request.url(),request.failure()?.errorText));
  await page.route('**/*',route=>{
    const u=new URL(route.request().url());
    if (['http:','https:'].includes(u.protocol)&&u.hostname!=='127.0.0.1'){remote.push(u.origin);return route.abort();}
    return route.continue();
  });
  const check=async(id,title,fn)=>{
    if (report.cases.some(item=>item.id===id&&item.passed)) { console.log('RETAIN PASS',id);return; }
    const start=Date.now();
    try{await fn();report.cases.push({id,title,passed:true,seconds:(Date.now()-start)/1000});console.log('PASS',id,title);}
    catch(e){report.cases.push({id,title,passed:false,error:e.message});await page.screenshot({path:path.join(output,id+'-failed.png')});throw e;}
  };
  const openPackage=async pid=>{await page.goto(base);await page.locator(`[data-open-package="${pid}"]`).click();await page.locator('.workspace').waitFor();};
  const open=async name=>{await page.locator('#fileSearch').fill(name);await page.locator('[data-open-asset]').first().click();await page.waitForFunction(n=>S.detail?.asset.filename===n&&document.querySelector('#annotationPane')?.dataset.assetId===S.detail.asset.id,name);};
  const save=async()=>{const response=page.waitForResponse(r=>r.url().includes('/api/v04/packages/')&&r.url().endsWith('/records')&&r.request().method()==='POST');await page.locator('#v04RecordForm button[type="submit"]').click();const r=await response;assert.equal(r.status(),201);return (await r.json()).record;};
  const draw=async()=>{await page.locator('#v04CanvasHost[data-ready="1"]').waitFor();await page.locator('[data-v04-tool="rect"]').click();const b=await page.locator('#v04CanvasHost').boundingBox();await page.mouse.move(b.x+b.width*.35,b.y+b.height*.35);await page.mouse.down();await page.mouse.move(b.x+b.width*.65,b.y+b.height*.65,{steps:8});await page.mouse.up();await page.locator('.v04-selection-banner').waitFor();};
  const exportZip=async(name,scope)=>{await page.locator('[data-w-action="export-dialog"]').click();await page.locator('#v04ExpSummary[data-ready="1"]').waitFor();if(scope)await page.locator('#v04ExpScope').selectOption(scope);await page.locator('#v04ExpOrig').uncheck();await page.waitForFunction(()=>document.querySelector('#v04ExpSummary')?.dataset.ready==='1'&&!document.querySelector('#v04ExpOrig').checked);const download=page.waitForEvent('download',{timeout:60000});await page.locator('#v04ExportForm button[type="submit"]').click();const file=await download;assert.equal(await file.failure(),null);const saved=path.join(output,name);await file.saveAs(saved);const validation=JSON.parse(execFileSync(process.env.TEST_PYTHON||'D:/Anaconda/python.exe',['-X','utf8','scripts/validate_delivery.py',saved],{encoding:'utf8'}));assert(validation.valid);await fs.writeFile(saved+'.validation.json',JSON.stringify(validation,null,2));};
  let oid,property,requirement,evidence,pid=manifest.real_package_id;
  try{
    if (process.env.RESUME_UAT==='1') {
      await openPackage(pid);
      const existing=await page.evaluate(async pid=>({objects:(await YanjiSupply.api.listObjects(pid)).objects,records:(await YanjiSupply.api.listRecords(pid)).records,evidence:(await YanjiSupply.api.listEvidence(pid)).evidence}),pid);
      oid=existing.objects.find(o=>o.name==='代理UAT-门板')?.id;
      property=existing.records.find(r=>r.record_kind==='property');requirement=existing.records.find(r=>r.record_kind==='requirement');
      evidence=existing.evidence.find(e=>e.id===requirement?.evidence_ids[0]);
      if(report.cases.some(c=>c.id==='UAT-08')) {pid=manifest.fixture_package_id;await openPackage(pid);await open('构造-多表参数.xlsx');}
      else {await open(report.cases.some(c=>c.id==='UAT-04')?'海尔多门冰箱-设计输入.pptx':'方案2-正视图.jpg');if(oid)await page.locator(`[data-v04-obj="${oid}"]`).click();}
    }
    await check('UAT-01','真实资料准备、原件数量和空白业务记录',async()=>{
      await openPackage(pid);
      assert.equal(await page.evaluate(()=>S.assets.length),95);
      const counts=await page.evaluate(async pid=>({objects:(await YanjiSupply.api.listObjects(pid)).objects.length,records:(await YanjiSupply.api.listRecords(pid)).records.length}),pid);
      assert.deepEqual(counts,{objects:0,records:0});
    });
    await check('UAT-02','创建对象、真实效果图圈画和保存',async()=>{
      await open('方案2-正视图.jpg');await page.locator('#v04NewObjName').fill('代理UAT-门板');await page.locator('[data-v04="create-obj"]').click();await page.locator('[data-v04-obj]:not([data-v04-obj=""]).active').waitFor();
      oid=await page.locator('[data-v04-obj]:not([data-v04-obj=""]).active').getAttribute('data-v04-obj');
      await draw();await page.locator('[data-v04-kind="expert_judgement"]').click();await page.locator('[name="explanation"]').fill('代理UAT：仅验证原图门板定位与记录保存，不作为量产结论');const record=await save();assert.equal(record.object_id,oid);assert.equal(record.review_state,'unreviewed');assert.equal(record.evidence_ids.length,1);
      await page.screenshot({path:path.join(output,'真实图像圈画.png')});
    });
    await check('UAT-03','扫描报告原页、缩放和≤2mm原值单位条件',async()=>{
      await open('设计报告.pdf');await page.getByText('PDF页图阅览（无原生正文）',{exact:true}).waitFor();await page.locator('#v04DocPageSelect').selectOption('9');await page.locator('[data-doc-zoom="in"]').click();await page.waitForFunction(()=>document.querySelector('#v04DocScale')?.textContent==='150%');assert.equal(await page.locator('#v04DocPageSelect').inputValue(),'9');
      await page.locator('#v04EnterAnnotateBtn').click();await draw();await page.locator('[data-v04-kind="property"]').click();await page.locator('[data-v06-add-param]').click();await page.locator('[data-ep-field="name"]').fill('平嵌缝设计目标');await page.locator('[data-ep-field="value"]').fill('≤2');await page.locator('[data-ep-field="condition"]').fill('原报告第9页设计目标，非实测');await page.locator('[name="source_kind"]').selectOption('document');await page.locator('#v04RecordForm [name="note"]').fill('代理UAT原值保真核对；原页为依据');property=await save();assert.equal(property.object_id,oid);assert.deepEqual(property.content.params,[{name:'平嵌缝设计目标',value:'≤2',unit:'mm',condition:'原报告第9页设计目标，非实测'}]);
    });
    await check('UAT-04','同一对象保存原生Office摘录并精确回查',async()=>{
      await open('海尔多门冰箱-设计输入.pptx');await page.locator('#v04DocStream .textLayer span').first().waitFor();
      await page.evaluate(()=>{const el=[...document.querySelectorAll('#v04DocStream .textLayer span')].find(e=>e.textContent.trim().length>2);const r=document.createRange();r.selectNodeContents(el);const s=window.getSelection();s.removeAllRanges();s.addRange(r);el.dispatchEvent(new MouseEvent('mouseup',{bubbles:true}));});
      await page.locator('[data-doc-excerpt="select"]').click();await page.locator('[data-v04-kind="requirement"]').click();await page.locator('[name="summary"]').fill('代理UAT：原生设计输入摘录核对');await page.locator('[name="applicability_note"]').fill('只核对本设计输入的原文定位');await page.locator('[name="source_kind"]').selectOption('document');requirement=await save();assert.equal(requirement.object_id,oid);
      evidence=await page.evaluate(async x=>(await YanjiSupply.api.listEvidence(x.pid)).evidence.find(e=>e.id===x.id),{pid,id:requirement.evidence_ids[0]});assert(evidence.locator.text_anchor?.exact);
      await page.locator('[data-v04-entry="objects"]').click();await page.locator(`[data-jump-ev="${evidence.id}"]`).click();await page.waitForFunction(exact=>window.getSelection()?.toString()===exact,evidence.locator.text_anchor.exact);
      await page.screenshot({path:path.join(output,'原文精确回查.png')});
    });
    await check('UAT-05','核实、更正、历史保留和重新核实状态',async()=>{
      await page.locator(`[data-v04-confirm="${requirement.id}"]`).click();await page.waitForFunction(id=>document.querySelector(`[data-rec-id="${id}"]`)?.textContent.includes('已核实'),requirement.id);
      await page.locator(`[data-v04-correct="${requirement.id}"]`).click();await page.locator('[data-v04-correction] [name="corrected"]').fill('代理UAT：已复核设计输入原文，保留原定位');await page.locator('[data-v04-correction] [name="reason"]').fill('代理验收：验证更正与旧值保留');await page.locator('[data-v04-correction] button[type="submit"]').click();await page.locator(`[data-rec-id="${requirement.id}"]`,{hasText:'已复核设计输入原文'}).waitFor();
      await page.locator(`[data-v04-history="${requirement.id}"]`).click();await page.getByText('代理验收：验证更正与旧值保留',{exact:false}).first().waitFor();const rec=await page.evaluate(async x=>(await YanjiSupply.api.listRecords(x.pid)).records.find(r=>r.id===x.id),{pid,id:requirement.id});assert.equal(rec.review_state,'unreviewed');
    });
    await check('UAT-06','清点、可读和专业核实分别保存',async()=>{
      await page.locator('details:has(#v05ProgressForm) summary').click();await page.locator('#v05ProgressForm [name="inventory"]').selectOption('checked');await page.locator('#v05ProgressForm [name="readability"]').selectOption('readable');await page.locator('#v05ProgressForm button').click();await page.getByText('资料状态已保存',{exact:true}).waitFor();const progress=await page.evaluate(async pid=>YanjiSupply.api.getPackageProgress(pid),pid);assert.equal(progress.counts.inventory_checked,1);assert.equal(progress.counts.professional_confirmed,0);
    });
    await check('UAT-07','原Blender模型元数据边界',async()=>{await open('冰箱单独模型.blend');assert.equal(await page.locator('#v04Viewer3DHost').count(),0);await page.screenshot({path:path.join(output,'Blender来源边界.png')});});
    await check('UAT-08','真实案例全量与部分范围交付',async()=>{
      await exportZip('真实案例-全量不含原件.zip','all');await open('方案2-正视图.jpg');await exportZip('真实案例-筛选及依赖.zip','filtered');await page.reload();await page.locator('.workspace').waitFor();const records=await page.evaluate(async pid=>(await YanjiSupply.api.listRecords(pid)).records,pid);assert(records.some(r=>r.id===property.id));assert(records.some(r=>r.id===requirement.id));
    });
    pid=manifest.fixture_package_id;
    await check('UAT-09','构造多表表头、排序筛选和原始行引用',async()=>{
      await openPackage(pid);await open('构造-多表参数.xlsx');await page.locator('#v04HeaderRowSelect').selectOption('1');await page.locator('#v04ApplyHeaderBtn').click();await page.locator('.tabulator-col[tabulator-field="c0"] input').fill('A测试件');await page.locator('.tabulator-col[tabulator-field="c0"] input').press('End');await page.locator('.tabulator-row',{hasText:'A测试件'}).locator('button').click();await page.locator('.v04-selection-banner').waitFor();assert.match(await page.locator('.v04-selection-banner').innerText(),/原第4行/);
      await page.locator('[data-v04-sheet-tab="1"]').click();await page.locator('.tabulator-row',{hasText:'另一个测试件'}).waitFor();await page.locator('[data-v04-sheet-tab="0"]').click();
    });
    await check('UAT-10','映射0、公式、单位及条件后生成待确认候选',async()=>{
      await page.locator('.v06-batch-map summary').click();for(const [key,value] of Object.entries({object_name:0,material:1,process:2,param_name:3,param_value:4,param_unit:5,condition:6}))await page.locator(`#v06TableBatchForm [name="${key}"]`).selectOption(String(value));assert.match(await page.locator('#v06MappingPreview').innerText(),/样例：0/);const response=page.waitForResponse(r=>r.url().endsWith('/table-batch-candidates'));await page.locator('#v06TableBatchForm button[type="submit"]').click();const result=await response;assert.equal(result.status(),201);const candidates=(await result.json()).created;assert.equal(candidates.length,2);assert(candidates.some(c=>c.proposed_content.params.some(p=>p.value==='0'&&p.unit==='mm'&&p.condition==='20℃')));assert(candidates.some(c=>c.proposed_content.params.some(p=>p.value==='=1+1')));
    });
    await check('UAT-11','候选采纳、修改采纳、拒绝及暂缓',async()=>{
      await page.locator('[data-v04-entry="delivery"]').click();await page.locator('details:has(#v04ExtractCandsBtn) summary').click();await page.locator('#v04ExtractCandsBtn').click();await page.locator('#toast').filter({hasText:'候选提取：'}).waitFor();const cards=page.locator('[data-cand-id]',{hasText:'构造-候选.csv'});assert.equal(await cards.count(),4);const ids=await cards.evaluateAll(els=>els.map(e=>e.dataset.candId));
      for(let i=0;i<4;i++){const card=page.locator(`[data-cand-id="${ids[i]}"]`);if(i===1)await card.locator('[data-cand-note]').fill('代理UAT修改采纳：仅用于构造样本');await card.locator(`[data-cand-act^="${['accepted','accepted','rejected','deferred'][i]}:"]`).click();await page.waitForFunction(({id,state})=>document.querySelector(`[data-cand-id="${id}"]`)?.textContent.includes(state),{id:ids[i],state:['已采纳','已采纳','已拒绝','已暂缓'][i]});}assert(await page.locator(`[data-cand-id="${ids[3]}"] [data-cand-act^="accepted:"]`).isVisible());await page.screenshot({path:path.join(output,'构造候选四种结果.png')});
    });
    await check('UAT-12','通用三维加载及截图来源',async()=>{await open('构造-三维.stl');await page.waitForFunction(()=>document.querySelector('#v04ModelStatus')?.textContent.includes('模型已加载'));const response=page.waitForResponse(r=>r.url().endsWith('/pages/snapshot'));await page.locator('#v04Snap3DBtn').click();const result=await response;assert.equal(result.status(),201);assert.equal((await result.json()).page.source_origin,'3d_snapshot');});
    assert.deepEqual(errors,[]);assert.deepEqual(remote,[]);report.passed=true;
  }catch(e){report.passed=false;report.error=e.message;throw e;}
  finally{report.errors=errors;report.external_requests=remote;await fs.writeFile(path.join(output,'代理UAT结果.json'),JSON.stringify(report,null,2));await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
