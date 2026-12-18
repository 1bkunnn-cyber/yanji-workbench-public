<script setup lang="ts">
import type {Payload} from './api'
defineProps<{data:Payload}>()
</script>
<template>
<template v-if="data.project"><h3>{{data.project.name}} · {{data.project.category}}</h3><p>{{data.project.background}}</p>
<p>{{data.batches[0]?.instruction}}</p>
<p v-for="a in data.assets" :key="a.asset_id">{{a.label}} · {{a.included?'含附件':'仅引用'}}</p>
<p v-for="t in data.tasks" :key="t.task_id">{{t.question}}</p>
<p v-for="c in data.candidates" :key="c.candidate_id">{{c.field}} · {{c.suggestion}}</p>
<article v-for="r in data.records" :key="r.record_id">{{r.text}}</article>
<article v-for="a in data.annotations" :key="a.annotation_id">{{a.field}}　{{a.raw}} → {{a.value||a.action}} {{a.unit}}　{{a.condition}}</article>
<p v-for="(f,i) in data.followups" :key="i">跟进 · {{f.question}} {{f.department}}</p>
</template>
<details :open="!data.project"><summary>查看全部交接字段</summary><pre>{{JSON.stringify(data,null,2)}}</pre></details>
</template>
