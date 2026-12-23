"""Seek earlier support for candidate centerlines before the regional atlas begins.

USGS scans are tested at their native resolution. A second dated observation is
required. The three smaller-scale local prints only constrain the search to
identified corridors and parts of the grid, never to a whole county.
"""

import json, re
import cv2
import numpy as np
import rasterio
from rasterio.warp import transform
import shapely as shp
from acquire_city import ROOT, CACHE, sheetfile
from regional import X0, Y0

SURVEYS = json.loads((ROOT / "data/early-surveys.json").read_text())
LOCAL = [
    (1860, "New York City and environs", "ct000245", "98687126", 3000),
    (1865, "Map of the town of Morrisania", "la002330", "2004625898", 4800),
    (1868, "Map of Kings County", "la000508", "", 3000),
]


def support(sheet, lon, lat, eligible):
    west, south, east, north = sheet["bounds"]
    at = np.flatnonzero(
        eligible
        & (lon[:, 8] >= west)
        & (lon[:, 8] < east)
        & (lat[:, 8] >= south)
        & (lat[:, 8] < north)
    )
    scores = np.zeros(len(lon), np.float32)
    if not len(at):
        return scores
    with rasterio.open(sheetfile(sheet["key"])) as source:
        gray = source.read(2).astype(np.int16)
        coords = transform("EPSG:4326", source.crs, lon[at].ravel(), lat[at].ravel())
        px, py = ~source.transform * (np.asarray(coords[0]), np.asarray(coords[1]))
        px = px.reshape(-1, 17) - 0.5
        py = py.reshape(-1, 17) - 0.5
    # Look for the narrow light gap between two dark sides of a road, or
    # continuous single-line ink. Normal offset accounts for registration error.
    for j in range(0, len(at), 1600):
        sl = slice(j, j + 1600)
        x, y = px[sl], py[sl]
        dx, dy = np.gradient(x, axis=1), np.gradient(y, axis=1)
        offset = np.arange(-10, 11) / np.maximum(0.01, np.hypot(dx, dy))[:, :, None]
        u = np.rint(x[:, :, None] - dy[:, :, None] * offset).astype(int)
        v = np.rint(y[:, :, None] + dx[:, :, None] * offset).astype(int)
        samples = gray[v.clip(0, gray.shape[0] - 1), u.clip(0, gray.shape[1] - 1)]
        center = samples[:, :, 5:16]
        best = np.zeros(len(x))
        for r in (1, 2, 3, 4):
            l = samples[:, :, 5 - r : 16 - r]
            h = samples[:, :, 5 + r : 16 + r]
            # Test each polarity separately. Type and perpendicular crossings
            # rarely maintain a consistent parallel edge along the route.
            for contrast in (center - np.maximum(l, h), np.minimum(l, h) - center):
                best = np.maximum(best, (contrast > 28).mean(axis=1).max(axis=1))
        scores[at[sl]] = best
    return scores


# On the Lindenkohl/Witzel 1860 sheet the 74° W meridian runs through x=580
# and 40°40′ through y=665 (1810px working height, crop origin 195,190).
# These are search windows around visible grids, not polygons of occupancy.
def environs(x, y):
    return -74 + (x - 580) / 1907, 40 + 40 / 60 + (665 - y) / 2540


def refine(years, items, ids, x, y, d, high, nypl):
    lon = (x * 2 + X0 - 700) / 57392 - 74.01
    lat = 40.707 - (y * 2 + Y0 - 770) / 75520.8
    names = np.asarray([item[1] for item in items])[ids]
    county = np.asarray([item[4] for item in items])[ids]
    special = np.asarray(
        [
            bool(
                re.search(
                    r"Brg|Bridge|Tunl|Tunnel|Viaduct|Approach|Ramp|Hwy|Expressway|Pkwy|Service Rd|^I-|FDR|F D R|7th Ave S|Harlem River Dr|Flatbush Ave Ext|Grand Concourse|Henry Hudson|West Side|^6th Ave$|Ave of the Americas|^State Rte|^US Rte",
                    r[1],
                )
            )
            for r in items
        ]
    )[ids]
    eligible = ~high & ~special & ~nypl & (d > 34) & (names != "")
    evidence = {row["key"]: support(row, lon, lat, eligible) for row in SURVEYS}
    earliest = years.copy()
    # The 1897 editions can be impressions of the 1898 survey. Do not use
    # that pair alone to introduce a new route missing in the 1898 match.
    for row in SURVEYS:
        key = row["key"]
        date = int(row["title"][-4:])
        score = evidence[key]
        other = {249: 251, 250: 251, 266: 269}.get(key)
        matched = (score >= 0.52) & (years == 1898)
        if other:
            matched |= (score >= 0.65) & (evidence[other] >= 0.65) & (years == 1947)
        earliest[matched] = np.minimum(earliest[matched], date)
    # The 1860 regional map shows principal settlement grids and radial
    # roads. Require independent alignment in a later survey for each section.
    u, v = lon[:, 8], lat[:, 8]

    def within(points):
        return shp.contains_xy(shp.Polygon(points), u, v)

    def on_map(points):
        return within([environs(a, b) for a, b in points])

    established = on_map(
        [
            (581, 586),
            (615, 574),
            (706, 599),
            (738, 639),
            (686, 656),
            (630, 691),
            (584, 689),
            (591, 656),
            (556, 642),
        ]
    )
    established |= on_map(
        [(650, 551), (666, 494), (701, 485), (732, 538), (714, 569), (649, 573)]
    )
    established |= on_map([(893, 426), (919, 417), (930, 437), (904, 451)])
    established |= on_map([(960, 580), (988, 565), (1013, 570), (990, 586)])
    established |= on_map([(702, 398), (715, 373), (740, 377), (725, 404)])
    # Long roads through small settlements can be matched by corridor. The
    # names are modern search keys; names and widths may differ on the print.
    for fips, roads in {
        "085": [
            "Amboy Rd",
            "Richmond Rd",
            "Richmond Ter",
            "Bay St",
            "Clove Rd",
            "Victory Blvd",
            "Arthur Kill Rd",
            "Richmond Ave",
            "New Dorp Ln",
            "Broad St",
            "Van Duzer St",
            "Bloomingdale Rd",
            "Huguenot Ave",
        ],
        "081": [
            "Jamaica Ave",
            "Main St",
            "Northern Blvd",
            "Flushing Ave",
            "Woodhaven Blvd",
            "Metropolitan Ave",
            "Union Tpke",
            "Fresh Pond Rd",
            "Myrtle Ave",
            "Springfield Blvd",
        ],
        "047": [
            "Flatbush Ave",
            "Atlantic Ave",
            "Fulton St",
            "Jamaica Ave",
            "Flatlands Ave",
            "Kings Hwy",
            "Bushwick Ave",
            "Church Ave",
            "Broadway",
            "Flushing Ave",
            "Myrtle Ave",
            "Bedford Ave",
            "New Utrecht Ave",
        ],
        "005": [
            "Boston Rd",
            "Broadway",
            "White Plains Rd",
            "Westchester Ave",
            "3rd Ave",
            "E Fordham Rd",
        ],
        "061": [
            "Broadway",
            "3rd Ave",
            "2nd Ave",
            "1st Ave",
            "8th Ave",
            "10th Ave",
            "11th Ave",
            "5th Ave",
            "Lexington Ave",
        ],
    }.items():
        established |= (county == fips) & np.isin(names, roads)
    # Reject unsupported stretches of those corridors. The coarse print can
    # support the presence of a road or grid here, not a particular curb.
    original = cv2.imread(str(CACHE / "ct000245-3000.jpg"), cv2.IMREAD_GRAYSCALE)
    if original is None:
        raise FileNotFoundError("Run planning_sources.py before dating streets")
    x1860 = np.rint((195 + 580 + (lon + 74) * 1907) * original.shape[0] / 1810).astype(
        int
    )
    y1860 = np.rint(
        (190 + 665 - (lat - 40 - 40 / 60) * 2540) * original.shape[0] / 1810
    ).astype(int)
    ink = cv2.erode(original, np.ones((7, 7), np.uint8))
    established &= (
        ink[y1860.clip(0, len(ink) - 1), x1860.clip(0, ink.shape[1] - 1)] < 96
    ).mean(axis=1) > 0.65
    # Beers' Morrisania town plan, bounded by the Harlem River, Mill Brook
    # and the old village of Morrisania. Avoid Southern Blvd and the later
    # route of the Concourse. Match only within the mapped street grids.
    morrisania = (
        (county == "005")
        & within(
            [
                (-73.930, 40.814),
                (-73.917, 40.831),
                (-73.907, 40.841),
                (-73.897, 40.840),
                (-73.906, 40.824),
                (-73.914, 40.811),
                (-73.918, 40.807),
            ]
        )
        & (names != "Southern Blvd")
    )
    # Dripps shows the grid around Prospect Park, north to Greenpoint and
    # east through Bedford and Bushwick. Exclude unplatted Flatbush farmland.
    kings = (
        (county == "047")
        & within(
            [
                (-74.018, 40.644),
                (-73.993, 40.644),
                (-73.977, 40.660),
                (-73.963, 40.673),
                (-73.94, 40.666),
                (-73.902, 40.687),
                (-73.901, 40.699),
                (-73.934, 40.715),
                (-73.944, 40.739),
                (-73.963, 40.738),
                (-73.98, 40.706),
                (-74.015, 40.693),
            ]
        )
        & ~np.isin(
            names, ["Eastern Pkwy", "Ocean Pkwy", "Prospect Park W", "Prospect Park SW"]
        )
    )
    # Bare plan lines in these prints are insufficient evidence of an open
    # street. Limit grid matches to streets also found in pre-1898 USGS ink.
    verified = eligible & (earliest < 1898)
    earliest[verified & kings] = 1868
    earliest[verified & morrisania] = 1865
    earliest[
        established & (verified | (eligible & (county == "085") & (years == 1898)))
    ] = 1860
    print(
        "Earlier street evidence (km)",
        {
            int(y): round(float(d[earliest == y].sum()) / 680)
            for y in np.unique(earliest)
            if y <= 1898
        },
        flush=True,
    )
    return earliest
