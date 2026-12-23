"""Public housing clearances apply to earlier observations only."""
import sys
import unittest
from pathlib import Path
import json
import numpy as np
import shapely as shp

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from housing import SOURCE, cut_sites


class Housing(unittest.TestCase):
    def test_courtyard_and_boundary(self):
        bounds = [shp.box(0, 0, 10, 10)]
        sites = [{"completed": "1959-08-06"}]
        rows = np.array([[18540, 65535, k, i] for i, k in enumerate([1, 4, 2, 3, 1, 1, 1, 1])])
        rows[4, 0] = 19600
        stop = rows[:, 1].copy()
        stop[5] = 19420
        polys = np.array([shp.box(1, 2, 4, 6)] * 6 + [shp.box(9, 1, 12, 3), shp.box(8, 1, 11, 3)])
        list(cut_sites(rows, stop, np.arange(len(rows)), polys, sites, bounds, shp.STRtree(bounds)))
        self.assertEqual(stop.tolist(), [19590, 19590, 65535, 65535, 65535, 19420, 65535, 19590])

    def test_east_side(self):
        sites = json.loads(SOURCE.read_text())['sites']
        review = json.loads((SOURCE.parent / 'nycha-review.json').read_text())
        self.assertEqual(len(sites), len(review))
        for name, year in [('BARUCH', 1959), ('WALD', 1949), ('RIIS', 1949), ('RIIS II', 1949)]:
            row = next(r for r in review if r['name'] == name)
            self.assertEqual(int(row['completed'][:4]), year)
            self.assertGreater(row['hiddenIn2025'], 0)

    def test_park_cutoffs(self):
        sites = json.loads((SOURCE.parent / 'park-sites.json').read_text())['sites']
        report = json.loads((SOURCE.parent / 'park-review.json').read_text())
        self.assertEqual(len(sites), len(report))
        by_id = {site['id']: row for site, row in zip(sites, report)}
        for code, year in [('M144', 1939), ('M201', 1948), ('M270', 1968)]:
            self.assertEqual(int(by_id[code]['completed'][:4]), year)
            self.assertGreater(by_id[code]['hiddenIn2025'], 0)
