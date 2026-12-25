"""V11.9C: generic circular solid backing, without brand exceptions."""
import sys
from pathlib import Path
import unittest
import numpy as np
from shapely.geometry import box, Point, Polygon
from shapely.ops import unary_union
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backing_envelope import backing_footprints, mirror
from joint import layered
from engine171 import build_geometry
from app import _extrude

class SymmetricBackingTests(unittest.TestCase):
    def assert_envelope(self,g):
        low,base,r=backing_footprints(g)
        x=r["axis_x_mm"]
        self.assertEqual(r["mode"],"fixed_circle_template")
        self.assertEqual(base.geom_type,"Polygon")
        self.assertEqual(len(base.interiors),0)
        self.assertEqual(len(low.interiors),0)
        self.assertAlmostEqual(r["backing_width_mm"],r["diameter_mm"],places=4)
        self.assertAlmostEqual(r["backing_height_mm"],r["diameter_mm"],places=4)
        self.assertEqual(r["diameter_mm"],int(r["diameter_mm"]))
        self.assertGreaterEqual(g.distance(base.boundary),.899)
        cx,cy=x,r["center_y_mm"]
        for px,py in base.exterior.coords:
            self.assertAlmostEqual(((px-cx)**2+(py-cy)**2)**.5,r["diameter_mm"]/2,places=4)
        self.assertLess(g.difference(base).area,1e-8)
        self.assertLess(base.symmetric_difference(mirror(base,x)).area,1e-6)
        self.assertLess(low.symmetric_difference(mirror(low,x)).area,1e-6)
        self.assertAlmostEqual(base.bounds[1]-low.bounds[1],3,places=4)
        peg=low.intersection(box(x-100,low.bounds[1]-.1,x+100,base.bounds[1]-.001))
        self.assertAlmostEqual(peg.bounds[2]-peg.bounds[0],2.2,places=4)
        self.assertAlmostEqual((peg.bounds[2]+peg.bounds[0])/2,x,places=4)
        m=layered([low,base],[0,2.2,3.6])
        self.assertTrue(m.is_volume)
        self.assertEqual(len(m.split()),1)
        return r

    def test_rectangle(self): self.assert_envelope(box(0,0,15,10))
    def test_asymmetric_letterlike_islands(self):
        self.assert_envelope(unary_union([box(0,0,3,6),box(8,0,10,4),box(2,10,12,18),Point(9,22).buffer(2)]))
    def test_true_holes(self):
        g=box(0,0,16,8).difference(unary_union([box(x,1,x+3,7) for x in (1,5,9)]))
        r=self.assert_envelope(g)
        self.assertEqual(r["open_holes_in_logo_geometry"],3)
    def test_offset_bottom_and_center_tenon(self):
        self.assert_envelope(unary_union([Point(0,1).buffer(1),box(2,4,12,10),box(7,12,14,16)]))
    def test_front_mesh_is_unchanged(self):
        g=unary_union([box(0,0,4,4),box(7,1,10,5),box(2,9,8,15)])
        surface=_extrude(g,0,1,precision=None)
        before=surface.vertices.copy()
        meshes,report,*_=build_geometry(g,{0:g},[np.array([0,0,0])],[],surface_meshes={0:surface})
        self.assertEqual(report["backing_reinforcement"]["mode"],"fixed_circle_template")
        np.testing.assert_array_equal(meshes[1][2].vertices[:,:2],before[:,:2])
        np.testing.assert_array_equal(surface.vertices,before)
        self.assertTrue(all(m.is_volume for _,_,m in meshes))

if __name__=="__main__":unittest.main()
