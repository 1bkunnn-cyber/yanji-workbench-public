<script setup lang="ts">
import {ref,watch,nextTick,onMounted,onBeforeUnmount,shallowRef,defineAsyncComponent,computed} from 'vue'
const Model=defineAsyncComponent(()=>import('./Model.vue'))
import Ocr from './Ocr.vue'
const modelData=shallowRef<ArrayBuffer>()
const model=ref<{clear:()=>void}>()
import {api,prefix,describe,type Asset,type LocationRef,type Locator} from './api'
import type Konva from 'konva'
import type {TabulatorFull} from 'tabulator-tables'
import type {PDFDocumentLoadingTask} from 'pdfjs-dist'
const props=defineProps<{project:string;asset:Asset;target?:Locator;marks:Locator[];receipt?:string}>()
type Cell=LocationRef & {raw:string}
const emit=defineEmits<{select:[l:LocationRef,raw:string];range:[r:Cell[]];'clear-selection':[];ocr:[l:LocationRef,raw:string]}>()
const {asset_id,label}=props.asset
const host=ref<HTMLDivElement>(),view=ref<HTMLDivElement>(),error=ref(''),mode=ref('loading'),page=ref(props.target?.page||1),pages=ref(1),zoom=ref(1),show=ref(true),chosen=ref<Locator>(),manual=ref(''),text=ref('')
let K:typeof Konva,stage:Konva.Stage|undefined,layer:Konva.Layer,resize:ResizeObserver|undefined,source:HTMLImageElement|HTMLCanvasElement|undefined,pdf:PDFDocumentLoadingTask|undefined,disposed=false,url='',sequence=0
function select(locator:Locator,raw=''){chosen.value=locator;emit('select',{asset_id,locator},raw)}
const office=/\.(docx|pptx)$/i.test(label)
const converted=/\.(obj|stl)$/i.test(label)
async function sha(data:ArrayBuffer){
  return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',data)),x=>x.toString(16).padStart(2,'0')).join('')
}
let rendition:string|undefined
const changing=ref(false)
const relevant=computed(()=>props.marks.filter(l=>l.rect&&(!l.page||l.page===page.value)&&(!office||!!rendition&&l.rendition===rendition)))
function pageLoc():Locator{return {type:'page',page:page.value,...(office?{rendition}:{})}}
function rectLoc(rect:number[]):Locator{return pdf?{...pageLoc(),rect}:{type:'image',rect}}
function unselect(){chosen.value=undefined;emit('clear-selection');draw()}
function changePage(n:number){unselect();page.value=n}
function reveal(l:Locator){
  if(!l.rect||!view.value||!stage)return
  const [x,y,w,h]=l.rect
  view.value.scrollTo((x+w/2)*stage.width()-view.value.clientWidth/2+18,(y+h/2)*stage.height()-view.value.clientHeight/2+16)
}
function draw(){
  if(!source||!stage||!view.value)return
  const width=Math.max(1,(view.value.clientWidth-36)*zoom.value),height=width*source.height/source.width
  stage.size({width,height});layer.destroyChildren()
  layer.add(new K.Image({image:source,width,height,listening:false}))
  function mark(l:Locator,current:boolean){
    if(!l.rect||(l.page&&l.page!==page.value))return
    const [x,y,w,h]=l.rect
    const rect=new K.Rect({x:x*width,y:y*height,width:w*width,height:h*height,stroke:current?'#1456a0':'#834500',strokeWidth:2,strokeScaleEnabled:false,dash:current?[5,3]:[],draggable:current,hitStrokeWidth:10,fill:current?'rgba(20,86,160,.06)':undefined})
    layer.add(rect)
    if(!current){rect.on('click tap',()=>locate(l));return}
    rect.dragBoundFunc(p=>({x:Math.max(0,Math.min(p.x,width-rect.width())),y:Math.max(0,Math.min(p.y,height-rect.height()))}))
    layer.add(new K.Transformer({nodes:[rect],rotateEnabled:false,flipEnabled:false,keepRatio:false,ignoreStroke:true,anchorSize:9,
      boundBoxFunc:(prev,n)=>n.x<0||n.y<0||n.width<4||n.height<4||n.x+n.width>width||n.y+n.height>height?prev:n}))
    rect.on('dragend transformend',()=>{
      const a=Math.max(0,rect.x()/width),b=Math.max(0,rect.y()/height)
      select(rectLoc([a,b,Math.min(1-a,rect.width()*rect.scaleX()/width),Math.min(1-b,rect.height()*rect.scaleY()/height)]));nextTick(draw)
    })
  }
  if(show.value)relevant.value.forEach(l=>mark(l,false))
  if(chosen.value)mark(chosen.value,true)
  layer.draw()
}
function bind(){
  const s=stage=new K.Stage({container:host.value!})
  layer=new K.Layer();s.add(layer)
  let start:number[]|undefined
  function point(){
    const p=s.getPointerPosition()!
    return [p.x/s.width(),p.y/s.height()].map(v=>Math.max(0,Math.min(v,1)))
  }
  s.on('pointerdown',e=>{if(e.target===s&&!changing.value)start=point()})
  s.on('pointermove pointerup',e=>{
    if(!start||!s.getPointerPosition())return
    const [a,b]=start,[x,y]=point()
    if(e.type==='pointerup')start=undefined
    const w=Math.abs(x-a),h=Math.abs(y-b)
    if(w*s.width()<2||h*s.height()<2)return
    chosen.value=rectLoc([Math.min(a,x),Math.min(b,y),w,h])
    if(!start)select(chosen.value)
    draw()
  })
  s.on('pointerleave',()=>start=undefined)
  resize=new ResizeObserver(draw);resize.observe(view.value!)
}
async function render(){
  const id=++sequence
  if(pdf){
    const p=await (await pdf.promise).getPage(page.value)
    const base=p.getViewport({scale:1})
    const viewport=p.getViewport({scale:Math.min(2,2400/Math.max(base.width,base.height))})
    const canvas=document.createElement('canvas')
    canvas.width=Math.ceil(viewport.width);canvas.height=Math.ceil(viewport.height)
    await p.render({canvas,viewport}).promise
    if(id!==sequence||disposed)return
    source=canvas
  }
  if(!stage)bind()
  draw()
}
function manualRect(){
  const r=manual.value.split(/[,， ]+/).map(Number)
  if(r.length!==4||!r.every(Number.isFinite)||r[0]<0||r[1]<0||r[2]<=0||r[3]<=0||r[0]+r[2]>100||r[1]+r[3]>100){
    error.value='按百分比填写左、上、宽、高，例如 10,20,30,40';return
  }
  error.value='';select(rectLoc(r.map(n=>n/100)));draw()
}
const table=shallowRef<TabulatorFull>(),columns=ref<string[]>([]),col=ref('A'),filter=ref(''),count=ref(0),sheet=ref('')
function column(i:number):string{return (i>=26?column(Math.floor(i/26)-1):'')+String.fromCharCode(65+i%26)}
function updateRange(){
  const cells:Cell[]=(table.value?.getSelectedData()||[]).map(r=>({asset_id,locator:{type:'sheet',sheet:sheet.value,range:col.value+r.id},raw:String(r[col.value]??'')}))
  count.value=cells.length;emit('range',cells)
}
function search(){
  const grid=table.value!
  grid.deselectRow()
  if(filter.value)grid.setFilter((r:Record<string,unknown>)=>columns.value.some(f=>String(r[f]??'').includes(filter.value)))
  else grid.clearFilter(true)
}
function selectPage(){
  const grid=table.value!
  const offset=(Number(grid.getPage())-1)*50
  grid.selectRow(grid.getRows('active').slice(offset,offset+50))
}
defineExpose({clear:()=>{table.value?.deselectRow();model.value?.clear();chosen.value=undefined;draw()}})
async function loadSheet(){
  const {rows,sheet:name}=await api<{sheet:string;rows:string[][]}>(prefix(props.project)+(props.receipt?'inbox/'+props.receipt+'/':'')+'sheets/'+asset_id)
  const {TabulatorFull}=await import('tabulator-tables')
  await import('tabulator-tables/dist/css/tabulator.min.css')
  if(disposed)return
  mode.value='table';sheet.value=name
  columns.value=Array.from({length:rows.reduce((n,r)=>Math.max(n,r.length),0)},(_,i)=>column(i))
  const data=rows.map((row,i)=>({id:i+1,...Object.fromEntries(row.map((v,j)=>[column(j),v]))}))
  await nextTick()
  if(disposed)return
  const grid=table.value=new TabulatorFull(host.value!,{
    height:'100%',data,layout:'fitDataFill',selectableRows:'highlight',index:'id',pagination:true,paginationSize:50,
    columns:[{title:'选',formatter:'rowSelection',headerSort:false,frozen:true,width:42},{title:'行',field:'id',width:66,frozen:true},
      ...columns.value.map(field=>({title:field,field,formatter:'plaintext' as const,minWidth:134,maxWidth:420}))]})
  grid.on('cellClick',(_,cell)=>{
    const f=cell.getField()
    if(!f||f==='id')return
    if(!count.value)col.value=f
    select({type:'sheet',sheet:name,range:f+cell.getRow().getIndex()},String(cell.getValue()??''))
    updateRange()
  })
  grid.on('rowSelectionChanged',updateRange)
  grid.on('tableBuilt',()=>locate(props.target))
}
const textHost=ref<HTMLPreElement>()
function captureText(){
  const parent=textHost.value,selection=window.getSelection()
  if(!parent||!selection?.rangeCount||selection.isCollapsed)return
  const range=selection.getRangeAt(0)
  if(!parent.contains(range.commonAncestorContainer))return
  const prefix=range.cloneRange()
  prefix.selectNodeContents(parent)
  prefix.setEnd(range.startContainer,range.startOffset)
  const start=Array.from(prefix.toString()).length,raw=range.toString()
  if(raw)select({type:'text',start,end:start+Array.from(raw).length,rendition:'utf8-v1'},raw)
}
function locate(l?:Locator){
  if(!l||l.type==='model')return
  if(l.type==='page'&&(!pdf||office&&(!rendition||rendition!==l.rendition)||!l.page||l.page>pages.value)){
    unselect();error.value='派生版摘要或页码不匹配，请重新指认。';return
  }
  error.value=''
  if(l.type==='text'&&textHost.value){
    const node=textHost.value.firstChild,chars=Array.from(text.value)
    if(!node||l.rendition!=='utf8-v1'||l.start===undefined||l.end===undefined||l.end>chars.length){
      error.value='文字位置与当前资料不匹配'
      return
    }
    const range=document.createRange()
    range.setStart(node,chars.slice(0,l.start).join('').length)
    range.setEnd(node,chars.slice(0,l.end).join('').length)
    const selection=window.getSelection()
    selection?.removeAllRanges()
    selection?.addRange(range)
    if(view.value)view.value.scrollTop+=range.getBoundingClientRect().top-view.value.getBoundingClientRect().top-50
  }
  select(l)
  if(l.page)page.value=l.page
  reveal(l)
  if(l.range&&table.value){
    const n=Number(l.range.replace(/^\D+/,''))
    if(n)table.value.setPageToRow(n).catch(()=>{error.value='原行不在当前范围，请清除筛选后查看'})
  }
  draw()
}
watch(()=>props.target,locate)
watch([zoom,show,()=>props.marks],draw)
watch(page,async()=>{
  changing.value=true
  try{await render();if(chosen.value)reveal(chosen.value)}
  catch(e){error.value=(e as Error).message;source=undefined;layer?.destroyChildren();unselect()}
  finally{changing.value=false}
})
onMounted(async()=>{
  try{
    if(props.asset.form==='reference'){mode.value='未附原件，无法核对具体位置。';return}
    if(/\.(csv|xlsx)$/i.test(label)){await loadSheet();return}
    if(!office&&!converted&&!/\.(png|jpe?g|webp|gif|bmp|pdf|txt|md|glb)$/i.test(label)){mode.value='此格式可按整件说明';return}
    const blob=await api<Blob>(prefix(props.project)+(props.receipt?'inbox/'+props.receipt+'/':'')+(office||converted?'renditions/':'assets/')+asset_id,undefined,true)
    if(converted||/\.glb$/i.test(label)){
      if(blob.size>64*1024*1024)throw Error('模型超过 64 MiB，仅可整件引用')
      modelData.value=await blob.arrayBuffer()
      if(converted)rendition='glb-sha256:'+await sha(modelData.value)
      mode.value='model';return
    }
    if(disposed)return
    if(/\.(txt|md)$/i.test(label)){
      text.value=new TextDecoder('utf-8',{fatal:true}).decode(await blob.arrayBuffer())
      mode.value='text';await nextTick();locate(props.target);return
    }
    K=(await import('konva')).default
    if(disposed)return
    if(office||/\.pdf$/i.test(label)){
      const lib=await import('pdfjs-dist')
      lib.GlobalWorkerOptions.workerSrc=(await import('pdfjs-dist/build/pdf.worker.min.mjs?url')).default
      const data=await blob.arrayBuffer()
      if(office)rendition='pdf-sha256:'+await sha(data)
      if(disposed)return
      pdf=lib.getDocument({data,useWasm:false,useWorkerFetch:false})
      pages.value=(await pdf.promise).numPages
    }else{
      const image=new Image();image.src=url=URL.createObjectURL(blob)
      await image.decode();source=image
    }
    if(disposed)return
    mode.value='visual';await nextTick()
    if(!disposed){await render();locate(props.target)}
  }catch(e){error.value=(e as Error).message;mode.value='暂不能预览'}
})
onBeforeUnmount(()=>{disposed=true;resize?.disconnect();table.value?.destroy();stage?.destroy();pdf?.destroy();if(url)URL.revokeObjectURL(url)})
</script>
<template>
<div class="viewer">
  <div class="tools" v-if="mode==='visual'">
    <b>拖动框选</b><button @click="show=!show">{{show?'隐藏':'显示'}}标记</button>
    <button aria-label="缩小" @click="zoom=Math.max(.25,zoom-.25)">−</button><button @click="zoom=1">{{Math.round(zoom*100)}}%</button><button aria-label="放大" @click="zoom=Math.min(4,zoom+.25)">＋</button>
    <template v-if="pdf"><small v-if="office">派生 PDF</small><button :disabled="changing||page<=1" @click="changePage(page-1)">上一页</button>{{page}} / {{pages}}<button :disabled="changing||page>=pages" @click="changePage(page+1)">下一页</button><button :disabled="changing" @click="select(pageLoc());draw()">选本页</button></template>
    <button v-if="chosen?.rect" @click="unselect">重新框选</button>
    <Ocr v-if="!changing&&chosen?.rect&&source&&!receipt" :key="JSON.stringify(chosen)" :source="source" :locator="chosen" :project="project" :asset-id="asset_id" @adopt="raw=>chosen&&emit('ocr',{asset_id,locator:chosen},raw)"/>
    <select v-if="relevant.length" aria-label="回看本页标记" value="" @change="(e)=>{const el=e.target as HTMLSelectElement;locate(relevant[Number(el.value)]);el.value=''}">
      <option value="" disabled>回看 {{relevant.length}} 处</option>
      <option v-for="(m,i) in relevant" :value="i" :key="i">{{i+1}} · {{describe(m)}}</option>
    </select>
    <details><summary>输入坐标</summary><input aria-label="百分比坐标" v-model="manual" placeholder="左,上,宽,高 %"><button @click="manualRect">定位</button></details>
  </div>
  <div class="tools" v-if="mode==='table'">
    <input aria-label="筛选" v-model="filter" placeholder="筛选内容" @change="search">
    <select aria-label="批量列" v-model="col" @change="updateRange"><option v-for="f in columns" :key="f">{{f}}</option></select>
    <button @click="selectPage">选本页</button><button @click="table?.selectRow('active')">选筛选结果</button><button @click="table?.deselectRow()">清空 {{count}}</button>
  </div>
  <p class="error" v-if="error">{{error}}</p>
  <Model v-if="mode==='model'&&modelData" ref="model" :data="modelData" :target="target" :rendition="rendition" @pick="select($event)" @clear="unselect"/>
  <div v-else class="viewport" ref="view" :inert="changing" :class="{grid:mode==='table',drawing:mode==='visual'}">
    <div ref="host" class="media-host"></div>
    <pre v-if="mode==='text'" ref="textHost" tabindex="0" @mouseup="captureText" @keyup.shift="captureText">{{text}}</pre>
    <p v-else-if="!['visual','table'].includes(mode)">{{mode==='loading'?'正在读取资料…':mode}}</p>
  </div>
  <div class="tools"><button @click="select({type:'file'})">选整份</button><small>{{chosen?describe(chosen):'选择一处资料后，可在标注区引用'}}</small></div>
</div>
</template>
