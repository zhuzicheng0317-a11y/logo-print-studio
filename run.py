import os, ctypes as C, ctypes.util, pathlib, json, time, sys, importlib.util
import numpy as np, cv2, cairosvg
from PIL import Image,ImageDraw
from scipy.ndimage import binary_fill_holes
from io import BytesIO
P=pathlib.Path(__file__).parent; O=P/'results';O.mkdir(exist_ok=True)
cv2.setNumThreads(1)
class Point(C.Structure): _fields_=[('x',C.c_double),('y',C.c_double)]
class Curve(C.Structure): _fields_=[('n',C.c_int),('tag',C.POINTER(C.c_int)),('c',C.POINTER(Point*3))]
class Path(C.Structure): pass
Path._fields_=[('area',C.c_int),('sign',C.c_int),('curve',Curve),('next',C.POINTER(Path)),('childlist',C.POINTER(Path)),('sibling',C.POINTER(Path)),('priv',C.c_void_p)]
class Bitmap(C.Structure): _fields_=[('w',C.c_int),('h',C.c_int),('dy',C.c_int),('map',C.POINTER(C.c_ulong))]
class State(C.Structure): _fields_=[('status',C.c_int),('plist',C.POINTER(Path)),('priv',C.c_void_p)]
lib=C.CDLL(os.environ.get('POTRACE_LIBRARY') or ctypes.util.find_library('potrace') or ('potrace.dll' if os.name=='nt' else 'libpotrace.so.0'));lib.potrace_param_default.restype=C.c_void_p;lib.potrace_trace.argtypes=[C.c_void_p,C.POINTER(Bitmap)];lib.potrace_trace.restype=C.POINTER(State);lib.potrace_state_free.argtypes=[C.POINTER(State)];lib.potrace_param_free.argtypes=[C.c_void_p]
def trace(mask):
 h,w=mask.shape; bits=C.sizeof(C.c_ulong)*8; dy=(w+bits-1)//bits; padded=np.pad(mask,((0,0),(0,dy*bits-w))); packed=np.packbits(padded,axis=1,bitorder='big'); words=np.ascontiguousarray(packed.view('>u'+str(bits//8)).astype('uint'+str(bits))); bm=Bitmap(w,h,dy,words.ctypes.data_as(C.POINTER(C.c_ulong))); par=lib.potrace_param_default(); st=lib.potrace_trace(par,C.byref(bm)); paths=[]
 def pt(p):return f'{p.x:.4f},{p.y:.4f}'
 try:
  if not st or st.contents.status:raise RuntimeError('Potrace failed')
  q=st.contents.plist
  while q:
   c=q.contents.curve; d='M'+pt(c.c[c.n-1][2]);
   for i in range(c.n):
    a,b,z=c.c[i];d+=(' L'+pt(b)+' L'+pt(z)) if c.tag[i]==2 else (' C'+pt(a)+' '+pt(b)+' '+pt(z))
   paths.append(d+' Z');q=q.contents.next
 finally:
  if st:lib.potrace_state_free(st)
  lib.potrace_param_free(par)
 return ' '.join(paths)
def prep(im,fill_white='auto'):
 a=np.array(im.convert('RGBA'));rgb=a[:,:,:3].copy();lab=cv2.cvtColor(rgb,cv2.COLOR_RGB2LAB).astype('float32');m=a[:,:,3]>127
 if m.all():
  bg=np.median(np.concatenate([lab[0],lab[-1],lab[:,0],lab[:,-1]]),axis=0);near=np.linalg.norm(lab-bg,axis=2)<23;_,ids=cv2.connectedComponents(near.astype('uint8'),connectivity=4);edge=np.unique(np.r_[ids[0],ids[-1],ids[:,0],ids[:,-1]]);m=~np.isin(ids,edge[edge!=0])
 n,ids,st,_=cv2.connectedComponentsWithStats(m.astype('uint8'));largest=max(st[1:,4]);m=np.isin(ids,[i for i in range(1,n) if st[i,4]>=max(4,largest*.0003) and not ((st[i,0]==0 or st[i,1]==0 or st[i,0]+st[i,2]==m.shape[1] or st[i,1]+st[i,3]==m.shape[0]) and st[i,4]<largest*.035)])
 from whitefill import restore
 m=restore(rgb,m,a[:,:,3],fill_white)
 y,x=np.where(m);s=np.s_[y.min():y.max()+1,x.min():x.max()+1];return rgb[s],m[s]
def candidates(rgb,m):
 smooth=cv2.bilateralFilter(rgb,5,20,3);lab=cv2.cvtColor(smooth,cv2.COLOR_RGB2LAB).astype('float32'); hsv=cv2.cvtColor(smooth,cv2.COLOR_RGB2HSV).astype('float32');h,s,v=hsv.transpose(2,0,1);ang=h*np.pi/90
 for mode,f in [('lab',lab),('hue',np.stack([v*.35,np.cos(ang)*s*.65,np.sin(ang)*s*.65],2))]:
  data=f[m]; sample=data[::max(1,len(data)//40000)]
  for k in range(2,7):
   cv2.setRNGSeed(42);_,_,cent=cv2.kmeans(sample,k,None,(3,30,.2),1,cv2.KMEANS_PP_CENTERS); ll=np.full(m.shape,-1,np.int16);ll[m]=np.argmin(((data[:,None]-cent)**2).sum(2),axis=1);cc=np.array([np.median(rgb[m&(ll==i)],axis=0) if (ll==i).any() else [0,0,0] for i in range(k)],np.uint8);pal=cv2.cvtColor(cc[None],cv2.COLOR_RGB2LAB)[0].astype(float);err=np.linalg.norm(lab[m]-pal[ll[m]],axis=1).mean();frag=0
   for i in range(k):
    _,_,st,_=cv2.connectedComponentsWithStats((ll==i).astype('uint8'));frag+=sum(st[1:,4]<max(5,m.sum()*.0002))
   yield float(err+k*2+min(frag,200)*.12),mode+str(k),ll,cc

def svg_for(m,ll,cc):
 h,w=m.shape; order=sorted(range(len(cc)),key=lambda i:-(ll==i).sum()); outline=trace(m); paths=[f'<path fill="#{bytes(cc[order[0]]).hex()}" fill-rule="evenodd" d="{outline}"/>']; remaining=m.copy()
 for i in order[:-1]:
  remaining=remaining&(ll!=i); j=order[order.index(i)+1];d=trace(remaining)
  if d:paths.append(f'<path fill="#{bytes(cc[j]).hex()}" fill-rule="evenodd" d="{d}"/>')
 return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}"><defs><clipPath id="outer"><path clip-rule="evenodd" d="{outline}"/></clipPath></defs><g clip-path="url(#outer)">'+''.join(paths)+'</g></svg>'
def render(svg,w,h):return Image.open(BytesIO(cairosvg.svg2png(bytestring=svg.encode(),output_width=w,output_height=h))).convert('RGBA')
def test(p):
 t=time.time(); im=Image.open(p);rgb,m=prep(im);h,w=m.shape;pool=sorted(candidates(rgb,m),key=lambda q:q[0]); score,route,ll,cc=pool[0];svg=svg_for(m,ll,cc);(O/(p.stem+'.svg')).write_text(svg);scale=2048/max(h,w);preview=render(svg,round(w*scale),round(h*scale));preview.save(O/(p.stem+'.png'));native=np.array(render(svg,w,h));fg=native[:,:,3]>127;iou=(fg&m).sum()/max(1,(fg|m).sum());pred=np.argmin(((native[:,:,:3].astype(float)[:,:,None]-cc.astype(float))**2).sum(3),axis=2);agree=(pred[m&fg]==ll[m&fg]).mean();rec=dict(sample=p.stem,source_size=im.size,crop_size=[w,h],route=route,palette=cc.tolist(),mask_iou=float(iou),label_agreement=float(agree),candidate_scores=[{'route':q[1],'score':q[0]} for q in pool],seconds=round(time.time()-t,2),release='manual review; historical baseline unchanged');print(rec['sample'],rec['mask_iou'],rec['label_agreement'],flush=True);return rec
if __name__=='__main__':
 report=[]
 for p in sorted((P/'sources').glob('*')):
  try:report.append(test(p))
  except Exception as e:report.append({'sample':p.stem,'error':str(e)})
  (P/'report.json').write_text(json.dumps(report,indent=2))
