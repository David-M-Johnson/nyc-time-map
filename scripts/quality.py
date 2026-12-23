"""Independent release checks on serialized records. Fails on an unexplained omission."""

import json
import struct
from collections import Counter, defaultdict
import numpy as np
import shapely as shp
from visibility import DIR, masks
from chronology import review_years
from repair import LOG, inspect_tile

PUBLIC = DIR.parent
DATA = PUBLIC.parent / "data"
REPORT = DATA / "quality.json"


def read(path):
    return json.loads(path.read_text())


def check():
    sheet = read(PUBLIC / "atlas-sheets.json")
    library = read(PUBLIC / "sources.json")
    source = {s["year"]: s for r in library for s in [r, *r.get("intermediate", [])]}
    index = read(DIR / "index.json")
    record = read(LOG)
    display = masks()
    counts = Counter()
    hidden = Counter()
    edited = Counter()
    accepted = Counter()
    # Ensure all suppressed shapes, even those with undefined interiors, are
    # retained in the original ledger and cannot turn up in Today's census.
    for key, n in index["tiles"].items():
        buf = (DIR / (key + ".bin")).read_bytes()
        offsets, polys = inspect_tile(buf, n)
        bad = set(np.flatnonzero(~shp.is_valid(polys)))
        edits = record.get(key, {})
        assert bad == {int(i) for i, v in edits.items() if v["display"] is None}, key
        if edits:
            for i, item in edits.items():
                at = offsets[int(i)]
                assert struct.unpack_from("<I", buf, at + 8)[0] == item["id"]
                if item["display"] is None:
                    assert display[key][int(i)] == (
                        struct.unpack_from("<H", buf, at)[0],
                        0,
                    )
                    edited["withheld"] += 1
                else:
                    assert np.array_equal(
                        polys[int(i)].exterior.coords[:-1], item["display"]
                    )
                    edited["repaired"] += 1
        mask = display.get(key, {})
        for i, at in enumerate(offsets):
            start, stop, year, _, rid, ref, kind = struct.unpack_from("<4H2IB", buf, at)
            until, today = mask.get(i, (stop, kind == 2))
            assert 0 < start <= until <= stop and kind in (1, 2, 3, 4, 5)
            counts[kind] += 1
            if start == until and not today:
                hidden[kind] += 1
            if kind == 4 and start < until:
                accepted[str(ref)] += 1
    assert sum(counts.values()) == sum(index["tiles"].values())
    planning = read(PUBLIC / "reference/planning.json")
    ref = read(PUBLIC / "reference/index.json")

    def ring(xy):
        a = np.reshape(xy, (-1, 2))
        return shp.Polygon(a)

    def lines(batch):
        for g in batch:
            r = ring(g)
            assert r.is_valid and r.area > 0 and np.isfinite(r.bounds).all()
        return len(batch)

    areas = {
        "currentLand": ref["land"],
        "cityClip": ref["clip"],
        "outer": planning["outer"],
        "surrounding": planning["surrounding"],
        "boroughs": sum(planning["regions"].values(), []),
        "shores": sum(planning["water"].values(), []),
        "parks": sum((a for _, a in planning["parks"]), []),
        "wetland": planning["natural"]["wet"],
        "pond": planning["natural"]["pond"],
        "sheetCoverage": sum((r["area"] for r in sheet.values()), []),
    }
    regions = {k: lines(paths) for k, paths in areas.items()}

    def streets(rows):
        seen = set()
        for level, name, xy, start, stop in rows:
            path = tuple(zip(xy[::2], xy[1::2], strict=True))
            line = shp.LineString(path)
            assert (
                line.is_valid
                and line.length > 0
                and 1660 <= start < stop
                and start <= 2026
            )
            k = (min(path, path[::-1]), stop)
            assert k not in seen, (name, start, stop)
            seen.add(k)
        return len(seen)

    roads = sum(
        streets(read(PUBLIC / "reference" / (k + ".json"))) for k in ref["keys"]
    )

    def image(path):
        with (PUBLIC / path.lstrip("/")).open("rb") as file:
            header = file.read(12)
            assert header[:4] == b"RIFF" and header[8:] == b"WEBP", path

    property_maps = defaultdict(Counter)
    for k, row in sheet.items():
        assert row["url"].startswith("https://digitalcollections.nypl.org/items/")
        assert row["controls"] >= 4 and row["medianFitMetres"] <= 7.4
        assert (
            row["regions"] >= accepted[k]
            and row["area"]
            and min(row["original"][2:]) > 0
        )
        image("originals/atlas/" + k + ".webp")
        property_maps[row["borough"]][row["year"]] += 1
    plans = {}
    for year, s in source.items():
        if year >= 1898:
            continue
        p = read(PUBLIC / f"plates/{year}.json")
        assert p["year"] == year and s["url"].startswith("https://")
        image(f"originals/{year}.webp")
        if "engraving" in p:
            image(p["engraving"])
        if "context" in p:
            image(p["context"]["image"])
            assert all(z < year for z in p["context"]["years"])
        for layer in (
            "land",
            "reserve",
            "pond",
            "parks",
            "blocks",
            "piers",
            "canals",
            "common",
        ):
            for batch in p.get(layer, []):
                outer, *holes = [np.reshape(x, (-1, 2)) for x in batch]
                shape = shp.Polygon(outer, holes)
                assert shape.is_valid and shape.area > 0, (year, layer)
        plans[year] = len(p["blocks"])
    a = read(DATA / "chronology.json")
    assert sum(accepted.values()) == sum(x["groupsEntered"] for x in a)
    flags = read(PUBLIC / "reference/street-review.json")["flags"]
    return dict(
        roadIntersectionFlags=len(flags),
        flaggedRecords=len(set((r[0], r[1]) for r in flags)),
        rows=sum(counts.values()),
        byKind=counts,
        geometry=edited,
        neverDrawnByKind=hidden,
        groupObservationsShown=sum(accepted.values()),
        propertySheets=len(sheet),
        sheets=property_maps,
        streetMatches=sum(s["streetMatches"] for s in sheet.values()),
        streetSections=roads,
        overviewSections=streets(ref["major"]),
        areaRings=regions,
        crossings=len(read(PUBLIC / "reference/crossings.json")),
        localPlanBlocks=plans,
        yearsChecked=len(a),
        review=[r["year"] for r in review_years(a)],
        registrationChecksMetres={
            r["year"]: r["medianCheckMetres"] for r in read(DATA / "country.json")
        },
        scope="Structural and chronology checks. Registration uncertainty and gaps in survey coverage remain. A group can be several buildings.",
    )


if __name__ == "__main__":
    result = check()
    REPORT.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(REPORT, result["rows"], result["geometry"])
