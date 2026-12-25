"""Print-scale, local backing reinforcement. Never alters coloured surface geometry.

All distances are in mm. The original V11.5 backing and tenon are used as
a lower bound. Additional white material is confined to thin webs and the
existing connection paths (no convex hull or global silhouette expansion).
"""
import shapely
from shapely.geometry import Polygon, LineString, Point, box
from shapely.ops import unary_union, nearest_points

GRID = 1e-5
LEGACY_RIB = 1.15
RIB = 1.60
DENSE_RIB = 1.80
WEB_RADIUS = .90
LOCAL_GROWTH = .60

def _polygons(g):
    return [p for p in shapely.get_parts(g) if p.geom_type == "Polygon" and p.area > 1e-9]

def _line(a, b):
    u, v = nearest_points(a, b)
    if u.distance(v) < GRID:
        return u
    return LineString([u, v])

def _legacy(g):
    # Exact production path before reinforcement. Record connectors to widen
    # them at the same locations rather than redesigning the front.
    base = g.buffer(.3, join_style=2)
    pp = _polygons(base)
    paths = []
    if 1 < len(pp) <= 4:
        pairs = [(a,b) for i,a in enumerate(pp) for b in pp[i+1:]]
    else:
        pairs = []
    for a,b in pairs:
        paths.append(_line(a,b))
    base = unary_union([base, *[p.buffer(LEGACY_RIB) for p in paths]])
    pp = _polygons(base)
    while len(pp) > 1:
        a,b = min(((a,b) for i,a in enumerate(pp) for b in pp[i+1:]), key=lambda ab:ab[0].distance(ab[1]))
        p = _line(a,b)
        paths.append(p)
        base = base.union(p.buffer(LEGACY_RIB))
        pp = _polygons(base)
    x = (g.bounds[0]+g.bounds[2])/2
    y = base.bounds[1]
    target = nearest_points(base, Point(x,y))[0]
    root = LineString([(x,y+.6), target.coords[0]])
    clip = box(-1000,y,1000,1000)
    base = base.union(root.buffer(1.6)).intersection(clip)
    base = base.union(base.buffer(.35).buffer(-.35))
    base = shapely.set_precision(base,GRID)
    peg = box(x-1.1,y-3,x+1.1,y+.8)
    return base, peg, paths, clip, root

def _thin_patches(base):
    # Opening with a 1.8 mm diameter disc identifies portions lacking a
    # 1.8 mm wide material core. Small corner residues are not long webs.
    core = base.buffer(-WEB_RADIUS, quad_segs=12)
    opened = core.buffer(WEB_RADIUS, quad_segs=12) if not core.is_empty else Polygon()
    residue = base.difference(opened.buffer(.025))
    patches = []
    for p in _polygons(residue):
        x,y,X,Y = p.bounds
        if p.area >= .18 and max(X-x,Y-y) >= 1.35:
            patches.append(p)
    return patches

def backing_footprints(g, reinforce=True):
    legacy, peg, paths, clip, root = _legacy(g)
    parts = _polygons(g)
    holes = sum(len(p.interiors) for p in parts)
    patches = _thin_patches(legacy) if reinforce else []
    dense = len(parts) >= 4 or holes >= 3
    rib = DENSE_RIB if dense else RIB
    additions = []
    if reinforce:
        additions += [p.buffer(rib) for p in paths]
        additions += [p.buffer(LOCAL_GROWTH,quad_segs=12) for p in patches]
        # Keep a centred opening in each existing true backing hole.
        # A white-filled front has no hole in g; it needs no further fill.
        protected_holes = []
        for p in _polygons(legacy):
            for ring in p.interiors:
                hole = Polygon(ring)
                inner = hole.buffer(-LOCAL_GROWTH)
                protected_holes.append(inner if not inner.is_empty and inner.area >= .10 else hole)
        if additions:
            extra = unary_union(additions).intersection(clip).difference(legacy)
            if protected_holes:
                extra = extra.difference(unary_union(protected_holes))
            base = shapely.set_precision(legacy.union(extra), GRID)
        else:
            base = legacy
    else:
        base = legacy
    if base.is_empty or not base.is_valid or len(_polygons(base)) != 1 or legacy.difference(base).area > 1e-6:
        raise ValueError("背板局部加固造成无效连接，请调整设计。")
    low = shapely.set_precision(base.union(peg),GRID).union(base)
    added = base.difference(legacy).area
    report = {
        "mode":"adaptive_local" if reinforce else "legacy",
        "applied":bool(added > 1e-6),
        "logo_islands":len(parts),
        "open_holes_in_logo_geometry":holes,
        "connection_paths":len(paths),
        "thin_web_zones":len(patches),
        "legacy_rib_width_mm":2*LEGACY_RIB if paths else None,
        "target_rib_width_mm":2*rib if paths and reinforce else (2*LEGACY_RIB if paths else None),
        "local_max_growth_mm":LOCAL_GROWTH if reinforce else 0.,
        "thin_web_detection_width_mm":2*WEB_RADIUS,
        "legacy_backing_area_mm2":round(legacy.area,4),
        "reinforced_backing_area_mm2":round(base.area,4),
        "added_white_area_mm2":round(added,4),
        "backing_thickness_mm":3.6,
        "tenon_unchanged":True,
        "coloured_surface_unchanged":True,
    }
    return low,base,report
