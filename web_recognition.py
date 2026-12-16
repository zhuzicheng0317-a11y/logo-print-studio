import base64,io
import numpy as np
from PIL import Image
import run as b
import run22 as r

def recognize(d):
 im=Image.open(io.BytesIO(base64.b64decode(d['image'].split(',')[-1])))
 from flatten import flatten
 im,flat_route=flatten(im)
 if im.width*im.height>12000000: raise ValueError('图片超过1200万像素')
 rgb,m=b.prep(im,d.get('fill_white','auto')) if d.get('remove',True) else (np.array(im.convert('RGB')),np.array(im.convert('RGBA'))[:,:,3]>127)
 h,w=m.shape
 _,route,l,c=min(b.candidates(rgb,m),key=lambda q:q[0]); best=b.svg_for(m,l,c); baseline=r.metrics(best,rgb,m); score=baseline['mean']; records=[]; selected=route
 l,c=r.candidate(rgb,m)
 for name in ['hue','highlight']:
  try:
   mask,labels,colors=(m,l,c) if name=='hue' else r.refine(rgb,m.copy(),l.copy(),c.copy())
   svg=b.svg_for(mask,labels,np.asarray(colors,np.uint8)); q=r.metrics(svg,rgb,m); ok=q['iou']>=baseline['iou']-.005 and q['local90']<=baseline['local90']+1 and q['mean']<score
   records.append(dict(route=name,eligible=bool(ok),**q))
   if ok: best=svg;score=q['mean'];selected=name
  except Exception as e: records.append(dict(route=name,error=str(e)))
 scale=2048/max(h,w); buf=io.BytesIO();b.render(best,round(w*scale),round(h*scale)).save(buf,format='PNG')
 return dict(preview='data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode(),svg=best,report=dict(selected=selected,baseline=baseline,candidates=records,source_size=im.size,crop_size=[w,h],status='manual_review'))
