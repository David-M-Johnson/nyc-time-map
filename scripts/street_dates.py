"""Date short stretches from aligned street tracings, survey profiles and Census maps."""

import io, json, zipfile, math, re
from collections import Counter
import cv2, shapefile, shapely as shp, numpy as np
from shapely.ops import substring
from acquire_city import CACHE, CITY, COUNTIES, ROOT
from regional import coords, grid, polyline, X0, Y0, W
from interventions import CUTS
from early_streets import refine

OUT = ROOT / "public/reference"
SHEETS = {
    860: 1855,
    859: 1857,
    867: 1886,
    1157: 1893,
    1138: 1894,
    1142: 1903,
    1046: 1912,
    1162: 1915,
    1035: 1917,
    883: 1921,
}


def nypl():
    with zipfile.ZipFile(CACHE / "streets.zip") as z:
        for layer, year in SHEETS.items():
            reader = shapefile.Reader(
                **{
                    ext: io.BytesIO(
                        z.read(f"nyc-historical-streets-master/{layer}/{layer}.{ext}")
                    )
                    for ext in ("shp", "dbf", "shx")
                }
            )
            for f in reader.iterShapeRecords():
                name = (f.record.as_dict().get("name") or f.record[-1] or "").strip()
                line = shp.LineString([coords(*xy) for xy in f.shape.points])
                if line.length > 1:
                    yield year, name.title(), line


def points(line):
    return [round(t, 1) for pt in line.coords for t in pt]


def profile(img, x, y):
    # In the earlier atlases a pale road lies between dark blocks, or
    # a pair of ink lines runs along a light road. Require continued
    # contrast along the street at a consistent transverse offset.
    rgb = img[y, x].astype(np.int16)
    intensity = rgb[:, :, :, 1]
    red = rgb[:, :, :, 0] - intensity
    best = np.zeros(len(x))
    for shift in range(-4, 5):
        j = shift + 11
        for radius in (2, 4, 6):
            center = intensity[:, :, j]
            flank = np.maximum(intensity[:, :, j - radius], intensity[:, :, j + radius])
            score = center - flank > 35
            if radius == 2:
                edge = np.minimum(
                    intensity[:, :, j - radius - 1], intensity[:, :, j + radius + 1]
                )
                score |= edge - center > 48
            best = np.maximum(best, score.mean(axis=1))
    return best, (red[:, :, 7:16].max(axis=2) > 98).mean(axis=1)


def compile_dates():
    # A tile boundary is a delivery seam, not a date. Work on full routes.
    items = json.loads((CITY / "reference-lines.json").read_text())
    lines = [shp.LineString(np.array(row[2]).reshape(-1, 2)) for row in items]
    lengths = shp.length(lines)
    n = np.ceil(lengths / 150).astype(int)
    ids = np.repeat(np.arange(len(lines)), n)
    offs = np.arange(len(ids)) - np.repeat(np.cumsum(n) - n, n)
    d = lengths[ids] / n[ids]
    samples = (offs[:, None] + np.linspace(0.035, 0.965, 17)[None, :]) * d[:, None]
    pts = shp.line_interpolate_point(np.array(lines, dtype=object)[ids, None], samples)
    x = (shp.get_x(pts) - X0) / 2
    y = (shp.get_y(pts) - Y0) / 2
    del pts
    ix = np.clip(np.rint(x).astype(int), 0, W - 1)
    iy = np.clip(np.rint(y).astype(int), 0, W - 1)
    years = np.full(len(ids), 2025)
    mask = np.zeros((W, W), np.uint8)
    for county in COUNTIES.values():
        for f in shapefile.Reader(
            str(CITY / f"{county}-roads-2010.zip")
        ).iterShapeRecords():
            if f.record.MTFCC not in ("S1100", "S1200", "S1400", "S1630"):
                continue
            for s in shp.get_parts(shp.geometry.shape(f.shape.__geo_interface__)):
                cv2.polylines(mask, [polyline(s.coords)], False, 1, 5)
    years[mask[iy, ix].mean(axis=1) > 0.78] = 2010
    # A Census boundary alone could be a railway or stream. Also require the road.
    boundary = grid(2000)[iy, ix]
    years[(years == 2010) & ((boundary[:, :, 1] > 224).mean(axis=1) > 0.7)] = 2000
    local = np.array([row[3] == "S1400" for row in items])[ids]
    high = np.array(
        [
            row[3] in ("S1100", "S1630")
            or bool(
                re.search(
                    r"Exp[yw]|Pkwy|F D R|Viaduct|Thruway|Interstate|^I- |Ramp|Tunl|Hwy",
                    row[1],
                )
            )
            for row in items
        ]
    )[ids]
    for yr in (1967, 1947, 1898):
        img = grid(yr)
        for a in range(0, len(ids), 1800):
            sl = slice(a, a + 1800)
            dx, dy = np.gradient(x[sl], axis=1), np.gradient(y[sl], axis=1)
            offset = np.arange(-11, 12)[None, None, :] / np.maximum(
                np.hypot(dx, dy)[:, :, None], 0.01
            )
            xx = np.clip(
                np.rint(x[sl, :, None] - dy[:, :, None] * offset).astype(int), 0, W - 1
            )
            yy = np.clip(
                np.rint(y[sl, :, None] + dx[:, :, None] * offset).astype(int), 0, W - 1
            )
            score, red = profile(img, xx, yy)
            match = (score >= 0.53) & (d[sl] > 34) & ~high[sl]
            if yr == 1967:
                match |= (red > 0.77) & (d[sl] > 40) & ~local[sl]
            years[sl][match] = yr
        print(yr, Counter(years.tolist()), flush=True)
    historic = list(nypl())
    # NYPL geometry itself is the primary layer until the first regional survey.
    # Keep a corresponding alignment on later basemaps even where the scan is faint.
    mask.fill(0)
    for year in reversed(sorted(set(SHEETS.values()))):
        for date, _, g in historic:
            if date != year:
                continue
            pix = np.rint((np.array(g.coords) - [X0, Y0]) / 2).astype(np.int32)
            cv2.polylines(mask, [pix], False, 1, 8)
        match = (mask[iy, ix].mean(axis=1) > 0.82) & ~high & (d > 24)
        years[match] = np.minimum(years[match], max(1898, year))
    # Keep NYPL alignments primary where an original tracing already exists.
    mask.fill(0)
    for year, _, g in historic:
        if year < 1898:
            pix = np.rint((np.array(g.coords) - [X0, Y0]) / 2).astype(np.int32)
            cv2.polylines(mask, [pix], False, 1, 11)
    traced = mask[iy, ix].mean(axis=1) > 0.4
    years = refine(years, items, ids, x, y, d, high, traced)
    from corridors import match as match_atlas

    years = match_atlas(years, items, ids, x, y, d, high, traced)
    from route_history import refine as check_later_roads

    check_later_roads(years, items, ids, x, y)
    # Never borrow the age of an intersecting lane or the earlier street above a cut.
    starts = np.r_[0, n.cumsum()]
    roads = {}
    major = []

    def emit(level, name, line, year, end=65535):
        l, t, r, b = line.bounds
        # At city scale retain early local grids even on routes split by
        # later survey boundaries. Drop minor streets at modern densities.
        if level or year <= 1898:
            major.append([level, name, points(line.simplify(2)), int(year), end])
        for x0 in range(math.floor(l / 3072), math.floor(r / 3072) + 1):
            for y0 in range(math.floor(t / 3072), math.floor(b / 3072) + 1):
                rect = shp.box(x0 * 3072, y0 * 3072, (x0 + 1) * 3072, (y0 + 1) * 3072)
                for part in shp.get_parts(line.intersection(rect)):
                    if part.geom_type == "LineString" and part.length > 0.15:
                        roads.setdefault(f"{x0}_{y0}", []).append(
                            [level, name, points(part), int(year), end]
                        )

    for i, (level, name, _, kind, county) in enumerate(items):
        g = lines[i]
        dates = years[starts[i] : starts[i + 1]]
        if county == "061" and name in ("7th Ave S", "6th Ave", "Ave of the Americas"):
            if name == "7th Ave S":
                continue
            if g.bounds[3] > -1010:
                g = g.difference(
                    next(row[3] for row in CUTS if row[0] == 1930).buffer(19)
                )
            for piece in shp.get_parts(g):
                if piece.length > 2:
                    emit(level, name, piece, 1898 if piece.bounds[3] < -940 else 1930)
            continue
        if county == "061" and name in (
            "F D R Dr",
            "FDR Dr",
            "Henry Hudson Pkwy",
            "West Side Hwy",
        ):
            dates[:] = np.maximum(dates, 1947)
        # A parallel shoreline or earlier lane is not evidence of the boulevard.
        if county == "005" and name == "Grand Concourse":
            dates[:] = np.maximum(dates, 1909)
        if county == "061" and name == "Harlem River Dr":
            # The northern stretch follows the 1898 horse speedway.
            north = (y[starts[i] : starts[i + 1], 8] * 2 + Y0) < -8500
            dates[:] = np.maximum(dates, np.where(north, 1898, 1964))
        # Repair short gaps only where a single continuous centerline has support on both sides.
        if len(dates) > 2:
            # Do not fill across an earlier tracing or advance a modern
            # segment past its first supporting pre-regional observation.
            sides = np.maximum(dates[2:], dates[:-2])
            dates[1:-1] = np.minimum(dates[1:-1], np.maximum(1898, sides))
        edges = np.r_[0, np.where(np.diff(dates))[0] + 1, len(dates)]
        for lo, hi in zip(edges, edges[1:]):
            segment = (
                g
                if len(edges) == 2
                else substring(g, lo / len(dates), hi / len(dates), normalized=True)
            )
            emit(level, name, segment, dates[lo])
    for year, name, line in historic:
        if year < 1898:
            emit(int(line.length >= 150), name, line, year, 1898)
    for year, reason, name, line in CUTS:
        emit(2, name, line, year)
    return reconcile(roads, major)


def reconcile(roads, major):
    """One stroke for a surveyed path even where Census provides aliases."""
    aliases = []

    def unique(rows, tile):
        answer = {}
        for level, name, line, start, end in rows:
            order = tuple(line)
            rev = tuple(v for pair in zip(line[-2::-2], line[-1::-2]) for v in pair)
            if len(set(zip(line[::2], line[1::2]))) < 2:
                continue
            key = (min(order, rev), end)
            old = answer.get(key)
            if old is None:
                answer[key] = [level, name, line, start, end]
                continue
            # Only identical geometry with a common end can be coalesced.
            # The earliest observation owns the label. Keep aliases for audit.
            prev = old[1]
            if start < old[3] or start == old[3] and (level > old[0] or not prev):
                old[1] = name
            alt = prev if old[1] == name else name
            if prev != name:
                aliases.append([tile, line[0], line[1], old[1], alt, start, end])
            old[3] = min(start, old[3])
            old[0] = max(level, old[0])
        return list(answer.values())

    clean = {k: unique(v, k) for k, v in roads.items()}
    wide = unique(major, "major")
    (ROOT / "data/street-aliases.json").write_text(
        json.dumps(aliases, separators=(",", ":"))
    )
    return clean, wide


if __name__ == "__main__":
    roads, major = compile_dates()
    for key, rows in roads.items():
        (OUT / (key + ".json")).write_text(json.dumps(rows, separators=(",", ":")))
    index = json.loads((OUT / "index.json").read_text())
    index.update(major=major, keys=list(roads))
    (OUT / "index.json").write_text(json.dumps(index, separators=(",", ":")))
    print("segments", Counter(row[3] for rows in roads.values() for row in rows))
