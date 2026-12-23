"""Check visible building interiors against contemporary mapped surface routes.

A crossing is a review flag. Neither an approximate road match nor a printed
footprint proves what happened at an individual address.
"""

import json, re
from collections import Counter
import shapely as shp
import numpy as np
from visibility import DIR, collect, strips, masks, TODAY

R = DIR.parent / "reference"
OUT = R / "street-review.json"


def network():
    paths = []
    dates = []
    names = []
    for key in json.loads((R / "index.json").read_text())["keys"]:
        for _, name, xy, start, end in json.loads((R / (key + ".json")).read_text()):
            if not name or re.search(
                r"Brg|Bridge|Tunl|Tunnel|Viaduct|Ramp|Expy|^I- |Pkwy|F D R|Railroad",
                name,
            ):
                continue
            paths.append(shp.LineString(np.reshape(xy, (-1, 2))))
            dates.append((start * 10, end * 10))
            names.append(name)
    return np.array(paths), np.array(dates), names


def audit():
    masks_by_tile = masks()
    paths, dates, names = network()
    tree = shp.STRtree(paths)
    tiles = sorted(json.loads((DIR / "index.json").read_text())["tiles"])
    rows, boxes, counts, parts = collect(tiles)
    stop = np.minimum(TODAY, rows[:, 1])
    present = rows[:, 2] == 2
    pos = 0
    for key, n in zip(tiles, counts):
        for j, (cut, today) in masks_by_tile.get(key, {}).items():
            stop[pos + j] = min(cut, TODAY)
            present[pos + j] = today
        pos += n
    result = []
    for left, ix, g, _ in strips(boxes, counts, parts):
        selected = (boxes[ix, 0] >= left) & ((rows[ix, 0] < stop[ix]) | present[ix])
        ix = ix[selected]
        g = g[selected]
        i, j = tree.query(g, predicate="intersects")
        ids = ix[i]
        lo = np.maximum(rows[ids, 0], dates[j, 0])
        hi = np.minimum(stop[ids], dates[j, 1])
        cur = present[ids] & (dates[j, 1] > TODAY)
        active = (lo < hi) | cur
        i, j, ids, lo, hi, cur = [a[active] for a in (i, j, ids, lo, hi, cur)]
        # Test a route at least 3m inside the outline for at least 6m.
        lengths = shp.length(
            shp.intersection(shp.buffer(g[i], -2.04, quad_segs=2), paths[j])
        )
        for k in np.flatnonzero(lengths >= 4.08):
            index = ids[k]
            road = j[k]
            center = shp.point_on_surface(g[i[k]])
            result.append(
                [
                    int(rows[index, 2]),
                    int(rows[index, 3]),
                    names[road],
                    int(dates[road, 0] // 10),
                    int(lo[k]) if lo[k] < hi[k] else TODAY,
                    int(hi[k]) if lo[k] < hi[k] else TODAY,
                    bool(cur[k]),
                    round(lengths[k] / 0.68, 1),
                    round(center.x),
                    round(center.y),
                    *map(int, boxes[index] // 10),
                ]
            )
    return result


if __name__ == "__main__":
    results = audit()
    print(
        "Crossings by record type",
        Counter(r[0] for r in results),
        "Today",
        sum(r[6] for r in results),
    )
    print("Most common", Counter((r[2], r[3]) for r in results).most_common(30))
    print("Longest", sorted(results, key=lambda r: -r[7])[:10])
    out = {
        "description": "Possible centerline conflicts. Most likely causes include registration error, uncertain dates, grade separation and internal drives. Coordinates in the atlas plane. Times are tenths of a year.",
        "columns": [
            "kind",
            "id",
            "road",
            "roadYear",
            "from",
            "until",
            "today",
            "lengthMetres",
            "x",
            "y",
            "left",
            "top",
            "right",
            "bottom",
        ],
        "flags": results,
    }
    OUT.write_text(json.dumps(out, separators=(",", ":")) + "\n")
