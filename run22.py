import run as b
import cv2,numpy as np,json,time,sys
from PIL import Image,ImageDraw
from pathlib import Path
P=Path(__file__).parent;sys.path.insert(0,str(P/'legacy'))
from highlight import refine
from scipy.ndimage import distance_transform_edt

def candidate(rgb,m):
 h,s,v=cv2.cvtColor(cv2.bilateralFilter(rgb,5,24,4),cv2.COLOR_RGB2HSV).transpose(2,0,1);l=np.digitize(h,[10,23,38,85,103,135,165]).astype(np.int16);l[l==7]=0;l[s<45]=np.where(v[s<45]>175,8,7);l[v<45]=7;l[~m]=-1
 for i in np.unique(l[m]):
  n,ids,st,_=cv2.connectedComponentsWithStats((l==i).astype('uint8'));l[np.isin(ids,np.where((st[:,4]<max(3,m.sum()*.000035))&(np.arange(n)>0))[0])]=-1
 bad=m&(l<0)
 if bad.any() and (l>=0).any():
  ix=distance_transform_edt(l<0,return_distances=False,return_indices=True);l[bad]=l[tuple(ix[:,bad])]
 colors=[];out=np.full(m.shape,-1,np.int16)
 for i in np.unique(l[m]):
  q=l==i;out[q]=len(colors);colors.append(np.median(rgb[q],axis=0))
 return out,np.asarray(colors,np.uint8)
def metrics(svg,rgb,m):
 h,w=m.shape;a=np.asarray(b.render(svg,w,h));fg=a[:,:,3]>127;lab=lambda x:cv2.cvtColor(x,cv2.COLOR_RGB2LAB).astype(float);err=np.linalg.norm(lab(a[:,:,:3])-lab(rgb),axis=2);iou=(fg&m).sum()/max(1,(fg|m).sum());local=[]
 for y in range(0,h,max(1,h//8)):
  for x in range(0,w,max(1,w//8)):
   q=np.s_[y:y+max(1,h//8),x:x+max(1,w//8)];z=m[q]&fg[q]
   if z.sum()>10:local.append(float(err[q][z].mean()))
 return dict(iou=float(iou),mean=float(err[m&fg].mean()),local90=float(np.percentile(local,90)))
def test(p):
 t=time.time();rgb,m=b.prep(Image.open(p));h,w=m.shape;base=(P/'baseline'/f'{p.stem}.svg').read_text();bm=metrics(base,rgb,m);l,c=candidate(rgb,m);opts=[('hue_regions',b.svg_for(m,l,c))];mm,ll,cc=refine(rgb,m.copy(),l.copy(),c.copy());opts.append(('historical_highlight',b.svg_for(mm,ll,np.asarray(cc,np.uint8))))
 results=[];best=base;chosen='V2.1 fallback';score=bm['mean']
 for name,svg in opts:
  q=metrics(svg,rgb,m);ok=q['iou']>=bm['iou']-.005 and q['local90']<=bm['local90']+1 and q['mean']<score;results.append(dict(route=name,**q,eligible=bool(ok)))
  if ok:best=svg;chosen=name;score=q['mean']
 scale=2048/max(h,w)
 for suffix,svg in [('',best),('_candidate',opts[0][1]),('_highlight',opts[1][1])]:
  (P/'results'/f'{p.stem}{suffix}.svg').write_text(svg);b.render(svg,round(w*scale),round(h*scale)).save(P/'results'/f'{p.stem}{suffix}.png')
 return dict(sample=p.stem,selected=chosen,baseline=bm,candidates=results,seconds=round(time.time()-t,2))
if __name__=='__main__':
 report=[]
 for p in sorted((P/'sources').glob('*')):
  try:r=test(p)
  except Exception as e:r=dict(sample=p.stem,error=str(e))
  report.append(r);print(r,flush=True);(P/'report.json').write_text(json.dumps(report,indent=2))
