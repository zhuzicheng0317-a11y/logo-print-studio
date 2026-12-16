import io, json, base64, zipfile, copy, os, hmac
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import numpy as np, cv2, trimesh, shapely
from shapely.geometry import box, Polygon, LineString
from shapely.ops import nearest_points
from shapely.ops import unary_union
from PIL import Image
import xml.etree.ElementTree as E
ROOT=Path(__file__).parent
NS='http://schemas.microsoft.com/3dmanufacturing/core/2015/02'
E.register_namespace('',NS)
def tag(s):return '{'+NS+'}'+s

def polygons(mask, pitch):
    runs=[]
    for y,row in enumerate(mask):
        edges=np.flatnonzero(np.diff(np.r_[False,row,False].astype(int)))
        for a,b in zip(edges[::2],edges[1::2]):runs.append(box(a*pitch,-(y+1)*pitch,b*pitch,-y*pitch))
    return unary_union(runs).buffer(0.035).buffer(-0.035).simplify(0.055, preserve_topology=True).buffer(0)
def _extrude(g,z,h,precision=0.00001):
    if precision is not None:
        g=shapely.set_precision(g, precision, mode="valid_output")
    meshes=[]
    for p in ([g] if g.geom_type=='Polygon' else getattr(g,'geoms',[])):
        if p.geom_type!='Polygon' or p.area<1e-8:continue
        p=shapely.orient_polygons(p)
        v=[]; f=[]; lookup={}; boundary={}
        def idx(x,y,k):
            if precision is None: x,y=round(float(x),12),round(float(y),12)
            key=(round(x,8),round(y,8),k) if precision is not None else (float(x),float(y),k)
            if key not in lookup:lookup[key]=len(v);v.append((x,y,z+k*h))
            return lookup[key]
        for t in shapely.constrained_delaunay_triangles(p).geoms:
            a=list(shapely.orient_polygons(t).exterior.coords)[:3]; lo=[idx(*q,0) for q in a];hi=[idx(*q,1) for q in a]
            if len(set(lo))<3:continue
            f.extend([lo[::-1],hi])
            if precision is None:
                for i,j in zip(lo,lo[1:]+lo[:1]):
                    key=tuple(sorted((i,j)))
                    count,_,_=boundary.get(key,(0,i,j));boundary[key]=(count+1,i,j)
        if precision is None:
            # Derive walls from actual top triangulation, which can omit
            # redundant collinear ring nodes. This keeps the mesh watertight.
            for count,i,j in boundary.values():
                if count!=1:continue
                k,l=idx(*v[j][:2],1),idx(*v[i][:2],1);f.extend([[i,j,k],[i,k,l]])
        else:
            for ring in [p.exterior,*p.interiors]:
                a=list(ring.coords)
                for u,w in zip(a,a[1:]):
                    i,j,k,l=idx(*u,0),idx(*w,0),idx(*w,1),idx(*u,1);f.extend([[i,j,k],[i,k,l]])
        m=trimesh.Trimesh(v,f,process=False)
        if not m.is_watertight:raise ValueError('轮廓网格不水密，请降低复杂度或更换图片')
        meshes.append(m)
    return trimesh.util.concatenate(meshes) if meshes else None

def extrude(g,z,h):
    try:
        m=_extrude(g,z,h)
        if m is not None and m.is_volume:return m
    except ValueError:
        pass
    for eps in (.001,.003,.005):
        repaired=g.buffer(-eps).buffer(eps)
        if repaired.is_empty or g.symmetric_difference(repaired).area>min(.02,g.area*.005):continue
        try:
            m=_extrude(repaired,z,h)
            if m is not None and m.is_volume:return m
        except ValueError:continue
    raise ValueError('网格自动修复未通过，已阻止导出')

def generate(d):
    from route9 import response
    return response(d,True)
def recognize(d):
    from route9 import response
    return response(d)

from studio_server import Handler, create_server

if __name__ == '__main__':
    from studio_server import main
    main()
