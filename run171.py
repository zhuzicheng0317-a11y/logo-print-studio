from pathlib import Path
import json,zipfile,sys,traceback
from PIL import Image,ImageDraw
import shapely
from engine171 import build
from reference import read
from native import export
ROOT=Path(__file__).parent
def standard():
 with zipfile.ZipFile(ROOT/'standard171.3mf') as z:
  for name,c,i in [('Pot','#75452E',10),('Soil','#C9BDA4',12),('Stem','#54783C',14)]:yield name,c,read(z,f'3D/Objects/object_{i}.model',str(i+1))
def run(im,width=30.83,k=3,remove=True,thickness=.6,fill_white='auto'):
 meshes,report,g,r,c=build(im,width,k,remove,thickness,fill_white); meshes+=list(standard()); assert all(m.is_volume for _,_,m in meshes); preview=[dict(name=n,color=c,vertices=m.vertices.tolist(),faces=m.faces.tolist()) for n,c,m in meshes]; data=export(preview);return data,preview,report,g,r,c
def picture(g,r,c):
 b=g.bounds;s=25;im=Image.new('RGB',(int((b[2]-b[0])*s)+40,int((b[3]-b[1])*s)+40),'#dddddd')
 for i,q in r.items():
  mask=Image.new('L',im.size);d=ImageDraw.Draw(mask);coords=lambda ring:[(20+(x-b[0])*s,20+(b[3]-y)*s) for x,y in ring.coords]
  for p in shapely.get_parts(q):
   if p.geom_type!='Polygon' or p.is_empty:continue
   d.polygon(coords(p.exterior),fill=255)
   for h in p.interiors:d.polygon(coords(h),fill=0)
  im.paste(tuple(map(int,c[i])),(0,0,*im.size),mask)
 return im
if __name__=='__main__':
 name,src=sys.argv[1:];out=ROOT/'results';out.mkdir(exist_ok=True)
 try:
  data,_,report,g,r,c=run(Image.open(src));(out/(name+'.3mf')).write_bytes(data);picture(g,r,c).save(out/(name+'.png'));report['status']='generated';print(name,report)
 except Exception as e:report={'status':'failed','error':str(e)};traceback.print_exc()
 (out/(name+'.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2))
