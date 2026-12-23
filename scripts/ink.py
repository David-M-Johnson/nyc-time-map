"""Separate printed building tint and street ink using the NYPL sheet controls.

The observation is a patch of building ink, which can cover more than one house.
Text, boundaries, setbacks, roads and uncolored cadastral lots are not roofs.
"""

from atlas_scans import HERE, inventory, sheet, list_set
from regional import coords
import cv2, sys
import numpy as np
import shapely as shp

GROUPS = ("brooklyn", "bronx", "richmond", "queens", "manhattan")
STORE = HERE / "registered"
STORE.mkdir(exist_ok=True)
cv2.setNumThreads(2)


def fit(src, dst):
    # Robust initial similarity fit prevents a single mistaken intersection
    # or incorrectly indexed inset from pulling the entire sheet off its grid.
    A, inlier = cv2.estimateAffinePartial2D(
        src, dst, ransacReprojThreshold=9, maxIters=1200
    )
    if A is None:
        return None

    def error(a):
        return np.linalg.norm(src @ a[:, :2].T + a[:, 2] - dst, axis=1)

    ok = error(A) < 11
    if ok.sum() < max(4, len(src) * 0.68):
        return None
    u = np.column_stack((src, np.ones(len(src))))
    if ok.sum() >= 6:
        L = np.linalg.lstsq(u[ok], dst[ok], rcond=None)[0].T
        s = np.linalg.svd(L[:, :2], compute_uv=False)
        if s[0] < s[1] * 1.045 and np.median(error(L)) <= np.median(error(A)) * 1.2:
            A = L
    residual = error(A)
    sc = np.sqrt(np.linalg.det(A[:, :2]))
    if np.median(residual) > 5 or sc > 1.06 or sc < 0.1:
        return None
    return A, residual, ok


def learn(im, fam):
    # Learn the paper/ink modes independently on each scan. Compare warm
    # chroma against local paper, suppressing neutral engraved type.
    b, g, r = cv2.split(cv2.GaussianBlur(im, (5, 5), 0.9).astype("int16"))
    x = r - g
    y = g - b
    a = (
        np.stack((x[::11, ::11], y[::11, ::11], r[::11, ::11] / 6), axis=-1)
        .reshape(-1, 3)
        .astype("f")
    )
    a = a[(a[:, 2] > 22) & (a[:, 0] > -8)]
    cv2.setRNGSeed(7)
    _, _, centers = cv2.kmeans(
        a,
        8,
        None,
        (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 16, 0.18),
        2,
        cv2.KMEANS_PP_CENTERS,
    )
    candidates = centers[centers[:, 2] > centers[:, 2].max() - 3]
    px, py, _ = min(candidates, key=lambda c: abs(c[0] - c[1]) + max(c[0], c[1]) * 0.27)
    bias = np.clip(px - py, -13, 9)
    pink = (x - y > bias + 19) & (x > max(25, px + 9)) & (r > 113)
    yellow = (y - x > 18 - bias) & (y > max(33, py + 10)) & (r > 116)
    if fam == "brooklyn":
        # The road wash is ochre, unlike the pink masonry and lemon frame symbols.
        yellow = (y - x > 12) & (y > 38) & (r > 138)
        pink = (x - y > 21) & (x > 35) & (r > 115)
    if fam == "manhattan":
        pink = (x - y > 19) & (x > 34) & (r > 143)
        yellow = (y - x > 15) & (y > 38) & (r > 144)
    street = (x >= 28) & (y >= 28) & (abs(x - y) < 14) & (r >= 155)
    return pink, yellow, street


def process(f, fam, debug=False):
    k = f["properties"]["id"]
    dest = STORE / f"{k}.npz"
    if not (HERE / f"{k}.jpg").exists():
        return "missing"
    im, src, dst = sheet(f)
    reg = fit(src, dst)
    if not reg:
        return "registration"
    A, d, ok = reg
    outline = shp.transform(
        shp.geometry.shape(f["geometry"]), coords, interleaved=False
    ).buffer(0)
    # Never extrapolate an uncontrolled sheet into a neighboring volume.
    l, t, r, b = outline.bounds
    if max(r - l, b - t) > 3800 or outline.area < 2000:
        return "outline"
    constrained = shp.convex_hull(shp.multipoints(dst[ok])).buffer(270)
    outline = outline.intersection(constrained)
    if outline.is_empty:
        return "outside"
    mask = np.zeros(im.shape[:2], np.uint8)
    inv = cv2.invertAffineTransform(A)
    for p in shp.get_parts(outline):
        if p.geom_type == "Polygon" and not p.is_empty:
            cv2.fillPoly(
                mask,
                [
                    np.rint(np.array(c.coords) @ inv[:, :2].T + inv[:, 2]).astype("i")
                    for c in [p.exterior, *p.interiors]
                ],
                255,
            )
    mask[: int(len(mask) * 0.04)] = mask[int(len(mask) * 0.965) :] = 0
    mask[:, : int(mask.shape[1] * 0.032)] = mask[:, int(mask.shape[1] * 0.97) :] = 0
    red, yellow, road = learn(im, fam)
    if 7235 <= k <= 7267:
        # The 1855 prints use very light pink and straw washes. Calibrate
        # chroma on the paper rather than matching 1886 ink density.
        blue, green, red_channel = cv2.split(
            cv2.GaussianBlur(im, (5, 5), 0.9).astype("int16")
        )
        c = red_channel - 2 * green + blue
        red = (c > 12) & (red_channel - green > 12) & (red_channel > 128)
        yellow = (c < -14) & (green - blue > 15) & (red_channel > 136)
    layers = []
    for z in [red, yellow]:
        seed = cv2.morphologyEx(
            np.uint8(z) * mask,
            cv2.MORPH_OPEN,
            cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)),
        )
        # Bridge only short print gaps, preserving alleys, yards and block interiors.
        closed = cv2.morphologyEx(seed, cv2.MORPH_CLOSE, np.ones((3, 3), "B"))
        layers.append(closed)
    ink = np.maximum(*layers)
    ink = cv2.medianBlur(ink, 3)
    share = round(float((ink > 0).sum() / max(1, (mask > 0).sum())), 4)
    if share > 0.55 or not np.isfinite(share):
        return "pigment"
    if debug:
        a = (im * 0.65).astype("B")
        a[layers[0] > 0] = [50, 70, 245]
        a[layers[1] > 0] = [12, 225, 255]
        a[mask == 0] //= 2
        cv2.imwrite(str(HERE / f"seg{k}.jpg"), a)
    road = cv2.medianBlur(road.astype("B") * mask, 5)
    np.savez_compressed(
        dest,
        A=A,
        ink=ink,
        road=road,
        mask=mask,
        d=d,
        bounds=[l, t, r, b],
        coverage=share,
    )
    return round(float(np.median(d)) / 0.68, 1), share


def available(F):
    for fam in GROUPS:
        for k in list_set(fam, F):
            if (STORE / f"{k}.npz").exists():
                yield fam, k, F[k]


if __name__ == "__main__":
    F = inventory()
    for fam in GROUPS:
        for k in list_set(fam, F):
            if len(sys.argv) > 1 and str(k) not in sys.argv:
                continue
            print(fam, k, process(F[k], fam, len(sys.argv) > 1), flush=True)
