"""Compile independent building-ink observations from registered archival prints.

Keep a separate kind for groups so neither matching nor reporting counts each
pigment island as a house. Never let a group end a more precise observation.
"""

import struct, json, re
from collections import defaultdict, Counter
import numpy as np
import cv2, shapely as shp
from atlas_scans import inventory, HERE, url
from ink import available, STORE
from visibility import DIR

REF = DIR.parent / "reference"
INK = 4


def lines(xy):
    return np.asarray(xy).reshape(-1, 2)


def roads():
    records = []
    for key in json.loads((REF / "index.json").read_text())["keys"]:
        for level, name, p, start, stop in json.loads(
            (REF / f"{key}.json").read_text()
        ):
            if start > 1907 or re.search(
                r"Brg|Bridge|Tunl|Tunnel|Viaduct|Ramp|Expy|^I- |Pkwy|F D R", name
            ):
                continue
            records.append((shp.LineString(lines(p)), start, stop))
    return records, shp.STRtree([a[0] for a in records])


def remove_groups(data):
    # Re-running after an update must not duplicate observations.
    i = n = 0
    while i < len(data):
        if data[i + 16] == INK:
            break
        i += 20 + 4 * struct.unpack_from("<H", data, i + 6)[0]
        n += 1
    return data[:i], n


def regions(f, z, network, land, parks):
    y = f["properties"]["validSince"]
    ink = z["ink"]
    A = z["A"]
    inv = cv2.invertAffineTransform(A)
    scale = np.sqrt(np.linalg.det(A[:, :2]))

    def pixel(xy):
        return np.rint(xy @ inv[:, :2].T + inv[:, 2]).astype("i")

    # Reject colored margins, washes on parks and plans extending into water.
    rect = shp.box(*z["bounds"])
    valid = np.zeros_like(ink)

    def fill(g, val):
        for p in shp.get_parts(g.intersection(rect)):
            if p.geom_type == "Polygon" and not p.is_empty:
                cv2.fillPoly(
                    valid,
                    [pixel(np.array(c.coords)) for c in [p.exterior, *p.interiors]],
                    val,
                )

    fill(land, 255)
    for date, p in parks:
        if date <= y and p.intersects(rect):
            fill(p, 0)
    records, tree = network
    streets = []
    for j in tree.query(rect):
        g, start, end = records[j]
        if start <= y < end:
            streets.append(pixel(np.array(g.coords)))
    cv2.polylines(valid, streets, False, 0, max(2, round(7 / scale)))
    ink &= valid
    # Close lettering voids only when bounded by printed tint. Never fill a courtyard.
    paths, h = cv2.findContours(ink, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    if h is None:
        return
    for j, p in enumerate(paths):
        if h[0, j, 3] != -1:
            continue
        size = cv2.contourArea(p) * scale**2
        if size < 10 or size > 2800:
            continue
        if cv2.arcLength(p, True) * scale > size * 1.45:
            continue
        # Reject long colored boundaries, transport lines and stray text.
        (_, _), (w, ht), _ = cv2.minAreaRect(p)
        if min(w, ht) * scale < 2.1 or size < 0.20 * w * ht * scale**2:
            continue
        if max(w, ht) * scale > 138 or max(w, ht) > 13 * min(w, ht):
            continue
        if h[0, j, 2] != -1:
            child = h[0, j, 2]
            while child != -1 and cv2.contourArea(paths[child]) * scale**2 < 9:
                child = h[0, child, 0]
            if child != -1:
                continue
        # Avoid polygon spikes and rings crossing themselves after rounding.
        poly = cv2.approxPolyDP(p, 0.69 / scale, True)[:, 0, :]
        if len(poly) < 3:
            continue
        xy = np.rint(10 * (poly @ A[:, :2].T + A[:, 2])).astype("i")
        if len(xy) < 3:
            continue
        ring = shp.Polygon(xy)
        if not ring.is_valid or ring.area < 1000:
            continue
        if ring.area < 0.7 * size * 100 or ring.area > 1.27 * size * 100:
            continue
        yield xy


def build():
    index = json.loads((DIR / "index.json").read_text())
    base = json.loads((REF / "index.json").read_text())
    planning = json.loads((REF / "planning.json").read_text())
    land = shp.union_all([shp.Polygon(lines(p)).buffer(0) for p in base["land"]])
    parks = [
        (y, shp.Polygon(lines(p)).buffer(0))
        for y, polys in planning["parks"]
        if y <= 1907
        for p in polys
    ]
    network = roads()
    batches = defaultdict(bytearray)
    F = inventory()
    dates = Counter()
    counts = Counter()
    bysheet = {}
    street = json.loads((HERE / "streets.json").read_text())
    for fam, k, f in available(F):
        z = np.load(STORE / f"{k}.npz")
        y = f["properties"]["validSince"]
        n = 0
        for xy in regions(f, z, network, land, parks):
            tx, ty = xy[0] // 10240
            key = f"{tx}_{ty}"
            local = (xy - 10240 * np.array([tx, ty])).astype("<i2")
            assert n < 65536
            batches[key].extend(
                struct.pack(
                    "<4H2I2BH", y * 10, 20260, y, len(xy), k * 65536 + n, k, INK, 0, 0
                )
            )
            batches[key].extend(local.tobytes())
            counts[key] += 1
            n += 1
        dates[y] += n
        p = f["properties"]
        bysheet[k] = {
            "year": y,
            "title": p["name"].strip(),
            "url": url(f),
            "image": p["data"]["imageId"],
            "borough": fam,
            "controls": len(z["d"]),
            "medianFitMetres": round(float(np.median(z["d"])) / 0.68, 1),
            "regions": n,
            "streetMatches": street.get(str(k), [0])[0],
            "bounds": z["bounds"].round(1).tolist(),
        }
        print(k, n, flush=True)
    for key in sorted(set(index["tiles"]) | set(batches)):
        file = DIR / (key + ".bin")
        existing = file.read_bytes() if file.exists() else b""
        data, n = remove_groups(existing)
        total = n + counts[key]
        if total:
            result = data + batches[key]
            if result != existing:
                file.write_bytes(result)
            index["tiles"][key] = total
        else:
            index["tiles"].pop(key, None)
    index["counts"]["inkGroups"] = sum(counts.values())
    index["groupDates"] = dict(sorted(dates.items()))
    (DIR / "index.json").write_text(json.dumps(index, indent=2) + "\n")
    (DIR.parent / "atlas-sheets.json").write_text(
        json.dumps(bysheet, ensure_ascii=False, indent=1) + "\n"
    )
    print("Mapped areas by date", dates)


if __name__ == "__main__":
    build()
