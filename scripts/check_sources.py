"""Compare upstream editions without mixing new pages into the reviewed cache."""

import argparse
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "data/source-versions.json"
CITY = {
    "footprints": "5zhs-2jue",
    "demolitions": "ipkp-snf6",
    "landmarks": "gpmc-yuvp",
    "tax lots": "64uk-42ks",
    "parks": "enfh-gkve",
}
ARCHIVES = {
    "mapwarper": "vision/warper",
    "building-inspector": "bi-full.geojson",
}


def version(name):
    if name in CITY:
        dataset = CITY[name]
        url = "https://data.cityofnewyork.us/api/views/" + dataset + ".json"
        response = requests.get(url, timeout=35)
        response.raise_for_status()
        item = response.json()
        assert item["id"] == dataset
        return dict(id=dataset, updated=item["rowsUpdatedAt"])
    url = f"https://spacetime-nypl-org.s3.amazonaws.com/datasets/{name}/{name}.geojson"
    response = requests.head(url, timeout=30)
    response.raise_for_status()
    return dict(
        etag=response.headers["ETag"], bytes=int(response.headers["Content-Length"])
    )


def check(accept=False):
    before = json.loads(BASELINE.read_text()) if BASELINE.exists() else {}
    current = {}
    with ThreadPoolExecutor(4) as pool:
        results = {name: pool.submit(version, name) for name in [*CITY, *ARCHIVES]}
        for name, job in results.items():
            try:
                current[name] = job.result()
            except Exception as error:
                print(name, "unverified", error)
    if len(current) != len(results):
        return 2
    changed = [k for k, v in current.items() if before.get(k) != v]
    for name in changed:
        print(name, before.get(name), "->", current[name])
    # Both NYPL export endpoints use 8 MiB multipart tags. A new export or
    # a different part layout requires checking the local input again.
    for name, path in ARCHIVES.items():
        parts = []
        with (ROOT / "cache" / path).open("rb") as f:
            while chunk := f.read(8 * 1024 * 1024):
                parts.append(hashlib.md5(chunk, usedforsecurity=False).digest())
        tag = hashlib.md5(b"".join(parts), usedforsecurity=False).hexdigest()
        if current[name]["etag"].strip('"') != f"{tag}-{len(parts)}":
            print("Refresh the NYPL archive and rebuild", name)
            return 1
    pointer = ROOT / "cache/inventory.json"
    selected = json.loads(pointer.read_text()) if pointer.exists() else {}
    if any(
        selected.get(n) != current[n]["updated"] for n in ("footprints", "demolitions")
    ):
        print(
            "Select a fresh building snapshot with scripts/refresh_inventory.py --select"
        )
        return 1
    if accept:
        BASELINE.write_text(json.dumps(current, indent=2) + "\n")
        return 0
    if changed:
        print("Review the changed sources in a clean cache before releasing.")
        return 1
    print("Seven upstream editions match the reviewed metadata.")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--accept-reviewed", action="store_true")
    raise SystemExit(check(parser.parse_args().accept_reviewed))
