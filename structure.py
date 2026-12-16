from shapely.geometry import LineString, Point, box
from shapely.ops import nearest_points, unary_union
import shapely

def reinforce(g):
    base=g.buffer(.3).buffer(0)
    parts=list(base.geoms) if base.geom_type=='MultiPolygon' else [base]
    anchors=[p.representative_point() for p in parts]
    # connect every island to its nearest neighbours, with a redundant cycle for 3+ islands
    edges=set()
    if len(parts)>1:
        for i,p in enumerate(parts):
            for j in sorted((j for j in range(len(parts)) if j!=i),key=lambda j:p.distance(parts[j]))[:min(2,len(parts)-1)]: edges.add(tuple(sorted((i,j))))
    ribs=[]
    for i,j in sorted(edges):
        u,v=nearest_points(parts[i],parts[j]); a=anchors[i]; b=anchors[j]
        ribs.append(LineString([a,u,v,b]).buffer(1.15,join_style=1))
    backing=unary_union([base,*ribs]).buffer(0)
    # guarantee connected even for separated clusters
    while backing.geom_type=='MultiPolygon':
        pp=list(backing.geoms); a,b=min(((a,b) for i,a in enumerate(pp) for b in pp[i+1:]),key=lambda ab:ab[0].distance(ab[1]));u,v=nearest_points(a,b);r=LineString([a.representative_point(),u,v,b.representative_point()]).buffer(1.15);ribs.append(r);backing=backing.union(r).buffer(0)
    bx,by,ex,ey=base.bounds;cx=(bx+ex)/2
    target=min(anchors,key=lambda p:p.distance(Point(cx,by)))
    # vertical tab with unchanged nominal width; broad rounded root
    tab=box(cx-1.62,by-5,cx+1.62,by+.8)
    root=LineString([(cx,by+.3),target]).buffer(1.6,join_style=1)
    backing=unary_union([backing,tab,root]).buffer(0)
    # Morphological closing rounds concave junctions without thinning existing ribs.
    rounded=backing.buffer(.6,quad_segs=16).buffer(-.6,quad_segs=16)
    backing=unary_union([backing,rounded]).buffer(0)
    from joint import trim_tenon
    backing=trim_tenon(backing,cx,by)
    return shapely.set_precision(backing,.00001), ribs
