from pathlib import Path
import cv2,numpy as np,json
from PIL import Image,ImageDraw
from scipy.ndimage import binary_fill_holes
from region import segment
from vector import partition
from quality165 import partition as raster_partition
from shapely.ops import unary_union
root=Path(__file__).parent
out=root/'results';out.mkdir(exist_ok=True)
BASE=np.array([242,242,232]); cv2.setRNGSeed(42)
def recognize(im):
 im=im.convert('RGBA');im.thumbnail((600,600)); a=np.array(im); rgb=a[:,:,:3]; smooth=cv2.bilateralFilter(rgb,7,20,5); lab=cv2.cvtColor(smooth,cv2.COLOR_RGB2LAB).astype(float); hsv=cv2.cvtColor(smooth,cv2.COLOR_RGB2HSV); m=a[:,:,3]>127
 if m.all():
  bg=np.median(np.concatenate([lab[0],lab[-1],lab[:,0],lab[:,-1]]),axis=0); near=np.linalg.norm(lab-bg,axis=2)<23; _,ids=cv2.connectedComponents(near.astype('uint8'),connectivity=4); edge=np.unique(np.r_[ids[0],ids[-1],ids[:,0],ids[:,-1]]);m=~np.isin(ids,edge[edge!=0])
 n,ids,stats,_=cv2.connectedComponentsWithStats(m.astype('uint8')); largest=max(stats[1:,4]); m=np.isin(ids,[i for i in range(1,n) if stats[i,4]>=max(5,largest*.001) and not ((stats[i,0]==0 or stats[i,1]==0 or stats[i,0]+stats[i,2]==m.shape[1] or stats[i,1]+stats[i,3]==m.shape[0]) and stats[i,4]<largest*.035)])
 holes=binary_fill_holes(m)&~m; n,ids,stats,_=cv2.connectedComponentsWithStats(holes.astype('uint8'))
 for i in range(1,n):
  if stats[i,4]<max(5,largest*.0008):m[ids==i]=True
 y,x=np.where(m); sl=np.s_[y.min():y.max()+1,x.min():x.max()+1]; a=a[sl];m=m[sl];lab=lab[sl];hsv=hsv[sl];smooth=smooth[sl]
 candidates=[]
 for mode in ['lab','hue']:
  white=m&(hsv[:,:,1]<45)&(hsv[:,:,2]>165); active=m&~white; f=lab[active].astype('float32'); h=hsv[active].astype(float); angle=h[:,0]*np.pi/90
  if mode=='hue': f=np.column_stack([np.cos(angle)*h[:,1]*.65,np.sin(angle)*h[:,1]*.65,h[:,2]*.25]).astype('float32')
  for k in [1,2,3]:
   _,l,c=cv2.kmeans(f,k,None,(3,35,.2),2,cv2.KMEANS_PP_CENTERS); labels=np.zeros(m.shape,np.uint8); labels[active]=l.ravel()+1; colors=np.vstack([BASE,[np.median(smooth[active][l.ravel()==i],axis=0) for i in range(k)]])
   candidates.append((mode+str(k),m,labels,colors))
 try:
  aa,mm,ll,cc=segment(Image.fromarray(a),3,True)
  if mm.shape==m.shape:candidates.append(('historical_region_highlight',mm,ll,cc))
 except Exception:pass
 # Score against source in Lab, with explicit foreground and fragmentation penalties.
 results=[]
 for name,mm,ll,cc in candidates:
  ll=ll.copy();cc=np.clip(cc,0,255).astype('uint8'); valid=mm&(ll>=0); pred=np.zeros((*m.shape,3),np.uint8);pred[valid]=cc[ll[valid]]; pl=cv2.cvtColor(pred,cv2.COLOR_RGB2LAB).astype(float); overlap=m&valid; iou=overlap.sum()/max(1,(m|valid).sum()); err=np.linalg.norm(pl[overlap]-lab[overlap],axis=1).mean(); fragments=0
  for i in range(len(cc)):
   n,_,st,_=cv2.connectedComponentsWithStats((valid&(ll==i)).astype('uint8'));fragments+=sum(st[1:,4]<max(8,m.sum()*.001))
  score=100*iou-err*.65-min(fragments,100)*.15-(len(cc)-1)*2
  results.append((float(score),name,valid,ll,cc,float(iou),float(err),int(fragments)))
 return a,m,sorted(results,key=lambda q:q[0],reverse=True)
def safe_partition(mm,ll,cc,pitch):
 try: return partition(mm,ll,cc,pitch)
 except Exception: 
  g,r,_=raster_partition(mm,ll,pitch,len(cc));return g,[r[i] for i in range(len(cc))]
def render(parts,colors,shape,pitch):
 scale=18; W,H=[round(v*pitch*scale) for v in shape[::-1]]; im=Image.new('RGB',(W+20,H+20),'#f5f5f5')
 for q,c in zip(parts,colors):
  for p in ([q] if q.geom_type=='Polygon' else getattr(q,'geoms',[])):
   if p.geom_type!='Polygon' or p.is_empty:continue
   mask=Image.new('L',im.size);d=ImageDraw.Draw(mask); coords=lambda r:[(10+x*scale,10-y*scale) for x,y in r.coords];d.polygon(coords(p.exterior),fill=255)
   for r in p.interiors:d.polygon(coords(r),fill=0)
   im.paste(tuple(map(int,c)),(0,0,*im.size),mask)
 return im
