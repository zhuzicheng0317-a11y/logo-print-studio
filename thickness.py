import zipfile,xml.etree.ElementTree as E, pathlib,json
import numpy as np
import trimesh
N='{http://schemas.microsoft.com/3dmanufacturing/core/2015/02}'
def change(src,dst,layers):
 with zipfile.ZipFile(src) as z: files={k:z.read(k) for k in z.namelist()}
 path='3D/Objects/object_16.model'; root=E.fromstring(files[path]); objs=root.find(N+'resources').findall(N+'object'); report=[]
 for o in objs[1:]:
  vs=list(o.iter(N+'vertex')); v=np.array([[float(p.get(k)) for k in 'xyz'] for p in vs]); lo,hi=v[:,2].min(),v[:,2].max(); assert abs(lo-3.6)<1e-5 and abs(hi-lo-.3)<1e-5,(lo,hi)
  v[:,2]=lo+(v[:,2]-lo)*(layers*.1/(hi-lo)); f=[[int(p.get(k)) for k in ('v1','v2','v3')] for p in o.iter(N+'triangle')]; m=trimesh.Trimesh(v,f); assert m.is_volume
  for p,q in zip(vs,v):p.set('z',str(q[2]))
  report.append([o.get('id'),round(m.bounds[1,2]-m.bounds[0,2],4)])
 files[path]=E.tostring(root,encoding='utf-8',xml_declaration=True)
 with zipfile.ZipFile(dst,'w',zipfile.ZIP_DEFLATED) as z:
  for k,v in files.items():z.writestr(k,v)
 with zipfile.ZipFile(dst) as z:assert z.testzip() is None
 return report
if __name__=='__main__':
 for n in [3,5,6,8]:print(n,change('../v170_bmw_test.3mf',f'../BMW_B_{n}layers.3mf',n))
 for name in ['scania','postgresql','sharepoint']:print(name,change(f'../v166_{name}_B.3mf',f'../{name}_B_6layers.3mf',6))
