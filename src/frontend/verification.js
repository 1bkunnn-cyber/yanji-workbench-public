// Per-project readings. Never treat OCR agreement as a human decision.
const can06=f=>!!f?.digest13&&(/^(png|jpe?g|webp|bmp|tiff?|pdf|pptx|docx|xlsx|csv|tsv|txt|md)$/.test(ext(f))||substitute.has(f.id))
const key06=(f,n)=>[f.id,f.digest13,substitute.get(f.id)?.hash||'',n].join(':')
const result06=(f,n)=>P.readings06?.[key06(f,n)]
const lines06=r=>r?.rows.filter(x=>x.decision).map(x=>[x.decision.text,...x.box])||[]
function pages06(f){
 return Math.max(activePages(f),...Object.values(P.readings06||{}).filter(r=>r.file===f.id&&r===result06(f,r.page)).map(r=>r.page))
}
function banner06(){
 const eligible=files.filter(can06)
 if(!eligible.length)return ''
 const pages=Object.values(P.readings06||{}).filter(r=>file(r.file)&&r===result06(file(r.file),r.page))
 const unconfirmed=pages.flatMap(r=>r.rows).filter(x=>!x.decision&&x.state==='same').length
 const pending=pages.flatMap(r=>r.rows).filter(x=>!x.decision&&x.state!=='same').length
 return '<section class="bar audit06"><div><b>原件交叉核验</b><small>'+eligible.length+' 份可选资料　·　已解析 '+pages.length+' 页　·　'+pending+' 处差异待核　·　'+unconfirmed+' 处一致待人工确认</small></div><button class="btn" onclick="verifyPanel06()">核验项目资料</button></section>'
}
async function page06(f,n){
 const token=epoch, raw=originals.get(f.id),pair=substitute.get(f.id)
 if(!raw)throw Error('缺少原件，请先在项目资料中重新关联。')
 if(f.layout14&&!pair)throw Error('请先重新关联配套 PDF。')
 if(!pair&&/^(png|jpe?g|webp|bmp)$/.test(ext(f))&&n!==1)throw Error('单张图片只有第 1 页。')
 if(pair||ext(f)==='pdf')await localPDF(f,pair?.blob||raw,token,n)
 else await prepareFile14(f,n,token)
 if(token!==epoch)throw Error('已切换工作区')
 let src=imageAt(f,n),caption=pair?'配套 PDF':f.engine14||'原页'
 const canvas=document.createElement('canvas'),ctx=canvas.getContext('2d')
 if(src){
   const im=new Image();im.src=src;await im.decode()
   const ratio=Math.min(1,2200/Math.max(im.naturalWidth,im.naturalHeight))
   canvas.width=Math.max(1,Math.round(im.naturalWidth*ratio));canvas.height=Math.max(1,Math.round(im.naturalHeight*ratio))
   ctx.fillStyle='white';ctx.fillRect(0,0,canvas.width,canvas.height);ctx.drawImage(im,0,0,canvas.width,canvas.height)
 }else{
   if(!/^(csv|tsv|txt|md|xlsx)$/.test(ext(f)))throw Error('本页无法渲染，请检查页码或关联同版 PDF。')
   if(!texts.has(f.id))texts.set(f.id,await readOffice(f))
   const sh=sheets12.get(f.id)?.[n-1]
   const data=sh?sh.rows.flatMap((row,i)=>sh.hidden?.includes(i)?[]:[[String(i+1),...row.filter((_,j)=>!sh.hiddenCols?.includes(j))]]):texts.get(f.id)[n-1]?.split(/\r?\n/).map(s=>[s])
   if(!data?.length||data.length>80)throw Error('仅支持 1 至 80 行的可见表格或短文本，请按页导出 PDF 后核验。')
   const font='22px "Microsoft YaHei", sans-serif'
   ctx.font=font
   const widths=Array.from({length:Math.max(...data.map(r=>r.length))},(_,i)=>Math.ceil(Math.max(...data.map(r=>ctx.measureText(String(r[i]??'')).width)))+32)
   const w=widths.reduce((a,b)=>a+b,0)
   if(w>2950)throw Error('表格或文字过宽，请按页导出 PDF 后核验。')
   canvas.width=Math.max(600,w+40);canvas.height=Math.max(240,data.length*42+40)
   ctx.fillStyle='white';ctx.fillRect(0,0,canvas.width,canvas.height);ctx.font=font;ctx.fillStyle='#111';ctx.strokeStyle='#555'
   data.forEach((row,i)=>{let x=20;widths.forEach((width,j)=>{if(sh)ctx.strokeRect(x,20+42*i,width,42);ctx.fillText(String(row[j]??''),x+12,49+42*i);x+=width})})
   caption=sh?'可见工作表重排 · '+sh.name+' · 左列为行号':'文字重排'
 }
 const png=await new Promise(ok=>canvas.toBlob(ok,'image/png'))
 if(!png)throw Error('不能生成核验页')
 return {png,caption,hash:await fingerprint(new Uint8Array(await png.arrayBuffer()))}
}
function verifyPanel06(initial,number=1){
 const list=files.filter(can06),project=P,editing=view==='work'?d:null
 if(!list.length)return toast('当前项目没有可核验资料')
 const modal=document.createElement('dialog')
 modal.className='verify06'
 modal.innerHTML=`<div class="bar"><h2>原件交叉核验</h2><button class="plain" data-close>关闭 ×</button></div>
 <div class="wrap"><select aria-label="核验文件">${list.map((f,i)=>'<option value="'+i+'">'+esc(f.name)+'</option>').join('')}</select><label>页 / 工作表 <input type="number" min="1" max="9999" value="${number}"></label><button class="btn" data-run>解析本页</button></div>
 <p role="status"></p><div class="split06"><div class="proof06"></div><div class="inspect06"></div></div>`
 modal.onkeydown=e=>e.stopPropagation()
 document.body.append(modal);modal.showModal()
 const el=s=>modal.querySelector(s),sel=el('select'),num=el('input'),run=el('[data-run]'),msg=el('p'),left=el('.proof06'),right=el('.inspect06')
 let url,serial=0
 sel.value=String(Math.max(0,list.indexOf(initial)))
 el('[data-close]').onclick=()=>modal.close()
 modal.onclose=()=>{serial++;URL.revokeObjectURL(url);modal.remove();if(P===project&&view==='home')dashboard05()}
 const history=document.createElement('select')
 history.setAttribute('aria-label','已核验页面')
 history.innerHTML='<option value="">已解析页面 · 按差异数回看</option>'
 const historyRows=Object.values(P.readings06||{}).filter(r=>list.includes(file(r.file))&&r===result06(file(r.file),r.page))
 for(const r of historyRows){
   const pending=r.rows.filter(v=>!v.decision&&v.state!=='same').length
   history.add(new Option(file(r.file).name+' · 第 '+r.page+' 页 · '+pending+' 处差异待核',String(history.options.length-1)))
 }
 if(historyRows.length)run.after(history)
 history.onchange=()=>{
   if(history.value==='')return
   const r=historyRows[+history.value]
   sel.value=String(list.indexOf(file(r.file)));num.value=r.page;load(false)
 }
 sel.onchange=()=>{num.value=1;load(false)}
 num.oninput=()=>load(false)
 run.onclick=()=>load(true)
 async function load(start){
   const f=list[+sel.value],n=Number(num.value),id=++serial
   const valid=()=>modal.open&&serial===id&&P===project
   left.replaceChildren();right.replaceChildren()
   msg.textContent='选择原件和页码。双路识别仅在本机运行，结果随项目保存。'
   if(!Number.isInteger(n)||n<1||n>9999){msg.textContent='请输入有效的页码或工作表序号';return}
   let r=result06(f,n)
   run.textContent=r?'查看已存结果':'解析本页'
   if(!r&&!start)return
   try{
     history.disabled=sel.disabled=num.disabled=run.disabled=true
     msg.textContent='正在读取页面…'
     const page=await page06(f,n)
     if(!valid())return
     URL.revokeObjectURL(url);url=URL.createObjectURL(page.png)
     left.innerHTML='<img alt="本次核验页" src="'+url+'">'
     if(r&&r.hash!==page.hash)throw Error('页面渲染版本有变化，已停止套用旧坐标。请核对原件和版式。')
     if(!r){
       msg.textContent='正在比对 RapidOCR 与 Docling，可能需要数十秒。请保持窗口打开。'
       const response=await fetch('/api/verify06',{method:'POST',headers:{'X-Yanji':apiToken14},body:page.png})
       const payload=await response.json()
       if(!valid())return
       if(!response.ok||!payload.rows?.length)throw Error(payload.detail||'未获得有效文字，不能判定一致。')
       r={...payload,file:f.id,page:n,hash:page.hash,caption:page.caption}
       ;(P.readings06??={})[key06(f,n)]=r
       save()
       if(!await flushSession22())throw Error('数据库未确认，请先解决保存冲突。')
     }
     if(valid())draw(f,n,r)
   }catch(e){if(valid())msg.textContent=e.message}
   finally{if(valid())history.disabled=sel.disabled=num.disabled=run.disabled=false}
 }
 function draw(f,n,r){
   run.textContent='查看已存结果'
   msg.textContent=r.caption+'　·　'+r.engine+' / '+r.secondary+'　·　两路一致仍需核对，重排版式请另查原件。'
   const diff=x=>x.state!=='same'&&!x.decision
   right.innerHTML='<div class="wrap"><select aria-label="筛选核验行"><option>全部文字</option><option>仅待核差异</option><option>已确认</option></select><small></small></div><div class="rows06"></div><section></section>'
   for(const grid of r.tables||[]){
     const sheet=document.createElement('details')
     sheet.innerHTML='<summary>查看表格结构候选 · '+grid.length+' 行，需核对跨行与合并单元格</summary><table>'+grid.map(row=>'<tr>'+row.map(v=>'<td>'+esc(String(v))+'</td>').join('')+'</tr>').join('')+'</table>'
     right.append(sheet)
   }
   const menu=right.querySelector('select'),rows=el('.rows06'),detail=right.querySelector('section')
   function render(){
     left.innerHTML='<img src="'+url+'" alt="核验页">'
     rows.replaceChildren();detail.replaceChildren()
     right.querySelector('small').textContent=r.rows.filter(diff).length+' 处待核差异 / '+r.rows.length+' 行'
     for(const x of r.rows){
       if(menu.selectedIndex===1&&!diff(x)||menu.selectedIndex===2&&!x.decision)continue
       const b=document.createElement('button')
       b.textContent=(x.decision?'已确认':x.state==='same'?'一致':x.state==='single'?'单路':'有差异')+'　'+(x.decision?.text||x.a||x.b)
       b.onclick=()=>{rows.querySelector('.on')?.classList.remove('on');b.classList.add('on');show(x)}
       rows.append(b)
     }
     if(!rows.children.length)rows.textContent='没有符合条件的行'
     else rows.firstChild.click()
   }
   function show(x){
     const box={type:'rect',pts:[x.box.slice(0,2),x.box.slice(2)]}
     left.innerHTML=proofImage(url,[box])
     left.onclick=()=>left.classList.toggle('zoom06')
     detail.innerHTML=`<p><b>RapidOCR　</b>${esc(x.a||'未读出')}</p><p><b>Docling　</b>${esc(x.b||'未读出')}</p>
     <label>核对后采用的文字<textarea maxlength="1500"></textarea></label>
     <div class="wrap"><input placeholder="核验署名" maxlength="50"><select aria-label="依据类型"><option>设计要求</option><option>方案描述</option><option>评审意见</option><option>试验记录</option><option>参考资料</option></select></div>
     ${editing?.compareData22?'<select class="side06" aria-label="对应方案"><option>两方案共用</option><option>仅方案 A</option><option>仅方案 B</option><option selected>适用性待定</option></select>':''}
     <input placeholder="适用对象、版本或工况" maxlength="200">
     <div class="wrap"><button class="soft">确认并存入项目</button><button class="btn">${editing?'引用到当前草稿':'据此写经验'}</button></div><small role="status"></small>`
     const field=detail.querySelector('textarea'),[author,scope]=detail.querySelectorAll('input'),kind=detail.querySelector('select'),status=detail.querySelector('small')
     field.value=x.decision?.text||x.a||x.b;author.value=x.decision?.by||P.author||'';scope.value=x.decision?.scope||'';kind.value=x.decision?.kind||'参考资料'
     if(/[0-9]/.test(x.a+x.b))status.textContent='请对照原图逐项检查正负号、小数点、单位及上下限。'
     if(x.decision)status.textContent=x.decision.by+' 已核对 · '+new Date(x.decision.at).toLocaleString()
     detail.querySelectorAll('button').forEach((button,index)=>button.onclick=async()=>{
       const text=field.value.trim(),by=author.value.trim(),condition=scope.value.trim()
       if(!text||!by||!condition){status.textContent='请填写采用文字、核验署名和适用范围';return}
       if(text.length>1500){status.textContent='请选取不超过 1500 字的原文';return}
       if(project!==P||editing&&editing!==d)return
       const decision={text,by,scope:condition,kind:kind.value,at:new Date().toISOString()}
       if(x.decision)(x.history??=[]).push(x.decision)
       x.decision=decision;save()
       button.disabled=true
       if(!await flushSession22()){status.textContent='数据库未确认，暂不引用';button.disabled=false;return}
       if(!modal.open||P!==project||editing&&d!==editing)return
       if(!index){render();return}
       const side=detail.querySelector('.side06')?.value||''
       const note=[side,decision.kind,decision.text,'适用范围 '+condition,by+' 核对',r.caption].filter(Boolean).join(' · ')
       modal.close()
       if(!editing)openWork(f.id,{page:n,fresh:true})
       if(!d.evidence.some(e=>e.file===f.id&&e.page===n&&e.note===note)){
         d.evidence.push({file:f.id,page:n,box,note,checked:true,preview:r.caption,sourceHash04:f.digest13,pairHash:substitute.get(f.id)?.hash,check06:{...decision,side,a:x.a,b:x.b,hash:r.hash,engine:r.engine,secondary:r.secondary}})
         if(d.file!==f.id&&!d.refs.includes(f.id))d.refs.push(f.id)
         keep();links();arrange();window.dispatchEvent(new Event('evidence22'))
       }
       toast('已带回核验依据，请用自己的话写下判断和取舍')
     })
   }
   menu.onchange=render;render()
 }
 load(false)
}
async function showProof06(node,e,f,page,marks,mismatch){
 const x=e.check06,info=document.createElement('p'),preview=document.createElement('div')
 info.textContent=[x.engine+' · '+(x.a||'未读出'),x.secondary+' · '+(x.b||'未读出'),x.by+' · '+new Date(x.at).toLocaleString()+' · '+x.kind+' · '+x.scope].join('\n')
 info.style.whiteSpace='pre-wrap'
 node.append(info,preview);preview.textContent='正在校验原件和页面…'
 try{
   if(!f||mismatch)throw Error()
   const data=await page06(f,page)
   if(!node.isConnected)return
   if(x.hash!==data.hash)throw Error()
   const src=URL.createObjectURL(data.png)
   preview.innerHTML='<button class="reviewZoom07">'+proofImage(src,marks)+'</button>'
   const button=preview.firstChild
   button.onclick=()=>button.classList.toggle('full07')
   button.querySelector('img').onload=()=>URL.revokeObjectURL(src)
 }catch{preview.textContent='无法还原同一版页面。请重新关联原件和配套版式，保留原核验记录。'}
}
