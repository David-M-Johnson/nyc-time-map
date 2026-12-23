"""Fetch reviewed USGS quadrangles, NYPL observations and New York City records once."""

import json, sys, requests, gzip, concurrent.futures
from sources import CACHE, ROOT, CENSUS

CITY = CACHE / "city"
CITY.mkdir(exist_ok=True, parents=True)
SHEETS = json.loads((ROOT / "data/sheets.json").read_text())
COUNTIES = {
    "Manhattan": "061",
    "Brooklyn": "047",
    "Queens": "081",
    "Bronx": "005",
    "Staten Island": "085",
}
BI = "https://spacetime-nypl-org.s3.amazonaws.com/datasets/building-inspector/building-inspector.geojson"
NYC = "https://data.cityofnewyork.us/resource/"


def fetch(spec):
    file, url = spec
    if file.exists():
        return
    with requests.get(url, stream=True, timeout=105) as r:
        r.raise_for_status()
        tmp = file.with_suffix(file.suffix + ".part")
        with tmp.open("wb") as f:
            for b in r.iter_content(262144):
                f.write(b)
        tmp.replace(file)
    print(file.name, flush=True)


def sheetfile(i):
    return {370: CACHE / "us1898", 88: CACHE / "1947.tif", 92: CACHE / "1967.tif"}.get(
        i, CITY / f"{i}.tif"
    )


def countyfile(y, code):
    return CACHE / f"{y}.zip" if code == "061" else CITY / f"{code}-{y}.zip"


def archives():
    jobs = [
        (CACHE / "bi-full.geojson", BI),
        (CACHE / "nycbound", NYC + "gthc-hcne.geojson?$limit=20"),
    ]
    jobs.append((CACHE / "parksgeo", NYC + "enfh-gkve.geojson?$limit=10000"))
    for code in COUNTIES.values():
        jobs.append(
            (
                CITY / f"{code}-roads.zip",
                f"https://www2.census.gov/geo/tiger/TIGER2025/ROADS/tl_2025_36{code}_roads.zip",
            )
        )
    for year in [2000, 2010]:
        for code in COUNTIES.values():
            jobs.append(
                (
                    countyfile(year, code),
                    f"{CENSUS}{year}/tl_2010_36{code}_tabblock{year % 100:02}.zip",
                )
            )
    for group in SHEETS.values():
        for item in group:
            jobs.append((sheetfile(item["key"]), item["url"]))
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        results = [pool.submit(fetch, spec) for spec in jobs]
        failed = [str(r.exception()) for r in results if r.exception()]
        if failed:
            raise RuntimeError(failed)


def inventory(name, dataset, select, limit=30000):
    # Keyset pagination over a stable ordered identifier, never silently truncate a page.
    last = 0
    total = 0
    page = 0
    while True:
        path = CITY / f"{name}-{page:03}.json.gz"
        if path.exists():
            with gzip.open(path) as f:
                rows = json.load(f)
        else:
            r = requests.get(
                NYC + dataset + ".json",
                params={
                    "$select": "objectid," + select,
                    "$order": "objectid",
                    "$limit": limit,
                    "$where": f"objectid>{last}",
                },
                timeout=150,
            )
            r.raise_for_status()
            rows = r.json()
            with gzip.open(path.with_suffix(".tmp"), "wb", compresslevel=2) as f:
                f.write(r.content)
            path.with_suffix(".tmp").replace(path)
        if not rows:
            break
        assert int(rows[0]["objectid"]) > last
        total += len(rows)
        last = int(rows[-1]["objectid"])
        page += 1
        print(name, page, total, last, flush=True)
        if len(rows) < limit:
            break
    (CITY / f"{name}-total.json").write_text(json.dumps(dict(rows=total, pages=page)))


if __name__ == "__main__":
    jobs = sys.argv[1:] or ["archives", "demolished", "standing"]
    for name in jobs:
        if name == "archives":
            archives()
        elif name == "standing":
            inventory(name, "5zhs-2jue", "bin,construction_year,the_geom,feature_code")
        elif name == "demolished":
            inventory(
                name,
                "ipkp-snf6",
                "bin,construction_year,demolition_year,the_geom,last_status_type",
            )


def building_inventory():
    """Keep derived pages and partitions tied to the same verified snapshot."""
    pointer = CACHE / "inventory.json"
    if not pointer.exists():
        return CITY
    version = json.loads(pointer.read_text())
    release = CACHE / f"release-{int(version['footprints'])}-{int(version['demolitions'])}"
    verified = json.loads((release / "verified.json").read_text())
    assert all(verified[k]["updated"] == v for k, v in version.items())
    return release
