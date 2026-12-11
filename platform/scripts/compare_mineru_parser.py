"""Bounded OSS-06 backup experiment. Runs the local CPU pipeline, never the HTTP/VLM backend."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

def adapt(data):
    pages=[]
    for source in data.get('pdf_info', []):
        width,height=source['page_size'];number=source['page_idx']+1
        page={'page':number,'width':width,'height':height,'regions':[],'text':[],'tables':[],'source_blocks':source.get('para_blocks',[])}
        def visit(block):
            box=block.get('bbox')
            locator={'page':number}
            if box:
                x,y,right,bottom=box
                geometry={'x':x/width,'y':y/height,'width':(right-x)/width,'height':(bottom-y)/height}
                page['regions'].append(geometry);locator['geometry']=geometry
            for line in block.get('lines',[]):
                for span in line.get('spans',[]):
                    if span.get('type')=='text':page['text'].append({'quote':span.get('content',''),'locator':locator,'extraction_method':'mineru_ocr_or_native'})
                    if span.get('html'):page['tables'].append({'html':span['html'],'locator':locator})
            for child in block.get('blocks',[]):visit(child)
        for block in page['source_blocks']:visit(block)
        pages.append(page)
    return pages

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--executable',type=Path,required=True);parser.add_argument('--source',type=Path,required=True);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--seconds',type=int,default=240);parser.add_argument('--adapt-only',action='store_true');args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    source=args.source.resolve();before=hashlib.sha256(source.read_bytes()).hexdigest()
    if args.adapt_only:
        report=json.loads((args.output/'mineru-report.json').read_text(encoding='utf-8'));assert report['passed'] and report['sha256']==before
        pages=[page for p in (args.output/'parsed').rglob('*_middle.json') for page in adapt(json.loads(p.read_text(encoding='utf-8')))]
        (args.output/'mineru-adapted.json').write_text(json.dumps({'pages':pages},ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps({'adapted_pages':len(pages),'text_chars':sum(len(t['quote']) for p in pages for t in p['text']),'tables':sum(len(p['tables']) for p in pages)}));return 0
    env={**os.environ,'USE_TF':'0','USE_FLAX':'0','MODELSCOPE_CACHE':str(args.output/'models'),'HF_HUB_DISABLE_TELEMETRY':'1'}
    command=[str(args.executable),'-p',str(source),'-o',str(args.output/'parsed'),'-b','pipeline','-d','cpu','-f','false','-t','true','-l','ch','--source','modelscope']
    report={'parser':'mineru','version':'2.5.4','sha256':before,'passed':False,'command':command,'budget_seconds':args.seconds}
    start=time.perf_counter()
    with (args.output/'mineru-run.log').open('w',encoding='utf-8') as log:
        try:
            result=subprocess.run(command,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=args.seconds)
            report['exit_code']=result.returncode
            middle=list((args.output/'parsed').rglob('*_middle.json'))
            report['middle_files']=[str(p) for p in middle]
            pages=[]
            for p in middle:
                data=json.loads(p.read_text(encoding='utf-8'))
                pages.extend(adapt(data))
            report['passed']=result.returncode==0 and bool(pages)
            report['page_count']=len(pages)
            if pages:(args.output/'mineru-adapted.json').write_text(json.dumps({'pages':pages},ensure_ascii=False,indent=2),encoding='utf-8')
        except subprocess.TimeoutExpired:report['error']='Fixed experiment time budget exceeded (includes model preparation)'
        except Exception as error:report['error']=f'{type(error).__name__}: {error}'
    report['seconds']=round(time.perf_counter()-start,3)
    report['source_unchanged']=hashlib.sha256(source.read_bytes()).hexdigest()==before
    (args.output/'mineru-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False),flush=True)
    return 0 if report['passed'] else 1
if __name__=='__main__':raise SystemExit(main())
