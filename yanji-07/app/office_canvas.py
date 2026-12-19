"""Office preview rasterizer for the portable distribution."""
from io import BytesIO
from pathlib import Path
import os
from PIL import Image, ImageDraw, ImageFont, ImageOps
from functools import lru_cache

@lru_cache(maxsize=64)
def font(size):
    folder=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'
    for name in ('msyh.ttc','simsun.ttc','arial.ttf'):
        if (folder/name).is_file():
            return ImageFont.truetype(str(folder/name),size)
    return ImageFont.load_default(size)

class Page:
    def __init__(self,width,height):
        if not 0<width<=4096 or not 0<height<=4096:
            raise ValueError('页面尺寸超出预览范围，请提供 PDF')
        self.rect=self
        self.width,self.height=width,height
        self.commands=[]
        self.lines=[]

    def insert_text(self,point,line,fontsize,**kw):
        self.commands.append(('text',point,line,fontsize))
        self.lines.append(line)

    def draw_rect(self,box,**kw):
        self.commands.append(('rect',box))

    def insert_image(self,box,stream):
        self.commands.append(('image',box,stream))

    def get_text(self):
        return chr(10).join(self.lines)

    def get_pixmap(self,matrix,alpha=False):
        self.scale=matrix
        return self

    def tobytes(self,fmt):
        scale=self.scale
        def px(coords):
            return tuple(round(n*scale) for n in coords)
        canvas=Image.new('RGB',px((self.width,self.height)),'white')
        draw=ImageDraw.Draw(canvas)
        for op,coords,*args in self.commands:
            box=px(coords)
            if op=='text':
                draw.text(box,args[0],font=font(max(1,round(args[1]*scale))),fill='#152934',anchor='ls')
            elif op=='rect':
                draw.rectangle(box,outline='#a7bdc8')
            else:
                try:
                    im=Pixmap(args[0])
                    im.thumbnail((max(1,box[2]-box[0]),max(1,box[3]-box[1])))
                    canvas.paste(im,box[:2],im)
                except (OSError,ValueError):
                    draw.text(box[:2],'[image]',fill='gray')
        buf=BytesIO()
        canvas.save(buf,'PNG')
        return buf.getvalue()

class Document(list):
    def new_page(self,width,height):
        page=Page(width,height)
        self.append(page)
        return page

def Pixmap(raw):
    im=Image.open(BytesIO(raw))
    if im.width*im.height>32000000:
        raise ValueError('请拆分大图')
    return ImageOps.exif_transpose(im).convert('RGBA')

def Matrix(x,y):
    return x

open=Document
