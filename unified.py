import re,numpy as np,shapely
from shapely.geometry import Polygon,GeometryCollection
from run import trace

def curvegeom(mask,pitch):
 t=re.findall(r'[MLCZ]|-?\d+(?:\.\d+)?',trace(mask));i=0;g=GeometryCollection();pts=[]
 def point():
  nonlocal i
  p=np.array([float(t[i]),float(t[i+1])])*[pitch,-pitch];i+=2;return p
 def cubic(a,b,c,d,depth=0):
  v=d-a;n=np.linalg.norm(v);err=max(np.linalg.norm(b-a),np.linalg.norm(c-a)) if n<1e-12 else max(abs(np.linalg.det([v,b-a])),abs(np.linalg.det([v,c-a])))/n
  if err<=.008 or depth>=16:return [d]
  ab=(a+b)/2;bc=(b+c)/2;cd=(c+d)/2;u=(ab+bc)/2;w=(bc+cd)/2;m=(u+w)/2
  return cubic(a,ab,u,m,depth+1)+cubic(m,w,cd,d,depth+1)
 while i<len(t):
  k=t[i];i+=1
  if k=='M':pts=[point()]
  elif k=='L':pts.append(point())
  elif k=='C':b,c,z=point(),point(),point();pts.extend(cubic(pts[-1],b,c,z))
  elif k=='Z' and len(pts)>=3:g=shapely.symmetric_difference(g,shapely.make_valid(Polygon(pts)).buffer(0),grid_size=1e-5)
 return shapely.set_precision(g.buffer(0),1e-5)
def partition(mask,labels,pitch,n):
 g=curvegeom(mask,pitch);current=g;regions={};remaining=mask.copy();order=sorted(range(n),key=lambda i:-(mask&(labels==i)).sum())
 for i in order[:-1]:
  remaining=remaining&(labels!=i);nxt=shapely.intersection(current,curvegeom(remaining,pitch),grid_size=1e-5).buffer(0);regions[i]=shapely.difference(current,nxt,grid_size=1e-5);current=nxt
 regions[order[-1]]=current;return g,regions,labels
def svg(g,r,c,full_precision=False):
 x,y,X,Y=g.bounds
 def coord(a,b):
  return f'{float(a):.17g},{float(-b):.17g}' if full_precision else f'{a:.5f},{-b:.5f}'
 def path(q):
  return ' '.join('M'+' L'.join(coord(a,b) for a,b in ring.coords)+' Z' for p in shapely.get_parts(q) if p.geom_type=='Polygon' for ring in [p.exterior,*p.interiors])
 return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x} {-Y} {X-x} {Y-y}">'+''.join(f'<path fill="#{bytes(np.asarray(c[i],dtype=np.uint8)).hex()}" fill-rule="evenodd" d="{path(q)}"/>' for i,q in r.items())+'</svg>'
