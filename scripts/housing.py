"""NYCHA new construction replaces the earlier site, including open yards."""
from pathlib import Path
import json

import numpy as np
import shapely as shp
from shapely.geometry import shape

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data/nycha-sites.json"


def snapshot():
    import requests

    def get(resource):
        response = requests.get(
            "https://data.cityofnewyork.us/resource/" + resource, params={"$limit": 5000}, timeout=90
        )
        response.raise_for_status()
        return response.json()

    write_sites(get("phvi-damg.geojson"), get("evjd-dqpz.json"))


def write_sites(features, book):
    records = {r["tds_"]: r for r in book if r.get("tds_")}
    sites = []
    for feature in features["features"]:
        p = feature["properties"]
        row = records[p["tds_num"]]
        if row["development"] != p["developmen"] or (p["borough"] and row["borough"] != p["borough"]):
            raise ValueError(p)
        if row["type"] not in ("NEW CONST", "NEW CONST (ELD)"):
            continue
        sites.append(dict(id=p["tds_num"], name=row["development"], completed=row["completion_date"][:10],
                          geometry=feature["geometry"]))
    if not sites:
        raise ValueError("No new construction sites")
    SOURCE.write_text(json.dumps(dict(boundaries="https://data.cityofnewyork.us/d/phvi-damg",
        dates="https://data.cityofnewyork.us/d/evjd-dqpz", sites=sites), separators=(",", ":"))+"\n")


def cut_sites(rows, stop, ids, polygons, sites, boundaries, tree):
    # A survey is not a demolition record. Only stop displaying carried NYPL
    # outlines and property-map tint, never a municipal building or a later survey.
    local = np.flatnonzero(np.isin(rows[ids, 2], (1, 4)) & (rows[ids, 0] < stop[ids]))
    hits, owners = tree.query(polygons[local], predicate="intersects")
    candidates = local[hits]
    for owner in np.unique(owners):
        site = sites[owner]
        when = int(site["completed"][:4]) * 10
        selected = candidates[owners == owner]
        idx = ids[selected]
        valid = (rows[idx, 0] < when) & (when < stop[idx])
        g = polygons[selected[valid]]
        if not len(g):
            continue
        area = shp.area(g)
        covered = shp.area(shp.intersection(g, boundaries[owner]))
        take = (area > 0) & (covered > area / 2)
        retired = idx[valid][take]
        stop[retired] = when
        yield site, retired


def park_snapshot(features):
    # Acquisition is a display cutoff for older surveys, not a demolition date.
    sites = []
    for f in features:
        p = f["properties"]
        date = p.get("acquisitiondate")
        if not date or p.get("retired") or not f.get("geometry"):
            continue
        if p["typecategory"] not in ("Garden", "Playground", "Jointly Operated Playground",
                                     "Recreational Field/Courts") and p["gispropnum"] not in (
                                         "M144", "M270", "M033"):
            continue
        if int(date[:4]) < 1854:
            continue
        sites.append(dict(id=p["gispropnum"], name=p["signname"], completed=date[:10],
                          geometry=f["geometry"]))
    (ROOT/"data/park-sites.json").write_text(json.dumps(dict(
        source="https://data.cityofnewyork.us/d/enfh-gkve", completed="acquisitiondate",
        sites=sites), separators=(",", ":"))+"\n")


def retire(rows, boxes, counts, parts, stop, source=SOURCE):
    from visibility import strips

    sites = json.loads(source.read_text())["sites"]
    boundaries = [shp.make_valid(shp.transform(shape(s["geometry"]),
        lambda xy: (xy - [-74.01, 40.707]) * [57392, -75520.8] + [700, 770])) for s in sites]
    tree = shp.STRtree(boundaries)
    before = stop.copy()
    audit = {}
    for left, ids, polygons, _ in strips(boxes, counts, parts):
        for site, retired in cut_sites(rows, stop, ids, polygons, sites, boundaries, tree):
            if len(retired):
                audit.setdefault(site["id"], []).extend(retired.tolist())
    report = []
    for s in sites:
        ids = np.asarray(audit.get(s["id"], []), dtype=int)
        ids = ids[stop[ids] == int(s["completed"][:4]) * 10]
        report.append(dict(name=s["name"], completed=s["completed"], shortened=len(ids),
                           hiddenIn2025=int(np.sum(before[ids] > 20250))))
    source.with_name(source.name.replace("-sites", "-review")).write_text(json.dumps(report, indent=2)+"\n")
    print(source.stem, "display intervals shortened", int(np.sum(stop < before)), flush=True)


if __name__ == "__main__":
    snapshot()
