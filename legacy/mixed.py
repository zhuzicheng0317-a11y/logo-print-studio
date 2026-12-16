import numpy as np, cv2
from scipy.ndimage import gaussian_filter1d
from shapely.geometry import Polygon
from scipy.interpolate import splprep,splev

def fit_ring(contour,pitch):
 p=contour.reshape(-1,2).astype(float); n=len(p)
 if n<12:return p*[pitch,-pitch]
 # Circle acceptance requires both radial accuracy and full angular coverage.
 x,y=p.T; c=np.linalg.lstsq(np.c_[2*x,2*y,np.ones(n)],x*x+y*y,rcond=None)[0][:2]; r=np.linalg.norm(p-c,axis=1); R=np.median(r)
 if R>8 and np.quantile(abs(r-R),.95)<max(.85,R*.012):
  t=np.linspace(0,2*np.pi,max(100,int(R*8)),endpoint=False); return (c+R*np.c_[np.cos(t),np.sin(t)])*[pitch,-pitch]
 # Locate corners using multiscale turning angles, then fit each interval independently.
 s=gaussian_filter1d(p,1.2,axis=0,mode='wrap'); k=max(3,min(10,n//20)); u=s-np.roll(s,k,axis=0); v=np.roll(s,-k,axis=0)-s
 angle=np.arccos(np.clip((u*v).sum(1)/np.maximum(1e-8,np.linalg.norm(u,axis=1)*np.linalg.norm(v,axis=1)),-1,1)); ids=[]
 for i in np.argsort(-angle):
  if angle[i]<.72:break
  if all(min(abs(i-j),n-abs(i-j))>2*k for j in ids):ids.append(int(i))
 if len(ids)<2:
  try:
   tck,_=splprep(np.vstack([s,s[0]]).T,s=n*.35,per=True); q=np.array(splev(np.linspace(0,1,max(n,100),endpoint=False),tck)).T
   return q*[pitch,-pitch]
  except ValueError:return p*[pitch,-pitch]
 ids=sorted(ids); out=[]
 def fit(q):
  d=q[-1]-q[0]; L=np.linalg.norm(d); t=np.r_[0,np.cumsum(np.linalg.norm(np.diff(q,axis=0),axis=1))];t=t/max(t[-1],1e-8)
  if len(q)<5 or L<2:return q
  residual=np.abs(np.cross(d,q-q[0]))/L
  if np.quantile(residual,.9)<.95:return q[[0,-1]]
  a=3*(1-t)**2*t;b=3*(1-t)*t*t; base=(1-t)[:,None]**3*q[0]+t[:,None]**3*q[-1]; controls=np.linalg.lstsq(np.c_[a,b],q-base,rcond=None)[0]; pred=base+a[:,None]*controls[0]+b[:,None]*controls[1]; err=np.linalg.norm(pred-q,axis=1)
  if err.max()>1.6 and len(q)>10:
   j=int(np.clip(err.argmax(),4,len(q)-5));return np.vstack([fit(q[:j+1])[:-1],fit(q[j:])])
  t=np.linspace(0,1,max(12,len(q)));return (1-t)[:,None]**3*q[0]+3*((1-t)**2*t)[:,None]*controls[0]+3*((1-t)*t*t)[:,None]*controls[1]+t[:,None]**3*q[-1]
 for i,j in zip(ids,ids[1:]+[ids[0]+n]):out.extend(fit(s[np.arange(i,j+1)%n])[:-1])
 q=np.array(out); a=Polygon(p).buffer(0); b=Polygon(q)
 if not b.is_valid or a.area==0 or a.symmetric_difference(b).area/a.area>.06:return p*[pitch,-pitch]
 return q*[pitch,-pitch]
