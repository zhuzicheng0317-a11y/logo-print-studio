import cv2,numpy as np,shapely, trimesh
from PIL import Image,ImageDraw
from shapely.geometry import Polygon,box,LineString,Point
from shapely.ops import unary_union,nearest_points
from quality165 import widths
from vector import polygons
from app import extrude
from joint import layered
BASE=np.array([242,242,232])
def prepare(im,width=30.83,k=3,remove=True,fill_white='auto'):
 im=im.convert('RGBA'); exact=np.array(im); palette=np.unique(exact[exact[:,:,3]>128,:3],axis=0); discrete=1<=len(palette)<=k+1;
 if discrete:
  im=im.crop(im.getbbox())
 else: pass
 a=np.array(im); rgb=a[:,:,:3].copy(); mask=a[:,:,3]>128
 if mask.all() and remove:
  bg=np.median(np.concatenate([rgb[0],rgb[-1],rgb[:,0],rgb[:,-1]]),axis=0);candidate=np.linalg.norm(rgb.astype(float)-bg,axis=2)<=35
  _, bg_ids=cv2.connectedComponents(candidate.astype("uint8"), connectivity=4)
  edge_ids=np.unique(np.concatenate([bg_ids[0],bg_ids[-1],bg_ids[:,0],bg_ids[:,-1]])); edge_ids=edge_ids[edge_ids!=0]
  mask=~np.isin(bg_ids,edge_ids)
 n,ids,stats,_=cv2.connectedComponentsWithStats(mask.astype('uint8'),8)
 largest=max(stats[1:,4],default=0); H,W=mask.shape
 keep=[]
 for i in range(1,n):
  x,y,w,h,area=stats[i]; edge=x<=1 or y<=1 or x+w>=W-1 or y+h>=H-1
  if area>=max(8,largest*.001) and not (edge and area<largest*.035):keep.append(i)
 mask=np.isin(ids,keep)
 from whitefill import restore
 original_mask=mask.copy()
 mask=restore(rgb,mask,a[:,:,3],fill_white)
 protected_white=mask&~original_mask
 # Restore tiny enclosed texture defects only; retain intentional negative space.
 inv=(~mask).astype('uint8'); nn,ii,ss,_=cv2.connectedComponentsWithStats(inv,8)
 for j in range(1,nn):
  x,y,w,h,area=ss[j]
  if x>0 and y>0 and x+w<W and y+h<H and area<=max(3,largest*.0008):mask[ii==j]=True
 if not mask.any():raise ValueError('无前景')
 y,x=np.where(mask); sl=np.s_[y.min():y.max()+1,x.min():x.max()+1];rgb=rgb[sl];mask=mask[sl];protected_white=protected_white[sl]; pitch=width/max(mask.shape)
 if discrete:
  colors=[BASE]; labels=np.zeros(mask.shape,np.uint8)
  for color in palette:
   if np.linalg.norm(color.astype(float)-BASE)<25:continue
   colors.append(color);labels[mask & np.all(rgb==color,axis=2)]=len(colors)-1
  if len(colors)<=k+1:
   from unified import partition
   g,regions,labels=partition(mask,labels,pitch,len(colors))
   return g,regions,colors,widths(mask,labels,pitch,len(colors))
 smooth=cv2.bilateralFilter(cv2.medianBlur(rgb,3),7,18,5); lab=cv2.cvtColor(smooth,cv2.COLOR_RGB2LAB).astype('float32'); hsv=cv2.cvtColor(smooth,cv2.COLOR_RGB2HSV); white=mask&(hsv[:,:,1]<45)&(hsv[:,:,2]>165); white|=protected_white; active=mask&~white
 labels=np.zeros(mask.shape,np.uint8); colors=[BASE]
 if active.any():
  f=lab[active]; cv2.setRNGSeed(42);
  # Avoid splitting nearly uniform grayscale regions into texture-derived colors.
  if np.quantile(hsv[:,:,1][active],.95)<35:
   vals=f[:,0]; hist=np.bincount(vals.astype(int),minlength=256).astype('float32'); hist=cv2.GaussianBlur(hist.reshape(1,-1),(9,1),1.5).ravel()
   from scipy.signal import find_peaks
   peaks,_=find_peaks(hist,distance=12,prominence=max(hist)*.12); k=min(k,max(1,len(peaks)))
  _,l,c=cv2.kmeans(f,min(k,len(np.unique(f,axis=0))),None,(3,40,.2),2,cv2.KMEANS_PP_CENTERS)
  for j in range(len(c)):
   q=l.ravel()==j;colors.append(np.median(smooth[active][q],axis=0).astype(int))
  labels[active]=l.ravel()+1
 filtered=cv2.medianBlur(labels,3); interior=cv2.erode(mask.astype('uint8'),np.ones((3,3),np.uint8)).astype(bool); labels[interior]=filtered[interior]; labels[~mask]=0
 for i in range(len(colors)):
  n,ids,stats,_=cv2.connectedComponentsWithStats((mask&(labels==i)).astype('uint8'),8)
  for j in range(1,n):
   if stats[j,4]*pitch*pitch<.04:
    q=ids==j; ring=cv2.dilate(q.astype('uint8'),np.ones((3,3),np.uint8)).astype(bool)&mask&~q
    if ring.any():labels[q]=np.bincount(labels[ring]).argmax()
 labels[protected_white]=0
 # Two-tone geometric islands use shared fitted dividing lines.
 if not protected_white.any() and len(colors)==3 and np.quantile(hsv[:,:,1][active],.95)<35 and np.count_nonzero(mask&(labels==0))<mask.sum()*.05:
  zero=mask&(labels==0); from scipy.ndimage import distance_transform_edt
  inds=distance_transform_edt(~(mask&(labels>0)),return_distances=False,return_indices=True); labels[zero]=labels[tuple(inds[:,zero])]
  from unified import partition
  g,parts,labels=partition(mask,labels,pitch,len(colors))
  return g,parts,colors,widths(mask,labels,pitch,len(colors))
 from unified import partition
 g,regions,labels=partition(mask,labels,pitch,len(colors))
 return g,regions,colors,widths(mask,labels,pitch,len(colors))

def build(im,width=30.83,k=3,remove=True,thickness=.6,fill_white='auto'):
 return build_geometry(*prepare(im,width,k,remove,fill_white),width=width,thickness=thickness)
def build_geometry(g,r,c,w,width=30.83,thickness=.6,surface_meshes=None):
 from backing_reinforce import backing_footprints
 low,base,backing_report=backing_footprints(g)
 try:
  m=layered([low,base],[0,2.2,3.6])
  if not m.is_volume or len(m.split())!=1:
   raise ValueError("背板不是单一实体")
 except ValueError:
  if not backing_report["applied"]:
   raise
  # Preserve the proven geometry if a new reinforcement introduces an
  # invalid solid. Report the rollback visibly; never silently weaken it.
  low,base,legacy_report=backing_footprints(g,reinforce=False)
  m=layered([low,base],[0,2.2,3.6])
  if not m.is_volume or len(m.split())!=1:
   raise ValueError("原版背板也未通过单一水密实体检查。")
  backing_report={**legacy_report,"mode":"legacy_fallback","warning":"自动加固轮廓未通过网格检验，已回退原版背板；请检查薄弱连接。"}
 meshes=[('Logo backing','#F2F2E8',m)]
 for i,q in r.items():
  if q.is_empty or q.area<1e-8:continue
  if surface_meshes is None:
   m=extrude(q,3.6,thickness)
  else:
   m=surface_meshes[i].copy();m.vertices[:,2]=3.6+m.vertices[:,2]*thickness
  assert m.is_volume;meshes.append(('Logo color '+str(i),'#'+''.join('%02X'%v for v in c[i]),m))
 report={'backing_reinforcement':backing_report,'coverage_error_mm2':g.symmetric_difference(unary_union(list(r.values()))).area,'widths':w,'recommended_width_mm':round(width*max([1]+[.4/v['estimated_p10_width_mm'] for v in w if v['estimated_p10_width_mm']]),2),'colors':len(set(x[1] for x in meshes))};return meshes,report,g,r,c
