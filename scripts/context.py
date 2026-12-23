"""Keep previous mapped terrain only beyond the new sheet's actual coverage."""

import json
from pathlib import Path
import cv2
import numpy as np
from planning import plate

ROOT = Path(__file__).resolve().parents[1] / "public"
SCALE = 0.48
LEFT, TOP = 0, -3100
W, H = round(3800 * SCALE), round(3940 * SCALE)


def mask(polygons):
    a = np.zeros((H, W), np.uint8)
    for polygon in polygons:
        cv2.fillPoly(
            a,
            [
                np.rint((np.array(r).reshape(-1, 2) - [LEFT, TOP]) * SCALE).astype("i")
                for r in polygon
            ],
            255,
        )
    return a


def beyond(polygons, meters):
    d = cv2.distanceTransform(255 - mask(polygons), cv2.DIST_L2, 3)
    return np.clip(d / (meters * 0.68 * SCALE), 0, 1)


def align(p):
    x, y, w, h = p["original"]
    im = cv2.imread(str(ROOT / p["engraving"][1:]), -1)
    M = (
        np.array([[w / im.shape[1], 0, x - LEFT], [0, h / im.shape[0], y - TOP]])
        * SCALE
    )
    return cv2.warpAffine(im, M, (W, H))


def build():
    old = plate(1767)
    later = plate(1797)
    # Reject the town, quays and marginal ink. Past surveys serve as
    # geographic context and never supply additional individual buildings.
    terrain = align(old)
    terrain[:, :, 3] = np.uint8(
        terrain[:, :, 3]
        * beyond(old["reserve"], 150)
        * beyond(later["land"], 180)
        * 0.78
    )
    for year in [1797, 1803]:
        p = plate(year)
        out = terrain.copy()
        if year == 1803:
            # The 1803 crop ends west of Corlears Hook. Use the older
            # edition there. Do not allow any double exposure in town.
            fringe = align(later)
            fringe[:, :, 3] = np.uint8(
                fringe[:, :, 3] * beyond(p["land"] + p["piers"], 87) * 0.85
            )
            take = fringe[:, :, 3] > 0
            out[take] = fringe[take]
        out[mask(p["land"]) > 0, 3] = 0
        out[:, :, 3] = np.minimum(240, ((out[:, :, 3].astype("i") + 6) // 12) * 12)
        path = f"/plates/{year}-surroundings.webp"
        assert cv2.imwrite(str(ROOT / path[1:]), out, [cv2.IMWRITE_WEBP_QUALITY, 85])
        # Exact mapped footprints let the source viewer follow the older
        # sheet when the camera moves beyond the boundary of the new one.
        areas = [[1767, old["land"]]]
        if year == 1803:
            areas.insert(0, [1797, later["land"]])
        p["context"] = dict(
            areas=areas,
            image=path,
            bounds=[LEFT, TOP, W / SCALE, H / SCALE],
            years=[1767] if year == 1797 else [1767, 1797],
        )
        (ROOT / f"plates/{year}.json").write_text(json.dumps(p, separators=(",", ":")))


if __name__ == "__main__":
    build()
