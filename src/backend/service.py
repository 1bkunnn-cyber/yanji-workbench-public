"""v0.7 local integration service. Explicitly bound to loopback."""
import sys,os,subprocess,threading,sqlite3,hashlib,json,io,zipfile,base64,tempfile,time,webbrowser
from pathlib import Path
from contextlib import closing
from urllib.request import urlopen
import uvicorn
from fastapi import FastAPI,Request
from fastapi.responses import Response,JSONResponse,FileResponse
from pydantic import BaseModel,Field,ValidationError
import local
home=Path(__file__).resolve().parent
import checks
runtime=home
port=int(os.getenv('YANJI_PORT','50724'))
data=Path(os.getenv('YANJI_DATA',home/'data'))
data.mkdir(exist_ok=True,parents=True)
import sessions
sessions.init(data)
addr=f"127.0.0.1:{port}"
site="http://"+addr
app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
app_assets={**local.assets,'/konva.js':'konva/konva.min.js'}
office=runtime/'engines/Office/program/soffice.exe'
blender=runtime/'engines/blender-5.2.0-windows-x64/blender.exe'
hidden=getattr(subprocess,'CREATE_NO_WINDOW',0)
office_lock=threading.Lock()
structure_lock=threading.Lock()
model_lock=threading.Lock()
class Statement(BaseModel):
    对象标识:str=""
    model_config={"extra":"allow"}
    记录ID:str=Field(min_length=1)
    工程师原话:str
    项目编号:str
    任务号:str
class Check(BaseModel):
    graph:dict|None=None
    batch:str=Field(min_length=1,max_length=100)
    rows:list[Statement]=Field(min_length=1)
    archive:bool=False
def validate(b):
    t=Check.model_validate_json(b)
    if len({s.记录ID for s in t.rows})!=len(t.rows):raise ValueError('重复记录 ID')
    digest=hashlib.sha256(json.dumps([s.model_dump() for s in t.rows],ensure_ascii=False).encode()).hexdigest()
    graph=checks.verify(t,t.graph) if t.graph else None
    if graph:digest=graph['digest']
    if t.archive:
        with closing(sqlite3.connect(data/'receipts.sqlite')) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS receipts(batch TEXT PRIMARY KEY, count INTEGER, digest TEXT, stamp TEXT DEFAULT CURRENT_TIMESTAMP)")
            db.execute("INSERT OR IGNORE INTO receipts(batch,count,digest) VALUES(?,?,?)",(t.batch,len(t.rows),digest))
            if db.execute('SELECT count,digest FROM receipts WHERE batch=?',(t.batch,)).fetchone() != (len(t.rows),digest):
                raise ValueError('该批次已有不同的交付内容。原回执已保留，请使用新批次。')
    return dict(graph=graph,count=len(t.rows),digest=digest,schema=Statement.model_json_schema(),archive=t.archive)
def office_pdf(b,ext):
    # Long user-profile paths can leave extension caches on Windows.
    with tempfile.TemporaryDirectory(prefix="yj",ignore_cleanup_errors=True) as tmp:
        folder=Path(tmp);src=folder/('project.'+ext);src.write_bytes(b)
        profile=folder/'userdir'
        (profile/'user').mkdir(parents=True)
        (profile/'user/registrymodifications.xcu').write_text('<oor:items xmlns:oor="http://openoffice.org/2001/registry"><item oor:path="/org.openoffice.Office.Common/Security/Scripting"><prop oor:name="MacroSecurityLevel" oor:op="fuse"><value>3</value></prop></item></oor:items>',encoding='utf8')
        subprocess.run([str(office),'-env:UserInstallation='+profile.as_uri(),'--headless','--norestore','--nodefault','--nofirststartwizard','--convert-to','pdf','--outdir',tmp,str(src)],capture_output=True,timeout=90,creationflags=hidden,check=True)
        data=(folder/'project.pdf').read_bytes()
        if len(data)>80*1024*1024 or not data.startswith(b'%PDF'):raise ValueError()
        return dict(pdf=local.b64(data),engine='LibreOffice · PDF 转换 · 请核对原件')
def blend(b):
    if not b.startswith((b'BLENDER',b'\x28\xb5\x2f\xfd',b'\x1f\x8b')):raise ValueError('不支持的 BLEND 文件头')
    with tempfile.TemporaryDirectory(dir=home,ignore_cleanup_errors=True) as tmp:
        folder=Path(tmp);src=folder/'source.blend';src.write_bytes(b)
        env=dict(os.environ,BLENDER_USER_CONFIG=tmp,BLENDER_USER_SCRIPTS=tmp)
        subprocess.run([str(blender),'--background','--factory-startup','--disable-autoexec','--offline-mode',str(src),'--python-exit-code','7','--python',str(home/'blend_worker.py'),'--',tmp],env=env,capture_output=True,timeout=175,creationflags=hidden,check=True)
        meta=json.loads((folder/'meta.json').read_bytes())
        data=(folder/'preview.glb').read_bytes()
        if len(data)>64000000:raise ValueError('预览超出 64 MB，请另配轻量模型')
        return dict(meta=meta,glb=local.b64(data))
def parse(kind,b):
    if kind=='check':return validate(b)
    if kind=='receipts':
        path=data/'receipts.sqlite'
        if not path.is_file():return dict(items=[])
        with closing(sqlite3.connect(path)) as db:return dict(items=db.execute('SELECT * FROM receipts ORDER BY rowid DESC LIMIT 30').fetchall())
    if kind=='blend':
        if not blender.is_file():raise ValueError('请导入 STL / STEP。当前未配置 Blender。')
        return blend(b)
    if kind=='structure':raise ValueError('未配置结构解析，请使用快速识别或手动选区')
    if kind in ('doc','ppt','docx','pptx'):
        if kind.endswith('x'):
            with zipfile.ZipFile(io.BytesIO(b)) as z:
                if sum(m.file_size for m in z.infolist())>130000000:raise ValueError('文档解压体积过大')
        try:return office_pdf(b,kind)
        except Exception:
            if kind in ('doc','ppt'):raise ValueError('LibreOffice 无法转换，请提供同版 PDF')
    return local.run(kind,b)
@app.middleware('http')
async def boundary(request,call_next):
    if request.headers.get('host')!=addr:return Response(status_code=403)
    if request.method=='PUT' and request.headers.get('origin')!=site:return Response(status_code=403)
    if request.method=='POST' and (request.headers.get('origin')!=site or request.headers.get('x-yanji')!=local.KEY):return Response(status_code=403)
    res=await call_next(request)
    res.headers.update({'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY'})
    return res
app.include_router(sessions.router)
import evidence04
app.include_router(evidence04.routes(data))
@app.post('/api/verify06')
async def run_verify06(request: Request):
    import asyncio,verify06
    if not 0<int(request.headers.get('content-length',0))<=32*1024**2:
        return JSONResponse({'detail':'单页请控制在 32 MiB 内。'},status_code=413)
    try:
        return await asyncio.to_thread(verify06.verify,await request.body())
    except ValueError as exc:
        return JSONResponse({'detail':str(exc)},status_code=422)
    except Exception:
        return JSONResponse({'detail':'核验引擎不可用，请检查本机依赖。'},status_code=503)
@app.get('/')
def index():
    page=(home/'index.html').read_bytes().replace(b'__LOCAL_KEY14__',local.KEY.encode(),1)
    page=page.replace(b'</head>',b'<link rel="icon" href="/yanji.ico"></head>',1)
    page=page.replace(b'</head>',b'<link rel="stylesheet" href="evidence04.css"><link rel="stylesheet" href="verify06.css"></head>',1)
    page=page.replace(b'<script>startSession22()',b'<script src="./evidence04.js"></script><script src="./verify06.js"></script><script>startSession22()',1)
    return Response(page,media_type='text/html')
@app.get('/alive')
def alive():return dict(id='yanji-07-public',integration=True,storage=hashlib.sha256(str(data.resolve()).lower().encode("utf8")).hexdigest())
@app.post('/api/settings')
def desktop_settings():
    exe=home/'研集 v0.7.exe'
    if not exe.is_file():return Response(status_code=404)
    subprocess.Popen([str(exe),'--settings'],cwd=home)
    return dict(opened=True)
@app.get('/{name}')
def asset(name:str):
    if name=='yanji.ico':return FileResponse(home/name,media_type='image/x-icon')
    if name=='intro06.mp4':return FileResponse(home/name,media_type='video/mp4')
    if name in ('verify06.js','verify06.css','evidence04.js','evidence04.css'):
        return Response((home/name).read_bytes(),media_type='text/css' if name.endswith('.css') else 'text/javascript')
    if name in {'home22.js','express22.js','compare22.js','discover22.js','persist.js','handoff.js','home22.css','express22.css','compare22.css','discover22.css','handoff.css'}:
        return Response((home/name).read_bytes(),media_type='text/css' if name.endswith('.css') else 'text/javascript')
    key='/'+name
    if key not in app_assets:return Response(status_code=404)
    return Response((runtime/'node_modules'/app_assets[key]).read_bytes(),media_type='application/wasm' if name.endswith('.wasm') else 'text/javascript')
@app.post('/{kind}')
async def process(kind:str,request:Request):
    import asyncio
    if kind not in {'ocr','structure','doc','docx','ppt','pptx','xlsx','tiff','blend','check','receipts'}:return Response(status_code=404)
    if not 0<int(request.headers.get('content-length','0'))<=67108864:return dict(error='单文件限 64 MiB')
    data=await request.body()
    def work():
        if kind in {'check','receipts'}:return parse(kind,data)
        worker_lock={'structure':structure_lock,'blend':model_lock,'doc':office_lock,'ppt':office_lock,'docx':office_lock,'pptx':office_lock}.get(kind,local.guard)
        with worker_lock:return parse(kind,data)
    try:return await asyncio.to_thread(work)
    except ValidationError:return dict(error='研究数据结构校验未通过，请检查标注字段')
    except ValueError as e:return dict(error=str(e)[:120])
    except Exception:return dict(error='转换失败，请核对文件或使用配套资料')
if __name__=='__main__':
    def opened():
        try:return json.load(urlopen(site+'/alive',timeout=2)).get('id')=='yanji-07-public'
        except Exception:return False
    if opened():
        if '--serve' not in sys.argv:webbrowser.open(site+'/')
        sys.exit()
    if '--serve' not in sys.argv:
        def launch():
            for _ in range(60):
                if opened():webbrowser.open(site+'/');return
                time.sleep(.25)
        threading.Thread(target=launch,daemon=True).start()
    uvicorn.run(app,host='127.0.0.1',port=port,log_config=None,access_log=False,proxy_headers=False)
