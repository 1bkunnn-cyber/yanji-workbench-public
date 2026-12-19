"""Move a desktop workspace by copying into empty destinations only."""
import hashlib, shutil, sqlite3, sys, tempfile, os
from contextlib import closing
from pathlib import Path

def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').digest()

def distinct(x,y):
    if x==y or x in y.parents or y in x.parents:
        raise ValueError('目录不能相同或嵌套')

def migrate(root,target,src,dst,copy_data):
    root,target,src,dst=[Path(p).resolve() for p in (root,target,src,dst)]
    for directory in (root,target):
        for workspace in (src,dst):
            distinct(directory,workspace)
    if root!=target:
        distinct(root,target)
        if target.exists() and any(target.iterdir()):raise ValueError('程序目录需要为空')
    if src!=dst:
        distinct(src,dst)
        if copy_data and (not (src/'workspace.sqlite3').is_file() or dst.exists() and any(dst.iterdir())):
            raise ValueError('请确认原库存在且迁移目标为空')
    def copy(p,q):
        if p.is_symlink() or p.is_junction():raise ValueError('请使用普通文件')
        q.parent.mkdir(parents=True,exist_ok=True)
        with p.open('rb') as a,q.open('xb') as b:shutil.copyfileobj(a,b)
        if digest(p)!=digest(q):raise IOError('复制校验失败')
    if root!=target:
        target.mkdir(exist_ok=True,parents=True)
        for line in (root/'program.files').read_text('utf-8-sig').splitlines()+['program.files']:
            p=(root/line).resolve()
            if not p.is_relative_to(root) or not (target/line).resolve().is_relative_to(target):raise ValueError('程序清单无效')
            copy(p,target/line)
    dst.mkdir(exist_ok=True,parents=True)
    if src!=dst and copy_data:
        for name in ('workspace.sqlite3','receipts.sqlite'):
            path=src/name
            if not path.exists():continue
            with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as a,closing(sqlite3.connect(dst/name)) as b:
                a.backup(b)
                if b.execute('pragma integrity_check').fetchone()!=('ok',):raise IOError('数据库校验失败')
                if name=='workspace.sqlite3' and a.execute('select max(rev) from states').fetchone()!=b.execute('select max(rev) from states').fetchone():raise IOError('原项目发生变化')
        for p in (src/'originals').rglob('*'):
            if p.is_file() and p.resolve().is_relative_to(src):copy(p,dst/p.relative_to(src))
    with tempfile.NamedTemporaryFile(dir=dst):pass
    with tempfile.NamedTemporaryFile(dir=target,delete=False,mode='w',encoding='utf8') as f:
        f.write(str(dst))
    os.replace(f.name,target/'storage.txt')

if __name__=='__main__':
    migrate(Path(__file__).parent,*sys.argv[1:4],sys.argv[4]=='copy')
