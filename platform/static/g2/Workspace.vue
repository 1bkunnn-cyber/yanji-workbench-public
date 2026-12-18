<script setup lang="ts">
import {ref,computed,onMounted,onBeforeUnmount,watch,reactive} from 'vue'
import {api,key,prefix,labelOf,describe,type Snapshot,type Draft,type ProjectList,type LocationRef,type Locator,type Field,type Candidate,type Preview} from './api'
import Modal from './Modal.vue'
import Increment from './Increment.vue'
import Coverage from './Coverage.vue'
import Transfer from './Transfer.vue'
const transfer=ref<InstanceType<typeof Transfer>>()
import Contributions from './Contributions.vue'
import Summary from './Summary.vue'
import Media from './Media.vue'
import Extra from './Extra.vue'
import Review from './Review.vue'
function saveReview(route:string,body:object){
 run(async()=>{await command(route,body);msg.value='已登记，可查看历史'})
}
const {pid,env}=defineProps<{pid:string;env:ProjectList}>()
const emit=defineEmits<{home:[]}>()
const studio=env.role==='studio',doc=ref<Snapshot>(),busy=ref(false),error=ref(''),msg=ref(''),modal=ref(''),upload=ref<HTMLInputElement>()
const tab=ref(studio?'管理':'说明'),pane=ref('view')
const selection=ref<LocationRef>(),target=ref<Locator>(),range=ref<(LocationRef & {raw:string})[]>([])
const media=ref<InstanceType<typeof Media>>()
function clearSelection(){selection.value=undefined;target.value=undefined;range.value=[];media.value?.clear()}
function blank():Draft{return {text:'',object_label:'',task_ids:[],reference_ids:[],locations:[],question:'',department:'',kind:'judgment',asset_id:''}}
function detach(i:number){
 d.value.locations.splice(i,1)
 if(!d.value.locations.length)d.value.object_label=''
 for(const p of d.value.points??[]){
  if(p.location===i)p.location=null
  else if(p.location!==null&&p.location>i)p.location--
 }
}
const d=ref(blank()),asset=computed(()=>doc.value?.assets.find(a=>a.asset_id===d.value.asset_id))
const marks=computed(()=>doc.value?.evidence.filter(e=>e.asset_id===asset.value?.asset_id).map(e=>e.locator)||[])
const entries=computed(()=>[...(doc.value?.records||[]).map(r=>({id:r.record_id,title:r.text})),...(doc.value?.annotations||[]).map(r=>({id:r.annotation_id,title:r.field+' · '+(r.value||r.raw)}))].reverse())
function open(name=''){inspect.value=undefined;inspectTarget.value=undefined;modal.value=name;error.value='';msg.value=''}
async function run(fn:()=>Promise<void>){
 if(busy.value)return
 busy.value=true;error.value='';msg.value=''
 try{await fn()}catch(e){error.value=(e as Error).message}finally{busy.value=false}
}
const stale=ref(false)
async function refresh(){doc.value=await api<Snapshot>(prefix(pid)+'snapshot');stale.value=false}
let timer=0,dirty=0,saved='',pending:Promise<void>|undefined
const status=ref('')
async function flush(){
 clearTimeout(timer)
 if(pending)await pending
 if(!doc.value||studio||saved===JSON.stringify(d.value))return
 const content=JSON.stringify(d.value)
 status.value='草稿保存中 · 每日首次写入需校验备份'
 pending=api(prefix(pid)+'drafts',{request_id:key(),snapshot_revision:doc.value.snapshot_revision,content:JSON.parse(content)}).then(()=>{
   saved=content;dirty=0;status.value='草稿已保存'
 }).catch(e=>{status.value='未保存';throw e}).finally(()=>pending=undefined)
 await pending
}
watch(d,()=>{
 if(!doc.value||studio||saved===JSON.stringify(d.value))return
 dirty ||= Date.now();status.value='编辑中';clearTimeout(timer)
 timer=window.setTimeout(()=>flush().catch(e=>error.value=e.message),Math.max(0,Math.min(1000,dirty+5000-Date.now())))
},{deep:true})
function reset(v:Draft){clearTimeout(timer);dirty=0;status.value='';saved=JSON.stringify(v);d.value=v}
async function command<T=unknown>(name:string,body:object):Promise<T>{
 if(stale.value)throw Error('上次已提交，请刷新，不要重做')
 await flush()
 const meta={snapshot_revision:doc.value!.snapshot_revision,request_id:key()}
 if(body instanceof FormData)Object.entries(meta).forEach(([k,v])=>body.set(k,String(v)))
 const value=body instanceof FormData?await transfer.value!.upload<T>(prefix(pid)+name,body):await api<T>(prefix(pid)+name,{...body,...meta})
 try{await refresh()}catch{stale.value=true}
 return value
}
declare global {interface Window{__yanjiFlush?:()=>Promise<boolean>}}
window.__yanjiFlush=async()=>{if(busy.value)return false;try{await flush();return saved===JSON.stringify(d.value)||studio}catch(e){error.value=(e as Error).message;return false}}
onBeforeUnmount(()=>{clearTimeout(timer);delete window.__yanjiFlush})
onMounted(()=>run(async()=>{
 await refresh()
 const data=doc.value!,draft={...blank(),...data.draft}
 if(!data.assets.some(a=>a.asset_id===draft.asset_id))draft.asset_id=data.assets[0]?.asset_id||''
 reset(draft);f.task_id=data.tasks[0]?.task_id||''
 if(!studio&&data.candidates?.length)tab.value='参数'
}))
function browse(id:string,l?:Locator){
 selection.value=undefined;target.value=l?{...l}:undefined
 if(id!==d.value.asset_id){range.value=[];d.value.asset_id=id}
 pane.value='view'
}
function attach(){
 if(selection.value&&!d.value.locations.some(l=>JSON.stringify(l)===JSON.stringify(selection.value)))d.value.locations.push(selection.value)
 tab.value='说明';pane.value='right'
}
const useCopy=ref(false)
async function file(){
 const el=upload.value!,f=el.files?.[0];el.value=''
 if(!f)return
 const data=new FormData();data.set('file',f)
 if(useCopy.value){data.set('approved_copy','yes');useCopy.value=false}
 await command('assets',data);browse(doc.value!.assets.at(-1)!.asset_id);msg.value='资料已添加'
}
async function save(){
 const {asset_id,...body}=d.value
 await command('records',body)
 reset({...blank(),asset_id});selection.value=undefined;msg.value='标注已保存 · 未核实'
}
const decision=reactive({id:'',title:'',basis:'',check:false})
function ask(id:string,title:string,check:boolean){Object.assign(decision,{id,title,basis:'',check});open(check?'专业核实':'确认本人贡献')}
function done(id:string,value:string){return doc.value?.decisions.some(e=>(e.record_id===id||e.annotation_id===id)&&e.value===value)}
async function decide(){
 await command('decisions',{target_id:decision.id,kind:decision.check?'check':'confirm',value:decision.check?'checked':'confirmed',basis:decision.basis})
 open();msg.value='已登记决定'
}
const page=ref(0),pageSize=25,search=ref('')
const filtered=computed(()=>search.value?entries.value.filter(r=>r.title.includes(search.value)):entries.value)
watch(search,()=>page.value=0)
const evidenceIndex=computed(()=>{
 const byId=new Map(doc.value!.evidence.map(e=>[e.evidence_id,e]))
 const groups=new Map<string,Set<Snapshot['evidence'][number]>>()
 function add(id:string,ref:string){
   const ev=byId.get(ref)
   if(!ev)return
   if(!groups.has(id))groups.set(id,new Set())
   groups.get(id)!.add(ev)
 }
 for(const b of doc.value!.bindings)add(b.target_id,b.evidence_id)
 for(const a of doc.value!.annotations)add(a.annotation_id,a.evidence_id)
 return groups
})
function locations(id:string){return Array.from(evidenceIndex.value.get(id)||[])}
const f=reactive({field:'',raw:'',value:'',unit:'',condition:'',task_id:''})
function select(l:LocationRef,v:string){selection.value=l;f.raw=v;f.value=v}
const chosen=ref<string[]>([]),rows=ref<Field[]>([]),group=ref(0),plan=ref<{preview_id:string;groups:number[]}>()
const action=ref(''),note=ref(''),candidate=ref<Candidate>()
const actions:Record<string,string>={accepted:'采纳',corrected:'更正',rejected:'不认可',deferred:'待核',entered:'手填'}
function position(c:Candidate){
 const p=doc.value?.positions?.find(p=>p.position_id===c.position_id)
 return {asset_id:p?.asset_id||c.asset_id,locator:p?.locator||c.locator}
}
async function prepare(items:Field[]){
 rows.value=items
 plan.value=await command('annotations/preview',{rows:items})
 group.value=0;open('预览标注')
}
async function manual(){
 if(studio){await command('candidates',{...f,...selection.value,suggestion:f.value});msg.value='已添加候选';return}
 await prepare(range.value.length?range.value.map(r=>({...f,...r,value:r.raw,action:'entered'})):[{...f,...selection.value!,action:'entered'}])
}
function review(a:string,c?:Candidate){
 action.value=a;candidate.value=c;note.value=''
 if(a==='accepted')run(confirmReview)
 else {f.value=c!.suggestion;open('判断候选')}
}
async function confirmReview(){
 const selected=candidate.value?[candidate.value]:doc.value!.candidates!.filter(c=>chosen.value.includes(c.candidate_id))
 await prepare(selected.map(c=>({...position(c),field:c.field,raw:c.raw,unit:c.unit,condition:c.condition,task_id:c.task_id,
   candidate_id:c.candidate_id,action:action.value,note:note.value||undefined,value:action.value==='accepted'?c.suggestion:action.value==='corrected'?f.value:undefined})))
}
async function execute(){
 await command('annotations',{preview_id:plan.value!.preview_id,group_no:group.value+1})
 if(++group.value===plan.value!.groups.length){open();chosen.value=[];clearSelection();msg.value='已保存 '+rows.value.length+' 项标注 · 未核实';tab.value='回看'}
}
const ids=ref<string[]>([]),preview=ref<Preview>(),out=ref<{path:string;sha256:string}>(),receipt=ref('')
function adopt(l:LocationRef,raw:string){
 if(studio&&doc.value?.batches[0].mode!=='review'){msg.value='当前为开放任务，可切换至核实任务准备候选';return}
 if((f.raw||f.value)&&!window.confirm('用识别候选替换当前未保存的参数值？'))return
 select(l,raw);range.value=[];tab.value='参数';pane.value='right';msg.value='已填入识别文字，请对照原件核对'
}
const incremental=ref(false),tier=ref('original')
const tiers:Record<string,string>={original:'允许原件',copy:'仅核准副本',knowledge:'仅知识说明'}
const recipient=ref('')
const limits=computed(()=>{
 const levels=Object.keys(tiers)
 const peer=env.peers.find(p=>p.actor_id===recipient.value)||(!studio?env.peers[0]:undefined)
 return levels.slice(Math.max(levels.indexOf(doc.value?.invite_mode||'original'),levels.indexOf(peer?.mode||'original')))
})
watch(limits,values=>{if(!values.includes(tier.value))tier.value=values[0]})
function sent(id:string){
 const history=doc.value?.history.filter(h=>h.contract==='yanji.task/2'&&(h.recipient||env.peers[0]?.actor_id)===id)||[]
 return {prior:history.length>0,ids:new Set(history.flatMap(h=>h.task_ids??doc.value!.tasks.map(t=>t.task_id)))}
}
const available=computed(()=>env.peers.filter(p=>{
 if(p.mode==='internal')return false
 const state=sent(p.actor_id)
 return !state.prior||doc.value?.tasks.some(t=>!state.ids.has(t.task_id))
}))
const inspectTarget=ref<Locator>()
const inspect=ref<import('./api').Asset>()
const inbox=computed(()=>doc.value?.inbox.find(i=>i.receipt_id===receipt.value))
const sourceFiles=computed(()=>inbox.value?.data.assets.map(a=>{
 const own=doc.value?.assets.find(local=>local.asset_id===a.asset_id&&local.sha256===a.sha256&&local.included)
 return {asset:a.included?a:own,receipt:a.included?receipt.value:undefined,
   marks:inbox.value!.data.evidence.filter(e=>e.asset_id===a.asset_id).map(e=>e.locator)}
})||[])
const currentFile=computed(()=>sourceFiles.value.find(f=>f.asset===inspect.value))
const options=computed(()=>{
 const data=doc.value!
 const already=sent(recipient.value).ids
 return [...data.tasks.filter(t=>!studio||!already.has(t.task_id)).map(t=>({id:t.task_id,label:'事项 · '+t.question})),...data.assets.filter(a=>!data.local_copies?.includes(a.asset_id)&&(tier.value==='original'||tier.value==='copy'&&a.form==='copy')).map(a=>({id:a.asset_id,label:'资料 · '+a.label})),
  ...(studio?[]:entries.value.map(r=>({id:r.id,label:'贡献 · '+r.title})))]
})
async function exportPreview(reply=false){
 const data=doc.value!,selected=(id:string)=>ids.value.includes(id)
 const contract=studio?'yanji.task/2':'yanji.delivery/3'
 preview.value=await command('exports/preview',reply?{contract:'yanji.receipt/1',receipt_id:receipt.value}:{contract,mode:tier.value,incremental:!studio&&incremental.value,recipient_id:studio?recipient.value:undefined,asset_ids:data.assets.map(a=>a.asset_id).filter(selected),task_ids:data.tasks.map(a=>a.task_id).filter(selected),
 record_ids:data.records.map(a=>a.record_id).filter(selected),annotation_ids:data.annotations.map(a=>a.annotation_id).filter(selected)})
 open('接收方预览')
}
async function send(){out.value=await command('exports',{preview_id:preview.value!.preview_id,approved:true});open('文件已生成')}
async function accept(){await command('receipts',{receipt_id:receipt.value});open();msg.value='本批已接纳'}
</script>
<template>
<input hidden ref="upload" type="file" @change="run(file)">
<Transfer ref="transfer"/>
<header class="top">
 <button class="brand" :disabled="busy" @click="run(async()=>{await flush();emit('home')})"><i>研</i>首页</button>
 <span>{{studio?'课题组':'企业'}} · {{env.alias}}</span>
 <b class="title">{{doc?.project.name}}</b><small>{{busy?'正在处理…':status}}</small>
 <button v-if="status==='未保存'" @click="run(flush)">重试</button>
 <el-button v-if="doc" type="primary" :disabled="busy" @click="ids=[];tier=doc.invite_mode||'original';incremental=false;recipient=env.peers.length===1?env.peers[0].actor_id:'';open('选择范围')">{{studio?'发布任务包':'准备交付'}}</el-button>
</header>
<p v-if="stale" class="error">已提交，刷新失败。请勿重做。<button @click="run(refresh)">重新读取</button></p>
<div v-if="!modal&&(error||msg)" role="status" class="notice" :class="{error}" style="top:auto;bottom:2rem;pointer-events:none">{{error||msg}} <button style="pointer-events:auto" aria-label="关闭提示" @click="error=msg=''">×</button></div>
<template v-if="doc">
 <nav class="mobile"><button @click="pane='left'">资料</button><button @click="pane='view'">查看</button><button @click="pane='right'">{{studio?'管理':'标注'}}</button></nav>
 <main class="desk" :class="pane" :inert="busy&&!modal">
   <aside class="left">
     <h3>本轮要求</h3><p>{{doc.batches[0]?.instruction}}</p>
     <details v-if="studio&&doc.legacy"><summary>旧版只读资料 · {{doc.legacy.entities.length}} 项</summary>
       <small>仅供迁移核对，既往审核状态不转为核实结论。</small>
       <details v-for="r in doc.legacy.entities" :key="r.id"><summary>{{r.table}} · {{r.id.slice(0,8)}}</summary><pre>{{JSON.stringify(r,null,2)}}</pre></details>
     </details>
     <details><summary>项目背景</summary><p>{{doc.project.background}}</p></details>
     <section v-if="doc.project.nature==='unknown'&&!doc.received">
       <p>来源待辨，仅本机整理。核对归属与许可后请选择，确认后锁定。</p>
       <button v-for="n in ['real','synthetic']" :key="n" @click="saveReview('classify',{nature:n,reviewed:true})">确认是{{n==='real'?'真实资料':'合成资料'}}</button>
     </section>
     <h3>资料 <small>{{doc.assets.length}}</small></h3>
     <button class="asset" :aria-pressed="a.asset_id===d.asset_id" v-for="a in doc.assets" :key="a.asset_id" @click="browse(a.asset_id)">{{a.label}} <small>v{{a.version}} {{a.form==='copy'?'核准副本':''}}</small></button>
     <button class="add" @click="useCopy=false;upload?.click()">＋ 添加资料</button>
     <button @click="useCopy=true;upload?.click()">＋ 添加已核准副本</button>
     <small v-if="useCopy">仅选已经审核脱敏的独立文件，系统不会自动脱敏。</small>
     <h3>交接记录</h3><p v-if="!doc.history.length">暂无记录</p>
     <p v-for="h in doc.history" :key="h.package_id"><small>{{h.at}} · {{h.recipient_alias||env.peer}} · {{h.contract==='yanji.task/2'?'任务包':h.contract==='yanji.receipt/1'?'回执':'成果包'}} · {{h.status==='accepted'?'已接纳':'已生成'}}</small></p>
   </aside>
   <section class="center">
     <Media v-if="asset" ref="media" :key="asset.asset_id" :asset="asset" :marks="marks" :target="target" :project="pid" @clear-selection="selection=undefined" @ocr="adopt" @select="select" @range="range=$event"/>
     <div v-else class="empty"><strong>＋</strong><h2>添加需要说明的资料</h2><p>支持图片、PDF、表格、文本和 GLB 模型。安装 LibreOffice 后可预览 DOCX 和 PPTX。</p><el-button @click="upload?.click()">选择本机文件</el-button></div>
     <div v-if="selection" class="selection"><small>{{labelOf(doc,selection)}}</small>
       <button v-if="!studio" @click="attach">引用此处</button>
       <button v-if="!studio||doc.batches[0].mode==='review'" @click="pane='right';tab=studio?'管理':'参数'">{{studio?'准备候选':'标注参数'}}</button>
     </div>
   </section>
   <aside class="right">
     <nav v-if="!studio"><button v-for="t in ['说明','参数','回看']" :key="t" :aria-pressed="tab===t" @click="tab=t">{{t}}{{t==='参数'&&doc.candidates?.length?'与候选':''}}</button></nav>
     <section v-if="tab==='说明'">
       <h3 v-if="doc.tasks.length">回应事项 <small>可多选</small></h3>
       <label class="check" v-for="q in doc.tasks" :key="q.task_id"><input type="checkbox" :value="q.task_id" v-model="d.task_ids">{{q.question}}</label>
       <h3>专业说明</h3>
       <select aria-label="说明类型" v-model="d.kind"><option value="judgment">专业判断</option><option value="fact">事实描述</option><option value="experience">实践经验</option><option value="hypothesis">待验证假设</option></select>
       <textarea rows="6" v-model="d.text" placeholder="这里做了什么？为什么这样处理？" @keydown.ctrl.enter.prevent="!$event.isComposing&&!$event.repeat&&d.text.trim()&&run(save)"></textarea>
       <h3>已引用位置 <small>{{d.locations.length}}</small></h3>
       <div class="line" v-for="(l,i) in d.locations" :key="i"><button @click="browse(l.asset_id,l.locator)">{{labelOf(doc,l)}}</button><button aria-label="移除引用" @click="detach(i)">×</button></div>
       <button v-if="selection" @click="attach">＋ 引用当前选择</button>
       <input v-if="d.locations.length" placeholder="对象名称（可选）" v-model="d.object_label">
       <details><summary>后续问题与咨询部门</summary><input placeholder="需要继续了解什么" v-model="d.question"><input placeholder="建议咨询部门" v-model="d.department"></details>
       <Extra :draft="d" :tasks="doc.tasks"/>
       <el-button type="primary" :disabled="busy||!d.text.trim()" @click="run(save)">保存标注　Ctrl + Enter</el-button>
       <p><small>保存后可继续标注。核实请到「回看」。</small></p>
     </section>
     <section v-if="studio">
       <h2>任务准备</h2><p v-for="q in doc.tasks" :key="q.task_id">{{q.question}}</p>
       <Coverage :doc="doc" @mark="saveReview" @inspect="receipt=$event;open('核收成果')"/>
       <Contributions :doc="doc" @inspect="receipt=$event;open('核收成果')"/>
       <h3>收到的成果</h3><p v-if="!doc.inbox.length">从首页接收成果包</p>
       <article v-for="item in doc.inbox" :key="item.receipt_id"><b>{{item.status==='accepted'?'已接纳':'待核收'}} · {{item.sender_alias||env.peer}} · {{item.sender?.slice(0,8)}}</b><button @click="receipt=item.receipt_id;open('核收成果')">查看明细</button><Increment v-if="item.status==='accepted'" :entry="item" :pid="pid" :doc="doc"/></article>
     </section>
     <section v-if="tab==='参数'||studio&&doc.batches[0].mode==='review'">
       <h3>{{studio?'预填候选':'参数标注'}}</h3>
       <p>{{selection?labelOf(doc,selection):'请先选择资料位置'}}</p>
       <select v-if="doc.tasks.length" v-model="f.task_id" aria-label="关联事项"><option v-if="!studio" value="">无指定事项</option><option v-for="t in doc.tasks" :key="t.task_id" :value="t.task_id">{{t.question}}</option></select>
       <label>属性<input v-model="f.field" placeholder="例如 板材厚度"></label>
       <template v-if="studio||!range.length"><label>资料原值<input v-model="f.raw"></label><label>{{studio?'候选建议':'标注值'}}<input v-model="f.value"></label></template>
       <p v-else>已选 {{range.length}} 行，按各行原值分别生成。请排除表头和例外。</p>
       <label>单位<input v-model="f.unit"></label><label>适用条件<input v-model="f.condition"></label>
       <el-button type="primary" :disabled="busy||!f.field||((studio||!range.length)&&(!selection||!f.raw||!f.value))" @click="run(manual)">{{studio?'添加候选':'预览标注'}}</el-button>
       <h3 v-if="doc.candidates?.length">候选内容</h3>
       <article v-for="c in doc.candidates" :key="c.candidate_id">
         <label class="check"><input v-if="!studio" type="checkbox" v-model="chosen" :value="c.candidate_id">{{c.field}} · {{c.suggestion}} {{c.unit}}</label>
         <p>原值 {{c.raw}}　{{c.condition}}</p>
         <button @click="browse(position(c).asset_id,position(c).locator)">定位来源</button>
         <div v-if="!studio" class="actions"><button v-for="a in ['accepted','corrected','deferred','rejected']" :key="a" @click="review(a,c)">{{actions[a]}}</button></div>
       </article>
       <button v-if="!studio&&chosen.length" @click="review('accepted')">预览采纳 {{chosen.length}} 项</button>
     </section>
     <section v-if="tab==='回看'">
       <h3>本人工作 · {{entries.length}}</h3>
       <template v-if="entries.length>pageSize">
         <input v-model="search" placeholder="查找说明与参数">
         <button :disabled="!page" @click="page--">上一组</button>
         {{page+1}} / {{Math.max(1,Math.ceil(filtered.length/pageSize))}}
         <button :disabled="(page+1)*pageSize>=filtered.length" @click="page++">下一组</button>
       </template>
       <article v-for="r in filtered.slice(page*pageSize,(page+1)*pageSize)" :key="r.id"><p>{{r.title}}</p>
         <button v-for="e in locations(r.id)" :key="e.evidence_id" @click="browse(e.asset_id,e.locator)">{{labelOf(doc,e)}}</button>
         <Review :target="r.id" :doc="doc" :pid="pid" @save="saveReview"/>
         <div class="actions"><button :disabled="done(r.id,'confirmed')" @click="ask(r.id,r.title,false)">{{done(r.id,'confirmed')?'已确认':'本人确认'}}</button><button :disabled="done(r.id,'checked')" @click="ask(r.id,r.title,true)">{{done(r.id,'checked')?'已核实':'专业核实'}}</button></div>
       </article>
     </section>
   </aside>
 </main>
 <footer class="foot">{{doc.project.category}}　/　{{doc.records.length}} 条说明　·　{{doc.annotations.length}} 项标注　·　{{doc.followups.length}} 条跟进 <span>{{busy?'处理中 · 每日首次写入需校验备份':'本机离线'}}　·　修订 {{doc.snapshot_revision}}</span></footer>
<Modal v-if="modal" :title="modal" :busy="busy" @close="open()">
 <template v-if="modal==='专业核实'||modal==='确认本人贡献'">
 <p>{{decision.title}}</p><p v-if="!decision.check">仅确认此项是本人贡献，不作专业核实。</p><textarea v-else placeholder="核实依据" v-model="decision.basis"/>
 <el-button type="primary" :disabled="busy||decision.check&&!decision.basis.trim()" @click="run(decide)">{{modal}}</el-button></template>
 <template v-if="modal==='判断候选'"><p>{{actions[action]}} · {{candidate?.suggestion}}</p>
 <input v-if="action==='corrected'" v-model="f.value" placeholder="更正值"><textarea v-model="note" placeholder="判断理由（必填）"/><button :disabled="busy||!note.trim()" @click="run(confirmReview)">预览判断</button></template>
 <template v-if="modal==='预览标注'&&plan"><p>共 {{rows.length}} 项 · 第 {{group+1}} / {{plan.groups.length}} 批，保存不会核实。</p>
 <el-button type="primary" :disabled="busy" @click="run(execute)">保存本批 {{plan.groups[group]}} 项</el-button>
 <article v-for="(r,i) in rows" :key="i">{{actions[r.action]}} · {{labelOf(doc,r)}}　{{r.field}}　{{r.raw}} → {{r.value}} {{r.unit}} {{r.condition}}</article></template>
 <template v-if="modal==='选择范围'">
 <label>交付级别<select aria-label="交付级别" v-model="tier" @change="ids=[]"><option v-for="key in limits" :key="key" :value="key">{{tiers[key]}}</option></select></label>
 <p v-if="tier==='knowledge'">限独立说明。请逐字检查项目背景、事项及说明，含原件定位的贡献会被阻止。</p>
 <label v-if="!studio&&doc.history.some(h=>h.status==='accepted')" class="check"><input type="checkbox" v-model="incremental">只交付已接纳后的新增和修订</label>
 <label v-if="studio&&env.peers.length>1">接收工程师<select aria-label="接收工程师" v-model="recipient" @change="ids=[]"><option disabled value="">{{available.length?'请选择接收人':'本轮已全部分派'}}</option><option v-for="p in available" :key="p.actor_id" :value="p.actor_id">{{p.alias}} · {{p.actor_id.slice(0,8)}}</option></select></label>
 <p>请勾选要发送的事项、贡献及附件。关联资料若未选原件，仅保留获准引用。</p>
 <button @click="ids=options.map(o=>o.id)">选择全部 {{options.length}} 项</button><button @click="ids=[]">清空</button>
 <label v-for="o in options" :key="o.id" class="check"><input type="checkbox" v-model="ids" :value="o.id">{{o.label}}</label>
 <el-button type="primary" :disabled="busy||(studio&&!available.some(p=>p.actor_id===recipient))" @click="run(()=>exportPreview())">预览范围</el-button></template>
 <template v-if="modal==='接收方预览'&&preview"><p>接收方 · {{preview.recipient}} · {{preview.recipient_id.slice(0,8)}}　{{preview.contract}} {{preview.contract==='yanji.receipt/1'?'':tiers[tier]}}</p><Summary :data="preview.data"/>
 <el-button type="primary" :disabled="busy" @click="run(send)">确认生成</el-button></template>
 <template v-if="modal==='文件已生成'&&out"><p>请按授权渠道交接，尚未确认送达。</p><input :value="out.path" readonly @focus="($event.target as HTMLInputElement).select()"><p>SHA-256　{{out.sha256}}</p></template>
 <template v-if="modal==='核收成果'&&inbox"><Summary :data="inbox.data"/>
 <template v-for="(file,i) in sourceFiles" :key="i">
 <section v-if="file.asset">
   <button @click="inspect=file.asset;inspectTarget=undefined">查看 {{file.asset.label}}</button>
   <small v-if="!file.receipt">本地同版原件</small>
   <button v-for="(loc,j) in file.marks" :key="j" @click="inspect=file.asset;inspectTarget={...loc}">依据 {{j+1}} · {{describe(loc)}}</button>
 </section>
 </template>
 <div class="inspection" v-if="inspect&&currentFile"><Media :key="inspect.asset_id" :project="pid" :receipt="currentFile.receipt" :asset="inspect" :target="inspectTarget" :marks="currentFile.marks"/></div>
 <p>已接纳 {{inbox.accepted_count||0}} / {{inbox.data.items?.length}}</p>
 <el-button v-if="inbox.status!=='accepted'" type="primary" :disabled="busy" @click="run(accept)">接纳第 {{(inbox.accepted_count||0)+1}} 至 {{Math.min((inbox.accepted_count||0)+500,inbox.data.items?.length||0)}} 项</el-button>
 <el-button v-else type="primary" :disabled="busy" @click="run(()=>exportPreview(true))">生成回执</el-button>
 </template>
 <p class="error" role="alert">{{error}}</p>
</Modal>
</template>
</template>
