<script setup lang="ts">
import {ref,watch,nextTick,onMounted,onBeforeUnmount,shallowRef} from 'vue'
import {api,prefix,describe,type Asset,type LocationRef,type Locator} from './api'
import type Konva from 'konva'
import type {TabulatorFull} from 'tabulator-tables'
import type {PDFDocumentLoadingTask} from 'pdfjs-dist'
const props=defineProps<{project:string;asset:Asset;target?:Locator;marks:Locator[];receipt?:string}>()
type Cell=LocationRef & {raw:string}
const emit=defineEmits<{select:[l:LocationRef,raw:string];range:[r:Cell[]]}>()
const {asset_id,label}=props.asset
const host=ref<HTMLDivElement>(),view=ref<HTMLDivElement>(),error=ref(''),mode=ref('loading'),page=ref(props.target?.page||1),pages=ref(1),zoom=ref(1),show=ref(true),chosen=ref<Locator>(),manual=ref(''),text=ref('')
let K:typeof Konva,stage:Konva.Stage|undefined,layer:Konva.Layer,resize:ResizeObserver|undefined,source:HTMLImageElement|HTMLCanvasElement|undefined,pdf:PDFDocumentLoadingTask|undefined,disposed=false,url='',sequence=0
function select(locator:Locator,raw=''){chosen.value=locator;emit('select',{asset_id,locator},raw)}
function rectLoc(rect:number[]):Locator{return pdf?{type:'page',page:page.value,rect}:{type:'image',rect}}
function draw(){
  if(!source||!stage||!view.value)return
  const width=Math.max(1,(view.value.clientWidth-36)*zoom.value),height=width*source.height/source.width
  stage.size({width,height});layer.destroyChildren()
  layer.add(new K.Image({image:source,width,height,listening:false}))
  function mark(l:Locator,current:boolean){
    if(!l.rect||(l.page&&l.page!==page.value))return
    const [x,y,w,h]=l.rect
    layer.add(new K.Rect({x:x*width,y:y*height,width:w*width,height:h*height,stroke:current?'#1456a0':'#834500',strokeWidth:2,dash:current?[5,3]:[],listening:false}))
  }
  if(show.value)props.marks.forEach(l=>mark(l,false))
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
  s.on('pointerdown',()=>start=point())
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
defineExpose({clear:()=>{table.value?.deselectRow();chosen.value=undefined;draw()}})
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
  if(!l)return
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
  if(l.range&&table.value){
    const n=Number(l.range.replace(/^\D+/,''))
    if(n)table.value.setPageToRow(n).catch(()=>{error.value='原行不在当前范围，请清除筛选后查看'})
  }
  draw()
}
watch(()=>props.target,locate)
watch([zoom,show,()=>props.marks],draw)
watch(page,()=>render().catch(e=>error.value=e.message))
onMounted(async()=>{
  try{
    if(props.asset.form==='reference'){mode.value='未附原件，无法核对具体位置。';return}
    if(/\.(csv|xlsx)$/i.test(label)){await loadSheet();return}
    if(!/\.(png|jpe?g|webp|gif|bmp|pdf|txt|md)$/i.test(label)){mode.value='此格式可按整件说明';return}
    const blob=await api<Blob>(prefix(props.project)+(props.receipt?'inbox/'+props.receipt+'/':'')+'assets/'+asset_id,undefined,true)
    if(disposed)return
    if(/\.(txt|md)$/i.test(label)){
      text.value=new TextDecoder('utf-8',{fatal:true}).decode(await blob.arrayBuffer())
      mode.value='text';await nextTick();locate(props.target);return
    }
    K=(await import('konva')).default
    if(disposed)return
    if(/\.pdf$/i.test(label)){
      const lib=await import('pdfjs-dist')
      lib.GlobalWorkerOptions.workerSrc=(await import('pdfjs-dist/build/pdf.worker.min.mjs?url')).default
      const data=await blob.arrayBuffer()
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
    <template v-if="pdf"><button :disabled="page<=1" @click="page--">上一页</button>{{page}} / {{pages}}<button :disabled="page>=pages" @click="page++">下一页</button><button @click="select({type:'page',page})">选本页</button></template>
    <details><summary>输入坐标</summary><input aria-label="百分比坐标" v-model="manual" placeholder="左,上,宽,高 %"><button @click="manualRect">定位</button></details>
  </div>
  <div class="tools" v-if="mode==='table'">
    <input aria-label="筛选" v-model="filter" placeholder="筛选内容" @change="search">
    <select aria-label="批量列" v-model="col" @change="updateRange"><option v-for="f in columns" :key="f">{{f}}</option></select>
    <button @click="selectPage">选本页</button><button @click="table?.selectRow('active')">选筛选结果</button><button @click="table?.deselectRow()">清空 {{count}}</button>
  </div>
  <p class="error" v-if="error">{{error}}</p>
  <div class="viewport" ref="view" :class="{grid:mode==='table',drawing:mode==='visual'}">
    <div ref="host" class="media-host"></div>
    <pre v-if="mode==='text'" ref="textHost" tabindex="0" @mouseup="captureText" @keyup.shift="captureText">{{text}}</pre>
    <p v-else-if="!['visual','table'].includes(mode)">{{mode==='loading'?'正在读取资料…':mode}}</p>
  </div>
  <div class="tools"><button @click="select({type:'file'})">选整份</button><small>{{chosen?describe(chosen):'选择一处资料后，可在标注区引用'}}</small></div>
</div>
</template>
