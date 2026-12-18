<script setup lang="ts">
import type {Draft} from './api'
const props = defineProps<{draft:Draft; tasks:{task_id:string;question:string}[]}>()
function add(){
  const points = props.draft.points ??= []
  points.push({text:'',kind:'fact',location:null,supports:null})
}
function remove(i:number){
  const points=props.draft.points!
  points.splice(i,1)
  for(const p of points){
    if(p.supports===i)p.supports=null
    else if(p.supports!==null&&p.supports>i)p.supports--
  }
}
</script>
<template>
<details class="extra">
 <summary>代录、参考与知识点</summary>
 <label>代录对象化名（本人留空）<input v-model.trim="draft.speaker_alias" placeholder="仅登记来源，不替本人确认"></label>
 <label class="check"><input type="checkbox" v-model="draft.requested">需要后续跟进</label>
 <template v-if="tasks.length">
  <small>仅供参考，不计入直接答复</small>
  <label class="check" v-for="q in tasks" :key="q.task_id">
    <input type="checkbox" :value="q.task_id" v-model="draft.reference_ids" :disabled="draft.task_ids.includes(q.task_id)">{{q.question}}
  </label>
 </template>
 <p>按需从原话整理知识点。原话单独保留。</p>
 <article v-for="(point,i) in draft.points" :key="i">
  <strong>知识点 {{i+1}}</strong> <button type="button" @click="remove(i)">移除</button>
  <label>类型<select v-model="point.kind"><option value="fact">事实陈述</option><option value="judgment">专业判断</option><option value="experience">感受</option><option value="hypothesis">假设</option></select></label>
  <label>内容<input v-model="point.text"></label>
  <label>依据<select v-model="point.location"><option :value="null">无指定依据</option>
    <option v-for="(_,j) in draft.locations" :key="j" :value="j">引用 {{j+1}}</option>
  </select></label>
  <label>支持<select v-model="point.supports"><option :value="null">不建立关系</option>
    <option v-for="(_,j) in draft.points" :key="j" :value="j" :disabled="i===j">知识点 {{j+1}}</option>
  </select></label>
 </article>
 <button type="button" @click="add">＋ 拆出知识点</button>
</details>
</template>
<style scoped>
.extra{font-size:14px;margin:12px 0;color:#33465c}
summary{cursor:pointer;font-weight:600}
.extra article{padding:10px;border:1px solid #d1dce7;border-radius:6px;margin:8px 0}
</style>
