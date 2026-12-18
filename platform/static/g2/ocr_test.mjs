import assert from 'node:assert/strict'

export async function testOcr(e){
  const img=await e.evaluate(()=>{
    const c=document.createElement('canvas')
    c.width=550;c.height=140
    const ctx=c.getContext('2d')
    ctx.fillStyle='white';ctx.fillRect(0,0,c.width,c.height)
    ctx.fillStyle='black';ctx.font='88px Arial';ctx.fillText('12345',30,101)
    return c.toDataURL().split(',')[1]
  })
  await e.locator('input[type=file]').setInputFiles({name:'numbers.png',mimeType:'image/png',buffer:Buffer.from(img,'base64')})
  await e.locator('.asset').filter({hasText:'numbers.png'}).waitFor()
  await e.getByText('输入坐标',{exact:true}).click()
  await e.getByLabel('百分比坐标').fill('0,0,100,100')
  await e.getByRole('button',{name:'定位',exact:true}).click()
  await e.getByRole('button',{name:'标注参数',exact:true}).click()
  const raw=e.getByLabel('资料原值',{exact:true})
  const before=await raw.inputValue()
  await e.getByRole('button',{name:'识别选区文字'}).click()
  const adopt=e.getByRole('button',{name:/12345 · 置信度/})
  await adopt.waitFor({timeout:55000})
  assert.equal(await raw.inputValue(),before)
  await adopt.click()
  assert.equal(await raw.inputValue(),'12345')
  console.log('PASS local OCR selection, no automatic acceptance')
}
