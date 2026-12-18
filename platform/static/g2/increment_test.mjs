import {chromium} from 'playwright-core'
import assert from 'node:assert/strict'

const browser=await chromium.launch({channel:'msedge',headless:true})
const pages=[],errors=[]
const button=(p,name)=>p.getByRole('button',{name,exact:true})
const click=(p,name)=>button(p,name).click()
const send=(p,path)=>p.locator('input[type=file]').setInputFiles(path)
async function start(url){
  const p=await browser.newPage({viewport:{width:1440,height:900}})
  pages.push(p)
  p.setDefaultTimeout(9000)
  p.on('pageerror',e=>errors.push(e.message))
  await p.route('**/*',r=>{
    if(new URL(r.request().url()).origin===new URL(url).origin)return r.continue()
    errors.push('unexpected external request')
    return r.abort()
  })
  await p.goto(url)
  return p
}
async function finish(p){
  await click(p,'确认生成')
  const path=await p.locator('dialog input[readonly]').inputValue()
  assert.ok(path)
  await click(p,'关闭')
  return path
}
async function issue(p,name,delta=false){
  await click(p,name)
  if(delta)await p.getByLabel('只交付已接纳后的新增和修订').check()
  await p.getByText(/^选择全部/).click()
  await click(p,'预览范围')
  if(delta){
    await p.locator('dialog').getByText('补充尺寸',{exact:true}).waitFor()
    assert.ok(!(await p.locator('dialog').textContent()).includes('原始私密说明'))
  }
  return finish(p)
}
async function home(p,name){
  await p.locator('.brand').click()
  await button(p,name).waitFor()
}
try{
  const s=await start(process.env.G2_STUDIO),e=await start(process.env.G2_ENTERPRISE)
  await click(s,'新建任务')
  for(const [label,text] of [['名称','增量测试'],['项目背景','背景'],['本轮要求','核对资料'],['事项（每行一个）','请说明尺寸']])
    await s.getByLabel(label,{exact:true}).fill(text)
  await click(s,'创建并进入')
  await send(e,await issue(s,'发布任务包'))
  await click(e,'接纳并继续')
  for(const text of ['原始私密说明','补充尺寸']){
    const field=e.getByPlaceholder('这里做了什么？为什么这样处理？')
    await field.fill(text)
    await field.press('Control+Enter')
    await e.getByText(/标注已保存/).waitFor()
    const path=await issue(e,'准备交付',text==='补充尺寸')
    await home(s,'接收成果包')
    await send(s,path)
    await click(s,'暂存成果')
    await click(s.locator('article').filter({hasText:'待核收'}),'查看明细')
    await s.locator('dialog').getByText(/^接纳第/).click()
    await s.locator('dialog').waitFor({state:'hidden'})
    if(text==='原始私密说明'){
      await click(s,'查看明细')
      await click(s,'生成回执')
      const receipt=await finish(s)
      await home(e,'导入回执')
      await send(e,receipt)
      await click(e,'接纳并继续')
    }
  }
  await button(s,'汇总已接纳贡献（2）').waitFor()
  await button(s,'发起补问').first().click()
  await s.getByLabel('补问内容').fill('请说明适用条件')
  assert.ok(await button(s,'创建补问任务').isDisabled())
  await s.getByLabel('已查过现有资料，仍需补问且允许询问').check()
  await click(s,'创建补问任务')
  await s.getByText(/已建 补问/).waitFor()
  await home(s,'新建任务')
  await s.getByText('补问 · 请说明适用条件',{exact:true}).click()
  await click(s,'发布任务包')
  await s.getByText(/^选择全部/).click()
  await click(s,'预览范围')
  await button(s,'确认生成').waitFor()
  assert.ok(!(await s.locator('dialog').textContent()).includes('原始私密说明'))
  assert.deepEqual(errors,[])
  console.log('PASS signed baseline, delta-only preview, manual follow-up with no prior statements')
}catch(error){
  for(const p of pages)console.log((await p.locator('body').innerText()).slice(-450))
  throw error
}finally{await browser.close()}
