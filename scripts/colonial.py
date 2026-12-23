"""Register the second Ratzer panel and Barber's regional engraving.

Digitising coordinates match half-resolution NYPL 15264 (offset 300,550)
and the 2560px NYPL 13077 print (offset 700,570). No present street
geometry is projected back. Barber supports settlement-scale readings only.
"""

import json
import cv2
import numpy as np
import shapely as shp
from scipy.interpolate import RBFInterpolator
from atlas_scans import HERE, inventory, sheet, url, get
from regional import coords

ROOT = HERE.parents[1]
PUBLIC = ROOT / "public"
# Matched places, ferry sites, channel bends and headlands. These are broad
# control points on a small-scale war map, not exact modern intersections.
TIES = [
    (377, 368, -74.015, 40.704),
    (374, 392, -74.018, 40.690),
    (396, 415, -74.018, 40.676),
    (428, 390, -73.99, 40.696),
    (456, 373, -73.966, 40.711),
    (479, 326, -73.962, 40.737),
    (515, 294, -73.88, 40.737),
    (598, 298, -73.831, 40.761),
    (756, 403, -73.8, 40.703),
    (667, 244, -73.794, 40.795),
    (468, 208, -73.935, 40.798),
    (498, 177, -73.932, 40.807),
    (492, 91, -73.911, 40.873),
    (540, 50, -73.895, 40.887),
    (674, 226, -73.805, 40.805),
    (612, 164, -73.843, 40.84),
    (534, 388, -73.95, 40.681),
    (486, 502, -73.958, 40.651),
    (537, 499, -73.93, 40.625),
    (387, 580, -74.005, 40.622),
    (442, 606, -73.973, 40.595),
    (326, 502, -74.04, 40.639),
    (324, 578, -74.035, 40.61),
    (400, 662, -74.01, 40.574),
    (244, 506, -74.077, 40.644),
    (293, 603, -74.054, 40.602),
    (176, 647, -74.137, 40.571),
    (100, 550, -74.164, 40.632),
    (73, 512, -74.177, 40.643),
    (20, 697, -74.226, 40.555),
    (560, 612, -73.891, 40.568),
    (635, 486, -73.866, 40.653),
]


def register():
    f = inventory()
    for key in [15264, 13077]:
        get(f[key])
    im, p, t = sheet(f[15264])
    assert im.shape[:2] == (3204, 2368)
    affine = np.linalg.lstsq(np.c_[p, np.ones(len(p))], t, rcond=None)[0]
    err = np.linalg.norm(np.c_[p, np.ones(len(p))] @ affine - t, axis=1)
    assert np.median(err) < 12

    # Remove the blank binding. Continue the meridians across the cut.
    def rat(xy):
        a = np.asarray(xy, float).reshape(-1, 2) + [300, 550]
        a[a[:, 1] > 800, 1] -= 28
        return np.c_[a * 2, np.ones(len(a))] @ affine

    def inverse(xy):
        a = (xy - affine[2]) @ np.linalg.inv(affine[:2])
        a[a[:, 1] >= 1576, 1] += 56
        return a

    # Stop inside the engraved rule, scale bar and cartouche.
    shape = shp.Polygon(
        rat(
            [
                (734, -487),
                (839, -487),
                (839, 697),
                (320, 697),
                (320, 754),
                (-15, 754),
                (-15, 480),
                (-15, 222),
                (265, 222),
                (477, 75),
                (605, -201),
            ]
        )
    )
    yield f[15264], 1767, "Ratzer · East River", im, shape, inverse, rat, err
    im, _, _ = sheet(f[13077])
    assert im.shape[:2] == (2560, 2134)
    x, y, lon, lat = np.array(TIES).T
    src = np.c_[x + 700, y + 570]
    dst = np.column_stack(coords(lon, lat))

    def fit(a, b):
        return RBFInterpolator(a, b, smoothing=0.003 * np.ptp(a, axis=0).max() ** 2)

    loo = []
    for i in range(len(src)):
        m = np.arange(len(src)) != i
        loo.append(np.linalg.norm(fit(src[m], dst[m])(src[i : i + 1])[0] - dst[i]))
    print("Barber held-out metres", np.percentile(loo, [50, 90, 100]) / 0.68)
    assert np.median(loo) < 900
    forward = fit(src, dst)

    def barber(xy):
        return forward(np.asarray(xy).reshape(-1, 2) + [700, 570])

    yield (
        f[13077],
        1776,
        "Barber · New York region",
        im,
        shp.box(-13600, -15140, 18480, 18110),
        fit(dst, src),
        barber,
        np.array(loo),
    )


def build():
    rows = []
    traces = []
    for f, year, name, im, g, inv, forward, errors in register():
        p = f["properties"]
        key = "context-" + str(p["id"])
        x, y, r, b = map(int, np.r_[np.floor(g.bounds[:2]), np.ceil(g.bounds[2:])])
        step = 2 if year == 1767 else 17
        w, h = (r - x + step - 1) // step, (b - y + step - 1) // step
        xx, yy = np.meshgrid(
            x + (np.arange(w) + 0.5) * step, y + (np.arange(h) + 0.5) * step
        )
        field = (
            np.vstack(
                [
                    inv(chunk)
                    for chunk in np.array_split(np.c_[xx.ravel(), yy.ravel()], 100)
                ]
            )
            .reshape(h, w, 2)
            .astype("f")
        )
        if year == 1776:
            u, v = field.transpose(2, 0, 1)
            print("Barber sample range", u.min(), u.max(), v.min(), v.max())
            assert u.min() > 400 and v.min() > 255 and u.max() < 1770 and v.max() < 1580
            assert (
                np.gradient(u, axis=1) * np.gradient(v, axis=0)
                - np.gradient(u, axis=0) * np.gradient(v, axis=1)
            ).min() > 0
        out = cv2.remap(im, field, None, cv2.INTER_CUBIC)
        assert cv2.imwrite(
            str(PUBLIC / "originals/mosaic" / f"{key}.webp"),
            out,
            [cv2.IMWRITE_WEBP_QUALITY, 93],
        )
        rows.append(
            [
                dict(
                    id=key,
                    kind="district" if year == 1767 else "regional",
                    year=year,
                    name=name,
                    title=p["name"],
                    url=url(f),
                    rect=[x, y, w * step, h * step],
                    controls=len(errors),
                    precision="approximate district"
                    if year == 1767
                    else "regional only",
                ),
                g.wkt,
            ]
        )
        places, lines = observations(year)

        def points(line):
            return forward(line).round(1).flatten().tolist()

        traces.append(
            dict(
                source=name,
                keys=[key],
                year=year,
                frame=[0, 0, 1],
                places=[[n, *points([a, b])] for n, a, b in places],
                lines=[points(line) for line in lines],
            )
        )
    (ROOT / "data/colonial-traces.json").write_text(json.dumps(traces, indent=1))
    (HERE / "colonial.json").write_text(json.dumps(rows))


def observations(year):
    if year == 1767:
        return [("Brooklyn", 441, 408), ("Red Hook", 85, 574)], [
            [
                325,
                269,
                306,
                301,
                290,
                337,
                282,
                358,
                291,
                361,
                300,
                360,
                323,
                373,
                385,
                392,
                408,
                403,
                417,
                414,
                451,
                430,
                480,
                455,
                491,
                483,
                528,
                538,
                560,
                591,
                593,
                618,
                599,
                638,
                603,
                668,
                607,
                686,
                617,
                698,
            ],
            [286, 361, 270, 403, 259, 443, 245, 461, 220, 465],
            [385, 392, 378, 354, 373, 314, 374, 270],
            [528, 538, 560, 539, 596, 552, 653, 566, 711, 602, 747, 604, 790, 597],
            [397, 399, 350, 439, 318, 422, 278, 393],
            [771, 600, 767, 555, 762, 489, 760, 443, 786, 439, 836, 436],
        ]
    return [
        ("Newtown", 520, 287),
        ("Flushing", 610, 299),
        ("Jamaica", 757, 404),
        ("Bushwick", 498, 324),
        ("Bedford", 536, 388),
        ("Flatbush", 486, 502),
        ("Flatlands", 537, 499),
        ("New Utrecht", 387, 580),
        ("Gravesend", 442, 606),
        ("Westchester", 612, 164),
        ("Richmond", 176, 647),
    ], []


if __name__ == "__main__":
    build()
