"""Join the engraved north edge of Ratzer to the mapped part of the next plan."""

import json
from functools import reduce
from pathlib import Path
from mosaic import serialize

import cv2
import numpy as np
import shapely as shp

PUBLIC = Path(__file__).resolve().parents[1] / "public"
OUT = PUBLIC / "continuous"
RAW = PUBLIC / "mosaic"
CAT = json.loads((RAW / "index.json").read_text())["sources"]
SOUTH = "plan-1767"


def geometry(rings):
    return reduce(
        shp.symmetric_difference,
        [shp.Polygon(np.array(r).reshape(-1, 2)) for r in rings],
    )


def join(year):
    cuts = json.loads((RAW / f"{year}.json").read_text())
    north = "context-14721"
    regions = {k: geometry(r) for k, _, _, r in cuts}
    # Ratzer's ornamental rule ends at approximately y = -2550 - .10x.
    # The 1811 print ends diagonally on the west. Stop inside the engraved
    # area, before the pink binding and grey scanner bed.
    frame = shp.Polygon([(0, -3400), (3755, -3400), (3755, -2825.5), (0, -2450)])
    top = regions[SOUTH].intersection(frame)
    usable = shp.Polygon(
        [(610, -3410), (3755, -3410), (3755, -2100), (2000, -2250), (610, -3035)]
    )
    extension = shp.Polygon(
        [
            (638.6, -3287.8),
            (1352.874, -2857.746),
            (1800, -2800),
            (1800, -2110),
            (610, -2110),
        ]
    )
    transfer = top.union(extension).intersection(usable).intersection(frame)
    regions[SOUTH] = regions[SOUTH].difference(frame)
    regions[north] = regions[north].union(transfer)
    # Share the western junction vertex before rounding the coordinates.
    regions[SOUTH] = shp.snap(regions[SOUTH], regions[north], 0.001)
    # The western junction now has a third owner behind the two plans.
    background = "eddy-1828" if year >= 1828 else "context-13077"
    if background in regions:
        regions[background] = regions[background].difference(regions[north])
    result = serialize(regions)
    (OUT / f"cuts-{year}.json").write_text(json.dumps(result, separators=(",", ":")))
    return regions, north


def blend(north):
    # Work in atlas coordinates. The blend is confined to a strip where
    # the two sources meet. There is no extrapolation of missing linework.
    x, y, w, h = 300, -3400, 3456, 1130
    u, v = np.meshgrid(np.arange(w, dtype="f") + x, np.arange(h, dtype="f") + y)

    def sample(key):
        a, b, c, d = CAT[key]["rect"]
        im = cv2.imread(str(OUT / (key + ".webp")))
        return cv2.remap(
            im, (u - a) * im.shape[1] / c, (v - b) * im.shape[0] / d, cv2.INTER_LINEAR
        )

    # Signed distance along the slant of the frame. Fade only the first
    # 120 units of printed terrain below the ornament.
    def ease(z):
        t = np.clip(z, 0, 1)
        return t * t * (3 - 2 * t)

    dist = v + 2450 + 0.1 * u
    lower = ease((dist + 52) / 104)
    upper = 1 - lower
    upper *= ease((u - 610) / 110) * ease((0.565 * u - 3378 - v) / 155)
    image = sample(SOUTH) * lower[:, :, None] + sample(north) * upper[:, :, None]
    image += (1 - upper - lower)[:, :, None] * np.array([211, 231, 243])
    # Feather the exposed western margin towards unprinted paper.
    alpha = ease((dist + 460) / 96) * ease((115 - dist) / 56)
    alpha = np.maximum(
        alpha,
        ease((1500 - u) / 230) * ease((v + 3400) / 110) * ease((-2300 - v) / 150),
    )
    im = np.dstack((np.clip(image, 0, 255), alpha * 255)).astype("B")
    assert cv2.imwrite(
        str(OUT / f"edge-{north}.webp"), im, [cv2.IMWRITE_WEBP_QUALITY, 91]
    )


def build():
    for year in (1811, 1817, 1826, 1828):
        _, north = join(year)
        if year == 1811:
            blend(north)


if __name__ == "__main__":
    build()
