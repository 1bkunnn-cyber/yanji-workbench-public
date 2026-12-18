// Standalone synthetic smoke test. It never opens workspace materials.
import {build,preview} from 'vite'
import vue from '@vitejs/plugin-vue'
import {chromium} from 'playwright-core'
import {mkdir,writeFile} from 'node:fs/promises'
import assert from 'node:assert/strict'
const root='.probe'
await mkdir(root,{recursive:true})
await writeFile(root+'/index.html','<main></main><script type="module" src="/entry.ts"></script>')
await writeFile(root+'/entry.ts',"import {createApp} from 'vue';import Probe from './Probe.vue';createApp(Probe).mount('main')")
await writeFile(root+'/Probe.vue',`<script setup lang="ts">
import {onMounted,ref} from 'vue'
import {ElButton} from 'element-plus'
import 'element-plus/es/components/button/style/css'
import Konva from 'konva'
import {TabulatorFull as Tabulator} from 'tabulator-tables'
import 'tabulator-tables/dist/css/tabulator.min.css'
import * as pdf from 'pdfjs-dist'
import worker from 'pdfjs-dist/build/pdf.worker.min.mjs?url'
const status=ref('pending')
onMounted(async()=>{
const stage=new Konva.Stage({container:'draw',width:100,height:100})
const layer=new Konva.Layer();stage.add(layer);layer.add(new Konva.Rect({x:1,y:2,width:60,height:32,fill:'blue'}));layer.draw()
if(!stage.getIntersection({x:10,y:10}))throw Error('canvas')
new Tabulator('#table',{data:[{value:'fixture'}],columns:[{title:'原值',field:'value'}]})
pdf.GlobalWorkerOptions.workerSrc=worker
const loading=pdf.getDocument({data:new TextEncoder().encode(window.fixture)})
const doc=await loading.promise
const page=await doc.getPage(1)
const canvas=document.querySelector('#pdf')
await page.render({canvas,viewport:page.getViewport({scale:1})}).promise
await loading.destroy()
status.value='ready'
})
</script>
<template><div id="draw"></div><div id="table"></div><canvas id="pdf"/><ElButton @click="status='done'">{{status}}</ElButton></template>`)
const cfg={root,configFile:false,plugins:[vue()],logLevel:'error'}
await build(cfg)
const server=await preview({...cfg,preview:{host:'127.0.0.1',port:0}})
const browser=await chromium.launch({channel:'msedge',headless:true})
try {
 const page=await browser.newPage()
 const url=server.resolvedUrls.local[0]
 const external=[]
 page.on('pageerror',console.error)
 page.on('console',m=>console.log(m.text()))
 await page.route('**/*',r=>{if(r.request().url().startsWith(url))return r.continue();external.push(r.request().url());return r.abort()})
 let pdf='%PDF-1.4\n',xref='xref\n0 4\n0000000000 65535 f \n'
 for(const [i,body] of ['<</Type/Catalog/Pages 2 0 R>>','<</Type/Pages/Count 1/Kids[3 0 R]>>','<</Type/Page/MediaBox[0 0 100 100]/Parent 2 0 R/Resources<<>>>>'].entries()){
   xref+=String(pdf.length).padStart(10,'0')+' 00000 n \n';pdf+=(i+1)+' 0 obj\n'+body+'\nendobj\n'
 }
 pdf+=xref+'trailer\n<</Size 4/Root 1 0 R>>\nstartxref\n'+pdf.length+'\n%%EOF\n'
 await page.addInitScript(data=>window.fixture=data,pdf)
 await page.goto(url)
 await page.getByText('fixture').waitFor({timeout:7000})
 await page.getByRole('button',{name:'ready'}).click({timeout:7000})
 assert.equal(await page.locator('button').textContent(),'done')
 assert.deepEqual(external,[])
 console.log('PASS',browser.version(),'Vue TS Element Plus Konva Tabulator PDF.js local worker')
}finally{await browser.close();server.httpServer.close()}
