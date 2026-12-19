;(() => {
  const original=journal22, all=()=>P.handoffs||[], who=()=>P.author?.trim()||''
  const last=r=>all().slice().reverse().find(x=>x.recordId===r.id)
  const labels={pending:'待接收',returned:'已退回',accepted:'已接收'}
  const title=r=>r.title20||(!r.autoTitle&&r.part)||'设计判断'
  const source=r=>r.file?fileName(r.file)+' · P.'+(r.page||1):'独立经验'
  const reviewFields={part:'对象',title20:'标题',note:'原话',source:'原文',where:'位置',feature15:'细节',effect15:'影响',basis:'依据',condition:'情境',intent:'来源',change18:'取舍',limit18:'例外',ask19:'追问',why:'待核说明'}
  function changes(prev,next){
    const rows=[]
    function add(label,a,b){
      if((a??'')!==(b??''))rows.push([label,a||'未填写',b||'未填写'])
    }
    for(const [key,label] of Object.entries(reviewFields))add(label,prev.record[key],next.record[key])
    for(const [key,label] of [['test14','验证方法'],['version14','版本']])add(label,prev.record[key],next.record[key])
    add('方案倾向',prev.record.compareData22?.choice,next.record.compareData22?.choice)
    add('对比说明',prev.record.vs?.对比说明,next.record.vs?.对比说明)
    add('主资料',prev.source,next.source)
    add('待核状态',prev.record.pending?'待核':'未标记',next.record.pending?'待核':'未标记')
    const locations=r=>(r.shapes||[]).map(z=>[z.type,z.pts,z.name])
    if(JSON.stringify(locations(prev.record))!==JSON.stringify(locations(next.record)))
      rows.push(['主图标注','上次位置','位置或标注内容已变，请回看依据'])
    const sources=s=>s.citations.map((c,i)=>{
      const x=s.record.evidence[i]
      const coords=x?.box?.pts?.map(([a,b])=>[a,b].map(t=>(t*100).toFixed(2)+'%').join(', ')).join(' → ')
      return [x?.checked?'已核对':'待核',c,coords].filter(Boolean).join(' · ')
    }).concat(s.links)
    const before=sources(prev),after=sources(next)
    for(const entry of before)if(!after.includes(entry))rows.push(['移除依据或关联',entry,'—'])
    for(const entry of after)if(!before.includes(entry))rows.push(['新增依据或关联','—',entry])
    if(!rows.length&&prev.summary&&next.summary)add('评审摘要',prev.summary,next.summary)
    return rows
  }
  function compareVersions(body,prior,current){
    const rows=changes(prior.snapshot,current)
    const reason=prior.history.find(x=>x.action==='已退回')?.note
    const details=document.createElement('details')
    details.className='revision07'
    details.open=!!reason
    details.innerHTML='<summary>对照上次交付 · '+rows.length+' 处变化</summary>'+
      (reason?'<p><b>上次退回原因</b>　'+esc(reason)+'</p>':'')+
      (rows.length?rows.map(([k,a,b])=>'<b>'+esc(k)+'</b><div><p><small>上次</small>'+esc(String(a))+'</p><p><small>本次</small>'+esc(String(b))+'</p></div>').join(''):'<p>主要文字、标注位置与引用未见变化。请核对交接说明。</p>')
    body.prepend(details)
  }
  const snapshot=r=>structuredClone({record:r,source:source(r),summary:window.reviewSummary22(r,fileName),
    originals04:[r,...(r.evidence||[])].filter(x=>x.file).map(x=>{const f=file(x.file);return [source(x),x.material04?.subject,x.sourceHash04||f?.hash||f?.digest13||'无指纹，待复核',x.pairHash&&'配套版式 '+x.pairHash].filter(Boolean).join(' · ')}),
    citations:(r.evidence||[]).map(x=>source(x)+'　'+(x.note||'')),
    links:P.records.filter(n=>n.id!==r.id).flatMap(n=>[
      ...r.links.filter(l=>l.target===n.id).map(l=>['本条 → 关联经验',l.verb,n.note,source(n)].join(' · ')),
      ...n.links.filter(l=>l.target===r.id).map(l=>['关联经验 → 本条',l.verb,n.note,source(n)].join(' · '))
    ])})
  function button(parent,text,click,style='soft'){
    const el=document.createElement('button')
    el.className=style
    el.textContent=text
    el.onclick=e=>{e.stopPropagation();click()}
    parent.append(el)
    return el
  }
  function summaryPanel(text){
    const block=document.createElement('details')
    block.className='revision07'
    block.innerHTML='<summary>评审摘要</summary><p></p>'
    block.querySelector('p').textContent=text
    const copy=button(block,'复制摘要',async()=>{
      try{await navigator.clipboard.writeText(text);copy.textContent='已复制'}
      catch{const range=document.createRange();range.selectNodeContents(block.querySelector('p'));const sel=getSelection();sel.removeAllRanges();sel.addRange(range);copy.textContent='已选中，请手动复制'}
    })
    return block
  }
  function downloadReview(h,prior){
    const text=['研集 · 交付复核单',P.name,'交付编号　'+h.id,'交付人　'+h.sender,'接收人　'+h.recipient,'状态　'+labels[h.status],
      '',h.snapshot.summary||h.snapshot.record.note,'',...h.snapshot.links]
    for(const e of h.snapshot.record.evidence||[])if(e.check06){
      const x=e.check06
      text.push('','原件核验 · '+x.by+' · '+x.at,e.note,x.engine+' · '+(x.a||'未读出'),x.secondary+' · '+(x.b||'未读出'),'核验页 SHA-256 · '+x.hash)
    }
    if(h.snapshot.originals04?.length)text.push('','来源版本（SHA-256）',...h.snapshot.originals04)
    if(prior){
      text.push('','上次交付　'+prior.id,'上次处理说明　'+(prior.history.at(-1).note||'无'))
      for(const [key,prev,next] of changes(prior.snapshot,h.snapshot))
        text.push('','【'+key+'】','上次　'+prev,'本次　'+next)
    }
    text.push('','交接记录',...h.history.map(x=>[x.at,x.by,x.action,x.note].join('　')))
    const a=document.createElement('a')
    a.href=URL.createObjectURL(new Blob(['\ufeff'+text.join('\r\n')],{type:'text/plain;charset=utf-8'}))
    a.download='研集-交付复核单-'+h.id.slice(0,8)+'.txt'
    a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000)
  }
  function ledger(book,initial){
    const box=document.createElement('dialog')
    box.className='y22book handoff22'
    box.onkeydown=e=>e.stopPropagation()
    box.onclose=()=>box.remove()
    document.body.append(box)
    let busy=false
    box.oncancel=e=>{if(busy)e.preventDefault()}
    function draw(h,r,send=false,message=''){
      const actor=who()
      box.innerHTML='<div class="bar"><h2>'+(send?'交付经验':'交付记录')+'</h2></div>'+
        '<div class="wrap">本机署名　'+esc(actor||'未填写')+'</div><small>同一项目内按署名收发，署名由使用者填写。</small><p role="status"></p><section></section><div class="wrap"></div>'
      const head=box.firstElementChild, body=box.querySelector('section'), foot=box.lastElementChild
      const status=box.querySelector('[role=status]')
      status.textContent=message
      box.scrollTop=0
      button(head,'关闭　×',()=>{if(!busy)box.close()},'text')
      button(head.nextElementSibling,'更换署名',()=>{if(!busy){box.close();book?.close();action12('profile')}},'text')
      if(!h&&!r){
        if(!all().length)body.textContent='请在经验册中选择一条经验，点击「交付」。'
        all().slice().reverse().forEach(x=>{
          const el=button(body,title(x.snapshot.record),()=>draw(x,P.records.find(v=>v.id===x.recordId)),'dispatchRow')
          const small=document.createElement('small')
          small.textContent=[x.status==='pending'&&x.recipient===actor?'待我接收':labels[x.status],x.sender+' → '+x.recipient,new Date(x.history[0].at).toLocaleString()].join('　')
          el.append(small)
        })
        return
      }
      const s=send?snapshot(r):h.snapshot, v=s.record
      const fields=[['原文',v.source],['位置',v.where],['细节',v.feature15],['影响',v.effect15],['依据',v.basis],['情境',v.condition],['来源',v.intent],['取舍',v.change18],['例外',v.limit18],['待核',v.ask19||v.why]]
      body.innerHTML='<small>'+esc([v.by||'未署名',v.role,s.source].filter(Boolean).join('　/　'))+'</small><h3>'+esc(title(v))+'</h3><p>'+esc(v.note||'')+'</p>'+
        fields.filter(x=>x[1]).map(([k,t])=>'<p><b>'+k+'</b>　'+esc(t)+'</p>').join('')+
        [...s.citations,...s.links].map(x=>'<p class="y22cite">'+esc(x)+'</p>').join('')
      if(h){
        body.innerHTML+='<p><b>'+labels[h.status]+'</b>　'+esc(h.sender)+' → '+esc(h.recipient)+'</p>'+
          h.history.map(a=>'<p class="y22cite">'+esc([new Date(a.at).toLocaleString(),a.by,a.action,a.note].join('　'))+'</p>').join('')
        if(h.previous)button(body,'查看上次交付',()=>{if(!busy)draw(all().find(x=>x.id===h.previous),r)},'text')
      }
      const review=!send&&h.status==='pending'&&actor===h.recipient
      const prior=send?h:all().find(x=>x.id===h.previous)
      if(s.summary)body.append(summaryPanel(s.summary))
      if(!send)button(foot,'下载复核单',()=>downloadReview(h,prior),'text')
      if(prior)compareVersions(body,prior,s)
      const pending=(v.evidence||[]).filter(e=>!e.checked).length
      if(pending||v.pending){
        const warning=document.createElement('p')
        warning.className='y22cite'
        warning.textContent=[v.pending?'本条判断待核实':'',pending?pending+' 条引用尚未核对':'','接收仅确认交接，不代表技术批准。'].filter(Boolean).join('　')
        body.prepend(warning)
      }
      if(send) {
        body.insertAdjacentHTML('beforeend','<label>接收人代号<input maxlength="50" placeholder="与对方项目署名一致"></label>')
        body.querySelector('input').value=h?.recipient||''
      }
      if(send||review)body.insertAdjacentHTML('beforeend','<label>交接说明<textarea rows="3" maxlength="1000" placeholder="说明复核重点，退回时请填写原因"></textarea></label>')
      if(send)button(foot,h?.status==='returned'?'重新交付':'确认交付',()=>commit('pending'),'btn')
      if(review){
        button(foot,'确认接收',()=>commit('accepted'),'btn')
        button(foot,'退回补充',()=>commit('returned'))
      }
      if(!send&&r&&last(r)===h&&h.sender===actor&&h.status!=='pending')
        button(foot,h.status==='returned'?'重新交付':'交付当前版本',()=>draw(h,r,true))
      if(v.file||v.evidence?.length)button(foot,'回看依据',()=>reviewSources07(v),'text')
      if(r)button(foot,'回看当前标注',()=>{if(!busy){box.close();book?.close();openWork(r.file,{rec:r})}},'text')
      button(foot,'全部交付',()=>{if(!busy)draw()},'text')
      async function commit(state){
        if(busy)return
        box.scrollTop=0
        const note=body.querySelector('textarea').value.trim()
        const recipient=send?body.querySelector('input').value.trim():h.recipient
        if(!actor)return status.textContent='请先填写本机署名。'
        if(send&&(!recipient||actor===recipient))return status.textContent='请填写另一位接收人的代号。'
        if(state==='returned'&&!note)return status.textContent='请说明退回原因，方便交付人补充。'
        const event={by:actor,at:new Date().toISOString(),note,action:send?'交付':labels[state]}
        const next=send?{id:crypto.randomUUID(),sender:actor,recipient,recordId:r.id,snapshot:s,
          previous:h?.id||null,status:state,history:[event]}:{...h,status:state,history:[...h.history,event]}
        busy=true
        status.textContent='正在保存…'
        P.handoffs=send?[...all(),next]:all().map(x=>x===h?next:x)
        let ok=false
        try{save();ok=await window.flushSession22()}catch(err){console.error(err)}
        busy=false
        if(book)refresh(book)
        else if(view==='home')dashboard05()
        draw(next,r,false,ok?'交付记录已保存。':'本机服务未确认保存，请检查连接及保存状态。')
      }
    }
    draw(initial&&last(initial),initial,initial&&!last(initial))
    box.showModal()
  }
  function refresh(book){
    const pending=all().filter(x=>x.status==='pending'&&x.recipient===who()).length
    book.querySelector('.dispatchList').textContent='交付记录'+(pending?' · '+pending+' 待我接收':'')
    for(const el of book.querySelectorAll('article[data-record-id]')){
      const r=P.records.find(x=>String(x.id)===el.dataset.recordId)
      if(!r)continue
      const row=el.querySelector('[data-jump]').parentElement
      if(!el.querySelector('.revision07'))row.before(summaryPanel(window.reviewSummary22(r,fileName)))
      if((r.file||r.evidence?.length)&&!row.querySelector('[data-review07]')){
        const review=button(row,'回看依据',()=>reviewSources07(r),'text')
        review.dataset.review07='1'
      }
      row.querySelector('.dispatch')?.remove()
      const h=last(r)
      button(row,h?labels[h.status]+' ›':'交付',()=>ledger(book,r),'soft dispatch')
    }
  }
  window.ledger05=()=>ledger(null)
  journal22=function(){
    original()
    const book=document.querySelector('dialog.y22book[open]')
    button(book.querySelector('select').parentElement,'交付记录',()=>ledger(book),'soft dispatchList')
    book.addEventListener('input',()=>refresh(book))
    refresh(book)
  }
})()
