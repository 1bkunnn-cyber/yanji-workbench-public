# -*- coding: utf-8 -*-
"""研集 v0.7 本地预览与识别。仅读取本机页面发来的字节，不接收文件路径。"""
import sys, os, time, json, zipfile, threading, base64, subprocess, secrets, webbrowser, io, re
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.request import urlopen
HOME=Path(__file__).resolve().parent
KEY=secrets.token_hex(24)
ready=time.monotonic()
guard=threading.BoundedSemaphore(2)
def b64(b):return base64.b64encode(b).decode()
def preview(b):
 from PIL import Image,ImageOps
 im=Image.open(io.BytesIO(b));pages=[]
 if getattr(im,'n_frames',1)>32:raise ValueError('TIFF 超过 32 页，请分批导入。')
 for i in range(getattr(im,'n_frames',1)):
  im.seek(i)
  if im.width*im.height>70000000:raise ValueError('图像过大，请先降低分辨率。')
  page=ImageOps.exif_transpose(im).convert('RGB');page.thumbnail((2800,2800))
  out=io.BytesIO();page.save(out,'PNG')
  pages.append('data:image/png;base64,'+b64(out.getvalue()))
 return dict(pages=pages,texts=['']*len(pages),engine='Pillow · TIFF 预览')
def excel(b):
 import openpyxl
 w=openpyxl.load_workbook(io.BytesIO(b),data_only=False,keep_links=False)
 values=openpyxl.load_workbook(io.BytesIO(b),data_only=True,keep_links=False)
 result=[]
 def val(x):return '' if x is None else str(x)
 count=0
 for sh in w.worksheets:
  if sh.sheet_state!='visible':continue
  count+=sh.max_row*sh.max_column
  if count>250000:raise ValueError('工作簿较大，已切换轻量阅读。')
  hidden=[r-1 for r,dim in sh.row_dimensions.items() if dim.hidden]
  hiddenCols=[i-1 for dim in sh.column_dimensions.values() if dim.hidden for i in range(dim.min,dim.max+1)]
  rows=[];meta={}
  for ri,row in enumerate(sh.iter_rows()):
   cells=[]
   for ci,c in enumerate(row):
    fx=val(c.value)[1:] if c.data_type=='f' else ''
    x=values[sh.title][c.coordinate].value if fx else c.value
    fmt=c.number_format or 'General'
    text=val(x);m={}
    if fx:m.update({'公式':fx,'无缓存':x is None})
    if fx and x is None:text='待重算'
    if isinstance(x,(float,int)) and not isinstance(x,bool):
     f=fmt.split(';')[0]
     if re.fullmatch(r'0+',f):text=str(round(x)).zfill(len(f))
     elif re.fullmatch(r'0(\.0+)?%?',f):
      places=len(f.rstrip('%').split('.')[1]) if '.' in f else 0
      text=('%.*f'%(min(places,20),x*(100 if f.endswith('%') else 1)))+('%' if f.endswith('%') else '')
    if fmt!='General' or fx:
     m.update({'原值':val(x),'格式':fmt})
     meta[f'{ri}:{ci}']=m
    cells.append(text)
   rows.append(cells)
  result.append(dict(name=sh.title,rows=rows,meta=meta,hidden=hidden,hiddenCols=hiddenCols))
 if not result:raise ValueError('没有可见工作表')
 return dict(sheets=result,engine='openpyxl · 可见工作表')
def office(b,kind):
 import office_canvas as pdf
 out=pdf.open()
 def text(page,line,x,y,size=11):
  line=str(line)
  if line:page.insert_text((x,y),line,fontname='china-s',fontsize=size,color=(.08,.16,.21))
 if kind=='docx':
  from docx import Document
  from docx.oxml.ns import qn
  from docx.table import Table
  from textwrap import wrap
  d=Document(io.BytesIO(b));page=None;y=0
  def new():
   nonlocal page,y
   if len(out)>=100:raise ValueError('重排超过 100 页，请使用同版 PDF')
   page=out.new_page(width=600,height=840);y=55
  new()
  def para(t):
   nonlocal y
   for l in wrap(t,45) or ['']:
    if y>800:new()
    text(page,l,40,y);y+=18
  for el in d.element.body.iterchildren():
   if el.tag==qn('w:p'):
    row=''
    if el.find('.//'+qn('w:pageBreakBefore')) is not None and y>55:new()
    for e in el.iter():
     if e.tag==qn('w:t'):row+=e.text or ''
     if e.tag==qn('w:br') and e.get(qn('w:type'))=='page':
      if row:para(row);row=''
      new()
     if e.tag==qn('a:blip'):
      if row:para(row);row=''
      rid=e.get(qn('r:embed'))
      if rid in d.part.related_parts:
       try:
        raw=d.part.related_parts[rid].blob;im=pdf.Pixmap(raw);h=min(300,490*im.height/im.width)
        if y+h>790:new()
        page.insert_image((40,y,540,y+h),stream=raw);y+=h+8
       except Exception:para('【图片请核对原文件】')
    if row:para(row)
    y+=5
   if el.tag==qn('w:tbl'):
    for r in Table(el,d).rows:
     n=max(1,len(r.cells));width=528/n
     ls=[wrap(c.text,max(2,int(width/9)-1)) or [''] for c in r.cells]
     for a in range(0,max(map(len,ls)),42):
      h=10+min(42,max(map(len,ls))-a)*13
      if y+h>805:new()
      for j,lines in enumerate(ls):
       x=36+j*width;page.draw_rect((x,y,x+width,y+h),color=(.65,.74,.78),width=.5)
       for i,l in enumerate(lines[a:a+42]):text(page,l,x+3,y+14+13*i,8)
      y+=h
    y+=8
  engine='python-docx · 结构重排'
 else:
  from pptx import Presentation
  p=Presentation(io.BytesIO(b));scale=960/p.slide_width
  if len(p.slides)>100:raise ValueError('请使用同版 PDF')
  for slide in p.slides:
   page=out.new_page(width=960,height=p.slide_height*scale)
   for sh in slide.shapes:
    try:
     x,y,w,h=[n*scale for n in (sh.left,sh.top,sh.width,sh.height)]
     if sh.shape_type==13:page.insert_image((x,y,x+w,y+h),stream=sh.image.blob)
     elif sh.has_table:
      tb=sh.table;rh=h/len(tb.rows);cw=w/len(tb.columns)
      for i,row in enumerate(tb.rows):
       for j,c in enumerate(row.cells):
        l=x+j*cw;t=y+i*rh;page.draw_rect((l,t,l+cw,t+rh),color=(.65,.74,.78))
        text(page,c.text,l+2,t+min(rh*.7,14),min(11,cw/max(1,len(c.text)+1)))
     elif sh.has_text_frame:
      for i,line in enumerate(sh.text.splitlines()):text(page,line,x,y+16*i+14,min(14,w/max(1,len(line))))
    except Exception:pass
  engine='python-pptx · 图文重排'
 if not len(out):raise ValueError('请关联同版 PDF')
 images=[];texts=[]
 for page in out:
  scale=min(2.8,2100/max(page.rect.width,page.rect.height))
  images.append('data:image/png;base64,'+b64(page.get_pixmap(matrix=pdf.Matrix(scale,scale),alpha=False).tobytes('png')))
  texts.append(page.get_text())
 return dict(pages=images,texts=texts,engine=engine+' · 核对原件')
sys.path.insert(0,str(HOME/'python_lib'))
engine15=None
def rapid15(b):
 global engine15
 from rapidocr_onnxruntime import RapidOCR
 from PIL import Image
 im=Image.open(io.BytesIO(b))
 w,h=im.size
 if w*h>24000000:raise ValueError()
 if engine15 is None:engine15=RapidOCR(intra_op_num_threads=3,inter_op_num_threads=1)
 items,_=engine15(b)
 lines=[]
 for box,t,score in items or []:
  xs,ys=zip(*box)
  lines.append([t,float(min(xs)/w),float(min(ys)/h),float(max(xs)/w),float(max(ys)/h),round(float(score),4)])
 return dict(lines=lines,engine='RapidOCR 1.4.4 / ONNX Runtime')
assets={'/fflate.js':'fflate/umd/index.js','/occt-import-js.js':'occt-import-js/dist/occt-import-js.js','/occt-import-js.wasm':'occt-import-js/dist/occt-import-js.wasm','/three.module.js':'three/build/three.module.js','/three.core.js':'three/build/three.core.js','/STLLoader.js':'three/examples/jsm/loaders/STLLoader.js'}
def run(kind,b):
 if kind=='ocr':
  try:return rapid15(b)
  except Exception:pass
  ps="\n$ErrorActionPreference='Stop'\nAdd-Type -AssemblyName System.Runtime.WindowsRuntime\n$null=[Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]\n$null=[Windows.Graphics.Imaging.BitmapDecoder,Windows.Foundation,ContentType=WindowsRuntime]\n$null=[Windows.Graphics.Imaging.SoftwareBitmap,Windows.Foundation,ContentType=WindowsRuntime]\n$null=[Windows.Storage.Streams.IRandomAccessStream,Windows.Foundation,ContentType=WindowsRuntime]\n$fun=[System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {$_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation' + [char]96 + '1'} | Select-Object -First 1\nfunction Wait-OcrOperation($op,$type){$task=$fun.MakeGenericMethod($type).Invoke($null,@($op));return $task.GetAwaiter().GetResult()}\n$engine=[Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()\nif($null -eq $engine){throw \"OCR not available\"}\nwhile($line=[Console]::ReadLine()){\n try{\n $bytes=[Convert]::FromBase64String($line)\n $stream=[System.IO.MemoryStream]::new($bytes)\n $random=[System.IO.WindowsRuntimeStreamExtensions]::AsRandomAccessStream($stream)\n $decoder=Wait-OcrOperation ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($random)) ([Windows.Graphics.Imaging.BitmapDecoder])\n $bitmap=Wait-OcrOperation ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])\n $result=Wait-OcrOperation ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])\n $items=@()\n foreach($l in $result.Lines){\n  $x=1e6;$y=1e6;$r=0;$b=0\n  foreach($w in $l.Words){$z=$w.BoundingRect;$x=[math]::Min($x,[double]$z.X);$y=[math]::Min($y,[double]$z.Y);$r=[math]::Max([double]$r,[double]($z.X+$z.Width));$b=[math]::Max([double]$b,[double]($z.Y+$z.Height))}\n  $items+=,@($l.Text,($x/$bitmap.PixelWidth),($y/$bitmap.PixelHeight),($r/$bitmap.PixelWidth),($b/$bitmap.PixelHeight))\n }\n $json=ConvertTo-Json -InputObject $items -Compress -Depth 5\n [Console]::WriteLine([Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($json)))\n $bitmap.Dispose();$random.Dispose();$stream.Dispose()\n }catch{[Console]::WriteLine('ERROR '+$_.Exception.Message);break}\n}\n"
  proc=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-EncodedCommand',b64(ps.encode('utf-16le'))],input=base64.b64encode(b)+b'\n',capture_output=True,timeout=35,creationflags=subprocess.CREATE_NO_WINDOW)
  try:return dict(lines=json.loads(base64.b64decode(proc.stdout)),engine='Windows OCR')
  except Exception:raise ValueError('本机识别不可用，请先手录原文。')
 if kind=='tiff':return preview(b)
 with zipfile.ZipFile(io.BytesIO(b)) as z:
  if sum(m.file_size for m in z.infolist())>130000000:raise ValueError('文档过大，请另配 PDF')
 if kind=='xlsx':return excel(b)
 return office(b,kind)
