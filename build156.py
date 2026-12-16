from reference import *
import native
from app import extrude
from shapely.geometry import LineString
import json
z=zipfile.ZipFile(ROOT/'reference.3mf')
def parts():
 for name,c,path,i in [('Pot','#75452E','object_6.model','7'),('Soil','#C9BDA4','object_7.model','9')]:
  m=read(z,'3D/Objects/'+path,i);m.apply_transform(trimesh.transformations.rotation_matrix(np.pi/2,[1,0,0]));m.apply_translation(-m.bounds[0]);yield name,c,m
 m=trimesh.load(ROOT/'stem156.stl');m.apply_translation(-m.bounds[0]);yield 'Stem','#54783C',m

def make():
 m=read(z,'3D/Objects/object_4.model','1');m.apply_scale(1.2);g=footprint(m);y=g.bounds[1]+6;base=g.difference(box(-100,-100,100,y));b=peg(base,0,y);meshes=[('Logo backing','#F2F2E8',b)]
 for i,c,off in [('2','#313030',[.000005245,2.45353031,3.15]),('3','#4B4A4A',[-1.77598,2.54646492,3.15])]:
  m=read(z,'3D/Objects/object_4.model',i);m.apply_translation(off);m.apply_scale(1.2);meshes.append(('Logo color '+i,c,m))
 meshes+=list(parts()); data=[dict(name=n,color=c,vertices=m.vertices.tolist(),faces=m.faces.tolist()) for n,c,m in meshes];assert all(m.is_volume for n,c,m in meshes);out=ROOT.parent/'v156_reference_test.3mf';out.write_bytes(native.export(data));print(out,zipfile.ZipFile(out).testzip());print([(n,m.bounds.tolist(),m.is_volume) for n,c,m in meshes])
if __name__=='__main__':make()
