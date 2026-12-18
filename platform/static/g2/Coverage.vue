<script setup lang="ts">
import {computed,ref} from 'vue'
import type {Snapshot} from './api'
import Modal from './Modal.vue'
const props=defineProps<{doc:Snapshot}>()
const emit=defineEmits<{mark:[action:string,data:object];inspect:[id:string]}>()
const states:Record<string,string>={unreturned:'未收到',check:'待查',accepted:'已接纳',missing:'待补',conflict:'冲突',restricted:'受限',irrelevant:'不适用',different:'保留分歧'}
const open=ref(false),filter=ref(''),note=ref(''),state=ref('check'),copy=ref(''),receipt=ref('')
type Row=Snapshot['coverage'][number]
const current=ref<Row>()
const rows=computed(()=>props.doc.coverage.filter(r=>!filter.value||r.state===filter.value))
function edit(r:Row){
 current.value=r;state.value=r.state;note.value='';copy.value='';receipt.value=r.receipts.at(-1)!
}
function submit(){
 const r=current.value!
 emit('mark','coverage',{package:r.package,task_id:r.task_id,state:state.value,note:note.value,receipt:receipt.value,copy_id:copy.value||undefined})
 open.value=false
}
</script>
<template>
<button v-if="doc.coverage?.length" @click="open=true;current=undefined">应收核对（{{doc.coverage.length}}）</button>
<Modal v-if="open" title="按分派核对约定事项" :busy="false" @close="open=false">
 <p>仅统计已分派的事项。未收到只反映本机收件情况，接纳不代表已核实。</p>
 <select v-model="filter" aria-label="核对状态" @change="current=undefined"><option value="">所有状态</option><option v-for="(v,k) in states" :key="k" :value="k">{{v}} · {{doc.coverage.filter(r=>r.state===k).length}}</option></select>
 <article v-for="r in rows" :key="r.package+r.task_id">
   <b>{{states[r.state]}} · {{r.operator}} · {{r.sender.slice(0,8)}}</b> {{r.question}}
   <p v-if="r.note">{{r.note}}</p>
   <button v-for="(id,i) in r.receipts" :key="id" @click="open=false;emit('inspect',id)">核对来件 {{i+1}}</button>
   <button v-if="r.receipts.length" @click="edit(r)">登记处置</button>
   <section v-if="current?.package===r.package&&current.task_id===r.task_id">
    <label>对应来件<select v-model="receipt"><option v-for="(id,i) in r.receipts" :key="id" :value="id">来件 {{i+1}}</option></select></label>
    <label>结论<select aria-label="结论" v-model="state"><option v-for="(v,k) in states" :key="k" :value="k" :disabled="k==='unreturned'">{{v}}</option></select></label>
    <label v-if="r.state==='missing'&&state==='accepted'">已核准证据副本<select v-model="copy"><option value="" disabled>请先添加核准副本</option><option v-for="a in doc.assets.filter(a=>a.form==='copy')" :key="a.asset_id" :value="a.asset_id">{{a.label}}</option></select></label>
    <textarea v-model="note" placeholder="核对理由，仅本机留存"></textarea>
    <button :disabled="!note.trim()||(r.state==='missing'&&state==='accepted'&&!copy)" @click="submit">保存处置</button>
   </section>
 </article>
</Modal>
</template>
