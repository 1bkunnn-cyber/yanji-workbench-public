"""Local, ephemeral referential check for a delivery, before writing optional receipt."""
import sqlite3, json, hashlib
from pydantic import BaseModel, Field, ConfigDict
from contextlib import closing

class Region(BaseModel):
    坐标:list[tuple[float,float]]=Field(min_length=1)
    类型:str
class Asset(BaseModel):
    资料ID:str=Field(min_length=1)
    sha256:str|None=None
class Entry(BaseModel):
    记录ID:str=Field(min_length=1)
    对象标识:str
    主资料:str|None
    选区:list[Region]
    判断状态:str
    主资料指纹:str|None=None
    记录关系:list[dict]=[]
    补充资料ID:list[str]=[]
    补充依据:list[dict]=[]
    方案版本:str=''
class Graph(BaseModel):
    assets:list[Asset]
    entries:list[Entry]
    objects:list[str]
    files:list[str]
    project:str
def verify(t,payload):
    g=Graph.model_validate(payload)
    rows={s.记录ID:s for s in t.rows}
    if len(g.entries)!=len(rows) or {r.记录ID for r in g.entries}!=set(rows):
        raise ValueError('意见与定位清单不一致')
    hashes={a.资料ID:a.sha256 for a in g.assets}
    with closing(sqlite3.connect(':memory:')) as db:
        db.executescript("""
          PRAGMA foreign_keys=ON;
          CREATE TABLE objects(p TEXT,o TEXT,PRIMARY KEY(p,o));
          CREATE TABLE assets(a TEXT PRIMARY KEY);
          CREATE TABLE entries(id TEXT PRIMARY KEY,p TEXT,o TEXT,a TEXT REFERENCES assets(a),v TEXT,
            FOREIGN KEY(p,o) REFERENCES objects(p,o));
          CREATE TABLE links(src TEXT REFERENCES entries(id),dst TEXT REFERENCES entries(id));
        """)
        try:
            db.executemany('INSERT INTO objects VALUES(?,?)',[(g.project,x) for x in set(g.objects)])
            db.executemany('INSERT INTO assets VALUES(?)',[(a.资料ID,) for a in g.assets])
            for r,raw in zip(g.entries,payload['entries']):
                row=rows[r.记录ID]
                if row.对象标识!=r.对象标识 or row.工程师原话!=((raw.get('专业讲解') or {}).get('文字') or ''):
                    raise ValueError('原话或对象不一致')
                if r.主资料 and hashes.get(r.主资料)!=r.主资料指纹:raise ValueError('主资料指纹不符')
                db.execute('INSERT INTO entries VALUES(?,?,?,?,?)',(r.记录ID,g.project,r.对象标识 or None,r.主资料,r.方案版本))
                for a in r.补充资料ID+[x.get('资料ID') for x in r.补充依据]:
                    if a and a not in hashes:raise ValueError('补充依据缺失')
                for z in r.选区:
                    if any(not 0<=v<=1 for pt in z.坐标 for v in pt):raise ValueError('定位超出页面')
                for x in raw.get('定位预览',[]):
                    if x.get('位置') and x['位置'] not in g.files:raise ValueError('缺少定位预览')
            for r in g.entries:
                for x in r.记录关系:
                    if x.get('已随包交付'):db.execute('INSERT INTO links VALUES(?,?)',(r.记录ID,x.get('目标ID')))
        except sqlite3.IntegrityError as err:
            raise ValueError('对象、资料或关联记录不存在，或标识冲突') from err
        groups=db.execute('SELECT o,v,count(*) FROM entries WHERE o IS NOT NULL GROUP BY o,v').fetchall()
        return dict(groups=groups,assets=len(hashes),links=db.execute('SELECT count(*) FROM links').fetchone()[0],
                    digest=hashlib.sha256(json.dumps(payload,sort_keys=True,ensure_ascii=False).encode()).hexdigest())
