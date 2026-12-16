import cv2,numpy as np

def restore(rgb,mask,alpha=None,enabled=False):
    if not enabled or not mask.any(): return mask
    y,x=np.where(mask); hull=cv2.convexHull(np.column_stack((x,y)).astype(np.int32))
    inside=np.zeros(mask.shape,np.uint8);cv2.fillConvexPoly(inside,hull,1)
    # Recover circular silhouettes only when hull vertices support a circle.
    pts=hull.reshape(-1,2).astype(float)
    if len(pts)>=12:
        center=pts.mean(0); q=pts-center
        sol=np.linalg.lstsq(np.c_[2*q,np.ones(len(q))],(q*q).sum(1),rcond=None)[0]
        cx,cy=center+sol[:2]; radius=np.sqrt(max(0,sol[2]+(sol[:2]**2).sum()))
        err=np.abs(np.hypot(pts[:,0]-cx,pts[:,1]-cy)-radius)
        if radius>0 and np.quantile(err,.9)<.015*radius and mask.sum()/(np.pi*radius**2)>.55:
            yy,xx=np.ogrid[:mask.shape[0],:mask.shape[1]]
            inside=((xx-cx)**2+(yy-cy)**2<=radius**2).astype(np.uint8)|inside
    hsv=cv2.cvtColor(rgb,cv2.COLOR_RGB2HSV)
    white=(hsv[:,:,1]<45)&(hsv[:,:,2]>165)
    transparent=(alpha<=128) if alpha is not None else np.zeros_like(mask)
    added=inside.astype(bool)&~mask&(white|transparent)
    rgb[added]=[242,242,232]
    return mask|added

# Auto mode: only infer missing white where a well-supported circular
# silhouette has multiple substantial coloured islands. Never fill arbitrary hulls.
_manual_restore=restore
def restore(rgb,mask,alpha=None,enabled='auto'):
    if enabled is True or enabled=='force': return _manual_restore(rgb,mask,alpha,True)
    if enabled is False or enabled=='off' or not mask.any(): return mask
    y,x=np.where(mask); hull=cv2.convexHull(np.column_stack((x,y)).astype(np.int32)).reshape(-1,2).astype(float)
    if len(hull)<12:return mask
    center=hull.mean(0);q=hull-center
    sol=np.linalg.lstsq(np.c_[2*q,np.ones(len(q))],(q*q).sum(1),rcond=None)[0]
    cx,cy=center+sol[:2];r=np.sqrt(max(0,sol[2]+(sol[:2]**2).sum()))
    if r<8:return mask
    err=np.abs(np.hypot(hull[:,0]-cx,hull[:,1]-cy)-r)
    if np.quantile(err,.9)>.025*r or mask.sum()/(np.pi*r*r)<.55:return mask
    n,ids,stats,_=cv2.connectedComponentsWithStats(mask.astype('uint8'),8)
    substantial=[i for i in range(1,n) if stats[i,4]>.12*mask.sum()]
    if len(substantial)!=2:return mask
    hsv=cv2.cvtColor(rgb,cv2.COLOR_RGB2HSV)
    hues=[np.median(hsv[:,:,0][ids==i]) for i in substantial]
    if min(abs(hues[0]-hues[1]),180-abs(hues[0]-hues[1]))<15:return mask
    yy,xx=np.ogrid[:mask.shape[0],:mask.shape[1]]
    disk=(xx-cx)**2+(yy-cy)**2<=r*r
    white=(hsv[:,:,1]<45)&(hsv[:,:,2]>165)
    transparent=alpha<=128 if alpha is not None else np.zeros_like(mask)
    added=disk&~mask&(white|transparent)
    rgb[added]=[242,242,232]
    return mask|added

# V4: production policy, fill every enclosed background component.
_previous_auto = restore
def enclosed(mask):
    from scipy.ndimage import binary_fill_holes
    return binary_fill_holes(mask, structure=np.array([[0,1,0],[1,1,1],[0,1,0]],bool)) & ~mask

def restore(rgb,mask,alpha=None,enabled='auto'):
    if enabled is False or enabled=='off': return mask
    holes=enclosed(mask)
    rgb[holes]=[242,242,232]
    filled=mask|holes
    return _previous_auto(rgb,filled,alpha,enabled)
