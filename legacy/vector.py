import numpy as np, cv2
from shapely.geometry import Polygon
from shapely.ops import unary_union, split
from shapely.geometry import LineString
import shapely
from PIL import Image, ImageDraw

def ring_curve(contour,pitch):
    raw=contour.reshape(-1,2).astype(float)
    # Classify long straight runs by their residual to a chord, not by pixel steps.
    coarse=cv2.approxPolyDP(contour,max(2.0,.32/pitch),True).reshape(-1,2).astype(float)
    if 3<=len(coarse)<=12:
        ids=[int(np.argmin(np.linalg.norm(raw-v,axis=1))) for v in coarse]
        lines=[]; good=True
        for i,j in zip(ids,ids[1:]+ids[:1]):
            q=raw[i:j+1] if j>i else np.concatenate([raw[i:],raw[:j+1]])
            if len(q)<2:good=False;break
            d=q[-1]-q[0]; length=np.linalg.norm(d)
            if length<3:good=False;break
            residual=np.abs((q[:,0]-q[0,0])*d[1]-(q[:,1]-q[0,1])*d[0])/length
            if np.quantile(residual,.85)>max(2.0,.32/pitch):good=False;break
            vx,vy,x,y=cv2.fitLine(q.astype('float32'),cv2.DIST_HUBER,0,.01,.01).ravel();lines.append((np.array([x,y]),np.array([vx,vy])))
        if good:
            out=[]
            for i,(a,u) in enumerate(lines):
                b,v=lines[i-1]
                try:t=np.linalg.solve(np.column_stack([u,-v]),b-a)[0];out.append(a+t*u)
                except np.linalg.LinAlgError:good=False;break
            if good and Polygon(out).is_valid and np.max(np.linalg.norm(np.array(out)-coarse,axis=1))<max(6,.75/pitch):return np.array(out)*[pitch,-pitch]
    # Preserve polygonal contours when coarse straight segments explain the raster.
    poly=Polygon(coarse) if len(coarse)>=3 else Polygon()
    original=Polygon(raw) if len(raw)>=3 else Polygon()
    if not original.is_valid: original=original.buffer(0)
    if 3<=len(coarse)<=12 and poly.is_valid and original.is_valid and original.area>0 and poly.symmetric_difference(original).area/original.area<.085:
        return coarse*[pitch,-pitch]
    # Multi-scale polygon recovery: tolerate raster-rounded corners, but require
    # long straight runs and bounded silhouette error before accepting a polygon.
    for eps in (3.0,4.0,5.0,6.0,7.0):
        v=cv2.approxPolyDP(contour,eps,True).reshape(-1,2).astype(float)
        if not 3<=len(v)<=10: continue
        candidate=Polygon(v)
        if not candidate.is_valid or not original.is_valid or original.area<=0: continue
        if candidate.symmetric_difference(original).area/original.area>.065: continue
        ids=[int(np.argmin(np.linalg.norm(raw-x,axis=1))) for x in v]
        fits=[]
        for i,j in zip(ids,ids[1:]+ids[:1]):
            q=raw[i:j+1] if j>i else np.concatenate([raw[i:],raw[:j+1]])
            if len(q)<12: break
            q=q[int(len(q)*.25):max(int(len(q)*.75),1)]
            vx,vy,x,y=cv2.fitLine(q.astype('float32'),cv2.DIST_HUBER,0,.01,.01).ravel()
            if np.quantile(np.abs((q[:,0]-x)*vy-(q[:,1]-y)*vx),.9)>2.5: break
            fits.append((np.array([x,y]),np.array([vx,vy])))
        if len(fits)!=len(v): continue
        out=[]
        for i,(a,u) in enumerate(fits):
            b,w=fits[i-1]
            try: out.append(a+np.linalg.solve(np.column_stack([u,-w]),b-a)[0]*u)
            except np.linalg.LinAlgError: break
        if len(out)!=len(v): continue
        p=Polygon(out)
        if p.is_valid and p.symmetric_difference(original).area/original.area<.065 and np.max(np.linalg.norm(np.array(out)-v,axis=1))<12:
            return np.array(out)*[pitch,-pitch]
    for eps in (4.,5.,6.,7.):
        v=cv2.approxPolyDP(contour,eps,True).reshape(-1,2).astype(float)
        p=Polygon(v)
        if 3<=len(v)<=8 and p.is_valid and original.is_valid and original.area>0 and p.symmetric_difference(original).area/original.area<.065:
            # Reject curved shapes by checking the middle of each candidate edge.
            if all(np.sum(np.linalg.norm(raw-a,axis=1)+np.linalg.norm(raw-b,axis=1)<np.linalg.norm(b-a)+3)>=max(5,np.linalg.norm(b-a)*.35) for a,b in zip(v,np.roll(v,-1,axis=0))):return v*[pitch,-pitch]
    # Fit a periodic cubic spline to the full contour, retaining strong tips.
    from scipy.interpolate import splprep, splev
    from scipy.ndimage import gaussian_filter1d
    q=raw
    if len(q)<12:return q*[pitch,-pitch]
    smooth=gaussian_filter1d(q, max(1.2,.09/pitch),axis=0,mode='wrap')
    step=max(1,int(.18/pitch)); knots=smooth[::step]
    if len(knots)<5:return q*[pitch,-pitch]
    try:
        tck,_=splprep(np.vstack([knots,knots[0]]).T,s=len(knots)*max(.5,.045/pitch)**2,per=True)
        out=np.array(splev(np.linspace(0,1,max(100,int(len(q)*pitch/.045)),endpoint=False),tck)).T
        return out*[pitch,-pitch]
    except ValueError:return q*[pitch,-pitch]

def polygons(mask,pitch):
    # Smooth raster noise before tracing; preserve polygon corners in fitting.
    src=mask.astype('uint8')*255
    src=np.pad((src>=127).astype('uint8'),2)
    contours,h=cv2.findContours(src,cv2.RETR_CCOMP,cv2.CHAIN_APPROX_NONE)
    if h is None:return Polygon()
    h=h[0]; parts=[]
    for i,c in enumerate(contours):
        if h[i,3]!=-1 or cv2.contourArea(c)*pitch*pitch<.008:continue
        r=ring_curve(c-2,pitch); holes=[]; j=h[i,2]
        while j!=-1:
            q=ring_curve(contours[j]-2,pitch)
            if len(q)>=3 and cv2.contourArea(contours[j])*pitch*pitch>.008:holes.append(q)
            j=h[j,0]
        if len(r)>=3:parts.append(Polygon(r,holes).buffer(0))
    return unary_union(parts).buffer(0)

def partition(mask,labels,centers,pitch):
    n,cc,stats,_=cv2.connectedComponentsWithStats(mask.astype('uint8'))
    result=[Polygon() for _ in centers]; outlines=[]
    for j in range(1,n):
        island=cc==j
        g=polygons(island,pitch)
        if g.is_empty:continue
        outlines.append(g);remaining=g
        active=[i for i in range(len(centers)) if np.any(island & (labels==i))]
        if len(active)==2:
            r=(labels==active[0])&island
            inner=cv2.erode(island.astype('uint8'),np.ones((13,13),np.uint8)).astype(bool)
            edge=cv2.dilate(r.astype('uint8'),np.ones((3,3),np.uint8)).astype(bool)&~r&inner
            yy,xx=np.where(edge); pts=np.column_stack([xx,yy]).astype('float32')
            if len(pts)>12:
                vx,vy,x,y=cv2.fitLine(pts,cv2.DIST_HUBER,0,.01,.01).ravel(); d=np.array([vx,vy]); a=np.array([x,y]); residual=np.abs((pts[:,0]-x)*vy-(pts[:,1]-y)*vx)
                if np.quantile(residual,.90)<max(2.5,.22/pitch):
                    line=LineString([(a-d*10000)*[pitch,-pitch],(a+d*10000)*[pitch,-pitch]])
                    pieces=list(split(g,line).geoms)
                    if len(pieces)==2:
                        for piece in pieces:
                            p=piece.representative_point(); j=labels[int(np.clip(round(-p.y/pitch),0,mask.shape[0]-1)),int(np.clip(round(p.x/pitch),0,mask.shape[1]-1))];
                            if j not in active:break
                        else:
                            js=[labels[int(np.clip(round(-p.representative_point().y/pitch),0,mask.shape[0]-1)),int(np.clip(round(p.representative_point().x/pitch),0,mask.shape[1]-1))] for p in pieces]
                            if len(set(js))==2:
                                for p,j in zip(pieces,js):result[j]=result[j].union(p)
                                continue
        order=sorted([i for i in range(len(centers)) if np.any(island & (labels==i))],key=lambda i:np.count_nonzero(island & (labels==i)))
        for i in order[:-1]:
            q=polygons(island & (labels==i),pitch).intersection(remaining).buffer(0);result[i]=result[i].union(q);remaining=remaining.difference(q).buffer(0)
        if order:result[order[-1]]=result[order[-1]].union(remaining)
    g=unary_union(outlines).buffer(0)
    # Fill tiny enclosed holes introduced by tracing, then assign to adjacent color.
    pp=[g] if g.geom_type=='Polygon' else list(g.geoms)
    g=unary_union([Polygon(p.exterior,[r for r in p.interiors if Polygon(r).area>.12]) for p in pp]).buffer(0)
    missing=g.difference(unary_union(result))
    for p in ([missing] if missing.geom_type=='Polygon' else getattr(missing,'geoms',[])):
        if p.geom_type!='Polygon' or p.is_empty:continue
        i=max(range(len(result)),key=lambda i:p.boundary.intersection(result[i].boundary).length)
        result[i]=result[i].union(p).buffer(0)
    return g,result

def preview(mask,labels,centers,width=25):
    pitch=width/max(mask.shape);g,parts=partition(mask,labels,centers,pitch); scale=32; W,H=round(mask.shape[1]*pitch*scale),round(mask.shape[0]*pitch*scale); im=Image.new('RGB',(W+24,H+24),(245,245,245));d=ImageDraw.Draw(im)
    for q,c in zip(parts,centers):
        for p in ([q] if q.geom_type=='Polygon' else getattr(q,'geoms',[])):
            if p.geom_type!='Polygon':continue
            coords=lambda r:[(12+x*scale,12-y*scale) for x,y in r.coords]
            # draw through a mask so holes don't overwrite neighboring colors
            m=Image.new('L',im.size); md=ImageDraw.Draw(m);md.polygon(coords(p.exterior),fill=255)
            for r in p.interiors:md.polygon(coords(r),fill=0)
            im.paste(tuple(map(int,c)),(0,0,im.width,im.height),m)
    return im
