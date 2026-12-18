from PIL import Image
import numpy as np
from scipy.ndimage import binary_fill_holes
def crop_reference(im):
 im=im.convert('RGBA');im.thumbnail((2048,2048),Image.Resampling.LANCZOS)
 a=np.array(im)
 alpha=a[:,:,3]
 # A transparent background is authoritative; otherwise use consistent corner colors.
 if np.mean(alpha<64)>.005:
  fg=alpha>64; transparent=True
 else:
  corners=np.array([a[0,0,:3],a[0,-1,:3],a[-1,0,:3],a[-1,-1,:3]],dtype=np.int16)
  bg=np.median(corners,axis=0)
  if np.max(np.abs(corners-bg))>25: raise ValueError('uncertain_background')
  fg=binary_fill_holes(np.max(np.abs(a[:,:,:3].astype(np.int16)-bg),axis=2)>25);transparent=False
 if not fg.any():raise ValueError('empty_design')
 yy,xx=np.where(fg); box=(int(xx.min()),int(yy.min()),int(xx.max()+1),int(yy.max()+1))
 im=im.crop(box).convert('RGBA')
 mask=Image.fromarray(fg[box[1]:box[3],box[0]:box[2]].astype(np.uint8)*255)
 return im,mask
