from run4 import *
from shapely import make_valid
from shapely.geometry import Polygon
from scipy.ndimage import median_filter
import hashlib

def semantic_hint(rgb,mask):
 h,s,v=cv2.cvtColor(rgb,cv2.COLOR_RGB2HSV).transpose(2,0,1); groups=np.where(s<40,np.where(v<100,0,np.where(v>185,2,1)),3+(h.astype(int)+7)//15); return groups

def clean_geom(g):
 g=make_valid(g); return unary_union([p for p in ([g] if g.geom_type=='Polygon' else getattr(g,'geoms',[])) if p.geom_type=='Polygon'])

def candidate(im):
 a,m,rs=recognize(im); rgb=a[:,:,:3]; smooth=cv2.bilateralFilter(rgb,5,24,3); lab=cv2.cvtColor(smooth,cv2.COLOR_RGB2LAB).astype(float); groups=semantic_hint(smooth,m); pool=[]
 for k in range(2,7):
  cv2.setRNGSeed(42); _,l,_=cv2.kmeans(lab[m].astype('float32'),k,None,(3,25,.2),1,cv2.KMEANS_PP_CENTERS); ll=np.full(m.shape,-1,int);ll[m]=l.ravel();pool.append(('lab'+str(k),ll))
 ll=np.full(m.shape,-1,int); active=[i for i in np.unique(groups[m]) if (m&(groups==i)).sum()>=max(4,m.sum()*.008)];
 if active:
  centers=np.array([np.median(lab[m&(groups==i)],axis=0) for i in active]);ll[m]=np.argmin(((lab[m,None,:]-centers[None,:,:])**2).sum(2),axis=1);pool.append(('semantic_proxy',ll))
 for r in rs[:2]:
  if r[2].shape==m.shape:pool.append((r[1],np.where(m,r[3],-1)))
 ranked=[]
 for name,ll in pool:
  if np.any(ll[m]<0):continue
  ids=np.unique(ll[m]);ll=np.searchsorted(ids,ll);ll[~m]=-1; cc=np.array([np.median(rgb[m&(ll==i)],axis=0) for i in range(len(ids))],dtype=np.uint8); pal=cv2.cvtColor(cc[None],cv2.COLOR_RGB2LAB)[0].astype(float); err=float(np.linalg.norm(lab[m]-pal[ll[m]],axis=1).mean()); pg=semantic_hint(cc[None],np.ones((1,len(cc)),bool))[0]; recalls=[float((pg[ll[m&(groups==i)]]==i).mean()) for i in active]; score=100-err-15*(1-min(recalls or [1]))-len(cc)*1.2;ranked.append((score,name,ll,cc,err,min(recalls or [1])))
 results=[]; pitch=30.83/max(m.shape)
 for score,name,ll,cc,err,sem in sorted(ranked,key=lambda x:x[0],reverse=True)[:2]:
  for route,fit in [('mixed',mixed.fit_ring),('legacy',legacy)]:
   vector.ring_curve=fit
   try:g,parts=vector.partition(m,ll,cc,pitch);parts=[clean_geom(p) for p in parts];g=clean_geom(g)
   except Exception:
    try:g,parts=safe_partition(m,ll,cc,pitch);parts=[clean_geom(p) for p in parts];g=clean_geom(g);route+='-fallback'
    except Exception as e:results.append((dict(error=str(e),route=route,gate=False,score=-1e9),None,None,None,None));continue
   pred=raster(parts,m.shape,pitch); fg=pred>=0; ov=fg&m;iou=float(ov.sum()/max(1,(fg|m).sum())); agree=float((pred[ov]==ll[ov]).mean()) if ov.any() else 0;recall=min(float(((pred==i)&(ll==i)).sum()/max(1,(ll==i).sum())) for i in range(len(cc)));gap=float(g.symmetric_difference(unary_union(parts)).area); gate=iou>=.95 and agree>=.94 and recall>=.85 and sem>=.65 and gap<1e-5 and all(p.is_valid for p in parts); r=dict(route=name+'_'+route,iou=iou,agreement=agree,min_recall=recall,semantic_proxy_recall=sem,lab_error=err,gap=gap,gate=bool(gate),score=score-100*(1-iou)-80*(1-agree));results.append((r,parts,cc,m.shape,pitch))
 good=[r for r in results if r[0]['gate']];return max(good or results,key=lambda r:r[0]['score']),[r[0] for r in results]
# Reuse the historical runner, but keep its output experimental; baseline is never overwritten.
import run4
run4.process=candidate
if __name__=='__main__':run4.main()
