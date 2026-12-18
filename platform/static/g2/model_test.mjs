import {chromium} from 'playwright-core'
import assert from 'node:assert/strict'
import {createHash} from 'node:crypto'

const browser=await chromium.launch({channel:'msedge',headless:true,args:['--use-angle=swiftshader','--enable-unsafe-swiftshader']})
const page=await browser.newPage({viewport:{width:1440,height:900}})
const errors=[]
const click=name=>page.getByRole('button',{name,exact:true}).first().click()
const send=(name,text)=>page.locator('input[type=file]').setInputFiles({name,mimeType:'application/octet-stream',buffer:Buffer.from(text)})
const url=process.env.G2_ENTERPRISE
page.on('pageerror',e=>errors.push(e.message))
await page.route('**/*',r=>{
 if(new URL(r.request().url()).origin===new URL(url).origin)return r.continue()
 errors.push('unexpected request')
 return r.abort()
})
try{
 await page.goto(url)
 await click('独立提供')
 for(const [name,text] of [['名称','三维合成件'],['项目背景','合成资料测试'],['本轮要求','指认模型']]){
   await page.getByLabel(name,{exact:true}).fill(text)
 }
 await click('创建并进入')
 await page.locator('.desk').waitFor()
 const model=page.waitForResponse(r=>r.url().includes('/renditions/'))
 await send('assembly.obj','o Left\nv 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\no Right\nv 1 1 0\nf -3 -1 -2\n')
 const response=await model
 assert.equal(response.status(),200)
 const hash='glb-sha256:'+createHash('sha256').update(await response.body()).digest('hex')
 const node=page.getByLabel('模型节点')
 await node.selectOption('node-1')
 await click('引用此处')
 const input=page.getByPlaceholder('这里做了什么？为什么这样处理？')
 await input.fill('合成装配节点说明')
 const record=page.waitForResponse(r=>r.url().endsWith('/records'))
 await input.press('Control+Enter')
 const saved=await record
 assert.equal(saved.status(),201)
 const locator=saved.request().postDataJSON().locations[0].locator
 assert.equal(locator.rendition,hash)
 assert.equal(locator.node,'node-1')
 assert.equal(locator.camera.length,16)
 await page.getByText(/标注已保存/).waitFor()
 await send('extra.txt','另一个合成资料')
 await page.locator('.viewer pre').waitFor()
 await click('回看')
 await page.getByRole('button',{name:/assembly\.obj · /}).first().click()
 await page.getByRole('button',{name:'采用当前视角'}).waitFor()
 assert.equal(await node.inputValue(),'node-1')
 assert.deepEqual(errors,[])
 console.log('PASS Blender OBJ conversion, derived SHA-256, saved camera and cross-file node recall')
}finally{await browser.close()}
