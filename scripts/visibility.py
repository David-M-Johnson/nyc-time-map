"""Select one drawable history across source and file boundaries. Never edit archival lifetimes."""

from collections import defaultdict
import json, struct
from pathlib import Path
import numpy as np
import shapely as shp

DIR = Path(__file__).resolve().parents[1] / "public/evidence"
TODAY = 20260


def read_tile(key):
    tx, ty = map(int, key.split("_"))
    data = (DIR / (key + ".bin")).read_bytes()
    i = 0
    while i < len(data):
        start, end, year, n, rid, ref, kind, ink, reason = struct.unpack_from(
            "<4H2I2BH", data, i
        )
        xy = np.frombuffer(data, "<i2", n * 2, i + 20).reshape(-1, 2)
        yield (start, end, kind, rid), xy
        i += 20 + n * 4


def collect(keys):
    # Vectorize GIS operations in strips, including every outline reaching a strip.
    rows = []
    boxes = []
    parts = []
    counts = []
    for key in keys:
        x, y = map(int, key.split("_"))
        batch, coords = zip(*read_tile(key))
        rows.extend(batch)
        counts.append(len(coords))
        sizes = np.fromiter(map(len, coords), dtype=np.int32)
        offset = sizes.cumsum() - sizes
        xy = np.concatenate(coords).astype(np.int32)
        xy += (x * 10240, y * 10240)
        boxes.append(
            np.column_stack(
                (
                    np.minimum.reduceat(xy, offset, axis=0),
                    np.maximum.reduceat(xy, offset, axis=0),
                )
            )
        )
        parts.append((offset, xy))
    return np.asarray(rows), np.concatenate(boxes), np.array(counts), parts


def strips(boxes, counts, parts):
    first = counts.cumsum() - counts
    for left in range(
        int(boxes[:, 0].min() // 20480) * 20480, int(boxes[:, 2].max()) + 1, 20480
    ):
        right = left + 20480
        ids = np.flatnonzero((boxes[:, 2] >= left) & (boxes[:, 0] < right))
        if not ids.size:
            continue
        batch = np.searchsorted(first, ids, side="right") - 1
        polygons = []
        for k in np.unique(batch):
            offsets, xy = parts[k]
            local = ids[batch == k] - first[k]
            size = np.diff(np.r_[offsets, len(xy)])[local]
            starts = np.r_[0, size.cumsum()]
            pts = (
                xy[
                    np.arange(starts[-1])
                    + np.repeat(offsets[local] - starts[:-1], size)
                ]
                / 10
            )
            polygons.append(
                shp.from_ragged_array(
                    shp.GeometryType.POLYGON, pts, (starts, np.arange(len(starts)))
                )
            )
        polys = np.concatenate(polygons)
        invalid = ~shp.is_valid(polys)
        polys[invalid] = shp.buffer(polys[invalid], 0)
        yield left, ids, polys, shp.area(polys)


def conflicts(rows, boxes, counts, parts):
    for left, ids, g, areas in strips(boxes, counts, parts):
        a, b = shp.STRtree(g).query(g)
        take = (a < b) & (np.minimum(boxes[ids[a], 2], boxes[ids[b], 2]) < left + 20480)
        a, b = a[take], b[take]
        u, v = ids[a], ids[b]
        # Ignore neighbors that just share a wall and records from disjoint periods.
        size = np.minimum(boxes[u, 2:], boxes[v, 2:]) - np.maximum(
            boxes[u, :2], boxes[v, :2]
        )
        take = (
            (size.min(axis=1) > 0)
            & (rows[u, 0] < rows[v, 1])
            & (rows[v, 0] < rows[u, 1])
        )
        a, b = a[take], b[take]
        hit = shp.intersects(g[a], g[b])
        a, b = a[hit], b[hit]
        ratio = np.minimum(areas[a], areas[b])
        intersection = shp.intersection(g[a], g[b])
        overlap = shp.area(intersection)
        # Adjacent rowhouses share walls. Limit tolerance both relative to
        # the smaller outline and absolutely, even for a very large site.
        take = overlap > np.maximum(0.28, np.minimum(ratio * 0.03, 1.85))
        # A narrow sliver along a common wall cannot establish replacement.
        # Test the intersection itself, not bounding boxes: a diagonal seam
        # can have a long, wide box but no half-metre interior.
        seams = np.flatnonzero(take & (overlap <= ratio * 0.08))
        take[seams] = ~shp.is_empty(shp.buffer(intersection[seams], -0.35, quad_segs=2))
        yield ids[a[take]], ids[b[take]], areas, ids


def streets(rows, boxes, counts, parts, stop):
    # A mapped through-street crossing the interior contradicts a carried shape.
    # Exclude ramps, tunnels, elevated routes and named bridges.
    from shapely.geometry import LineString
    import re

    index = json.loads((DIR.parent / "reference/index.json").read_text())
    roads = []
    dates = []
    for key in index["keys"]:
        for level, name, xy, start, end in json.loads(
            (DIR.parent / "reference" / (key + ".json")).read_text()
        ):
            # Only the East River Park frontage. Keep elevated sections excluded.
            if name == "F D R Dr" and level == 2 and end == 65535:
                frontage = LineString(np.reshape(xy, (-1, 2))).intersection(
                    shp.box(2400, -710, 3000, 355))
                if not frontage.is_empty:
                    roads.append(frontage.buffer(7))
                    dates.append(start * 10)
                continue
            if (
                end == 1898
                or not name
                or re.search(
                    r"Brg|Bridge|Tunl|Tunnel|Viaduct|Ramp|Expy|^I- |Pkwy|F D R", name
                )
            ):
                continue
            roads.append(LineString(np.reshape(xy, (-1, 2))))
            # A corridor match on a small-scale map does not establish
            # demolition. Compare carried footprints at regional coverage.
            dates.append(start * 10)
    tree = shp.STRtree(roads)
    dates = np.array(dates)
    roads = np.array(roads)
    for _, ids, g, areas in strips(boxes, counts, parts):
        use = ((rows[ids, 2] == 1) & (stop[ids] > 18980)) | (rows[ids, 2] == 4)
        orig = ids[use]
        inner = shp.buffer(g[use], -1.0, quad_segs=1)
        a, b = tree.query(inner, predicate="intersects")
        # Group ink can straddle a new road before 1898. Stop using that
        # imprecise mark when the new corridor first appears. The original
        # building records retain the more conservative regional cutoff.
        year = np.where(rows[orig[a], 2] == 4, dates[b], np.maximum(dates[b], 18980))
        use = (year > rows[orig[a], 0]) & (year < stop[orig[a]])
        a, b, year = a[use], b[use], year[use]
        lengths = shp.length(shp.intersection(inner[a], roads[b]))
        use = lengths > 2
        np.minimum.at(stop, orig[a[use]], year[use])


def resolve(rows, areas, i, j, stop):
    # Greedy chronological handoff. Only accepted outlines can supersede another.
    # Same-date ties prefer larger footprints, then stable identifiers.
    start = rows[:, 0].copy()
    graph = defaultdict(list)
    seen = np.zeros(len(rows), dtype=bool)
    for a, b in zip(i.tolist(), j.tolist()):
        graph[a].append(b)
        graph[b].append(a)
    order = sorted(
        graph, key=lambda a: (start[a], rows[a, 2] != 1, -areas[a], rows[a, 3], a)
    )
    for a in order:
        if start[a] >= stop[a]:
            continue
        hit = [b for b in graph[a] if start[b] <= start[a] < stop[b] and seen[b]]
        if any(start[b] == start[a] for b in hit):
            stop[a] = start[a]
            continue
        for b in hit:
            stop[b] = start[a]
        seen[a] = True
    return stop


def build(withheld=None):
    if withheld is None:
        from repair import repair

        withheld = repair()
    index = json.loads((DIR / "index.json").read_text())
    keys = sorted(index["tiles"])
    rows, boxes, counts, parts = collect(keys)
    print(len(rows), "records", flush=True)
    areas = np.zeros(len(rows))
    offsets = dict(zip(keys, counts.cumsum() - counts))
    pairs = []
    for i, j, area, ids in conflicts(rows, boxes, counts, parts):
        areas[ids] = area
        pairs.append(np.stack([i, j]))
    i, j = np.concatenate(pairs, axis=1)
    print("material conflicts", len(i), flush=True)
    for key, ix in withheld:
        areas[offsets[key] + ix] = 0
    stop = rows[:, 1].copy()
    stop[rows[:, 2] == 1] = np.minimum(stop[rows[:, 2] == 1], TODAY)
    stop[areas <= 0.01] = rows[areas <= 0.01, 0]
    prior = stop.copy()
    streets(rows, boxes, counts, parts, stop)
    print("road conflicts", np.sum(stop < prior), flush=True)
    # A dated survivor and its census observation bracket one interval.
    # Keep a competing later trace as an alternative, not a demolition of
    # a building the census still shows. Pick the same census geometry on
    # both sides of the final frame. Retain conflicts for human review.
    today = (rows[:, 2] == 2) & (areas > 0.01)
    graph = defaultdict(list)
    candidates = today[i] & today[j]
    for a, b in zip(i[candidates], j[candidates]):
        graph[a].append(b)
        graph[b].append(a)
    for a in sorted(graph, key=lambda x: (-areas[x], rows[x, 3], x)):
        if today[a]:
            today[graph[a]] = False
    stop[(rows[:, 2] == 2) & ~today] = rows[(rows[:, 2] == 2) & ~today, 0]
    disputed = []
    for a, b in ((i, j), (j, i)):
        active = (
            today[a]
            & (rows[b, 0] >= rows[a, 0])
            & (rows[b, 0] < stop[b])
            & (rows[b, 2] != 4)
        )
        disputed.extend(
            np.column_stack(
                [
                    rows[a[active], 3],
                    rows[b[active], 2],
                    rows[b[active], 3],
                    rows[a[active], 0],
                    rows[b[active], 0],
                ]
            ).tolist()
        )
        stop[b[active]] = rows[b[active], 0]
    (DIR.parents[1] / "data/competing-records.json").write_text(
        json.dumps(
            dict(
                columns=[
                    "currentObject",
                    "alternateKind",
                    "alternateId",
                    "currentStart10",
                    "alternateStart10",
                ],
                pairs=sorted(disputed),
            ),
            separators=(",", ":"),
        )
        + "\n"
    )
    # Resolve the full primary history first. A fragment of printed tint
    # cannot suppress an individually surveyed building, even momentarily.
    groups = rows[:, 2] == 4
    primary = ~groups[i] & ~groups[j]
    resolve(rows, areas, i[primary], j[primary], stop)
    for a, b in ((i, j), (j, i)):
        good = groups[a] & ~groups[b] & (rows[b, 0] < stop[b]) & (rows[a, 0] < stop[b])
        np.minimum.at(stop, a[good], np.maximum(rows[a[good], 0], rows[b[good], 0]))
    secondary = groups[i] & groups[j]
    resolve(rows, areas, i[secondary], j[secondary], stop)
    print(
        "Accepted tint observations",
        int(np.sum(groups & (rows[:, 0] < stop))),
        flush=True,
    )
    assert np.all(stop[today] == rows[today, 1])
    from housing import retire

    retire(rows, boxes, counts, parts, stop)
    retire(rows, boxes, counts, parts, stop, DIR.parents[1]/"data/park-sites.json")
    active = rows[:, 0] < stop
    overlap = active[i] & active[j] & (rows[i, 0] < stop[j]) & (rows[j, 0] < stop[i])
    assert not np.any(overlap)
    assert not np.any(today[i] & today[j])
    print(
        "display counts",
        [
            (y, int(np.sum((rows[:, 0] <= y * 10) & (stop > y * 10))))
            for y in [1854, 1857, 1886, 1898, 1947, 2000, 2025]
        ],
        int(today.sum()),
        flush=True,
    )
    out = bytearray()
    cursor = 0
    for key, n in zip(keys, counts):
        sub = slice(cursor, cursor + n)
        original = rows[sub, 2] == 2
        diff = np.flatnonzero((stop[sub] != rows[sub, 1]) | (today[sub] != original))
        if len(diff):
            tx, ty = map(int, key.split("_"))
            out.extend(struct.pack("<hhI", tx, ty, len(diff)))
            for idx in diff:
                k = idx + cursor
                out.extend(struct.pack("<HHB", idx, stop[k], int(today[k])))
        cursor += n
    (DIR / "display.bin").write_bytes(out)
    print("display index", len(out), "bytes", flush=True)


def masks():
    data = (DIR / "display.bin").read_bytes()
    i = 0
    lookup = {}
    while i < len(data):
        tx, ty, n = struct.unpack_from("<hhI", data, i)
        i += 8
        lookup[f"{tx}_{ty}"] = {
            r: (stop, today)
            for r, stop, today in struct.iter_unpack("<HHB", data[i : i + 5 * n])
        }
        i += 5 * n
    return lookup


if __name__ == "__main__":
    build()
