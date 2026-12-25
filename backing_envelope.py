"""V11.9C production standard: a solid circular white backing.

Only the white support and tenon position are generated here. All front
regions, shared boundaries, surface meshes and print settings stay frozen.
Distances are print-scale millimetres.
"""
import math
import numpy as np
import shapely
from shapely.geometry import box, Point
from shapely.affinity import scale

GRID = 1e-5
MARGIN = .90
MODE = "fixed_circle_template"

def parts(g):
    return [p for p in shapely.get_parts(g) if p.geom_type == 'Polygon' and p.area > 1e-9]

def mirror(g,x):
    return scale(g,xfact=-1,yfact=1,origin=(x,0))

def backing_footprints(g):
    if not g.is_valid or g.is_empty or not math.isfinite(g.area) or g.area <= 0:
        raise ValueError("有效主体为空，无法建立正圆形实心背板。")
    xmin,ymin,xmax,ymax=g.bounds
    x=round((xmin+xmax)/2/GRID)*GRID
    y=round((ymin+ymax)/2/GRID)*GRID
    inner=g.buffer(MARGIN,quad_segs=24)
    min_radius=max(np.linalg.norm(np.asarray(p.exterior.coords)[:,:2]-[x,y],axis=1).max() for p in parts(inner))
    diameter=math.ceil(2*(min_radius+.012))
    for _ in range(10):
        b=shapely.set_precision(Point(x,y).buffer(diameter/2,quad_segs=256),GRID)
        right=shapely.set_precision(b.intersection(box(x,y-diameter,x+diameter,y+diameter)),GRID)
        b=shapely.set_precision(right.union(mirror(right,x)),GRID)
        if b.covers(inner):
            break
        diameter+=1
    else:
        raise ValueError("正圆形背板未完全覆盖主体及安全边距。")
    y0=b.bounds[1]
    peg=box(x-1.1,y0-3,x+1.1,y0+.8)
    low=shapely.set_precision(b.union(peg),GRID)
    reflection_error=b.symmetric_difference(mirror(b,x)).area
    low_reflection_error=low.symmetric_difference(mirror(low,x)).area
    if (b.geom_type!='Polygon' or not b.is_valid or b.interiors or
        low.geom_type!='Polygon' or not low.is_valid or low.interiors or
        max(reflection_error,low_reflection_error)>1e-6 or
        not b.covers(inner) or b.intersection(peg).area<1.25):
        raise ValueError("正圆形背板覆盖、对称、无孔及榫头连接校验失败。")
    return low,b,{
        'mode':MODE,'axis_x_mm':x,'center_y_mm':y,'diameter_mm':diameter,
        'backing_mirror_error_mm2':reflection_error,'lower_mirror_error_mm2':low_reflection_error,
        'applied':True,'logo_islands':len(parts(g)),
        'open_holes_in_logo_geometry':sum(len(p.interiors) for p in parts(g)),
        'backing_components':1,'backing_holes':0,'nominal_outer_margin_mm':MARGIN,
        'outer_margin_min_mm':round(g.distance(b.boundary),6),
        'backing_area_mm2':round(b.area,4),'backing_thickness_mm':3.6,
        'backing_width_mm':round(b.bounds[2]-b.bounds[0],4),
        'backing_height_mm':round(b.bounds[3]-b.bounds[1],4),
        'tenon_width_mm':2.2,'tenon_protrusion_mm':3.0,'tenon_height_mm':2.2,
        'tenon_anchor_adjusted':True,'coloured_surface_unchanged':True}
