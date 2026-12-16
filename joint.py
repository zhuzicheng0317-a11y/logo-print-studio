from shapely.geometry import box, Polygon, LineString
from shapely.ops import unary_union
import shapely, numpy as np, trimesh

def socket(g):
    y=g.bounds[3]; line=g.intersection(LineString([(-100,y),(100,y)])); x=(line.bounds[0]+line.bounds[2])/2
    collar=Polygon([(x-1.61,y-8),(x-2.92,y-5.5),(x-2.92,y),(x+2.92,y),(x+2.92,y-5.5),(x+1.61,y-8)])
    cut=box(x-1.72,y-5.1,x+1.72,y+1)
    full=unary_union([g,collar]); mid=full.difference(cut)
    # constant 1.2 mm cover front/back, original stem stays 3.27 mm thick
    cover=full.intersection(box(x-4,y-8,x+4,y+1))
    levels=[(0,cover),(1.2,mid),(4.4,full),(4.47,cover)]
    # central stem spans z=1.2..4.47; cavity spans z=1.2..4.4.
    return layered([g.union(cover),mid,cover.difference(cut),cover],[0,1.2,3.27,4.4,5.6])

def layered(regions,zs):
    from shapely.ops import polygonize
    regions=[shapely.set_precision(p,1e-5) for p in regions]
    lines=shapely.union_all([p.boundary for p in regions],grid_size=1e-5)
    cells=list(polygonize(lines)); vs=[];fs=[];lookup={};walls={}
    def idx(x,y,z):
        k=(round(x,5),round(y,5),round(z,5))
        if k not in lookup:lookup[k]=len(vs);vs.append(k)
        return lookup[k]
    for p in cells:
        p=shapely.orient_polygons(p); r=p.representative_point(); active=[q.covers(r) for q in regions]
        for i,on in enumerate(active):
            if not on:continue
            for ring in [p.exterior,*p.interiors]:
                for a,b in zip(ring.coords,list(ring.coords)[1:]):
                    u,v,w,k=idx(*a,zs[i]),idx(*b,zs[i]),idx(*b,zs[i+1]),idx(*a,zs[i+1]);key=tuple(sorted([u,v,w,k]))
                    if key in walls:del walls[key]
                    else:walls[key]=[[u,v,w],[u,w,k]]
            for j,flip in [(i,True),(i+1,False)]:
                if (flip and i>0 and active[i-1]) or (not flip and i+1<len(active) and active[i+1]):continue
                for t in shapely.constrained_delaunay_triangles(p).geoms:
                    f=[idx(*a,zs[j]) for a in list(shapely.orient_polygons(t).exterior.coords)[:3]];fs.append(f[::-1] if flip else f)
    for f in walls.values():fs.extend(f)
    m=trimesh.Trimesh(vs,fs,process=True)
    if not m.is_watertight or not m.is_volume:raise ValueError('socket mesh invalid')
    return m

def trim_tenon(g,x,y):
    zone=box(x-100,y-6,x+100,y-.5)
    peg=Polygon([(x-1.62,y-.5),(x-1.62,y-4.7),(x-1.32,y-5),(x+1.32,y-5),(x+1.62,y-4.7),(x+1.62,y-.5)])
    return g.difference(zone).union(peg).buffer(0)
