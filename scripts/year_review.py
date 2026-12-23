"""Replay annual city and borough totals against the independent input partitions.
Retain discrepancies: another publication or inventory is not a construction event.
"""

import csv, json, struct
from collections import defaultdict, Counter
import numpy as np
import shapely as shp
from visibility import DIR, masks
from acquire_city import building_inventory
from record_dates import DATA, CITY, lpc_dates, single_lots, observations, LANDMARKS
from route_history import PARK
from museum import BIN, FINAL, WINGS

BORO = ["", "Manhattan", "Bronx", "Brooklyn", "Queens", "Staten Island"]
R = DIR.parent / "reference"


def read(f):
    return json.loads(f.read_text())


def review():
    limits = masks()
    dates = lpc_dates()
    lots = single_lots()
    edits = observations()
    decisions = read(DATA / "reconciled-dates.json")["records"]
    sheets = read(DIR.parent / "atlas-sheets.json")
    periods = defaultdict(Counter)
    checks = Counter()
    issues = []

    def period(b, category, first, last=2027):
        first = max(1660, first)
        if first < last:
            periods[b, first][category] += 1
            periods[b, last][category] -= 1

    boundaries = read(R / "planning.json")["regions"]
    boroughs = [
        shp.union_all(
            [shp.Polygon(np.reshape(line, (-1, 2))) for line in boundaries[str(b)]]
        )
        for b in range(1, 6)
    ]
    tree = shp.STRtree(boroughs)
    shp.prepare(boroughs)
    batches = list((building_inventory() / "batches").glob("*/done"))
    assert len(batches) > 30
    for key, n in read(DIR / "index.json")["tiles"].items():
        raw = {}
        for done in batches:
            path = done.parent / key
            if path.exists():
                for t, r, y, death, b, *_ in read(path):
                    raw[t, r] = y, death, b
        buf = (DIR / (key + ".bin")).read_bytes()
        entries = []
        points = []
        x0, y0 = map(int, key.split("_"))
        off = 0
        for j in range(n):
            s, e, y, size, r, b, t, ink, w, x, y0local = struct.unpack_from(
                "<4H2I2BH2h", buf, off
            )
            off += 20 + 4 * size
            entries.append((s, e, y, r, b, t, w))
            points.append([x0 * 1024 + x / 10, y0 * 1024 + y0local / 10])
        assert off == len(buf)
        places = np.zeros(n, dtype=int)
        x, y = np.asarray(points).T
        for borough, poly in enumerate(boroughs, 1):
            places[shp.contains_xy(poly, x, y)] = borough
        missing = places == 0
        if missing.any():
            places[missing] = tree.nearest(shp.points(x[missing], y[missing])) + 1
        for j, (s, e, y, r, b, t, w) in enumerate(entries):
            until, today = limits.get(key, {}).get(j, (e, t == 2))
            place = int(places[j])
            if t in (2, 3) and b // 1000000 in range(1, 6):
                place = b // 1000000
            checks[str(t)] += 1
            if t in (1, 2, 3):
                original, death, ref = raw[t, r]
                if t == 1:
                    assert s == y * 10 and (
                        original == y or (original == 1854 and y in [1852, 1853])
                    )
                else:
                    assert (original, ref) == (y, b)
                    if t == 3:
                        assert e == death * 10 and not today
                        assert s == y * 10
                    else:
                        assert not today or until == 65535
                        if w >= 8:
                            db, reported, _, source, start, reason = decisions[str(r)]
                            assert (db, reported, start, reason) == (b, y, s, w)
                            if w == 8:
                                assert dates[b] == source == s / 10
                            elif w == 9:
                                assert (
                                    lots[b] == source
                                    and not y
                                    and s == source * 10
                                )
                            elif w == 10:
                                assert not y and source == edits[r, b] == s / 10
                            elif w == 11:
                                assert s / 10 == (
                                    FINAL if b == BIN else LANDMARKS[str(b)][0]
                                )
                            else:
                                raise AssertionError(w)
                        elif not w:
                            assert s == (y or 2026) * 10
                        if today:
                            if s > 20250:
                                category = "reported2026" if y else "inventoryOnly"
                                checks[category] += 1
                                if not y:
                                    issues.append(
                                        [
                                            place,
                                            r,
                                            b,
                                            y,
                                            s,
                                            "inventory only",
                                            edits.get((r, b)),
                                        ]
                                    )
                            for label, lookup in [("LPC", dates), ("PLUTO", lots)]:
                                if b in lookup:
                                    checks[label + "Comparable"] += 1
                                    other = lookup[b]
                                    if abs(s / 10 - other) > 10 and w != 11:
                                        issues.append([place, r, b, y, s, label, other])
                                        checks[label + "Disagreement"] += 1
                                        period(
                                            place,
                                            label + "Mismatch",
                                            min(other, (s + 9) // 10),
                                            max(other, (s + 9) // 10),
                                        )
            elif t == 4:
                assert sheets[str(b)]["year"] == y == s / 10
            else:
                assert t == 5 and b == BIN and y in WINGS and s == 10 * y
            first = (s + 9) // 10
            last = 2027 if today else min(2026, (until + 9) // 10)
            if until <= s or (first == 2026 and not today):
                continue
            # A footprint visible for a fraction of a year may enter and
            # leave between two annual snapshots. Count both events.
            if t == 4:
                period(place, "groups", first, last)
            else:
                period(place, "outlines", first, last)
                periods[place, max(1660, first)]["entered"] += 1
                periods[place, last]["exited"] += 1
                if t == 2 and w == 10:
                    period(place, "editOnly", first, last)
                if b == BIN and t in (2, 5):
                    period(place, "met", first, last)
    for key in read(R / "index.json")["keys"]:
        for level, name, xy, s, e in read(R / (key + ".json")):
            g = shp.LineString(np.reshape(xy, (-1, 2)))
            b = int(tree.nearest(g.interpolate(0.5, normalized=True))) + 1
            if (
                b == 1
                and name in PARK
                and 2200 < xy[0] < 4250
                and -6400 < xy[1] < -3500
            ):
                assert s == PARK[name], name
                checks["parkStreetSections"] += 1
            periods[b, s]["streetKm"] += g.length / 680
            periods[b, e]["streetKm"] -= g.length / 680
            checks["streetSections"] += 1
    for code, name, acq, inspection, y in read(DATA / "park-dates.json")["parks"]:
        b = " MXBQR".index(code[0])
        period(b, "parkProperties", y)
        checks["parkProperties"] += 1
        if not acq and y == 2026:
            checks["parksWithoutDate"] += 1
        if inspection and inspection < y:
            checks["earlierParkInspections"] += 1
    for bridge in read(R / "crossings.json"):
        assert bridge["source"].startswith("https://")
        period(0, "crossings", bridge["year"])
    balances = [Counter() for _ in BORO]
    out = []
    for obs in read(DATA / "chronology.json"):
        year = obs["year"]
        for b in range(6):
            balances[b].update(periods[b, year])
            if b:
                out.append(
                    [
                        year,
                        BORO[b],
                        *[
                            balances[b][k]
                            for k in [
                                "outlines",
                                "groups",
                                "parkProperties",
                                "editOnly",
                                "LPCMismatch",
                                "PLUTOMismatch",
                            ]
                        ],
                        round(balances[b]["streetKm"], 3),
                        periods[b, year]["entered"],
                        periods[b, year]["exited"],
                    ]
                )
        city = sum(balances, Counter())
        assert city["met"] == int(year >= 1880)
        assert (
            city["outlines"] == obs["roofs"] and city["groups"] == obs["buildingGroups"]
        )
        assert abs(city["streetKm"] - obs["streetKm"]) < 0.051
        if year > 1660:
            for field in ("entered", "exited"):
                assert (
                    sum(periods[b, year][field] for b in range(1, 6)) == obs[field]
                ), (
                    year,
                    field,
                    sum(periods[b, year][field] for b in range(1, 6)),
                    obs[field],
                )
        assert city["crossings"] == sum(
            row["year"] <= year for row in read(R / "crossings.json")
        )

    def save(name, headers, rows):
        with (DATA / name).open("w") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(headers.split())
            w.writerows(rows)

    save(
        "borough-years.csv",
        "year borough outlines groups parkProperties editOnly LPCMismatch PLUTOMismatch streetKm entered exited",
        out,
    )
    save(
        "date-review.csv",
        "boroughCode objectId bin reportedYear shownFromTenths comparison comparisonYear",
        issues,
    )
    checks["boroughYears"] = len(out)
    print(checks)
    (DATA / "year-review.json").write_text(
        json.dumps(checks, indent=2, sort_keys=True) + "\n"
    )


if __name__ == "__main__":
    review()
