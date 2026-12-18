const token=new URLSearchParams(location.hash.slice(1)).get('token') || ''
history.replaceState(null,'',location.pathname)
export type Locator = {type:'image'|'page'|'sheet'|'text'|'file'|'model';rect?:number[];page?:number;range?:string;sheet?:string;start?:number;end?:number;rendition?:string;node?:string;camera?:number[]}
export type LocationRef={asset_id:string;locator:Locator}
export type Asset={asset_id:string;sha256:string;label:string;version:string;form:string;included:boolean}
export type Field={asset_id:string;locator:Locator;field:string;raw:string;value?:string;unit?:string;condition?:string;action:string;task_id?:string;candidate_id?:string}
export type Candidate=Omit<Field,'action'> & {candidate_id:string;suggestion:string;position_id?:string}
export type RecordRow={record_id:string;text:string;revision:number;task_id?:string;actor_id:string}
export type Annotation=Field & {annotation_id:string;revision:number;evidence_id:string}
export type Payload={
  local_copies?:string[]
  coverage:{task_id:string;package:string;operator:string;sender:string;state:string;note:string;question:string;receipts:string[]}[]
  legacy?:{digest:string;entities:{table:string;id:string;source:unknown}[]}
  events?:unknown[]
  items?:unknown[]
  project:{name:string;category:string;background:string;nature:string}
  batches:{mode:string;instruction:string}[]
  tasks:{task_id:string;question:string}[];assets:Asset[]
  records:RecordRow[];annotations:Annotation[]
  followups:{question?:string;department?:string}[]
  candidates?:Candidate[];positions?:(LocationRef & {position_id:string})[]
  decisions:{kind:string;value:string;record_id?:string;annotation_id?:string;revision:number;basis?:string}[]
  bindings:{target_id:string;evidence_id:string}[]
  evidence:(LocationRef & {evidence_id:string;checked:boolean})[]
}
export type Draft={text:string;object_label:string;task_ids:string[];locations:LocationRef[];question:string;department:string;kind:string;asset_id:string;record_id?:string;requested?:boolean;speaker_alias?:string;reference_ids:string[];points?:{kind:string;text:string;location:number|null;supports:number|null}[]}
export type Snapshot=Payload & {comparison:{sender:string;operator:string;receipt:string;task:string;speaker:string;text:string;status:string;revision:number;followup:string}[];snapshot_revision:number;draft?:Draft;received:boolean;invite_mode?:string;history:{package_id:string;task_ids?:string[];recipient?:string;recipient_alias?:string;contract:string;at:string;status:string}[];inbox:{receipt_id:string;sender?:string;sender_alias?:string;package_id:string;sender_id?:string;status:string;accepted_count?:number;data:Payload}[]}
export type ProjectList={role:string;alias:string;peer:string;peers:{actor_id:string;alias:string;mode:string}[];mode:string;pending:boolean;projects:{project_id:string;label:string;snapshot_revision:number}[]}
export type Preview={preview_id:string;contract:string;sender:string;recipient:string;recipient_id:string;counts:Record<string,number>;duplicate:boolean;data:Payload}
export const key=()=>crypto.randomUUID()
export const prefix=(id:string)=>'/projects/'+encodeURIComponent(id)+'/'
export const describe=(l:Locator)=>l.type==='model'?'三维节点 '+l.node:l.type==='sheet'?l.sheet+' · '+l.range:l.type==='text'?'文字 '+l.start+'–'+l.end:l.type==='file'?'整份资料':(l.page?'第 '+l.page+' 页':'图片')+(l.rect?' · 区域 '+l.rect.map(v=>Math.round(100*v)+'%').join(' '):'')
export function labelOf(data:Payload,ref:LocationRef){
  return (data.assets.find(a=>a.asset_id===ref.asset_id)?.label||'未附资料')+' · '+describe(ref.locator)
}
export function sendFile<T>(path:string,data:FormData,signal:AbortSignal,progress:(n:number)=>void):Promise<T>{
 return new Promise((resolve,reject)=>{
   const xhr=new XMLHttpRequest()
   xhr.open('POST','/api/v07'+path)
   xhr.setRequestHeader('X-Yanji-Token',token)
   xhr.responseType='json'
   xhr.upload.onprogress=e=>{if(e.lengthComputable)progress(Math.floor(e.loaded/e.total*100))}
   xhr.upload.onload=()=>progress(100)
   xhr.onload=()=>xhr.status>=200&&xhr.status<300?resolve(xhr.response):reject(Error(xhr.response?.message||'传输失败'))
   xhr.onerror=async()=>{
     const id=data.get('request_id')
     try{
       if(!id)throw Error()
       resolve(await api<T>(path.replace(/assets$/,'requests/'+id)))
     }catch{reject(Error('传输中断，请刷新核对后再试'))}
   }
   xhr.onabort=()=>reject(Error('传输已取消，请核对资料列表'))
   signal.addEventListener('abort',()=>xhr.abort(),{once:true})
   xhr.send(data)
 })
}
export async function api<T>(path:string,body?:object,asBlob=false):Promise<T>{
  const form=body instanceof FormData
  const headers:Record<string,string>={'X-Yanji-Token':token}
  if(body&&!form)headers['Content-Type']='application/json'
  const req={headers,method:body?'POST':'GET',body:form?body:JSON.stringify(body),cache:'no-store',redirect:'error'} as RequestInit
  const send=()=>fetch('/api/v07'+path,req)
  let res:Response
  try{res=await send()}catch(e){
    const rid=form?body.get('request_id'):(body as {request_id?:string})?.request_id
    if(!rid)throw e
    const base=path.match(/^\/projects\/[^/]+/)?.[0]||''
    const result=await fetch('/api/v07'+base+'/requests/'+rid,{headers,cache:'no-store',redirect:'error'})
    if(result.status===200)return await result.json()
    if(result.status!==404)throw Error('操作结果待对账，暂勿重做')
    res=await send()
  }
  if(!res.ok){
    const error=await res.json().catch(()=>null)
    throw Error(error?.message || '服务异常，请检查工作环境（'+res.status+'）')
  }
  return asBlob ? await res.blob() as T : await res.json()
}
