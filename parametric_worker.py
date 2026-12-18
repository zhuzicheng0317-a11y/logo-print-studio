"""Bounded child process: validated semantic primitives to frozen printable mesh.
Raster input is used only as a quality gate, not as the contour source.
"""
import base64,hashlib,io,json,sys,math
from collections import Counter
import numpy as np
from PIL import Image,ImageDraw,ImageChops
from scipy.ndimage import binary_fill_holes
import parametric_geometry as G
from parametric_contract import candidate,passes

from parametric_reference import crop_reference

def paint(im,region,fill,scale,b):
 mask=Image.new('L',im.size)
 for p in G.parts(region):
  m=Image.new('L',im.size);d=ImageDraw.Draw(m)
  for i,r in enumerate(G.rings(p)):
   d.polygon([((x-b[0])*scale,(b[3]-y)*scale) for x,y in r],fill=255 if i==0 else 0)
  mask=ImageChops.lighter(mask,m)
 im.paste(fill,(0,0,*im.size),mask)

def compare(im,mask,regions,scale):
 w,h=im.size;r=800/max(w,h);w,h=max(1,round(w*r)),max(1,round(h*r))
 a=np.array(im.resize((w,h),Image.Resampling.NEAREST)).astype(int)
 foreground=np.array(mask.resize((w,h),Image.Resampling.NEAREST))>127
 palette=list(regions);rgb=np.array([tuple(bytes.fromhex(c[1:])) for c in palette],dtype=int)
 label=np.full((h,w),-1,dtype=np.int16); best=np.full((h,w),999999,dtype=np.int32)
 for i,c in enumerate(rgb):
  d=((a[:,:,:3]-c)**2).sum(-1); q=d<best;label[q]=i;best[q]=d[q]
 label[~foreground]=-1; unknown=float(((best>35**2)&foreground).sum()/max(1,foreground.sum()))
 result=Image.new('I',(w,h),-1)
 for i,(c,q) in enumerate(regions.items()):paint(result,q,i,800/(100*scale),(0,-100*scale,100*scale,0))
 pred=np.array(result);p=pred>=0
 iou=lambda x,y:float((x&y).sum()/max(1,(x|y).sum()))
 # Unknown source colors cannot be hidden by assigning them to background.
 metrics={'silhouette_iou':iou(foreground,p),'color_iou':{c:iou(label==i,pred==i) for i,c in enumerate(palette)},
          'foreground_pixel_agreement':float(((label==pred)&(foreground|p)).sum()/max(1,(foreground|p).sum())),
          'unmatched_color_fraction':unknown}
 return metrics

def audit_mesh(m):
 verts=np.array(m['vertices'],dtype=float);fs=m['faces']
 if not len(fs) or not np.isfinite(verts).all():raise ValueError('invalid_mesh')
 edges=Counter(tuple(sorted((a,b))) for f in fs for a,b in zip(f,f[1:]+f[:1]))
 if any(n!=2 for n in edges.values()):raise ValueError('nonmanifold_mesh')
 t=verts[np.array(fs)];v=float(np.einsum('ij,ij->i',t[:,0],np.cross(t[:,1],t[:,2])).sum()/6)
 if not v>0:raise ValueError('nonpositive_mesh')
 return len(fs)

def produce(spec,image,colors):
 # Limit complexity before dispatch, including total recursive nodes.
 if len(json.dumps(spec))>50000:raise ValueError('oversized_spec')
 im,mask=crop_reference(image)
 meshes,g,regions,base,low,scale=candidate(spec)
 b=G.bounds(g); actual=max(b[2]-b[0],b[3]-b[1])
 if abs(actual-spec['width_mm'])>spec['width_mm']*.012 or len(G.parts(base))!=1 or b[0]<-0.012*spec['width_mm'] or b[3]>0.012*spec['width_mm'] or b[2]>1.012*spec['width_mm'] or b[1]<-1.012*spec['width_mm']:raise ValueError('shape_bounds')
 # No arbitrary reduction of intended colors; fall back when color budget is exceeded.
 nonwhite=sum(not(min(bytes.fromhex(c[1:]))>=200 and max(bytes.fromhex(c[1:]))-min(bytes.fromhex(c[1:]))<=25) for c in regions)
 if nonwhite>colors or len(regions)>colors+1:raise ValueError('color_budget')
 metrics=compare(im,mask,regions,scale)
 if not passes(metrics) or metrics['unmatched_color_fraction']>.02:return {'accepted':False,'reason':'quality_gate','metrics':metrics}
 if sum(audit_mesh(m) for m in meshes)>100000:raise ValueError('mesh_budget')
 # One shared frozen geometry for image, SVG and model.
 w,h=b[2]-b[0],b[3]-b[1];s=2048/max(w,h)
 pic=Image.new('RGBA',(max(1,round(w*s)),max(1,round(h*s))),(255,255,255,0))
 paths=[]
 for c,q in regions.items():
  paint(pic,q,c,s,b)
  d=' '.join('M '+' L '.join(f'{x-b[0]:.5f},{b[3]-y:.5f}' for x,y in ring)+' Z' for p in G.parts(q) for ring in G.rings(p))
  paths.append(f'<path fill="{c}" fill-rule="evenodd" d="{d}"/>')
 svg=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:.8f} {h:.8f}">'+''.join(paths)+'</svg>'
 png=io.BytesIO();pic.save(png,format='PNG')
 overlap=sum(G.area(G.inter(a,b)) for i,a in enumerate(regions.values()) for b in list(regions.values())[i+1:])
 ce=abs(G.area(g)-sum(G.area(x) for x in regions.values()))
 if overlap>1e-7 or ce>1e-7:raise ValueError('shared_boundary')
 return {'accepted':True,'meshes':meshes,'svg':svg,'preview':'data:image/png;base64,'+base64.b64encode(png.getvalue()).decode(),'width':float(spec['width_mm']),'height':h,'master_sha256':hashlib.sha256(svg.encode()).hexdigest(),'report':{'selected':'GPT 视觉理解 → 参数化几何','geometry_source':'parametric_primitives','parametric_metrics':metrics,'shared_overlap_mm2':overlap,'coverage_error_mm2':ce,'preview_long_edge_px':2048,'base_components':1,'widths':[],'colors':len({m['color'] for m in meshes})}}

if __name__=='__main__':
 try:
  data=json.load(sys.stdin)
  image=Image.open(io.BytesIO(base64.b64decode(data['image']))).convert('RGBA')
  r=produce(data['spec'],image,data['colors'])
 except Exception:
  r={'accepted':False,'reason':'geometry_validation'}
 print(json.dumps(r,allow_nan=False,ensure_ascii=False))
