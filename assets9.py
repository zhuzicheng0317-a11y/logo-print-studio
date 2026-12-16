import sqlite3, hashlib, io, re, json, urllib.request, urllib.parse
from pathlib import Path
from PIL import Image
import numpy as np, cv2, shapely
from shapely.geometry import Polygon,GeometryCollection
import xml.etree.ElementTree as ET
ROOT=Path(__file__).parent
DB=ROOT/'assets'/'catalog.sqlite'
def db():
 c=sqlite3.connect(DB);c.execute('create table if not exists assets(id text primary key, brand text, version text, source text, digest text, signature blob, svg text, accepted integer)');return c
def signature(im):
 a=np.array(im.convert('RGBA')); rgb=a[:,:,:3]; m=a[:,:,3]>127
 if m.all():
  bg=np.median(np.concatenate([rgb[0],rgb[-1],rgb[:,0],rgb[:,-1]]),axis=0);m=np.linalg.norm(rgb.astype(float)-bg,axis=2)>35
 if m.any():
  y,x=np.where(m);rgb=rgb[y.min():y.max()+1,x.min():x.max()+1];m=m[y.min():y.max()+1,x.min():x.max()+1]
 rgb=rgb.copy();rgb[~m]=255
 return cv2.resize(rgb,(48,48),interpolation=cv2.INTER_AREA).tobytes()
def digest(im):return hashlib.sha256(im.convert('RGBA').tobytes()+str(im.size).encode()).hexdigest()
def register(id,brand,version,source,im,svg,accepted=0):
 with db() as c:c.execute('insert or replace into assets values(?,?,?,?,?,?,?,?)',(id,brand,version,source,digest(im),signature(im),svg,accepted))
def match(im):
 s=np.frombuffer(signature(im),np.uint8).astype(float);h=digest(im);out=[]
 with db() as c:
  for id,b,v,src,d,sig,svg,ok in c.execute('select * from assets'):
   score=1-np.abs(s-np.frombuffer(sig,np.uint8)).mean()/255
   out.append(dict(id=id,brand=b,version=v,source=src,score=float(score),exact=h==d,accepted=bool(ok),svg=svg))
 return sorted(out,key=lambda q:(q['exact'],q['score']),reverse=True)
def search(query):
 # Metadata only: remote SVG must be reviewed and normalized before import.
 q=urllib.parse.quote(query+' logo filetype:svg'); urls={'Wikimedia Commons':'https://commons.wikimedia.org/w/api.php?action=query&generator=search&gsrnamespace=6&gsrlimit=8&gsrsearch='+q+'&prop=imageinfo&iiprop=url&format=json','Simple Icons':'https://api.github.com/search/code?q='+urllib.parse.quote(query+' repo:simple-icons/simple-icons path:icons')}
 out={}
 for name,url in urls.items():
  try:
   req=urllib.request.Request(url,headers={'User-Agent':'LogoPlantStudio/9 local asset lookup'});out[name]=json.loads(urllib.request.urlopen(req,timeout=5).read(2000000))
  except Exception as e:out[name]={'error':str(e)}
 return out

def geometry(svg,width):
 # Strict normalized V7 polygon SVG subset; never silently rasterize arbitrary SVG.
 root=ET.fromstring(svg); colors=[]; regions={}; total=GeometryCollection()
 for el in root:
  if el.tag.split('}')[-1]!='path' or set(el.attrib)-{'fill','fill-rule','d'}:raise ValueError('Unsupported SVG; normalize to V7 polygon master first')
  color=el.attrib['fill']; assert re.fullmatch('#[0-9a-fA-F]{6}',color)
  q=GeometryCollection()
  for ring in re.findall(r'M([^Z]+)Z',el.attrib['d']):
   pts=[tuple(map(float,p.split(','))) for p in ring.strip().split(' L')];q=q.symmetric_difference(shapely.make_valid(Polygon([(x,-y) for x,y in pts])).buffer(0))
  if q.is_empty:continue
  if total.intersection(q).area>1e-5:raise ValueError('Overlapping asset regions')
  total=total.union(q);regions[len(colors)]=q;colors.append(np.array([int(color[i:i+2],16) for i in (1,3,5)]))
 x,y,X,Y=total.bounds;s=width/max(X-x,Y-y)
 from shapely.affinity import scale
 return scale(total,s,s,origin=(0,0)),{i:scale(q,s,s,origin=(0,0)) for i,q in regions.items()},colors,[]
