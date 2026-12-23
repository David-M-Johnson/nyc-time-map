"""Build local fallbacks for NYC orthophotography from the public tile archive."""

import math
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path

import cv2
import numpy as np
import requests
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "cache/modern"
OUT = ROOT / "public/modern"
BASE = "https://tiles.arcgis.com/tiles/yG5s3afENB5iO9fj/arcgis/rest/services/"
NAMES = {
    1996: "Ortho_1996_Mosaic",
    2002: "NYC_Orthos_2001_2",
    2004: "NYC_Ortho_2004",
    2020: "NYC_Orthos_-_2020",
}
YEARS = [1996, *range(2002, 2025, 2)]


def url(year):
    return BASE + NAMES.get(year, "NYC_Orthos_" + str(year)) + "/MapServer"


def get(src, name):
    p = CACHE / name
    if not p.exists():
        r = requests.get(src, timeout=25)
        r.raise_for_status()
        p.write_bytes(r.content)
    return p.read_bytes()


def tile(z, lon, lat):
    return (
        int((lon + 180) / 360 * 2**z),
        int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) * 2 ** (z - 1)),
    )


def aerial(y):
    z = 11
    x0, y0 = tile(z, -74.26, 40.92)
    x1, y1 = tile(z, -73.69, 40.49)
    result = Image.new("RGBA", ((x1 - x0 + 1) * 256, (y1 - y0 + 1) * 256))
    for i in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            try:
                im = Image.open(
                    BytesIO(get(f"{url(y)}/tile/{z}/{i}/{x}", f"{y}-{z}-{i}-{x}"))
                ).convert("RGBA")
            except requests.HTTPError as e:
                if e.response.status_code in (404, 204):
                    continue
                raise
            result.paste(im, ((x - x0) * 256, (i - y0) * 256))
    if y == 2002:
        # The 2001–02 mosaic includes opaque white collars and one green
        # registration strip. Keep isolated highlights such as bright roofs.
        pixels = np.array(result)
        r, g, b = pixels[:, :, :3].astype("i").transpose(2, 0, 1)
        white = np.minimum(np.minimum(r, b), g) >= 245
        green = g - np.maximum(r, b) > 90
        _, labels, stats, _ = cv2.connectedComponentsWithStats(white.astype("B"))
        gaps = (white & (stats[labels, cv2.CC_STAT_AREA] >= 12)) | green
        pixels[gaps, 3] = 0
        result = Image.fromarray(pixels)
    result.save(OUT / f"{y}.webp", quality=90)
    print(y, result.size, x0, y0, flush=True)


if __name__ == "__main__":
    CACHE.mkdir(exist_ok=True, parents=True)
    OUT.mkdir(exist_ok=True, parents=True)
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(aerial, YEARS))
