"""Tint surveyed harbor channels where the historical paper lacks a blue separation.
Control points are digitized on sheet mosaic overviews and the detailed harbor inset.
The lines are color masks only. Keep original sheet ink and the unmodified scan layer.
"""

import numpy as np
import cv2
from regional import W, X0, Y0

# 870 x 870 overview. At small scales mask only broad open water.
west = [
    (496, 0),
    (483, 65),
    (463, 107),
    (436, 166),
    (422, 210),
    (401, 253),
    (390, 285),
    (354, 345),
    (346, 405),
    (343, 435),
    (307, 428),
    (261, 460),
    (228, 505),
    (218, 524),
    (276, 538),
    (287, 552),
    (286, 584),
    (315, 625),
    (265, 690),
    (239, 706),
    (211, 744),
    (160, 775),
    (116, 794),
    (102, 819),
]
east = [
    (528, 0),
    (501, 102),
    (472, 150),
    (460, 194),
    (431, 250),
    (398, 317),
    (386, 345),
    (376, 365),
    (375, 405),
    (365, 434),
    (373, 441),
    (391, 427),
    (394, 430),
    (382, 460),
    (362, 480),
    (372, 511),
    (390, 510),
    (340, 555),
    (331, 590),
    (343, 614),
    (380, 632),
    (406, 666),
    (373, 671),
    (392, 685),
    (478, 675),
    (523, 687),
    (478, 716),
    (517, 715),
    (565, 705),
    (657, 657),
    (712, 647),
    (870, 660),
]
river = [
    (390, 428),
    (421, 418),
    (431, 360),
    (462, 310),
    (485, 270),
    (491, 278),
    (449, 355),
    (431, 428),
    (398, 433),
]


# Detailed inset, origin (-896,-424) with four atlas units per pixel.
def harbor(year):
    if year == 1898:
        jersey = [
            (116, 0),
            (110, 90),
            (84, 148),
            (56, 208),
            (40, 271),
            (37, 340),
            (0, 369),
        ]
        manhattan = [
            (336, 0),
            (320, 98),
            (357, 103),
            (351, 151),
            (338, 197),
            (333, 228),
            (297, 335),
            (285, 348),
            (295, 352),
            (293, 373),
            (320, 406),
            (337, 418),
            (370, 411),
            (405, 394),
            (452, 357),
            (548, 279),
            (570, 256),
            (692, 239),
            (865, 215),
        ]
        brooklyn = [
            (865, 334),
            (839, 311),
            (761, 321),
            (638, 334),
            (604, 366),
            (566, 472),
            (528, 560),
        ]
    else:
        jersey = [
            (53, 0),
            (53, 106),
            (72, 121),
            (58, 209),
            (39, 231),
            (65, 276),
            (47, 345),
            (0, 365),
        ]
        manhattan = [
            (370, 0),
            (358, 87),
            (335, 205),
            (315, 277),
            (294, 345),
            (287, 366),
            (310, 394),
            (334, 410),
            (387, 398),
            (428, 373),
            (560, 274),
            (660, 259),
            (865, 230),
        ]
        brooklyn = [
            (865, 326),
            (823, 326),
            (743, 342),
            (643, 353),
            (624, 372),
            (601, 394),
            (565, 467),
            (531, 560),
        ]
    return jersey + [(0, 560)] + list(reversed(brooklyn)) + list(reversed(manhattan))


def mask(year):
    small = np.zeros((870, 870), np.uint8)
    cv2.fillPoly(small, [np.array(west + [(870, 819)] + east[::-1])], 1)
    cv2.fillPoly(small, [np.array(river)], 1)
    result = cv2.resize(small, (W, W), interpolation=cv2.INTER_NEAREST)
    x, y = (-896 - X0) // 2, (-424 - Y0) // 2
    crop = result[y : y + 1120, x : x + 1730]
    crop[:] = 0
    cv2.fillPoly(crop, [np.array(harbor(year)) * 2], 1)
    return result
