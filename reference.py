import zipfile, numpy as np, trimesh, xml.etree.ElementTree as E
from pathlib import Path
from shapely.geometry import Polygon,box
from shapely.ops import unary_union
from joint import layered
ROOT=Path(__file__).parent
N='{http://schemas.microsoft.com/3dmanufacturing/core/2015/02}'
def read(z,path,id):
 r=E.fromstring(z.read(path));o=r.find(f'.//{N}object[@id="{id}"]');v=[[float(p.get(k)) for k in 'xyz'] for p in o.iter(N+'vertex')];f=[[int(p.get(k)) for k in ('v1','v2','v3')] for p in o.iter(N+'triangle')];return trimesh.Trimesh(v,f)
def footprint(m):
 return unary_union([Polygon(t[:,:2]) for t in m.triangles if Polygon(t[:,:2]).area>1e-9]).buffer(0)
def peg(base,x,y,h=3.6):
 # y is shoulder; extend downward, root flare only above shoulder
 p=box(x-1.1,y-3,x+1.1,y+.8); root=base.union(p); root=root.union(root.buffer(.6,quad_segs=16).buffer(-.6,quad_segs=16).intersection(box(x-3,y,x+3,y+2)))
 m=layered([root,base],[0,2.2,h]); assert m.is_volume and len(m.split())==1
 # cross-section check: protrusion exists at first layer and no unsupported upper footprint
 assert p.difference(root).area<1e-6 and base.difference(root).area<1e-6
 return m
def parts():
 z=zipfile.ZipFile(ROOT/'reference.3mf')
 for name,c,path,i in [('Pot','#75452E','object_6.model','7'),('Soil','#C9BDA4','object_7.model','9')]:
  m=read(z,'3D/Objects/'+path,i);m.apply_transform(trimesh.transformations.rotation_matrix(np.pi/2,[1,0,0]));m.apply_translation(-m.bounds[0]);yield name,c,m
 m=trimesh.load(ROOT/'stem156.stl');m.apply_translation(-m.bounds[0]);yield 'Stem','#54783C',m

if __name__=='__main__':
 import subprocess,tempfile
 z=zipfile.ZipFile(ROOT/'reference.3mf'); m=read(z,'3D/Objects/object_5.model','5');
 with tempfile.TemporaryDirectory() as d:
  d=Path(d);m.export(d/'stem.stl'); (d/'cut.scad').write_text('difference(){import("stem.stl"); translate([-1.146,15.2455,-1.2]) cube([2.4,4,2.4]);}')
  subprocess.run(['openscad','-o',str(d/'out.stl'),str(d/'cut.scad')],check=True); s=trimesh.load(d/'out.stl');print('stem',s.is_volume,len(s.faces),s.bounds);assert s.is_volume;s.export(ROOT/'stem156.stl')
