"""Acquire a digitization matching each map's actual ground-control image canvas."""

from concurrent.futures import ThreadPoolExecutor
import json
import cv2
from PIL import Image
from acquire_city import ROOT, fetch
from atlas_scans import HERE, inventory, get, sheet

CORRECTED = HERE / "iiif"
WIDER = (
    14721,
    12809,
    27592,
    27588,
    17065,
    17066,
    16147,
    16216,
    27053,
    17075,
    17076,
    8331,
)


def butler_west(key):
    # The two western quarters are in the image archive but lack Warper IDs.
    return HERE / f"butler-{key}.jpg", f"https://images.nypl.org/index.php?id={key}&t=v"


def corrected(f):
    key = f["properties"]["id"]
    meta = json.loads((HERE / f"{key}.json").read_text())
    with Image.open(HERE / f"{key}.jpg") as scan:
        if abs(scan.height / scan.width * meta["width"] / meta["height"] - 1) < 0.002:
            return
    return CORRECTED / f"{key}.jpg"


def registered_scan(f):
    im, src, dst = sheet(f)
    path = corrected(f)
    if not path:
        return im, src, dst
    raw = cv2.imread(str(path))
    if raw is None:
        raise FileNotFoundError(f"Run mosaic_images.py to fetch {path}")
    return raw, src * ([raw.shape[1] / im.shape[1], raw.shape[0] / im.shape[0]]), dst


def acquire(f):
    key = f["properties"]["id"]
    image = f["properties"]["data"]["imageId"]
    # The two controls share one 2560px scan frame. Keep those inputs
    # stable across empty-cache rebuilds.
    if key in WIDER and key not in (27592, 27588, 17065, 17066, 14721, 16216):
        fetch((HERE / f"{key}.json", f"https://iiif.nypl.org/iiif/2/{image}/info.json"))
        path = HERE / f"{key}.jpg"
        if path.exists():
            path = corrected(f)
    else:
        get(f)
        path = corrected(f)
    if not path:
        return
    meta = json.loads((HERE / f"{key}.json").read_text())
    width = min(4600, meta["width"] // 2)
    fetch((path, f"https://iiif.nypl.org/iiif/2/{image}/full/{width},/0/default.jpg"))
    with Image.open(path) as scan:
        assert (
            abs(scan.height / scan.width * meta["width"] / meta["height"] - 1) < 0.002
        ), key


if __name__ == "__main__":
    CORRECTED.mkdir(exist_ok=True)
    features = inventory()
    keys = [p["id"] for p in json.loads((ROOT / "data/perris-plates.json").read_text())]
    keys.extend(
        int(k) for k in json.loads((ROOT / "public/atlas-sheets.json").read_text())
    )
    keys.extend(WIDER)
    for key in (5082499, 5082500):
        fetch(butler_west(key))
    with ThreadPoolExecutor(3) as pool:
        jobs = [pool.submit(acquire, features[k]) for k in keys]
        for k, job in zip(keys, jobs):
            if job.exception():
                print("Failed", k, job.exception(), flush=True)
        assert all(not job.exception() for job in jobs)
