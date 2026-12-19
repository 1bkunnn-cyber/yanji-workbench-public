// All previews and originals stay on this machine.
async function restoreOriginals04(){
  for(const project of db.projects){
    for(const f of project.local||[]){
      if(!f.archive04||f.archive04!==f.digest13)continue
      try{
        const read=async(hash,name,type)=>{
          const res=await fetch('/api/archive/'+hash)
          if(!res.ok)throw Error()
          const bytes=new Uint8Array(await res.arrayBuffer())
          if(await fingerprint(bytes)!==hash)throw Error()
          return new File([bytes],name,{type})
        }
        originals.set(f.id,await read(f.digest13,f.name,f.archiveMime04||''))
        if(f.layout14&&f.archiveLayout04===f.layout14){
          const blob=await read(f.layout14,f.name+'.pdf','application/pdf')
          substitute.set(f.id,{blob,hash:f.layout14,name:blob.name})
        }
      }catch{f.archiveMissing04=true;continue}
      delete f.archiveMissing04
    }
  }
}

async function archive04(button){
  const project=P
  const hint=button.parentElement.querySelector('p')
  if(!confirm('在本机服务的 data/originals 下保留本项目原件和配套 PDF 副本？清除浏览器缓存不会删除这些副本。请确认你有归档权限。'))return
  button.disabled=true
  let count=0
  const failed=[]
  async function store(blob,hash){
    if(!blob||!hash)throw Error('请重新关联')
    const res=await fetch('/api/archive/'+hash,{method:'POST',headers:{'X-Yanji':apiToken14},body:blob})
    if(!res.ok)throw Error(res.status===413?'超过 128 MiB':'未通过校验')
    if((await res.json()).sha256!==hash)throw Error('指纹不符')
  }
  try{
    for(const f of project.local){
      hint.textContent='正在核对 '+f.name
      try{
        const raw=originals.get(f.id)
        await store(raw,f.digest13)
        f.archive04=f.digest13;f.archiveMime04=raw.type
        if(f.layout14){
          await store(substitute.get(f.id)?.blob,f.layout14)
          f.archiveLayout04=f.layout14
        }
        delete f.archiveMissing04
        count++
      }catch(err){failed.push(f.name+'（'+err.message+'）')}
    }
    save()
    hint.textContent=await flushSession22()?'已完整归档 '+count+' / '+project.local.length+' 份。'+failed.join('、'):'项目数据库未确认，副本可能已写入，请检查后重试。'
  }finally{button.disabled=false}
}

function material04Panel(term='',attach=null){
  if(P.id!=='demo')return
  const f=file('f94'),project=P,editing=view==='work'?d:null
  const panel=document.createElement('dialog')
  panel.className='material04'
  panel.innerHTML=`<div class="bar"><div><small>工业定型书　/　第 3 页　·　材料工艺与部件标注</small><h2>按部件核对</h2></div><button class="plain">关闭 ×</button></div>
    <form><input aria-label="部件名称" maxlength="80" placeholder="输入表中部件名"><button class="btn">查表</button></form>
    <div class="wrap matPresets"></div><div class="matGrid"><div><div class="matView"><div class="matProof" title="点击放大或还原"><img src="${imageAt(f,3)}" alt="定型书第 3 页原图"></div></div>
    <small>橙框为材料行，绿框为适用脚注。点击原图放大。此页不作为生产工程图。</small></div><div class="matInfo" aria-live="polite"></div></div>`
  document.body.append(panel)
  const el=s=>panel.querySelector(s),q=el('input'),info=el('.matInfo'),proof=el('.matProof')
  let serial=0
  q.oninput=()=>{serial++;info.textContent='点击查表核对新部件';proof.querySelectorAll('i').forEach(i=>i.remove())}
  panel.onkeydown=e=>e.stopPropagation()
  panel.onclose=()=>{serial++;panel.remove()}
  el('.bar button').onclick=()=>panel.close()
  proof.onclick=()=>{proof.classList.toggle('big');if(proof.classList.contains('big'))el('.matView').scrollLeft=proof.clientWidth*.47}
  const presets=['门上瓶座','搁架','触控显示面板','门封条','内胆灯罩']
  function add(parent,text,fn,style='soft'){
    const b=document.createElement('button')
    b.className=style;b.textContent=text;b.onclick=fn;parent.append(b);return b
  }
  for(const part of presets)add(el('.matPresets'),part,()=>{q.value=part;lookup()})
  el('form').onsubmit=e=>{e.preventDefault();lookup()}
  const mark=([x,y,r,b],foot=false)=>{
    const i=document.createElement('i')
    if(foot)i.className='limit'
    i.style.cssText='left:'+x*100+'%;top:'+y*100+'%;width:'+(r-x)*100+'%;height:'+(b-y)*100+'%'
    proof.append(i)
    return {type:'rect',pts:[[x,y],[r,b]]}
  }
  async function lookup(){
    const request=++serial
    proof.querySelectorAll('i').forEach(i=>i.remove())
    info.textContent='正在读取内置脱敏样例…'
    try{
      const subject=q.value.trim().replace(/^瓶[架座]$/,'门上瓶座')
      const grid=Object.values(readings05.engines)[0]
      const rows=grid.filter(row=>String(row[1]).split(/[/／]/).includes(subject)).map(row=>({number:+row[0],cells:row.map(text=>({text})),box:[.5,(637+70*(+row[0]-6))/1325,.94,(708+70*(+row[0]-6))/1325]}))
      const notes=subject==='门上瓶座'?[{id:1,box:[.50,.678,.82,.75],text:'展示要求设为玻璃，量产选材需另行评估。'}]:[]
      const t={headers:['编号','部件名称','材质','建议工艺','外观/色彩'],sha256:readings05.sha,engine:'内置样例转录'}
      const a={subject,valid:!!rows.length,rows:rows.map(r=>r.number),answer:rows.length?rows.map(r=>r.cells.map(v=>v.text).join(' · ')).join('；'):'未找到对应部件，请对照预览。',limits:notes.map(n=>n.text),warnings:['请核对预览中的表头、适用范围及全部脚注。']}
      if(t.sha256!==f.hash)throw Error('定型书版本不匹配')
      panel.querySelectorAll('.matPresets button').forEach(b=>b.setAttribute('aria-pressed',String(b.textContent===a.subject)))
      info.innerHTML='<h3>'+esc(a.subject)+'</h3>'
      if(!a.valid||!rows.length){
        info.textContent=[a.answer,...a.warnings].join(' ');return
      }
      const marks=[...rows.map(r=>mark(r.box)),...notes.map(n=>mark(n.box,true))]
      const discrepancies=[]
      const clean=v=>String(v??'').normalize('NFKC').replace(/\s/g,'')
      if(t.sha256===readings05.sha)for(const [engine,grid] of Object.entries(readings05.engines)){
        for(const row of rows){
          const other=grid[Number(row.number)-1]
          if(!other)continue
          if(clean(other[1])!==clean(row.cells[1].text)){
            discrepancies.push('部件名需核对 · 第 '+row.number+' 行原页识别为「'+row.cells[1].text+'」，'+engine+' 读为「'+other[1]+'」，未合并两条结果')
            continue
          }
          row.cells.forEach((cell,j)=>{
            if(clean(cell.text)===clean(other[j]))return
            discrepancies.push(t.headers[j]+'需核对 · 本页识别为「'+cell.text+'」，'+engine+(clean(other[j])?' 读为「'+other[j]+'」':' 未读出此格'))
          })
        }
      }
      if(discrepancies.length)info.insertAdjacentHTML('beforeend','<p class="matNotice">'+discrepancies.map(esc).join('<br>')+'。请放大原图复核。</p>')
      const cells=rows.map(r=>'<dl>'+r.cells.map((v,j)=>'<dt>'+esc(t.headers[j])+'</dt><dd>'+esc(v.text)+'</dd>').join('')+'</dl>').join('')
      info.insertAdjacentHTML('beforeend',cells+a.limits.map(s=>'<p class="y22cite">'+esc(s)+'</p>').join('')+
        a.warnings.map(s=>'<p class="matNotice">'+esc(s)+'</p>').join('')+
        '<small>内置样例转录。引用前请核对表头、部件和脚注。原件 '+esc(t.sha256.slice(0,12))+'…</small><div class="wrap"></div>')
      const actions=el('.matInfo .wrap')
      const note=['限定条件','目标部件 '+a.subject,'第 3 页 · 表 1 · 第 '+a.rows.join('、')+' 行',a.answer,...a.limits,...a.warnings,...discrepancies,'机器转录，待核原图'].join(' · ')
      const material04={subject:a.subject,rows,notes,marks,discrepancies,headers:t.headers,engine:t.engine,sha256:t.sha256}
      add(actions,editing?'引用到当前草稿':'据此写经验',()=>{
        if(P!==project||request!==serial||editing&&d!==editing)return
        panel.close()
        if(attach)return attach({f,page:3,note,material04})
        if(!editing){
          document.querySelector('#discover22[open]')?.close()
          openWork(f.id,{page:3,fresh:true})
        }
        if(!d.evidence.some(e=>e.file===f.id&&e.note===note)){
          d.evidence.push({file:f.id,page:3,note,box:null,checked:false,sourceHash04:t.sha256,material04,preview:docLabel(f),leftLabel:'',rightLabel:''})
          if(d.file!==f.id&&!d.refs.includes(f.id))d.refs.push(f.id)
          keep();links();arrange();window.dispatchEvent(new Event('evidence22'))
        }
        toast('已带回原行与适用脚注，请核对后写下判断')
      },'btn')
    }catch(error){if(serial===request)info.textContent='暂时无法查表。'+(error.message||'请核对原件或稍后重试。')}
  }
  q.value=presets.find(x=>term.includes(x))||(/瓶座|瓶架/.test(term)?'门上瓶座':term||'门上瓶座')
  panel.showModal();lookup()
}
// Generated secondary readings · bench05/export05.py
const readings05 = {"sha": "754935b178254f0a54a3cebb21a2ee551a6ae863888861ac9f332bb64ec4ebd3", "engines": {"Docling · TableFormer Fast": [["1", "六块门面板", "金属板", "竖向拉丝/覆膜", "深石墨灰"], ["2", "箱体侧板/背板", "涂层钢板", "成型+喷涂", "哑光石墨灰"], ["3", "门端盖/把手饰条", "ABS/铝型材", "注塑/挤出", "深灰金属质感"], ["4", "门封条", "柔性 PVC", "", "深灰·哑光"], ["5", "内胆/保鲜盒", "ABS", "注塑成型", "暖白·细腻光泽"], ["6", "搁架/门上瓶座", "玻璃（展示设定）", "透明成型/倒角", "透明浅青"], ["7", "内胆灯罩", "透光 PC", "扩散处理", "暖白照明"], ["8", "触控显示面板", "玻璃", "丝印/镀膜", "深灰黑·银灰字"]], "PP-StructureV3 · Plus": [["1", "六块门面板", "金属板", "竖向拉丝/覆膜", "深石墨灰"], ["2", "箱体侧板／背板", "涂层钢板", "成型+喷涂", "哑光石墨灰"], ["3", "门端盖／把手饰条", "ABS/铝型材", "注塑/挤出", "深灰金属质感"], ["4", "门封条", "柔性PVC", "挤出成型", "深灰·哑光"], ["5", "內胆/保鲜盒", "ABS", "注塑成型", "暖白·细腻光泽"], ["6", "搁架/门上瓶座", "玻璃（展示设定）", "透明成型／倒角", "透明浅青"], ["7", "内胆灯罩", "透光PC", "扩散处理", "暖白照明"], ["8", "触控显示面板", "玻璃", "丝印/镀膜", "深灰黑·银灰字"]]}};
