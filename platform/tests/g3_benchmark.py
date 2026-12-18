"""N01 full synthetic benchmark. Run separately after building the UI, never in pytest."""
import ctypes
import hashlib
import json
import os
from pathlib import Path
import platform
import secrets
import subprocess
import sys
import tempfile
import time
from contextlib import closing

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "static/g2"
sys.path.insert(0, str(ROOT))

NODE = r"""
const {chromium}=require('playwright-core')
;(async()=>{
 const browser=await chromium.launch({channel:'msedge',headless:true})
 try{
  const page=await browser.newPage({viewport:{width:1440,height:900}})
  const url=process.env.LOCAL_URL
  page.setDefaultTimeout(30000)
  await page.route('**/*',r=>new URL(r.request().url()).origin===new URL(url).origin?r.continue():r.abort())
  await page.goto(url)
  await page.getByText('N01 synthetic',{exact:true}).click()
  const input=page.getByPlaceholder('这里做了什么？为什么这样处理？')
  await input.waitFor()
  await input.focus()
  if(!await input.isEditable())throw Error('not editable')
  const timing={cold:Date.now()-Number(process.env.START_MS),edge:browser.version()}
  console.log(JSON.stringify(timing))
  if(!process.env.HOT)return
  const tab=t=>page.getByRole('button',{name:t,exact:true}).first().click()
  await tab('回看')
  await page.locator('aside.right article > details > summary').nth(1).waitFor()
  const switched=await page.evaluate(async()=>{
   const entries=[...document.querySelectorAll('aside.right article')]
   const frame=()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))
   const samples=[]
   for(let i=0;i<102;i++){
    const target=entries[i%entries.length]
    const start=performance.now()
    if(i)entries[(i-1)%entries.length].querySelector('details').open=false
    target.querySelector('summary').click()
    const edit=[...target.querySelectorAll('button')].find(b=>b.textContent==='修改原话')
    if(!edit||edit.disabled||!edit.offsetWidth)throw Error('revision unavailable')
    edit.focus()
    await frame()
    if(document.activeElement!==edit)throw Error('focus lost')
    if(i>=2)samples.push(performance.now()-start)
   }
   return samples
  })
  console.log(JSON.stringify({switch_ms:switched}))
  await tab('说明')
  const samples=[]
  for(let i=0;i<101;i++){
   await input.fill('N01 新增 '+i)
   const sent=page.waitForRequest(r=>r.method()==='POST'&&r.url().endsWith('/records'),{timeout:360000})
   await input.press('Control+Enter')
   const req=await sent,resp=await req.response()
   if(!resp.ok()||!(await resp.json()).record_id)throw Error('commit failed')
   await resp.finished()
   const ms=req.timing().responseEnd
   if(ms<=0)throw Error('no network timing')
   await page.waitForFunction(()=>document.querySelector('aside.right textarea')?.value===''&&!document.querySelector('main.desk').inert)
   if(i)samples.push(ms)
   else console.log(JSON.stringify({warmup_record_ms:ms}))
  }
  console.log(JSON.stringify({submit_ms:samples}))
 } finally{await browser.close()}
})().catch(e=>{console.error(e.message.split('\n')[0]);process.exitCode=1})
"""


def seed(root):
    from g2_admin import demo
    from g2_commands import Service
    from g2_domain import add_file, new_project, save_record
    from g2_store import encode

    demo(root)
    service = Service(root / "enterprise")
    doc = new_project(dict(label="N01 synthetic", background="Synthetic", nature="synthetic",
                           instruction="N01"))
    for i in range(1000):
        length = (1 << 30) // 1000 + (i < (1 << 30) % 1000)
        raw = f"{i:04}".encode().ljust(length, b"x")
        digest = hashlib.sha256(raw).hexdigest()
        (service.objects / digest).write_bytes(raw)
        add_file(doc, f"sample-{i}.dat", digest)
    for i in range(10000):
        save_record(doc, dict(text=f"合成说明 {i}", kind="judgment"), service.user)
    with closing(service.connect()) as db, db:
        for table in ("projects", "revisions"):
            params = [doc["project_id"], 1]
            if table == "projects":
                params.append(doc["project"]["name"])
            params.append(encode(doc))
            db.execute(f"INSERT INTO {table} VALUES ({','.join('?' for _ in params)})", params)


def run(root, hot):
    from g2_api import create_app
    from g2_desktop import serve
    from g3_recovery import reconcile

    token = secrets.token_hex(32)
    app = create_app(root, token)
    reconcile(app.state.service)
    app.state.service.desktop_backup = True
    with serve(app) as origin:
        env = dict(os.environ, LOCAL_URL=origin + "/#token=" + token, HOT="yes" if hot else "")
        subprocess.run(["node", "-"], env=env, cwd=UI, input=NODE, encoding="utf8", check=True)


async def cancel_upload(folder):
    import asyncio
    from starlette.requests import Request
    from g2_stream import receive
    chunks = 0

    async def stream():
        nonlocal chunks
        chunks += 1
        if chunks == 1:
            block = b'--bench\r\nContent-Disposition: form-data; name="file"; filename="large.bin"\r\n\r\n'
        elif chunks <= 65:
            block = b"x" * (1 << 20)
        else:
            raise asyncio.CancelledError()
        return dict(type="http.request", body=block, more_body=True)

    request = Request(dict(type="http", headers=[(b"content-type", b"multipart/form-data; boundary=bench")]), stream)
    try:
        await receive(request, folder, 1 << 30)
    except asyncio.CancelledError:
        return chunks == 66 and not any(folder.iterdir())
    return False


def version():
    h = hashlib.sha256()
    for source in sorted([*ROOT.glob("g[234]_*.py"), *(UI / "dist").rglob("*")]):
        if source.is_file():
            h.update(source.read_bytes())
    return h.hexdigest()


def main():
    import asyncio
    dest = ROOT.parent / "验收产物/G3-performance"
    dest.mkdir(parents=True, exist_ok=True)
    report = dest / time.strftime("n01-%Y%m%d-%H%M%S.json")
    memory = ctypes.c_ulonglong()
    ctypes.windll.kernel32.GetPhysicallyInstalledSystemMemory(ctypes.byref(memory))
    results = dict(cpu=platform.processor(), threads=os.cpu_count(), ram_kib=memory.value,
                   system=platform.platform(), python=platform.python_version(), cold_ms=[], failures=0,
                   segments=10000, files=1000, bytes=1 << 30, build=version())
    with tempfile.TemporaryDirectory(dir=dest) as temp:
        root = Path(temp)
        seed(root)
        results["cancel_64MiB"] = asyncio.run(cancel_upload(root / "cancel"))
        for index in range(10):
            env = dict(os.environ, START_MS=str(time.time_ns() // 1000000))
            process = subprocess.run([sys.executable, "-B", __file__, str(root / "enterprise"), str(index)],
                                     capture_output=True, env=env, timeout=900)
            for line in process.stdout.splitlines():
                row = json.loads(line)
                if "cold" in row:
                    results["cold_ms"].append(row.pop("cold"))
                results.update(row)
            if process.returncode:
                results["failures"] += 1
                print(process.stderr.decode(errors="replace")[:500], flush=True)
            report.write_text(json.dumps(results, indent=2), encoding="utf8")
            print(index, results["cold_ms"], flush=True)
        results["unchanged"] = version() == results["build"]
        passed = results["failures"] == 0 and results["cancel_64MiB"] and results["unchanged"]
        for name, n, rank, target in (("cold_ms", 10, 10, 10000), ("switch_ms", 100, 95, 300),
                                      ("submit_ms", 100, 95, 1000)):
            samples = sorted(results.get(name, []))
            value = samples[rank-1] if len(samples) == n else None
            results[name + "_gate"] = value
            print(name, value, target)
            passed &= value is not None and value <= target
        results["timings_pass"] = passed
        report.write_text(json.dumps(results, indent=2), encoding="utf8")
        if not passed:
            raise SystemExit(1)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        run(Path(sys.argv[1]), sys.argv[2] == "9")
    else:
        main()
