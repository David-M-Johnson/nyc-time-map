"""Bake wide views of the joined engravings from the registered full prints.

The source lists and hit testing still use each edition's original cutlines.
Adjacent years share identical image tiles. The two pixel gutter supplies
real samples to the browser when the atlas is rotated or zoomed.
"""
from collections import defaultdict
from functools import lru_cache
from hashlib import sha256
import json
from math import floor
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "public"
OUT = PUBLIC / "continuous" / "tiles"
SIZE = 768
GUTTER = 2
SAMPLES = 2
SIDE = SIZE + 2 * GUTTER
N = SIDE * SAMPLES


def read(path):
    return json.loads((PUBLIC / path).read_bytes())


@lru_cache(256)
def image(path, step):
    im = cv2.imread(str(PUBLIC / path.lstrip("/")))
    if im is None:
        raise FileNotFoundError(path)
    if step > 1:
        im = cv2.resize(im, (round(im.shape[1]/step), round(im.shape[0]/step)),
                        interpolation=cv2.INTER_AREA)
    return im


def sample(out, mask, rect, sheet, x, y, spacing):
    # Resample the registered image onto a common pixel-centre grid, without
    # carrying blank paper or ink from outside its ownership polygon.
    u, v, w, h = rect
    step = max(1, int(spacing * (sheet["pixels"] / (w*h)) ** 0.5))
    src = image(sheet["src"], step)
    dx, dy = src.shape[1] / w, src.shape[0] / h
    i, j, a, b = cv2.boundingRect(mask)
    matrix = np.array([
        [spacing*dx, 0, (x+(i+0.5)*spacing-u)*dx-0.5],
        [0, spacing*dy, (y+(j+0.5)*spacing-v)*dy-0.5],
    ])
    region = cv2.warpAffine(src, matrix, (a,b),
                            flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                            borderMode=cv2.BORDER_REPLICATE)
    cv2.copyTo(region, mask[j:j+b,i:i+a], out[j:j+b,i:i+a])


def write_tile(bgr, owners):
    # Area filtering uses premultiplied colors. Unpremultiply only at the
    # exterior edge where an actual survey ends on transparent pixels.
    rgb = cv2.resize(bgr, (SIDE, SIDE), interpolation=cv2.INTER_AREA)
    if np.all(owners):
        output = rgb
    else:
        mask = cv2.compare(owners, 0, cv2.CMP_NE)
        alpha = cv2.resize(mask, (SIDE,SIDE), interpolation=cv2.INTER_AREA)
        edge = (alpha>0) & (alpha<255)
        rgb[edge] = np.minimum(255, rgb[edge].astype(float) * 255 / alpha[edge,None])
        output = np.dstack([rgb,alpha])
    ok, blob = cv2.imencode(".webp", output, [cv2.IMWRITE_WEBP_QUALITY, 92])
    if not ok:
        raise ValueError("Could not encode registered tile")
    key = sha256(blob).hexdigest()[:20]
    path = OUT / (key + ".webp")
    if not path.exists():
        path.write_bytes(blob)
    return key


def build():
    cv2.setNumThreads(1)
    OUT.mkdir(exist_ok=True, parents=True)
    catalog = read("mosaic/index.json")
    sheets = read("continuous/index.json")
    years = [y for y in catalog["years"] if 1829 <= y < 1898]
    editions = {y: read(f"mosaic/{y}.json") for y in years}
    layouts = {y: {"size": SIZE, "gutter": GUTTER, "levels": {}} for y in years}
    ids = {key: i for i, key in enumerate(sorted(sheets), 1)}
    used = set()
    for d in (16, 8, 4, 2):
        image.cache_clear()
        unit = d * SIZE
        spacing = d / SAMPLES
        # Walk one location across all editions before moving east. Most
        # cutline changes outside this tile leave precisely the same owners.
        jobs = defaultdict(lambda: defaultdict(list))
        for year, cuts in editions.items():
            layouts[year]["levels"][d] = {}
            for key, (l,t,r,b), _, rings in reversed(cuts):
                tag = hash(repr(rings))
                for j in range(floor((t-GUTTER*d)/unit),floor((b+GUTTER*d)/unit)+1):
                    for i in range(floor((l-GUTTER*d)/unit),floor((r+GUTTER*d)/unit)+1):
                        jobs[i,j][year].append((key,rings,tag))
        for (i,j), variants in sorted(jobs.items()):
            seen, signatures = {}, {}
            x, y = i*unit - GUTTER*d, j*unit - GUTTER*d
            for year, cuts in variants.items():
                signature = tuple((key, tag) for key, _, tag in cuts)
                if signature not in signatures:
                    owners = np.zeros((N,N), np.uint16)
                    for key, rings, _ in cuts:
                        polygons = [np.rint(((np.array(r).reshape(-1,2) - [x,y])/spacing - 0.5)*16)
                                    .astype(np.int32) for r in rings]
                        cv2.fillPoly(owners, polygons, ids[key], shift=4)
                    if not np.any(owners):
                        signatures[signature] = None
                    else:
                        digest = sha256(owners).digest()
                        if digest not in seen:
                            out = np.zeros((N,N,3),np.uint8)
                            for key in dict.fromkeys(k for k, _, _ in cuts):
                                mask = cv2.compare(owners, ids[key], cv2.CMP_EQ)
                                if cv2.countNonZero(mask):
                                    sample(out, mask, catalog["sources"][key]["rect"],
                                           sheets[key], x, y, spacing)
                            seen[digest] = write_tile(out, owners)
                        signatures[signature] = seen[digest]
                hashed = signatures[signature]
                if hashed:
                    layouts[year]["levels"][d][f"{i}_{j}"] = hashed
                    used.add(hashed)
        print("Sampling interval", d, "unique tiles", len(used), flush=True)
    for year, layout in layouts.items():
        (OUT / f"{year}.json").write_text(json.dumps(layout, separators=(",",":")))
    print(len(years), "editions", len(used), "shared tiles")


if __name__ == "__main__":
    build()
