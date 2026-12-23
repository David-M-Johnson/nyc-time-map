"""Register Ratzer, the 1797 plan and Poppleton. Work in a shared graphic grid.

Coordinates below are measured on the rectified proof at 5 atlas units/px.
Separate survey limits, colour/tone of a block, and individual building marks.
Never treat a printed ward boundary or a proposed subdivision as a roof.
"""

from atlas_scans import inventory, sheet, url
from acquire_city import ROOT
from scipy.interpolate import RBFInterpolator
from basemap import points
import ratzer_streets as streets
import numpy as np
import cv2, json, shapely as shp

OUT = ROOT / "public"
ORIGIN = np.array([-200, -3400])
SHEETS = {
    1767: (
        15264,
        "Bernard Ratzer",
        "Plan of the city of New York, surveyed in 1766–67",
    ),
    1797: (15327, "1797 plan", "A new and accurate plan of the city of New York"),
    1817: (14716, "Thomas H. Poppleton", "Plan of the city of New York"),
}
# Follow Ratzer's indentations and salt marshes. No present-day fill or wharves.
WEST = [
    (231, 155),
    (223, 175),
    (222, 197),
    (215, 212),
    (204, 222),
    (206, 232),
    (199, 249),
    (190, 264),
    (173, 279),
    (166, 295),
    (166, 341),
    (170, 358),
    (170, 377),
    (162, 390),
    (150, 400),
    (144, 415),
    (142, 443),
    (144, 467),
    (143, 493),
    (137, 524),
    (140, 544),
    (137, 566),
    (131, 610),
    (117, 634),
    (119, 659),
    (124, 672),
    (122, 698),
    (116, 737),
]
EAST = [
    (506, 761),
    (503, 733),
    (503, 698),
    (508, 678),
    (515, 658),
    (534, 638),
    (543, 616),
    (548, 579),
    (544, 562),
    (552, 540),
    (546, 531),
    (518, 516),
    (505, 493),
    (502, 467),
    (487, 435),
    (484, 415),
    (492, 400),
    (509, 391),
    (516, 374),
    (532, 361),
    (531, 348),
    (542, 338),
    (555, 306),
    (557, 292),
    (550, 271),
    (560, 266),
    (577, 266),
    (583, 251),
    (598, 240),
    (639, 177),
    (643, 153),
    (659, 151),
    (674, 126),
    (700, 98),
]
COAST = {
    1767: [
        (116, 737),
        (100, 745),
        (86, 803),
        (79, 856),
        (72, 871),
        (81, 890),
        (91, 916),
        (112, 915),
        (116, 904),
        (149, 885),
        (194, 845),
        (212, 831),
        (258, 795),
        (293, 779),
        (324, 776),
        (345, 767),
        (382, 764),
        (403, 767),
        (418, 775),
        (438, 773),
        (445, 768),
        (474, 771),
        (506, 761),
    ],
    1797: [
        (141, 550),
        (139, 615),
        (125, 619),
        (129, 647),
        (121, 670),
        (109, 708),
        (100, 729),
        (104, 741),
        (88, 786),
        (82, 833),
        (79, 844),
        (85, 883),
        (118, 896),
        (120, 878),
        (126, 886),
        (153, 877),
        (204, 831),
        (266, 776),
        (308, 766),
        (364, 748),
        (435, 742),
        (521, 739),
        (519, 712),
        (517, 697),
        (532, 691),
        (533, 679),
        (519, 672),
        (521, 653),
        (532, 631),
        (546, 610),
        (562, 565),
        (561, 505),
    ],
    1817: [
        (165, 322),
        (167, 367),
        (145, 386),
        (143, 452),
        (137, 496),
        (133, 533),
        (126, 597),
        (116, 636),
        (116, 689),
        (99, 735),
        (98, 767),
        (85, 832),
        (84, 855),
        (99, 882),
        (108, 899),
        (150, 886),
        (187, 857),
        (226, 824),
        (263, 789),
        (312, 775),
        (378, 755),
        (433, 753),
        (497, 746),
        (514, 737),
        (516, 714),
        (510, 704),
        (520, 665),
        (542, 621),
        (528, 615),
        (548, 566),
        (550, 517),
        (541, 499),
        (510, 472),
        (506, 445),
        (481, 414),
        (487, 396),
        (533, 343),
        (552, 280),
    ],
}
# Bound the classifier to inspected urban ink. The eastern surveys also draw open lots.
TOWN = {
    1767: streets.TOWN,
    1797: [
        (121, 665),
        (150, 647),
        (176, 656),
        (181, 638),
        (212, 654),
        (223, 639),
        (246, 623),
        (267, 614),
        (305, 639),
        (346, 600),
        (363, 614),
        (329, 672),
        (355, 686),
        (310, 696),
        (399, 693),
        (395, 717),
        (350, 723),
        (352, 739),
        (325, 742),
        (310, 762),
        (257, 777),
        (238, 795),
        (198, 835),
        (155, 876),
        (126, 881),
        (102, 853),
        (96, 831),
        (88, 832),
        (102, 754),
    ],
    1817: [
        (173, 327),
        (224, 326),
        (264, 404),
        (280, 434),
        (310, 451),
        (361, 468),
        (345, 554),
        (385, 563),
        (460, 596),
        (538, 623),
        (521, 670),
        (510, 702),
        (517, 731),
        (495, 746),
        (352, 759),
        (263, 784),
        (150, 886),
        (118, 894),
        (97, 863),
        (86, 834),
        (99, 770),
        (112, 705),
        (121, 640),
        (131, 580),
        (139, 512),
        (148, 446),
        (152, 385),
        (167, 368),
    ],
}
POND = [
    (233, 694),
    (233, 684),
    (238, 678),
    (246, 681),
    (250, 690),
    (249, 700),
    (243, 706),
    (236, 704),
]
DRAIN = [
    [
        (239, 686),
        (234, 667),
        (234, 647),
        (224, 635),
        (207, 622),
        (200, 624),
        (185, 644),
        (171, 655),
        (156, 668),
        (126, 679),
    ],
    [
        (245, 696),
        (260, 693),
        (280, 697),
        (295, 710),
        (313, 723),
        (327, 730),
        (339, 757),
    ],
    [
        (145, 512),
        (171, 500),
        (195, 504),
        (230, 479),
        (250, 474),
        (277, 458),
        (280, 425),
    ],
    [
        (487, 425),
        (464, 422),
        (452, 411),
        (456, 393),
        (439, 373),
        (436, 343),
        (412, 315),
        (407, 280),
    ],
    [(514, 520), (489, 506), (452, 513), (420, 525), (396, 530), (373, 544)],
    [(542, 613), (511, 615), (486, 622), (465, 637), (444, 638), (416, 656)],
]
MARSH = [
    [
        (133, 636),
        (160, 610),
        (187, 620),
        (198, 636),
        (228, 631),
        (238, 656),
        (231, 680),
        (211, 690),
        (192, 688),
        (185, 661),
        (165, 666),
        (156, 682),
        (127, 683),
    ],
    [
        (398, 707),
        (418, 654),
        (464, 630),
        (486, 611),
        (511, 622),
        (510, 640),
        (478, 657),
        (464, 684),
        (456, 709),
    ],
    [
        (473, 438),
        (447, 417),
        (451, 392),
        (421, 335),
        (414, 301),
        (441, 350),
        (470, 393),
        (485, 407),
    ],
    [
        (375, 554),
        (397, 526),
        (428, 514),
        (503, 483),
        (516, 522),
        (488, 512),
        (455, 522),
        (404, 539),
    ],
]


# Georeferencing the controls only once also makes standalone source comparisons reproducible.
def register(f):
    im, x, y = sheet(f)
    ids = np.unique(y, axis=0, return_index=True)[1]
    t = RBFInterpolator(y[ids], x[ids], smoothing=100)
    xx, yy = np.meshgrid(np.linspace(-200, 4400, 350), np.linspace(-3400, 1700, 400))
    field = t(np.column_stack((xx.ravel(), yy.ravel()))).reshape((*xx.shape, 2))
    return cv2.remap(
        im,
        cv2.resize(field.astype("f"), (4600, 5100)),
        None,
        cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=(207, 223, 225),
    )


def world(line):
    return np.array(line) * 5 + ORIGIN


def ring(line):
    return world(line).ravel().tolist()


def poly(line):
    return shp.Polygon(world(line)).buffer(0)


def polys(shape, simplify=0.7):
    return [
        [points(ring) for ring in [q.exterior, *q.interiors]]
        for q in shp.get_parts(shape.simplify(simplify))
        if q.geom_type == "Polygon" and q.area >= 8
    ]


def land(year):
    coast = COAST[year]
    if year == 1767:
        return poly(WEST[:-1] + coast + EAST[1:])
    return poly(coast)


def urban(year, im):
    mask = np.zeros(im.shape[:2], np.uint8)
    cv2.fillPoly(mask, [np.array(TOWN[year]) * 5], 255)
    g = im[:, :, 1]
    # A bright network through a darker, uniform block wash. Normalize the
    # uneven paper and require an enclosed, roughly rectilinear printed island.
    gray = cv2.GaussianBlur(g, (5, 5), 1.3)
    peak = cv2.dilate(gray, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (51, 51)))
    candidates = []
    for diff in [12, 19, 25, 31, 37, 43, 49, 55]:
        tone = gray.astype("i") < np.minimum(
            183 if year == 1797 else 135, peak.astype("i") - diff
        )
        block = cv2.morphologyEx(
            np.uint8(tone) * mask,
            cv2.MORPH_OPEN,
            cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)),
        )
        paths, _ = cv2.findContours(block, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for p in paths:
            area = cv2.contourArea(p)
            if not 160 < area < 13000:
                continue
            (_, _), (w, h), _ = cv2.minAreaRect(p)
            if area < 0.48 * w * h or min(w, h) < 10:
                continue
            # Reject linked blocks that retain the indent of a cross-street.
            hullArea = cv2.contourArea(cv2.convexHull(p))
            if area / hullArea < 0.76:
                continue
            tol = max(1.8, min(4.5, area**0.5 * 0.06))
            shell = cv2.approxPolyDP(p, tol, True)[:, 0, :]
            if len(shell) < 3:
                continue
            q = shp.Polygon(shell + ORIGIN)
            if q.is_valid:
                score = (
                    area / hullArea * 2
                    + min(0.92, area / (w * h))
                    + 0.11 * np.log(area)
                    - 0.02 * len(shell)
                )
                candidates.append((score, q))
    candidates.sort(key=lambda row: -row[0])
    gs = np.array([q for score, q in candidates])
    tree = shp.STRtree(gs)
    used = np.zeros(len(gs), bool)
    results = []
    for n, q in enumerate(gs):
        if used[n]:
            continue
        used[tree.query(q, predicate="intersects")] = True
        results.append(q)
    print(
        year,
        len(results),
        round(sum(a.area for a in results) / poly(TOWN[year]).area, 3),
    )
    return shp.union_all(results)


# Control on the actual digitization, in addition to the library controls.
# Bowling Green, Broadway at Park Row, Broadway at Chambers, Chatham Square,
# Bowery at Grand and Houston, and the tip of Corlears Hook.
TIES = {
    1767: [
        (100, 861, 516, 949),
        (162, 764, 780, 438),
        (183, 732, 912, 229),
        (283, 718, 1417, 236),
        (311, 654, 1572, -95),
        (338, 577, 1698, -524),
        (502, 763, 2500, 506),
    ],
    1797: [
        (110, 832, 516, 949),
        (167, 737, 780, 438),
        (191, 704, 912, 229),
        (286, 700, 1417, 236),
        (312, 632, 1572, -95),
        (338, 561, 1698, -524),
        (519, 738, 2500, 506),
    ],
    1817: [
        (107, 839, 516, 949),
        (163, 743, 780, 438),
        (191, 703, 912, 229),
        (289, 702, 1417, 236),
        (314, 634, 1572, -95),
        (337, 558, 1698, -524),
        (515, 737, 2500, 506),
    ],
}
# Reject controls with inconsistent northing. One line appearing under a
# different name in a later edition is insufficient to establish a match.
# The Hudson controls are not common intersections. Use the coherent core.


class Adjust:
    def __init__(self, year):
        pts = np.array(TIES[year])
        src, dst = world(pts[:, :2]), pts[:, 2:]
        self.t = RBFInterpolator(src, dst - src, kernel="linear", smoothing=22)
        self.inverse = RBFInterpolator(dst, src - dst, kernel="linear", smoothing=22)
        self.error = np.linalg.norm(src + self.t(src) - dst, axis=1) / 0.68
        self.loo = []
        for i in range(len(src)):
            m = np.arange(len(src)) != i
            v = RBFInterpolator(src[m], (dst - src)[m], kernel="linear", smoothing=22)
            self.loo.append(
                np.linalg.norm(src[i] + v(src[i : i + 1])[0] - dst[i]) / 0.68
            )

    def forward(self, g):
        return shp.transform(g, lambda p: np.round(p + self.t(p), 6))

    def path(self, xy):
        return points(self.forward(shp.LineString(world(xy))))

    def warp(self, im):
        xx, yy = np.meshgrid(np.linspace(0, 4600, 551), np.linspace(0, 5100, 621))
        xy = np.column_stack((xx.ravel(), yy.ravel()))
        field = (xy + self.inverse(xy + ORIGIN)).reshape((*xx.shape, 2))
        # Resize maps pixel centres. Remove the half-cell offset.
        field -= np.array([4600 / 550 - 1, 5100 / 620 - 1]) / 2
        return cv2.remap(
            im,
            cv2.resize(field.astype("f"), (4600, 5100)),
            None,
            cv2.INTER_LINEAR,
            borderValue=(207, 223, 225, 0),
        )


def ratzer():
    L = [shp.LineString(world(line)) for line in streets.STREETS]
    return shp.union_all(
        [
            p
            for p in shp.get_parts(
                poly(TOWN[1767]).difference(
                    shp.buffer(shp.union_all(L), 4.1, quad_segs=2)
                )
            )
            if p.area > 90
        ]
    )


def mask_for(shape):
    a = np.zeros((5100, 4600), "B")
    for p in shp.get_parts(shape):
        if not p.is_empty and p.geom_type == "Polygon":
            cv2.fillPoly(
                a,
                [
                    np.int32(np.array(r.coords) - ORIGIN)
                    for r in [p.exterior, *p.interiors]
                ],
                255,
            )
    return a


def impression(im, y, a, country, core):
    # Estimate paper separately on each scan. Only the engraved marks enter
    # the atlas. Suppress paper, margin lettering and the hard edge of the sheet.
    g = im[:, :, 1]
    lim = mask_for(country)
    dis = cv2.distanceTransform(lim, cv2.DIST_L2, 3)
    signal = cv2.subtract(
        cv2.dilate(g, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (17, 17))), g
    )
    opacity = np.minimum(dis / 68, 1) * np.clip((signal.astype("f") - 6) * 1.9, 0, 165)
    if y == 1817:
        # The print includes large district numbers. Keep fine ink only.
        opacity = np.minimum(opacity, 70)
    if y == 1797:
        # Suppress the printed frame as relief approaches the northern edge.
        opacity *= np.clip((np.arange(5100)[:, None] - 2560) / 590, 0, 1)
    alpha = np.uint8(opacity)
    result = np.full((5100, 4600, 4), (32, 53, 83, 0), np.uint8)
    result[:, :, 3] = alpha
    # Preserve the original surveyed urban wash even when a name or ward
    # number prevents segmentation of a complete block. No roof inferences.
    if y == 1797 or y == 1817:
        smooth = cv2.GaussianBlur(g, (5, 5), 1.5)
        peak = cv2.dilate(
            smooth, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (41, 41))
        )
        wash = np.clip(
            (cv2.subtract(peak, smooth).astype("f") - 9) / (20 if y == 1797 else 31),
            0,
            1,
        )
        # A constant block wash has no local contrast far from its edge.
        # Use its paper-relative value too, without treating names as walls.
        baseline = np.clip(
            ((198 if y == 1797 else 149) - smooth.astype("f"))
            / (34 if y == 1797 else 39),
            0,
            1,
        )
        wash = np.maximum(wash, baseline)
        wash = cv2.morphologyEx(
            wash, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        )
        wash *= np.minimum(
            1.0, cv2.distanceTransform(mask_for(core), cv2.DIST_L2, 3) / 12
        )
        area = wash > 0.1
        result[area, :3] = np.array([75, 147, 240]) * (
            1.0 - 0.32 * alpha[area, None] / 165
        )
        result[area, 3] = np.uint8(np.maximum(alpha[area], wash[area] * 212))
    return a.warp(result)


# Centerlines measured from the quays on the larger proof, terminating
# on the surveyed coast. Do not pass through the city or cross neighboring piers.
WHARVES = {
    1767: [
        (85, 307),
        (72, 297),
        (69, 278),
        (74, 256),
        (78, 234),
        (105, 218),
        (178, 477),
        (193, 462),
        (222, 437),
        (239, 421),
        (248, 413),
        (270, 402),
        (286, 392),
        (304, 378),
        (314, 372),
        (323, 368),
        (339, 357),
        (355, 349),
        (370, 341),
        (382, 333),
        (397, 325),
        (407, 324),
        (427, 316),
    ],
    1797: [
        (83, 265),
        (77, 244),
        (87, 231),
        (90, 208),
        (97, 186),
        (104, 168),
        (109, 143),
        (116, 117),
        (127, 107),
        (128, 86),
        (137, 69),
        (195, 482),
        (201, 471),
        (224, 458),
        (230, 448),
        (255, 430),
        (273, 419),
        (294, 405),
        (320, 377),
        (333, 364),
        (344, 355),
        (358, 344),
        (366, 340),
        (384, 323),
        (394, 320),
        (409, 306),
        (437, 289),
        (469, 277),
        (498, 270),
        (530, 259),
        (566, 250),
        (603, 239),
        (625, 233),
        (645, 229),
    ],
    1817: [
        (38, 391),
        (46, 370),
        (47, 342),
        (53, 321),
        (57, 299),
        (64, 274),
        (73, 248),
        (70, 234),
        (81, 209),
        (87, 186),
        (91, 168),
        (95, 139),
        (100, 111),
        (103, 95),
        (112, 77),
        (115, 55),
        (121, 26),
        (109, 548),
        (127, 538),
        (143, 526),
        (157, 521),
        (175, 507),
        (191, 496),
        (208, 480),
        (218, 471),
        (233, 459),
        (248, 450),
        (265, 435),
        (280, 420),
        (287, 415),
        (305, 401),
        (320, 390),
        (332, 379),
        (340, 370),
        (358, 353),
        (388, 332),
        (413, 321),
        (436, 309),
        (458, 300),
        (477, 295),
        (496, 293),
        (536, 274),
        (556, 269),
        (585, 259),
        (617, 249),
        (644, 239),
        (676, 232),
        (726, 222),
        (792, 218),
    ],
}


def docks(year, a):
    line = shp.LineString(world(COAST[year]))
    result = []
    for xy in WHARVES[year]:
        tip = shp.Point(world(np.array(xy) * 0.5 + [60, 635]))
        base = line.interpolate(line.project(tip))
        if not 6 < base.distance(tip) < 85:
            continue
        pier = shp.LineString([base, tip]).buffer(4.8, cap_style="flat")
        result.append(pier)
    joined = shp.union_all(result).difference(land(year))
    return polys(a.forward(joined), 0.35)


def road_label(a, name, section, size):
    """Anchor the lettering on the warped road with its local bearing."""
    line = shp.LineString(np.reshape(a.path(section), (-1, 2)))
    x, y = line.interpolate(0.5, normalized=True).coords[0]
    dx, dy = np.subtract(line.coords[-1], line.coords[0])
    angle = (np.degrees(np.arctan2(dy, dx)) + 90) % 180 - 90
    return [name, round(x, 1), round(y, 1), round(float(angle), 1), size]


def ratzer_phases(a):
    # These are observations and a change of name, not opening dates.
    # Each state stands alone so a direct link and reverse playback agree.
    south = [a.path(p) for p in streets.CONFIRMED_1782]
    rest = [a.path(p) for p in streets.SUBDIVISION]
    return [
        dict(
            year=y,
            label=road_label(
                a, "KING’S HIGHWAY" if y < 1774 else "CHATHAM ST.",
                streets.CHATHAM[2:6], 12,
            ),
            confirmed=south if y >= 1782 else [],
            planned=south + rest if y < 1782 else rest if y < 1784 else [],
        )
        for y in (1767, 1774, 1782, 1784)
    ]


def compile_plan(year, f):
    im = register(f)
    a = Adjust(year)
    country = land(year)
    # Keep plates away from title panels and the legend, including corners.
    if year == 1767:
        country = country.intersection(
            poly([(18, 192), (721, 86), (730, 983), (15, 973)])
        )
    if year == 1797:
        country = country.intersection(
            poly([(115, 554), (560, 505), (555, 904), (40, 904)])
        )
    town = poly(TOWN[year]).intersection(country)
    forms = ratzer() if year == 1767 else urban(year, im)
    parks = []
    if year == 1767:
        parks = [streets.COMMON, streets.BOWLING_GREEN]
    if year == 1797:
        parks = [
            [(86, 843), (100, 841), (103, 868), (117, 866), (118, 894), (85, 882)],
            [(169, 737), (190, 711), (209, 725)],
        ]
    if year == 1817:
        parks = [[(164, 742), (186, 706), (209, 720), (205, 728)]]
    parks = shp.union_all([poly(p) for p in parks])
    town = town.difference(parks)
    forms = forms.intersection(town)
    # Faces already classified as a block take the palette wash in the renderer.
    if year == 1767:
        # Clipping the road cut to the coast can leave slivers of block wash.
        forms = shp.union_all([p for p in shp.get_parts(forms) if p.area > 90])
    else:
        forms = shp.union_all(
            [
                p
                for p in shp.get_parts(forms)
                if p.area > 345 and p.area > p.convex_hull.area * 0.86
            ]
        )
    area = polys(a.forward(country))
    coast = a.path(COAST[year])
    labels = [
        ["BROADWAY", 716, 546, -59, 15],
        ["WALL ST.", 713, 810, 38, 11],
        ["BOWERY", 1515, 28, -67, 13],
        ["CHATHAM ST.", 1134, 313, -18, 10],
    ]
    if year == 1767:
        fort = a.forward(shp.Point(world((91, 872))))
        labels = [
            road_label(a, "BROADWAY", streets.BROADWAY[1:5], 15),
            road_label(a, "BOWERY LANE", streets.BOWERY[3:8], 13),
            road_label(a, "ROAD TO GREENWICH", streets.GREENWICH[2:8], 12),
            road_label(a, "WALL ST.", streets.WALL, 11),
            ["FORT|GEORGE", round(fort.x), round(fort.y), 0, 11],
            ["GREENWICH", 830, -1520, 0, 12],
        ]
    if year == 1797:
        labels += [
            ["THE|BATTERY", 462, 1152, 0, 11],
            ["COLLECT|POND", 1234, 61, 0, 11],
            ["THE|PARK", 906, 351, 0, 11],
        ]
    if year == 1817:
        labels += [["CITY HALL|PARK", 904, 338, 0, 11]]
    if year == 1797:
        pond = poly(
            [
                (239, 671),
                (240, 661),
                (245, 655),
                (254, 655),
                (260, 660),
                (262, 668),
                (257, 679),
                (246, 681),
            ]
        )
        town = town.difference(pond)
    rel = impression(im, year, a, country, town)
    reg = a.warp(im)
    xmin, ymin, xmax, ymax = a.forward(country).bounds
    x0, y0 = np.maximum([0, 0], np.int32([xmin, ymin]) - ORIGIN - 260)
    x1, y1 = np.minimum([4600, 5100], np.int32([xmax, ymax]) - ORIGIN + 260)
    extent = [int(z) for z in [x0 - 200, y0 - 3400, x1 - x0, y1 - y0]]
    path = f"/plates/{year}-ink.webp"
    detail = cv2.resize(
        rel[y0:y1, x0:x1], None, fx=0.69, fy=0.69, interpolation=cv2.INTER_AREA
    )
    detail[:, :, 3] = np.minimum(240, ((detail[:, :, 3].astype("i") + 8) // 16) * 16)
    assert cv2.imwrite(str(OUT / path[1:]), detail, [cv2.IMWRITE_WEBP_QUALITY, 85])
    assert cv2.imwrite(
        str(OUT / f"originals/{year}.webp"),
        reg[y0:y1, x0:x1],
        [cv2.IMWRITE_WEBP_QUALITY, 88],
    )
    data = dict(
        year=year,
        land=area,
        coast=[coast],
        parks=polys(a.forward(parks)),
        blocks=polys(a.forward(forms)),
        piers=docks(year, a),
        labels=labels,
        original=extent,
        engraving=path,
        country=True,
    )
    if year == 1797:
        data["pond"] = polys(a.forward(pond))
    if year == 1767:
        data["lanes"] = [a.path(p) for p in streets.LANES]
        data["streetPhases"] = ratzer_phases(a)
    # Suppress later geometries inside surveyed districts. Later
    # survivor records must not be painted across the printed street plan.
    data["reserve"] = polys(a.forward(town))
    (OUT / f"plates/{year}.json").write_text(json.dumps(data, separators=(",", ":")))
    _, name, title = SHEETS[year]
    print(year, len(data["blocks"]), np.round(a.loo), flush=True)
    entry = dict(
        year=year,
        title=title,
        cartographer=name,
        institution="New York Public Library",
        publication=1776 if year == 1767 else year,
        sourceImage=True,
        url=url(f),
        controls=len(f["properties"]["data"]["gcps"]),
        anchors=TIES[year],
        medianCheckMetres=round(float(np.median(a.loo)), 1),
        blockCount=len(data["blocks"]),
        rights="Public domain print. NYPL Map Warper ground control data.",
        limitations="The colored areas describe printed blocks and subdivisions. Some may have been planned or partly vacant. The engraving is registered approximately. The median difference at withheld landmarks is "
        + str(round(np.median(a.loo)))
        + " m. Some fine marks could not be separated."
        + (
            " This edition was printed in 1776 from a 1766–67 survey."
            " Dashes mark uncertain streets in the DeLancey plan. Segments also"
            " mapped in 1782 become solid then. The other proposals disappear"
            " with the 1784 resurvey. These dates describe the evidence available"
            " for the overlay. The engraving underneath still shows the original plan."
            if year == 1767
            else ""
        ),
    )
    if year == 1767:
        entry["related"] = streets.SOURCES
    return entry


if __name__ == "__main__":
    F = inventory()
    catalog = [compile_plan(y, F[k]) for y, (k, _, _) in SHEETS.items()]
    (ROOT / "data/country.json").write_text(
        json.dumps(catalog, ensure_ascii=False, indent=2) + "\n"
    )
