;(()=>{
const fields={feature15:"细节",effect15:"影响",intent:"来源",condition:"情境",basis:"依据",change18:"取舍",limit18:"例外"}
const general={
 feature15:"具体是哪处细节或限制，让你这样判断？",
 effect15:"它改变了谁的体验，或哪一道工序？",
 intent:"这是个人判断、他人反馈，还是试验结果？",
 condition:"在哪个阶段、哪种使用条件下成立？",
 basis:"哪份资料或哪次实际经历支持它？",
 change18:"还考虑过什么做法？当时为什么放弃？",
 limit18:"如果换个场景，什么情况下你会改变判断？"
}
const lenses=[
 [/裂|失效|变形|公差|冲压|折弯|加工|装配|干涉|强度|稳定性|风险/,"制造风险",["intent","condition","feature15","basis","effect15","limit18"],{intent:"风险是推测，还是试制时已经出现？",condition:"发生时的材料、尺寸或工艺条件是什么？",basis:"有没有对应试样、试制批次或测试记录？"}],
 [/握|把手|抓|开门|便利|好用|操作|施力|清洁|拿取|够不到|用户|体验/,"使用体验",["condition","intent","feature15","effect15","limit18"],{condition:"谁在做什么动作时，会遇到这个情况？",intent:"这是看图推测，还是有人实际操作过？",limit18:"换一位使用者或改变动作，还成立吗？"}],
 [/玻璃|材质|材料|量产|选材|涂层|样件|定型|展示|拉丝|金属|工艺/,"用材与阶段",["condition","basis","intent","limit18","change18"],{condition:"这项判断针对展示、试制，还是量产？",basis:"原表、脚注或样板中，哪一处支持这个说法？",limit18:"进入下一阶段，还有哪些条件要另行确认？"}],
 [/档次|质感|高级|好看|透明|简洁|漂亮|精致|颜色|比例|风格|视觉|高端|协调|美观|通透|光泽/,"视觉感受",["feature15","effect15","intent","condition","limit18"],{feature15:"是轮廓、比例、表面，还是光线让你有这种感受？",effect15:"这个细节让视线先落在哪里？整体感受有什么变化？",intent:"这是你的感受，还是有具体用户反馈？",limit18:"换成实物、不同光线或放满物品时，判断会变吗？"}],
 [/方案|最早|原来|后来|最终|放弃|选择|之前|改为|取舍|对比|相比/,"方案取舍",["change18","basis","limit18","condition","effect15"],{change18:"放弃了哪个方案？为此牺牲了什么？",limit18:"如果只改一个条件，什么会让你改选另一方案？"}]
]
const fallback=[null,"设计经验",Object.keys(fields),{}]
const id=k=>document.querySelector('#why15 [data-k="'+k+'"], #change18 [data-k="'+k+'"]')
let context=null,key="",quiet=false,manual=null
function guide(r){
 const ev=r.evidence||[], notes=ev.map(e=>e.note||"").join(" ")
 const part=r.autoTitle?"":String(r.part||"").trim()
 const text=[part,r.note,r.feature15,r.basis,r.condition].join(" ")
 const object=(text.match(/门上瓶座|瓶座|把手|门封条|门端盖|面板|灯罩|抽屉|立柱|搁架|内胆|保鲜盒|门体|箱体/)||[])[0]||part.slice(0,18)
 const risk=lenses[0][0].test(text)||/隐患|破损/.test(text)
 const bottle=/瓶座/.test(text)
 const stage=bottle||/展示|量产|试制|定型/.test(text)
 const hints=[], questions={}
 if(risk){
   hints.push("“可能出现”属于风险预判。写成实测结果前，请核对样件、工况与记录。")
   if(/折弯|裂痕|开裂/.test(text))questions.condition="板厚、折弯半径与材料牌号分别是什么？哪些条件还没验证？"
 }
 if(stage){
   hints.push(bottle?"核对瓶座材质时请连同表下注释一起读。展示用玻璃不能直接作为量产选材依据。":"请区分展示要求与量产确认，并注明适用阶段。")
   questions.limit18="量产选材还要经过哪些评估？哪份文件可以确认最终决定？"
   if(!risk)questions.basis="原表哪一行、哪条脚注说明了适用阶段？"
 }
 if(r.compareData22)questions.change18="同一部位在两图中有什么差异？选择其中一个方案会损失什么？"
 const pending=ev.filter(e=>!e.checked).length
 if(pending)hints.push("有 "+pending+" 条引用待核对，请确认原件中的位置和限定条件。")
 if(ev.length)questions.basis="引用"+(ev.length>1?"中哪一条":"的内容")+"能支持哪部分判断？"+(stage?"是否包含阶段限制？":risk?"能证明实际发生过吗？":"有没有相反的观察？")
 const words=[object?.replace(/^门上瓶座$/,"瓶座"),...(text.match(/折弯|裂痕|玻璃|切面|量产|展示|装配|公差|开门|照明|拉丝/g)||[]),...(notes.match(/瓶座|把手|抽屉|量产|展示|玻璃|折弯/g)||[])]
 return {object,hints,questions,words:[...new Set(words.filter(Boolean))].slice(0,3),auto:risk?lenses[0]:lenses.find(l=>l[0].test(r.note||""))||(stage?lenses[2]:r.compareData22?lenses[4]:lenses.find(l=>l[0].test(text+" "+notes)))||fallback}
}
function lens(r){return manual||guide(r).auto}
const buttons=(k,t,style="")=>'<button type="button" class="'+style+'" data-ex22="'+k+'">'+esc(t)+'</button>'
function review(r,name=id=>id){
 const ev=r.evidence||[],cp=r.compareData22,cf=cp?.fields||{}
 const rows=[],issues=[],filled=s=>String(s??"").trim()
 const line=(label,s)=>{if(filled(s))rows.push(label+"　"+s)}
 const place=e=>[e.file&&name(e.file),e.page&&"第 "+e.page+" 页"].filter(Boolean).join(" · ")
 line("评审对象",[r.autoTitle?"":r.part,r.version14,place(r)].filter(Boolean).join(" · "))
 line("原话",r.note)
 line("观察与细节",r.feature15)
 if(cp){
   line("图面对照",cp.ids?.map((v,i)=>(i?"B":"A")+" · "+name(v)).join(" / "))
   cp.details?.forEach((p,i)=>{
     if(p){line("位置 "+(i+1)+" A",p.a);line("位置 "+(i+1)+" B",p.b)}
   })
   line("图面倾向",cp.choice)
 }
 line("工程判断与影响",r.effect15)
 line("意见来源",r.intent)
 line("适用情境",r.condition)
 line("方案取舍",r.change18)
 line("例外",r.limit18)
 line("判断依据",r.basis)
 ev.forEach((e,i)=>line("引用 "+(i+1)+"（"+(e.checked?"已核对":"待核对")+"）",[place(e),e.note].filter(Boolean).join(" · ")))
 if(r.pending)line("待核实",filled(r.why)||"见原话")
 if(cf.cpNeed&&(!r.pending||cf.cpNeed!==r.why))line("图面对照待验",cf.cpNeed)
 line("后续问题",r.ask19)
 line("验证方法",r.test14)
 const add=(k,t)=>issues.push([k,t])
 if(!filled(r.feature15)&&!cp?.details?.some(p=>p?.a||p?.b))add("feature15","补充可观察的细节")
 if(!filled(r.effect15)&&!cp?.choice)add("effect15","说明影响")
 if(!filled(r.condition))add("condition","说明成立条件")
 if(!filled(r.basis))add("basis",ev.length?"说明引用支持哪项判断":"补充判断依据")
 if(cp&&!filled(r.change18))add("change18","说明方案代价")
 if(r.pending&&!filled(r.test14))add("test14","补充验证方法")
 const verified=ev.filter(e=>e.check06)
 if(verified.length){
   if(cp){
     const sides=new Set(verified.map(e=>e.check06.side))
     if(!sides.has('两方案共用')&&(!sides.has('仅方案 A')||!sides.has('仅方案 B')))add('basis','两方案依据不齐，请说明另一侧的证据或缺口')
     if(new Set(verified.map(e=>e.check06.scope)).size>1)add('condition','引用的适用范围不同，请核对比较工况及版本')
   }
   if(/已验证|符合要求|合格|实测|满足指标/.test(r.note||'')&&!verified.some(e=>e.check06.kind==='试验记录'))add('test14','核验引用中未见试验记录，请说明结论的验证方法')
   for(const e of verified)line('原件核验',e.check06.by+' · '+e.check06.kind+' · '+e.check06.scope+' · '+new Date(e.check06.at).toLocaleString())
 }
 const pending=ev.flatMap((e,i)=>e.checked?[]:[i+1])
 if(pending.length)add("links","核对引用 "+pending.join("、"))
 ev.forEach((e,i)=>{
   if(/^(存在分歧|限定条件|需要核实) · /.test(e.note))
     add("limit18","对照引用 "+(i+1)+" 的"+e.note.split(" · ")[0]+"，复核适用范围")
 })
 const claim=[r.note,r.effect15,r.change18].join(" ")
 const refs=[r.basis,r.condition,...ev.map(e=>e.note)].join(" ")
 if(/量产/.test(claim)&&/展示/.test(refs)&&/玻璃/.test(claim+refs))
   add("condition","区分展示用玻璃与量产选材，核实定型依据")
 if(/实测|已开裂|已经开裂|试制发现/.test(claim)&&/可能|风险|隐患/.test(refs))
   add("basis","核实实测说法是否有对应试制记录")
 if(/多门/.test(claim)&&/单门/.test(refs))add("condition","核实单门意见能否用于多门方案")
 if(issues.length)line("评审提示（供核实）",issues.map(x=>x[1]).join("；"))
 return {text:rows.join("\n"),issues}
}
window.reviewSummary22=(r,name)=>review(r,name).text
function renderReview(){
 const panel=document.querySelector(".ex22review[open]")
 if(!panel)return
 const {text,issues}=review(d,fileName)
 const pre=panel.querySelector("pre")
 if(pre.textContent===text)return
 pre.textContent=text
 panel.querySelector(".ex22tags").innerHTML=issues.map(([k,t])=>buttons(k,t)).join("")
}
document.addEventListener("toggle",e=>{if(e.target.matches(".ex22review"))renderReview()},true)
document.addEventListener("input",renderReview)
document.addEventListener("click",e=>{if(!e.target.closest(".ex22review"))queueMicrotask(renderReview)})
function paint(r){
 if(context!==r){context=r;key="";manual=null;quiet=false}
 if(!r.note?.trim())return '<div class="ex22intro">先写原话。选中一句，可把它摘为依据、取舍或例外。</div>'+prompts19(r)
 if(quiet)return '<div class="ex22">'+buttons("show","展开专业追问")+'</div>'
 const l=lens(r),order=[...new Set([...l[2],...Object.keys(fields)])],k=key||order.find(t=>!r[t]?.trim())
 const g=guide(r)
 const q=k?(g.object?"关于「"+g.object+"」，":"")+((!manual||manual===g.auto)&&g.questions[k]||l[3][k]||general[k]):"已整理七项补充，可点下方标签回看。"
 const tips=g.hints.length?'<div class="ex22tips">'+g.hints.map(t=>'<div>'+esc(t)+'</div>').join("")+'</div>':""
 const search='<div class="ex22tags ex22search"><small>查找依据</small>'+(P.id==='demo'?buttons('material04','按部件核对'):'')+g.words.map((w,i)=>buttons("find-"+i,w)).join("")+buttons("find-selection","选词查找")+'</div>'
 const tags=order.map(t=>buttons(t,(r[t]?.trim()?"✓ ":"")+fields[t],k===t?"chosen":"")).join("")
 return '<section class="ex22"><div class="ex22bar"><select aria-label="追问方向" id="ex22lens">'+[null,...lenses,fallback].map((x,i)=>'<option value="'+i+'" '+(manual===x?"selected":"")+'>'+(x?.[1]||"随原话 · "+l[1])+'</option>').join("")+'</select>'+buttons("hide","收起")+'</div><strong>'+esc(q)+'</strong><div class="ex22tags">'+tags+'</div>'+
 (key?'<div class="ex22entry"><textarea rows="2" aria-label="补充'+fields[key]+'" id="ex22answer" maxlength="'+(id(key)?.maxLength>0?id(key).maxLength:1800)+'" placeholder="直接写入「'+fields[key]+'」，原话保留">'+esc(r[key]||"")+'</textarea><div class="ex22bar"><small>随本条保存</small>'+buttons("next","下一问","chosen")+'</div></div>':
 k?'<div class="ex22bar">'+buttons(k,"补充"+fields[k],"chosen")+buttons("skip","换个角度")+'</div>':'')+
 '<div class="ex22quote" hidden></div>'+tips+search+
 '<details class="ex22review"><summary>评审摘要 · 查看与复制</summary><div class="ex22tags"></div><pre></pre>'+buttons("copy","复制评审摘要","chosen")+'</details>'+
 (prompts19(r)?'<details><summary>原有写作提示</summary>'+prompts19(r)+'</details>':'')+'</section>'
}
window.express22=paint
window.addEventListener("evidence22",()=>refresh())
function refresh(focus=false){
 const h=document.getElementById("coach15")
 if(!h)return
 h.innerHTML=paint(d)
 if(focus)document.getElementById("ex22answer")?.focus()
}
function update(k,v){
 const input=id(k)
 if(!input)return
 input.value=v;d[k]=v;keep();live19()
}
document.addEventListener("input",ev=>{
 if(ev.target.id==="ex22answer"&&key)update(key,ev.target.value)
 if(["limit18","part"].includes(ev.target.dataset.k))refresh()
})
document.addEventListener("change",ev=>{
 if(ev.target.id==="ex22lens"){manual=[null,...lenses,fallback][+ev.target.value];key="";refresh()}
})
function selected(){
 const n=document.getElementById("note")
 return n?.value.slice(n.selectionStart,n.selectionEnd).trim()||""
}
function offer(){
 const host=document.querySelector(".ex22quote"),s=selected()
 if(!host)return
 host.hidden=!s
 host.innerHTML=s?'<small>摘录 “'+esc(s.slice(0,32))+(s.length>32?"…":"")+'” 到</small><div class="ex22tags">'+Object.keys(fields).map(k=>buttons("quote-"+k,fields[k])).join("")+'</div>':""
}
for(const event of ["select","keyup","mouseup"])document.addEventListener(event,e=>{if(e.target.id==="note")offer()})
document.addEventListener("click",ev=>{
 const cmd=ev.target.closest("[data-ex22]")?.dataset.ex22
 if(!cmd)return
 if(cmd==="material04")return material04Panel((d.note||'').match(/门上瓶座|瓶座|搁架|触控显示面板|内胆灯罩|门封条/)?.[0])
 if(cmd==="copy"){
   const pre=ev.target.closest("details").querySelector("pre")
   renderReview()
   const fallback=()=>{
     const range=document.createRange(),selection=window.getSelection()
     range.selectNodeContents(pre);selection.removeAllRanges();selection.addRange(range)
     toast("已选中摘要，请手动复制")
   }
   if(!navigator.clipboard?.writeText)return fallback()
   navigator.clipboard.writeText(pre.textContent).then(()=>toast("已复制评审摘要"),fallback)
   return
 }
 if(cmd==="links"||cmd==="test14"){
   const target=document.querySelector(cmd==="links"?"#links":'[data-k="test14"]')
   if(!target)return toast(cmd==="links"?"请在补充依据中核对原页":"请在扩展信息中填写验证方法")
   for(let el=target;el;el=el.parentElement)if(el.tagName==="DETAILS")el.open=true
   target.scrollIntoView({block:"center"});target.focus();return
 }
 if(cmd.startsWith("find-")){
  const term=cmd==="find-selection"?selected():ev.target.closest("button").textContent
  if(!term)return toast("请先在原话里选中关键词")
  discover22(term)
  return
 }
 if(cmd==="hide"||cmd==="show"){quiet=cmd==="hide";key="";refresh();return}
 if(cmd.startsWith("quote-")){
  const k=cmd.slice(6),s=selected(),input=id(k)
  if(!s||!input)return toast("请先在原话中选中一句")
  const val=[d[k],s].filter(Boolean).join("；")
  if(input.maxLength>0&&val.length>input.maxLength)return toast("摘录太长，请选一段更短的原话")
  update(k,val);key=k
 }else if(cmd==="next"||cmd==="skip"){
  const order=[...new Set([...lens(d)[2],...Object.keys(fields)])]
  const at=order.indexOf(key||order.find(t=>!d[t]?.trim()))
  key=[...order.slice(at+1),...order.slice(0,at)].find(t=>!d[t]?.trim())||""
 }else key=cmd
 refresh(true)
})
})();
