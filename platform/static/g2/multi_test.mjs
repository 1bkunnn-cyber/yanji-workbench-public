import {chromium} from 'playwright-core'
import assert from 'node:assert/strict'

const browser = await chromium.launch({channel:'msedge', headless:true})
const pages = [], errors = []
const button = (page,name) => page.getByRole('button',{name,exact:true})
const send = (page,file) => page.locator('input[type=file]').setInputFiles(file)

async function launch(url) {
  const page = await browser.newPage({viewport:{width:1440,height:900}})
  page.setDefaultTimeout(8000)
  pages.push(page)
  page.on('pageerror',e=>errors.push(e.message))
  await page.route('**/*',route=>{
    if(new URL(route.request().url()).origin===new URL(url).origin)return route.continue()
    errors.push('unexpected external request')
    return route.abort()
  })
  await page.goto(url)
  return page
}

async function issue(page,recipient) {
  await button(page,recipient?'发布任务包':'准备交付').click()
  if(recipient){
    const select=page.getByLabel('接收工程师')
    const value=await select.locator('option').filter({hasText:recipient+' ·'}).getAttribute('value')
    assert.ok(value)
    await select.selectOption(value)
  }
  await page.getByText(/^选择全部/).click()
  await button(page,'预览范围').click()
  if(recipient)await page.locator('dialog').getByText(new RegExp('接收方 · '+recipient)).waitFor()
  await button(page,'确认生成').click()
  const path=await page.locator('dialog input[readonly]').inputValue()
  assert.ok(path)
  await button(page,'关闭').click()
  return path
}

try {
  const [s,a,b]=await Promise.all([process.env.G2_STUDIO,process.env.G2_ENTERPRISE,process.env.G3_SECOND].map(launch))
  await button(s,'新建任务').click()
  for(const [label,text] of [['名称','合成多人任务'],['项目背景','工程设计对照'],['本轮要求','解释隔板'],['事项（每行一个）','隔板能否减薄？']])
    await s.getByLabel(label,{exact:true}).fill(text)
  await button(s,'创建并进入').click()
  const returns=[]
  for(const [engineer,alias,text] of [[a,'工程师','可以减薄'],[b,'工程师乙','建议保留厚度']]){
    await send(engineer,await issue(s,alias))
    await button(engineer,'接纳并继续').click()
    await engineer.locator('aside.right > section > label.check').filter({hasText:'隔板能否减薄？'}).click()
    const input=engineer.getByPlaceholder('这里做了什么？为什么这样处理？')
    await input.fill(text)
    await input.press('Control+Enter')
    await engineer.getByText(/标注已保存/).waitFor()
    returns.push(await issue(engineer))
  }
  for(const packet of returns.reverse()){
    await s.locator('.brand').click()
    await button(s,'接收成果包').waitFor()
    await send(s,packet)
    await button(s,'暂存成果').click()
    await button(s.locator('article').filter({hasText:'待核收'}),'查看明细').click()
    await s.locator('dialog').getByText(/^接纳第/).click()
    await s.locator('dialog').waitFor({state:'hidden'})
  }
  await button(s,'汇总已接纳贡献（2）').click()
  const rows=s.locator('dialog .tabulator-row')
  await rows.filter({hasText:'建议保留厚度'}).filter({hasText:'工程师乙'}).waitFor()
  await rows.filter({hasText:'可以减薄'}).waitFor()
  await s.getByPlaceholder('查找事项、人员、说明或跟进').fill('工程师乙')
  await rows.filter({hasText:'可以减薄'}).waitFor({state:'hidden'})
  assert.equal(await rows.filter({hasText:'建议保留厚度'}).count(),1)
  await button(s.locator('dialog'),'关闭').click()
  await button(s,'应收核对（2）').click()
  await button(s,'登记处置').first().click()
  await s.getByLabel('结论',{exact:true}).selectOption('different')
  await s.getByPlaceholder('核对理由，仅本机留存').fill('保留两种独立判断')
  await button(s,'保存处置').click()
  await s.getByText('已登记，可查看历史',{exact:false}).waitFor()
  await button(s,'应收核对（2）').click()
  await s.getByLabel('核对状态').selectOption('different')
  assert.equal(await s.locator('dialog article').count(),1)
  await s.getByText('保留两种独立判断',{exact:true}).waitFor()
  assert.deepEqual(errors,[])
  console.log('PASS three offline workspaces, independent contributions, reverse-order acceptance and filtering')
} catch(error){
  for(const p of pages)console.log((await p.locator('body').innerText()).slice(-400))
  throw error
} finally {await browser.close()}
