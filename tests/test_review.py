"""Guard the delivery files and the intermediate plans against loss of coverage."""

import json, sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from quality import REPORT, PUBLIC, DATA, read, check


class Review(unittest.TestCase):
    def test_delivery(self):
        data = json.loads(json.dumps(check()))
        self.assertEqual(data, read(REPORT))
        self.assertEqual(
            set(data["sheets"]),
            {"manhattan", "brooklyn", "bronx", "queens", "richmond"},
        )
        self.assertEqual(data["yearsChecked"], 367)
        self.assertGreaterEqual(data["propertySheets"], 162)
        self.assertGreater(data["groupObservationsShown"], 35000)

    def test_crossings_over_time(self):
        from street_review import audit, OUT

        flags = audit()
        self.assertEqual(flags, read(OUT)["flags"])
        self.assertFalse(any(row[0] == 4 for row in flags))
        self.assertLessEqual(len({(r[0], r[1]) for r in flags}), 214)

    def test_intermediate_sources(self):
        plans = read(DATA / "country.json")
        self.assertEqual([p["year"] for p in plans], [1767, 1797, 1817])
        cat = {
            s["year"]: s
            for r in read(PUBLIC / "sources.json")
            for s in r.get("intermediate", [])
        }
        for row in plans:
            year = row["year"]
            self.assertEqual(row["url"], cat[year]["url"])
            self.assertGreaterEqual(len(row["anchors"]), 7)
            self.assertGreater(row["controls"], 6)
            self.assertLessEqual(row["medianCheckMetres"], 70)
            p = read(PUBLIC / f"plates/{year}.json")
            self.assertEqual(row["blockCount"], len(p["blocks"]))
        for y, previous in [(1797, [1767]), (1803, [1767, 1797])]:
            self.assertEqual(
                read(PUBLIC / f"plates/{y}.json")["context"]["years"], previous
            )

    def test_ratzer_street_evidence(self):
        import numpy as np
        import shapely as shp
        from country import Adjust, world
        import ratzer_streets as streets

        a = Adjust(1767)
        plate = read(PUBLIC / "plates/1767.json")
        phases = plate["streetPhases"]
        self.assertEqual([p["year"] for p in phases], [1767, 1774, 1782, 1784])
        self.assertEqual(
            [p["label"][0] for p in phases],
            ["KING’S HIGHWAY", "CHATHAM ST.", "CHATHAM ST.", "CHATHAM ST."],
        )
        initial, renamed, partial, revised = phases
        self.assertFalse(initial["confirmed"] or renamed["confirmed"])
        self.assertEqual(initial["planned"], renamed["planned"])
        self.assertCountEqual(
            initial["planned"], partial["confirmed"] + partial["planned"]
        )
        self.assertEqual(len(partial["confirmed"]), 8)
        self.assertTrue(partial["planned"])
        self.assertEqual(partial["confirmed"], revised["confirmed"])
        self.assertFalse(revised["planned"])

        def lines(paths):
            return shp.union_all([shp.LineString(np.reshape(p, (-1, 2))) for p in paths])

        # A second solid stroke or a cut through the block wash can make a
        # proposal look open. Only allow point intersections at junctions.
        planned = lines(initial["planned"])
        self.assertEqual(planned.intersection(lines(plate["lanes"])).length, 0)
        self.assertEqual(
            lines(partial["confirmed"]).intersection(lines(partial["planned"])).length,
            0,
        )
        for rings in plate["reserve"]:
            outer, *holes = [np.reshape(r, (-1, 2)) for r in rings]
            town = shp.Polygon(outer, holes)
            self.assertLess(planned.intersection(town).length, 1)
        # No north-south street runs through the middle of the Great Square.
        middle = a.forward(shp.Point(world((365, 670))))
        self.assertGreater(planned.distance(middle), 40)
        natural = read(PUBLIC / "reference/planning.json")["natural"]
        pond = shp.Polygon(np.reshape(natural["pond"][0], (-1, 2)))
        self.assertGreater(pond.distance(lines(plate["lanes"])), 3.6)
        broadway = lines([a.path(streets.BROADWAY)])
        self.assertEqual(len(plate["parks"]), 2)
        for park in plate["parks"]:
            self.assertGreater(shp.Polygon(np.reshape(park[0], (-1, 2))).distance(broadway), 4)
        bowery = a.path(streets.BOWERY)
        self.assertIn(bowery, plate["lanes"])
        self.assertEqual(natural["path"], [bowery])
        self.assertEqual(bowery[:2], a.path(streets.CHATHAM)[-2:])
        self.assertEqual(bowery[:2], a.path(streets.DIVISION)[:2])
