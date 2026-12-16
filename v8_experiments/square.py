import sys
sys.path.insert(0,'/mnt/data/flat_v7')
import cv2,numpy as np,json
from PIL import Image
from run171 import run
from unified import svg
from run import render
from pathlib import Path
p=Path('/mnt/data/flat_v8_square'); a=np.array(Image.open('/mnt/data/image(20261216-071757).webp').convert('RGB')); hsv=cv2.cvtColor(a,cv2.COLOR_RGB2HSV); sat=hsv[:,:,1]; val=hsv[:,:,2]; m=(sat>65)&(val>70); pts=np.column_stack(np.where(m)[::-1]).astype('int32'); hull=cv2.convexHull(pts); core=np.zeros(m.shape,np.uint8);cv2.fillConvexPoly(core,hull,1); inner=cv2.erode(core,np.ones((31,31),np.uint8)); white=(inner>0)&(sat<45)&(val>220); n,l,stats,_=cv2.connectedComponentsWithStats(white.astype('uint8')); white=np.isin(l,[i for i in range(1,n) if stats[i,4]>50]); out=np.zeros((*m.shape,4),np.uint8);out[core>0]=[207,51,126,255];out[white]=[245,245,235,255]; flat=Image.fromarray(out);flat.save(p/'flat.png'); data,_,report,g,regions,c=run(flat,k=2); master=svg(g,regions,c);(p/'logo.svg').write_text(master); X,Y=g.bounds[2:]; xx,yy=g.bounds[:2];s=2048/max(X-xx,Y-yy);render(master,round((X-xx)*s),round((Y-yy)*s)).save(p/'preview.png');(p/'logo.3mf').write_bytes(data);(p/'report.json').write_text(json.dumps(report,indent=2));print(report)
