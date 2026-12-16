import sys,cv2,numpy as np,json
sys.path.insert(0,'/mnt/data/flat_v7')
from PIL import Image
from run171 import run
from unified import svg
from run import render
from pathlib import Path
p=Path('/mnt/data/flat_v8_perspective'); a=np.array(Image.open('/mnt/data/image(20261216-071901).webp').convert('RGB')); hsv=cv2.cvtColor(a,cv2.COLOR_RGB2HSV); h,s,v=cv2.split(hsv); m=((h>35)&(h<90)&(s>100)&(v>35)).astype('uint8'); cs,_=cv2.findContours(m,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_NONE); c=max(cs,key=cv2.contourArea); e=cv2.fitEllipse(c); print(e,flush=True)
# rectify projected face using fitted ellipse; white handset extracted from original pixels
(cx,cy),(w,h),ang=e; R=cv2.getRotationMatrix2D((cx,cy),ang,1); b=cv2.warpAffine(a,R,(a.shape[1],a.shape[0])); hsv2=cv2.cvtColor(b,cv2.COLOR_RGB2HSV); _,ss,vv=cv2.split(hsv2); yy,xx=np.indices(ss.shape); d=((xx-cx)/(w/2))**2+((yy-cy)/(h/2))**2; mask=((d<.91)&(ss<85)&(vv>120)).astype('uint8'); n,l,st,_=cv2.connectedComponentsWithStats(mask); i=1+np.argmax(st[1:,4]); mask=(l==i).astype('uint8'); mask=cv2.morphologyEx(mask,cv2.MORPH_CLOSE,np.ones((5,5),np.uint8)); M=np.array([[260/w,0,200-cx*260/w],[0,260/h,200-cy*260/h]],float); phone=cv2.warpAffine(mask,M,(400,400),flags=cv2.INTER_NEAREST); out=np.zeros((400,400,4),np.uint8); outer=np.zeros((400,400),np.uint8); cv2.circle(outer,(200,200),151,1,-1); cv2.fillConvexPoly(outer,np.array([[79,277],[62,345],[140,325]],np.int32),1); out[outer>0]=[245,245,235,255]; cv2.circle(out,(200,200),130,(42,183,54,255),-1); out[phone>0]=[245,245,235,255]; flat=Image.fromarray(out);flat.save(p/'flat.png'); data,_,report,g,regions,c=run(flat,k=2); master=svg(g,regions,c);(p/'logo.svg').write_text(master); X,Y=g.bounds[2:]; xx,yy=g.bounds[:2];scale=2048/max(X-xx,Y-yy);render(master,round((X-xx)*scale),round((Y-yy)*scale)).save(p/'preview.png');(p/'logo.3mf').write_bytes(data);(p/'report.json').write_text(json.dumps(report,indent=2));print(report)
