"""Natural context kept separate from observed streets and settlement.

Extract Viele's green historic marsh tint only. Neither the 1865 street
grid nor the colour of the made land is carried into the colonial view.
"""

import cv2, numpy as np, shapely as shp
from ratzer_streets import BOWERY
from country import WEST, EAST, POND, DRAIN, Adjust, poly, inventory, sheet, url
from basemap import rings

ratzer = Adjust(1767)


def island(y, coast, manhattan):
    # Replace both jaws of the survey with the natural arm of Ratzer's
    # shoreline, cutting along an upstream cross section beyond the plate.
    west, east = coast[0], coast[-1]
    w = np.array(ratzer.path(WEST)).reshape(-1, 2)
    e = np.array(ratzer.path(EAST)).reshape(-1, 2)
    limit = -3340
    north = manhattan.intersection(shp.box(-3000, -18000, 15000, limit))
    section = manhattan.intersection(shp.LineString([(-500, limit), (5000, limit)]))
    l, _, r, _ = section.bounds
    left = w[w[:, 1] < west[1] - 80]
    if y < 1767:
        left = np.vstack([left, [[west[0] - 12, west[1] - 38]]])
    if y == 1803:
        from planning import plate

        prior = np.array(plate(1797)["coast"][0]).reshape(-1, 2)
        tail = prior[prior[:, 0] > east[0] + 60]
        right = np.concatenate((tail, e[e[:, 1] < tail[-1, 1] - 80]))
    elif 1826 <= y <= 1844:
        from planning import plate

        prior = np.array(plate(1817)["coast"][0]).reshape(-1, 2)
        start = prior[(prior[:, 1] < west[1] - 100) & (prior[:, 0] < 1000)]
        left = np.concatenate((w[w[:, 1] < start[0, 1] - 55], start))
        tail = prior[prior[:, 0] > east[0] + 20]
        right = np.concatenate((tail, e[e[:, 1] < tail[-1, 1] - 80]))
    elif y in (1660, 1695, 1755):
        # Beyond the local plate the east shore fronts the shipyards.
        right = np.array(
            [
                [1500, 595],
                [1720, 525],
                [1860, 492],
                [2010, 462],
                [2180, 540],
                [2320, 518],
                [2440, 542],
            ]
        )
        right = right[right[:, 0] > east[0] + 95]
        right = np.concatenate((right, e))
    else:
        right = e[e[:, 1] < east[1] - 58]
    sweep = shp.Polygon([(l, limit), *left, *coast, *right, (r, limit)]).buffer(0)
    return rings(shp.union_all([north, sweep]).buffer(0), 1.2)


def marshes(manhattan):
    F = inventory()
    f = F[16216]
    im, x, y = sheet(f)
    # Use green dominance on the source raster to exclude blue fills,
    # black plate lettering and the rectangular red-brown landfill hatch.
    from scipy.interpolate import RBFInterpolator

    projection = RBFInterpolator(x, y, kernel="thin_plate_spline", smoothing=14000)
    b, g, r = cv2.split(cv2.GaussianBlur(im, (11, 11), 2.3).astype("i"))
    green = (g > r - 3) & (g > b + 6) & (g > 65) & (g < 194)
    mask = np.uint8(green) * 255
    mask = cv2.morphologyEx(
        mask, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
    )
    mask = cv2.morphologyEx(
        mask, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    )
    paths, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    wet = []
    for c in paths:
        if cv2.contourArea(c) < 180:
            continue
        xy = cv2.approxPolyDP(c, 1.5, True)[:, 0, :]
        if len(xy) < 3:
            continue
        a = shp.Polygon(projection(xy)).buffer(0)
        if a.area < 320 or a.bounds[1] < -9000:
            continue
        wet.append(a)
    # Discard marginal water tints and the offshore islands on the original.
    wet = shp.union_all(wet).intersection(manhattan.buffer(-45))
    wet = wet.intersection(shp.box(300, -9000, 7500, 555)).simplify(3)
    # Water outlines around later piers also carry blue-green ink. Omit
    # narrow strips along the east and west margins of the mainland.
    wet = shp.union_all(
        [
            p
            for p in shp.get_parts(wet)
            if p.area > 780
            and p.area > p.length * 3
            and p.distance(manhattan.boundary) > 65
        ]
    )
    edge = shp.LineString(np.reshape(ratzer.path(EAST), (-1, 2)))
    wet = shp.union_all(
        [p for p in shp.get_parts(wet) if p.distance(edge) > 26 or p.area > 20000]
    )
    # A thin comb along the margin of the Viele sheet is pier ink.
    # Remove it without rounding broad swamp basins into rectangular quays.
    wet = wet.buffer(-14, quad_segs=3).buffer(14, quad_segs=3).simplify(1.5)
    creek = [ratzer.path(p) for p in DRAIN]
    pond = ratzer.forward(poly(POND))
    # The inland portion follows the Bowery on Ratzer. The earlier route is
    # independently attested as a path. Do not import his cross streets.
    path = [ratzer.path(BOWERY)]
    return dict(
        wet=rings(wet, 2.4),
        creek=creek,
        pond=rings(pond, 0.7),
        path=path,
        source=url(f),
        controlCount=len(y),
    )
