<script setup lang="ts">
import {ref,computed,onMounted,reactive} from 'vue'
import {api,key,prefix,type ProjectList,type Preview} from './api'
import Workspace from './Workspace.vue'
import Modal from './Modal.vue'
import Summary from './Summary.vue'
import Transfer from './Transfer.vue'
const transfer=ref<InstanceType<typeof Transfer>>()
const env=ref<ProjectList>(),studio=computed(()=>env.value?.role==='studio')
const id=ref(''),file=ref<HTMLInputElement>(),modal=ref(''),busy=ref(false),error=ref(''),incoming=ref<Preview>()
const form=reactive({label:'',category:'',background:'',instruction:'',questions:'',mode:'open',nature:'unknown'})
async function run(fn:()=>Promise<void>){
 if(busy.value)return
 busy.value=true;error.value=''
 try{await fn()}catch(e){error.value=(e as Error).message}finally{busy.value=false}
}
function open(name=''){modal.value=name;error.value='';if(env.value?.mode==='synthetic')form.nature='synthetic'}
async function home(){env.value=await api<ProjectList>('/projects');id.value='';if(env.value.pending)await read()}
async function create(){
 const r=await api<{project_id:string}>('/projects',{...form,questions:form.questions.split('\n').map(t=>t.trim()).filter(Boolean),request_id:key()})
 id.value=r.project_id;open()
 Object.assign(form,{label:'',background:'',category:'',instruction:'',questions:'',mode:'open',nature:'unknown'})
}
async function read(f?:File){
 const data=new FormData()
 if(f)data.set('file',f)
 incoming.value=f?await transfer.value!.upload<Preview>('/imports/preview',data):await api<Preview>('/pending/preview',{})
 open('核对来件')
}
function choose(){const el=file.value!,f=el.files?.[0];el.value='';if(f)run(()=>read(f))}
async function accept(){
 const r=await api<{project_id:string}>('/imports',{preview_id:incoming.value!.preview_id,request_id:key()})
 id.value=r.project_id;open()
}
onMounted(()=>{
 run(home)
 setInterval(async()=>{
   if(busy.value||modal.value||id.value)return
   try{
     const state=await api<ProjectList>('/projects')
     if(state.pending&&!busy.value&&!modal.value&&!id.value)run(()=>read())
   }catch{error.value='无法连接本机服务，请确认工作区仍开启'}
 },3000)
})
</script>
<template>
<Workspace v-if="id&&env" :pid="id" :env="env" @home="run(home)"/>
<template v-else>
<Transfer ref="transfer"/>
<input hidden ref="file" type="file" accept=".yanji,.zip" @change="choose">
<header class="top"><b class="brand"><i>研</i>研集</b><span>{{studio?'课题组 · 准备与接收':'企业 · 标注工作台'}}</span><small class="push">本机离线　{{env?.alias}}</small></header>
<main class="home">
 <section class="hero">
   <div class="symbol" aria-hidden="true">＋</div>
   <div class="eyebrow">研集　/　{{studio?'准备与接收':'我的工作'}}</div>
   <h1>{{studio?'准备一轮标注任务':'开始今天的标注'}}</h1>
   <p>{{studio?'整理背景和资料，发给工程师。收到成果后，在这里核对。':'打开收到的任务包，或独立提供一份资料和经验。'}}</p>
   <el-button type="primary" size="large" :disabled="busy||!env" @click="studio?open('新建任务'):file?.click()">{{studio?'新建任务':'打开任务包'}}</el-button>
   <el-button size="large" :disabled="busy||!env" @click="studio?file?.click():open('独立提供')">{{studio?'接收成果包':'独立提供'}}</el-button>
   <button v-if="!studio" @click="file?.click()">导入回执</button>
 </section>
 <section class="recent"><h2>{{studio?'项目与回件':'继续工作'}} <small>{{env?.projects.length||0}}</small></h2>
   <button v-for="p in env?.projects" :key="p.project_id" :disabled="busy" @click="id=p.project_id"><b>{{p.label}}</b><small>修订 {{p.snapshot_revision}}　 →</small></button>
   <p v-if="!env?.projects.length">本机暂无工作记录</p>
 </section>
</main>
</template>
<Modal v-if="modal" :title="modal" :busy="busy" @close="open()">
 <template v-if="modal==='核对来件'&&incoming">
   <p>{{incoming.sender}}　{{incoming.contract}}　{{incoming.duplicate?'重复来件，打开已有记录':''}}</p>
   <p v-if="incoming.contract==='yanji.receipt/1'">{{incoming.data.events?.length===1?'缺少关联事件，本次仅暂存，不推进接纳基线。':'请核对收件与接纳事件，确认后更新对应基线。'}}</p>
   <Summary :data="incoming.data"/>
 </template>
 <template v-else>
 <label>名称<input v-model="form.label"></label><label>品类<input v-model="form.category" placeholder="独立资料"></label>
 <label>项目背景<textarea v-model="form.background"/></label><label>本轮要求<input v-model="form.instruction"></label>
 <p v-if="env?.mode==='synthetic'">演示环境仅接受合成资料。</p>
 <label v-else>来源<select v-model="form.nature"><option value="unknown">待辨</option><option value="synthetic">合成</option><option value="real">真实</option></select></label>
 <template v-if="studio"><label>任务类型<select v-model="form.mode"><option value="open">自由说明</option><option value="supply">资料提供</option><option value="review">候选核实</option><option value="blind">独立盲核</option></select></label>
 <label>事项（每行一个）<textarea v-model="form.questions"/></label></template></template>
 <p class="error">{{error}}</p>
 <template #actions>
 <el-button v-if="modal==='核对来件'" type="primary" :disabled="busy" @click="run(accept)">{{incoming?.contract==='yanji.delivery/3'?'暂存成果':'接纳并继续'}}</el-button>
 <el-button v-else type="primary" :disabled="busy||!form.label.trim()||!form.background.trim()||!form.instruction.trim()||form.mode==='review'&&!form.questions.trim()" @click="run(create)">创建并进入</el-button></template>
</Modal>
<p v-if="error&&!modal" class="notice error">{{error}}</p>
</template>
