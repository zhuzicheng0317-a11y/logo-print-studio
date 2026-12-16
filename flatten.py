import cv2,numpy as np
from PIL import Image
from scipy.ndimage import binary_fill_holes

def flatten(im):
 a=np.array(im.convert('RGBA')); rgb=a[:,:,:3].copy(); m=a[:,:,3]>128
 if m.all() or not m.any():return im.convert('RGBA'), 'unchanged'
 y,x=np.where(m); cx=(x.min()+x.max())/2;cy=(y.min()+y.max())/2; R=(x.max()-x.min()+1)/2
 yy,xx=np.indices(m.shape); r=np.hypot(xx-cx,yy-cy)/R
 hsv=cv2.cvtColor(rgb,cv2.COLOR_RGB2HSV); sat=hsv[:,:,1]; val=hsv[:,:,2]; chrom=rgb.max(2).astype(float)-rgb.min(2)
 # Generic circular metallic badge: dark annulus with bright lettering, chromatic interior, neutral rim.
 if abs((y.max()-y.min()+1)/(2*R)-1)<.04 and (m.sum()/(np.pi*R*R))>.94:
  bins=np.arange(.35,.996,.005); dark=np.array([np.mean(val[m&(abs(r-t)<.004)]<115) for t in bins]); colorful=np.array([np.mean(chrom[m&(abs(r-t)<.004)]>45) for t in bins]);
  inner=np.where((bins>.45)&(bins<.8)&(dark>.55))[0]; outer=np.where((bins>.8)&(dark>.55))[0]
  if len(inner) and len(outer) and np.mean(colorful[bins<.5])>.15 and np.mean(dark[(bins>.72)&(bins<.9)])>.55:
   ri=bins[inner[0]]; ro=bins[outer[-1]]+.005
   if ro-ri>.15 and ro<.985:
    out=rgb.copy(); ring=m&(r>=ri)&(r<ro); out[ring]=[20,20,20]; out[ring&(val>175)&(chrom<35)]=[242,242,232]; out[m&(r>=ro)]=[165,165,165]
    core=m&(r<ri); blue=core&(chrom>40)&(sat>65); neutral=core&~blue; out[neutral]=[242,242,232];out[core&(val<95)&(chrom<45)]=[20,20,20];
    if blue.any():out[blue]=np.median(rgb[blue],axis=0).astype('uint8')
    a[:,:,:3]=out;return Image.fromarray(a),'radial metallic badge'
 return im.convert('RGBA'),'unchanged (no confident metallic pattern)'
