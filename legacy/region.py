import cv2,numpy as np,itertools
from scipy.ndimage import distance_transform_edt, binary_fill_holes, label
BASE=np.array([242,242,232])
def segment(im,k=3,remove=True):
 im=im.convert('RGBA');im.thumbnail((2048,2048));a=np.array(im);rgb=a[:,:,:3];s=cv2.bilateralFilter(rgb,7,18,4);lab=cv2.cvtColor(s,cv2.COLOR_RGB2LAB).astype(float);mask=a[:,:,3]>127
 if remove and mask.all():
  bg=np.median(np.concatenate([lab[0],lab[-1],lab[:,0],lab[:,-1]]),axis=0);mask=np.linalg.norm(lab-bg,axis=2)>23
 n,cc,stats,_=cv2.connectedComponentsWithStats(mask.astype('uint8'));ids=[i for i in range(1,n) if stats[i,4]>max(12,mask.sum()*.008) and not ((stats[i,0]==0 or stats[i,1]==0 or stats[i,0]+stats[i,2]==mask.shape[1] or stats[i,1]+stats[i,3]==mask.shape[0]) and stats[i,4]<max(stats[1:,4])*.035)];mask=np.isin(cc,ids)
 if not mask.any():raise ValueError('No foreground detected')
 # Fill only small enclosed background artifacts, preserving intentional negative space.
 holes=binary_fill_holes(mask)&~mask
 hc,hn=label(holes)
 for j in range(1,hn+1):
  q=hc==j
  if q.sum() <= max(12,mask.sum()*.004):mask[q]=True
 n,cc,stats,_=cv2.connectedComponentsWithStats(mask.astype('uint8'));ids=list(range(1,n))
 regions=[];colors=[]
 for i in ids:
  m=cc==i; feat=lab[m].astype('float32');cv2.setRNGSeed(42)
  _,l,c=cv2.kmeans(feat,2,None,(3,50,.1),3,cv2.KMEANS_PP_CENTERS)
  # Distinguish a hard chromatic/luminance boundary from a smooth gradient.
  dist=np.linalg.norm(c[0]-c[1]);r=np.zeros(mask.shape,np.uint8);r[m]=l.ravel()==1
  r=cv2.medianBlur(r,5).astype(bool)&m
  edge=cv2.dilate(r.astype('uint8'),np.ones((3,3),np.uint8)).astype(bool)&~r&m
  inner=cv2.erode(m.astype('uint8'),np.ones((5,5),np.uint8)).astype(bool);edge &=inner
  gx=cv2.Sobel(lab,cv2.CV_64F,1,0,ksize=3);gy=cv2.Sobel(lab,cv2.CV_64F,0,1,ksize=3);grad=np.sqrt((gx*gx+gy*gy).sum(2))/8
  hard=edge.any() and np.median(grad[edge])>max(2.8,dist*.065)
  if dist>10 and hard and min(r.sum(),(m&~r).sum())>.08*m.sum():
   for q in [r,m&~r]:regions.append(q);colors.append(np.median(s[q],axis=0))
  else:regions.append(m);colors.append(np.median(s[m],axis=0))
 colors=np.array(colors);weights=np.array([r.sum() for r in regions]);cl=cv2.cvtColor(colors.astype('uint8')[None,:,:],cv2.COLOR_RGB2LAB)[0].astype(float);dist=((cl[:,None]-cl[None,:])**2).sum(2);candidates=[]
 for i in np.argsort(-weights):
  if not candidates or min(dist[i,j] for j in candidates)>64:candidates.append(i)
 q=min(itertools.combinations(candidates,min(k,len(candidates))),key=lambda q:(dist[:,q].min(1)*weights).sum());centers=colors[list(q)];labels=np.full(mask.shape,-1,int)
 for r,j in zip(regions,np.argmin(dist[:,q],axis=1)):labels[r]=j
 y,x=np.where(mask);sl=np.s_[y.min():y.max()+1,x.min():x.max()+1];
 from highlight import refine
 m,l,c=refine(a[sl],mask[sl].copy(),labels[sl],centers)
 return a[sl],m,l,c
