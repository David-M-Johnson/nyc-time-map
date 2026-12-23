"""Cache historical sheets and their NYPL Space/Time ground controls."""

from concurrent.futures import ThreadPoolExecutor
import sys, json
from acquire_city import CACHE, fetch
import cv2
import numpy as np
from regional import coords

HERE = CACHE / "vision"
HERE.mkdir(exist_ok=True)
INDEX = (
    "https://spacetime-nypl-org.s3.amazonaws.com/datasets/mapwarper/mapwarper.geojson"
)


def inventory():
    fetch((HERE / "warper", INDEX))
    return {
        f["properties"]["id"]: f
        for f in json.loads((HERE / "warper").read_text())["features"]
    }


def url(r):
    return (
        "https://digitalcollections.nypl.org/items/" + r["properties"]["data"]["uuid"]
    )


def get(f):
    p = f["properties"]
    image = str(p["data"]["imageId"])
    key = str(p["id"])
    file = HERE / (key + ".jpg")
    try:
        fetch(
            (HERE / (key + ".json"), f"https://iiif.nypl.org/iiif/2/{image}/info.json")
        )
        meta = json.loads((HERE / (key + ".json")).read_text())
        if key in ("15264", "14716", "15108", "15281", "16216"):
            fetch(
                (
                    file,
                    f"https://iiif.nypl.org/iiif/2/{image}/full/{meta['width'] // 2},/0/default.jpg",
                )
            )
        else:
            fetch((file, "https://images.nypl.org/index.php?id=" + image + "&t=v"))
        if cv2.imread(str(file)) is None:
            raise ValueError(key)
    except Exception as e:
        print("Unavailable", key, e, flush=True)


def sheet(f):
    key = str(f["properties"]["id"])
    meta = json.loads((HERE / (key + ".json")).read_text())
    im = cv2.imread(str(HERE / (key + ".jpg")))
    g = np.array(f["properties"]["data"]["gcps"])
    pts = g[:, :2] * [im.shape[1] / meta["width"], im.shape[0] / meta["height"]]
    target = np.column_stack(coords(g[:, 3], g[:, 2]))
    return im, pts, target


def list_set(fam, features):
    groups = {
        "manhattan": (7792, 7832, 1885),
        "bronx": (8625, 8645, 1887),
        "queens": (15640, 15703, 1907),
        "richmond": (15330, 15366, 1907),
    }
    if fam in groups:
        low, high, year = groups[fam]
        return sorted(
            k
            for k, f in features.items()
            if low <= k <= high
            and f["properties"]["validSince"] == year
            and len(f["properties"]["data"]["gcps"]) >= 4
        )
    if fam == "brooklynEarly":
        return sorted(
            k
            for k, f in features.items()
            if (
                7235 <= k <= 7267
                and f["properties"].get("validSince") == 1855
                or 7981 <= k <= 8017
                and k != 7983
                and f["properties"].get("validSince") == 1880
            )
            and len(f["properties"]["data"]["gcps"]) >= 4
        )
    if fam == "brooklyn":
        return list_set("brooklynEarly", features) + [
            k
            for k, f in features.items()
            if 8018 <= k <= 8059 and f["properties"]["validSince"] == 1886
        ]
    if fam == "early":
        return [16113, 14719, 28089, 14721, 15108, 14710, 27605, 15281]
    if fam == "test":
        return [8599, 8637, 15724, 15348, 9557, 8469, 15776, 7981]
    return [int(fam)]


if __name__ == "__main__":
    F = inventory()
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(get, [F[k] for fam in sys.argv[1:] for k in list_set(fam, F)]))
