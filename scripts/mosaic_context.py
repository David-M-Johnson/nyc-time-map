"""Additional geographic context for the scan viewer and Atlas.

These prints support area-scale comparison. They do not introduce a single
street or roof observation. Warper's control canvas often predates cropping
or rotation in Digital Collections. Store the frame offsets separately from
the control fit, so a small fit residual cannot hide a large frame shift.
"""

import cv2
import numpy as np
import shapely as shp
from atlas_scans import url
from mosaic_images import registered_scan, butler_west

# Reviewed offsets and usable print cutlines, measured at 760 px longest
# side. The tie grids above the Battery, the Harlem River bends, Staten
# Island coasts and plate margins constrain translation only. Never warp
# historical shores or street geometry to match the present coastline.
FRAMES = {
    14721: (
        "Proposed grid",
        -28,
        10,
        [(20, 42), (723, 35), (719, 113), (453, 152), (351, 230), (20, 240)],
    ),
    12809: (
        "Burr",
        31,
        46,
        [(18, 18), (742, 18), (742, 124), (557, 134), (536, 291), (17, 291)],
    ),
    27592: (
        "Kings & Queens · West",
        124,
        54,
        [
            (307, 56),
            (753, 56),
            (753, 611),
            (65, 611),
            (65, 550),
            (220, 430),
            (263, 277),
        ],
    ),
    27588: (
        "Kings & Queens · East",
        0,
        0,
        [(10, 53), (722, 53), (716, 621), (10, 621)],
    ),
    16147: (
        "New York City",
        39,
        73,
        [
            (3, 116),
            (712, 107),
            (712, 226),
            (609, 287),
            (429, 375),
            (163, 370),
            (11, 398),
        ],
    ),
    16216: (
        "Viele",
        13,
        25,
        [
            (10, 118),
            (234, 26),
            (412, 35),
            (676, 12),
            (739, 12),
            (736, 73),
            (569, 97),
            (494, 170),
            (204, 170),
            (113, 219),
            (13, 150),
        ],
    ),
    27053: (
        "Brooklyn",
        192,
        84,
        [
            (22, 497),
            (40, 422),
            (37, 52),
            (357, 34),
            (492, 191),
            (723, 285),
            (715, 502),
            (348, 522),
        ],
    ),
    17075: (
        "Colton · West",
        33,
        72,
        [(185, 89), (587, 89), (587, 657), (267, 717), (183, 716)],
    ),
    17076: (
        "Colton · East",
        131,
        81,
        [(24, 108), (192, 107), (284, 300), (229, 416), (21, 590)],
    ),
    8331: (
        "Morrisania",
        26,
        40,
        [(234, 17), (707, 16), (701, 317), (492, 378), (383, 426), (261, 291)],
    ),
}


def match_pair(west, east):
    # Anchor the west half using the Newtown Creek mouth and Fort Greene.
    # The second scan of the same lithograph overlaps it by almost half.
    sift = cv2.SIFT_create(nfeatures=12000)
    a, b = [
        sift.detectAndCompute(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY), None)
        for im in (west, east)
    ]
    pairs = cv2.BFMatcher().knnMatch(a[1], b[1], k=2)
    good = [m for m, n in pairs if m.distance < n.distance * 0.75]
    x = np.array([a[0][m.queryIdx].pt for m in good])
    y = np.array([b[0][m.trainIdx].pt for m in good])
    transform, ok = cv2.estimateAffinePartial2D(y, x, ransacReprojThreshold=4)
    assert ok.sum() >= 500
    return transform, int(ok.sum())


def butler(features, warp):
    # Butler's four sections abut at folds. They have no common image area
    # for feature matching. Use a single plane through the intersection of
    # the printed folds, measured with the scans normalized to 760 px width.
    # The map border and connecting roads fix the small lower-row scale
    # adjustment. The common affine places the island using 54 shoreline
    # samples across Arthur Kill, Kill Van Kull and the bays. Historical
    # coastline change limits comparison to district scale.
    frame = np.array([[12.041, 4.749, -11061.556], [-4.983, 11.528, 4739.413]])
    panels = {
        5082500: (
            "NW",
            744,
            524,
            1,
            [
                (744, 111),
                (676, 153),
                (583, 287),
                (582, 344),
                (550, 394),
                (471, 524),
                (744, 524),
            ],
        ),
        17066: (
            "NE",
            41,
            526,
            1,
            [
                (41, 113),
                (143, 87),
                (284, 180),
                (361, 220),
                (552, 236),
                (609, 323),
                (41 + (549 - 30) * 0.98, 526),
                (41, 526),
            ],
        ),
        5082499: (
            "SW",
            696,
            18,
            0.98,
            [
                (696, 18),
                (696, 296),
                (602, 311),
                (409, 346),
                (320, 349),
                (119, 342),
                (136, 258),
                (216, 196),
                (232, 92),
                (280, 18),
                (696 - (744 - 471) / 0.98, 18),
            ],
        ),
        17065: (
            "SE",
            30,
            20,
            0.98,
            [
                (30, 20),
                (549, 20),
                (542, 91),
                (305, 211),
                (122, 342),
                (55, 336),
                (30, 298),
            ],
        ),
    }
    for k, (side, x, y, sx, cut) in panels.items():
        if k in features:
            image, _, _ = registered_scan(features[k])
            link = url(features[k])
        else:
            path, link = butler_west(k)
            image = cv2.imread(str(path))
        unit = 760 / image.shape[1]
        map_to_panel = np.array(
            [[sx * unit, 0, 41 - x * sx], [0, unit, 526 - y], [0, 0, 1]]
        )
        matrix = frame @ map_to_panel
        region = shp.Polygon(np.asarray(cut) / unit @ matrix[:, :2].T + matrix[:, 2])
        key = f"context-{k}"
        rect, area = warp(key, image, matrix, region, 3000, refresh=True)
        yield (
            dict(
                id=key,
                name="Butler · " + side,
                kind="district",
                year=1853,
                until=1866,
                url=link,
                title="James Butler, Map of Staten Island or Richmond County, New York. NYPL, "
                + side
                + " section.",
                rect=rect,
            ),
            area,
        )


def context(features, warp):
    yield from butler(features, warp)
    west = None
    for k, (name, dx, dy, neat) in FRAMES.items():
        f = features[k]
        image, src, target = registered_scan(f)
        scale = 760 / max(image.shape[:2])
        row = dict(
            id=f"context-{k}",
            year=f["properties"]["validSince"],
            name=name,
            kind="district",
            url=url(f),
            title=f["properties"]["name"].strip(),
        )
        if k == 27588:
            matcher, n = match_pair(west, image)
            matrix = west_matrix @ np.vstack([matcher, [0, 0, 1]])
            row.update(matches=n, matchedTo="context-27592")
        else:
            base, ok = cv2.estimateAffine2D(
                src * scale, target, ransacReprojThreshold=100
            )
            assert ok.sum() >= 5 and ok.mean() >= 0.65, k
            frame = np.array([[scale, 0, dx], [0, scale, dy], [0, 0, 1]], float)
            # Burr's digitization is landscape. The control canvas is portrait.
            if k == 12809:
                frame[:2] = [[0, -scale, 312 + dx], [scale, 0, dy]]
            matrix = base @ frame
            if k == 27592:
                west, west_matrix = image, matrix
        limits = shp.Polygon(np.array(neat) / scale @ matrix[:, :2].T + matrix[:, 2])
        row["rect"], area = warp(row["id"], image, matrix, limits, 3760)
        yield row, area
