"""Restore a marked technical-test workspace including resources; never edits its source."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import create_app
from supply_iaa import parse_delivery_zip

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--source',type=Path,required=True);parser.add_argument('--target',type=Path,required=True);parser.add_argument('--delivery',type=Path);args=parser.parse_args()
    source,target=args.source.resolve(),args.target.resolve()
    technical=(source/'verification-isolated.json').is_file()
    uat=source/'uat-isolated.json'
    assert technical or (uat.is_file() and json.loads(uat.read_text(encoding='utf-8-sig')).get('purpose')=='user-acceptance'), 'Only marked disposable verification workspaces are allowed'
    assert not target.exists() and source not in target.parents and target not in source.parents
    target.mkdir(parents=True)
    original=sqlite3.connect((source/'workspace.sqlite').as_uri()+'?mode=ro',uri=True)
    restored=sqlite3.connect(target/'workspace.sqlite');original.backup(restored)
    resources={}
    for name in ['originals','previews','exports']:
        if not (source/name).exists():continue
        shutil.copytree(source/name,target/name)
        for file in (source/name).rglob('*'):
            if not file.is_file():continue
            relative=file.relative_to(source)
            digest=hashlib.sha256(file.read_bytes()).hexdigest()
            assert hashlib.sha256((target/relative).read_bytes()).hexdigest()==digest
            resources[relative.as_posix()]=digest
    tables=[name for name, in original.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
    counts={}
    for table in tables:
        quoted='"'+table.replace('"','""')+'"'
        columns=[r[1] for r in original.execute('PRAGMA table_info('+quoted+')')]
        for column in columns:
            if column not in {'storage_path','preview_path','archive_path','zip_path','file_path'}:continue
            qc='"'+column+'"'
            for rowid,value in restored.execute('SELECT rowid,'+qc+' FROM '+quoted).fetchall():
                if isinstance(value,str) and value.startswith(str(source)):
                    restored.execute('UPDATE '+quoted+' SET '+qc+'=? WHERE rowid=?',(str(target)+value[len(str(source)):],rowid))
        expected=[tuple(str(target)+v[len(str(source)):] if columns[i] in {'storage_path','preview_path','archive_path','zip_path','file_path'} and isinstance(v,str) and v.startswith(str(source)) else v for i,v in enumerate(row)) for row in original.execute('SELECT * FROM '+quoted)]
        actual=restored.execute('SELECT * FROM '+quoted).fetchall()
        assert sorted(expected,key=repr)==sorted(actual,key=repr),table
        counts[table]=len(actual)
    restored.commit()
    assert restored.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
    assert not restored.execute('PRAGMA foreign_key_check').fetchall()
    original.close();restored.close()
    app=create_app({'TESTING':True,'DATA_DIR':str(target),'SYNC_PROCESSING':True,'ENABLE_SUPPLY_V04':True})
    try:
        client=app.test_client();store=app.extensions['store']
        with store.connection() as db:
            assets=db.execute('SELECT id,sha256 FROM assets').fetchall()
            pages=db.execute('SELECT id FROM pages').fetchall()
        for aid,sha in assets:
            response=client.get(f'/api/assets/{aid}/original');assert response.status_code==200
            assert hashlib.sha256(response.data).hexdigest()==sha
        for page, in pages:assert client.get(f'/api/pages/{page}/image').status_code==200
        delivery=args.delivery or source.parent/'delivery-subset.zip'
        consumer=parse_delivery_zip(delivery.read_bytes(),'real-case-consumer')
        assert consumer['records'] and consumer['evidence']
        report={'passed':True,'tables':counts,'resources':len(resources),'originals_downloaded':len(assets),'pages_readable':len(pages),'consumer_records':len(consumer['records']),'resource_hashes':resources}
        (target.parent/'recovery-full-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps({k:v for k,v in report.items() if k!='resource_hashes'},ensure_ascii=False),flush=True)
    finally:app.extensions['processor'].shutdown(wait=True)
if __name__=='__main__':main()
