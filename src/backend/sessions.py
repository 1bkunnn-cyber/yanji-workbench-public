"""Transactional local workspace with version checks and bounded recovery history."""
import json
import sqlite3
import zlib
from contextlib import closing
from fastapi import APIRouter, Request, HTTPException
from fastapi.concurrency import run_in_threadpool

router = APIRouter()

def init(folder):
    global path
    path = folder / 'workspace.sqlite3'
    with closing(sqlite3.connect(path)) as db:
        db.execute('CREATE TABLE IF NOT EXISTS states(rev INTEGER PRIMARY KEY, stamp TEXT DEFAULT CURRENT_TIMESTAMP, body BLOB NOT NULL)')

@router.get('/api/session')
def current():
    with closing(sqlite3.connect(path)) as db:
        row = db.execute('SELECT rev,body FROM states ORDER BY rev DESC LIMIT 1').fetchone()
    if not row:
        return dict(revision=0, db=None)
    return dict(revision=row[0], db=json.loads(zlib.decompress(row[1])))

def commit(raw):
    try:
        data = json.loads(raw)
        rev, state = data['revision'], data['db']
        if type(rev) is not int or not isinstance(state['projects'],list) or not state['projects']:
            raise ValueError()
        body = zlib.compress(json.dumps(state,ensure_ascii=False,allow_nan=False).encode(),1)
    except (KeyError, TypeError, ValueError):
        raise HTTPException(400,'工作区格式错误')
    with closing(sqlite3.connect(path,timeout=15)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        if db.execute('SELECT coalesce(max(rev),0) FROM states').fetchone()[0] != rev:
            raise HTTPException(409,'已有其他窗口保存，请先备份本页修改')
        db.execute('INSERT INTO states(rev,body) VALUES(?,?)',(rev+1,body))
        db.execute('DELETE FROM states WHERE rev<=?',(rev-19,))
    return dict(revision=rev+1)

@router.put('/api/session')
async def save(request: Request):
    if request.headers.get('content-type','').split(';')[0]!='application/json':
        raise HTTPException(415)
    if int(request.headers.get('content-length',0)) > 128*1024**2:
        raise HTTPException(413)
    return await run_in_threadpool(commit,await request.body())
