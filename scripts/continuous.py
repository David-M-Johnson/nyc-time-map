"""Render display-only derivatives. Preserve the dated cutlines and untouched source plates."""

import json
from pathlib import Path

import cv2
import numpy as np
from atlas_scans import HERE, inventory
from mosaic_images import CORRECTED
from PIL import Image
from regional import coords

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "public"
OUT = PUBLIC / "continuous"
CAT = json.loads((PUBLIC / "mosaic/index.json").read_text())["sources"]
cv2.setNumThreads(1)


def registration(key, f):
    plate = key.split("-")[1]
    meta = json.loads((HERE / (plate + ".json")).read_text())
    g = np.asarray(f["properties"]["data"]["gcps"])
    uv = g[:, :2] / [meta["width"], meta["height"]]
    dst = np.column_stack(coords(g[:, 3], g[:, 2]))
    original = HERE / (plate + ".jpg")
    cropped = CORRECTED / (plate + ".jpg")
    srcfile = cropped if cropped.exists() else original
    with Image.open(srcfile) as im:
        size = np.array(im.size)
    if key.startswith("atlas-"):
        with Image.open(original) as im:
            base = np.array(im.size)
        a = np.load(HERE / "registered" / (plate + ".npz"))["A"].astype(float)
        a[:, :2] *= base / size
    else:
        a, _ = cv2.estimateAffine2D(uv * size, dst, ransacReprojThreshold=6)
    p = uv * size @ a[:, :2].T + a[:, 2]
    delta = p - dst
    ok = np.linalg.norm(delta, axis=1) < (9 if key.startswith("perris") else 11)
    return srcfile, a, dst[ok], delta[ok]


def distances(a, b):
    return ((a[:, None] - b) ** 2).sum(axis=2)


def correction(pts, delta):
    # Predict the residual of each tie using only other locations on the
    # same print. Exclude repeated controls on the same intersection.
    d = distances(pts, pts)
    span = np.linalg.norm(np.ptp(pts, axis=0))
    sigma = max(30, span * 0.18)
    weights = np.exp(-0.5 * d / sigma**2)
    weights[d < 25] = 0
    predicted = weights @ delta / (0.8 + weights.sum(axis=1, keepdims=True))
    before = np.linalg.norm(delta, axis=1)
    after = np.linalg.norm(delta - predicted, axis=1)
    good = (
        len(pts) >= 6
        and np.mean(after) < np.mean(before) * 0.96
        and np.median(after) <= np.median(before)
    )
    return sigma, good, before, after


def controls():
    features = inventory()
    records = {}
    for key, row in CAT.items():
        if row["kind"] != "property":
            continue
        path, a, pts, delta = registration(key, features[int(key.split("-")[1])])
        sigma, good, before, after = correction(pts, delta)
        records[key] = [path, a, pts, delta, sigma, good, before, after]
    return records


def field(rect, record):
    # Inverse map in ground units, so the correction is independent of zoom.
    _, _, pts, delta, sigma, good, *_ = record
    x, y, w, h = rect
    grid = np.mgrid[0:33, 0:33][::-1].transpose(1, 2, 0)
    pos = grid.reshape(-1, 2) / 32 * [w, h] + [x, y]
    if not good:
        return np.zeros((33, 33, 2), np.float32)
    d = distances(pos, pts)
    weight = np.exp(-0.5 * d / sigma**2)
    shift = weight @ delta / (0.8 + weight.sum(axis=1, keepdims=True))
    # Do not carry the local fit beyond its support. Bound the displacement
    # gradient in both directions to prevent folds and excessive stretching.
    shift *= np.exp(-0.5 * d.min(axis=1, keepdims=True) / sigma**2)
    flow = shift.reshape(33, 33, 2)
    gradient = sum(
        np.linalg.norm(np.diff(flow, axis=ax), axis=2).max() * 32 / dim
        for ax, dim in [(0, h), (1, w)]
    )
    return (
        flow / max(1, gradient / 0.12, np.linalg.norm(shift, axis=1).max() / 4)
    ).astype("f")


def rectify(rect, record, original_size):
    filename, a, *_ = record
    im = cv2.imread(str(filename))
    x, y, w, h = rect
    # Sample the actual digitization, not an enlarged copy of the old preview.
    factor = min(
        3400 / max(w, h),
        max(max(original_size) / max(w, h), 1.18 / np.sqrt(np.linalg.det(a[:, :2]))),
    )
    W, H = np.rint(np.array([w, h]) * factor).astype(int)
    flow = field(rect, record)
    inv = cv2.invertAffineTransform(a)
    out = np.empty((H, W, 3), "B")
    xx = np.arange(W, dtype="f")[None, :] / W
    for start in range(0, H, 256):
        yy = np.arange(start, min(start + 256, H), dtype="f")[:, None] / H
        u, v = np.broadcast_arrays(xx, yy)
        offset = cv2.remap(
            flow,
            (u * 32).astype("f"),
            (v * 32).astype("f"),
            cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_REPLICATE,
        )
        gx = x + w * xx + offset[:, :, 0]
        gy = y + h * yy + offset[:, :, 1]
        sx = (gx * inv[0, 0] + gy * inv[0, 1] + inv[0, 2]).astype("f")
        sy = (gx * inv[1, 0] + gy * inv[1, 1] + inv[1, 2]).astype("f")
        out[start : start + len(yy)] = cv2.remap(
            im,
            sx,
            sy,
            cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_CONSTANT,
            borderValue=(207, 223, 225),
        )
    return out


def paper(im, property_sheet):
    # Estimate low-frequency paper color using the lightest low-chroma samples
    # in each cell. Ignore the neutral scanner mount and saturated printed tints.
    thumb = cv2.resize(im, (384, 384), interpolation=cv2.INTER_AREA)
    rgb = (
        thumb.reshape(12, 32, 12, 32, 3)
        .transpose(0, 2, 1, 3, 4)
        .reshape(144, 1024, 3)
        .astype("f")
    )
    valid = (
        (rgb.min(2) > 128)
        & (np.ptp(rgb, axis=2) < 62)
        & (np.abs(rgb - [207, 223, 225]).max(2) > 4)
    )
    if not property_sheet:
        valid = (
            (rgb.min(2) > 68)
            & (np.ptp(rgb, axis=2) < 124)
            & (np.abs(rgb - [207, 223, 225]).max(2) > 6)
        )
    brightness = np.where(valid, rgb.mean(2), -1)
    top = np.argsort(brightness, axis=1)[:, -100:]
    samples = np.take_along_axis(rgb, top[:, :, None], axis=1).mean(1)
    ok = valid.sum(1) > 150
    if not ok.any():
        return im, [0, 0, 0], [0, 0, 0]
    center = np.median(samples[ok], axis=0)
    samples[~ok] = center
    local = cv2.GaussianBlur(samples.reshape(12, 12, 3), (5, 5), 1.15)
    # A common white point blends the substrates. Multiplicative correction
    # preserves black linework and bounds changes to colored washes.
    white = np.array([211, 231, 243], dtype="f")
    gain = np.clip(white / (center * 0.44 + local * 0.56), 0.87, 1.22)
    if not property_sheet:
        gain = np.clip(white / (center * 0.67 + local * 0.33), 0.85, 2.1)
    h, w = im.shape[:2]
    for i in range(3):
        layer = cv2.resize(gain[:, :, i], (w, h), interpolation=cv2.INTER_LINEAR)
        im[:, :, i] = cv2.multiply(im[:, :, i], layer, dtype=cv2.CV_8U)
    if not property_sheet:
        grey = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
        ramp = np.clip(
            np.arange(256)[:, None] * np.array([[0.91, 0.99, 1.04]]), 0, 255
        ).astype("B")
        im = cv2.addWeighted(im, 0.62, ramp[grey], 0.38, 0)
    return (
        im,
        center.round(1).tolist(),
        (center * np.median(gain, axis=(0, 1))).round(1).tolist(),
    )


def overview_pages():
    # The four-pixel replicated gutter leaves one pixel even at quarter size.
    for page in OUT.glob("sheets-*-*.webp"):
        if page.stem.endswith(("-half", "-quarter")):
            continue
        image = cv2.imread(str(page))
        for divisor, suffix in [(2, "half"), (4, "quarter")]:
            target = page.with_name(f"{page.stem}-{suffix}.webp")
            small = cv2.resize(image, None, fx=1/divisor, fy=1/divisor, interpolation=cv2.INTER_AREA)
            assert cv2.imwrite(str(target), small, [cv2.IMWRITE_WEBP_QUALITY, 90])


def pack(catalog):
    # Retain the locality ordering of the original sprite pages and expand
    # the crop gutters so interpolation cannot bleed into a different plate.
    pages = {}
    for key, row in CAT.items():
        if row["kind"] == "property":
            page = Path(row["preview"][0]).name
            pages.setdefault(page, []).append(key)
    for name, keys in pages.items():
        sprite = np.full(
            (488 * ((len(keys) + 4) // 5), 488 * min(5, len(keys)), 3), 225, "B"
        )
        for i, key in enumerate(keys):
            x, y = 4 + 488 * (i % 5), 4 + 488 * (i // 5)
            small = OUT / (key + "-small.webp")
            im = cv2.imread(str(small))
            h, w = im.shape[:2]
            sprite[y - 4 : y + h + 4, x - 4 : x + w + 4] = cv2.copyMakeBorder(
                im, 4, 4, 4, 4, cv2.BORDER_REPLICATE
            )
            catalog[key]["preview"] = ["/continuous/" + name, x, y, w, h]
        assert cv2.imwrite(str(OUT / name), sprite, [cv2.IMWRITE_WEBP_QUALITY, 88])
    (OUT / "index.json").write_text(json.dumps(catalog, separators=(",", ":")))
    # The intermediate thumbnails are only build inputs.
    scratch = ROOT / "cache" / "continuous"
    scratch.mkdir(exist_ok=True)
    for keys in pages.values():
        for key in keys:
            small = OUT / (key + "-small.webp")
            small.replace(scratch / small.name)


def soften_boundary(im, rect):
    # Fade the regional print into the paper at the artificial city limits.
    # Preserve the full registered scan in original sheet mode.
    x, y, w, h = rect
    mask = np.zeros(im.shape[:2], np.uint8)
    clip = json.loads((PUBLIC / "reference/index.json").read_text())["clip"]
    scale = np.array(im.shape[1::-1]) / [w, h]
    rings = [np.rint((np.reshape(r, (-1, 2)) - [x, y]) * scale).astype(np.int32)
             for r in clip]
    cv2.fillPoly(mask, rings, 1)
    a = np.clip((cv2.distanceTransform(mask, cv2.DIST_L2, 5) - 2) / 60, 0, 1)
    a = (a * a * (3 - 2 * a))[:, :, None]
    return np.rint(im * a + np.array([207, 223, 225], dtype='f') * (1 - a)).astype(np.uint8)


def build(refresh_background=False):
    from concurrent.futures import ThreadPoolExecutor

    OUT.mkdir(exist_ok=True)
    reg = controls()
    if refresh_background:
        previous = json.loads((ROOT / "data/continuous-audit.json").read_text())

    def make(key):
        if refresh_background and key in reg:
            from shutil import copyfile

            copyfile(
                ROOT / "cache" / "continuous" / (key + "-small.webp"),
                OUT / (key + "-small.webp"),
            )
            return key, previous[key]
        row = CAT[key]
        src = PUBLIC / row["src"][1:]
        with Image.open(src) as im:
            size = im.size
        stats = {"original": size}
        if key in reg:
            rec = reg[key]
            im = rectify(row["rect"], rec, size)
            flow = field(row["rect"], rec)
            stats.update(
                ties=len(rec[2]),
                local=bool(rec[5]),
                meanResidual=round(float(rec[-2].mean()), 3),
                neighborEstimate=round(float(rec[-1].mean()), 3),
                maxShift=round(float(np.linalg.norm(flow, axis=2).max()), 3),
            )
        else:
            im = cv2.imread(str(src))
        im, before, after = paper(im, key in reg)
        if key == "eddy-1828":
            im = soften_boundary(im, row["rect"])
        stats.update(paper=before, balanced=after, display=im.shape[1::-1])
        assert cv2.imwrite(
            str(OUT / (key + ".webp")), im, [cv2.IMWRITE_WEBP_QUALITY, 87]
        )
        if "preview" in row:
            tw, th = row["preview"][-2:]
            if key in reg:
                tw, th = round(tw * 1.5), round(th * 1.5)
            small = cv2.resize(im, (tw, th), interpolation=cv2.INTER_AREA)
            assert cv2.imwrite(
                str(OUT / (key + "-small.webp")), small, [cv2.IMWRITE_WEBP_QUALITY, 86]
            )
        return key, stats

    with ThreadPoolExecutor(4) as pool:
        audit = {}
        for key, stats in pool.map(
            make, [k for k, v in CAT.items() if not v.get("group")]
        ):
            audit[key] = stats
            if len(audit) % 20 == 0:
                print(len(audit), flush=True)
    (ROOT / "data/continuous-audit.json").write_text(json.dumps(audit, indent=1))
    catalog = {}
    for key, stats in audit.items():
        w, h = stats["display"]
        row = CAT[key]
        item = {"src": "/continuous/" + key + ".webp", "pixels": w * h}
        if "preview" in row:
            with Image.open(OUT / (key + "-small.webp")) as img:
                item["preview"] = [
                    "/continuous/" + key + "-small.webp",
                    0,
                    0,
                    *img.size,
                ]
        catalog[key] = item
    pack(catalog)
    overview_pages()
    from ratzer_join import build as join_ratzer

    join_ratzer()
    from scan_tiles import build as build_tiles

    build_tiles()


if __name__ == "__main__":
    build()
