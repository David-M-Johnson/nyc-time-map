"""Earlier city plans. Coordinates in the 1200px-wide LOC working images.

The first polygon traces the shaded city from the Hudson around the Battery
to the East River, then returns along the mapped development edge. Exclude
unshaded plans. Separately trace Brooklyn and Williamsburg where supported.
"""

from pathlib import Path
import json
import cv2
import numpy as np
import shapely as shp
from scipy.interpolate import RBFInterpolator
from acquire_city import CACHE, ROOT, fetch
from sources import LOC
from basemap import points
from planning import plate
from perris_dates import plates
from regional import coords

OUT = ROOT / "public"
SHEETS = {
    1826: ("Hooker’s pocket plan", "William Hooker", "wd000152", "2020587091"),
    1832: ("City of New-York", "David H. Burr", "wd000573", "75692381"),
    1836: ("Topographical map", "J. H. Colton", "wd000155", "2007627512"),
    1844: ("New York and Brooklyn", "Humphrey Phelps", "wd000156", "2020587093"),
    1850: ("City and environs", "H. Wilson", "wd000157", "2020587060"),
}
# Control at the Battery, Bowling Green, City Hall, Chatham Square, Corlears
# Hook, Greenwich Village, Washington Square, Union Square, and the ferries.
TIES = {
    1826: [
        (265, 594, 330, 928),
        (291, 644, 475, 1176),
        (291, 595, 480, 943),
        (360, 493, 880, 330),
        (461, 467, 1383, 284),
        (675, 482, 2519, 506),
        (505, 360, 1746, -559),
        (345, 279, 798, -476),
        (376, 185, 878, -1171),
        (471, 253, 1429, -1029),
        (529, 181, 1831, -1352),
        (430, 548, 1073, 811),
    ],
    1832: [
        (155, 1020, 330, 928),
        (211, 1110, 475, 1176),
        (197, 1028, 480, 943),
        (326, 846, 880, 330),
        (471, 813, 1383, 284),
        (819, 884, 2519, 506),
        (543, 658, 1746, -559),
        (467, 454, 1429, -1029),
        (591, 390, 1831, -1352),
        (750, 558, 2324, -703),
        (323, 353, 878, -1171),
        (522, 1076, 1618, 1072),
        (587, 1282, 1848, 1797),
    ],
    1836: [
        (206, 279, 330, 928),
        (194, 300, 475, 1176),
        (209, 293, 480, 943),
        (257, 293, 880, 330),
        (274, 320, 1383, 284),
        (306, 391, 2519, 506),
        (347, 304, 1429, -1029),
        (376, 306, 1831, -1352),
        (364, 346, 2324, -703),
        (370, 220, 700, -1873),
        (239, 354, 1618, 1072),
        (202, 398, 1848, 1797),
    ],
    1844: [
        (280, 373, 330, 928),
        (234, 445, 475, 1176),
        (293, 408, 480, 943),
        (462, 431, 880, 330),
        (551, 526, 1383, 284),
        (659, 797, 2519, 506),
        (811, 369, 1429, -1029),
        (943, 409, 1831, -1352),
        (852, 602, 2324, -703),
        (889, 140, 700, -1873),
        (388, 674, 1618, 1072),
        (243, 843, 1848, 1797),
        (497, 809, 2065, 1290),
        (737, 324, 1282, -887),
    ],
    1850: [
        (94, 321, 330, 928),
        (67, 358, 475, 1176),
        (99, 343, 480, 943),
        (191, 350, 880, 330),
        (235, 378, 1383, 284),
        (274, 535, 2519, 506),
        (365, 323, 1429, -1029),
        (432, 346, 1831, -1352),
        (386, 441, 2324, -703),
        (411, 205, 700, -1873),
        (486, 331, 1963, -1873),
        (482, 254, 1389, -2145),
        (600, 254, 1848, -3006),
    ],
}
AREAS = {
    1826: [
        [
            (318, 256),
            (306, 403),
            (265, 594),
            (282, 640),
            (315, 634),
            (415, 550),
            (480, 521),
            (609, 505),
            (675, 482),
            (651, 453),
            (642, 414),
            (500, 360),
            (579, 231),
            (532, 191),
            (505, 282),
            (466, 250),
            (413, 279),
            (398, 297),
            (359, 273),
        ],
        [
            (325, 175),
            (326, 213),
            (363, 214),
            (386, 249),
            (424, 208),
            (414, 155),
            (370, 157),
        ],
    ],
    1832: [
        [
            (272, 260),
            (247, 555),
            (219, 745),
            (155, 1020),
            (168, 1074),
            (211, 1110),
            (270, 1090),
            (403, 971),
            (492, 926),
            (681, 896),
            (801, 894),
            (825, 876),
            (825, 840),
            (854, 714),
            (732, 654),
            (684, 615),
            (709, 522),
            (654, 490),
            (599, 452),
            (593, 386),
            (552, 448),
            (462, 467),
            (424, 386),
            (399, 282),
            (339, 252),
        ],
        [
            (520, 1072),
            (561, 1056),
            (622, 1057),
            (698, 1045),
            (608, 1093),
            (607, 1199),
            (522, 1164),
        ],
    ],
    1836: [
        [
            (371, 218),
            (208, 277),
            (194, 299),
            (208, 315),
            (256, 330),
            (302, 394),
            (353, 378),
            (345, 353),
            (385, 305),
            (373, 281),
            (383, 249),
        ],
        [(239, 355), (196, 359), (193, 395), (227, 407), (251, 389)],
    ],
    1844: [
        [
            (895, 140),
            (630, 256),
            (488, 310),
            (280, 373),
            (245, 404),
            (233, 447),
            (302, 497),
            (428, 540),
            (469, 569),
            (653, 799),
            (805, 745),
            (905, 698),
            (921, 620),
            (921, 416),
            (935, 411),
            (914, 310),
            (900, 213),
        ],
        [
            (170, 681),
            (398, 673),
            (516, 823),
            (434, 843),
            (318, 867),
            (230, 891),
            (140, 817),
        ],
        [(647, 931), (785, 882), (890, 889), (958, 924), (946, 948), (656, 948)],
    ],
    1850: [
        [
            (580, 183),
            (406, 205),
            (226, 280),
            (94, 321),
            (68, 357),
            (96, 378),
            (183, 421),
            (274, 536),
            (365, 510),
            (412, 485),
            (479, 445),
            (483, 410),
            (590, 398),
            (590, 363),
            (481, 359),
            (450, 344),
            (495, 318),
            (578, 292),
        ]
    ],
}
# End of the observed Manhattan waterfront within each polygon.
# Generalized bulkheads from the registered Hooker and Burr waterfronts.
# The much smaller scale Colton view does not supersede the local detail.
SHORES = {
    1826: [
        (636, -390),
        (606, -80),
        (557, 219),
        (480, 486),
        (330, 928),
        (359, 1055),
        (428, 1152),
        (513, 1182),
        (590, 1147),
        (812, 1018),
        (1010, 830),
        (1190, 681),
        (1375, 623),
        (1611, 583),
        (1886, 527),
        (2126, 510),
    ],
    1832: [
        (625, -390),
        (553, 20),
        (506, 255),
        (461, 502),
        (330, 927),
        (350, 1083),
        (433, 1151),
        (506, 1190),
        (612, 1167),
        (697, 1110),
        (904, 958),
        (1164, 761),
        (1338, 635),
        (1464, 609),
        (1788, 556),
        (2101, 514),
        (2374, 508),
    ],
    1844: [
        (615, -390),
        (550, 12),
        (463, 493),
        (330, 927),
        (358, 1089),
        (479, 1181),
        (607, 1198),
        (811, 1047),
        (1200, 726),
        (1372, 630),
        (1538, 600),
        (2122, 516),
        (2380, 516),
    ],
}


def register(year):
    key = SHEETS[year][2]
    raw = CACHE / "ante" / f"{key}-large.jpg"
    raw.parent.mkdir(exist_ok=True)
    fetch((raw, LOC + key + "/full/3000,/0/default.jpg"))
    img = cv2.imread(str(raw))
    t = np.asarray(TIES[year], float)
    forward = RBFInterpolator(t[:, :2], t[:, 2:], smoothing=5)
    inverse = RBFInterpolator(t[:, 2:], t[:, :2], smoothing=150)
    bounds = [
        shp.Polygon(forward(np.array(poly, float))).buffer(0) for poly in AREAS[year]
    ]
    coast = shp.LineString(SHORES[max(y for y in SHORES if y <= year)])
    left, top, right, bottom = shp.union_all(bounds).bounds
    left, top = int(left) - 96, int(top) - 96
    w, h = int(right - left) + 96, int(bottom - top) + 96
    # Resample once on a registration mesh. Never warp a previous rendering.
    xx, yy = np.meshgrid(
        np.linspace(left, left + w, 401), np.linspace(top, top + h, 501)
    )
    field = inverse(np.column_stack((xx.ravel(), yy.ravel()))).reshape((*xx.shape, 2))
    uv = cv2.resize((field * img.shape[1] / 1200).astype("float32"), (w, h))
    scan = cv2.remap(
        img,
        uv,
        None,
        cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=(207, 223, 225),
    )
    # Remove all sheet material away from the registered study area, including
    # inset maps which depict places unrelated to the main scale.
    permitted = np.zeros((h, w), np.uint8)
    for p in shp.get_parts(shp.union_all(bounds).buffer(58)):
        cv2.fillPoly(
            permitted,
            [np.rint(np.array(p.exterior.coords) - [left, top]).astype("int32")],
            255,
        )
    scan[permitted == 0] = (207, 223, 225)
    cv2.imwrite(
        str(OUT / f"originals/{year}.webp"), scan, [cv2.IMWRITE_WEBP_QUALITY, 84]
    )
    return bounds, coast, [left, top, w, h]


def polygons(shapes):
    return [
        [points(p.exterior), *[points(r) for r in p.interiors]]
        for p in shp.get_parts(shapes)
        if p.geom_type == "Polygon" and p.area > 8
    ]


# Dock tips read from 3000px scans, in crop coordinates (offsets below).
# Project onto the local quay normal. Approximate widths are for legibility.
HOOK = [
    (157, 103),
    (153, 140),
    (147, 153),
    (141, 165),
    (137, 177),
    (130, 212),
    (126, 234),
    (120, 254),
    (111, 276),
    (109, 283),
    (100, 304),
    (97, 315),
    (95, 325),
    (88, 339),
    (81, 347),
    (79, 365),
    (76, 389),
]
BURR = [
    (166, 31),
    (168, 57),
    (159, 70),
    (155, 84),
    (154, 104),
    (150, 122),
    (147, 154),
    (135, 177),
    (129, 201),
    (120, 259),
    (114, 281),
]
PHELPS = [
    (194, 144),
    (217, 143),
    (236, 134),
    (261, 127),
    (282, 125),
    (303, 119),
    (320, 115),
    (339, 109),
    (355, 107),
    (371, 101),
    (387, 95),
    (408, 99),
    (430, 86),
    (448, 83),
    (466, 83),
    (481, 77),
    (494, 66),
    (501, 60),
    (516, 53),
    (530, 40),
    (549, 42),
    (571, 36),
    (597, 32),
    (624, 22),
    (650, 15),
    (675, 4),
]
EAST = [
    (456, 630),
    (470, 623),
    (484, 604),
    (506, 591),
    (527, 570),
    (542, 541),
    (578, 513),
    (596, 491),
    (606, 473),
    (631, 462),
    (645, 439),
    (663, 422),
    (686, 408),
    (710, 389),
    (733, 371),
    (765, 345),
    (795, 331),
    (811, 316),
    (830, 308),
    (835, 296),
    (851, 288),
    (875, 280),
    (903, 268),
    (923, 263),
]


def docks(year, coast):
    result = []

    def row(source, offset, tips, span):
        t = np.asarray(TIES[source], float)
        forward = RBFInterpolator(t[:, :2], t[:, 2:], smoothing=5)
        for tip in forward((np.array(tips) + offset) / 2.5):
            at = coast.project(shp.Point(tip))
            center = coast.interpolate(at)
            xy = np.array(center.coords[0])
            dx, dy = np.subtract(
                coast.interpolate(at + 3).coords[0], coast.interpolate(at - 3).coords[0]
            )
            normal = np.array([-dy, dx]) / np.hypot(dx, dy)
            length = np.clip((tip - xy) @ normal, span * 0.6, span * 1.35)
            result.append(
                shp.LineString([xy - normal * 4, xy + normal * length]).buffer(
                    4.5, cap_style=2
                )
            )

    if year < 1832:
        row(1826, [540, 1070], HOOK, 48)
    elif year < 1844:
        row(1832, [280, 2090], BURR, 53)
    else:
        row(1844, [505, 751], PHELPS, 48)
    if year >= 1832:
        row(1832, [280, 2090], EAST, 50)
    else:
        row(
            1826,
            [540, 1070],
            [
                (225, 556),
                (243, 551),
                (261, 545),
                (280, 546),
                (300, 532),
                (323, 520),
                (340, 504),
                (357, 487),
                (373, 468),
                (391, 450),
                (417, 425),
                (438, 406),
                (460, 377),
                (485, 353),
                (507, 327),
                (531, 307),
            ],
            42,
        )
    # Castle Garden and its narrow approach are clearly marked on all three.
    castle = {1826: (274, 1036), 1832: (263, 1042), 1844: (260, 1040)}[
        max(y for y in SHORES if y <= year)
    ]
    q = coast.interpolate(coast.project(shp.Point(castle)))
    result.extend(
        [
            shp.Point(castle).buffer(25, quad_segs=3),
            shp.LineString([castle, q]).buffer(5),
        ]
    )
    return polygons(shp.union_all(result))


def build():
    base = plate(1854)
    districts = plate("districts")

    def load(rings):
        p = [np.array(r).reshape(-1, 2) for r in rings]
        return shp.Polygon(p[0], p[1:]).buffer(0)

    blocks = np.array([load(b) for b in districts["blocks"] + base["blocks"]])
    center = shp.point_on_surface(blocks)
    # A shaded area establishes the scale of development, not individual lots.
    # Use NYPL block faces to express it consistently across different prints.
    # No detailed footprint is created in this step.
    sheets = plates()
    volumes = [
        shp.union_all(
            [
                shp.transform(
                    shp.geometry.shape(r["geometry"]), coords, interleaved=False
                ).buffer(0)
                for r in sheets
                if r["year"] == year
            ]
        )
        for year in [1852, 1853]
    ]
    # Classify by the conservative sheet boundaries instead of treating the
    # entire island as surveyed in a single publication year.
    dates = np.where(
        shp.contains(volumes[0], center),
        1852,
        np.where(shp.contains(volumes[1], center), 1853, 1854),
    )
    dates[(shp.get_y(center) > 900) & (shp.get_x(center) > 1290)] = 1855
    old = plate(1803)

    core = shp.union_all([load(p) for p in base["land"]])
    # Use only shore geometry that can be supported in the interim. Up to
    # Wilson, do not draw his wharves. Retain the earlier local park traces.
    coreparks = old["parks"]

    history = shp.Polygon()
    sources = []
    for year, (title, author, key, record) in SHEETS.items():
        bounds, coast, original = register(year)
        history = shp.union_all([history, *bounds])
        hit = shp.contains(history, center)
        # Wilson's Manhattan sheet cannot resolve the Brooklyn volume.
        # Retain the mapped Brooklyn blocks until the 1855 tracing arrives.
        chosen = blocks[hit]
        if year == 1850:
            outside = np.arange(len(blocks)) < len(districts["blocks"])
            groups = []
            for mask in [hit & outside, hit & ~outside]:
                groups.append(
                    [polygons(blocks[mask & (dates == y)]) for y in range(1852, 1856)]
                )
            extent = (
                shp.union_all(shp.buffer(blocks[hit & outside], 4.4, quad_segs=1))
                .buffer(-0.4)
                .difference(core)
            )
            (OUT / "plates/expansion.json").write_text(
                json.dumps(
                    dict(land=polygons(extent.simplify(0.5)), groups=groups),
                    separators=(",", ":"),
                )
            )

        # Use complete observed faces. Fringe fragments must not bridge the river.
        coverage = shp.union_all(shp.buffer(chosen, 4.4, quad_segs=1)).buffer(-0.4)
        part = dict(
            year=year,
            original=original,
            blocks=polygons(chosen),
            land=polygons(coverage.simplify(0.5)),
            coast=[points(coast)],
            piers=docks(year, coast),
            labels=base["labels"][:5],
            parks=coreparks,
        )
        print(year, len(chosen), original, round(coverage.area))
        (OUT / f"plates/{year}.json").write_text(
            json.dumps(part, separators=(",", ":"))
        )
        sources.append(
            dict(
                year=year,
                title=title,
                cartographer=author,
                url=f"https://www.loc.gov/item/{record}/",
                download=LOC + key + "/full/3000,/0/default.jpg",
                blockCount=len(chosen),
                bounds=polygons(shp.union_all(bounds)),
            )
        )
    (OUT / "growth.json").write_text(
        json.dumps(sources, ensure_ascii=False, separators=(",", ":"))
    )


if __name__ == "__main__":
    build()
