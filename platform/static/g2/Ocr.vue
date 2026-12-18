<script setup lang="ts">
import {ref,watch,onBeforeUnmount} from 'vue'
import {api,prefix,type Locator} from './api'

const props=defineProps<{project:string;assetId:string;source:HTMLCanvasElement|HTMLImageElement;locator:Locator}>()
const emit=defineEmits<{adopt:[text:string]}>()
type Line={text:string;score:number}
const lines=ref<Line[]>([]),busy=ref(false),error=ref('')
let generation=0
function reset(){generation++;lines.value=[];busy.value=false;error.value=''}
watch(()=>[props.locator,props.source],reset)
onBeforeUnmount(reset)

async function recognize(){
  reset()
  const id=generation
  busy.value=true
  try{
    const [x,y,w,h]=props.locator.rect!
    const src=props.source
    const iw=src instanceof HTMLImageElement?src.naturalWidth:src.width
    const ih=src instanceof HTMLImageElement?src.naturalHeight:src.height
    const width=iw*w,height=ih*h
    const scale=Math.min(1,4096/width,4096/height,Math.sqrt(2000000/(width*height)))
    const canvas=document.createElement('canvas')
    canvas.width=Math.floor(width*scale);canvas.height=Math.floor(height*scale)
    if(canvas.width<4||canvas.height<4)throw Error('请扩大文字选区')
    const ctx=canvas.getContext('2d')!
    ctx.fillStyle='white'
    ctx.fillRect(0,0,canvas.width,canvas.height)
    ctx.drawImage(src,x*iw,y*ih,width,height,0,0,canvas.width,canvas.height)
    const png=canvas.toDataURL('image/png').split(',')[1]
    if(!png||png.length>5592408)throw Error('请缩小文字选区')
    const result=await api<{lines:Line[]}>(prefix(props.project)+'ocr/'+props.assetId,{png})
    if(id!==generation)return
    lines.value=result.lines
    if(!lines.value.length)error.value='未识别出文字，可调整选区或手动录入'
  }catch(e){if(id===generation)error.value=(e as Error).message}
  finally{if(id===generation)busy.value=false}
}
</script>
<template>
  <button :disabled="busy" @click="recognize">{{busy?'本机识别中…':'识别选区文字'}}</button>
  <span role="status" v-if="error">{{error}}</span>
  <div v-if="lines.length" class="ocr-results">
    <small>识别候选 · 请对照原图，点击一行填入参数原值，仍需手动保存</small>
    <button @click="reset">收起</button>
    <button v-for="(line,i) in lines" :key="i" @click="emit('adopt',line.text);reset()">
      {{line.text}} · 置信度 {{Math.round(line.score*100)}}%
    </button>
  </div>
</template>
<style scoped>
.ocr-results{flex-basis:100%;max-height:8rem;overflow:auto;white-space:normal}
.ocr-results button{white-space:normal;overflow-wrap:anywhere}
</style>
