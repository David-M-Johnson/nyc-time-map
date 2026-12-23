"""Audit every delivered original, including seams after coordinate serialization."""

from functools import reduce
import json
from pathlib import Path
import unittest

import numpy as np
from PIL import Image
import shapely as shp

PUBLIC = Path(__file__).resolve().parents[1] / "public"


def read(name):
    return json.loads((PUBLIC / "mosaic" / f"{name}.json").read_text())


class OriginalMaps(unittest.TestCase):
    catalog = read("index")
    sources = catalog["sources"]

    def test_every_sheet_has_a_source_scan_and_valid_preview(self):
        sizes = {}

        def dimensions(src):
            if src not in sizes:
                self.assertTrue(src.startswith("/"))
                with Image.open(PUBLIC / src[1:]) as img:
                    self.assertEqual(img.format, "WEBP")
                    sizes[src] = img.size
            return sizes[src]

        for key, sheet in self.sources.items():
            with self.subTest(sheet=key):
                self.assertEqual(key, sheet["id"])
                self.assertTrue(sheet["title"].strip() and sheet["name"].strip())
                self.assertRegex(sheet["url"], r"^https?://")
                w, h = dimensions(sheet["src"])
                if not sheet.get("group"):
                    self.assertEqual(w * h, sheet["pixels"])
                if "preview" in sheet:
                    url, l, t, width, height = sheet["preview"]
                    pw, ph = dimensions(url)
                    self.assertGreater(min(width, height), 0)
                    self.assertGreaterEqual(min(l, t), 0)
                    self.assertLessEqual(l + width, pw)
                    self.assertLessEqual(t + height, ph)
                if sheet["kind"] == "property":
                    self.assertGreaterEqual(sheet["controls"], 4)
                    self.assertLessEqual(sheet["fit"], 7.36)
        for group, tiles in self.catalog["tiles"].items():
            for tile in tiles:
                self.assertTrue(
                    (PUBLIC / "region" / f"{group}-scan" / f"{tile}.webp").is_file()
                )

    def test_edition_dates_and_coverage(self):
        years = self.catalog["years"]
        self.assertEqual(
            years,
            sorted({max(s["year"], s.get("group", 0)) for s in self.sources.values()}),
        )
        seen = set()
        for year in years:
            patches = read(year)
            ids = {p[0] for p in patches}
            self.assertEqual(len(patches), len(ids))
            self.assertTrue(ids)
            seen.update(ids)
            for key in ids:
                sheet = self.sources[key]
                self.assertLessEqual(
                    max(sheet["year"], sheet.get("group", 0)), year, key
                )
                if "until" in sheet:
                    self.assertLess(year, sheet["until"], key)
        self.assertEqual(seen, set(self.sources))

    def test_all_joins_match_and_have_one_owner(self):
        # The canvas uses even-odd fills, so inner rings are holes. Check the
        # final files, independently of the machinery that clips the originals.
        for year in self.catalog["years"]:
            shapes = []
            for key, bounds, (cx, cy, radius), rings in read(year):
                polygons = [shp.Polygon(np.asarray(r).reshape(-1, 2)) for r in rings]
                self.assertTrue(shp.is_valid(polygons).all(), (year, key))
                geom = reduce(shp.symmetric_difference, polygons)
                self.assertTrue(geom.is_valid and geom.area > 0, (year, key))
                self.assertTrue(
                    np.allclose(geom.bounds, bounds, rtol=0, atol=0.001), (year, key)
                )
                self.assertGreater(radius, 0, (year, key))
                self.assertTrue(geom.covers(shp.Point(cx, cy)), (year, key))
                x, y, w, h = self.sources[key]["rect"]
                self.assertTrue(
                    shp.box(x - 0.001, y - 0.001, x + w + 0.001, y + h + 0.001).covers(
                        geom
                    ),
                    (year, key),
                )
                shapes.append(geom)
            self.assertTrue(shp.coverage_is_valid(shapes), year)
            self.assertAlmostEqual(
                sum(g.area for g in shapes),
                shp.union_all(shapes).area,
                delta=0.0001,
                msg=year,
            )

    def test_superseded_hudson_margins(self):
        for year in self.catalog["years"]:
            ids = {p[0] for p in read(year)}
            for source, successor in [(1660, 1695), (1755, 1767)]:
                if year == source:
                    self.assertIn(f"plan-{source}", ids)
                if year >= successor:
                    self.assertNotIn(f"plan-{source}", ids, year)

    def test_burr_base_replaces_old_plan_margins(self):
        for year, plan in [(1829, 1826), (1832, 1832), (1836, 1836), (1844, 1844)]:
            cuts = {key: rings for key, _, _, rings in read(year)}
            self.assertEqual(
                {key for key in cuts if key.startswith("plan-")}, {f"plan-{plan}"}
            )
            base = reduce(shp.symmetric_difference, (
                shp.Polygon(np.asarray(r).reshape(-1, 2)) for r in cuts["context-12809"]
            ))
            for y in (-2820, -2400):
                self.assertTrue(base.contains(shp.Point(2200, y)), year)
            if year == 1836:
                self.assertEqual(len(cuts["plan-1836"]), 2)

    def test_ratzer_display_seams(self):
        for year in (1811, 1817, 1826, 1828):
            cuts = json.loads((PUBLIC / f"continuous/cuts-{year}.json").read_text())
            self.assertEqual([row[0] for row in cuts], [row[0] for row in read(year)])
            shapes = {
                key: reduce(shp.symmetric_difference, (
                    shp.Polygon(np.asarray(r).reshape(-1, 2)) for r in rings
                )) for key, _, _, rings in cuts
            }
            self.assertTrue(shp.coverage_is_valid(list(shapes.values())), year)
            north = "context-14721"
            self.assertTrue(shapes[north].contains(shp.Point(2200, -2820)))
            self.assertTrue(shapes["plan-1767"].contains(shp.Point(2200, -2400)))
            with Image.open(PUBLIC / f"continuous/edge-{north}.webp") as edge:
                self.assertEqual(edge.size, (3456, 1130))
                self.assertEqual(edge.mode, "RGBA")

    def test_annual_continuity(self):
        # Test the delivered polygons, including holes, over the entire city.
        # Years between editions reuse the preceding cutlines exactly.
        previous = shp.Polygon()
        for year in range(1660, 2000):
            if year in self.catalog["years"]:
                current = shp.union_all([
                    reduce(shp.symmetric_difference,
                           (shp.Polygon(np.array(r).reshape(-1, 2)) for r in rings))
                    for *_, rings in read(year)
                ])
                # Tolerate only registration rounding smaller than 0.1
                # atlas units (less than half a CSS pixel at normal max zoom).
                gap = previous.difference(current)
                self.assertTrue(gap.buffer(-0.1).is_empty, (year, gap.bounds))
                previous = current
            self.assertFalse(previous.is_empty, year)

    def test_multisection_district_maps(self):
        # Butler is four separate paper quarters without image overlap.
        # Each must share a full edge with the two adjoining quarters.
        panels = [
            shp.Polygon(np.array(rings[0]).reshape(-1, 2))
            for key, _, _, rings in read(1853)
            if self.sources[key]["name"].startswith("Butler · ")
        ]
        self.assertEqual(len(panels), 4)
        for part in panels:
            self.assertEqual(
                sum(
                    part.intersection(other).length > 3000
                    for other in panels
                    if other is not part
                ),
                2,
            )
        island = shp.union_all(panels)
        self.assertEqual(island.geom_type, "Polygon")
        self.assertFalse(island.interiors)
        east = self.sources["context-27588"]
        self.assertEqual(east["matchedTo"], "context-27592")
        self.assertGreater(east["matches"], 500)

    def test_local_and_regional_handoffs(self):
        def ids(year):
            return {row[0] for row in read(year)}

        self.assertNotIn("perris-11710", self.sources)
        self.assertIn("plan-1767", ids(1803))
        self.assertIn("context-14721", ids(1828))
        self.assertEqual(ids(1829), {"plan-1826", "context-12809", "eddy-1828"})
        for year in self.catalog["years"]:
            for key in ids(year):
                self.assertLess(year, self.sources[key].get("until", 9999), key)
        self.assertIn("context-12809", ids(1854))
        def at(year, x, y):
            return [key for key, _, _, rings in read(year) if
                    reduce(shp.symmetric_difference, [shp.Polygon(np.array(r).reshape(-1,2)) for r in rings]).contains(shp.Point(x,y))]

        # Check the site itself. One sheet can span unrelated neighborhoods.
        for y in (1853, 1854, 1855):
            self.assertEqual(at(y, 5627, -11409), ["context-12809"])
        self.assertEqual(at(1860, 5627, -11409), ["environs"])
        self.assertEqual(at(1898, -13335, 16328), ["context-17075"])
        self.assertEqual(at(1947, -13225, 15677), ["atlas-15355"])
        self.assertIn("plan-1844", ids(1851))
        self.assertNotIn("plan-1844", ids(1852))
        self.assertEqual(sum(s.startswith("perris-") for s in ids(1854)), 94)
        self.assertTrue({"context-27588", "context-27592", "plan-1851"} <= ids(1854))
        self.assertTrue({"atlas-8021", "atlas-7799", "context-27053"} <= ids(1887))
        self.assertEqual({k for k in ids(1898) if not k.startswith("usgs-")},
                         {"context-17075","environs"})
        self.assertIn("atlas-15355", ids(1947))
        self.assertTrue(ids(1898) < ids(1907))
        self.assertIn("usgs-62", ids(1968))
        self.assertNotIn("usgs-62", ids(1969))
        self.assertIn("usgs-64", ids(1969))
