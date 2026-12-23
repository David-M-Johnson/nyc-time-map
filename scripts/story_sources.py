"""Fetch just the columns needed for building descriptions, two streams at most."""

from acquire_city import CITY, NYC
from concurrent.futures import ThreadPoolExecutor
import requests, gzip, json
from requests.adapters import HTTPAdapter, Retry

DATA = {
    "lpc": (
        "gpmc-yuvp",
        "bin,build_nme,des_addres,use_orig,arch_build,build_type,date_combo,style_prim",
        ":id",
    ),
    "lot": ("64uk-42ks", "bbl,address,bldgclass,landuse,numbldgs", "bbl"),
    "site": ("5zhs-2jue", "bin,mappluto_bbl,name", "objectid"),
}


def download(key):
    code, fields, order = DATA[key]
    client = requests.Session()
    client.mount(
        "https://",
        HTTPAdapter(
            max_retries=Retry(
                total=2, backoff_factor=2, status_forcelist=[429, 502, 503, 504]
            )
        ),
    )
    for i in range(50):
        path = CITY / f"{key}-{i:02}.json.gz"
        if path.exists():
            with gzip.open(path) as f:
                rows = json.load(f)
        else:
            r = client.get(
                NYC + code + ".json",
                params={
                    "$select": fields,
                    "$limit": 50000,
                    "$order": order,
                    "$offset": i * 50000,
                },
                timeout=150,
            )
            r.raise_for_status()
            rows = r.json()
            with gzip.open(path.with_suffix(".tmp"), "wb", compresslevel=2) as f:
                f.write(r.content)
            path.with_suffix(".tmp").replace(path)
        print(key, i, len(rows), flush=True)
        if len(rows) < 50000:
            return
    raise RuntimeError("Unexpected record count")


if __name__ == "__main__":
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(download, DATA))
