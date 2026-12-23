"""Verify actual shipped cutlines and their replacement by later surveys."""

import json
import unittest
from pathlib import Path
from functools import reduce

import numpy as np
import shapely as shp
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
MAP = ROOT / "public/mosaic"
INK = ROOT / "public/reference/district"


def read(base, key):
    return json.loads((base / f"{key}.json").read_text())


class DistrictTransfer(unittest.TestCase):
    def test_every_eligible_cut(self):
        atlas = read(INK, "index")
        catalog = read(MAP, "index")
        keys = {
            k
            for k, s in catalog["sources"].items()
            if s["kind"] in ("district", "regional") and k != "context-14721"
        }
        self.assertEqual(set(atlas["sheets"]), keys)
        for key in keys:
            for suffix in ("", "-small"):
                with Image.open(INK / f"{key}{suffix}.webp") as im:
                    low, high = im.convert("L").getextrema()
                    self.assertGreater(high - low, 20, key)
        for year in range(1660, 1898):
            editions = [y for y in atlas["years"] if y <= year]
            source = max(y for y in catalog["years"] if y <= year)
            expected = [
                [k, catalog["sources"][k]["rect"], b, r]
                for k, b, _, r in read(MAP, source)
                if k in keys
            ]
            delivered = read(INK, max(editions)) if editions else []
            self.assertTrue(expected == delivered, year)

    def test_colonial_replacement(self):
        def owner(year, x, y):
            rows = read(INK, max(y for y in read(INK, "index")["years"] if y <= year))
            for k, _, _, rings in rows:
                shape = reduce(
                    shp.symmetric_difference,
                    (shp.Polygon(np.reshape(r, (-1, 2))) for r in rings),
                )
                if shape.contains(shp.Point(x, y)):
                    return k

        self.assertEqual(owner(1767, 2047, 1918), "context-15264")
        self.assertIsNone(owner(1775, 11202, -3218))
        self.assertEqual(owner(1779, 2047, 1918), "context-15264")
        for x, y in [(11202, -3218), (-7600, 10500)]:
            self.assertEqual(owner(1827, x, y), "context-13077")
            self.assertEqual(owner(1828, x, y), "eddy-1828")
            self.assertEqual(owner(1831, x, y), "eddy-1828")
        self.assertEqual(owner(1779, 11202, -3218), "context-13077")
        self.assertIn(owner(1852, 11202, -3218), ["context-27588", "context-27592"])
        self.assertIn(owner(1852, 2047, 1918), ["context-27588", "context-27592"])
