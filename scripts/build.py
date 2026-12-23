"""Build compact drawing instructions in a common Lower Manhattan plane."""

from pathlib import Path
import sys, json, subprocess, math, zipfile
import numpy as np
import shapefile
from shapely import (
    Polygon,
    LineString,
    box,
    make_valid,
    union_all,
    Point,
    set_precision,
)
from shapely.geometry import shape
from shapely import transform as convert


def transform(func, g):
    return convert(g, func, interleaved=False)


from scipy.interpolate import RBFInterpolator
from sources import CACHE, ROOT, FILES, fetch

sys.path.insert(0, str(ROOT / "data"))
from traces import traces

OUT = ROOT / "public"
CLIP = box(-950, -390, 2400, 1780)


# x and y are 0.68 drawing units per metre, origin 700,770 at 74.01W 40.707N.
def project(x, y, z=None):
    return 700 + (np.asarray(x) + 74.010) * 57392, 770 - (
        np.asarray(y) - 40.707
    ) * 75520.8


def parts(g, kind="Polygon"):
    if g.is_empty:
        return
    if g.geom_type == kind:
        if kind != "Polygon" or g.area > 1:
            yield g
    elif hasattr(g, "geoms"):
        for item in g.geoms:
            yield from parts(item, kind)


def poly(g):
    return union_all(list(parts(make_valid(g))))


def path(coords):
    return [round(float(v), 1) for point in coords for v in point[:2]]


class Plate:
    def __init__(self, y):
        self.year = y
        self.d = dict(year=y, labels=[])

    def add(self, k, g):
        if g.is_empty:
            return
        if not g.is_valid:
            g = make_valid(g)
        for p in parts(set_precision(g.intersection(CLIP), 0.1)):
            if not p.is_valid:
                raise ValueError(k)
            self.d.setdefault(k, []).append(
                [path(r.coords) for r in (p.exterior, *p.interiors)]
            )

    def line(self, k, g):
        for p in parts(set_precision(g.intersection(CLIP), 0.1), "LineString"):
            self.d.setdefault(k, []).append(path(p.coords))

    def label(self, text, x, y, angle=0, size=12):
        self.d["labels"].append([text, round(x), round(y), round(angle), size])

    def save(self):
        assert self.d.get("land") and (self.d.get("blocks") or self.d.get("buildings"))
        (OUT / f"plates/{self.year}.json").write_text(
            json.dumps(self.d, separators=(",", ":"), allow_nan=False)
        )
        print(
            self.year,
            {k: len(v) for k, v in self.d.items() if type(v) == list},
            flush=True,
        )


def lines_to_blocks(plate, interior, roads, parks):
    ink = interior.buffer(-4).difference(union_all(roads)).difference(parks.buffer(1.4))
    for p in parts(ink):
        if p.area > 48:
            plate.add("blocks", p.simplify(0.45))


def warp(plate, d):
    year = plate.year
    if year >= 1947:
        f = lambda a: np.asarray(a) * 1274 / 700
        inv = lambda a: np.asarray(a) * 700 / 1274
        return f, inv
    t = np.array(d["ties"], dtype=float)
    smoothing = 4200 if year == 1854 else 500
    f = RBFInterpolator(t[:-1, :2], t[:-1, 2:], smoothing=smoothing)
    inv = RBFInterpolator(t[:-1, 2:], t[:-1, :2], smoothing=smoothing * 2.5)
    plate.d["checkMetres"] = round(
        float(np.linalg.norm(f(t[-1:, :2]) - t[-1:, 2:])) / 0.68, 1
    )
    if d.get("checks"):
        held = np.array([row[1:] for row in d["checks"]], dtype=float)
        errors = np.linalg.norm(f(held[:, :2]) - held[:, 2:], axis=1) / 0.68
        plate.d["registrationMetres"] = {
            "Broadway at Liberty": plate.d["checkMetres"],
            **{
                row[0]: round(float(error), 1)
                for row, error in zip(d["checks"], errors, strict=True)
            },
        }
    if year <= 1803:
        # The reverse spline is only an initial guess. Invert the forward
        # projection on the scan mesh so ink and traced vertices coincide.
        def inverse(target):
            source = inv(target)
            for _ in range(5):
                base = f(source)
                delta = target - base
                dx = f(source + [1, 0]) - base
                dy = f(source + [0, 1]) - base
                det = dx[:, 0] * dy[:, 1] - dx[:, 1] * dy[:, 0]
                usable = np.abs(det) > 0.018
                du = np.column_stack(
                    (
                        delta[:, 0] * dy[:, 1] - delta[:, 1] * dy[:, 0],
                        dx[:, 0] * delta[:, 1] - dx[:, 1] * delta[:, 0],
                    )
                )
                source[usable] += np.clip(du[usable] / det[usable, None], -50, 50)
            return source

        return f, inverse
    return f, inv


def scan(plate, d, inv):
    import cv2

    year = plate.year
    if year >= 1947:
        tif = CACHE / f"{year}-registered.tif"
        if not tif.exists():
            subprocess.run(
                [
                    "gdalwarp",
                    "-q",
                    "-t_srs",
                    "EPSG:4326",
                    "-te",
                    "-74.022196",
                    "40.699055",
                    "-74.000001",
                    "40.717196",
                    "-ts",
                    "1274",
                    "1370",
                    "-r",
                    "near",
                    str(CACHE / f"{year}.tif"),
                    str(tif),
                ],
                check=True,
            )
        img = cv2.imread(str(tif))
        out = img
        plate.d["original"] = [0, 0, 1274, 1370]
    else:
        img = cv2.imread(str(CACHE / d["image"]))
        if "crop" in d:
            l, t, r, b = d["crop"]
            img = img[t:b, l:r]
        w, h = d["size"]
        # Smooth inverse field sampled on a coarse mesh, then resampled at image resolution.
        left, top, width, height = 0, -200, 1600, 1640
        factor = 2 if year == 1803 else 1
        if year == 1803:
            left, top, width, height = 200, -640, 1680, 1960
        xs, ys = np.meshgrid(
            np.arange(left, left + width + 1, 4), np.arange(top, top + height + 1, 4)
        )
        uv = inv(np.column_stack((xs.ravel(), ys.ravel()))).reshape((*xs.shape, 2))
        uv *= np.array([img.shape[1] / w, img.shape[0] / h])
        pad = 2 * factor
        uv = cv2.resize(
            uv.astype("float32"), ((width + 4) * factor, (height + 4) * factor)
        )[pad:-pad, pad:-pad]
        out = cv2.remap(
            img,
            uv,
            None,
            cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_CONSTANT,
            borderValue=(212, 224, 225),
        )
        plate.d["original"] = [left, top, width, height]
    assert cv2.imwrite(
        str(OUT / f"originals/{year}.webp"), out, [cv2.IMWRITE_WEBP_QUALITY, 88]
    )
    if year <= 1803:
        # Preserve etched detail from the redraft without interpreting roofs as polygons.
        mono = cv2.cvtColor(out, cv2.COLOR_BGR2GRAY)
        relief = cv2.subtract(cv2.GaussianBlur(mono, (31, 31), 6), mono)
        # An ink-only alpha mask, since white paper on the transparent
        # atlas canvas would stamp the survey frame onto the background.
        engraving = np.full((*mono.shape, 4), (29, 42, 68, 0), np.uint8)
        engraving[:, :, 3] = np.minimum(
            240, np.rint(relief.astype("f") / 6) * 16
        ).astype("B")
        if year == 1803:
            # The northern and eastern neatlines mark the end of our crop.
            # Soften only those limits, never the coast or the original scan.
            ix = np.arange(mono.shape[1], dtype="f") / factor + left
            iy = np.arange(mono.shape[0], dtype="f") / factor + top
            taper = np.minimum(
                np.clip((1650 - ix) / 50, 0, 1), np.clip((iy[:, None] + 390) / 82, 0, 1)
            )
            engraving[:, :, 3] = np.uint8(engraving[:, :, 3] * taper)
        cv2.imwrite(
            str(OUT / f"plates/{year}-ink.webp"),
            engraving,
            [cv2.IMWRITE_WEBP_QUALITY, 86],
        )
        plate.d["engraving"] = f"/plates/{year}-ink.webp"
    return img


def trace(plate):
    year = plate.year
    d = traces[year]
    f, inv = warp(plate, d)
    img = scan(plate, d, inv)

    def points(s):
        src = np.fromstring(s, dtype=float, sep=" ").reshape(-1, 2)
        if year <= 1803:
            src = np.array(LineString(src).segmentize(10).coords)
        return f(src)

    def polygon(s):
        if year <= 1803:
            s += " " + " ".join(s.split()[:2])
        return poly(Polygon(points(s)))

    shore = points(d["shore"])
    edge = points(d["edge"])
    if year == 1854:
        # Follow the NYPL West Street junctions rather than distort the inter-pier shore.
        shore[:11] = [
            [610, -385],
            [571, -134],
            [546, 8],
            [527, 112],
            [499, 271],
            [491, 320],
            [481, 369],
            [460, 482],
            [406, 657],
            [364, 799],
            [334, 910],
        ]
        # West and South Street ends from NYPL 859 extend Wilson's crop.
        shore = np.vstack(
            (
                shore[:-1],
                [
                    [1396, 620],
                    [1445, 612],
                    [1490, 604],
                    [1509, 601],
                    [1618, 579],
                    [1739, 557],
                    [1871, 536],
                    [1957, 523],
                    [2043, 509],
                    [2149, 491],
                    [2155, 528],
                    [2208, 523],
                    [2242, 519],
                    [2395, 503],
                ],
            )
        )
        edge = np.array([shore[-1], [2395, -390], shore[0]])
    land = poly(Polygon(np.vstack((shore, edge[1:]))))
    if year == 1854:
        # Include street ends and building edges along the wharves, independently of registration offsets.
        land = land.buffer(6, join_style=2)
    plate.line("coast", LineString(shore))
    plate.line("limit", LineString(edge))
    # Show an explicit uncharted field landward of the trace.
    beyond = poly(
        Polygon([*edge, (edge[-1, 0], -1800), (3500, -1800), (3500, edge[0, 1])])
    )
    if year != 1854:
        plate.add("unknown", beyond.difference(land))
    parks = union_all([polygon(p) for p in d.get("parks", [])]).intersection(land)
    plate.add("parks", parks)
    if "common" in d:
        plate.add("common", polygon(d["common"]).intersection(land))
    for s in d.get("wall", []):
        plate.line("wall", LineString(points(s)))
    for s in d.get("water", []):
        plate.add("canals", polygon(s))
        land = land.difference(polygon(s))
    plate.add("land", land)
    for x, y, u, v, width in d.get("piers", []):
        a, b, c = f(np.array([[x, y], [u, v], [x + width, y]], float))
        if np.linalg.norm(b - a) < 1:
            continue
        if year == 1854 and y < 395 and x >= 199:
            # Wilson wharves are perpendicular to local West Street. Register the axis
            # by its attachment to the bulkhead, keeping the drawn length and width.
            from shapely.ops import nearest_points

            a = np.asarray(
                nearest_points(Point(a), LineString(shore[:11]))[1].coords[0]
            )
            length = math.hypot(u - x, v - y) * 1.56
            tangent = 0.155 if a[1] < 360 else 0.272
            b = a + np.array([-1, -tangent]) * length / math.hypot(1, tangent)
            c = a + np.array([1.52 * width, 0])
        geom = LineString([a + (a - b) * 0.16, b]).buffer(
            np.linalg.norm(a - c) / 2, cap_style="flat"
        )
        plate.add("piers", geom)
    for line in d.get("bridges", []):
        plate.line("bridges", LineString(points(line)))
    if year == 1803:
        import cv2

        assert cv2.imwrite(
            str(OUT / "originals/1803-key.webp"),
            cv2.imread(str(CACHE / "goerck-key.jpg")),
            [cv2.IMWRITE_WEBP_QUALITY, 90],
        )
        # The plan distinguishes solid numbered symbols from shaded block faces.
        # Joined wharf components share an outline at the slip entrance.
        docks = union_all([polygon(s) for s in d["wharves"]]).difference(land)
        plate.add("piers", docks)
        plate.add("pond", polygon(d["pond"]))
        symbols = []
        plate.d["sites"] = []
        for number, name, street, footprint in d["symbols"]:
            g = polygon(footprint)
            assert g.geom_type == "Polygon" and land.contains(g), name
            symbols.append(g)
            plate.d["sites"].append(
                dict(
                    number=number,
                    name=name,
                    street=street,
                    ring=path(g.exterior.coords),
                )
            )
        # Keep later tax-lot projections off surveyed streets, symbols, open
        # ground and the former waterfront. Leave other neighborhoods alone.
        allowed = union_all([polygon(s) for s in d["blocks"]]).difference(
            union_all(symbols).buffer(2)
        )
        plate.add("reserve", land.buffer(90).difference(allowed).simplify(0.3))
    for s in d.get("blocks", []):
        if year == 1854:
            plate.add("piers", polygon(s))
        else:
            plate.add("blocks", polygon(s).intersection(land))
    if "streets" in d:
        roads = [
            LineString(points(s)).buffer(5 if i == 0 else 3.3, quad_segs=2)
            for i, s in enumerate(d["streets"])
        ]
        # The northern extent of Maerschalck's outlots is not a built-up district.
        district = (
            land
            if year != 1755
            else land.intersection(
                polygon(
                    "120 530 477 276 615 216 775 312 1054 232 1054 842 100 837 45 708"
                )
            )
        )
        lines_to_blocks(plate, district, roads, parks)
    if year == 1947:
        import cv2

        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        mask = cv2.morphologyEx(
            (gray < 90).astype("uint8"),
            cv2.MORPH_OPEN,
            cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11)),
        )
        allowed = land.buffer(-14).difference(parks)
        for contour in cv2.findContours(
            mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
        )[0]:
            if cv2.contourArea(contour) < 200:
                continue
            p = poly(Polygon(contour[:, 0, :])).simplify(1.8).intersection(allowed)
            if p.area > 140:
                plate.add("blocks", p)
    if year == 1854:
        perris(plate, land, parks)
    for name, x, y, angle, size in d.get("labels", []):
        a, b = f(
            np.array(
                [
                    [x, y],
                    [
                        x + 18 * math.cos(math.radians(angle)),
                        y + 18 * math.sin(math.radians(angle)),
                    ],
                ]
            )
        )
        az = math.degrees(math.atan2(*(b - a)[::-1])) if angle != 0 else 0
        plate.label(name, *a, (az + 90) % 180 - 90, size)


def perris(plate, land, parks):
    with zipfile.ZipFile(CACHE / "streets.zip") as z:
        import io

        s = shapefile.Reader(
            **{
                ext: io.BytesIO(z.read("nyc-historical-streets-master/859/859." + ext))
                for ext in ("shp", "dbf", "shx")
            }
        )
    roads = []
    for rec in s.iterShapeRecords():
        if rec.shape.bbox[1] > 40.723:
            continue
        ln = transform(project, shape(rec.shape.__geo_interface__))
        if ln.intersects(land):
            width = {
                "broadway": 7.6,
                "wall street": 5.1,
                "west street": 8,
                "south street": 7,
            }.get(rec.record.name, 3.8)
            roads.append(ln.buffer(width, quad_segs=3))
    lines_to_blocks(plate, land, roads, parks)
    for feat in json.loads((CACHE / "perris.geojson").read_bytes())["features"]:
        g = shape(feat["geometry"])
        if g.bounds[1] > 40.723 or g.bounds[0] > -73.980:
            continue
        p = transform(project, g)
        if p.intersects(land):
            plate.add("buildings", poly(p) if not p.is_valid else p)
    for args in [
        ("BROADWAY", 697, 566, -57, 17),
        ("WALL ST.", 769, 846, 40, 14),
        ("CITY HALL|PARK", 918, 330, 0, 12),
        ("THE|BATTERY", 425, 1070, 0, 12),
        ("BOWLING|GREEN", 493, 937, 0, 8),
        ("CHAMBERS ST.", 749, 135, 29, 11),
        ("WEST ST.", 467, 436, -79, 11),
        ("WILLIAM ST.", 852, 658, -51, 10),
        ("PEARL ST.", 1010, 716, -32, 10),
        ("BROAD ST.", 610, 1022, 89, 11),
        ("FULTON ST.", 933, 641, 44, 11),
        ("GREENWICH ST.", 460, 693, -74, 10),
        ("BEAVER ST.", 567, 922, 3, 9),
    ]:
        plate.label(*args)


def current(plate):
    def features(name):
        return json.loads((CACHE / "modern" / f"{name}.geojson").read_bytes())[
            "features"
        ]

    def geom(feat):
        return transform(project, shape(feat["geometry"]))

    land = max(parts(geom(features("land")[0])), key=lambda p: p.area)
    plate.add("land", land)
    parks = union_all([geom(g) for g in features("parks")]).intersection(land)
    plate.add("parks", parks)
    roads = []
    for feat in json.loads((CACHE / "roads").read_bytes())["features"]:
        props = feat["properties"]
        if props["rw_type"] not in ["1", "2", "3", "4", "6"]:
            continue
        ln = geom(feat)
        if props["rw_type"] == "3" and props.get("stname_label") in (
            "BROOKLYN BRG",
            "MANHATTAN BRG",
        ):
            plate.line("bridges", ln)
        if ln.intersects(land):
            roads.append(ln.buffer(5, quad_segs=3))
    lines_to_blocks(plate, land, roads, parks)
    for b in features("buildings"):
        plate.add("buildings", geom(b).intersection(land))
    for label in [
        ("THE|BATTERY", 337, 1119, 0, 13),
        ("CITY HALL|PARK", 908, 324, 0, 12),
        ("BROADWAY", 692, 572, -57, 14),
        ("WALL ST.", 766, 851, 40, 12),
    ]:
        plate.label(*label)


def census(plate):
    year = plate.year
    blocks = []
    for r in shapefile.Reader(str(CACHE / f"{year}.zip")).iterShapeRecords():
        if (
            r.shape.bbox[1] > 40.724
            or int(r.record.as_dict()["ALAND" + str(year)[2:]]) <= 0
        ):
            continue
        g = transform(project, shape(r.shape.__geo_interface__))
        if g.intersects(CLIP):
            blocks.append(poly(g))
    land = max(parts(union_all(blocks)), key=lambda p: p.area)
    plate.add("land", land)
    for g in blocks:
        if g.intersection(land).area > 0:
            plate.add("blocks", g.buffer(-3.3, join_style=2))
    plate.label("MANHATTAN", 725, 543, -56, 15)


if __name__ == "__main__":
    for y in map(int, sys.argv[1:] or FILES):
        fetch(y)
        p = Plate(y)
        if y in traces:
            trace(p)
        elif y in (2000, 2010):
            census(p)
        elif y == 2026:
            current(p)
        else:
            raise ValueError("Missing processor")
        p.save()
