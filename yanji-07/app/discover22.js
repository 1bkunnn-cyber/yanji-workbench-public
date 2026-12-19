function discover22(query=''){
 const work=view==='work', norm=s=>String(s||'').toLowerCase().replace(/\s/g,''), index=[],w=new Map()
 const aliases=[['瓶座','瓶架','门架','瓶托'],['把手','拉手','把位'],['开裂','裂痕','裂纹','龟裂'],['折弯','弯折'],['搁架','层架'],['材质','材料','选材'],['量产','批量生产'],['展示','展陈'],['六门','6门'],['门封','密封条'],['拉丝','发丝纹']]
 const scope=new Map()
 const terms=s=>String(s||'').match(/[\u3400-\u9fff]{2,}|[a-zA-Z0-9]{2,}/g)||[]
 for(const f of files){
   const ts=f.texts||texts.get(f.id)||[]
   const first=norm(ts[0])
   const single=/项目名称[：:]?[^。]{0,20}单门拓展/.test(first)
   const family=/六门项目|六门冰箱焕新/.test(first)
   const fixed=!substitute.has(f.id)&&(f.hash||f.digest13)==='754935b178254f0a54a3cebb21a2ee551a6ae863888861ac9f332bb64ec4ebd3'
   const label=single?'单门拓展 · 效果提案':fixed?'六门定型书 · P92C20240013':family?'六门设计输入':/405.*506/.test(first)?'405 / 506 升级 · 归属待核':'项目归属待核'
   scope.set(f.id,{single,family:family||fixed,fixed,label})
   for(let page=1;page<=pages06(f);page++){
    const reviewed=lines06(result06(f,page)),lines=[...reviewed,...lines13(f,page)], raw=String(ts[page-1]||''), body=raw+'\n'+lines.map(l=>l[0]).join('\n')
    if(page>1&&!body.trim())continue
    const text=norm(body),name=norm(f.name)
   const h=!substitute.has(f.id)&&(f.hash||f.digest13)
    const limit05=h==='3d9ece5ba62db59e1c6c879d979b9720a8188c66a149024a2904233ccbc76872'&&page===1?'工业设计订单 ｜ 项目要求，需结合评审记录核实是否满足':h==='3919a95128b226640dae50af383330e00ae9f1bea1880352bacb599a03402e4f'&&page===20?'R1 方案 A · 外观提案 ｜ 横向一体把手，触感需样件确认':h==='2d0d26804c0add2b39cd873c1d01ef2dc2e9c4f819046a8172c31c5d0f2da999'&&page===5?'六门设计任务 ｜ 工艺与成本为约束，未证明可制造性':h==='38322c821117934d12b701b88f3e04841c2c09cd49cf076b1051752097c4c812'&&page===1?'用户画像 ｜ 前期需求假设，不能推定偏好频率或嵌入尺寸':h==='3919a95128b226640dae50af383330e00ae9f1bea1880352bacb599a03402e4f'&&page===15?'R1 方案 B · 外观提案 ｜ 把手本体与饰条分开核对，量产状态待确认':h==='2d0d26804c0add2b39cd873c1d01ef2dc2e9c4f819046a8172c31c5d0f2da999'&&page===3?'六门设计输入 ｜ 分区布局要求，不能推定生产尺寸':''
    const verified=fixed&&page===3?'瓶座材质按前期展示要求设为玻璃；量产选材需另行评估。':''
    index.push({f,page,raw,lines,text,name,verified,limit05,reviewed})
   }
 }
 for(const r of P.records){
   if(work&&r.id===d.id)continue
   const details=[['细节',r.feature15],['影响',r.effect15],['来源',r.intent],['情境',r.condition],['依据',r.basis],['取舍',r.change18],['例外',r.limit18],['待核实',r.ask19||r.why]]
   details.push(['方案比较（经验判断）',r.vs?.对比说明])
   const refs=(r.evidence||[]).map(e=>[e.checked?'已核对引用':'待核对引用',fileName(e.file)+' · 第 '+(e.page||1)+' 页 · '+(e.note||'整页')])
   const f=file(r.file),raw=[recordName(r),r.part,r.note,...[...details,...refs].filter(([,v])=>v).map(([k,v])=>k+'：'+v),...(r.fields||[]).map(a=>Array.isArray(a)?a.join(' · '):'')].filter(Boolean).join('\n')
   index.push({r,f,page:r.page||1,raw,lines:[],name:norm(r.part||recordName(r)),text:norm(raw)})
 }
 const words=[...new Set(['瓶座','把手','门体','切面','搁架','拉丝','折弯','灯罩','门封','舷窗','亮边','饰圈','出风口','旋钮','把位','腰线','边框','织物','玻璃','量产','工艺','材料','展示','成本','用户','验证','结构',...P.records.map(r=>r.part).filter(Boolean)])]
 const focus=work?[d.part,d.note,active?.name,...(d.shapes||[]).map(z=>z.ocr?.引用文字||z.name)].join(' '):''
 for(const term of words){
   const n=norm(term),hits=index.filter(x=>x.text.includes(n)||x.name.includes(n)).length
   if(hits)w.set(term,hits)
 }
 const chips=[...w.keys()].sort((a,b)=>Number(focus.includes(b))-Number(focus.includes(a))).slice(0,9)
 const seed=String(query||'')||(work&&!d.autoTitle&&d.part)||chips.find(x=>focus.includes(x))||terms(focus)[0]||chips[0]||''
 const dialog=document.createElement('dialog')
 dialog.id='discover22'; document.body.append(dialog)
 dialog.onclose=()=>dialog.remove()
 dialog.addEventListener('keydown',ev=>{ev.stopPropagation();if(ev.key==='Escape'){ev.preventDefault();dialog.close()}})
 dialog.onclick=ev=>{ev.stopPropagation();if(ev.target===dialog)dialog.close()}
 dialog.innerHTML=`<div class="ds22Wrap"><div class="ds22Bar"><div><b style="font-size:19px">知识发现</b>　<small>${esc(P.name)} · 项目内检索</small></div><button id="ds22Close" class="plain">关闭 ×</button></div>
 <div class="ds22Bar"><input id="ds22Q" type="search" placeholder="多词用空格分隔，如 把手 折弯 开裂" value="${esc(seed)}"><select id="ds22Filter"><option>全部线索</option><option>文字与 OCR</option><option>图片</option><option>已有经验</option></select></div>
 <div class="ds22Chips">${chips.map(t=>`<button title="匹配 ${w.get(t)} 个页面或经验">${esc(t)}</button>`).join('')}${work&&d.note?'<button class="ds22Own">用我的原话查找</button>':''}</div>
 <div class="ds22Split"><div class="ds22Col"><div id="ds22Count"></div><div id="ds22Hits"></div></div><div class="ds22Col"><div id="ds22Body"></div><div id="ds22Actions"></div></div></div></div>`
 const get=id=>dialog.querySelector('#ds22'+id),q=get('Q'),hits=get('Hits'),body=get('Body'),actions=get('Actions')
 get('Close').onclick=()=>dialog.close()
 const tray=document.createElement('section'), staged=new Map()
 tray.id='ds22Tray';tray.hidden=true;dialog.querySelector('.ds22Wrap').append(tray)
 function attach(items){
   let count=0
   for(const {f,page,note,material04,box} of items){
     if(d.evidence.some(z=>!z.compare22&&JSON.stringify(z.box||null)===JSON.stringify(box||null)&&z.file===f.id&&z.page===page&&z.note===note))continue
     d.evidence.push({file:f.id,page,box:box||null,note,checked:false,leftLabel:'',rightLabel:'',preview:isDoc(f)?docLabel(f):'图片',pairHash:substitute.get(f.id)?.hash,sourceHash04:f.hash||f.digest13,material04})
     if(d.file!==f.id&&!d.refs.includes(f.id))d.refs.push(f.id)
     count++
   }
   if(count){keep();links();arrange();window.dispatchEvent(new Event('evidence22'))}
   dialog.close();toast(count?'已带回 '+count+' 条依据 · 请核对原件':'草稿中已有相同依据')
 }
 function drawTray(){
   tray.hidden=!staged.size
   tray.innerHTML='<header><b>本次对照（'+staged.size+'）</b><small>可继续检索 · 关闭后清空</small><button class="btn">全部引用到草稿</button></header><div></div>'
   tray.querySelector('button').onclick=()=>attach([...staged.values()].map(v=>({...v,note:v.role.value+' · '+v.text})))
   for(const [key,v] of staged){
     const row=document.createElement('article')
     row.innerHTML='<div><b>'+esc(v.f.name)+' · 第 '+v.page+' 页</b><p>'+esc(v.text)+'</p></div><button class="soft">移除</button>'
     row.prepend(v.role)
     row.lastChild.onclick=()=>{staged.delete(key);drawTray()}
     tray.lastChild.append(row)
   }
 }
 const notice=/需|未|待|不适用|限制|禁止|风险|例外|仅|展示|量产|可能|请勿|不宜|尚无|参考/
 // Scope the derived index to one dialog. A new project or OCR revision gets a new index.
 const grams=new Map()
 for(const x of index){
   const seen=new Set()
   x.rows=[]
   function collect(value,source){
     for(const line of String(value||'').split(/\r?\n/)){
       const n=norm(line)
       if(n&&!seen.has(n)){seen.add(n);x.rows.push({line,n,source})}
     }
   }
   for(const entry of (x.r?[]:result06(x.f,x.page)?.rows||[])){
     const v=entry.decision
     if(v)collect(v.text+' · '+v.kind+' · 适用范围 '+v.scope+' · '+v.by+' 核对','人工核对')
   }
   collect(x.verified,'原图转录')
   collect(x.raw,x.r?'经验记录':'资料文字')
   for(const l of x.lines)collect(l[0],'识别候选')
   for(const text of [x.name,...seen]){
     for(let i=1;i<text.length;i++){
       const key=text.slice(i-1,i+1)
       if(!grams.has(key))grams.set(key,new Set())
       grams.get(key).add(x)
     }
   }
 }
 function candidates(terms){
   if(terms.some(t=>t.length<2))return index
   const found=new Set()
   for(const term of terms){
     let smallest
     for(let i=1;i<term.length;i++){
       const bucket=grams.get(term.slice(i-1,i+1))
       if(!bucket){smallest=null;break}
       if(!smallest||bucket.size<smallest.size)smallest=bucket
     }
     if(smallest)for(const x of smallest)found.add(x)
   }
   return index.filter(x=>found.has(x))
 }
 function search(){
   const t=norm(q.value),kind=get('Filter').selectedIndex
   const vocabulary=[...new Set([...aliases.flat(),...words,'单门','钣金','厚度','风险','评估','透明','抽屉'])].map(norm).filter(Boolean).sort((a,b)=>b.length-a.length)
   const parts=q.value.trim().split(/[\s，。、；,;？！?！]+/).filter(Boolean).map(norm)
   const keys=[...new Set(parts.flatMap(v=>{
     if(vocabulary.includes(v))return [v]
     const found=[]
     for(let i=0;i<v.length;i++){
       const key=vocabulary.find(a=>v.startsWith(a,i))
       if(key){found.push(key);i+=key.length-1}
     }
     return found.length>=2||v.length>6&&found.length?found:[v]
   }))]
   const groups=keys.map(a=>[a,...(aliases.find(g=>g.includes(a))||[]).filter(v=>v!==a)])
   let results=[]
   for(const x of candidates([t,...groups.flat()])){
     if(kind===1&&(x.r||!x.text)||kind===2&&(x.r||!x.f||type(x.f)!==1)||kind===3&&!x.r)continue
     const info=scope.get(x.f?.id),current=work&&scope.get(d.file)
     const cross=info?.single&&(P.id==='demo'||current?.family||keys.includes('六门'))||info?.family&&(current?.single||keys.includes('单门'))
     const warning=x.limit05||(info?.fixed&&x.page===3&&/把手|拉手|饰条/.test(t)?'六门定型书 ｜ 第 3 行为门端盖与把手饰条，不能推定把手本体用料':'')||[info?.label||'项目归属待核',cross?'跨项目 · 仅供类比':info?.single?'折弯裂痕为风险意见，不能推定六门结果':info?.fixed?'展示设定不代表量产确认':info?.family?'输入要求，需核对项目编码':'请核对型号与项目编码'].join(' ｜ ')
     const rows=x.rows
     const has=a=>x.name.includes(a)||rows.some(v=>v.n.includes(a))
     const exact=!!t&&has(t)
     const matches=groups.map(g=>[g[0],g.find(has)]).filter(v=>v[1])
     if(t&&!matches.length&&!exact)continue
     const k=[...new Set([...(exact?[t]:[]),...groups.flat().filter(has)])]
     const rank=v=>groups.filter(g=>g.some(a=>v.n.includes(a))).length
     const excerpts=rows.filter(v=>!t||k.some(a=>v.n.includes(a)))
       .sort((a,b)=>rank(b)-rank(a)||Number(notice.test(b.n))-Number(notice.test(a.n)))
     const full=matches.length===keys.length&&!!keys.length
     const why=matches.map(([a,b])=>a===b?a:a+' → '+b).join('、')
     const missed=keys.filter(a=>!matches.some(m=>m[0]===a))
     const reason=!t?'浏览':exact?'完整短语':(full?'全部词':'部分词')+' '+matches.length+'/'+keys.length
     const score=(exact?3000:full?2000:0)+matches.length*30+matches.filter(([a,b])=>a===b).length*3+(excerpts.length?rank(excerpts[0])*8+2:0)+(x.verified&&excerpts.some(e=>e.source==='原图转录')?4:0)
     results.push({...x,k,exact,full,rows,excerpts,reason,why,missed,warning,score})
   }
   results.sort((a,b)=>b.score-a.score)
   get('Count').textContent=results.length+' 条线索'+(t?'　·　'+results.filter(x=>x.full||x.exact).length+' 条完整匹配　·　按匹配度排序':'')
   hits.replaceChildren();body.innerHTML='<div class="ds22Empty">没有可用线索。换个关键词，或先在原页识别文字。</div>';actions.replaceChildren()
   for(const x of results){
     const {f,page,r,excerpts,reason,warning}=x
     const first=excerpts[0],btn=document.createElement('button')
     btn.innerHTML=`<small>${first?.source||'文件名'} · ${esc(reason)}${f?' · 第 '+page+' 页':''}</small><b>${esc(r?recordName(r):f.name)}</b><span>${esc(first?.line||f?.path||'')}</span><small>${esc(warning.split(' ｜ ')[0])}</small>`
     btn.onclick=()=>{hits.querySelector('.ds22On')?.classList.remove('ds22On');btn.classList.add('ds22On');display(x)}
     hits.append(btn)
   }
   hits.firstChild?.click();hits.scrollTop=0
 }
 function display(x){
   const {f,page,lines,raw,k,r}=x,src=f&&imageAt(f,page),match=s=>k.some(a=>norm(s).includes(a))
   const zones=lines.filter(l=>match(l[0])&&l.length>=5).map(l=>({type:'rect',pts:[[l[1],l[2]],[l[3],l[4]]]}))
   const fragments=x.rows.map(v=>v.line)
   const excerpts=x.excerpts.slice()
   for(const v of x.rows)if(!excerpts.includes(v)&&(v.source==='原图转录'||/仅限|不适用|另行评估|禁止|仅供|尚未|进一步验证/.test(v.n)))excerpts.push({...v,context:true})
   const hint=x.reviewed?.length?'含人工核对摘录。使用交叉核验本页可带回原始读数和位置。':lines.length?'含机器识别文字，请核对原图与页下注释':r?'来自已保存的专业判断，保留原作者意见':'仅匹配已加载的文件名与文字，关联需本人判断'
   body.innerHTML=`<div class="ds22Meta"><b>${esc(f?.name||'独立经验')} · 第 ${page} 页</b><small>${f?esc([phase(f),group(f.id)].filter(Boolean).join(' / '))+'　':''}${hint}</small></div>
   <div class="ds22Reason">${esc(x.reason)} ${esc(x.why)}${x.missed.length?' · 未命中 '+esc(x.missed.join('、')):''}<br><strong>${esc(x.warning)}</strong>${x.verified&&/瓶座|瓶架|瓶托|门架/.test(q.value)?'<br>瓶座玻璃仅为展示设定，量产选材需另行评估。转录见原图页下注。':''}</div>
   ${src?'<button class="ds22Image" title="切换原图大小">'+proofImage(src,r?r.shapes:zones)+'</button>':''}
   ${excerpts.length?'<b>命中片段 · 勾选要带回的上下文</b>':''}
   <div id="ds22Quotes">${excerpts.map((s,i)=>`<label><input type="checkbox" ${i===0&&!s.context?'checked':''}><span><small>${s.context?'同页条件 · ':''}${s.source}</small> ${notice.test(s.n)?'<em>留意条件</em> ':''}${esc(s.line)}</span></label>`).join('')}</div>
   ${fragments.length?'<details><summary>展开完整文字</summary><p>'+esc(fragments.join('\n'))+'</p></details>':''}`
   body.scrollTop=0
   const img=body.querySelector('.ds22Image')
   if(img)img.onclick=()=>img.classList.toggle('ds22Big')
   actions.innerHTML=''
   function add(title,fn,primary=false){const b=document.createElement('button');b.className=primary?'btn':'soft';b.textContent=title;b.onclick=fn;actions.append(b)}
   if(!r&&can06(f))add('交叉核验本页',()=>{if(staged.size&&!confirm('离开会清空尚未带回的对照，继续吗？'))return;dialog.close();verifyPanel06(f,page)})
   if(r&&(r.file||r.evidence?.length))add('回看依据',()=>reviewSources07(r))
   if(!r&&P.id==='demo'&&f?.id==='f94'&&page===3)
     add('按部件核对',()=>material04Panel(q.value,work?(item)=>attach([item]):null))
   if(work){
     const relation=document.createElement('select')
     relation.innerHTML=(r?['参考','补充','与之冲突','限定适用条件']:['参考','支持','限定条件','存在分歧','需要核实']).map(a=>'<option>'+a+'</option>').join('')
     if(!r&&(x.limit05?.startsWith('R1')||x.limit05?.startsWith('用户画像')||scope.get(f.id)?.single||x.warning.includes('跨项目')))relation.querySelectorAll('option')[1].remove()
     relation.setAttribute('aria-label','证据关系')
     actions.append(relation)
     const phrase=()=>[...get('Quotes').querySelectorAll('input')].flatMap((el,i)=>el.checked?['【'+excerpts[i].source+(excerpts[i].source==='识别候选'?'，待核原图':'')+'】'+excerpts[i].line]:[]).join(' … ')
     const selectedBox=()=>{
       if(!x.limit05&&!x.reviewed?.length)return null
       const selected=[...get('Quotes').querySelectorAll('input')].flatMap((el,i)=>el.checked?[excerpts[i].n]:[])
       const matched=lines.filter(l=>l.length>=5&&selected.some(item=>item===norm(l[0])||item.startsWith(norm(l[0])+'·')))
       if(!matched.length)return null
       const nums=i=>matched.map(l=>l[i])
       return {type:'rect',pts:[[Math.min(...nums(1)),Math.min(...nums(2))],[Math.max(...nums(3)),Math.max(...nums(4))]]}
     }
     const citation=()=>[relation.value,x.warning,phrase()||'整页参考',x.verified&&/瓶座|瓶架|瓶托|门架/.test(q.value+phrase())&&!phrase().includes(x.verified)?'【原图转录 · 瓶座限定】'+x.verified:''].filter(Boolean).join(' · ')
     if(r){
       add('关联这条经验',()=>{
         if(!d.links.some(v=>v.target===r.id&&v.verb===relation.value))d.links.push({target:r.id,verb:relation.value,title:recordName(r)})
         keep();renderLinks();dialog.close();toast('已关联到当前草稿')
       },true)
     }else{
       if(src||raw)add('对照并圈选',async()=>{
         const mark=citation();dialog.close()
         await peek(f.id,-1,page)
         if($('#refNote')&&mark)$('#refNote').value=mark
       })
       add('加入对照',()=>{
         const text=citation().slice(relation.value.length+3),key=JSON.stringify([f.id,page,phrase(),relation.value])
         if(!staged.has(key)){
           const role=relation.cloneNode(true)
           role.value=relation.value
           staged.set(key,{f,page,text,role,box:selectedBox()})
           drawTray()
         }
         staged.get(key).role.focus()
       })
       add('引用到当前草稿',()=>attach([{f,page,note:citation(),box:selectedBox()}]),true)
     }
   }else add(r?'打开经验记录':'在原页开始标注',()=>{dialog.close();openWork(r?r.file:f.id,r?{rec:r}:{page,fresh:true})},true)
 }
 q.oninput=search;get('Filter').onchange=search
 for(const b of dialog.querySelectorAll('.ds22Chips button'))b.onclick=()=>{q.value=b.classList.contains('ds22Own')?d.note:b.textContent;get('Filter').selectedIndex=0;search()}
 function reportPair05(){
   const f=file('f89')
   if(!f||f.hash!=='3919a95128b226640dae50af383330e00ae9f1bea1880352bacb599a03402e4f'||substitute.has(f.id))return
   const evidence=[]
   for(const [page,label,term] of [[20,'A','横向极简一体把手'],[15,'B','立体L型金属把手']]){
     const line=lines13(f,page).find(l=>l[0].includes(term))
     if(!line||!imageAt(f,page)){toast('请先核对报告原页和识别结果');return}
     const box={type:'rect',pts:[[line[1],line[2]],[line[3],line[4]]]}
     evidence.push({f,page,label,box,text:line[0],note:'参考 · R1 方案 '+label+' · 设计报告第 '+page+' 页 · 【识别候选，待核原图】'+line[0]+' · 限外观提案，手感及可制造性须另验。'})
   }
   const panel=document.createElement('dialog')
   panel.className='pair05'
   panel.innerHTML='<div class="bar"><h2>把手设计对照</h2><button class="plain">关闭 ×</button></div><p>设计报告 · R1 外观提案　｜　方案字母沿用报告，与当前对照图的顺序可能不同。</p><section>'+evidence.map(e=>'<article><b>方案 '+e.label+'　·　第 '+e.page+' 页</b><button class="pairImg05" title="放大或还原原页">'+proofImage(imageAt(f,e.page),[e.box])+'</button><p>'+esc(e.text)+'</p></article>').join('')+'</section><p>待核实　请用样件比较握持空间、边缘触感及加工成本。报告描述不能代替试验结论。</p>'
   panel.onkeydown=e=>e.stopPropagation()
   panel.querySelector('button').onclick=()=>panel.close()
   panel.querySelectorAll('.pairImg05').forEach(b=>b.onclick=()=>b.classList.toggle('large'))
   panel.onclose=()=>panel.remove()
   document.body.append(panel)
   const act=document.createElement('button')
   act.className='btn'
   act.textContent=work?(staged.size?'将两页和已选对照带回草稿':'将两页作为参考带回草稿'):'从方案 A 原页开始标注'
   act.onclick=()=>{panel.close();if(work)attach([...Array.from(staged.values(),v=>({...v,note:v.role.value+' · '+v.text})),...evidence]);else{dialog.close();openWork(f.id,{page:20,fresh:true})}}
   panel.append(act);panel.showModal()
 }
 if(P.id==='demo'&&!substitute.has('f89')){
   const pairBtn=document.createElement('button')
   pairBtn.textContent='对照报告中的两款把手'
   pairBtn.onclick=reportPair05
   dialog.querySelector('.ds22Chips').prepend(pairBtn)
 }
 dialog.showModal();search();q.select()
}

