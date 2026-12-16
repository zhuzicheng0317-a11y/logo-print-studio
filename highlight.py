import cv2,numpy as np
from scipy.interpolate import splprep,splev
from scipy.ndimage import binary_fill_holes

def refine(a,mask,labels,centers):
    n,cc,stats,_=cv2.connectedComponentsWithStats(mask.astype('uint8'))
    # Only reconstruct highlight ribbons for separated, chromatic gradient islands.
    rgb=a[:,:,:3]; hsv=cv2.cvtColor(rgb,cv2.COLOR_RGB2HSV); out=labels.copy(); white=len(centers); added=False
    for j in range(1,n):
        m=cc==j
        if m.sum()<100 or np.median(hsv[:,:,1][m])<65:continue
        if n<4:continue
        hue=hsv[:,:,0][m]; sat=hsv[:,:,1].astype(float); val=hsv[:,:,2].astype(float)
        if np.std(val[m])<10:continue
        m=binary_fill_holes(m); mask|=m
        vals=labels[m]; vals=vals[vals>=0]; main=np.bincount(vals).argmax();out[m]=main
        # Principal axis slices: locate bright, relatively desaturated ridge within each slice.
        yy,xx=np.where(m); pts=np.column_stack([xx,yy]); center=pts.mean(0); _,_,v=np.linalg.svd(pts-center,full_matrices=False); axis=v[0]; u=(pts-center)@axis; lo,hi=np.quantile(u,[.04,.96]); ridge=[]
        score=val[yy,xx]-.65*sat[yy,xx]
        for t in np.linspace(lo,hi,26):
            ix=np.where(abs(u-t)<(hi-lo)/24)[0]
            if len(ix)<5:continue
            best=ix[score[ix]>=np.quantile(score[ix],.88)];ridge.append(np.average(pts[best],axis=0))
        if len(ridge)<8:continue
        try:
            q=np.array(ridge); tck,_=splprep(q.T,s=len(q)*(max(mask.shape)*.012)**2,k=3); t=np.linspace(0,1,150); path=np.array(splev(t,tck)).T; tang=np.array(splev(t,tck,der=1)).T; normal=np.column_stack([-tang[:,1],tang[:,0]])/np.maximum(np.linalg.norm(tang,axis=1)[:,None],1e-6); w=max(mask.shape)*.012*(.35+.65*np.sin(np.pi*t)**.6); poly=np.vstack([path+normal*w[:,None],(path-normal*w[:,None])[::-1]]); r=np.zeros(mask.shape,np.uint8);cv2.fillPoly(r,[np.round(poly).astype(np.int32)],1);r=(r>0)&m;out[r]=white;added=True
        except ValueError:pass
    return mask,out,np.vstack([centers,[242,242,232]]) if added else centers

_original_refine=refine
def refine(a,mask,labels,centers):
    # Repair missing ribbons only when rotational correspondence is strong.
    mask,out,colors=_original_refine(a,mask,labels,centers)
    if len(colors)==len(centers):return mask,out,colors
    white=len(colors)-1
    n,cc,stats,cent=cv2.connectedComponentsWithStats(mask.astype('uint8'))
    for j in range(1,n):
        m=cc==j; filled=binary_fill_holes(m)
        # Only use template evidence for matching gradient islands.
        if (out[m]==white).sum()>.025*m.sum():continue
        best=None
        for i in range(1,n):
            src=cc==i; ribbon=(out==white)&src
            if ribbon.sum()<.06*src.sum():continue
            for angle in [0,90,180,270]:
                M=cv2.getRotationMatrix2D(tuple(cent[i]),angle,1.0);M[:,2]+=cent[j]-cent[i]
                warp=lambda q:cv2.warpAffine(q.astype('uint8'),M,(mask.shape[1],mask.shape[0]),flags=cv2.INTER_NEAREST)>0
                p=warp(src); score=(p&filled).sum()/max(1,(p|filled).sum())
                if best is None or score>best[0]:best=(score,warp(ribbon))
        if best and best[0]>.88:
            main=np.bincount(out[m][out[m]>=0]).argmax();mask|=filled;out[filled]=main;out[best[1]&filled]=white
    return mask,out,colors
