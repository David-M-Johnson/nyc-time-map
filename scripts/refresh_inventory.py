"""Stage an isolated city release. Reuse pages only within one metadata version."""

import gzip
import json
from concurrent.futures import ThreadPoolExecutor
import argparse
import requests
from requests.adapters import HTTPAdapter, Retry
from check_sources import ROOT, version


def load(select=False):
    names = ["footprints", "demolitions"]
    sources = {n: version(n) for n in names}
    folder = (
        ROOT
        / "cache"
        / ("release-" + "-".join(str(s["updated"]) for s in sources.values()))
    )
    folder.mkdir(exist_ok=True)
    jobs = []
    for name, prefix, fields in [
        (
            "footprints",
            "standing",
            "bin,construction_year,the_geom,feature_code,mappluto_bbl,name,last_edited_date,last_status_type",
        ),
        (
            "demolitions",
            "demolished",
            "bin,construction_year,demolition_year,the_geom,last_status_type",
        ),
    ]:
        url = "https://data.cityofnewyork.us/resource/" + sources[name]["id"] + ".json"
        r = requests.get(url, params={"$select": "count(*),max(objectid)"}, timeout=60)
        r.raise_for_status()
        summary = r.json()[0]
        sources[name]["rows"] = int(summary["count"])
        sources[name]["prefix"] = prefix
        for i in range((int(summary["max_objectid"]) + 29999) // 30000):
            jobs.append((url, prefix, fields, i))

    def page(job):
        url, prefix, fields, i = job
        p = folder / f"{prefix}-{i:03}.json.gz"
        if not p.exists():
            with requests.Session() as client:
                client.mount(
                    "https://",
                    HTTPAdapter(
                        max_retries=Retry(
                            total=3,
                            backoff_factor=2,
                            status_forcelist=[429, 502, 503, 504],
                        )
                    ),
                )
                r = client.get(
                    url,
                    params={
                        "$select": "objectid," + fields,
                        "$order": "objectid",
                        "$where": f"objectid>{30000 * i} and objectid<={30000 * (i + 1)}",
                        "$limit": 30000,
                    },
                    timeout=180,
                )
                r.raise_for_status()
                rows = r.json()
                tmp = p.with_suffix(".part")
                tmp.write_bytes(gzip.compress(r.content, compresslevel=2))
                tmp.replace(p)
        else:
            rows = json.load(gzip.open(p))
        ids = [int(x["objectid"]) for x in rows]
        assert ids == sorted(set(ids)) and all(
            30000 * i < k <= 30000 * (i + 1) for k in ids
        )
        print(p.name, len(ids), flush=True)
        return prefix, len(ids)

    with ThreadPoolExecutor(3) as pool:
        counts = list(pool.map(page, jobs))
    for n, item in sources.items():
        assert item["rows"] == sum(
            c for prefix, c in counts if prefix == item["prefix"]
        )
        assert version(n)["updated"] == item["updated"], (
            "Publication changed during download"
        )
    (folder / "verified.json").write_text(json.dumps(sources, indent=2))
    if select:
        undated = []
        for i, page in enumerate(sorted(folder.glob("standing-*.json.gz"))):
            rows = json.load(gzip.open(page))
            undated.extend(
                [
                    {k: v for k, v in r.items() if k != "the_geom"}
                    for r in rows
                    if not int(float(r.get("construction_year") or 0))
                ]
            )
            site = [
                {k: r[k] for k in ("bin", "mappluto_bbl", "name") if k in r}
                for r in rows
            ]
            (folder / f"site-{i:02}.json.gz").write_bytes(
                gzip.compress(json.dumps(site).encode(), compresslevel=2)
            )
        (folder / "undated.json").write_text(json.dumps(undated))
        for item in sources.values():
            (folder / (item["prefix"] + "-total.json")).write_text(
                json.dumps(
                    {
                        "rows": item["rows"],
                        "pages": sum(p == item["prefix"] for p, _ in counts),
                    }
                )
            )
        pointer = ROOT / "cache/inventory.json"
        tmp = pointer.with_suffix(".tmp")
        tmp.write_text(json.dumps({n: item["updated"] for n, item in sources.items()}))
        tmp.replace(pointer)
    print(folder)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--select",
        action="store_true",
        help="Select verified inputs for the next full rebuild",
    )
    load(parser.parse_args().select)
