"""Register the wing diagram in the Met's Dec 2024 LPC submission, PDF p.8.

Trace exterior masses in the 1300px-wide drawing. This is an estimate of
the envelope, not an as-built survey of each year's interior or stairways.
The origin and axes use the southern and northern Fifth Avenue pavilions
and the western tip of the Lehman wing on OTI footprint 130254.
"""

import struct
import numpy as np
import shapely as shp

BIN = 1083810
TILE = "3_-5"
FINAL = 1990
WINGS = {
    1880: (587, 200, 692, 454),
    1888: (457, 200, 587, 454),
    1894: (692, 200, 822, 454),
    1902: (528, 454, 752, 682),
    1907: (752, 565, 950, 669),
    1910: (822, 351, 990, 455),
    1914: (950, 565, 1161, 711),
    1917: (330, 565, 528, 669),
    1924: (822, 236, 967, 351),
    1926: (119, 565, 330, 711),
    1954: (830, 455, 966, 565),
    1963: (752, 455, 830, 565),
    1964: (461, 454, 528, 565),
    1970: (330, 454, 461, 549),
    1975: [
        (537, 170),
        (537, 137),
        (620, 55),
        (657, 55),
        (740, 137),
        (740, 170),
        (693, 170),
        (693, 200),
        (585, 200),
        (585, 170),
    ],
    1978: (979, 342, 1168, 565),
    1980: [
        (822, 236),
        (822, 208),
        (946, 208),
        (946, 124),
        (1123, 124),
        (1123, 342),
        (1043, 342),
        (1043, 236),
    ],
    1982: (112, 343, 330, 565),
    1987: [
        (152, 343),
        (152, 126),
        (332, 126),
        (332, 205),
        (457, 205),
        (457, 255),
        (331, 255),
        (331, 343),
    ],
}


def phases():
    mass = shp.Polygon()
    for year, outline in WINGS.items():
        wing = shp.box(*outline) if len(outline) == 4 else shp.Polygon(outline)
        mass = mass.union(wing)
        assert mass.geom_type == "Polygon", year
        uv = np.asarray(mass.simplify(0.1).exterior.coords[:-1]) - [119, 711]
        xy = uv @ np.array([[100.84, -183.25], [183.25, 100.84]]) / 1042 + [
            3372.02,
            -4581.66,
        ]
        pts = np.rint((xy - [3072, -5120]) * 10).astype("<i2")
        assert shp.Polygon(pts).is_valid
        yield year, pts


def records():
    for (year, points), end in zip(
        phases(), [*WINGS.keys()][1:] + [FINAL], strict=True
    ):
        # Reserve a distinct source kind. Keep OTI's shade across every handoff.
        rid = 130254 + 7 * year
        yield (
            struct.pack(
                "<4H2I2BH", year * 10, end * 10, year, len(points), rid, BIN, 5, 0, 11
            )
            + points.tobytes()
        )
