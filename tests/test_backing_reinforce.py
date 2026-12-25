"""Offline structural regression: generic shapes, no brand-specific rules."""
import sys
from pathlib import Path
import unittest
import numpy as np
import shapely
from shapely.geometry import box, LineString, Point, Polygon
from shapely.ops import unary_union
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backing_reinforce import backing_footprints
from joint import layered
from engine171 import build_geometry

class BackingReinforcementTests(unittest.TestCase):
    def compare(self,g):
        old_low,old,old_report=backing_footprints(g,False)
        low,base,report=backing_footprints(g)
        self.assertLess(old.difference(base).area,1e-6)
        self.assertLess(g.difference(base).area,1e-6)
        # The volume below the existing body edge is exactly the legacy tenon.
        y=old.bounds[1]
        zone=box(-1000,-1000,1000,y-1e-4)
        self.assertLess(old_low.intersection(zone).symmetric_difference(low.intersection(zone)).area,1e-7)
        mesh=layered([low,base],[0,2.2,3.6])
        self.assertTrue(mesh.is_volume)
        self.assertEqual(len(mesh.split()),1)
        return old,base,report

    def test_simple_logo_keeps_legacy_footprint(self):
        old,base,report=self.compare(box(0,0,15,10))
        self.assertFalse(report["applied"])
        self.assertLess(old.symmetric_difference(base).area,1e-7)

    def test_four_separate_parts_get_wider_bridges(self):
        g=unary_union([box(x,0,x+3,3) for x in (0,6,12,18)])
        old,base,report=self.compare(g)
        self.assertTrue(report["applied"])
        self.assertEqual(report["legacy_rib_width_mm"],2.3)
        self.assertEqual(report["target_rib_width_mm"],3.6)
        self.assertGreater(base.area,old.area)

    def test_weak_neck_gets_local_wider_section(self):
        g=unary_union([box(0,0,6,6),box(6,2.8,10,3.2),box(10,0,16,6)])
        old,base,report=self.compare(g)
        cut=LineString([(8,-10),(8,10)])
        self.assertGreaterEqual(base.intersection(cut).length,old.intersection(cut).length+.6)
        self.assertGreaterEqual(report["thin_web_zones"],1)
        self.assertTrue(report["applied"])

    def test_three_holes_strengthened_but_keep_hole_openings(self):
        g=box(0,0,16,8).difference(unary_union([box(x,1,x+3,7) for x in (1,5,9)]))
        old,base,report=self.compare(g)
        self.assertTrue(report["applied"])
        self.assertEqual(report["open_holes_in_logo_geometry"],3)
        for x in (2.5,6.5,10.5):
            self.assertFalse(base.covers(Point(x,4)))
        self.assertGreater(base.intersection(LineString([(4.5,-10),(4.5,10)])).length,0)
        self.assertGreater(base.area,old.area)

    def test_colour_meshes_unchanged_and_valid(self):
        g=unary_union([box(0,0,6,6),box(6,2.8,10,3.2),box(10,0,16,6)])
        from app import _extrude
        surface=_extrude(g,0,1,precision=None)
        before=surface.vertices.copy()
        meshes,report,*_=build_geometry(g,{0:g},[np.array([0,0,0])],[],surface_meshes={0:surface})
        self.assertTrue(report["backing_reinforcement"]["applied"])
        np.testing.assert_array_equal(meshes[1][2].vertices[:,:2],before[:,:2])
        np.testing.assert_array_equal(surface.vertices,before)
        self.assertTrue(all(m.is_volume for _,_,m in meshes))
