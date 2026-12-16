import numpy as np,cv2,shapely
from shapely.geometry import box
from shapely.ops import unary_union
from scipy.ndimage import distance_transform_edt, maximum_filter

def partition(mask,labels,pitch,n):
 labels=labels.astype('uint8').copy()
 for i in range(n):
  count,ids,stats,_=cv2.connectedComponentsWithStats((mask&(labels==i)).astype('uint8'),8)
  for j in range(1,count):
   if stats[j,cv2.CC_STAT_AREA]*pitch*pitch<.008:
    q=ids==j; ring=cv2.dilate(q.astype('uint8'),np.ones((3,3),np.uint8)).astype(bool)&mask&~q
    if ring.any(): labels[q]=np.bincount(labels[ring],minlength=n).argmax()
 def geom(m):
  runs=[]
  for y,row in enumerate(m):
   e=np.flatnonzero(np.diff(np.r_[False,row,False].astype(int)));runs.extend(box(x*pitch,-(y+1)*pitch,b*pitch,-y*pitch) for x,b in zip(e[::2],e[1::2]))
  g=unary_union(runs); return shapely.set_precision(g.simplify(.025,preserve_topology=True),1e-5)
 g=geom(mask); remain=g; regions={}
 for i in reversed(range(1,n)):
  q=geom(mask&(labels==i)).intersection(remain,grid_size=1e-5) if False else shapely.intersection(geom(mask&(labels==i)),remain,grid_size=1e-5)
  regions[i]=q;remain=shapely.difference(remain,q,grid_size=1e-5)
 regions[0]=remain
 return g,regions,labels

def widths(mask,labels,pitch,n):
 out=[]
 for i in range(n):
  m=mask&(labels==i); d=distance_transform_edt(m)*pitch*2; ridge=m&(d>=maximum_filter(d,size=3)-1e-9); v=d[ridge];out.append(dict(color=i,estimated_p10_width_mm=round(float(np.percentile(v,10)),3) if len(v) else None))
 return out
