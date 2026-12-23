"""Reproject USGS GeoPDF quadrangles and cloud-screened Landsat scenes into the atlas frame."""

import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import rasterio
import requests
import shapely as sh
from modern import CACHE, OUT, get
from PIL import Image
from rasterio.transform import from_bounds
from rasterio.warp import Resampling, reproject


def quad(record):
    b = record["boundingBox"]
    x, y = b["minX"], b["minY"]
    date = record["publicationDate"]
    name = f"topo-{date[:4]}-{x}-{y}"
    url = record["downloadURL"]
    pdf = CACHE / Path(url).name
    if not pdf.exists():
        get(url, pdf.name)
    tif = CACHE / (name + ".tif")
    if not tif.exists():
        with open(CACHE / (name + ".log"), "w") as log:
            subprocess.run(
                [
                    "gdalwarp",
                    "-q",
                    "-t_srs",
                    "EPSG:4326",
                    "-te",
                    str(x),
                    str(y),
                    str(b["maxX"]),
                    str(b["maxY"]),
                    "-ts",
                    "2000",
                    "2640",
                    "-r",
                    "bilinear",
                    str(pdf),
                    str(tif),
                ],
                check=True,
                stderr=log,
            )
    im = Image.open(tif).convert("RGB")
    assert np.asarray(im).std() > 5
    im.save(OUT / (name + ".webp"), quality=87)
    im.resize((400, 528), Image.Resampling.LANCZOS).save(
        OUT / (name + "-small.webp"), quality=85
    )
    print(name, flush=True)
    return [name, record["title"], date, url, x, y]


def topo():
    records = json.loads(
        get(
            "https://tnmaccess.nationalmap.gov/api/v1/products?datasets=US+Topo&bbox=-74.26,40.49,-73.69,40.92&max=300",
            "topo.json",
        )
    )["items"]
    # Include adjacent quadrangles where narrow slivers of city land cross the neatline.
    keep = {
        40.375: [-74.375, -74.25, -74.125, -74],
        40.5: [-74.375, -74.25, -74.125, -74, -73.875, -73.75],
        40.625: [-74.25, -74.125, -74, -73.875, -73.75],
        40.75: [-74.125, -74, -73.875, -73.75],
        40.875: [-74, -73.875],
    }
    picks = [
        i
        for i in records
        if i["boundingBox"]["minX"] in keep.get(i["boundingBox"]["minY"], [])
        and i["publicationDate"][:4] in ["2010", "2011", "2012", "2023"]
    ]
    with ThreadPoolExecutor(4) as pool:
        rows = list(pool.map(quad, picks))
    clip = json.loads((OUT.parent / "reference/index.json").read_text())["clip"]
    city = sh.symmetric_difference_all(
        [sh.Polygon(np.array(a).reshape(-1, 2)).buffer(0) for a in clip]
    )
    for entry in rows:
        a, b = entry[-2:]
        l = 700 + (a + 74.01) * 57392
        bottom = 770 + (40.707 - b) * 75520.8
        piece = city & sh.box(l, bottom - 0.125 * 75520.8, l + 0.125 * 57392, bottom)
        anchor = sh.maximum_inscribed_circle(piece, tolerance=2)
        rings = [
            np.array(r.coords).ravel().round(2).tolist()
            for poly in sh.get_parts(piece)
            for r in sh.get_rings(poly)
        ]
        entry.extend([rings, [*anchor.coords[0], anchor.length]])
    for recent in [True, False]:
        group = [item for item in rows if item[2].startswith("2023") == recent]
        assert len(group) == len({tuple(item[4:6]) for item in group}) == 21
    (OUT / "topo.json").write_text(json.dumps(rows))


def reflectance(f, band):
    filename = f["id"] + "-" + band + ".tif"
    if not (CACHE / filename).exists():
        r = requests.get(
            "https://planetarycomputer.microsoft.com/api/sas/v1/sign",
            params={"href": f["assets"][band]["href"]},
            timeout=30,
        )
        r.raise_for_status()
        response = requests.get(r.json()["href"], timeout=120)
        if not response.ok:
            raise ValueError(response.status_code)
        (CACHE / filename).write_bytes(response.content)
    with rasterio.open(CACHE / filename) as src:
        a = np.zeros((1680, 1680), np.uint16)
        reproject(
            rasterio.band(src, 1),
            a,
            dst_transform=from_bounds(-74.27, 40.48, -73.68, 40.93, 1680, 1680),
            dst_crs="EPSG:4326",
            resampling=Resampling.bilinear,
        )
    return a * np.float32(0.0000275) - np.float32(0.2)


def grade(rgb, nir):
    """Scene-relative display stretch, using only bands from one acquisition."""

    def ramp(t):
        t = np.clip(t, 0, 1)
        return t * t * (3 - 2 * t)

    def mix(a, b, weight):
        return a + (b - a) * weight[:, :, None]

    red, green, blue = rgb.transpose(2, 0, 1)
    ndvi = (nir - red) / np.maximum(nir + red, 0.005)
    # Water absorbs near infrared. Require a green response as well to
    # avoid giving every building shadow the harbor palette.
    water = ramp((0.053 - nir) / 0.033) * ramp((green - nir + 0.007) / 0.021)
    land = nir > 0.07
    low, high = np.percentile(ndvi[land], [38, 95])
    leaves = ramp((ndvi - low) / (high - low)) * ramp((nir - 0.045) / 0.065)
    # Match midtones on low-vegetation pixels. Keep the color differences
    # between individual streets, rooftops, sand and soil.
    neutral = land & (ndvi < low)
    balance = np.median(rgb[neutral], axis=0)
    color = np.sqrt(np.maximum(rgb, 0) / balance) * 145
    lum = color @ np.array([0.25, 0.6, 0.15], dtype="f")
    tone = np.interp(
        lum, [0, 55, 105, 145, 210, 320, 530], [12, 35, 90, 151, 215, 244, 255]
    ).astype("f")
    city = (
        tone[:, :, None]
        + np.array([11, 3, -5], dtype="f")
        + 1.55 * (color - lum[:, :, None])
    )

    # Center the green and blue ranges on the same reference colors in
    # every season, retaining local brightness and spectral variation.
    leaf_light = 0.72 * lum + 0.28 * 330 * np.sqrt(np.maximum(nir, 0))
    plants = (
        np.array([78, 136, 74], dtype="f")
        + (leaf_light - np.median(leaf_light[leaves > 0.85]))[:, :, None]
    )
    plants += 0.35 * (color - lum[:, :, None])
    depth = green * 0.65 + red * 0.35
    center = np.median(depth[water > 0.9])
    offset = np.clip((depth - center) * 1420, -40, 70)[:, :, None]
    sea = np.array([24, 102, 131], dtype="f") + offset * np.array(
        [0.62, 1.15, 1], dtype="f"
    )
    sea += ((blue - red) - np.median((blue - red)[water > 0.9]))[:, :, None] * np.array(
        [-320, 60, 600], dtype="f"
    )
    return np.clip(mix(mix(city, plants, leaves), sea, water), 0, 255).astype("uint8")


def satellite(year):
    url = f"https://planetarycomputer.microsoft.com/api/stac/v1/search?collections=landsat-c2-l2&bbox=-74.25,40.5,-73.7,40.91&datetime={year}-01-01/{year}-12-31&limit=200"
    records = json.loads(get(url, f"landsat-{year}.json"))["features"]
    picks = sorted(
        [
            r
            for r in records
            if "_013032_" in r["id"]
            and (year == 2000 or "LE07" not in r["id"])
            and r["id"].endswith("T1")
        ],
        key=lambda r: r["properties"]["eo:cloud_cover"],
    )
    for f in picks[:5]:
        print(f["id"], f["properties"]["eo:cloud_cover"], flush=True)
        rgb = []
        for band in ["red", "green", "blue"]:
            a = reflectance(f, band)
            if (a == -0.2).mean() > 0.002:
                break
            rgb.append(a)
        if len(rgb) == 3:
            Image.fromarray(grade(np.stack(rgb, axis=2), reflectance(f, "nir08"))).save(
                OUT / f"sat-{year}.webp", quality=87
            )
            return [year, f["id"], f["properties"]["datetime"][:10]]
    raise ValueError(year)


if __name__ == "__main__":
    CACHE.mkdir(exist_ok=True, parents=True)
    OUT.mkdir(exist_ok=True, parents=True)
    if "topo" in sys.argv:
        topo()
    if "sat" in sys.argv:
        with ThreadPoolExecutor(3) as pool:
            rows = list(pool.map(satellite, [2000, 2010, 2020, 2025]))
        (OUT / "sat.json").write_text(json.dumps(rows))
