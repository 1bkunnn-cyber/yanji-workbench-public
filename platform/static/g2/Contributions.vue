<script setup lang="ts">
import {ref,nextTick,onBeforeUnmount,watch} from 'vue'
import type {TabulatorFull} from 'tabulator-tables'
import type {Snapshot} from './api'
import Modal from './Modal.vue'
const props=defineProps<{doc:Snapshot}>()
const emit=defineEmits<{inspect:[id:string]}>()
const visible=ref(false),host=ref<HTMLDivElement>(),query=ref(''),issues=ref(false)
let grid:TabulatorFull|undefined
function close(){
 grid?.destroy()
 grid=undefined
 visible.value=false
}
watch(()=>props.doc,close)
onBeforeUnmount(close)
function filter(){
 const q=query.value.trim().toLocaleLowerCase()
 grid?.setFilter(row=>(!issues.value||!!row.followup)&&['task','operator','speaker','text','followup'].some(k=>String(row[k]).toLocaleLowerCase().includes(q)))
}
async function show(){
 visible.value=true;query.value='';issues.value=false
 const {TabulatorFull}=await import('tabulator-tables')
 await import('tabulator-tables/dist/css/tabulator.min.css')
 await nextTick()
 if(!visible.value||!host.value)return
 grid=new TabulatorFull(host.value,{
   height:'48vh',layout:'fitDataStretch',data:props.doc.comparison.map(r=>({...r,operator:r.operator+' · '+r.sender.slice(0,8)})),
   columnDefaults:{formatter:'plaintext',resizable:true},
   columns:[
    {title:'来源',formatter:cell=>{
      const b=document.createElement('button')
      b.textContent='查看原包'
      b.onclick=()=>{const id=cell.getRow().getData().receipt;close();emit('inspect',id)}
      return b
    },headerSort:false},
    {title:'事项',field:'task',width:145,formatter:'textarea'},
    {title:'提交人',field:'operator'},{title:'陈述者',field:'speaker'},
    {title:'专业贡献',field:'text',width:260,formatter:'textarea'},
    {title:'核实',field:'status'},{title:'修订',field:'revision'},
    {title:'跟进',field:'followup',width:160,formatter:'textarea'}]
 })
 grid.on('tableBuilt',filter)
}
</script>
<template>
<button v-if="doc.comparison.length" @click="show">汇总已接纳贡献（{{doc.comparison.length}}）</button>
<Modal v-if="visible" title="按事项核对贡献" :busy="false" @close="close">
 <p>各人意见和各次修订分别保留。重复回件已去除，条数不作研究样本数。</p>
 <input v-model="query" placeholder="查找事项、人员、说明或跟进" @input="filter">
 <label><input type="checkbox" v-model="issues" @change="filter">只看带跟进记录的贡献</label>
 <div ref="host"></div>
</Modal>
</template>
