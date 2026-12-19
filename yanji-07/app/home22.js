function home22(){
 let pic=(s,n=1)=>'<img src="'+imageAt(files.find(f=>f.name.startsWith(s)),n)+'" alt="">'
 return `<section class="y22hero"><img src="${demo.hero}" alt=""><div><small>HAIER　 /　 工业设计　 ·　 脱敏项目</small><h1>${esc(P.name)}</h1><p>${esc(current17()?.问题||P.brief||'从一个设计细节开始，记录选择背后的理由。')}</p>
 <div class="wrap">${P.last&&file(P.last)?b('resume','继续上次标注　→','btn'):''}${b('note','直接写经验','btn')}${b('import','导入项目','alt')}${b('profile',esc(P.author||'填写署名'),'alt')}</div></div></section>
 <div class="y22paths">
 <button onclick="openWork(nm12('P08 ').id)"><span>${pic('P08 ')}</span><div><small>01　专业表达</small><b>讲讲瓶座的细节</b><em>从观察到判断，补充适用条件</em></div></button>
 <button onclick="compare22()"><span>${pic('方案1-正')}${pic('方案2-正')}</span><div><small>02　方案比较</small><b>对照两种门体方案</b><em>标出差异，解释为什么这样选</em></div></button>
 <button onclick="discover22('瓶座')"><span>${pic('工业定型书',3)}</span><div><small>03　知识发现</small><b>追查材料依据</b><em>找原话、读上下文、带回标注</em></div></button>
 </div>`
}
function quick22(){
 return `<div class="wrap y22tools"><button class="soft" onclick="material04Panel()">按部件核对</button>${b('opendoc12','核对工艺表','text')}${b('vs12','自由对照','text')}${b('model12','三维模型','text')}${b('read13','设计报告','text')}${b('v16-objects','对象索引 · '+countPart(),'text')}${b('q17-demo','试试两个问题','text')}<button onclick="extras22()" class="text">协作与更多工具　＋</button></div>`
}
function extras22(){
 const x=document.querySelector('.y22tools')
 if(x.nextElementSibling.classList.contains('y22more'))x.nextElementSibling.remove()
 else x.insertAdjacentHTML('afterend','<section class="y22more">'+gallery20()+desk17()+entry12()+'</section>')
}
// Read the saved locations, never the editor's current draft.
function reviewSources07(r){
 const entries=[]
 if(r.file)entries.push({file:r.file,page:r.page||1,marks:r.shapes||[],note:r.note,label:'主标注'})
 for(const e of r.evidence||[])entries.push({...e,marks:e.box?[e.box]:[],label:e.checked?'已核对':'待核原件'})
 if(!entries.length)return
 const panel=document.createElement('dialog')
 panel.className='sourceReview07'
 panel.innerHTML='<div class="bar"><b>回看依据</b><button class="text">关闭 ×</button></div><div class="wrap"></div><section></section>'
 panel.onkeydown=e=>e.stopPropagation()
 panel.onclose=()=>panel.remove()
 panel.querySelector('button').onclick=()=>panel.close()
 const tabs=panel.querySelector('.wrap'),body=panel.querySelector('section')
 function show(i){
   const e=entries[i],f=file(e.file),page=e.page||1
   const mismatch=(e.pairHash&&e.pairHash!==substitute.get(e.file)?.hash)||(e.sourceHash04&&e.sourceHash04!==(f?.hash||f?.digest13))
   const src=f&&!mismatch&&imageAt(f,page)
   const marks=(e.material04?.marks||e.marks).filter(z=>Array.isArray(z?.pts)&&z.pts.length>=2&&z.pts.every(pt=>Array.isArray(pt)&&pt.length===2&&pt.every(Number.isFinite))||z?.type==='point'&&z.pts?.length===1&&z.pts[0].every(Number.isFinite))
   Array.from(tabs.children).forEach((b,j)=>b.className=i===j?'btn':'soft')
   body.innerHTML='<h3>'+esc(f?.name||'来源未关联')+'　·　第 '+esc(String(page))+' 页</h3><p class="y22cite">'+esc(e.note||'整页参考')+'</p>'+
     (src?'<button class="reviewZoom07" title="点击放大或还原">'+proofImage(src,marks)+'</button>':'<p>当前原页不可预览，请重新关联相同版本的资料。</p>')
   if(e.compare22&&src&&e.box?.num){
     const left=file(r.file),leftSrc=left&&imageAt(left,r.page||1)
     const point=r.shapes?.find(z=>z.compare22&&z.num===e.box.num)
     if(leftSrc&&point){
       const pair=document.createElement('div')
       pair.className='reviewPair07'
       pair.innerHTML='<div><small>A · '+esc(left.name)+'</small>'+proofImage(leftSrc,[point])+'</div><div><small>B · '+esc(f.name)+'</small>'+proofImage(src,marks)+'</div>'
       body.querySelector('button').replaceWith(pair)
       body.querySelector('h3').textContent='对应位置 '+e.box.num+' · '+e.label
     }
   }
   if(e.check06){
     const proof=document.createElement('div')
     proof.className='review06'
     body.lastElementChild.replaceWith(proof)
     showProof06(proof,e,f,page,marks,mismatch)
   }
   const zoom=body.querySelector('button')
   if(e.material04&&zoom){
      const summary=document.createElement('p')
      summary.textContent='归档摘录 · '+e.material04.subject+' · 来源指纹 '+e.sourceHash04.slice(0,12)+'…　橙框标出行与适用脚注。'
      zoom.before(summary)
      zoom.querySelector('img').onerror=()=>zoom.replaceWith('原件缺失或已换版，保留本次摘录，请恢复对应原件。')
   }
   if(zoom)zoom.onclick=()=>zoom.classList.toggle('full07')
   body.scrollTop=0
 }
 entries.forEach((e,i)=>{
   const button=document.createElement('button')
   button.textContent=e.compare22&&e.box?.num?'对照 '+e.box.num:(i+1)+' · '+e.label
   button.title=fileName(e.file)
   button.onclick=()=>show(i)
   tabs.append(button)
 })
 document.body.append(panel);show(0);panel.showModal()
}
function journal22(){
 const box=document.createElement('dialog')
 box.className='y22book'
 box.innerHTML=`<div class="bar"><div><small>研集　 /　${esc(P.name)}</small><h2>设计经验册</h2></div><button onclick="this.closest('dialog').close()">关闭　×</button></div>
 <div class="wrap"><input placeholder="搜索原话、部件或设计依据"><select><option>全部记录</option><option>方案取舍</option><option>有待核实</option><option>有引用依据</option></select></div><section></section>`
 box.addEventListener('keydown',e=>e.stopPropagation());document.body.append(box);box.onclose=()=>box.remove()
 function draw(){
 const k=box.querySelector('input').value.trim().toLowerCase(),ix=box.querySelector('select').selectedIndex
 const rows=P.records.slice().reverse().filter(r=>[true,r.vs,needs(r)||r.follow20,r.evidence?.length][ix]&&[r.part,r.note,r.title20,r.feature15,r.effect15,r.basis,r.change18,r.condition,r.limit18,r.intent,r.why,r.ask19,r.by,fileName(r.file),...r.evidence.map(e=>e.note)].join(' ').toLowerCase().includes(k))
 box.querySelector('section').innerHTML=rows.map((r,i)=>{
 const links=P.records.filter(n=>n.id!==r.id&&(n.links.some(l=>l.target===r.id)||r.links.some(l=>l.target===n.id)))
 const src=r.file&&file(r.file)?imageAt(file(r.file),r.page||1):''
 return `<article data-record-id="${esc(r.id)}"><div>${src?'<img src="'+src+'">':''}<small>${esc(fileName(r.file))}　${r.file?'P.'+r.page:''}</small></div><div><small>${esc([r.by||'未署名',r.role,r.vs?'方案比较':'',needs(r)?'待核实':''].filter(Boolean).join('　 /　'))}</small><h3>${esc(r.title20||(!r.autoTitle&&r.part)||'设计判断')}</h3><p>${esc(r.note)}</p>
 ${[['细节',r.feature15],['影响',r.effect15],['依据',r.basis],['情境',r.condition],['来源',r.intent],['变化',r.change18],['例外',r.limit18],['待核',r.ask19||r.why]].filter(x=>x[1]&&!r.note?.includes(x[1])).map(([a,b])=>'<p><b>'+a+'　</b>'+esc(b)+'</p>').join('')}
 ${r.evidence.map(x=>'<p class="y22cite">'+esc(fileName(x.file))+' · P.'+x.page+'　'+esc((x.note||'').replace(r.note||'','').replace(/ · $/,'')||'对照原图')+'</p>').join('')}
 ${links.flatMap(x=>[...r.links.filter(l=>l.target===x.id).map(l=>'本条 → 关联经验 · '+l.verb),...x.links.filter(l=>l.target===r.id).map(l=>'关联经验 → 本条 · '+l.verb)].map(t=>'<p class="y22cite">'+esc(t)+' · '+esc(x.note)+'</p>')).join('')}
 <div class="wrap"><button class="soft" data-jump="${i}">回看标注</button><button class="text" data-find="${i}">找相关资料</button></div></div></article>`}).join('')||'<p style="padding:28px 0">这里汇集你保存的判断、取舍与引用。'+(P.records.length?'试试其他筛选条件。':'打开资料或直接写下第一条经验。')+'</p>'
 box.querySelector('section').onclick=e=>{const t=e.target.closest('[data-jump],[data-find]');if(!t)return;const r=rows[+(t.dataset.jump??t.dataset.find)];box.close();if(t.hasAttribute('data-find'))discover22(r.autoTitle?'':r.part||'');else openWork(r.file,{rec:r})}
 }
 box.oninput=draw;draw();box.showModal()
}

function dashboard05(){
 const demoProject=P.id==='demo', pictures=files.filter(f=>type(f)===1&&imageAt(f,1))
 const last=P.last&&file(P.last),drafts=Object.values(P.drafts),pending=P.records.filter(r=>needs(r)||r.follow20)
 const queue=(P.handoffs||[]).filter(h=>h.status==='pending')
 const latest=[...P.records].reverse().slice(0,4)
 const current=current17()?.问题||P.task14||P.brief
 const target=demoProject?nm12('P08 '):pictures[0]||files[0]
 const thumb=(f,page=1)=>{const src=f&&imageAt(f,page);return src?'<img alt="" src="'+esc(src)+'">':ic('file')}
 const pair=demoProject?[nm12('方案1-正'),nm12('方案2-正')]:pictures.slice(0,2)
 const hero=demoProject?demo.hero:pictures[0]&&imageAt(pictures[0],1)
 const cover=demoProject?file('f94'):files.find(f=>isDoc(f))||pictures[1]
 const card=(act,imgs,tag,title,desc)=>'<button type="button" data-start="'+act+'"><span>'+imgs+'</span><div><small>'+tag+'</small><b>'+esc(title)+'</b><em>'+esc(desc)+'</em></div></button>'
 const row=(act,title,sub,tag)=>'<button class="row05" data-start="'+act+'"><div><b>'+esc(title)+'</b><small>'+esc(sub)+'</small></div><span>'+esc(tag)+'　→</span></button>'
 const title=r=>r.title20||(!r.autoTitle&&r.part)||r.note||'设计判断'
 root.innerHTML=`<main class="dash05">
 <div class="top05"><div><b>项目工作台</b><button class="text entry06" onclick="intro06.open()">新手教程</button><button class="text entry06" onclick="openStorage071(this)">安装与存储</button>　${b('projects',ic('swap')+'切换项目','text')}${!demoProject?b('project:demo','打开冰箱脱敏样例','text'):''}</div><div class="wrap"><form class="finder05"><input type="search" aria-label="搜索项目依据" placeholder="${demoProject?'查依据，如 把手 锻造':'查部件、工艺或经验'}" maxlength="120"><button class="text" aria-label="查找依据">${ic('search')}</button></form>${b('profile',esc(P.author||'填写署名'),'text')}${b('import',ic('upload')+'导入项目','soft')}</div></div>
 ${intro06.home()}<section class="y22hero ${demoProject?'':'local05'}">${hero?'<img alt="" src="'+esc(hero)+'">':''}<div><small>${esc(nature20())}　 /　${files.length} 份资料　 ·　 ${P.records.length} 条设计记录</small>
 <h1>${esc(P.name)}</h1><p>${esc(current|| (last?'上次查看 · '+last.name:'从项目资料中查找设计依据，记录方案选择和待核条件。'))}</p>
 <div class="wrap">${last?b('resume','继续上次标注　→','btn'):b('library','浏览项目资料　→','btn')}${b('note','直接写经验','alt')}${demoProject?'<button class="alt" onclick="material04Panel()">按部件核对</button>':''}</div></div></section>
 <div class="y22paths">
 ${card('express',thumb(target),'01　专业表达',demoProject?'讲讲瓶座的细节':'记录设计判断',demoProject?'从观察到判断，补充适用条件':target?.name||'直接写下经验')}
 ${card('compare',pair.map(f=>thumb(f)).join('')||ic('layers'),'02　方案比较',pictures.length<2?'准备对照资料':demoProject?'对照两种门体方案':'对照两张方案图',pictures.length<2?'需要两张可预览图片':'标出差异，解释为什么这样选')}
 ${card('find',thumb(cover,demoProject?3:1),'03　知识发现',demoProject?'追查材料依据':'查找设计依据','回到原页，核对适用范围')}</div>
 ${banner06()}<div class="columns05"><section><div class="top05"><h2>${latest.length||last?'继续工作':'从资料开始'}</h2>${b('library','全部资料　→','text')}</div>
 ${last?row('last',last.name,'上次标注','继续'):''}
 ${latest.map((r,i)=>row('r'+i,title(r),[r.file?fileName(r.file)+' · 第 '+(r.page||1)+' 页':'独立经验',r.by].filter(Boolean).join('　'),pending.includes(r)?'待核实':'回看')).join('')}
 ${!latest.length&&!last?files.slice(0,3).map((f,i)=>row('f'+i,f.name,phase(f)||'项目资料','打开')).join(''):''}</section>
 <section><div class="top05"><h2>项目待办</h2><small>本项目全部署名</small></div>
 ${row('drafts','未完成草稿',drafts[0]?.note||'查看已暂存的讲解',String(drafts.length))}
 ${row('pending','待核实记录',pending.length?title(pending[0]):'检查依据、例外和待验证条件',String(pending.length))}
 ${row('handoff','待接收交付',queue.length?queue[0].sender+' → '+queue[0].recipient:'查看接收、退回及重交记录',String(queue.length))}
 </section></div>
 ${bank17().length?desk17():''}
 <div class="bottom05">${b('v16-objects','对象索引','text')}${b('q17-demo','试试两个问题','text')}<button class="text" data-start="extra">更多工具　＋</button></div>
 </main>`
 const main=root.querySelector('.dash05')
 main.querySelector('.finder05').onsubmit=e=>{e.preventDefault();discover22(e.target.querySelector('input').value.trim())}
 main.onclick=e=>{
  const key=e.target.closest('[data-start]')?.dataset.start
  if(!key)return
  if(key==='express')return target?openWork(target.id):main.querySelector('[data-a=note]').click()
  if(key==='compare')return pictures.length>=2?compare22():main.querySelector('[data-a=import]').click()
  if(key==='find')return discover22(demoProject?'瓶座':'')
  if(key==='last')return openWork(last.id)
  if(key==='drafts')return drafts.length?main.querySelector('[data-a=drafts]').click():toast('当前项目没有未完成草稿')
  if(key==='handoff')return window.ledger05()
  if(key==='pending'){journal22();const sel=document.querySelector('.y22book select');sel.selectedIndex=2;sel.dispatchEvent(new Event('input',{bubbles:true}));return}
  if(key==='extra'){
    const extra=main.querySelector('.y22more')
    if(extra)extra.remove()
    else main.insertAdjacentHTML('beforeend','<section class="y22more">'+gallery20()+(bank17().length?'':desk17())+entry12()+'</section>')
    return
  }
  if(key[0]==='f')return openWork(files[Number(key.slice(1))].id)
  if(key[0]==='r'){const rec=latest[Number(key.slice(1))];openWork(rec.file,{rec})}
 }
 if(drafts.length)main.insertAdjacentHTML('beforeend','<button hidden data-a="drafts"></button>')
}
/* Interactive lessons */
// Practice stays inside this tab and never calls the workspace save or handoff APIs.
const intro06=(()=>{
 const key='yanji.classroom.1'
 let data={work:{},last:0},paused=false
 try{const old=JSON.parse(sessionStorage.getItem(key));if(old&&old.work&&Number.isInteger(old.last)&&old.last>=0&&old.last<5)data=old}catch{}
 const pic=(name,n=1)=>demo.files.find(f=>f.name.startsWith(name))?.pages?.[n-1]||''
 const courses=[
 ['接手项目','选对版本，核对读数','2 分钟',lessonStart,'首页 → 导入项目 → 核验项目资料','两份不同版本的规格不能混用。确认文件、版次和页码，再判断两路识别的差异。'],
 ['写出设计判断','用材料表和脚注限定结论','3 分钟',lessonProof,'冰箱样例 → 按部件核对 → 据此写经验','把看到的现象、原文的限制和仍待验证的内容分开记录。'],
 ['比较两种方案','标出对应位置，解释取舍','3 分钟',lessonPair,'方案比较 → 带回标注 → 保存本条','选同一视角，分别标记同一个细节。可见差异支持观察，性能判断还需试验。'],
 ['查找与复用依据','从经验线索追到原页','2 分钟',lessonSearch,'知识发现 → 查看原页 → 引用到当前草稿','搜索部件和工艺词，区分已有经验与文件原文，核对版本和适用对象。'],
 ['完成交接','退回、修订、重交与接收','3 分钟',lessonSend,'经验册 → 交付 → 交付记录','退回时写清缺失的条件。修订后比较两个版本，接收只确认交接。']
 ]
 const count=()=>courses.filter((_,i)=>data.work[i]?.complete).length
 function save(){try{sessionStorage.setItem(key,JSON.stringify(data))}catch{paused=true}}
 function home(){
   if(data.hide||count()===courses.length)return ''
   const unfinished=courses.findIndex((_,k)=>!data.work[k]?.complete)
   const active=data.work[data.last]?.complete?unfinished:data.last
   const resume=!!data.work[active]||count()>0
   return `<div class="lcWelcome"><div><b>${resume?'继续新手教程':'初次使用研集？'}</b><span>${resume?esc(courses[active][0])+'　·　已完成 '+count()+'/5':'用一份冰箱设计任务，练习从接手资料到交付。练习不会写入当前项目。'}</span></div><div><button class="soft" onclick="intro06.open(${resume?active:-1})">${resume?'接着练习':'看入门视频'}</button><button class="text" onclick="intro06.hide(this)">暂不提示</button></div></div>`
 }
 function hide(btn){data.hide=true;save();btn.closest('.lcWelcome').remove()}
 function open(start=-1){
   if(document.querySelector('dialog.class06'))return
   const win=document.createElement('dialog')
   win.className='class06';win.setAttribute('aria-label','研集新手教程')
   win.innerHTML=`<header><div><b>研集</b><span>新手教程</span><small>视频与练习</small></div><button class="text" data-leave>退出教程　×</button></header><div class="lcLayout"><nav aria-label="课程目录"></nav><div class="lcRight"><div class="lcPage"></div><div class="lcFeedback" role="status" hidden></div></div></div>`
   const el=q=>win.querySelector(q),page=el('.lcPage'),nav=el('nav'),notice=el('.lcFeedback')
   win.addEventListener('keydown',e=>e.stopPropagation())
   win.addEventListener('keyup',e=>e.stopPropagation())
   win.addEventListener('click',e=>e.stopPropagation())
   win.addEventListener('input',e=>e.stopPropagation())
   win.addEventListener('change',e=>e.stopPropagation())
   el('[data-leave]').onclick=()=>win.close()
   win.onclose=()=>{
     save();win.remove()
     const welcome=document.querySelector('.lcWelcome')
     if(welcome)welcome.outerHTML=home()
   }
   document.body.append(win);win.showModal()
   const feedback=(text,ok=false)=>{notice.hidden=!text;notice.classList.toggle('good',ok);notice.textContent=text}
   function show(i,summary=false){
     if(!win.open)return
     feedback('')
     const n=count(),next=courses.findIndex((_,k)=>!data.work[k]?.complete)
     nav.innerHTML=`<button data-ch="-1" class="${i<0?'here':''}">▶　入门视频</button><div class="lcProgress">已完成 ${n} / 5 章<progress max="5" value="${n}"></progress></div>`+
       courses.map(([title,desc,time],k)=>`<button data-ch="${k}" class="${k===i?'here':''}"><i>${data.work[k]?.complete?'✓':'0'+(k+1)}</i><span>${title}<small>${data.work[k]?.complete?'已完成':data.work[k]?'继续练习':time}</small></span></button>`).join('')+
       '<p>刷新本标签页可续练。关闭标签页后进度清除。请使用示例内容，勿填写企业敏感信息。</p>'
     nav.querySelectorAll('button').forEach(b=>b.onclick=()=>show(+b.dataset.ch,!!data.work[b.dataset.ch]?.complete))
     page.scrollTop=0
     if(i<0){
       const chosen=data.work[data.last]&&!data.work[data.last].complete?data.last:Math.max(next,0)
       const scenes=[[0, "导入选图"], [44.44, "画框调框"], [84.1, "引用依据"], [112.42, "说明保存"], [134.36, "回看标注"], [158.19, "知识发现"], [189.64, "方案比较"], [224.36, "感性评价"], [300.12, "交付退回"], [329.09, "修订接收"]]
       page.innerHTML=`<div class="filmTop"><h2>从导入资料到交付接收</h2><button class="soft" data-begin>${n===5?'回顾练习':data.work[chosen]?'继续练习':'动手练习'}　→</button></div>
       <div class="filmStage"><video controls playsinline preload="metadata" src="./intro06.mp4?v=full2" aria-label="研集全流程，导入、画框、比较、感性评价、交付和接收"></video>
       <button class="filmCover" data-play><img alt="" src="${pic('P08 ')}"><span><small>研集　 /　入门视频　 06:37</small><strong>画框、写判断<br>到交付复核</strong><b>▶　播放视频</b></span></button></div>
       <div class="filmChaps">${scenes.map(([at,title])=>`<button data-at="${at}"><small>0${Math.floor(at/60)}:${String(Math.floor(at%60)).padStart(2,'0')}</small>${title}</button>`).join('')}</div>
       <p class="lcSub">点击时间点跳转。画框见 00:44，调整角点见 01:07，感性评价见 03:44。</p>`
       const v=el('video'),cover=el('[data-play]'),buttons=page.querySelectorAll('[data-at]')
       function play(at){
         cover.hidden=true
         if(at!==undefined)v.currentTime=at
         v.play().catch(()=>{if(win.open&&v.isConnected&&v.error)feedback('视频暂时无法播放，请重启研集服务后重试。')})
       }
       cover.onclick=()=>play()
       buttons.forEach(btn=>btn.onclick=()=>play(Number(btn.dataset.at)))
       v.ontimeupdate=()=>buttons.forEach((btn,k)=>btn.classList.toggle('active',v.currentTime>=scenes[k][0]&&v.currentTime<(scenes[k+1]?.[0]??Infinity)))
       v.onended=()=>feedback('看完了。点「动手练习」从接手项目开始，或直接选第 2 章核对瓶座材料。',true)
       el('[data-begin]').onclick=()=>show(chosen,n===5)
       return
     }
     data.last=i
     const s=data.work[i]??={step:0}
     const [title,subtitle,time,lesson,route,take]=courses[i]
     save()
     page.innerHTML=`<div class="lcTitle"><div><small>第 ${i+1} 章　 /　 ${subtitle}</small><h2 tabindex="-1">${title}</h2></div><button class="text" data-reset>重新练习</button></div>
     <div class="lcHint lcRoute">工作台路径　${route}</div><div class="lcBody"></div>`
     const root=el('.lcBody')
     el('[data-reset]').onclick=()=>{
       if(!confirm('清除本章的练习进度并重新开始？其他章节和工作台记录会保留。'))return
       delete data.work[i];show(i)
     }
     if(summary){
       root.innerHTML=`<div class="lcFinish"><strong>✓</strong><h2>${count()===5?'五章练习已完成':'本章练习已完成'}</h2><p>${take}</p><div class="lcTools"><button class="soft" data-look>回看练习</button><button class="btn" data-next>${next<0?'返回工作台':'继续学习 · '+courses[next][0]+'　→'}</button></div></div>`
       el('[data-look]').onclick=()=>show(i)
       el('[data-next]').onclick=()=>next<0?win.close():show(next)
     }else{
       lesson({root,s,save,pic,feedback,go(step){s.step=step;show(i)},done(){s.complete=true;show(i,true)}})
     }
     if(paused)feedback('本标签页无法保存进度，刷新后可能丢失练习。')
     el('.lcTitle h2').focus({preventScroll:true})
   }
   show(start)
 }
 return {open,home,hide}
})()

function lessonProof(c) {
  const {root,s,go,save,feedback,done,pic}=c
  const step=s.step||0, src=pic('工业定型书',3)
  const names=['观察','依据','待验证项']
  const keys=['observation','basis','check']
  const hints=['第 6 行的材质栏怎样描述玻璃？','哪份文件、哪一页的哪条脚注限定了用途？','若要用于量产，还需要谁确认什么？']
  const button=(key,label,style='btn')=>'<button type="button" class="'+style+'" data-proof="'+key+'">'+label+'</button>'
  const choice=(key,label)=>button(key,label,'lcChoice')
  const crop=(x,y,w,h,alt)=>'<div class="lpCrop" style="aspect-ratio:'+w+'/'+h+'"><img alt="'+alt+'" src="'+esc(src)+'" style="width:'+192000/w+'%;left:'+(-100*x/w)+'%;top:'+(-100*y/h)+'%"></div>'
  const row=crop(976,637,822,71,'第 6 行 搁架与门上瓶座')
  const foot=crop(974,899,584,90,'色板与工艺样件要求及瓶座专用脚注')
  const proof='<div class="lpDetails"><b>第 6 行 · 部件和材质</b>'+row+'<b>表下前两条脚注 · 适用范围</b>'+foot+'</div>'
  const page='<div class="lpPage"><img src="'+esc(src)+'" alt="工业定型书第 3 页全图"><i></i><i></i></div>'
  const tools=(prev,next)=>'<div class="lcTools">'+(prev?button('back',prev,'text'):'')+(next?button('next',next):'')+'</div>'
  const frames=[
    ()=>'<h3>门上瓶座可以直接按玻璃量产吗？</h3><div class="lcCols"><div>'+page+'<small>工业定型书 · 第 3 页（图内 02 / 02）</small></div><div class="lcCard"><b>先读橙框，再看绿框</b><p>橙框的第 6 行列了两个部件。绿框的第二条脚注具体点名了哪个部件？</p>'+button('zoom',s.zoom?'收起放大图':'放大材料行与脚注','soft')+'</div></div>'+(s.zoom?proof+tools('','我读完了，判断用途'):''),
    ()=>'<h3>评审会上，你会怎样回答？</h3>'+proof+choice('production','定型书写了玻璃，量产就按玻璃执行。')+choice('display','瓶座按展示要求设为玻璃，量产选材还需另行评估。')+choice('reject','既然还要评估，就应排除玻璃。')+(s.reason?'<div class="lcHint">脚注说明的是展示用途，量产材料仍未确定。把这个区别写给下一位工程师。</div>':'')+tools('回看原页',s.reason?'写下判断':''),
    ()=>'<h3>把判断写成同事能复核的记录</h3><details class="lpRef"><summary>查看工业定型书第 3 页摘录</summary>'+proof+'</details>'+keys.map((k,i)=>'<label class="lpField"><b>'+names[i]+'</b><textarea rows="2" maxlength="500" data-proof-field="'+k+'" placeholder="'+hints[i]+'">'+esc(s[k]||'')+'</textarea></label>').join('')+'<small>只保存到练习区。请自行核对内容，课堂只检查三项是否填写。</small>'+tools('返回判断','保存练习记录'),
    ()=>'<h3>已保存 · 回看这条设计判断</h3><div class="lcCols"><div class="lcCard">'+keys.map((k,i)=>'<b>'+names[i]+'</b><p class="lpNote">'+esc(s.record[k])+'</p>').join('')+'</div><div><b>依据 · 工业定型书第 3 页</b><p>对照原图检查部件、展示条件和量产限制。发现遗漏可以返回修改。</p>'+button('review','回看原图','soft')+'</div></div>'+(s.reviewed?page+proof:'')+tools('修改记录',s.reviewed?'换一个部件试试':''),
    ()=>'<h3>同一行的搁架，也适用瓶座脚注吗？</h3>'+row+choice('both','适用。同一行的部件共享所有脚注。')+choice('shelf','不能直接套用。保留表内展示设定，另查搁架的量产依据。')+choice('approved','不适用，说明搁架已经获准使用玻璃量产。')+(s.transfer?'<div class="lcHint">第 6 行共享展示设定，第二条脚注只点名瓶座。没有专项脚注也不能推断量产已批准。色彩与纹理仍需色板和工艺样件确认。</div>'+foot:'')+tools('回看记录',s.transfer?'完成本章':'')
  ]
  if(step>=3&&!s.record)return go(2)
  root.innerHTML='<div class="lpLesson">'+(frames[step]||frames[0])()+'</div>'
  const el=root.querySelector('.lpLesson')
  el.oninput=e=>{
    const k=e.target.dataset.proofField
    if(keys.includes(k)){s[k]=e.target.value;save()}
  }
  el.onclick=e=>{
    const key=e.target.closest('[data-proof]')?.dataset.proof
    if(!key)return
    const more=()=>{save();lessonProof(c);root.querySelector('.lpLesson .lcTools')?.scrollIntoView({block:'nearest'})}
    if(key==='back')return go(step-1)
    if(key==='zoom'){s.zoom=!s.zoom;return more()}
    if(key==='review'){s.reviewed=true;return more()}
    if(key==='display'||key==='shelf'){
      s[key==='display'?'reason':'transfer']=true
      more();return feedback(key==='display'?'判断正确，展示设定不能代替量产评估。':'正确，先核对脚注点名的部件。',true)
    }
    const errors={
      production:'请读第二条脚注的后半句。量产选材仍需另行评估。',
      reject:'需要评估表示结论未定，不能提前排除玻璃。',
      both:'共享材料行不等于共享专项脚注。回看脚注开头的部件名。',
      approved:'缺少搁架专项说明，不能推断已经获批。'
    }
    if(errors[key]){
      if(s[step===1?'reason':'transfer']){s[step===1?'reason':'transfer']=false;more()}
      return feedback(errors[key])
    }
    if(key!=='next')return
    if(step===2){
      for(const k of keys)if(!s[k]?.trim()){
        el.querySelector('[data-proof-field="'+k+'"]').focus()
        return feedback('请补充'+names[keys.indexOf(k)]+'。')
      }
      s.record=Object.fromEntries(keys.map(k=>[k,s[k].trim()]))
      s.reviewed=false;s.transfer=false
    }
    if(step===4)return done()
    go(step+1)
  }
}

function lessonPair(c){
 const {root,s,go,save,feedback,done,pic}=c
 s.step??=0
 s.points??=[null,null]
 const titles=['方案 1','方案 2'], choices=['优先方案 1','优先方案 2','暂不取舍']
 const by=id=>root.querySelector('#'+id)
 const field=(key,label,hint)=>'<label>'+label+'<textarea id="lp-'+key+'" rows="2" maxlength="450" placeholder="'+esc(hint)+'">'+esc(s[key]||'')+'</textarea></label>'
 const plate=(i,edit)=>{
   const src=pic('方案'+(i+1)+'-正',1)
   const p=s.points[i]
   return '<div><div class="bar"><b>'+titles[i]+' · 正视</b><small id="lp-status'+i+'">'+(p?'已标 ①':'待选点')+'</small></div><div class="lpStage">'+
    (src?'<button type="button" id="lp-img'+i+'" class="lpImage" aria-label="'+titles[i]+'正视图，按回车选中心，方向键微调" '+(edit?'':'disabled')+'><img draggable="false" alt="'+titles[i]+'正视图" src="'+esc(src)+'"><span class="lpDot" '+(p?'style="left:'+p[0]*100+'%;top:'+p[1]*100+'%"':'hidden')+'>1</span></button>':'缺少正视图，请重新打开课堂')+'</div></div>'
 }
 const pair=edit=>'<div class="lpGrid">'+[0,1].map(i=>plate(i,edit)).join('')+'</div>'
 const tools=(label,prev)=>'<div class="lcTools">'+(prev?'<button id="lp-back" class="soft">上一步</button>':'')+'<button class="btn" id="lp-next">'+label+'</button></div>'
 const preview=()=>'<div class="lcCard lpPreview"><b>'+esc(s.topic)+' · '+choices[s.choice]+'</b><div class="lpGrid">'+['a','b'].map((k,i)=>'<div><small>'+titles[i]+' · ①</small><p>'+esc(s[k])+'</p></div>').join('')+'</div><small>取舍依据</small><p>'+esc(s.reason)+'</p><small>待验证</small><p>'+esc(s.gap)+'</p></div>'
 const changed=()=>{s.saved=false;save()}
 const step=s.step
 let view=''
 if(step===0){
  view='<b>在两张正视图上标出同一处细节</b><p>例如，依次点两图中上部门板的中缝。两点都标为 ①，再点可移动。图上比例不能证明实物尺寸。</p>'+pair(true)+'<label>比较对象<input id="lp-topic" maxlength="60" placeholder="例如，上部门板中缝" value="'+esc(s.topic||'')+'"></label>'+tools('写两处观察',false)
 }else if(step===1){
  view='<b>① '+esc(s.topic)+' · 分别写下能从图上看到的现象</b>'+pair(false)+'<div class="lpGrid">'+field('a','方案 1','观察线条、分割或轮廓')+field('b','方案 2','同一部位有什么不同或相同？')+'</div>'+tools('说明取舍',true)
 }else if(step===2){
  view='<div class="lcCard"><b>① '+esc(s.topic)+'</b><p>方案 1　'+esc(s.a)+'</p><p>方案 2　'+esc(s.b)+'</p></div><div class="wrap lpOptions">'+choices.map((v,i)=>'<button class="lcChoice" id="lp-pick'+i+'" aria-pressed="'+(s.choice===i)+'">'+v+'</button>').join('')+'</div>'+field('reason','为什么这样选？','结合使用场景说明收益与代价，或解释暂不取舍的原因。')+field('gap','还缺什么依据？怎么验证？','例如，从工程图核对间隙，用样机确认开门干涉。')+tools('带回练习记录',true)
 }else{
  view='<div class="lcHint">'+(s.saved?'练习记录已保存。请回看两处标记和判断。':'比较已带回，尚未保存。请核对标记、观察和待验证条件。')+'</div>'+pair(false)+preview()+tools(s.saved?'完成本章':'保存练习记录',true)
 }
 root.innerHTML='<section class="lpLesson lpStep'+step+'">'+view+'</section>'
 root.scrollTop=0
 if(step)by('lp-back').onclick=()=>go(step-1)
 for(const key of ['topic','a','b','reason','gap']){
   const el=by('lp-'+key)
   if(el)el.oninput=()=>{s[key]=el.value;changed()}
 }
 if(step===0)for(let i=0;i<2;i++){
   const el=by('lp-img'+i)
   if(!el)continue
   const place=(x,y)=>{
    if(!el.firstElementChild.naturalWidth)return feedback('请等待图片加载完成。')
    const clamp=v=>Math.max(0,Math.min(1,v))
    s.points[i]=[clamp(x),clamp(y)]
    const dot=el.lastElementChild
    dot.hidden=false
    dot.style.left=s.points[i][0]*100+'%'
    dot.style.top=s.points[i][1]*100+'%'
    by('lp-status'+i).textContent='已标 ①'
    changed()
   }
   el.onclick=e=>{
    const r=el.getBoundingClientRect()
    if(!e.detail)return place(...(s.points[i]||[.5,.5]))
    place((e.clientX-r.left)/r.width,(e.clientY-r.top)/r.height)
   }
   el.onkeydown=e=>{
    const inc={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[e.key]
    if(!inc)return
    e.preventDefault()
    const [x,y]=s.points[i]||[.5,.5]
    place(x+inc[0]*.01,y+inc[1]*.01)
   }
 }
 if(step===2)choices.forEach((v,i)=>by('lp-pick'+i).onclick=()=>{
   s.choice=i;changed()
   choices.forEach((_,j)=>by('lp-pick'+j).setAttribute('aria-pressed',String(i===j)))
 })
 by('lp-next').onclick=()=>{
  if(step===0&&s.points.some(p=>!p))return feedback('两张图各选一个对应点，再继续。')
  if(step===2&&!choices[s.choice])return feedback('请选择优先方案，证据不足可选暂不取舍。')
  for(const key of [['topic'],['a','b'],['reason','gap'],[]][step]){
   if(!s[key]?.trim()){by('lp-'+key).focus();return feedback('请补充'+({topic:'比较对象',a:'方案 1 的观察',b:'方案 2 的观察',reason:'取舍依据',gap:'待验证条件和方法'})[key]+'。')}
  }
  if(step<3)return go(step+1)
  if(s.saved)return done()
  s.saved=true
  go(3)
 }
}

function lessonSend(c) {
  const {root, s, go, save, feedback, done} = c
  const step = s.step || 0
  const original = '门上瓶座采用玻璃，外观为透明浅青。'
  const quote = '瓶座材质按前期展示要求设为玻璃；量产选材需另行评估。'
  const reason = '请标明玻璃仅用于前期展示，补充量产选材的待核事项。'
  const revised = '门上瓶座前期展示设定为玻璃，外观为透明浅青。量产选材需另行评估。'
  const role = ['设计师','接收工程师','设计师','接收工程师','交接完成'][step]
  const title = ['署名并交付瓶座说明','核对定型书，决定是否接收','按退回意见修订后重新交付','对照两次交付，确认接收范围','查看模拟交接记录'][step]
  const source = '<aside class="lcCard"><b>工业定型书 · 第 3 页</b><p>编号 6　搁架／门上瓶座<br>材质　玻璃（展示设定）</p><div class="lcHint">脚注原文<br>“'+quote+'”</div></aside>'
  const sender = esc(s.sender || '')
  const recipient = '结构工程师小周'
  const route = '<div class="lsRoute">'+sender+' → '+recipient+'</div>'
  const first = '<section class="lcCard"><b>第一次交付</b><p>'+original+'</p></section>'
  const change = '<section class="lcCard"><b>第二次交付</b><p>'+revised+'</p><b>后续核对</b><p>'+esc(s.action || '')+'</p></section>'
  const choice = (id,text) => '<button type="button" class="lcChoice" data-send="'+id+'">'+text+'</button>'
  const main = (id,text) => '<button type="button" class="btn" data-send="'+id+'">'+text+'</button>'
  const field = (id,label,placeholder,value) => '<label class="lsField">'+label+'<input type="text" data-send="'+id+'" maxlength="'+(id==='sender'?20:120)+'" placeholder="'+placeholder+'" value="'+esc(value || '')+'"></label>'
  let body, tools
  if (step === 0) {
    body = '<div class="lcCols">'+first+'<section class="lcCard"><b>接收人 · '+recipient+'</b>'+field('sender','练习署名（请用代号）','例如：设计师小林',s.sender)+'</section></div><p>这份说明已关联定型书。先交付初稿，再换到接收人的视角核对依据。</p>'
    tools = main('send','交付初稿')
  } else if (step === 1) {
    body = route+'<div class="lcCols">'+first+source+'</div><p>接收人能据此把玻璃写入量产要求吗？请选择处理意见。</p>'
    tools = choice('approve','接收，按玻璃量产')+choice('return','退回：'+reason)
  } else if (step === 2) {
    body = '<div class="lcHint">'+recipient+' 退回　'+reason+'</div><div class="lcCols">'+source+'<section class="lcCard"><b>选择修订后的说明</b>'+choice('wrong','展示和量产均采用玻璃。')+choice('revise',revised)+'</section></div>'+
      field('action','补写下一步由谁核对什么','例如：请结构工程师核对量产候选材料的抗冲击试验记录。',s.action)
    tools = main('resend','重新交付给小周')
  } else if (step === 3) {
    body = route+'<div class="lcHint">上次退回　'+reason+'</div><div class="lcCols">'+first+change+'</div><p>对照两版，哪一项仍未确定？</p>'
    tools = choice('wrongDiff','前期展示的材质')+choice('diff','量产选材及验证结果')+main('accept','确认接收')
  } else {
    body = route+'<div class="lcHint">已接收第二次交付。小周已收到修订说明，量产选材仍待评估。</div>'+
      '<ol><li>'+sender+' 交付初稿</li><li>小周退回　'+reason+'</li><li>'+sender+' 补充展示限定并重新交付</li><li>小周核对差异并接收</li></ol>'+change
    tools = main('finish','完成本章')
  }
  root.innerHTML = '<div class="lsPractice"><div class="bar"><b>模拟交接 · '+role+'</b><small>仅课堂练习，不发送到项目</small></div><h3>'+title+'</h3>'+body+'<div class="lcTools">'+tools+'</div><small>接收仅确认交接，不代表技术批准。</small></div>'
  const el = id => root.querySelector('[data-send="'+id+'"]')
  const on = (id,fn) => { if (el(id)) el(id).onclick = fn }
  for (const name of ['sender','action']) {
    if (el(name)) el(name).oninput = () => { s[name] = el(name).value; save() }
  }
  function select(id,state) {
    if (el(id)) el(id).setAttribute('aria-pressed',String(!!state))
  }
  select('revise',s.revised)
  select('diff',s.checked)
  on('send',()=>{
    const value = el('sender').value.trim()
    if (!value || value === recipient || value === '小周') return feedback('请填一个区别于接收人的练习代号。')
    s.sender = value
    go(1)
  })
  on('approve',()=>feedback('定型书只确认前期展示设定。请退回并要求设计师写清量产限制。'))
  on('return',()=>go(2))
  on('wrong',()=>{
    s.revised = false; select('revise',false); save()
    feedback('脚注没有确定量产材料，请保留待评估事项。')
  })
  on('revise',()=>{
    s.revised = true; select('revise',true); save()
    feedback('已限定使用阶段。请补充核对任务。',true)
  })
  on('resend',()=>{
    if (!s.revised) return feedback('请先选择符合原件脚注的修订说明。')
    const value = el('action').value.trim()
    if (!value) return feedback('请写明由谁核对什么。')
    s.action = value
    go(3)
  })
  on('wrongDiff',()=>{
    s.checked = false; select('diff',false); save()
    feedback('展示设定已明确，请再看第二次交付中的量产限定。')
  })
  on('diff',()=>{
    s.checked = true; select('diff',true); save()
    feedback('核对完成。接收时仍需保留量产待核事项。',true)
  })
  on('accept',()=>{
    if (!s.checked) return feedback('请先对照两版，选出尚未确定的事项。')
    go(4)
  })
  on('finish',()=>done())
}

function lessonStart({root,s,save,go,feedback,done}){
 const q=k=>root.querySelector(k)
 const docs=['瓶座试制要求　Rev. A　已替换','瓶座试制要求　Rev. B　当前版','外观效果图　展示提案']
 if(!s.step){
   root.innerHTML=`<h3>收到三个文件，先核对哪一份？</h3><p>你负责试制。任务单要求使用 B 版确认瓶座样件的载荷条件。请选择本次要核验的文件。</p>
    <div class="lcCard"><small>模拟导入　 /　 试制批次 02</small>${docs.map((d,i)=>'<button class="lcChoice" data-doc="'+i+'">'+d+'</button>').join('')}</div>
    <div class="lcTools"><button class="text" data-help>给我提示</button></div>`
   q('[data-help]').onclick=()=>feedback('先看版本，再看资料性质。效果图不能提供试验载荷。',true)
   root.querySelectorAll('[data-doc]').forEach((b,i)=>b.onclick=()=>i===1?go(1):feedback(i?'效果图描述外观，请找有试制要求的文件。':'这份资料已经被 B 版替换。即使文件名相同，也需要核对版次。'))
 }else if(s.step===1){
   root.innerHTML=`<h3>两路都读出了数字，哪一个能引用？</h3><div class="lcCols"><div class="lcPaper"><small>练习原件　 /　 REV. B　 P. 2</small><h3>瓶座试制要求</h3><p>试验环境　23 ± 2 °C</p><p>目标载荷　<mark>1.5 kg</mark></p><p>保持时间　24 h</p><small>条件示例，仅用于教学</small></div><div class="lcCard"><b>原件交叉核验 · 模拟结果</b><p>识别 1　15 kg</p><p>识别 2　1.5 kg</p><label>按原件填写目标载荷，保留单位<input data-reading placeholder="数值和单位" maxlength="30" value="${esc(s.value||'')}"></label><div class="lcTools"><button class="btn" data-confirm>确认读数</button></div></div></div><p class="lcSub">原件文字、识别候选和你的判断需要分开保留。不要输入真实项目信息。</p>`
   q('[data-reading]').oninput=e=>{s.value=e.target.value;save()}
   q('[data-confirm]').onclick=()=>/^1[.]50*kg$/i.test((s.value||'').normalize('NFKC').replace(/\s/g,''))?go(2):feedback('请检查原件中 1 和 5 之间的小数点。单位是 kg，不能省略。')
 }else{
   root.innerHTML='<h3>确认读数之后，可以写什么？</h3><p class="lcHint">已对照原件 · 试制要求 Rev. B，第 2 页，目标载荷 1.5 kg。</p><button class="lcChoice" data-pass>瓶座已经通过 1.5 kg 载荷测试。</button><button class="lcChoice" data-fact>要求在 1.5 kg 下保持 24 h，是否通过还需试验报告。</button>'
   q('[data-pass]').onclick=()=>feedback('要求给出了试验条件，没有记录试验结果。请区分目标和实测。')
   q('[data-fact]').onclick=done
 }
}
function lessonSearch({root,s,save,go,feedback,done,pic}){
 const q=k=>root.querySelector(k)
 const docs=[{title:'已有经验 · 方案 B',text:'立体把手看起来更好握，建议用样件验证。',kind:'练习意见'},...[20,15].map((n,i)=>({title:'设计报告 · 第 '+n+' 页',text:OCR13[demo.files.find(f=>f.name==='设计报告.pdf').hash][n-1].map(l=>l[0]).join(' '),kind:i?'方案 B':'方案 A',page:n}))]
 if(!s.step){
   root.innerHTML=`<h3>找出方案 B 把手工艺的原始出处</h3><p>先搜部件，再用工艺词缩小范围。经验可以提供线索，引用前要打开原件。</p><div class="lcQuery"><input type="search" aria-label="练习检索" placeholder="例如，把手 或 把手 锻造" value="${esc(s.query||'')}" maxlength="60"><button class="soft">试搜「把手」</button></div><div class="lcHits"></div>`
   const input=q('input')
   function search(){
     s.query=input.value;save()
     const terms=s.query.toLowerCase().split(/\s+/).filter(Boolean)
     const box=q('.lcHits')
     box.innerHTML=terms.length?'':'<p class="lcSub">本次练习可查 2 页原件和 1 条经验。</p>'
     if(!terms.length)return
     docs.forEach((v,i)=>{
       if(!terms.every(t=>(v.title+v.kind+v.text).toLowerCase().includes(t)))return
       const b=document.createElement('button');b.className='lcChoice';b.dataset.hit=i
       b.innerHTML='<small>'+v.kind+'</small><b>'+v.title+'</b><span>'+esc(v.page?v.text.slice(v.text.indexOf('把手设计'),v.text.indexOf('把手设计')+64):v.text)+'</span>'
       b.onclick=()=>i===2?go(1):feedback(i?'这是方案 A 的一体把手。请核对方案字母和页码。':'这是工程师的判断。要说明锻造工艺，需找到报告中的原文。')
       box.append(b)
     })
     if(!box.children.length)box.textContent='没有找到。去掉一个词，或试试「把手」。'
   }
   input.oninput=search;q('.lcQuery button').onclick=()=>{input.value='把手';search()};search()
 }else{
   root.innerHTML=`<div class="lcCols"><div><button class="lcPageImg" title="点击放大或还原"><img alt="设计报告第 15 页" src="${pic('设计报告',15)}"></button><p class="lcSub">第 15 页　 /　 方案 B　·　点击原页可放大</p><div class="lcHint">原文摘录<br>立体 L 型金属把手：加厚不锈钢实心锻造</div></div><div><h3>哪项判断得到这一页支持？</h3><button class="lcChoice" data-fact>方案 B 提出实心锻造的金属把手。</button><button class="lcChoice" data-wrong>两款把手均已通过握持舒适度试验。</button><div class="lcTools"><button class="text" data-back>返回检索</button></div></div></div>`
   q('.lcPageImg').onclick=e=>e.currentTarget.classList.toggle('large')
   q('[data-back]').onclick=()=>go(0)
   q('[data-wrong]').onclick=()=>feedback('这页只描述方案 B 的设计和工艺。它没有提供两款方案的握持试验数据。')
   q('[data-fact]').onclick=()=>{s.cited=true;go(2)}
   if(s.step===2){
     q('.lcCols>div:last-child').innerHTML='<h3>练习草稿 · 已添加引用</h3><div class="lcCard">方案 B 提出实心锻造的金属把手。<p>依据　设计报告 · 第 15 页</p>适用范围　方案 B 外观提案<br>待核　样件握持体验</div><p class="lcSub">实际工作中，在标注页打开知识发现，选择原文并引用，再回原页核对。</p><button class="btn" data-done>完成本章</button>'
     q('[data-done]').onclick=done
   }
 }
}
