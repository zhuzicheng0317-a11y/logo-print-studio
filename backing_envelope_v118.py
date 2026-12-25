"""Solid, smooth silhouette around all regions of a logo, including text.
Independent of colour recognition; distances are in print-scale millimetres.
"""
import math
import shapely
from shapely.geometry import Polygon, box, Point
from shapely.ops import unary_union, nearest_points
from shapely.affinity import scale
GRID = 1e-5
MARGIN = .90
def parts(g):
    return [p for p in shapely.get_parts(g) if p.geom_type == 'Polygon' and p.area > 1e-9]
def filled(g):
    return unary_union([Polygon(p.exterior) for p in parts(g)])
def mirror(g,x):
    return scale(g,xfact=-1,yfact=1,origin=(x,0))

def symmetric(g,x):
    # Both halves enclose every point of the original; cut and mirror one
    # half after the union to guarantee an identical left/right outline.
    pair=shapely.set_precision(filled(g.union(mirror(g,x))),GRID)
    y0,y1=pair.bounds[1],pair.bounds[3]
    half=pair.intersection(box(x,y0-1,pair.bounds[2]+1,y1+1))
    return shapely.set_precision(filled(half.union(mirror(half,x))),GRID)

def backing_footprints(g):
    if not g.is_valid or g.is_empty:
        raise ValueError("有效主体为空，无法建立整体实心背板。")
    x0,y0,x1,y1=g.bounds
    x=round(((x0+x1)/2)/GRID)*GRID
    support=unary_union([g,mirror(g,x)])
    span=max(x1-x0,y1-y0)
    # Closing bridges internal gaps at the scale of the whole logo (not
    # narrow bridges between letters); positive offset follows the outer
    # silhouette. The original face is always included, without modifying it.
    radius=max(1.8,.16*span)
    fallback=False
    for _ in range(12):
        q=filled(support.buffer(radius,quad_segs=24).buffer(-radius,quad_segs=24).union(support))
        b=filled(q.buffer(MARGIN,quad_segs=24))
        if len(parts(b))==1: break
        radius*=1.35
    else:
        b=support.convex_hull.buffer(MARGIN,quad_segs=24)
        fallback=True
    # Smooth approximation only affects the white outer boundary. Protect
    # the complete original coloured geometry plus at least 0.85mm margin.
    b=filled(b.simplify(.025,preserve_topology=True).union(support.buffer(MARGIN-.05,quad_segs=24)))
    b=symmetric(b,x)
    if b.geom_type!='Polygon' or not b.is_valid or b.interiors or g.difference(b).area>1e-8:
        raise ValueError("整体背板无法形成单一无孔实体。")
    # Match historical 2.2 mm x 3 mm tenon, with 0.8 mm internal overlap,
    # anchored to the new bottom edge. If the silhouette has a concave
    # centre, locally fill the socket root without changing front art.
    y=b.bounds[1]
    peg=box(x-1.1,y-3,x+1.1,y+.8)
    root_added=0.
    if b.intersection(peg).area<1.25:
        from shapely.geometry import LineString
        target=nearest_points(b,Point(x,y+.8))[0]
        root=LineString([(x,y+.65),target.coords[0]]).buffer(1.6,quad_segs=20)
        root=root.intersection(box(x-1000,y,x+1000,y+1000))
        root_added=root.difference(b).area
        b=symmetric(filled(b.union(root).union(mirror(root,x))).buffer(.28,quad_segs=24).buffer(-.28,quad_segs=24),x)
        # Round concave junctions without shrinking the front coverage.
        b=symmetric(b.union(support.buffer(MARGIN-.05,quad_segs=24)),x)
    low=symmetric(b.union(peg),x)
    reflection_error=b.symmetric_difference(mirror(b,x)).area
    low_reflection_error=low.symmetric_difference(mirror(low,x)).area
    if max(reflection_error,low_reflection_error)>1e-6 or g.difference(b).area>1e-8:
        raise ValueError("背板镜像对称或覆盖校验未通过。")
    if (b.geom_type!='Polygon' or not b.is_valid or b.interiors or
            low.geom_type!='Polygon' or not low.is_valid or low.interiors or
            b.intersection(peg).area<.25):
        raise ValueError("整体背板的安装榫连接不合格。")
    return low,b,{
        'mode':'symmetric_solid_outer_envelope','axis_x_mm':x,'backing_mirror_error_mm2':reflection_error,'lower_mirror_error_mm2':low_reflection_error,'applied':True,'logo_islands':len(parts(g)),
        'open_holes_in_logo_geometry':sum(len(p.interiors) for p in parts(g)),
        'backing_holes':len(b.interiors),'backing_components':1,
        'closing_radius_mm':round(radius,4),'nominal_outer_margin_mm':MARGIN,
        'backing_area_mm2':round(b.area,4),'backing_thickness_mm':3.6,
        'backing_width_mm':round(b.bounds[2]-b.bounds[0],4),
        'backing_height_mm':round(b.bounds[3]-b.bounds[1],4),
        'tenon_width_mm':2.2,'tenon_protrusion_mm':3.0,'tenon_height_mm':2.2,
        'tenon_root_added_mm2':round(root_added,4),'tenon_anchor_adjusted':True,
        'convex_hull_fallback':fallback,'coloured_surface_unchanged':True}
