async function startSession22() {
  const response = await fetch('/api/session', {cache:'no-store'})
  if (!response.ok) throw Error('无法读取项目数据库，请检查本机服务。')
  const state = await response.json()
  if (!Number.isSafeInteger(state.revision) ||
      (state.db !== null && !state.db?.projects?.length))
    throw Error('项目数据格式异常，已暂停写入。')
  window.serverSession22 = state.db !== null
  if (window.serverSession22) db = state.db
  let revision = state.revision, dirty = false, running, conflict = false
  const cache = save
  const notice = document.createElement('button')
  notice.type = 'button'
  notice.className = 'notice05'
  notice.style.cssText = 'position:fixed;bottom:18px;left:18px;z-index:99999;background:#fff5df;color:#803800;padding:10px;border:1px solid #be9449;border-radius:6px'
  notice.hidden = true
  document.body.append(notice)

  async function drain() {
    try {
      while (dirty) {
        dirty = false
        const reply = await fetch('/api/session', {
          method:'PUT', headers:{'Content-Type':'application/json'},
          body:JSON.stringify({revision, db}), signal:AbortSignal.timeout(30000)
        })
        conflict = reply.status === 409
        if (!reply.ok) throw Error('写入失败')
        const result = await reply.json()
        if (!Number.isSafeInteger(result.revision) || result.revision <= revision)
          throw Error('版本异常')
        revision = result.revision
        notice.hidden = true
      }
      return true
    } catch {
      dirty = true
      notice.hidden = false
      notice.textContent = conflict
        ? '其他页面已更新，当前修改未写入数据库。请先导出，再刷新。'
        : '未写入项目数据库，点击重试'
      return false
    }
  }
  function flush() {
    if (conflict) return Promise.resolve(false)
    if (!running && dirty)
      running = Promise.resolve().then(drain).finally(() => { running = null })
    return running || Promise.resolve(true)
  }
  notice.onclick = flush
  window.flushSession22 = flush
  save = function () {
    cache()
    dirty = true
    void flush()
  }
  window.addEventListener('beforeunload', event => {
    if (dirty || running) {
      event.preventDefault()
      event.returnValue = true
    }
  })
  await restoreOriginals04()
  await start14()
  function openTutorialLink() {
    if (location.hash !== '#tutorial') return
    history.replaceState(history.state, '', location.pathname + location.search)
    intro06.open()
  }
  window.addEventListener('hashchange', openTutorialLink)
  openTutorialLink()
  if (!window.serverSession22) {
    save()
    await flush()
  }
}

async function openStorage071(btn){
  btn.disabled=true
  try{
    if(!await flushSession22())throw Error('请先解决保存冲突')
    const res=await fetch('/api/settings',{method:'POST',headers:{'X-Yanji':apiToken14}})
    if(!res.ok)throw Error('请从安装目录打开「安装与存储」')
    toast('已打开 Windows 设置窗口。迁移前请关闭旧项目页面。')
  }catch(e){toast(e.message)}finally{btn.disabled=false}
}
