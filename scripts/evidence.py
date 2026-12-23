"""Build a dated, spatially tiled evidence ledger without using missing features as deaths."""

import sys, struct, json, gzip
from collections import Counter, defaultdict
import numpy as np
import shapely as shp
from acquire_city import CITY, CACHE, ROOT, building_inventory
from regional import coords, grid, X0, Y0, W

T = 1024
OUTPUT = ROOT / "public" / "evidence"
OUTPUT.mkdir(exist_ok=True)
NYPL = 1
SURVIVOR = 2
REMOVED = 3


def inventory_year(year):
    """Use the reported year. Unknown dates can only attest to inventory presence."""
    return year if year > 0 else 2026


def flatten(ring):
    return [round(v * 10) for lon, lat, *_ in ring for v in coords(lon, lat)]


def footprints(g):
    if not g or g["type"] not in ("Polygon", "MultiPolygon"):
        return
    for rings in (
        g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
    ):
        if len(rings[0]) < 4:
            continue
        result = flatten(rings[0])
        if result[:2] == result[-2:]:
            result = result[:-2]
        if len(result) >= 6:
            yield result


def partition(rows):
    for row in rows:
        p = row[-1]
        key = (p[0] // (T * 10), p[1] // (T * 10))
        if -14 <= key[0] < 19 and -16 <= key[1] < 17:
            yield key, row


def library():
    for filename in ["perris.geojson", "bi-full.geojson"]:
        for feat in json.load(open(CACHE / filename))["features"]:
            m = feat["properties"]
            if m["type"] != "st:Building":
                continue
            for p in footprints(feat["geometry"]):
                yield [
                    NYPL,
                    int(m["id"]),
                    int(m["validSince"]),
                    0,
                    int(m["data"].get("mapId", 0)),
                    p,
                ]


def municipal(file, kind):
    for item in json.load(gzip.open(file)):
        if kind == REMOVED and item.get("last_status_type") != "Demolition":
            continue
        if item.get("feature_code") in ("1003", "5100"):
            continue
        year = int(float(item.get("construction_year") or 0))
        end = int(float(item.get("demolition_year") or 0))
        if year > 2026:
            continue
        if kind == REMOVED and not (1600 <= year < end <= 2026):
            continue
        for p in footprints(item.get("the_geom")):
            yield [kind, int(item["objectid"]), year, end, int(item.get("bin") or 0), p]


def extract():
    # Cache independently per input page. Re-running after a network interruption is inexpensive.
    parts = building_inventory() / "batches"
    parts.mkdir(exist_ok=True)
    jobs = [("nypl", library())]
    for k, n in [(REMOVED, "demolished"), (SURVIVOR, "standing")]:
        for file in sorted(building_inventory().glob(n + "-*.json.gz")):
            jobs.append((file.stem, municipal(file, k)))
    for name, rows in jobs:
        if (parts / name / "done").exists():
            continue
        group = defaultdict(list)
        for key, row in partition(rows):
            group[key].append(row)
        folder = parts / name
        folder.mkdir(exist_ok=True)
        for (x, y), records in group.items():
            (folder / f"{x}_{y}").write_text(json.dumps(records, separators=(",", ":")))
        (folder / "done").touch()
        print("partition", name, flush=True)


def geometry(p):
    poly = shp.Polygon(np.array(p).reshape(-1, 2) / 10)
    return poly if poly.is_valid else poly.buffer(0)


def candidate(old, new, intersection, a, b):
    if a <= 0 or b <= 0:
        return None
    coverage = intersection / a
    iou = intersection / (a + b - intersection)
    if new[0] == NYPL and new[2] > old[2] and iou >= 0.55:
        return "reobserved"
    if (
        new[0] != NYPL
        and new[2]
        and new[2] - (5 if new[2] < 2002 else 1) > old[2]
        and coverage >= 0.80
    ):
        return "replacement"
    if new[0] == REMOVED and new[2] <= old[2] and new[3] > old[2] and iou >= 0.65:
        return "demolition"
    return None


def born(r):
    if r[0] == NYPL:
        return float(r[2])
    value = inventory_year(r[2])
    if len(r) > 6 and r[0] == SURVIVOR:
        value = max(value, r[6][0])
    return min(value, r[3] - 0.1 if r[3] else 2026.0)


def correspond(rows):
    """Compute overlaps in the original common grid. Never use absence as evidence."""
    links = {}
    if not any(r[0] == NYPL for r in rows):
        return links
    geoms = np.array([geometry(r[5]) for r in rows], dtype=object)
    tree = shp.STRtree(geoms)
    ii = np.asarray([i for i, r in enumerate(rows) if r[0] == NYPL], dtype=int)
    i, j = tree.query(geoms[ii], predicate="intersects")
    i = ii[i]
    use = np.array(
        [rows[a][2] < rows[b][2] or rows[b][0] == REMOVED for a, b in zip(i, j)],
        dtype=bool,
    )
    i, j = i[use], j[use]
    area = shp.area(geoms)
    overlap = shp.area(shp.intersection(geoms[i], geoms[j]))
    for a, b, common in zip(i, j, overlap):
        how = candidate(rows[a], rows[b], common, area[a], area[b])
        if not how:
            continue
        at = rows[b][3] if how == "demolition" else born(rows[b])
        score = common / area[a]
        if a not in links or (at, -score) < (links[a][0], -links[a][3]):
            links[a] = (at, b, how, score)
    return links


def compile_tiles():
    # Only the tile compiler needs the Census road archive for street cuts.
    from interventions import corrections

    files = defaultdict(list)
    for batch in sorted((building_inventory() / "batches").iterdir()):
        if not (batch / "done").exists():
            continue
        for p in batch.iterdir():
            if p.name != "done":
                files[p.name].append(p)
    total = Counter()
    tileindex = {}
    byyear = Counter()
    surveys = {y: grid(y) for y in [1898, 1947, 1967]}
    cross = CITY / "matches.ndjson"
    with cross.open("w") as stream:
        for key, paths in sorted(files.items()):
            rows = [r for p in paths for r in json.load(p.open())]
            tx, ty = map(int, key.split("_"))
            own = len(rows)
            if any(r[0] == NYPL for r in rows):
                # Include crossing candidates from neighboring tiles.
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        if not (dx or dy):
                            continue
                        for file in files.get(f"{tx + dx}_{ty + dy}", []):
                            for r in json.load(file.open()):
                                if (
                                    -1500 < r[5][0] - tx * T * 10 < T * 10 + 1500
                                    and -1500 < r[5][1] - ty * T * 10 < T * 10 + 1500
                                ):
                                    rows.append(r)
            if -1 <= tx <= 2 and -3 <= ty <= 0:
                corrections(rows, geometry)
            links = correspond(rows)
            out = bytearray()
            for i, r in enumerate(rows[:own]):
                kind, rid, reported, death, ref, xy = r[:6]
                start = round(born(r) * 10)
                stop = death * 10 or 65535
                reason = 0
                if (
                    len(r) > 6
                    and kind == NYPL
                    and (i not in links or links[i][0] > r[6][0])
                ):
                    stop = r[6][0] * 10
                    reason = r[6][1]
                    total["streetCut"] += 1
                elif len(r) > 6 and kind == SURVIVOR:
                    reason = r[6][1]
                    total["reconfigured"] += 1
                elif i in links:
                    at, j, how, score = links[i]
                    stop = round(at * 10)
                    reason = {"reobserved": 1, "replacement": 2, "demolition": 3}[how]
                    total[how] += 1
                    stream.write(
                        json.dumps(
                            [
                                rid,
                                rows[j][0],
                                rows[j][1],
                                how,
                                round(score, 3),
                                stop / 10,
                            ]
                        )
                        + "\n"
                    )
                elif kind == NYPL:
                    total["carried"] += 1
                total[{1: "historic", 2: "surviving", 3: "demolished"}[kind]] += 1
                if kind == NYPL:
                    byyear[reported] += 1
                # Ink under or adjacent to a site corroborates mapped development, never identity.
                match = 0
                if reported and reported < 1968 and kind != NYPL:
                    px = int((sum(xy[::2]) / (5 * len(xy)) - X0) / 2)
                    py = int((sum(xy[1::2]) / (5 * len(xy)) - Y0) / 2)
                    for k, (yr, img) in enumerate(surveys.items()):
                        if reported > yr or not (4 < px < W - 4 and 4 < py < W - 4):
                            continue
                        region = img[py - 3 : py + 4, px - 3 : px + 4]
                        if (region[:, :, 1] < 128).sum() >= 9:
                            match |= 1 << k
                            total[f"ink{yr}"] += 1
                # Header includes reported and displayed dates, endpoint reason, source ID and BIN/sheet.
                local = [
                    v - (tx if k % 2 == 0 else ty) * T * 10 for k, v in enumerate(xy)
                ]
                if max(local) > 32767 or min(local) < -32768:
                    raise ValueError("oversize feature")
                out.extend(
                    struct.pack(
                        "<HHHHIIBBH",
                        start,
                        stop,
                        reported,
                        len(local) // 2,
                        rid,
                        ref,
                        kind,
                        match,
                        reason,
                    )
                )
                out.extend(struct.pack("<" + "h" * len(local), *local))
            (OUTPUT / (key + ".bin")).write_bytes(out)
            tileindex[key] = own
    report = dict(counts=total, observations=byyear, tiles=tileindex)
    (OUTPUT / "index.json").write_text(json.dumps(report, indent=2) + "\n")
    print(total, byyear, flush=True)


if __name__ == "__main__":
    extract()
    if "prepare" not in sys.argv:
        assert (building_inventory() / "standing-total.json").exists(), (
            "Complete the citywide download first"
        )
        compile_tiles()
