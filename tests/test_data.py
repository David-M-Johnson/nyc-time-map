"""Validate the serialized delivery artifacts, including topology after rounding."""

import json, math, unittest
from pathlib import Path
from shapely import Polygon, LineString, union_all

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "public"


def read(p):
    return json.loads((PUBLIC / p).read_text())


class TestPublication(unittest.TestCase):
    catalog = read("sources.json")

    def test_intermediate_plans(self):
        plans = [s for s in self.catalog[3]["intermediate"] if s["year"] >= 1826]
        self.assertEqual([s["year"] for s in plans], [1826, 1832, 1836, 1844, 1850])
        previous = 0
        for source in plans:
            year = source["year"]
            p = read(f"plates/{year}.json")
            self.assertEqual(p["year"], year)
            self.assertEqual(len(p["blocks"]), source["blockCount"])
            self.assertGreater(len(p["blocks"]), previous)
            previous = len(p["blocks"])
            self.assertTrue(p["coast"] and p["piers"] and p["original"])
            self.assertFalse(p.get("buildings"))
            for key in ("land", "blocks", "parks", "piers"):
                shapes = []
                for rings in p[key]:
                    shell, *holes = [
                        list(zip(r[::2], r[1::2], strict=True)) for r in rings
                    ]
                    shape = Polygon(shell, holes)
                    self.assertTrue(shape.is_valid and shape.area > 0, (year, key))
                    shapes.append(shape)
                self.assertAlmostEqual(
                    sum(g.area for g in shapes), union_all(shapes).area, places=4
                )
            self.assertTrue(source["url"].startswith("https://www.loc.gov/item/"))
            self.assertGreater(
                (PUBLIC / f"originals/{year}.webp").stat().st_size, 10000
            )

    def test_catalog(self):
        years = [s["year"] for s in self.catalog]
        self.assertEqual(sorted(set(years)), years)
        self.assertGreaterEqual(len(years), 8)
        self.assertEqual(years[0], 1660)
        self.assertEqual(years[-1], 2026)
        for s in self.catalog:
            for field in (
                "id",
                "title",
                "institution",
                "cartographer",
                "publication",
                "extentWgs84",
                "crs",
                "url",
                "downloads",
                "rights",
                "method",
                "limitations",
            ):
                self.assertTrue(s[field], (s["id"], field))
            self.assertIn("survey", s)
            self.assertTrue(s["url"].startswith("https://"))
            if s["year"] >= 1898:
                for suffix in ["", "-scan"] if s["sourceImage"] else [""]:
                    base = "region/" + str(s["year"]) + suffix
                    self.assertTrue(
                        (PUBLIC / (base + ".webp")).read_bytes().startswith(b"RIFF")
                    )
                    tiles = read(base + "/tiles.json")
                    self.assertGreater(len(tiles), 100)
                    self.assertTrue(
                        all(
                            (PUBLIC / base / (key + ".webp")).is_file() for key in tiles
                        )
                    )
                continue
            p = read(f"plates/{s['year']}.json")
            self.assertEqual(p["year"], s["year"])
            self.assertEqual("original" in p, s["sourceImage"])
            if s["sourceImage"]:
                self.assertTrue(
                    (PUBLIC / f"originals/{s['year']}.webp")
                    .read_bytes()
                    .startswith(b"RIFF")
                )
            if "engraving" in p:
                self.assertTrue((PUBLIC / p["engraving"].lstrip("/")).exists())

    def test_serialized_topology(self):
        for s in self.catalog:
            if s["year"] >= 1898:
                continue
            p = read(f"plates/{s['year']}.json")
            self.assertTrue(p["land"] and p["blocks"])
            for key in ("land", "parks", "blocks", "buildings", "piers", "unknown"):
                for i, g in enumerate(p.get(key, [])):
                    rings = [list(zip(q[::2], q[1::2], strict=True)) for q in g]
                    shape = Polygon(rings[0], rings[1:])
                    self.assertTrue(
                        shape.is_valid and shape.area > 0, (s["year"], key, i)
                    )
                    self.assertTrue(all(-1000 <= x <= 2500 for x in shape.bounds))
            for key in ("bridges", "coast", "limit"):
                for r in p.get(key, []):
                    self.assertTrue(
                        LineString(list(zip(r[::2], r[1::2], strict=True))).is_valid
                    )

    def test_goerck_plan(self):
        plate = read("plates/1803.json")
        self.assertTrue(
            (PUBLIC / "originals/1803-key.webp").read_bytes().startswith(b"RIFF")
        )

        def rings(coords):
            shell, *holes = [list(zip(r[::2], r[1::2], strict=True)) for r in coords]
            return Polygon(shell, holes)

        def independent(polys):
            self.assertTrue(all(g.is_valid and g.area > 0 for g in polys))
            merged = union_all(polys)
            self.assertAlmostEqual(sum(g.area for g in polys), merged.area, places=4)
            return merged

        self.assertGreaterEqual(len(plate["blocks"]), 219)
        self.assertGreaterEqual(len(plate["piers"]), 25)
        self.assertGreaterEqual(len(plate["labels"]), 30)
        errors = sorted(plate["registrationMetres"].values())
        self.assertEqual(len(errors), 8)
        self.assertLess(max(errors), 50)
        self.assertLess((errors[3] + errors[4]) / 2, 20)
        land = rings(plate["land"][0])
        blocks = independent([rings(g) for g in plate["blocks"]])
        docks = independent([rings(g) for g in plate["piers"]])
        self.assertLess(blocks.difference(land.buffer(0.2)).area, 0.01)
        self.assertLess(docks.intersection(land.buffer(-0.2)).area, 0.01)
        sites = independent([rings([s["ring"]]) for s in plate["sites"]])
        by_number = {s["number"]: s["name"] for s in plate["sites"]}
        self.assertGreaterEqual(len(by_number), 37)
        self.assertEqual(by_number[36], "Hospital")
        self.assertEqual(by_number[2], "Trinity Church")
        self.assertEqual(by_number[42], "Oswego market")
        reserve = independent([rings(g) for g in plate["reserve"]])
        self.assertTrue(reserve.contains(sites))
        self.assertTrue(reserve.contains(rings(plate["pond"][0])))
        self.assertGreater(blocks.difference(reserve).area, 0.95 * blocks.area)
        self.assertTrue(land.contains(sites))
        self.assertTrue(blocks.disjoint(rings(plate["pond"][0])))

    def test_evidence(self):
        for s in self.catalog:
            if s["year"] >= 1898:
                continue
            p = read(f"plates/{s['year']}.json")
            if s["year"] < 1900:
                self.assertLess(p["checkMetres"], 60)
            if s["year"] not in [1854, 2026]:
                self.assertNotIn("buildings", p)
        self.assertGreater(len(read("plates/1854.json")["buildings"]), 10000)
        self.assertGreater(len(read("plates/2026.json")["buildings"]), 2000)
        self.assertNotEqual(
            read("plates/1660.json")["land"], read("plates/1755.json")["land"]
        )

    def test_reference_coverage(self):
        from shapely import Point

        reference = read("reference/index.json")
        polygons = [Polygon(list(zip(r[::2], r[1::2]))) for r in reference["clip"]]

        def includes(lon, lat):
            p = Point(700 + (lon + 74.01) * 57392, 770 - (lat - 40.707) * 75520.8)
            return sum(g.covers(p) for g in polygons) % 2

        for xy in [
            (-74.01, 40.707),
            (-73.949, 40.649),
            (-73.82, 40.73),
            (-73.864, 40.853),
            (-74.15, 40.58),
        ]:
            self.assertTrue(includes(*xy))
        for xy in [
            (-74.043, 40.728),
            (-74.028, 40.744),
            (-74.175, 40.735),
            (-74.22, 40.66),
        ]:
            self.assertFalse(includes(*xy))
        names = set()
        for key in reference["keys"]:
            for level, name, line, start, end in read(f"reference/{key}.json"):
                self.assertTrue(1855 <= start < end)
                self.assertTrue(len(line) >= 4 and len(line) % 2 == 0)
                self.assertIn(level, (0, 1, 2))
                names.add(name)
        self.assertTrue(
            {"Broadway", "Flatbush Ave", "Queens Blvd", "Grand Concourse", "Hylan Blvd"}
            <= names
        )

    def test_crossings(self):
        spans = read("reference/crossings.json")
        names = {row["name"]: row["year"] for row in spans}
        for key, year in [
            ("Brooklyn", 1883),
            ("Manhattan", 1909),
            ("Queensboro", 1909),
            ("Williamsburg", 1903),
        ]:
            self.assertEqual(names[key + " Bridge"], year)
        for row in spans:
            self.assertTrue(row["source"].startswith("https://"))
            line = row["line"]
            path = LineString(list(zip(line[::2], line[1::2])))
            self.assertTrue(path.is_valid)
            self.assertAlmostEqual(path.length, row["length"], delta=1)
        for key in read("reference/index.json")["keys"]:
            for _, name, _, start, end in read(f"reference/{key}.json"):
                self.assertNotIn(
                    name,
                    {
                        "Brooklyn Brg",
                        "Manhattan Brg",
                        "Queensboro Brg",
                        "Williamsburg Brg",
                        "Holland Tunl",
                        "George Washington Brg",
                    },
                )

    def test_building_profiles(self):
        def profile(bid):
            return read(f"stories/city-{bid % 256}.json")[str(bid)]

        self.assertEqual(
            profile(1015862)[5:8],
            ["Empire State Building", "350 Fifth Avenue", "Commercial, offices"],
        )
        self.assertIn("Fuller Co. (bldr)", profile(1016278)[8])
        self.assertEqual(
            read(f"stories/library-{35628409 % 64}.json")["35628409"][:4],
            ["Merchants Bank", "42 Wall Street", "Bank", "brick"],
        )
        self.assertGreater(
            sum(len(read(f"stories/city-{i}.json")) for i in range(256)), 1000000
        )

    def test_fort_and_water_gate(self):
        castello = read("plates/1660.json")
        # The eastern end of Wall reaches the Water Gate at Pearl.
        self.assertLess(math.dist(castello["wall"][-1][-2:], [819, 883]), 12)
        self.assertTrue(castello["canals"])
        self.assertFalse(castello.get("parks"))
        miller = read("plates/1695.json")

        def polygon(poly):
            return Polygon(list(zip(poly[0][::2], poly[0][1::2])))

        common = polygon(miller["common"][0])
        self.assertTrue(polygon(miller["land"][0]).covers(common))
        self.assertTrue(
            all(polygon(block).disjoint(common) for block in miller["blocks"])
        )
        green = dict(read("reference/planning.json")["parks"])[1733]
        self.assertGreater(polygon(green).intersection(common).area / common.area, 0.95)
        self.assertTrue(polygon(miller["land"][0]).covers(polygon(green)))

    def test_dated_roads_and_plans(self):
        index = read("reference/index.json")
        planning = read("reference/planning.json")
        self.assertEqual(
            [y for y, lines in planning["plan"] if lines], [1811, 1838, 1857]
        )
        self.assertEqual(
            {name: y for y, name, _ in planning["cuts"]},
            {"7th Ave S": 1917, "6th Ave": 1930},
        )
        park_dates = [y for y, _ in planning["parks"]]
        self.assertEqual(park_dates, sorted(set(park_dates)))
        self.assertEqual(park_dates[0], 1733)
        for name, minimum in [
            ("7th Ave S", 1917),
            ("Grand Concourse", 1909),
            ("Harlem River Dr", 1898),
            ("F D R Dr", 1947),
            ("Henry Hudson Pkwy", 1947),
        ]:
            years = [year for _, n, _, year, _ in index["major"] if n == name]
            self.assertGreaterEqual(min(years), minimum)
        self.assertIn("1886", planning["water"])
        self.assertGreater(len(planning["waterfront"]["piers"]), 40)

    def test_regional_street_continuity(self):
        index = read("reference/index.json")
        surveys = self.catalog[4]["streetSurveys"]
        self.assertEqual(
            surveys, json.loads((ROOT / "data/early-surveys.json").read_text())
        )
        self.assertEqual(len({s["key"] for s in surveys}), 8)
        nypl = {1855, 1857, 1886, 1893, 1894}
        # Both representations must retain the earlier matches at the handoff.
        totals = []
        for keys in ([None], index["keys"]):
            before = after = 0
            sources = set()
            for key in keys:
                rows = index["major"] if key is None else read(f"reference/{key}.json")
                for _, name, points, start, end in rows:
                    if start in (1855, 1886):
                        self.assertIn(
                            end, (1898, 65535)
                        )  # NYPL trace or matched property atlas
                    else:
                        self.assertEqual(end, 1898 if start in nypl else 65535)
                    if start > 1898:
                        continue
                    sources.add(start)
                    length = (
                        sum(
                            math.hypot(
                                points[i] - points[i - 2], points[i + 1] - points[i - 1]
                            )
                            for i in range(2, len(points), 2)
                        )
                        / 680
                    )
                    if start < 1898:
                        before += length
                    if end > 1898:
                        after += length
            self.assertTrue({1860, 1865, 1868, 1889, 1891, 1897} <= sources)
            self.assertGreater(before, 1800)
            self.assertGreater(after, before * 0.95)
            self.assertLess(after, before * 1.25)
            totals.append((before, after))
        for overview, detail in zip(*totals):
            self.assertAlmostEqual(overview / detail, 1, delta=0.01)
