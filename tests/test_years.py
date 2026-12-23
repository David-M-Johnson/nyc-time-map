"""Annual invariants for the shipped tiles, including transitions into Today."""

import unittest, sys, csv, json, struct
from pathlib import Path
from collections import Counter, defaultdict

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from visibility import masks, DIR
from museum import BIN, WINGS
from route_history import PARK

DATA = DIR.parents[1] / "data"


def read(file):
    return json.loads(file.read_text())


class Annual(unittest.TestCase):
    def test_no_inventory_resurrections(self):
        cut = masks()
        phases = []
        counts = Counter()
        for k, n in read(DIR / "index.json")["tiles"].items():
            data = (DIR / (k + ".bin")).read_bytes()
            i = 0
            for j in range(n):
                start, end, y, m, r, b, t, ink, w = struct.unpack_from(
                    "<4H2I2BH", data, i
                )
                stop, today = cut.get(k, {}).get(j, (end, t == 2))
                i += 20 + 4 * m
                if today:
                    self.assertEqual(stop, 65535, (b, r))
                    if start > 20250:
                        counts["dated" if y else "missing"] += 1
                if b == BIN and t in (2, 5):
                    phases.append((start, stop, today))
        self.assertLess(counts["missing"], 200)
        self.assertEqual(
            sorted(phases),
            [(a * 10, b * 10, False) for a, b in zip(WINGS, list(WINGS)[1:] + [1990])]
            + [(19900, 65535, True)],
        )
        for year in range(1660, 2027):
            self.assertEqual(
                sum(a <= year * 10 < b for a, b, _ in phases), int(year >= 1880)
            )

    def test_park_routes(self):
        root = DIR.parent / "reference"
        ref = read(root / "index.json")
        for lines in (
            ref["major"],
            [r for k in ref["keys"] for r in read(root / (k + ".json"))],
        ):
            dates = defaultdict(set)
            for _, name, p, year, end in lines:
                if name in PARK and 2200 < p[0] < 4250 and -6400 < p[1] < -3500:
                    dates[name].add((year, end))
            self.assertEqual(dates, {k: {(y, 65535)} for k, y in PARK.items()})
        props = read(DATA / "park-dates.json")["parks"]
        shown = {k: start for k, n, acq, insp, start in props}
        for k, (year, label, link) in read(DATA / "park-evidence.json").items():
            self.assertEqual(shown[k], year, label)
            self.assertTrue(link.startswith("https://"))
        self.assertLess(
            sum(not acq and start == 2026 for k, n, acq, insp, start in props), 10
        )
        self.assertTrue(
            all(start <= insp for k, n, acq, insp, start in props if not acq and insp)
        )

    def test_borough_replay(self):
        with (DATA / "borough-years.csv").open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 367 * 5)
        self.assertEqual(read(DATA / "year-review.json")["boroughYears"], len(rows))
        for year in read(DATA / "chronology.json"):
            entries = [r for r in rows if int(r["year"]) == year["year"]]
            self.assertEqual(len({r["borough"] for r in entries}), 5)
            self.assertEqual(sum(int(r["outlines"]) for r in entries), year["roofs"])
            self.assertEqual(
                sum(int(r["groups"]) for r in entries), year["buildingGroups"]
            )
            self.assertAlmostEqual(
                sum(float(r["streetKm"]) for r in entries),
                year["streetKm"],
                delta=0.053,
            )
