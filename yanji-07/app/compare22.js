function compare22(edit=false){
 const list=files.filter(f=>type(f)===1&&imageAt(f,1))
 if(list.length<2){alert('请先准备两张可预览的图片');return}
 const pair=s=>[1,2].map(n=>list.find(f=>f.name.startsWith('方案'+n+'-'+s)))
 const dlg22=document.createElement('dialog'),by=k=>dlg22.querySelector(k),all=k=>Array.from(dlg22.querySelectorAll(k))
 dlg22.id='cp22'
 let chosen22=list.filter(f=>chosen.has(f.id))
 let fs=chosen22.length===2?chosen22:pair('正').every(Boolean)?pair('正'):list.slice(0,2)
 const source=edit?d.compareData22:null
 if(edit&&!source)return
 // Display numbers change after removal, pair identity must persist.
 if(edit){
 if(source.ids[0]!==d.file){alert('主资料已变更，请重新建立比较');return}
 source.details??=[]
 source.pts[0].forEach((_,i)=>{(source.details[i]??={}).pairId??='initial-'+i})
 }
 const book=P.compare22??={pairs:{},edits:{}}
 const last=edit?source.ids:chosen22.length===2?null:book.last
 if(last){
 const restored=last.map(id=>list.find(f=>f.id===id))
 if(restored.every(Boolean))fs=restored
 else if(edit){alert('请先恢复两张对照原图');return}
 }
 const pairKey=()=>JSON.stringify(fs.map(f=>f.id))
 let scale=1,center=[.5,.5],pts=[[],[]],choice='',drag
 dlg22.innerHTML=`<div class="cpHead"><strong>方案比较　<small>设计取舍</small></strong><small>用同一编号标出两图对应细节，按住拖动可同步平移</small><button id="cpClose">退出　×</button></div>
 <div class="cpTools">${['正','侧'].filter(s=>pair(s).every(Boolean)).map(s=>'<button data-angle="'+s+'">'+s+'视对照</button>').join('')}<button id="cpLess">−</button><b id="cpScale"></b><button id="cpMore">＋</button><button id="cpFit">适合窗口</button><button id="cpUndo">撤销最近点位</button><small>缩放同步，图像比例不代表实物尺寸</small></div>
 <div class="cpBody">${['A','B'].map((s,i)=>`<section class="cpSide"><div class="cpLine"><span class="cpBadge">${s}</span><select aria-label="方案${s}">${list.map(f=>'<option value="'+esc(f.id)+'">'+esc(f.name)+'</option>').join('')}</select></div><div class="cpFrame"><div><img draggable="false"></div></div><small></small></section>`).join('')}
 <section class="cpForm"><b>这次比较，关注什么？</b><input id="cpPart" placeholder="例如门体分割、把手或侧面轮廓"><label>适用场景<input id="cpCond" placeholder="在哪种条件下选择？"></label>
 <div class="cpLine cpChoices">${['倾向 A','倾向 B','各有优势','尚不能判断'].map(t=>'<button>'+t+'</button>').join('')}</div>
 <label>依据与差异<textarea id="cpWhy" rows="3" placeholder="哪处细节影响了选择？"></textarea></label>
 <label>代价或例外<textarea id="cpAlt" rows="2" placeholder="放弃了什么？什么情况下会改变选择？"></textarea></label>
 <label>还缺什么依据<input id="cpNeed" placeholder="可选，填写后标为待核实"></label>
 <div class="cpFooter" style="flex-shrink:0;border-top:1px solid #dce6e7"><small id="cpMsg">生成新草稿，回到原图后保存。</small><button class="cpSave">带回标注　→</button></div></section></div>`
 document.body.append(dlg22);dlg22.showModal()
 let locked=-1,memos=[],details=[],moving=null
 const cancel=document.createElement('button')
 by('.cpTools').append(cancel)
 cancel.onclick=()=>moveMode()
 function moveMode(i,side){
 moving=i==null?null:{i,side}
 cancel.hidden=!moving
 cancel.textContent=moving?'点击 '+('AB'[side])+' 图重定第 '+(i+1)+' 点 · 取消':''
 all('.cpFrame').forEach((f,n)=>f.classList.toggle('cpMoving',n===side))
 }
 function describe(i){
 const rec=details[i]||{}
 return [['维度',rec.dimension],['A',rec.a],['B',rec.b],['差异',memos[i]],['取舍',rec.tradeoff]]
 .filter(([,v])=>v?.trim()).map(([k,v])=>k+'：'+v.trim()).join(' · ')
 }
 function removePair(i){
 if(!confirm('删除第 '+(i+1)+' 对位置及对应的观察与取舍？其余位置将重新编号。'))return
 const seen=[0,0],remaining=history.filter(side=>seen[side]++!==i)
 history.splice(0,history.length,...remaining)
 for(const rows of [...pts,memos,details])rows.splice(i,1)
 moveMode();by('#cpFit').click();paired();stash()
 }
 dlg22.addEventListener('keydown',e=>e.stopPropagation())
 by('.cpForm').insertAdjacentHTML('afterbegin','<div id="cpPairs"></div>')
 function paired(){
 const root=by('#cpPairs'),count=Math.min(...pts.map(x=>x.length))
 root.innerHTML=count?'<b>逐处对照</b><small>　点编号同步放大</small>':''
 for(let i=0;i<count;i++){
 const row=document.createElement('section');row.className='cpPair'
 row.innerHTML='<div class="cpLine"><button title="同步放大">'+(i+1)+'</button><button>重定 A</button><button>重定 B</button><button>删除</button></div>'
 const [zoom,a,b,del]=row.querySelectorAll('button')
 zoom.onclick=()=>{if(locked===i){by('#cpFit').click();return}locked=i;scale=2.5;center=[.5,.5];render22()}
 a.onclick=()=>moveMode(i,0);b.onclick=()=>moveMode(i,1);del.onclick=()=>removePair(i)
 const rec=details[i]??={}
 rec.pairId??=uid()
 for(const [key,label,hint] of [['dimension','维度','例如门体分缝'],['a','A 观察','图 A 可见的细节'],['b','B 观察','图 B 对应部位'],['memo','差异','这里有什么差异？'],['tradeoff','取舍','如何选择，有何代价？']]){
 const wrap=document.createElement('label'),input=document.createElement('input')
 wrap.textContent=label;input.placeholder=hint;input.setAttribute('aria-label','第'+(i+1)+'处'+label)
 input.value=(key==='memo'?memos[i]:rec[key])||''
 input.oninput=()=>{if(key==='memo')memos[i]=input.value;else rec[key]=input.value}
 wrap.append(input);row.append(wrap)
 }
 if(edit)row.insertAdjacentHTML('beforeend','<details class="cpDiff"><summary></summary><div></div></details>')
 root.append(row)
 }
 if(edit){
 source.details.forEach((r,i)=>{
 if(details.some(t=>t.pairId===r.pairId))return
 const item=document.createElement('details')
 item.className='cpDiff'
 item.innerHTML='<summary>已删除原位置 '+(i+1)+'</summary><div></div>'
 item.lastChild.textContent=rowsOf(source,i).map(([k,v])=>k+'　'+v).join('\n')
 root.append(item)
 })
 differences()
 }
 }
 function rowsOf(entry,i){
 const r=entry.details[i],coords=p=>p.map(v=>(100*v).toFixed(3)+'%').join(' / ')
 return [['A 位置',coords(entry.pts[0][i])],['B 位置',coords(entry.pts[1][i])],['维度',r.dimension],['A 观察',r.a],['B 观察',r.b],['差异',entry.memos[i]],['取舍',r.tradeoff]].map(([k,v])=>[k,v?.trim()||'—'])
 }
 function differences(){
 if(!edit)return
 all('.cpPair .cpDiff').forEach((node,i)=>{
 const j=source.details.findIndex(r=>r.pairId===details[i].pairId)
 const old=j<0?[]:rowsOf(source,j),now=rowsOf({details,memos,pts},i)
 const diff=now.flatMap(([k,v],n)=>old[n]?.[1]===v?[]:[k+'　'+(old[n]?.[1]||'—')+' → '+v])
 node.firstChild.textContent=j<0?'新增位置':('原位置 '+(j+1)+' · '+(diff.length?diff.length+' 项修改':'未修改'))
 node.lastChild.textContent=diff.join('\n')||'图面位置和观察均未修改'
 })
 }
 const history=[],frames=all('.cpFrame'),imgs=all('.cpFrame img')
 function render22(){
 by('#cpScale').textContent=Math.round(scale*100)+'%'
 frames.forEach((f,i)=>{
 const img=imgs[i],wrap=img.parentElement,W=f.clientWidth,H=f.clientHeight
 if(!img.naturalWidth)return
 const z=scale*Math.min(W/img.naturalWidth,H/img.naturalHeight),w=z*img.naturalWidth,h=z*img.naturalHeight
 Object.assign(wrap.style,{width:w+'px',height:h+'px',left:W/2-w*(center[0]+(locked<0?0:pts[i][locked][0]-.5))+'px',top:H/2-h*(center[1]+(locked<0?0:pts[i][locked][1]-.5))+'px'})
 wrap.querySelectorAll('i').forEach(x=>x.remove())
 pts[i].forEach(([x,y],n)=>wrap.insertAdjacentHTML('beforeend','<i style="left:'+x*100+'%;top:'+y*100+'%">'+(n+1)+'</i>'))
 f.nextElementSibling.textContent=pts[i].length+' 个位置　·　'+fs[i].name
 })
 }
 const fields=['cpPart','cpCond','cpWhy','cpAlt','cpNeed']
 function snapshot(){
 return copy({ids:fs.map(f=>f.id),pts,history,choice,memos,details,fields:Object.fromEntries(fields.map(k=>[k,by('#'+k).value]))})
 }
 function status(t){
 const msg=by('#cpMsg')
 msg.style.color=persistent?'':'#ae4317'
 msg.textContent=persistent?t:'仅本页暂存，请勿刷新'
 }
 function stash(){
 differences()
 const entry=snapshot()
 if(edit)book.edits[d.id]=entry
 else{book.pairs[pairKey()]=entry;book.last=entry.ids}
 save()
 status('比较已暂存，带回后请保存标注')
 }
 dlg22.addEventListener('input',e=>{if(e.target.matches('input,textarea'))stash()})
 function load22(){
 const entry=copy((edit?book.edits[d.id]||source:book.pairs[pairKey()])||null)
 scale=1;center=[.5,.5];locked=-1
 pts=entry?.pts||[[],[]];history.length=0;history.push(...(entry?.history||[]))
 moveMode();details=entry?.details||[];memos=entry?.memos||[];choice=entry?.choice||''
 const angles=fs.map(f=>f.name.match(/正视|侧视|斜侧|俯视|背视/)?.[0])
 const different=angles.every(Boolean)&&angles[0]!==angles[1]
 const warning=by('.cpTools small')
 warning.textContent=different?'两图视角不同，请先核对对应部位，不能据图比较尺寸':'请核对部位与视角，图片比例不代表实物尺寸'
 warning.style.color=different?'#a34915':''
 fields.forEach(k=>by('#'+k).value=entry?.fields[k]||'')
 all('.cpChoices button').forEach(x=>x.classList.toggle('cpOn',x.textContent===choice))
 paired()
 imgs.forEach((im,i)=>{all('select')[i].value=fs[i].id;im.onload=render22;im.src=imageAt(fs[i],1)})
 render22()
 status(entry?'已恢复比较，带回后请保存标注':'按图片组合自动暂存')
 }
 function swap22(next){
 if(edit)return
 fs=next;load22();book.last=fs.map(f=>f.id);save()
 }
 if(edit){
 all('select,[data-angle]').forEach(x=>x.disabled=true)
 by('.cpSave').textContent='更新当前标注 →'
 }
 all('select').forEach((s,i)=>s.onchange=()=>swap22(fs.map((f,j)=>i===j?file(s.value):f)))
 all('[data-angle]').forEach(b=>b.onclick=()=>swap22(pair(b.dataset.angle)))
 by('#cpLess').onclick=()=>{scale=Math.max(1,scale-.5);if(scale===1){center=[.5,.5];locked=-1};render22()}
 by('#cpMore').onclick=()=>{scale=Math.min(6,scale+.5);render22()}
 by('#cpFit').onclick=()=>{locked=-1;scale=1;center=[.5,.5];render22()}
 by('#cpUndo').onclick=()=>{
 if(!history.length)return
 const n=pts[history.at(-1)].length-1
 if(n<Math.min(...pts.map(x=>x.length))&&describe(n)&&!confirm('撤销该点也会移除第 '+(n+1)+' 对的观察与取舍，继续吗？'))return
 pts[history.pop()].pop();moveMode();locked=-1
 const count=Math.min(...pts.map(x=>x.length))
 memos.splice(count);details.splice(count);paired();render22();stash()
 }
 frames.forEach((f,i)=>{
 f.onpointerdown=e=>{if(e.button)return;f.setPointerCapture(e.pointerId);drag=[e.clientX,e.clientY,...center]}
 f.onpointermove=e=>{if(!drag||scale===1)return;let r=imgs[i].getBoundingClientRect();center=[e.clientX,e.clientY].map((v,k)=>Math.min(1,Math.max(0,drag[2+k]-(v-drag[k])/(k?r.height:r.width))));render22()}
 f.onpointerup=e=>{
 if(!drag)return
 const [x,y]=drag;drag=null
 if(Math.hypot(e.clientX-x,e.clientY-y)>5)return
 const r=imgs[i].getBoundingClientRect()
 if(!r.width||!r.height||x<r.left||x>r.right||y<r.top||y>r.bottom)return
 const pos=[(x-r.left)/r.width,(y-r.top)/r.height]
 if(moving){
 if(moving.side!==i)return
 pts[i][moving.i]=pos;moveMode()
 }else{pts[i].push(pos);history.push(i);paired()}
 render22();stash()
 }
 f.onpointercancel=()=>drag=null
 })
 all('.cpChoices button').forEach(b=>b.onclick=()=>{choice=b.textContent;all('.cpChoices button').forEach(x=>x.classList.toggle('cpOn',x===b));stash()})
 const ro=new ResizeObserver(render22);ro.observe(frames[0]);dlg22.onclose=()=>{ro.disconnect();dlg22.remove()}
 by('#cpClose').onclick=()=>{if(persistent||confirm('比较未能写入本机，仍要关闭吗？'))dlg22.close()}
 dlg22.oncancel=e=>{e.preventDefault();by('#cpClose').click()}
 by('.cpSave').onclick=()=>{
 const why=by('#cpWhy').value.trim(),need=by('#cpNeed').value.trim(),part=by('#cpPart').value.trim(),cond=by('#cpCond').value.trim(),alt=by('#cpAlt').value.trim()
 let error=fs[0]===fs[1]?'请选择不同图片':pts[0].length!==pts[1].length?'请补齐另一侧对应点，或撤销多余点位':!choice?'请先选择倾向':!why?'请写下判断依据或尚不能判断的原因':''
 if(error){by('#cpMsg').textContent=error;by('#cpMsg').style.color='#ae4317';return}
 if(moving){by('#cpMsg').textContent='请完成或取消重新定位';return}
 const line=[(cond?'在「'+cond+'」下，':'')+choice+'。'+why,...pts[0].map((_,j)=>describe(j)?'位置 '+(j+1)+'：'+describe(j):''),alt?'代价或例外：'+alt:'',need?'待核实：'+need:''].filter(Boolean).join('\n')
 const prior=edit?source.generatedNote??d.vs.对比说明:''
 const priorEvidence=edit?d.evidence.filter(t=>t.compare22):[]
 const priorShapes=edit?d.shapes.filter(t=>t.compare22):[]
 dlg22.close()
 if(edit){
 delete book.edits[d.id]
 d.evidence=d.evidence.filter(t=>!t.compare22)
 d.shapes=d.shapes.filter(t=>!t.compare22)

 }else{
 delete book.pairs[pairKey()]
 openWork(fs[0].id,{fresh:true})
 }
 d.compareData22=snapshot()
 d.compareData22.generatedNote=line
 // Only replace text that still matches the prior generated value.
 const old=source?.fields||{}
 const update=(key,before,value)=>{if(!edit||(d[key]??'')===before)d[key]=value}
 update('note',prior,line)
 update('basis',old.cpWhy?.trim(),why)
 update('condition',old.cpCond?.trim(),cond)
 update('change18',old.cpAlt?.trim(),alt)
 update('title20',(old.cpPart?.trim()||'方案比较')+' · '+source?.choice,(part||'方案比较')+' · '+choice)
 if(part&&(!edit||d.part===old.cpPart?.trim()||d.autoTitle)){d.part=part;d.autoTitle=false}
 const priorNeed=old.cpNeed?.trim()||(source?.choice==='尚不能判断'?old.cpWhy.trim():'')
 const nextNeed=need||(choice==='尚不能判断'?why:'')
 if(!edit||(!d.why&&!d.pending&&!priorNeed)||(priorNeed&&d.pending&&d.why===priorNeed)){
 d.pending=!!nextNeed;d.why=nextNeed
 }else if(nextNeed&&nextNeed!==priorNeed){
 d.pending=true
 if(!(d.why||'').split('\n').includes(nextNeed))d.why=[d.why,nextNeed].filter(Boolean).join('\n')
 }
  d.vs={左侧:'A · '+fs[0].name,右侧:'B · '+fs[1].name,主资料:fs[0].id,对照资料:fs[1].id,对比说明:line}
 if(!d.refs.includes(fs[1].id))d.refs.push(fs[1].id)
 const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b)
 const priorItem=(rows,id,j)=>rows.find(t=>t.pairId===id)||rows.find(t=>!t.pairId&&(t.num??t.box?.num??1)===j+1)
 const point=(p,j,id,oldPoint)=>({...oldPoint,compare22:true,pairId:id,type:'point',pts:[p],id:oldPoint?.id||uid(),num:j+1})
 const shapes=[],evidence=[]
 ;(pts[1].length?pts[1]:[null]).forEach((p,i)=>{
 const id=p?details[i].pairId:'overview'
 const j=p?source?.details.findIndex(t=>t.pairId===id):0
 const prev=priorItem(priorEvidence,id,j),shape=priorItem(priorShapes,id,j)
 if(p)shapes.push(point(pts[0][i],i,id,shape))
 const generatedNote=(p?'对应位置 '+(i+1)+' · ':'')+(describe(i)||line)
 const custom=prev?.manualNote22!=null||(prev?.generatedNote!=null&&prev.note!==prev.generatedNote)
 const note=custom?prev.note:generatedNote
 const content=t=>t.replace(/^对应位置 \d+ · /,'')
 const unchanged=prev&&prev.file===fs[1].id&&prev.page===1&&content(prev.generatedNote??prev.note)===content(generatedNote)&&
 (p?same(prev.box?.pts,[p])&&same(shape?.pts,[pts[0][i]]):!prev.box)
 evidence.push({...prev,compare22:true,pairId:id,leftLabel:d.vs.左侧,rightLabel:d.vs.右侧,file:fs[1].id,page:1,checked:!!(unchanged&&prev.checked),preview:'图片',box:p?point(p,i,id,prev?.box):null,generatedNote,note})
 })
 d.shapes=[...shapes,...d.shapes];d.shapes.forEach((z,i)=>z.num=i+1);d.seq=d.shapes.length;d.whole=!d.shapes.length
 d.evidence=[...evidence,...d.evidence]
 keep();editor()
 }
 load22()
}
