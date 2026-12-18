<script setup lang="ts">
import {onBeforeUnmount, ref} from 'vue'
import {sendFile} from './api'
const percent=ref(-1)
let controller:AbortController|undefined
async function upload<T>(path:string,form:FormData):Promise<T>{
 controller=new AbortController()
 percent.value=0
 try{return await sendFile<T>(path,form,controller.signal,n=>percent.value=n)}
 finally{percent.value=-1;controller=undefined}
}
defineExpose({upload})
onBeforeUnmount(()=>{if(percent.value<100)controller?.abort()})
</script>
<template>
<div v-if="percent>=0" class="sending" role="status">
 <progress :value="percent" max="100"></progress>
 {{percent<100?'正在传输 '+percent+'%':'正在校验，请等待结果'}}
 <button v-if="percent<100" @click="controller?.abort()">取消传输</button>
</div>
</template>
<style scoped>
.sending{position:fixed;bottom:3rem;left:50%;transform:translateX(-50%);background:white;color:#174373;box-shadow:0 3px 16px #18345330;border-radius:8px;padding:12px;display:flex;align-items:center;gap:12px;z-index:20}
</style>
