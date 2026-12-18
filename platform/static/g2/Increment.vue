<script setup lang="ts">
import {computed,ref} from 'vue'
import {api,key,type Snapshot} from './api'
import Modal from './Modal.vue'
const props=defineProps<{pid:string;doc:Snapshot;entry:Snapshot['inbox'][number]}>()
type Item={item_id:string;target_id:string;target_type:string;revision:number}
const choices=computed(()=>{
 const d=props.entry.data
 return ((d.items||[]) as Item[]).filter(i=>['record','annotation'].includes(i.target_type)).map(i=>{
  const annotation=d.annotations.find(a=>a.annotation_id===i.target_id)
  const label=annotation?[annotation.field,annotation.value||annotation.action].join(' · '):d.records.find(r=>r.record_id===i.target_id)?.text
  return {id:i.item_id,label:'第 '+i.revision+' 版 · '+(label||'专业贡献').slice(0,90)}
 })
})
const open=ref(false),busy=ref(false),reviewed=ref(false),item=ref(''),question=ref(''),error=ref(''),created=ref('')
async function create(){
 if(busy.value||!question.value.trim()||!reviewed.value||!item.value)return
 busy.value=true
 try{
  const label='补问 · '+question.value.trim().slice(0,36)
  await api('/projects',{request_id:key(),label,mode:'open',category:'补充说明',nature:props.doc.project.nature,
   background:'补充核对',instruction:'请仅说明获准分享的内容，也可说明不确定。',questions:[question.value.trim()],
   followup_of:{project_id:props.pid,receipt_id:props.entry.receipt_id,item_id:item.value,reviewed:true}})
  created.value=label
  open.value=false;reviewed.value=false;question.value=''
 }catch(e){error.value=(e as Error).message}
 finally{busy.value=false}
}
</script>
<template>
 <button v-if="choices.length" @click="item=choices.length===1?choices[0].id:'';open=true;error=''">发起补问</button>
 <p v-if="created" role="status">已建 {{created}}，请回首页选择新任务并核对发放范围。</p>
 <Modal v-if="open" title="补问下一轮" :busy="busy" @close="open=false">
  <label>本机回指的贡献<select v-model="item" aria-label="原贡献"><option value="" disabled>请选择</option><option v-for="c in choices" :key="c.id" :value="c.id">{{c.label}}</option></select></label>
  <p>新任务只带你写下的问题。请提供必要的上下文，避免写入其他人的原话或身份。</p>
  <textarea v-model="question" aria-label="补问内容" placeholder="还需要核对哪一点？"></textarea>
  <label><input type="checkbox" v-model="reviewed">已查过现有资料，仍需补问且允许询问</label>
  <p v-if="error" role="alert">{{error}}</p>
  <template #actions><button :disabled="busy||!reviewed||!item||!question.trim()" @click="create">创建补问任务</button></template>
 </Modal>
</template>
