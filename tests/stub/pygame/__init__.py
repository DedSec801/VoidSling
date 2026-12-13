"""Test-only stand-in for pygame (Pillow renderer). Not shipped."""
import math as _m, time as _t
from PIL import Image, ImageDraw, ImageFont, ImageChops

class error(Exception): pass
QUIT,KEYDOWN,KEYUP,MOUSEMOTION,MOUSEBUTTONDOWN,MOUSEBUTTONUP,WINDOWFOCUSLOST=range(1,8)
RESIZABLE,FULLSCREEN,BLEND_ADD=1,2,1

class Vector2:
    __slots__=("x","y")
    def __init__(s,x=0,y=None):
        if y is None:
            if isinstance(x,(int,float)): y=x
            else: x,y=x[0],x[1]
        s.x=float(x); s.y=float(y)
    def __iter__(s): yield s.x; yield s.y
    def __len__(s): return 2
    def __getitem__(s,i): return (s.x,s.y)[i]
    def __setitem__(s,i,v): setattr(s,"xy"[i],float(v))
    def __add__(s,o): return Vector2(s.x+o[0],s.y+o[1])
    __radd__=__add__
    def __sub__(s,o): return Vector2(s.x-o[0],s.y-o[1])
    def __rsub__(s,o): return Vector2(o[0]-s.x,o[1]-s.y)
    def __mul__(s,k): return Vector2(s.x*k,s.y*k)
    __rmul__=__mul__
    def __truediv__(s,k): return Vector2(s.x/k,s.y/k)
    def __neg__(s): return Vector2(-s.x,-s.y)
    def length(s): return _m.hypot(s.x,s.y)
    def length_squared(s): return s.x*s.x+s.y*s.y
    def distance_to(s,o): return _m.hypot(s.x-o[0],s.y-o[1])
    def distance_squared_to(s,o): return (s.x-o[0])**2+(s.y-o[1])**2
    def dot(s,o): return s.x*o[0]+s.y*o[1]
    def cross(s,o): return s.x*o[1]-s.y*o[0]
    def lerp(s,o,t): return s+(Vector2(o)-s)*t
    def reflect(s,n):
        n=Vector2(n); n=n/n.length(); return s-n*(2*s.dot(n))
    def scale_to_length(s,l):
        k=l/s.length(); s.x*=k; s.y*=k
    def rotate_ip(s,d):
        a=_m.radians(d); s.x,s.y=s.x*_m.cos(a)-s.y*_m.sin(a), s.x*_m.sin(a)+s.y*_m.cos(a)
class math: Vector2=Vector2

class Rect:
    def __init__(s,x,y,w,h): s.x,s.y,s.w,s.h=x,y,w,h
    def __iter__(s): return iter((s.x,s.y,s.w,s.h))
    def __getitem__(s,i): return (s.x,s.y,s.w,s.h)[i]
    centerx=property(lambda s:s.x+s.w//2); centery=property(lambda s:s.y+s.h//2)
    bottom=property(lambda s:s.y+s.h)
    def _set(s,x,y): s.x,s.y=int(x),int(y)
    center=property(lambda s:(s.centerx,s.centery), lambda s,p:s._set(p[0]-s.w//2,p[1]-s.h//2))
    topright=property(lambda s:(s.x+s.w,s.y), lambda s,p:s._set(p[0]-s.w,p[1]))
    midleft=property(lambda s:(s.x,s.centery), lambda s,p:s._set(p[0],p[1]-s.h//2))
    def collidepoint(s,p): return s.x<=p[0]<s.x+s.w and s.y<=p[1]<s.y+s.h

class Surface:
    def __init__(s,size): s.img=Image.new("RGB",(int(size[0]),int(size[1]))); s.alpha=None; s.rgba=None
    def convert(s): return s
    def get_size(s): return s.img.size
    def get_rect(s): return Rect(0,0,*(s.rgba or s.img).size)
    def set_alpha(s,a): s.alpha=a
    def fill(s,c,rect=None):
        if rect is None: s.img.paste(tuple(c),(0,0)+s.img.size); return
        x,y,w,h=[int(v) for v in rect]
        if w>0 and h>0: s.img.paste(tuple(c),(x,y,x+w,y+h))
    def blit(s,o,pos,special_flags=0):
        x,y=int(pos[0]),int(pos[1])
        if o.rgba is not None: s.img.paste(o.rgba,(x,y),o.rgba); return
        w,h=o.img.size
        box=(max(0,x),max(0,y),min(s.img.width,x+w),min(s.img.height,y+h))
        if box[2]<=box[0] or box[3]<=box[1]: return
        src=o.img.crop((box[0]-x,box[1]-y,box[2]-x,box[3]-y))
        if special_flags: src=ImageChops.add(s.img.crop(box),src)
        elif o.alpha is not None: src=Image.blend(s.img.crop(box),src,o.alpha/255)
        s.img.paste(src,box)

def _p(p): return (float(p[0]),float(p[1]))
class draw:
    @staticmethod
    def circle(s,c,center,r,width=0):
        x,y=_p(center); d=ImageDraw.Draw(s.img)
        d.ellipse((x-r,y-r,x+r,y+r), fill=c if not width else None, outline=c if width else None, width=width or 1)
    @staticmethod
    def line(s,c,a,b,width=1): ImageDraw.Draw(s.img).line([_p(a),_p(b)],fill=c,width=width)
    @staticmethod
    def lines(s,c,closed,pts,width=1):
        q=[_p(p) for p in pts]
        if closed: q.append(q[0])
        ImageDraw.Draw(s.img).line(q,fill=c,width=width,joint="curve")
    @staticmethod
    def polygon(s,c,pts,width=0):
        if width: draw.lines(s,c,True,pts,width)
        else: ImageDraw.Draw(s.img).polygon([_p(p) for p in pts],fill=c)
    @staticmethod
    def rect(s,c,r,width=0):
        x,y,w,h=r; ImageDraw.Draw(s.img).rectangle((x,y,x+w-1,y+h-1),fill=None if width else c,outline=c if width else None,width=width or 1)

class _Font:
    def __init__(s,size,bold=False):
        s.f=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans%s.ttf"%("-Bold" if bold else ""), int(size*0.86))
    def render(s,text,aa,color):
        l,t,r,b=s.f.getbbox(text); asc,desc=s.f.getmetrics()
        out=Surface((max(1,r),asc+desc)); out.rgba=Image.new("RGBA",out.img.size,(0,0,0,0))
        ImageDraw.Draw(out.rgba).text((0,0),text,font=s.f,fill=tuple(color)+(255,)); return out
class font:
    @staticmethod
    def SysFont(name,size,bold=False): return _Font(size,bold)
    Font=staticmethod(lambda n,size:_Font(size))

SOUNDS=[]
class mixer:
    _on=None
    @staticmethod
    def pre_init(*a): pass
    @staticmethod
    def init(*a): mixer._on=(22050,-16,1)
    @staticmethod
    def get_init(): return mixer._on
    set_num_channels=staticmethod(lambda n:None); set_reserved=staticmethod(lambda n:None)
    class Sound:
        def __init__(s,buffer): s.n=len(buffer); SOUNDS.append(s)
        def set_volume(s,v): pass
        def play(s): pass
    class Channel:
        def __init__(s,i): s.busy=False
        def get_busy(s): return s.busy
        def play(s,snd,loops=0,fade_ms=0): s.busy=True
        def stop(s): s.busy=False
def init(): mixer.init()
def quit(): pass
_win=[None]
class display:
    set_caption=staticmethod(lambda t:None); set_icon=staticmethod(lambda i:None); flip=staticmethod(lambda:None)
    @staticmethod
    def Info():
        class I: current_w,current_h=1920,1080
        return I
    @staticmethod
    def set_mode(size,flags=0):
        _win[0]=Surface(size if size[0] else (1920,1080)); return _win[0]
class time:
    get_ticks=staticmethod(lambda:int(_t.time()*1000))
    class Clock:
        def tick(s,f=0): return 16
class event:
    class Event:
        def __init__(s,type,**kw): s.type=type; s.__dict__.update(kw)
    get=staticmethod(lambda:[])
class mouse: set_visible=staticmethod(lambda v:None)
class transform: smoothscale=staticmethod(lambda s,size:_scaled(s,size))
def _scaled(s,size):
    o=Surface(size); o.img=s.img.resize(size); return o
