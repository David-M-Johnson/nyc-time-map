"""Cross-check centerlines using rectified property atlas images.

Search for an uninterrupted road wash or a clear corridor with parallel
frontages. Never date a road from nearby color alone or fill an entire grid.
"""

from collections import Counter
import re, json
import numpy as np
import cv2
from ink import available, STORE, inventory, HERE
from acquire_city import ROOT
from regional import X0, Y0


def match(years, items, ids, x, y, d, high, traced):
    x = x * 2 + X0
    y = y * 2 + Y0
    # Avoid bridge approaches, later highway cuts and named post-atlas routes.
    skip = np.array(
        [
            not name
            or kind != "S1400"
            or bool(
                re.search(
                    r"Brg|Bridge|Tunl|Tunnel|Viaduct|Approach|Ramp|Hwy|Exp[yw]|Expressway|Pkwy|Service Rd|^I-|FDR|F D R|7th Ave S|Harlem River Dr|Flatbush Ave Ext|Grand Concourse|Henry Hudson|West Side|^6th Ave$|Ave of the Americas|^State Rte|^US Rte|Conduit|Queens Blvd|Jackie Robinson|Cross Bronx",
                    name,
                )
            )
            for _, name, _, kind, _ in items
        ]
    )[ids]
    county = np.array([row[4] for row in items])[ids]
    fips = {
        "bronx": "005",
        "brooklyn": "047",
        "queens": "081",
        "richmond": "085",
        "manhattan": "061",
    }
    before = years.copy()
    provenance = {}
    for fam, k, f in available(inventory()):
        yr = f["properties"]["validSince"]
        z = np.load(STORE / f"{k}.npz")
        l, t, r, b = z["bounds"]
        # The detailed street tracings are primary within their survey.
        eligible = (
            ~skip & ~traced & ~high & (d > 18) & (county == fips[fam]) & (years > yr)
        )
        target = np.flatnonzero(
            eligible & (x[:, 8] >= l) & (x[:, 8] <= r) & (y[:, 8] >= t) & (y[:, 8] <= b)
        )
        if len(target) == 0:
            continue
        ink = z["ink"]
        road = z["road"]
        mask = z["mask"]
        A = cv2.invertAffineTransform(z["A"])
        xx, yy = x[target], y[target]
        dx, dy = np.gradient(xx, axis=1), np.gradient(yy, axis=1)
        offset = np.arange(-21, 22, 1.5) / np.maximum(np.hypot(dx, dy), 0.1)[:, :, None]
        u = xx[:, :, None] - dy[:, :, None] * offset
        v = yy[:, :, None] + dx[:, :, None] * offset
        col = (
            np.rint(A[0, 0] * u + A[0, 1] * v + A[0, 2])
            .astype(int)
            .clip(0, ink.shape[1] - 1)
        )
        row = (
            np.rint(A[1, 0] * u + A[1, 1] * v + A[1, 2])
            .astype(int)
            .clip(0, ink.shape[0] - 1)
        )
        gray = cv2.imread(str(HERE / f"{k}.jpg"), cv2.IMREAD_GRAYSCALE)
        # A street crossed by fine lot lines still has two continuous ink
        # edges. Test each side in a narrow band around the expected curbs.
        dark = cv2.erode(gray, np.ones((3, 3), "B"))[row, col].astype("f")
        bright = cv2.dilate(gray, np.ones((5, 5), "B"))[row, col].astype("f")
        edges = bright - dark > 40
        m = mask[row, col] > 0
        roof = ink[row, col] > 0
        ochre = road[row, col] > 0
        keep = np.zeros(len(xx), bool)
        for j in range(11, 18):
            left = roof[:, :, j - 11 : j - 3].mean(2)
            right = roof[:, :, j + 4 : j + 12].mean(2)
            center = roof[:, :, j - 1 : j + 2].mean(2)
            gap = (center < 0.21) & m[:, :, j]
            frontages = (((left > 0.24) | (right > 0.24)) & gap).mean(1)
            paired = ((left > 0.24) & (right > 0.24) & gap).mean(1)
            color = (ochre[:, :, j - 2 : j + 3].any(2) & gap).mean(1)
            curb = edges[:, :, j - 5 : j - 1].any(2) & edges[:, :, j + 2 : j + 6].any(2)
            paired_edge = (curb & gap).mean(1)
            if fam == "brooklyn":
                keep |= (
                    (gap.mean(1) > 0.69)
                    & (frontages > 0.29)
                    & ((paired_edge > 0.46) | (color > 0.40) | (paired > 0.22))
                )
            keep |= (gap.mean(1) > 0.74) & (
                ((color > 0.56) & (frontages > 0.17))
                | ((frontages > 0.64) & (paired > 0.17))
            )
        years[target[keep]] = yr
        provenance[k] = [int(keep.sum()), round(float(d[target[keep]].sum() / 680), 2)]
    print(
        "Additional atlas street matches",
        Counter(years[before != years].tolist()),
        flush=True,
    )
    (ROOT / "cache/vision/streets.json").write_text(json.dumps(provenance))
    return years
