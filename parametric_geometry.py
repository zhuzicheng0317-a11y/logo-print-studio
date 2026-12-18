"""Generic structured design -> shared planar regions and watertight fabrication mesh.
No code execution from AI, no raster tracing, no brand-specific rules.
GEOS Overlay + constrained Delaunay, with exact shared boundary coordinates.
"""
import ctypes as C, ctypes.util, math, re
from collections import defaultdict
L=C.CDLL(ctypes.util.find_library('geos_c'))
P=C.c_void_p; D=C.c_double; I=C.c_int; U=C.c_uint
L.GEOS_init_r.restype=P; ctx=L.GEOS_init_r()
def bind(n,rest,*args):
 f=getattr(L,n+'_r'); f.restype=rest; f.argtypes=[P,*args]; return lambda *a:f(ctx,*a)
reader=bind('GEOSWKTReader_create',P)()
read=bind('GEOSWKTReader_read',P,P,C.c_char_p)
typ=bind('GEOSGeomTypeId',I,P); count=bind('GEOSGetNumGeometries',I,P); geom=bind('GEOSGetGeometryN',P,P,I)
ext=bind('GEOSGetExteriorRing',P,P); nh=bind('GEOSGetNumInteriorRings',I,P); hole=bind('GEOSGetInteriorRingN',P,P,I)
seq=bind('GEOSGeom_getCoordSeq',P,P); sz=bind('GEOSCoordSeq_getSize',I,P,C.POINTER(U))
gx=bind('GEOSCoordSeq_getX',I,P,U,C.POINTER(D)); gy=bind('GEOSCoordSeq_getY',I,P,U,C.POINTER(D))
union=bind('GEOSUnion',P,P,P); diff=bind('GEOSDifference',P,P,P); inter=bind('GEOSIntersection',P,P,P)
buf=bind('GEOSBufferWithStyle',P,P,D,I,I,I,D)
prec=bind('GEOSGeom_setPrecision',P,P,D,I); boundary=bind('GEOSBoundary',P,P)
polyize=bind('GEOSPolygonize',P,C.POINTER(P),U)
tri=bind('GEOSConstrainedDelaunayTriangulation',P,P)
valid=bind('GEOSisValid',C.c_byte,P); empty=bind('GEOSisEmpty',C.c_byte,P)
covers=bind('GEOSCovers',C.c_byte,P,P); rep=bind('GEOSPointOnSurface',P,P)
nearest=bind('GEOSNearestPoints',P,P,P); area_f=bind('GEOSArea',I,P,C.POINTER(D))
def wkt(s):
 p=read(reader,s.encode()); assert p,'invalid WKT';return p
def coords(s):
 n=U(); assert sz(s,C.byref(n)); r=[]
 for i in range(n.value):
  x=D();y=D();assert gx(s,i,C.byref(x)) and gy(s,i,C.byref(y));r.append((x.value,y.value))
 return r
def rings(p):return [coords(seq(ext(p)))]+[coords(seq(hole(p,i))) for i in range(nh(p))]
def parts(p):
 assert p
 if empty(p):return []
 if typ(p)==3:return [p]
 if typ(p) in (6,7):return [q for i in range(count(p)) for q in parts(geom(p,i))]
 return []
def area(p):
 d=D();assert area_f(p,C.byref(d));return d.value
def pol(points):
 ps=list(points)
 if ps[0]!=ps[-1]:ps.append(ps[0])
 return wkt('POLYGON(('+','.join(f'{x:.9f} {y:.9f}' for x,y in ps)+'))')
def line(points):
 return wkt('LINESTRING('+','.join(f'{x} {y}' for x,y in points)+')')
def rect(x,y,X,Y):return pol([(x,y),(X,y),(X,Y),(x,Y)])
def merge(gs):
 r=wkt('POLYGON EMPTY')
 for g in gs:r=union(r,g);assert r
 return r
def rnd(g): 
 p=prec(g,1e-5,0); assert p and valid(p);return p
def buffer(g,r,join=1):return buf(g,r,24,1,join,5)
def bounds(g):
 p=[v for q in parts(g) for v in rings(q)[0]]
 return min(x for x,y in p),min(y for x,y in p),max(x for x,y in p),max(y for x,y in p)
def ellipse(cx,cy,rx,ry):
 n=max(64,math.ceil(math.pi*math.sqrt(max(rx,ry)/.015)))
 return [(cx+rx*math.cos(2*math.pi*i/n),cy+ry*math.sin(2*math.pi*i/n)) for i in range(n)]
def splitcurve(p,c,d,q,tol=.018):
 def mid(a,b):return ((a[0]+b[0])/2,(a[1]+b[1])/2)
 chord=math.dist(p,q);length=math.dist(p,c)+math.dist(c,d)+math.dist(d,q)
 # Max control-point distance from chord, plus excess length to preserve cusps.
 def dist(a):
  if chord<1e-12:return math.dist(a,p)
  return abs((q[0]-p[0])*(p[1]-a[1])-(q[1]-p[1])*(p[0]-a[0]))/chord
 if max(dist(c),dist(d),length-chord)<tol:return [q]
 a,b,e=mid(p,c),mid(c,d),mid(d,q);f,g=mid(a,b),mid(b,e);h=mid(f,g)
 return splitcurve(p,a,f,h,tol)+splitcurve(h,g,e,q,tol)
def shape(s,scale):
 t=s['type']
 if t=='polygon':p=[tuple(v) for v in s['points']]
 elif t=='ellipse':p=ellipse(*s['params'])
 elif t=='circle':
  x,y,r=s['params'];p=ellipse(x,y,r,r)
 elif t=='rounded_rect':
  x,y,w,h,r=s['params'];p=[]
  for cx,cy,start in [(x+w-r,y+r,-90),(x+w-r,y+h-r,0),(x+r,y+h-r,90),(x+r,y+r,180)]:
   p += [(cx+r*math.cos(math.radians(start+i*90/40)),cy+r*math.sin(math.radians(start+i*90/40))) for i in range(41)]
 elif t=='path':
  p=[]
  for cmd in s['commands']:
   op,*v=cmd
   if op in ('M','L'):p.append(tuple(v))
   elif op=='C':p+=splitcurve(p[-1],tuple(v[:2]),tuple(v[2:4]),tuple(v[4:]))
   elif op=='Z':pass
   else:raise ValueError('unsupported path op')
 elif t=='union':return rnd(merge(shape(v,scale) for v in s['shapes']))
 else:raise ValueError('unsupported shape')
 assert 3<=len(p)<=10000 and all(math.isfinite(x) and math.isfinite(y) and -150<=x<=150 and -150<=y<=150 for x,y in p)
 g=rnd(pol([(x*scale,-y*scale) for x,y in p])); assert area(g)>1e-7
 return g
def design(spec):
 width=float(spec['width_mm']); assert 10<=width<=100
 scale=width/100; layers=spec['layers']; assert 1<=len(layers)<=30
 regions={}; occupied=wkt('POLYGON EMPTY')
 for item in reversed(layers):
  c=item['color'].upper(); assert re.fullmatch(r'#[0-9A-F]{6}',c)
  g=shape(item['shape'],scale); g=rnd(diff(g,occupied))
  if area(g)>1e-8:regions[c]=rnd(union(regions.get(c,wkt('POLYGON EMPTY')),g))
  occupied=rnd(union(occupied,g))
 silhouette=rnd(merge(pol(rings(p)[0]) for p in parts(occupied)))
 white=rnd(diff(silhouette,occupied))
 if area(white)>1e-8:regions['#F2F2E8']=rnd(union(regions.get('#F2F2E8',wkt('POLYGON EMPTY')),white))
 assert all(valid(x) for x in regions.values())
 assert abs(sum(map(area,regions.values()))-area(silhouette))<.0001
 return silhouette,regions,scale
def layered(regions,zs,name,color):
 # Noded planar subdivision. Reuses same edges; walls cancel in shared cells.
 edges=merge(boundary(p) for p in regions)
 cells=polyize((P*1)(edges),1); assert cells
 verts=[]; faces=[]; lookup={}; walls={}
 def idx(a,z):
  k=(round(a[0],5),round(a[1],5),round(z,5))
  if k not in lookup:lookup[k]=len(verts);verts.append(k)
  return lookup[k]
 def orient(r,ccw=True):
  signed=sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(r,r[1:]))
  return r if (signed>0)==ccw else r[::-1]
 for cell in parts(cells):
  active=[bool(covers(g,rep(cell))) for g in regions]
  if not any(active):continue
  rr=rings(cell); rr=[orient(r,i==0) for i,r in enumerate(rr)]
  tt=[orient(rings(t)[0])[:3] for t in parts(tri(cell))]
  assert abs(sum(abs((p[1][0]-p[0][0])*(p[2][1]-p[0][1])-(p[1][1]-p[0][1])*(p[2][0]-p[0][0]))/2 for p in tt)-area(cell))<1e-4
  for i,on in enumerate(active):
   if not on:continue
   for r in rr:
    for a,b in zip(r,r[1:]):
     u,v,w,k=idx(a,zs[i]),idx(b,zs[i]),idx(b,zs[i+1]),idx(a,zs[i+1]); key=tuple(sorted((u,v,w,k)))
     if key in walls:del walls[key]
     else:walls[key]=[(u,v,w),(u,w,k)]
   for j,flip in ((i,True),(i+1,False)):
    if (flip and i>0 and active[i-1]) or (not flip and i+1<len(active) and active[i+1]):continue
    for t in tt:
     f=[idx(a,zs[j]) for a in t];faces.append(f[::-1] if flip else f)
 for f in walls.values():faces+=f
 used=sorted(set(i for f in faces for i in f)); remap={v:i for i,v in enumerate(used)}
 return {'name':name,'color':color,'vertices':[verts[i] for i in used],'faces':[[remap[i] for i in f] for f in faces]}
def make_back(g):
 base=buffer(g,.3,2); pp=parts(base)
 pairs=[(a,b) for i,a in enumerate(pp) for b in pp[i+1:]] if 1<len(pp)<=4 else []
 for a,b in pairs:base=union(base,buffer(line(coords(nearest(a,b))),1.15))
 while len(parts(base))>1:
  pp=parts(base); a,b=min(((a,b) for i,a in enumerate(pp) for b in pp[i+1:]),key=lambda p:math.dist(*coords(nearest(*p))))
  base=union(base,buffer(line(coords(nearest(a,b))),1.15))
 x=(bounds(g)[0]+bounds(g)[2])/2;y=bounds(base)[1]
 target=coords(nearest(base,wkt(f'POINT({x} {y})')))[0]
 base=inter(union(base,buffer(line([(x,y+.6),target]),1.6)),rect(-1000,y,1000,1000))
 base=rnd(union(base,buffer(buffer(base,.35),-.35)))
 low=rnd(union(base,rect(x-1.1,y-3,x+1.1,y+.8)))
 return base,low
def meshes(spec):
 g,rs,scale=design(spec);base,low=make_back(g)
 result=[layered([low,base],[0,2.2,3.6],'Logo backing','#F2F2E8')]
 for i,(c,q) in enumerate(rs.items()):result.append(layered([q],[3.6,4.2],f'Logo color {i+1}',c))
 return result,g,rs,base,low,scale
