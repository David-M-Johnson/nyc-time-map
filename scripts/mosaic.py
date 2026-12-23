"""Build the original-map compositor's dated, mutually exclusive sheet boundaries."""

from collections import defaultdict
from functools import reduce
import re, json
import cv2
from PIL import Image
import numpy as np
import shapely as shp
from mosaic_sources import PUBLIC, CACHE, ROOT, read, usgs
from regional import X0, Y0, W
import eddy

OUT = PUBLIC / "mosaic"
OUT.mkdir(exist_ok=True)
NAMES = {
    1660: "Castello Plan",
    1695: "Miller",
    1755: "Maerschalck",
    1767: "Ratzer",
    1797: "City plan",
    1803: "Goerck & Mangin",
    1817: "Poppleton",
    1826: "Hooker",
    1832: "Burr",
    1836: "Colton",
    1844: "Phelps",
    1850: "Wilson",
    1851: "Wilson",
    1886: "Colton",
}


def polygon(r):
    return shp.Polygon(np.asarray(r).reshape(-1, 2)).buffer(0)


def ground(polys):
    return shp.union_all(
        [
            polygon(r[0]).difference(shp.union_all([polygon(h) for h in r[1:]]))
            for r in polys
        ]
    )


def paper(path, rect):
    # Find the edge of a registered scan inside its neutral mounting paper.
    # Color-code compression can vary by a few levels around the cutline.
    img = cv2.imread(str(path))
    mask = 255 - cv2.inRange(img, (200, 217, 217), (218, 231, 233))
    edges, _ = cv2.findContours(
        cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((17, 17), "B")),
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_SIMPLE,
    )
    pts = cv2.approxPolyDP(max(edges, key=cv2.contourArea), 4.5, True)[:, 0]
    return (
        shp.Polygon(pts * (np.array(rect[2:]) / img.shape[1::-1]) + rect[:2])
        .buffer(0)
        .buffer(-4)
        .simplify(2)
    )


def plans():
    catalog = read(PUBLIC / "sources.json")
    sources = {s["year"]: s for v in catalog for s in [v, *v.get("intermediate", [])]}
    growth = {s["year"]: s["bounds"] for s in read(PUBLIC / "growth.json")}
    for year, name in NAMES.items():
        base = 1854 if year == 1851 else year
        plate = read(PUBLIC / f"plates/{base}.json")
        rect = plate["original"]
        src = f"/originals/{base}.webp"
        if year in growth:
            area = ground(growth[year]).buffer(46).simplify(2)
        else:
            area = paper(PUBLIC / src[1:], rect)
        # These two engravings extend into the Hudson beyond the next
        # survey. Trim only the exposed offshore margins at the source so
        # the continuity pass cannot resurrect corners of superseded paper.
        successor = {1660: 1695, 1755: 1767}.get(year)
        if successor:
            rect_next = read(PUBLIC / f"plates/{successor}.json")["original"]
            footprint = paper(PUBLIC / f"originals/{successor}.webp", rect_next)
            shore = ground(plate["land"] + plate.get("piers", []))
            excess = area.difference(footprint)
            if not excess.is_empty and excess.distance(shore) > 10:
                area = area.intersection(footprint)
        if year in (1797, 1817, 1851, 1886):
            land = ground(plate["land"] + plate.get("piers", []))
            area = area.intersection(land.buffer(115).simplify(4))
        if year in (1851, 1886):
            label = "Wilson’s new map" if year == 1851 else "Colton waterfront"
            url = next(u for n, u in sources[1854]["related"] if n.startswith(label))
            title = label
        else:
            title, url = sources[year]["title"], sources[year]["url"]
        yield (
            dict(
                id=f"plan-{year}",
                year=year,
                src=src,
                rect=rect,
                kind="plan",
                name=name,
                title=title,
                url=url,
            ),
            area,
        )


def properties():
    for key, meta in read(PUBLIC / "atlas-sheets.json").items():
        plate = re.search(r"(Plate|Sheet) (\d+)", meta["title"])
        place = {"richmond": "Staten Island", "bronx": "Bronx"}.get(
            meta["borough"], meta["borough"].title()
        )
        name = place + (" · Pl. " + plate[2] if plate else " · № " + key)
        area = shp.union_all([polygon(r) for r in meta["area"]])
        yield (
            dict(
                id="atlas-" + key,
                year=meta["year"],
                kind="property",
                name=name,
                title=meta["title"].strip(),
                url=meta["url"],
                src=f"/originals/atlas/{key}.webp",
                rect=meta["original"],
                fit=meta["medianFitMetres"],
                controls=meta["controls"],
            ),
            area,
        )


def regional():
    # Follow the rasterizer's nearest two-unit sample. Use the older sheet in
    # a district until its replacement really is available (1968 and 1969).
    for group, sheets in read(PUBLIC / "sheets.json").items():
        for s in sheets:
            row, g = usgs(s)
            area = shp.box(*(round(x / 2) * 2 for x in g.bounds)).intersection(
                shp.box(X0, Y0, X0 + 2 * W, Y0 + 2 * W)
            )
            row.update(
                group=int(group),
                rect=[X0, Y0, 2 * W, 2 * W],
                src=f"/region/{group}-scan.webp",
            )
            yield row, area


def ordered(row):
    # Property coverage only supersedes a survey in its own atlas period.
    # In an overlap, prefer newer evidence, then the lower residual.
    rank = {"property": 4, "plan": 2, "survey": 3, "district": 1.5, "regional": 1}[
        row["kind"]
    ]
    if row["id"] == "plan-1886":
        rank = 3
    return -rank, -row["year"], row.get("fit", 0), row["id"]


def eligible(row, y):
    if max(row["year"], row.get("group", 0)) > y or y >= row.get("until", 9999):
        return False
    # After Burr arrives, carry only unreplaced regional coverage.
    if row["id"] == "eddy-1828":
        return y <= 1829
    # Admit colonial context through 1776. Thereafter carry only its unreplaced
    # portions so it cannot reclaim a retired, higher-detail survey.
    if row["id"] in ("context-15264", "context-13077"):
        return y <= 1776
    if row.get("group"):
        return True
    if y >= 1947 or (y >= 1898 and row["year"] < 1898):
        return False
    if row["kind"] == "district":
        # Retire superseded background sheets as a unit. Never expose an
        # earlier title block or a sliver of the proposed grid through gaps.
        last = {14721: 1829, 12809: 1854, 16147: 1865}
        return y < last.get(int(row["id"].split("-")[1]), row.get("until", 1898))
    if row["kind"] == "plan":
        # Once Burr covers the city, use one detailed plan over that
        # continuous base. Earlier plans still fill genuinely unmapped gaps.
        if y < 1767 or 1829 <= y < 1850:
            return row["year"] == max(n for n in NAMES if n <= y)
        if y >= 1865:
            return row["year"] == 1886
        # The two Kings & Queens sheets now cover both pieces of Phelps's
        # Brooklyn inset, including its displaced Williamsburg waterfront.
        if y >= 1852:
            return row["year"] in (1850, 1851)
        if y >= 1817 and row["year"] in (1797, 1803):
            return False
        return row["year"] >= (1844 if y >= 1850 else 1767)
    return True


def consolidate(regions, areas, rows):
    """Absorb detached remnants only into contiguous, registered coverage."""
    catalog = {r["id"]: r for r in rows}
    keys = list(regions)
    tree = shp.STRtree(list(regions.values()))
    scraps = []
    for key, region in regions.items():
        kind = catalog[key]["kind"]
        if kind not in ("plan", "property", "district"):
            continue
        parts = sorted(shp.get_parts(region), key=lambda p: -p.area)
        for i, part in enumerate(parts):
            if kind == "property" and i == 0:
                continue
            if part.area < 4000 or part.area / part.length < 8:
                scraps.append((part.area, key, part))
    for size, key, part in sorted(scraps, key=lambda item: item[0]):
        source = catalog[key]
        candidates = []
        for j in tree.query(part):
            other = keys[j]
            target = catalog[other]
            if other == key or target["kind"] in ("regional", "survey"):
                continue
            if target["year"] < source["year"]:
                continue
            # Keep detailed plate information within its own survey.
            if source["kind"] == "property" and (
                target["kind"] != "property" or target["year"] != source["year"]
            ):
                continue
            if part.difference(areas[other]).area > 1e-6:
                continue
            neighbor = regions[other]
            shared = part.boundary.intersection(neighbor.boundary).length
            if shared > 0.1 * part.length and any(
                p.area > size and p.boundary.intersection(part.boundary).length > 0
                for p in shp.get_parts(neighbor)
            ):
                candidates.append((shared, other))
        if candidates:
            _, other = max(candidates)
            regions[other] = regions[other].union(part)
            regions[key] = regions[key].difference(part)
    for key in keys:
        if regions[key].is_empty:
            del regions[key]


def ownership(y, rows, areas, previous):
    covered = shp.Polygon()
    regions = {}
    for row in rows:
        if not eligible(row, y):
            continue
        key = row["id"]
        area = areas[key]
        if not area.intersects(covered):
            visible = area
        else:
            visible = area.difference(covered)
        # Suppress detached paper specks and long slivers from older plans.
        # A discarded fragment does not take land away from the next source.
        parts = [
            p
            for p in shp.get_parts(visible)
            if p.geom_type == "Polygon" and p.area > 18 and p.area / p.length > 0.65
        ]
        if not parts:
            continue
        visible = shp.union_all(parts)
        covered = covered.union(visible)
        regions[key] = visible
    # A sheet going out of priority is not evidence that its entire
    # footprint has been resurveyed. Fill only the still-uncovered portions
    # of the previous mosaic, never overwriting a current observation.
    # Context has a hard retirement date even when its replacement covers
    # less area. A coverage gap must never restore an expired regional print.
    sunset = {row["id"]: row.get("until", 9999) for row in rows}
    for key, old in previous.items():
        if y >= sunset[key]:
            continue
        if covered.covers(old):
            continue
        gap = old.difference(covered)
        # Keep narrow gaps within a continuing sheet. Avoid bringing back
        # retired sheets for mere subpixel registration seams.
        pieces = [
            p for p in shp.get_parts(gap)
            if p.geom_type == "Polygon"
            and (key in regions or (p.area > 1 and p.area / p.length > 0.05))
        ]
        if pieces:
            regions[key] = shp.union_all([regions.get(key, shp.Polygon()), *pieces])
    consolidate(regions, areas, rows)
    # Carry precise geometry forward, not rounded display coordinates.
    previous.clear()
    previous.update(regions)
    return serialize(regions)


def serialize(regions):
    # Node all joins together before writing coordinates. This gives both
    # sides of every seam the same vertices, including at three-sheet joins.
    outlines = shp.union_all([g.boundary for g in regions.values()], grid_size=0.001)
    faces = shp.get_parts(shp.polygonize(shp.get_parts(outlines)))
    tree = shp.STRtree(list(regions.values()))
    buckets = defaultdict(list)
    for face in faces:
        matches = tree.query(face.representative_point(), predicate="within")
        if len(matches):
            buckets[min(matches)].append(face)
    patches = []
    for i, key in enumerate(regions):
        if not buckets[i]:
            continue
        visible = shp.union_all(buckets[i])
        parts = shp.get_parts(visible)
        center = shp.maximum_inscribed_circle(
            max(parts, key=lambda p: p.area), tolerance=2
        )
        label = np.round([*center.coords[0], center.length], 1).tolist()
        rings = [
            np.round(np.array(r.coords)[:-1], 3).ravel().tolist()
            for p in parts
            for r in [p.exterior, *p.interiors]
        ]
        patches.append([key, list(visible.bounds), label, rings])
    return patches


def previews(rows):
    # One sprite request can supply up to 25 property sheets. Pack by edition
    # and proximity. A pan within a neighborhood reuses the same decoded page.
    families = defaultdict(list)
    for row in rows:
        if row.get("group"):
            continue
        src = PUBLIC / row["src"][1:]
        with Image.open(src) as image:
            row["pixels"] = image.width * image.height
        if row["kind"] == "property":
            families[row["year"]].append(row)
            continue
        if row["pixels"] < 2200000:
            continue
        path = OUT / (row["id"] + ".webp")
        if not path.exists() or path.stat().st_mtime < src.stat().st_mtime:
            img = cv2.imread(str(src))
            k = min(1, 1280 / max(img.shape[:2]))
            small = cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
            assert cv2.imwrite(str(path), small, [cv2.IMWRITE_WEBP_QUALITY, 84])
        with Image.open(path) as image:
            row["preview"] = ["/mosaic/" + path.name, 0, 0, image.width, image.height]
    for year, group in families.items():
        group.sort(key=lambda s: (s["rect"][1], s["rect"][0]))
        for start in range(0, len(group), 25):
            page = group[start : start + 25]
            path = OUT / f"sheets-{year}-{start // 25}.webp"
            thumb = np.full(
                (324 * ((len(page) + 4) // 5), 324 * min(5, len(page)), 3), 230, "B"
            )
            for i, row in enumerate(page):
                im = cv2.imread(str(PUBLIC / row["src"][1:]))
                k = 320 / max(im.shape[:2])
                small = cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
                h, w = small.shape[:2]
                x, y = (i % 5) * 324 + 2, (i // 5) * 324 + 2
                thumb[y : y + h, x : x + w] = small
                row["preview"] = ["/mosaic/" + path.name, x, y, w, h]
            assert cv2.imwrite(str(path), thumb, [cv2.IMWRITE_WEBP_QUALITY, 85])


def build():
    city = reduce(
        shp.symmetric_difference,
        (polygon(r) for r in read(PUBLIC / "reference/index.json")["clip"]),
    )
    rows, areas = [], {}
    extra = [(r, shp.from_wkt(a)) for r, a in read(CACHE / "mosaic-registrations.json")]
    colonial = [(r, shp.from_wkt(a)) for r, a in read(CACHE / "vision/colonial.json")]
    east = colonial[0][1]
    for row, geom in [*colonial, eddy.register(), *plans(), *properties(), *extra, *regional()]:
        key = row["id"]
        if key == "context-13077":
            row["until"] = 1828  # Eddy replaces Barber across the whole region.
        if key == "plan-1767":
            # The Manhattan derivative stops at the binding. Assign the
            # opposite bank to the continuous East River registration.
            geom = geom.difference(east)
        assert key not in areas
        row.setdefault("src", "/originals/mosaic/" + key + ".webp")
        x, y, w, h = row["rect"]
        g = geom.buffer(0).intersection(shp.box(x, y, x + w, y + h)).intersection(city)
        if not g.is_empty:
            # Clean input vertices once. Rounding each subsequent difference
            # moves shared edges at T junctions, leaving fine gaps and overlaps.
            areas[key] = shp.set_precision(shp.set_precision(g, 0.1), 0)
            rows.append(row)
    rows.sort(key=ordered)
    years = sorted({max(r["year"], r.get("group", 0)) for r in rows})

    def write(key, obj):
        (OUT / f"{key}.json").write_text(
            json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n"
        )

    previous = {}
    for y in years:
        patches = ownership(y, rows, areas, previous)
        print(y, len(patches), flush=True)
        write(y, patches)
    previews(rows)
    tiles = {
        y: read(PUBLIC / f"region/{y}-scan/tiles.json") for y in (1898, 1947, 1967)
    }
    write("index", dict(years=years, sources={r["id"]: r for r in rows}, tiles=tiles))


if __name__ == "__main__":
    build()
