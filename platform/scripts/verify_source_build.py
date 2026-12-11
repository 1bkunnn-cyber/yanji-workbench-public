"""Deterministic source build and smoke test. Does not create or publish an installer."""
from __future__ import annotations
import argparse
import ast
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    root=Path(__file__).resolve().parents[1];output=args.output.resolve()
    assert not output.exists() and root not in output.parents
    output.mkdir(parents=True)
    directories=['static','scripts','tests','migrations','config']
    files=[p for p in root.iterdir() if p.is_file() and (p.suffix=='.py' or p.name.startswith('requirements') and p.suffix=='.txt' or p.name in {'README.md','THIRD_PARTY.md'})]
    files += [p for name in directories for p in (root/name).rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.suffix not in {'.pyc','.pyo'}]
    files.append(root/'平台文档'/'Windows安装与使用.md')
    files=sorted(files,key=lambda p:p.relative_to(root).as_posix())
    hashes={p.relative_to(root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    for p in files:
        if p.suffix=='.py':ast.parse(p.read_text(encoding='utf-8-sig'),filename=str(p))
    for label in ['one','two']:
        with zipfile.ZipFile(output/f'source-{label}.zip','x',zipfile.ZIP_DEFLATED,compresslevel=9) as archive:
            for p in files:
                info=zipfile.ZipInfo(p.relative_to(root).as_posix(),date_time=(2026,12,11,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED
                archive.writestr(info,p.read_bytes())
    digest=hashlib.sha256((output/'source-one.zip').read_bytes()).hexdigest()
    assert digest==hashlib.sha256((output/'source-two.zip').read_bytes()).hexdigest()
    extracted=output/'extracted';extracted.mkdir()
    with zipfile.ZipFile(output/'source-one.zip') as archive:archive.extractall(extracted)
    for name,sha in hashes.items():assert hashlib.sha256((extracted/name).read_bytes()).hexdigest()==sha
    smoke='from app import create_app; a=create_app({"TESTING":True,"DATA_DIR":'+repr(str(output/'smoke-data'))+',"SYNC_PROCESSING":True,"ENABLE_SUPPLY_V04":True}); c=a.test_client(); assert c.get("/api/state").status_code==200; assert c.get("/static/supply/document_adapter.js").status_code==200; a.extensions["processor"].shutdown(wait=True); print("extracted source smoke passed")'
    subprocess.run([sys.executable,'-X','utf8','-B','-c',smoke],cwd=extracted,check=True)
    (output/'build-manifest.json').write_text(json.dumps({'sha256':digest,'files':hashes,'reproducible':True,'smoke_passed':True,'installer_built':False},ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'files':len(files),'sha256':digest,'reproducible':True,'smoke_passed':True}))
if __name__=='__main__':main()
