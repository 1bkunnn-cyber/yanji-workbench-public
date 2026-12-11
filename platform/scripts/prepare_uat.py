"""Prepare a clean, private, isolated UAT workspace; never changes the source case."""
from __future__ import annotations
import argparse
import hashlib
import io
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app import create_app

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--source',type=Path,required=True);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    source,output=args.source.resolve(),args.output.resolve()
    assert not output.exists() and source not in output.parents
    output.mkdir(parents=True)
    app=create_app({'TESTING':True,'DATA_DIR':str(output/'data'),'SYNC_PROCESSING':True,'ENABLE_SUPPLY_V04':True,'ENABLE_OCR':True,'ENABLE_OFFICE_CONVERT':True})
    client=app.test_client();client.environ_base['HTTP_X_WORKSPACE_TOKEN']=client.get('/api/state').get_json()['csrf_token']
    def post(url,**kwargs):
        r=client.post(url,**kwargs);assert r.status_code<300,(url,r.status_code,r.get_json());return r.get_json()
    manifest={'purpose':'user-acceptance','source':str(source),'files':[],'excluded_temporary_files':[]}
    try:
        pid=post('/api/packages',json={'name':'UAT-真实六门冰箱案例','brand':'海尔','category':'冰箱','source':'指定资料目录，只读原件导入；待用户实际验收'})['package']['id'];manifest['real_package_id']=pid
        for p in sorted(source.rglob('*')):
            if not p.is_file():continue
            relative=p.relative_to(source).as_posix()
            if p.suffix.lower()=='.tmp' or p.name.startswith('~$'):
                manifest['excluded_temporary_files'].append(relative);continue
            digest=hashlib.sha256(p.read_bytes()).hexdigest()
            with p.open('rb') as stream:
                asset=post(f'/api/packages/{pid}/files',data={'files':(stream,p.name),'paths':json.dumps([relative])},content_type='multipart/form-data')['assets'][0]
            assert asset['sha256']==digest and hashlib.sha256(p.read_bytes()).hexdigest()==digest
            manifest['files'].append({'path':relative,'asset_id':asset['id'],'sha256':digest})
            print(len(manifest['files']),p.name,flush=True)
        fixture=post('/api/packages',json={'name':'UAT-构造交互样本（非业务资料）','category':'通用','source':'人工构造，仅验收表格/审核/三维交互，不可作为工程结论'})['package']['id'];manifest['fixture_package_id']=fixture
        fixtures=output/'构造样本';fixtures.mkdir()
        import openpyxl
        wb=openpyxl.Workbook();ws=wb.active;ws.title='参数表';ws.append(['构造UAT样本，不是实际CMF台账']);ws.append(['部件','材料','工艺','参数','值','单位','条件']);ws.append(['Z测试件','ABS','注塑','间隙',0,'mm','20℃']);ws.append(['A测试件','不锈钢','拉丝','计算值','=1+1','mm','40℃']);ws=wb.create_sheet('其他表');ws.append(['部件','材料']);ws.append(['另一个测试件','ABS']);wb.save(fixtures/'构造-多表参数.xlsx');wb.close()
        (fixtures/'构造-候选.csv').write_text('部件,材料,工艺\nA构造件,ABS,注塑\nB构造件,ABS,注塑\nC构造件,ABS,注塑\nD构造件,ABS,注塑\n',encoding='utf-8-sig')
        (fixtures/'构造-三维.stl').write_text('solid sample\nfacet normal 0 0 1\nouter loop\nvertex 0 0 0\nvertex 10 0 0\nvertex 0 10 0\nendloop\nendfacet\nendsolid sample',encoding='ascii')
        for p in fixtures.iterdir():
            with p.open('rb') as stream:post(f'/api/packages/{fixture}/files',data={'files':(stream,p.name),'paths':json.dumps([p.name])},content_type='multipart/form-data')
        for package in [pid,fixture]:
            for table in ['objects','records','evidence','candidates']:
                assert not client.get(f'/api/v04/packages/{package}/{table}').get_json()[table]
        manifest['ready']=True
        (output/'uat-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
        (output/'data'/'uat-isolated.json').write_text(json.dumps({'purpose':'user-acceptance','real_package_id':pid}),encoding='utf-8')
        print('UAT READY',len(manifest['files']),pid,fixture,flush=True)
    finally:app.extensions['processor'].shutdown(wait=True)
if __name__=='__main__':main()
