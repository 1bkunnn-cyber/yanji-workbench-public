"""Local, version-pinned proof reader and opt-in source store."""
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from pathlib import Path
import hashlib, re, tempfile

def routes(data):
    router=APIRouter()

    def location(key):
        if not re.fullmatch('[0-9a-f]{64}',key):
            raise HTTPException(400,'无效指纹')
        return data/'originals'/key[:2]/key

    @router.post('/api/archive/{key}')
    async def archive(key:str,request:Request):
        target=location(key)
        if not 0<int(request.headers.get('content-length',0))<=128*1024**2:
            raise HTTPException(413,'单件归档上限 128 MiB')
        target.parent.mkdir(parents=True,exist_ok=True)
        h=hashlib.sha256()
        tmp=None
        try:
            with tempfile.NamedTemporaryFile(dir=target.parent,delete=False) as out:
                tmp=Path(out.name)
                async for chunk in request.stream():
                    if out.tell()+len(chunk)>128*1024**2:
                        raise HTTPException(413,'原件过大')
                    out.write(chunk)
                    h.update(chunk)
            if key!=h.hexdigest():
                raise HTTPException(409,'内容与指纹不一致')
            tmp.replace(target)
        finally:
            if tmp:tmp.unlink(missing_ok=True)
        return dict(sha256=key)

    @router.get('/api/archive/{key}')
    def restore(key:str):
        path=location(key)
        if not path.is_file():raise HTTPException(404,'未找到存档')
        content=path.read_bytes()
        if hashlib.sha256(content).hexdigest()!=key:raise HTTPException(409,'存档校验失败')
        return Response(content,media_type='application/octet-stream',headers={'Content-Disposition':'attachment'})
    return router
