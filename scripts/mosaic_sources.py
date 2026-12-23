"""Register the scans behind the atlas that were previously available only by archive link."""

from functools import reduce
import json

import cv2
import numpy as np
import rasterio
from rasterio.warp import reproject, Resampling
from rasterio.transform import from_bounds
import shapely as shp

from acquire_city import CACHE, ROOT, sheetfile
from atlas_scans import inventory, url
from mosaic_images import registered_scan, corrected
from mosaic_context import context
from regional import coords

PUBLIC = ROOT / "public"
DEST = PUBLIC / "originals/mosaic"
cv2.setNumThreads(2)


def read(path):
    return json.loads(path.read_text())


def save(key, image):
    assert cv2.imwrite(str(DEST / f"{key}.webp"), image, [cv2.IMWRITE_WEBP_QUALITY, 84])


def rectangle(g):
    l, t, r, b = g.bounds
    return [
        int(np.floor(l)),
        int(np.floor(t)),
        int(np.ceil(r) - np.floor(l)),
        int(np.ceil(b) - np.floor(t)),
    ]


def warp(key, image, a, region, size, refresh=False):
    """Restrict use to the intersection of the paper and the supported survey area."""
    h, w = image.shape[:2]
    corners = np.array([[0, 0], [w, 0], [w, h], [0, h]])
    area = region.intersection(shp.Polygon(corners @ a[:, :2].T + a[:, 2]))
    x, y, w, h = rectangle(area)
    scale = min(size / max(w, h), 1 / np.sqrt(np.linalg.det(a[:, :2])))
    dim = np.rint(np.array([w, h]) * scale).astype(int)
    matrix = np.c_[a[:, :2], a[:, 2] - [x, y]] * (dim / [w, h])[:, None]
    if refresh or not (DEST / f"{key}.webp").exists():
        scan = cv2.warpAffine(
            image, matrix, tuple(dim), borderMode=cv2.BORDER_REPLICATE
        )
        save(key, scan)
    return [x, y, w, h], area


def perris():
    features = inventory()
    records = read(ROOT / "data/perris-plates.json")
    for p in sorted(records, key=lambda row: row["sheet"]):
        k = p["id"]
        f = features[k]
        assert p["uuid"] == f["properties"]["data"]["uuid"]
        # Plate 74 has four ties along one street and only one off the line.
        # The resulting 1.56:1 stretch is unsupported. Keep Wilson there.
        if k == 11710:
            continue
        image, src, target = registered_scan(f)
        a, _ = cv2.estimateAffine2D(src, target, ransacReprojThreshold=6)
        delta = np.linalg.norm(src @ a[:, :2].T + a[:, 2] - target, axis=1)
        inliers = delta < 9
        singular = np.linalg.svd(a[:, :2], compute_uv=False)
        assert np.linalg.det(a[:, :2]) > 0 and singular[0] / singular[-1] <= 1.35, k
        assert np.median(delta) < 5 and inliers.sum() >= max(4, 0.68 * len(src)), k
        # Use the actual cutline. The collection footprint used for dating
        # buildings has an extra buffer that would paste neighboring margins.
        region = shp.transform(
            shp.geometry.shape(f["geometry"]), coords, interleaved=False
        ).buffer(0)
        region = region.intersection(
            shp.multipoints(target[inliers]).convex_hull.buffer(215)
        )
        key = f"perris-{k}"
        scan = corrected(f)
        stale = scan and (
            not (DEST / f"{key}.webp").exists()
            or scan.stat().st_mtime > (DEST / f"{key}.webp").stat().st_mtime
        )
        rect, area = warp(key, image, a, region, 2080, stale)
        yield (
            dict(
                id=key,
                year=p["year"],
                title=p["title"],
                name=f"Perris · Pl. {p['sheet']}",
                url=url(f),
                rect=rect,
                kind="property",
                controls=int(inliers.sum()),
                fit=round(float(np.median(delta)) / 0.68, 2),
            ),
            area,
        )


def environs():
    # Same graticule as early_streets.environs, including the working crop's
    # offset. Exclude marginal text, the scale and the upper right legend.
    im = cv2.imread(str(CACHE / "ct000245-3000.jpg"))
    x0, y0 = coords(-74, 40 + 40 / 60)
    sx, sy = 57392 / 1907, 75520.8 / 2540
    a = np.array([[sx, 0, x0 - 775 * sx], [0, sy, y0 - 855 * sy]])
    neat = np.array(
        [
            [210, 500],
            [573, 500],
            [730, 228],
            [1019, 228],
            [1032, 404],
            [1274, 428],
            [1274, 1460],
            [210, 1460],
        ]
    )
    region = shp.Polygon(neat @ a[:, :2].T + a[:, 2])
    a[:, :2] *= 1810 / im.shape[0]
    rect, area = warp("environs", im, a, region, 2800)
    return dict(
        id="environs",
        year=1860,
        title="New York City and environs",
        name="City & environs",
        url="https://www.loc.gov/item/98687126/",
        rect=rect,
        kind="regional",
    ), area


def usgs(s):
    w, s0, e, n = s["bounds"]
    year = int(s["title"][-4:])
    place = s["title"].split(" for ")[1].split(",")[0]
    x, y = coords(w, n)
    r, b = coords(e, s0)
    key = f"usgs-{s['key']}"
    return dict(
        id=key, year=year, title=s["title"], name=place, url=s["url"], kind="survey"
    ), shp.box(x, y, r, b)


def early_surveys(city):
    for source in read(ROOT / "data/early-surveys.json"):
        row, area = usgs(source)
        area = area.intersection(city)
        if area.is_empty:
            continue
        x, y, w, h = rectangle(area)
        row["rect"] = [x, y, w, h]
        if not (DEST / (row["id"] + ".webp")).exists():
            bounds = (
                (x - 700) / 57392 - 74.010,
                40.707 - (y + h - 770) / 75520.8,
                (x + w - 700) / 57392 - 74.010,
                40.707 - (y - 770) / 75520.8,
            )
            k = min(1 / 3, 3600 / max(w, h))
            cols, rows = round(w * k), round(h * k)
            raw = np.empty((3, rows, cols), np.uint8)
            with rasterio.open(sheetfile(source["key"])) as ds:
                reproject(
                    rasterio.band(ds, [1, 2, 3]),
                    raw,
                    dst_transform=from_bounds(*bounds, cols, rows),
                    dst_crs="EPSG:4326",
                    resampling=Resampling.bilinear,
                    warp_mem_limit=64,
                )
            save(row["id"], raw.transpose(1, 2, 0)[:, :, ::-1])
        yield row, area


def prepare():
    DEST.mkdir(exist_ok=True)
    ref = read(PUBLIC / "reference/index.json")
    city = reduce(
        shp.symmetric_difference,
        (shp.Polygon(np.array(r).reshape(-1, 2)).buffer(0) for r in ref["clip"]),
    )
    rows = []
    for row, area in [
        *perris(),
        *context(inventory(), warp),
        environs(),
        *early_surveys(city),
    ]:
        rows.append([row, shp.to_wkt(area, rounding_precision=3)])
    (CACHE / "mosaic-registrations.json").write_text(json.dumps(rows))
    print(f"Registered {len(rows)} additional sheets")


if __name__ == "__main__":
    prepare()
