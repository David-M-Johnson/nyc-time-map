"""Resolve the NYPL collection year against the first four Perris volume indexes.

Only change observation dates for unambiguous spatial matches. Keep the raw
collection and all building identifiers. Never infer a construction date.
"""

import json, re, struct
from collections import Counter
import numpy as np
import shapely as shp
from acquire_city import CACHE, ROOT, fetch
from regional import coords
from visibility import DIR

INDEX = "https://spacetime-nypl-org.s3.amazonaws.com/datasets/group-maps/maps-by-decade.all.json"
SOURCE = ROOT / "data/perris-plates.json"


def plates():
    if SOURCE.exists():
        return json.loads(SOURCE.read_text())
    path = CACHE / "nypl-index.json"
    fetch((path, INDEX))
    out = []
    for f in json.loads(path.read_text())["features"]:
        p = f["properties"]
        plate = re.search(r"Plate (\d+)", p["name"])
        if p["year"] != 1852 or not plate:
            continue
        number = int(plate[1])
        # NYPL indexes the whole set under 1852. Boundaries come from
        # its georeferenced sheets. Titles in the bound volumes date them.
        volume = next(
            i for i, end in enumerate((12, 24, 38, 56, 98), 1) if number <= end
        )
        out.append(
            dict(
                id=p["id"],
                uuid=p["uuid"],
                title=p["name"],
                sheet=number,
                year=1852 if volume <= 2 else 1853 if volume <= 4 else 1854,
                geometry=f["geometry"],
            )
        )
    assert len(out) == 95
    SOURCE.write_text(json.dumps(out, separators=(",", ":")) + "\n")
    return out


def apply():
    records = plates()
    shapes = [
        shp.transform(
            shp.geometry.shape(r["geometry"]), coords, interleaved=False
        ).buffer(0)
        for r in records
    ]
    tree = shp.STRtree(shapes)
    index = json.loads((DIR / "index.json").read_text())
    counts = Counter()
    for key, n in index["tiles"].items():
        x, y = map(int, key.split("_"))
        if not tree.query(
            shp.box(
                x * 1024 - 200,
                y * 1024 - 200,
                (x + 1) * 1024 + 200,
                (y + 1) * 1024 + 200,
            )
        ).size:
            continue
        path = DIR / (key + ".bin")
        buf = bytearray(path.read_bytes())
        i = 0
        polys = []
        offsets = []
        for _ in range(n):
            year, size = struct.unpack_from("<HH", buf, i + 4)
            if buf[i + 16] == 1 and year in (1852, 1853, 1854):
                xy = np.frombuffer(buf, "<i2", 2 * size, i + 20).reshape(-1, 2) / 10 + [
                    1024 * x,
                    1024 * y,
                ]
                polys.append(shp.Polygon(xy))
                offsets.append(i)
            i += 20 + size * 4
        if not polys:
            continue
        buildings = shp.buffer(polys, 0)
        a, b = tree.query(buildings, predicate="intersects")
        overlap = shp.area(
            shp.intersection(buildings[a], np.asarray(shapes)[b])
        ) / np.maximum(0.001, shp.area(buildings[a]))
        matches = {}
        for j, k, score in zip(a, b, overlap):
            if score >= 0.1:
                matches.setdefault(j, []).append((score, k))
        for j, i in enumerate(offsets):
            year = 1854
            ref = 0
            candidates = matches.get(j, [])
            if candidates:
                coverage, k = max(candidates)
                if (
                    coverage >= 0.90
                    and len({records[m]["year"] for _, m in candidates}) == 1
                ):
                    year = records[k]["year"]
                    ref = records[k]["id"]
            struct.pack_into("<H", buf, i, year * 10)
            struct.pack_into("<H", buf, i + 4, year)
            struct.pack_into("<I", buf, i + 12, ref)
            counts[year] += 1
        path.write_bytes(buf)
    assert sum(counts.values()) == 61687, counts
    index["observations"].update(counts)
    # Normalize string keys so repeated builds cannot add duplicate JSON fields.
    for year in counts:
        index["observations"].pop(str(year), None)
    (DIR / "index.json").write_text(json.dumps(index, indent=2) + "\n")
    print("Perris volume matches and collection fallback", counts, flush=True)


if __name__ == "__main__":
    apply()
