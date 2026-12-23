"""Check outlines after packing, before producing display masks and overviews."""

import json, struct
import shapely as shp
import numpy as np
from visibility import DIR

LOG = DIR.parents[1] / "data/rings.json"


def rings(offsets, xy):
    return shp.from_ragged_array(
        shp.GeometryType.POLYGON,
        xy.astype(float),
        (np.r_[offsets, len(xy)], np.arange(len(offsets) + 1)),
    )


def inspect_tile(buf, n):
    start = np.empty(n, np.int64)
    i = 0
    for j in range(n):
        start[j] = i
        i += 20 + struct.unpack_from("<H", buf, i + 6)[0] * 4
    assert i == len(buf)
    # Every vertex and each header word pair occupy four bytes.
    xy = np.frombuffer(buf, "<i2").reshape(-1, 2)
    keep = np.ones(len(xy), bool)
    for k in range(5):
        keep[start // 4 + k] = False
    offsets = start // 4 - np.arange(n) * 5
    return start, rings(offsets, xy[keep])


def repair():
    previous = json.loads(LOG.read_text()) if LOG.exists() else {}
    history = {}
    for key, n in json.loads((DIR / "index.json").read_text())["tiles"].items():
        file = DIR / (key + ".bin")
        buf = file.read_bytes()
        starts, polys = inspect_tile(buf, n)
        for j, record in previous.get(key, {}).items():
            i = int(j)
            if i >= n:
                continue
            off = starts[i]
            if (
                record["id"] == struct.unpack_from("<I", buf, off + 8)[0]
                and record["display"]
                == np.asarray(polys[i].exterior.coords[:-1], int).tolist()
            ):
                history.setdefault(key, {})[j] = record
        chunks = []
        cursor = 0
        for i in np.flatnonzero(~shp.is_valid(polys)):
            off = starts[i]
            ring = polys[i]
            repaired = shp.set_precision(shp.buffer(ring, 0), 1)
            raw = np.asarray(ring.exterior.coords[:-1], int).tolist()
            entry = {
                "id": struct.unpack_from("<I", buf, off + 8)[0],
                "kind": buf[off + 16],
                "original": raw,
                "display": None,
            }
            history.setdefault(key, {})[str(i)] = entry
            # A one-ring format cannot faithfully express islands or courtyards.
            # Withhold ambiguous outlines instead of substituting a convex hull.
            if (
                repaired.is_empty
                or repaired.geom_type != "Polygon"
                or len(repaired.interiors)
                or not repaired.is_valid
                or abs(repaired.area - ring.area) > max(1, ring.area * 0.02)
            ):
                continue
            vertices = np.array(repaired.exterior.coords[:-1], dtype="<i2")
            assert len(vertices) >= 3 and shp.Polygon(vertices).is_valid
            entry["display"] = vertices.tolist()
            chunks.extend(
                [
                    buf[cursor : off + 6],
                    struct.pack("<H", len(vertices)),
                    buf[off + 8 : off + 20],
                    vertices.tobytes(),
                ]
            )
            cursor = off + 20 + 4 * struct.unpack_from("<H", buf, off + 6)[0]
        if chunks:
            result = b"".join([*chunks, buf[cursor:]])
            file.write_bytes(result)
    LOG.write_text(json.dumps(history, separators=(",", ":"), sort_keys=True) + "\n")
    rejected = {
        (key, int(i))
        for key, batch in history.items()
        for i, record in batch.items()
        if record["display"] is None
    }
    print(
        "Checked rings. Repairs",
        sum(map(len, history.values())) - len(rejected),
        "withheld",
        len(rejected),
        flush=True,
    )
    return rejected
