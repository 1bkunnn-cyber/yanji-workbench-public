/* In-memory regression checks for edits during save and annotation undo. */
const vm=require('node:vm'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const app=fs.readFileSync(path.join(__dirname,'../static/app.js'),'utf8').split("document.addEventListener('click'")[0];
async function saveScenario(switchFile){
  const context=vm.createContext({structuredClone,console,document:{querySelector:()=>null},setTimeout,clearTimeout});
  vm.runInContext(app,context);
  vm.runInContext(`var release; api=()=>new Promise(resolve=>release=resolve); loadState=async()=>{}; renderFileList=()=>{}; toast=()=>{};
    S.detail={asset:{id:'A'},annotation:{revision:0}}; S.fields={intent:'first'};S.regions=[];S.checked=false;S.dirty=true;S.assets=[{id:'A'},{id:'B',revision:7}];var pendingSave=save();`,context);
  if(switchFile)vm.runInContext("S.detail={asset:{id:'B'},annotation:{revision:7}};S.fields={intent:'B content'};S.dirty=false;",context);
  else vm.runInContext("S.fields.intent='new edit';markDirty();",context);
  vm.runInContext("release({annotation:{revision:1,fields:{intent:'first'},checked:false}});",context);
  await vm.runInContext('pendingSave',context);
  if(switchFile){assert.equal(vm.runInContext('S.detail.annotation.revision',context),7);assert.equal(vm.runInContext('S.assets[1].revision',context),7);}
  else {assert.equal(vm.runInContext('S.dirty',context),true);assert.equal(vm.runInContext('S.fields.intent',context),'new edit');}
  assert.equal(vm.runInContext('S.lastFields.intent',context),'first');
}
(async()=>{
  await saveScenario(false);await saveScenario(true);
  const context=vm.createContext({window:{},structuredClone,crypto:require('node:crypto').webcrypto});vm.runInContext(fs.readFileSync(path.join(__dirname,'../static/canvas.js'),'utf8'),context);
  const canvas=vm.runInContext('Object.create(window.AnnotationCanvas.prototype)',context);
  Object.assign(canvas,{regions:[{id:'r1'},{id:'r2'}],history:[],future:[],render(){},notify(){}});
  canvas.removeRegion('r1');assert.deepEqual(canvas.regions.map(r=>r.id),['r2']);canvas.undo();assert.deepEqual(canvas.regions.map(r=>r.id),['r1','r2']);
  Object.assign(canvas,{regions:[{id:'r1',type:'ellipse',x:.85,y:.85,width:.15,height:.15,tags:['把手'],fields:{material:'铝'}}],selected:'r1',history:[],future:[],onSelect(){}});
  canvas.patchRegion('r1',{tags:['精致'],fields:{material:'玻璃'}});canvas.undo();assert.equal(canvas.regions[0].fields.material,'铝');
  canvas.selected='r1';canvas.duplicateSelected();assert.equal(canvas.regions.length,2);assert.notEqual(canvas.regions[0].id,canvas.regions[1].id);assert(canvas.regions[1].x+canvas.regions[1].width<=1.000001);
  canvas.regions[1].tags.push('独立标签');assert.equal(canvas.regions[0].tags.length,1);
  canvas.toggleVisibility('r1');assert.equal(canvas.regions[0].hidden,true);canvas.undo();assert(!canvas.regions[0].hidden);
  canvas.regions=[{id:'last'}];canvas.selected='last';canvas.history=[];canvas.future=[];canvas.removeSelected();canvas.undo();canvas.selected='last';canvas.redo();assert.equal(canvas.selected,null);
  canvas.regions=[{id:'poly',type:'polygon',points:[.1,.1,.5,.1,.5,.5]}];canvas.history=[];canvas.future=[];
  canvas.insertPolygonVertex('poly',0,.3,.05);assert.equal(canvas.regions[0].points.length,8);
  canvas.movePolygonVertex('poly',1,.32,.06);assert.equal(canvas.regions[0].points[2],.32);
  canvas.removePolygonVertex('poly',1);assert.equal(canvas.regions[0].points.length,6);
  canvas.undo();assert.equal(canvas.regions[0].points.length,8);
  canvas.labelMode='compact';
  assert.equal(canvas.cycleLabelMode(),'full');
  assert.equal(canvas.cycleLabelMode(),'hidden');
  assert.equal(canvas.cycleLabelMode(),'compact');
  console.log('PASS: pending edits, cross-file save response, submitted snapshot, labelMode, region-delete & polygon-vertex undo');
})().catch(err=>{console.error(err);process.exitCode=1;});
