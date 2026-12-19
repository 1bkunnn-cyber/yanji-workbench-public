"""Exercise the actual distribution layout with a new, temporary database."""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

src = Path(__file__).resolve().parents[2] / 'src'
files = json.loads((src/'desktop/files.json').read_text())
assert set(files.values()) == {p.relative_to(src).as_posix() for folder in ('frontend','backend','assets')
                             for p in (src/folder).iterdir() if p.is_file()}
with tempfile.TemporaryDirectory() as tmp:
    base = Path(tmp)
    app = base/'app'
    app.mkdir()
    for name, rel in files.items():
        target = app/name
        shutil.copyfile(src/rel, target)
        if target.suffix == '.js':
            subprocess.run(['node','--check',str(target)],check=True)
    os.environ['YANJI_DATA'] = str(base/'workspace')
    sys.path.insert(0,str(app))
    import service, migrate, sessions
    assert service.alive()['id']=='yanji-07-public'
    assert b'__LOCAL_KEY14__' not in service.index().body
    assert sessions.current()=={'revision':0,'db':None}
    state={'projects':[{'name':'test'}]}
    sessions.commit(json.dumps(dict(revision=0,db=state)).encode())
    migrate.migrate(app,app,base/'workspace',base/'copy',True)
    sessions.init(base/'copy')
    assert sessions.current()==dict(revision=1,db=state)
    try:
        migrate.migrate(app,app,base/'copy',base/'workspace',True)
    except ValueError:
        pass
    else:
        raise AssertionError('Nonempty destination accepted')
print('PASS: distribution layout, JS, server, database and migration')