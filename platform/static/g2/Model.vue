<script setup lang="ts">
import {ref,onMounted,onBeforeUnmount,watch} from 'vue'
import {AmbientLight,Box3,BoxHelper,DirectionalLight,LoadingManager,Matrix4,Mesh,Object3D,PerspectiveCamera,Raycaster,Scene,Texture,Vector2,Vector3,WebGLRenderer} from 'three'
import {OrbitControls} from 'three/addons/controls/OrbitControls.js'
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js'
import type {Locator} from './api'

const props=defineProps<{data:ArrayBuffer;target?:Locator;rendition?:string}>()
const emit=defineEmits<{pick:[l:Locator];clear:[]}>()
const area=ref<HTMLDivElement>(),error=ref(''),ready=ref(false),active=ref('')
const options=ref<{key:string;name:string}[]>([])
const scene=new Scene(),camera=new PerspectiveCamera(42,1),nodes=new Map<string,Object3D>()
const center=new Vector3()
let controls:OrbitControls|undefined,renderer:WebGLRenderer|undefined,resize:ResizeObserver|undefined
let helper:BoxHelper|undefined,disposed=false,radius=1
function validate(data:ArrayBuffer){
  const view=new DataView(data)
  const u=(n:number)=>view.getUint32(n,true)
  const check=(ok:boolean)=>{if(!ok)throw Error('请提供无外链、无扩展的自包含 GLB 2.0 文件')}
  check(data.byteLength>=28&&u(0)===0x46546c67&&u(4)===2&&u(8)===data.byteLength&&u(16)===0x4e4f534a)
  const bin=20+u(12)
  check(bin+8<=data.byteLength&&u(bin+4)===0x004e4942&&bin+8+u(bin)===data.byteLength)
  const meta=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(data.slice(20,bin)),(key,value)=>{
    check(key!=='uri'&&key!=='extensions')
    return value
  })
  check(meta.asset.version==='2.0'&&!meta.extensionsUsed?.length&&!meta.extensionsRequired?.length)
  check(meta.buffers.length===1&&meta.buffers[0].byteLength<=u(bin)&&meta.nodes.length<=10000)
  for(const a of meta.accessors??[])check(Number.isInteger(a.count)&&a.count>0&&a.count<=2000000)
  for(const i of meta.images??[])check(Number.isInteger(i.bufferView)&&['image/png','image/jpeg'].includes(i.mimeType))
}
function draw(){if(!disposed)renderer?.render(scene,camera)}
function clear(){
  if(helper){scene.remove(helper);helper.dispose();helper=undefined}
  active.value=''
  draw()
}
function choose(key:string,pose?:number[]){
  const node=nodes.get(key)
  clear()
  if(!node||!controls){error.value='无法定位原节点';emit('clear');return}
  if(pose){
    const matrix=new Matrix4().fromArray(pose)
    if(pose.length!==16||!pose.every(Number.isFinite)||Math.abs(matrix.determinant()-1)>1e-4){
      error.value='无法还原原视角';emit('clear');return
    }
    matrix.decompose(camera.position,camera.quaternion,camera.scale)
    controls.target.copy(camera.getWorldDirection(new Vector3())).multiplyScalar(Math.max(camera.position.distanceTo(center),radius*.01)).add(camera.position)
    controls.update()
  }
  error.value=''
  helper=new BoxHelper(node,0xf58020)
  scene.add(helper);active.value=key
  camera.updateMatrixWorld()
  emit('pick',{type:'model',node:key,camera:pose??camera.matrixWorld.toArray(),...(props.rendition?{rendition:props.rendition}:{})})
  draw()
}
function locate(l?:Locator){
  if(!ready.value||l?.type!=='model')return
  if(l.rendition!==props.rendition){
    clear();error.value='派生模型版本不同，请重新定位';emit('clear');return
  }
  choose(l.node||'',l.camera)
}
watch(()=>props.target,locate)
let start:Vector2|undefined
function pick(e:PointerEvent){
  if(!ready.value||!start||!area.value||start.distanceTo(new Vector2(e.clientX,e.clientY))>4)return
  const r=area.value.getBoundingClientRect()
  const ray=new Raycaster()
  ray.setFromCamera(new Vector2((e.clientX-r.left)/r.width*2-1,1-(e.clientY-r.top)/r.height*2),camera)
  const hit=ray.intersectObjects([...nodes.values()],true)[0]
  if(!hit)return
  for(let n:Object3D|null=hit.object;n;n=n.parent){
    for(const [key,node] of nodes)if(n===node){choose(key);return}
  }
}
function release(root:Object3D){
  root.traverse(obj=>{
    if(!(obj instanceof Mesh))return
    obj.geometry.dispose()
    for(const mat of [obj.material].flat()){
      for(const value of Object.values(mat))if(value instanceof Texture){value.image?.close?.();value.dispose()}
      mat.dispose()
    }
  })
}
onMounted(async()=>{
  try{
    validate(props.data)
    const manager=new LoadingManager()
    manager.setURLModifier(url=>{if(!url.startsWith('blob:'))throw Error('禁止模型外部资源');return url})
    const model=await new GLTFLoader(manager).parseAsync(props.data,'')
    if(disposed){release(model.scene);return}
    scene.add(model.scene)
    const visible=new Set<Object3D>()
    model.scene.traverse(obj=>{
      if(obj instanceof Mesh)for(let n:Object3D|null=obj;n&&!visible.has(n);n=n.parent)visible.add(n)
    })
    model.scene.traverse(obj=>{
      const id=model.parser.associations.get(obj)?.nodes
      if(id===undefined||!visible.has(obj))return
      const key='node-'+id
      nodes.set(key,obj)
      options.value.push({key,name:obj.name?obj.name+' · '+key:key})
    })
    const bounds=new Box3().setFromObject(model.scene)
    bounds.getCenter(center)
    radius=bounds.getSize(new Vector3()).length()/2
    if(!nodes.size||!Number.isFinite(radius)||radius<=0)throw Error('模型没有可定位的几何节点')
    const el=area.value!
    renderer=new WebGLRenderer({antialias:true})
    renderer.setClearColor(0xe7edf2)
    el.appendChild(renderer.domElement)
    const light=new DirectionalLight(0xffffff,2)
    light.position.set(3,4,5)
    scene.add(light,new AmbientLight(0xffffff,1.6))
    camera.near=radius/1000;camera.far=radius*1000
    camera.position.copy(center);camera.position.z+=radius*3
    controls=new OrbitControls(camera,renderer.domElement)
    controls.target.copy(center);controls.update();controls.saveState()
    controls.addEventListener('change',draw)
    function fit(){
      if(!renderer||!el.clientWidth||!el.clientHeight)return
      renderer.setSize(el.clientWidth,el.clientHeight)
      camera.aspect=el.clientWidth/el.clientHeight;camera.updateProjectionMatrix();draw()
    }
    resize=new ResizeObserver(fit);resize.observe(el);fit()
    ready.value=true;locate(props.target)
  }catch(e){error.value='无法精确预览。'+(e as Error).message}
})
onBeforeUnmount(()=>{
  disposed=true;resize?.disconnect();controls?.dispose();clear();release(scene);renderer?.dispose()
})
defineExpose({clear})
</script>
<template>
  <div class="tools" v-if="ready">
    <small v-if="rendition">派生模型 · 仅几何</small>
    <small>拖动旋转，滚轮缩放，点选部件</small>
    <select aria-label="模型节点" :value="active" @change="choose(($event.target as HTMLSelectElement).value)">
      <option disabled value="">选择节点</option>
      <option v-for="o in options" :key="o.key" :value="o.key">{{o.name}}</option>
    </select>
    <button @click="controls?.reset()">复位视角</button>
    <button v-if="active" @click="choose(active)">采用当前视角</button>
  </div>
  <p v-if="error" class="error">{{error}}</p>
  <div ref="area" class="model-area" @pointerdown="start=new Vector2($event.clientX,$event.clientY)" @pointerup="pick"></div>
</template>
<style scoped>
.model-area{flex:1;min-height:180px;position:relative;overflow:hidden}
.model-area :deep(canvas){position:absolute;inset:0}
select{max-width:180px}
</style>
