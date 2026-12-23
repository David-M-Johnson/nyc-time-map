"""Warp public survey sheets to the atlas grid, preserve source ink, publish a two-level pyramid."""

import sys, json
import numpy as np
import cv2
from acquire_city import SHEETS, CITY, ROOT, sheetfile, COUNTIES, countyfile, CACHE
import rasterio
from rasterio.warp import reproject, Resampling
from rasterio.transform import from_bounds
import shapefile

OUT = ROOT / "public" / "region"
OUT.mkdir(exist_ok=True)
SIZE = 2048
NX = 17
W = NX * 1024
X0 = -7 * SIZE
Y0 = -8 * SIZE
WATER = (157, 194, 197)
PAPER = (246, 235, 214)
EMPTY = (222, 223, 207)


def coords(lon, lat):
    return 700 + (lon + 74.010) * 57392, 770 - (lat - 40.707) * 75520.8


def pix(lon, lat):
    x, y = coords(lon, lat)
    return round((x - X0) / 2), round((y - Y0) / 2)


def grid(y, fill=None):
    path = CITY / f"{y}.rgb"
    mem = np.memmap(
        path, dtype=np.uint8, mode="r+" if fill is None else "w+", shape=(W, W, 3)
    )
    if fill is not None:
        mem[:] = fill
    return mem


def publish(year, mem, quality=79):
    folder = OUT / str(year)
    folder.mkdir(exist_ok=True)
    tiles = []
    preview = np.empty((NX * 128, NX * 128, 3), np.uint8)
    for j in range(NX):
        for i in range(NX):
            tile = mem[j * 1024 : (j + 1) * 1024, i * 1024 : (i + 1) * 1024]
            preview[j * 128 : (j + 1) * 128, i * 128 : (i + 1) * 128] = cv2.resize(
                tile, (128, 128), interpolation=cv2.INTER_AREA
            )
            if np.array_equal(tile.max(axis=(0, 1)), tile.min(axis=(0, 1))):
                continue
            name = f"{i - 7}_{j - 8}"
            tiles.append(name)
            assert cv2.imwrite(
                str(folder / f"{name}.webp"),
                tile[:, :, ::-1],
                [cv2.IMWRITE_WEBP_QUALITY, quality],
            )
    cv2.imwrite(
        str(OUT / f"{year}.webp"), preview[:, :, ::-1], [cv2.IMWRITE_WEBP_QUALITY, 88]
    )
    (folder / "tiles.json").write_text(json.dumps(tiles))
    print(year, len(tiles), flush=True)


def survey(year):
    mem = grid(year, EMPTY)
    # True neatlines, not the scanned paper margins, control every join.
    for sheet in SHEETS[str(year)]:
        west, south, east, north = sheet["bounds"]
        x, y = pix(west, north)
        r, b = pix(east, south)
        x, y, r, b = max(x, 0), max(y, 0), min(r, W), min(b, W)
        if r <= x or b <= y:
            continue
        extent = (
            (-700 + X0 + x * 2) / 57392 - 74.010,
            40.707 - (Y0 + b * 2 - 770) / 75520.8,
            (-700 + X0 + r * 2) / 57392 - 74.010,
            40.707 - (Y0 + y * 2 - 770) / 75520.8,
        )
        affine = from_bounds(*extent, r - x, b - y)
        raw = np.empty((3, b - y, r - x), np.uint8)
        with rasterio.open(sheetfile(sheet["key"])) as ds:
            reproject(
                rasterio.band(ds, [1, 2, 3]),
                raw,
                dst_transform=affine,
                dst_crs="EPSG:4326",
                resampling=Resampling.bilinear,
                warp_mem_limit=64,
            )
        mem[y:b, x:r] = raw.transpose(1, 2, 0)
        print(year, sheet["key"], flush=True)
    mem.flush()
    # Derive a lighter letterpress rendering from the original ink. Keep a separate
    # original mosaic for every sheet, so visitors can audit the interpretation.
    publish(str(year) + "-scan", mem, 81)
    grade(year, mem)


def grade(year, mem):
    from water import mask

    coast = mask(year)
    pigment = grid(str(year) + "-print", EMPTY)
    for y in range(0, W, 256):
        a = mem[y : y + 256]
        gray = cv2.cvtColor(a, cv2.COLOR_RGB2GRAY)
        ink = np.clip((224 - gray.astype("float32")) / 190, 0, 1)
        dark = (ink**1.25)[:, :, None]
        base = (
            np.array(PAPER, dtype="float32") * (1 - dark)
            + np.array([140, 79, 55], dtype="float32") * dark
        )
        r, g, b = a.transpose(2, 0, 1).astype(np.int16)
        blue = (b > r + 12) & (g > r + 6)
        green = (g > r + 9) & (g > b + 8)
        if year == 1947:
            blue |= (g > r + 15) & (b > r + 2)
        if year == 1898:
            blue |= (g > r + 10) & (b > r - 22)
        green &= ~blue
        base[blue] = np.array(WATER) * 0.85 + a[blue] * 0.15
        base[green] = np.array([180, 182, 129]) * 0.85 + a[green] * 0.15
        # Keep shoreline linework and piers legible in the two monochrome quadrangles.
        if year in (1898, 1947):
            channel = coast[y : y + 256] > 0
            tone = (
                (1 - 0.56 * dark[channel])
                if year == 1947
                else (1 - 0.50 * dark[channel])
            )
            base[channel] = np.array(WATER) * tone + np.array([93, 66, 48]) * (1 - tone)
            if year == 1898:
                base[channel & (gray < 62)] = [165, 117, 87]
        base[(r == 222) & (g == 223) & (b == 207)] = EMPTY
        pigment[y : y + 256] = base
    publish(year, pigment)


def polyline(coords_):
    a = np.asarray(coords_)
    return np.rint(
        np.column_stack(
            (
                (700 + (a[:, 0] + 74.01) * 57392 - X0) / 2,
                (770 - (a[:, 1] - 40.707) * 75520.8 - Y0) / 2,
            )
        )
    ).astype(np.int32)


def collection(name):
    return json.loads((CACHE / name).read_bytes())["features"]


def polygons(f):
    g = f.get("geometry")
    if not g:
        return
    yield from (g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]])


def modern():
    mem = grid(2026, WATER)
    for f in collection("nycbound"):
        for p in polygons(f):
            rings = [polyline(r) for r in p]
            cv2.fillPoly(mem, rings, (222, 197, 164))
            cv2.polylines(mem, rings, True, (102, 93, 72), 1, cv2.LINE_AA)
    for f in collection("parksgeo"):
        for p in polygons(f):
            cv2.fillPoly(mem, [polyline(r) for r in p], (189, 193, 149))
    for code in COUNTIES.values():
        for feat in shapefile.Reader(
            str(CITY / f"{code}-roads.zip")
        ).iterShapeRecords():
            kind = feat.record.MTFCC
            if kind not in ("S1100", "S1200", "S1400", "S1630"):
                continue
            for ring in (
                feat.shape.parts and feat.shape.__geo_interface__["coordinates"]
                if len(feat.shape.parts) > 1
                else [feat.shape.points]
            ):
                p = polyline(ring)
                cv2.polylines(
                    mem,
                    [p],
                    False,
                    PAPER,
                    6 if kind in ("S1100", "S1200") else 3,
                    cv2.LINE_AA,
                )
    publish(2026, mem)


def census(year):
    mem = grid(year, WATER)
    for code in COUNTIES.values():
        reader = shapefile.Reader(str(countyfile(year, code)))
        for feat in reader.iterShapeRecords():
            if not feat.record.as_dict()["ALAND" + str(year)[2:]]:
                continue
            parts = list(feat.shape.parts) + [len(feat.shape.points)]
            rings = [polyline(feat.shape.points[i:j]) for i, j in zip(parts, parts[1:])]
            cv2.fillPoly(mem, rings, (219, 189, 157))
            cv2.polylines(mem, rings, True, PAPER, 3, cv2.LINE_AA)
    publish(year, mem)


if __name__ == "__main__":
    for y in map(int, sys.argv[1:] or [1898, 1947, 1967, 2000, 2010, 2026]):
        if y in (2000, 2010):
            census(y)
        elif y == 2026:
            modern()
        elif y < 0:
            grade(-y, grid(-y))
        else:
            survey(y)
