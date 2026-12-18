<script setup lang="ts">
import {computed,ref} from 'vue'
import {api,prefix,type Snapshot} from './api'
const props=defineProps<{pid:string;doc:Snapshot;target:string}>()
const emit=defineEmits<{save:[route:string,payload:object]}>()
const record=computed(()=>props.doc.records.find(r=>r.record_id===props.target))
const current=computed(()=>props.doc.decisions.filter(r=>(r.record_id||r.annotation_id)===props.target))
const refs=computed(()=>props.doc.bindings.filter(b=>b.target_id===props.target))
const basis=ref(''),method=ref(''),version=ref(''),result=ref(''),text=ref(''),editing=ref(false)
const history=ref<{revision:number;text:string;values:string[]}[]>([]),error=ref('')
const labels:Record<string,string>={checked:'已核实',unchecked:'未核实',confirmed:'已确认',withdrawn:'撤销确认',passed:'验证通过',failed:'未通过',pending:'待验证',resolved:'已解决',unresolved:'未解决'}
function choose(kind:string,value:string){
 emit('save','decisions',{target_id:props.target,kind,value,basis:basis.value,method:method.value,target_version:version.value,result:result.value})
}
async function load(){
 try{history.value=await api(prefix(props.pid)+'history/'+props.target)}
 catch(e){error.value=(e as Error).message}
}
</script>
<template>
 <details>
 <summary>依据、修订与验证</summary>
 <p v-for="entry in current" :key="entry.kind">{{labels[entry.value]}}　{{entry.basis}}</p>
 <button @click="load">查看历史</button>
 <p v-if="error">{{error}}</p>
 <p v-for="(h,i) in history" :key="i">第 {{h.revision}} 版 · {{h.text}}　{{h.values.map(v=>labels[v]).join('、')}}</p>
 <button v-if="record&&!editing" @click="text=record.text;editing=true">修改原话</button>
 <div v-if="record&&editing">
  <textarea v-model="text" aria-label="修订原话"/>
  <p>保存为新修订，原有结论留在旧版。</p>
  <button :disabled="!text.trim()||text===record.text" @click="emit('save','records',{record_id:record.record_id,base_revision:record.revision,text});editing=false">保存修订</button>
  <button @click="editing=false">取消</button>
 </div>
 <div v-for="(b,i) in refs" :key="b.evidence_id">
  <p>依据 {{i+1}} · {{doc.evidence.find(e=>e.evidence_id===b.evidence_id)?.checked?'原文相符':'未确认相符'}}</p>
  <button v-for="(s,k) in {matched:'原文相符',different:'不符',unclear:'无法核对'}" :key="k"
    @click="emit('save','source-checks',{target_id:target,evidence_id:b.evidence_id,result:k})">{{s}}</button>
 </div>
 <button v-if="current.some(x=>x.value==='checked')" @click="choose('check','unchecked')">撤销核实及依赖结论</button>
 <button v-if="current.some(x=>x.value==='confirmed')" @click="choose('contribution','withdrawn')">撤销本人确认</button>
 <label>决定依据<input v-model="basis"></label>
 <div v-if="record?.task_id||doc.annotations.some(a=>a.annotation_id===target&&a.task_id)">
  <button :disabled="!basis.trim()" @click="choose('resolution','resolved')">登记此答复已解决</button>
  <button @click="choose('resolution','unresolved')">重新打开</button>
 </div>
 <details><summary>登记工程验证</summary>
  <input placeholder="验证方法" v-model="method">
  <input placeholder="验证对象版本" v-model="version">
  <textarea placeholder="验证结果" v-model="result"/>
  <button :disabled="!(basis.trim()&&result.trim()&&version.trim()&&method.trim())" @click="choose('validation','passed')">验证通过</button>
  <button :disabled="!(basis.trim()&&result.trim()&&version.trim()&&method.trim())" @click="choose('validation','failed')">验证未通过</button>
  <button @click="choose('validation','pending')">退回待验证</button>
 </details>
 </details>
</template>
