"""Extract district-scale observations from georeferenced sheets.

The print layer includes typography, relief, property divisions and roads.
Never classify dark marks as individual houses. Atlas ownership follows
the original cutlines, with later, more detailed sheets taking precedence.
"""

import json
from pathlib import Path

import cv2
import numpy as np

PUBLIC = Path(__file__).resolve().parents[1] / "public"
M = PUBLIC / "mosaic"
OUT = PUBLIC / "reference" / "district"
OUT.mkdir(exist_ok=True)
catalog = json.loads((M / "index.json").read_text())
sources = catalog["sources"]
# The 1811 proposal already has its own dashed layer. Its grid is not a survey.
keys = {
    k
    for k, r in sources.items()
    if r["kind"] in ("district", "regional") and k != "context-14721"
}


def dump(name, data):
    (OUT / (name + ".json")).write_text(json.dumps(data, separators=(",", ":")))


def extract(key):
    meta = sources[key]
    image = cv2.imread(str(PUBLIC / meta["src"][1:]), cv2.IMREAD_GRAYSCALE)
    # A local paper estimate removes sheet dyes and broad stains. Calibrate
    # contrast per scan, excluding the mount and very dark plate edges.
    paper = cv2.morphologyEx(
        image, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11))
    )
    dark = cv2.subtract(paper, image)
    amplitude = max(30, np.percentile(dark[dark > 6], 95))
    strength = np.clip((dark.astype("float32") - 5) / amplitude, 0, 1)
    # Preserve fine engraving on reduction. Keep a bounded texture size even
    # on maps of the whole county. Neutral white multiplies to unchanged land.
    scale = min(1, (3000 if key == "context-15264" else 2000) / max(image.shape))
    reduced = cv2.resize(
        strength, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA
    )
    out = np.rint(255 - 205 * reduced).astype("uint8")
    assert cv2.imwrite(str(OUT / (key + ".webp")), out, [cv2.IMWRITE_WEBP_QUALITY, 82])
    small = cv2.resize(out, None, fx=0.4, fy=0.4, interpolation=cv2.INTER_AREA)
    assert cv2.imwrite(
        str(OUT / (key + "-small.webp")), small, [cv2.IMWRITE_WEBP_QUALITY, 85]
    )
    return round(float(strength.mean()), 4)


def build():
    signal = {k: extract(k) for k in sorted(keys)}
    editions = []
    previous = None
    used = set()
    for year in catalog["years"]:
        if year < min(sources[k]["year"] for k in keys) or year >= 1898:
            continue
        patches = []
        for k, box, _, rings in json.loads((M / f"{year}.json").read_text()):
            if k not in keys:
                continue
            assert sources[k]["year"] <= year
            patches.append([k, sources[k]["rect"], box, rings])
            used.add(k)
        if patches != previous:
            dump(str(year), patches)
            editions.append(year)
            previous = patches
    assert used == keys
    print(editions, signal)
    manifest = {
        "years": editions,
        "sheets": {
            k: [sources[k]["name"], sources[k]["year"], sources[k]["url"]]
            for k in sorted(keys)
        },
    }
    dump("index", manifest)
    data = PUBLIC.parent / "data"
    (data / "district-index.json").write_bytes((OUT / "index.json").read_bytes())
    assert min(signal.values()) > 0
    audit = ["year,mosaicYear,districtYear,sheets"]
    for year in range(editions[0], 1898):
        original = max(y for y in catalog["years"] if y <= year)
        atlas = max(y for y in editions if y <= year)
        expected = [
            (k, r)
            for k, _, _, r in json.loads((M / f"{original}.json").read_text())
            if k in keys
        ]
        actual = [
            (k, r) for k, _, _, r in json.loads((OUT / f"{atlas}.json").read_text())
        ]
        assert actual == expected, year
        audit.append(
            f"{year},{original},{atlas}," + " ".join(sorted({k for k, _ in actual}))
        )
    (data / "district-audit.csv").write_text("\n".join(audit) + "\n")


if __name__ == "__main__":
    build()
