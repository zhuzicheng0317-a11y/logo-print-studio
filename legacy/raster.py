import cv2,numpy as np
def raster(parts,shape,pitch):
 pred=np.full(shape,-1,np.int16)
 for i,part in enumerate(parts):
  for p in ([part] if part.geom_type=='Polygon' else getattr(part,'geoms',[])):
   if p.geom_type!='Polygon' or p.is_empty:continue
   q=np.zeros(shape,np.uint8); pts=lambda r:np.round(np.array(r.coords)*[1/pitch,-1/pitch]).astype(np.int32);cv2.fillPoly(q,[pts(p.exterior)],1)
   for r in p.interiors:cv2.fillPoly(q,[pts(r)],0)
   pred[q>0]=i
 return pred
