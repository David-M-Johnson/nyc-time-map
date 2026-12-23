"""Make small on-demand building histories. Never apply today's tax lot to an older occupant."""

import csv, gzip, json, re
from shapely import STRtree
from shapely.geometry import shape
from collections import Counter, defaultdict
from acquire_city import CITY, CACHE, ROOT, building_inventory

OUT = ROOT / "public/stories"
OUT.mkdir(exist_ok=True)


def rows(key):
    for f in sorted((building_inventory() if key == "site" else CITY).glob(key + "-??.json.gz")):
        with gzip.open(f) as file:
            yield from json.load(file)


def clean(value):
    text = " ".join(str(value or "").split())
    if text.lower() in (
        "0",
        "unknown",
        "not determined",
        "none",
        "n/a",
        "null",
        "not applicable",
        "undetermined",
        "-",
    ):
        return ""
    return text


def publish(name, records, shards):
    for i in range(shards):
        (OUT / f"{name}-{i}.json").write_text(
            json.dumps(records[i], separators=(",", ":"), ensure_ascii=False)
        )
    print(name, sum(map(len, records.values())), flush=True)


def nypl():
    info = {}
    for ft in json.load(open(CACHE / "perris.geojson"))["features"]:
        p = ft["properties"]
        d = p["data"]
        a = d.get("address") or {}
        address = (
            " ".join(filter(None, [clean(a.get("number")), clean(a.get("street"))]))
            if a.get("street")
            else ""
        )
        info[int(p["id"])] = [
            clean(p.get("name")),
            address,
            clean(d.get("useSubtype")) or clean(d.get("useType")),
            clean(d.get("materials")),
        ]
    by_target = defaultdict(list)
    for line in (CITY / "matches.ndjson").read_text().splitlines():
        old, kind, target, how, ratio, stop = json.loads(line)
        if kind == 1 and how == "reobserved" and old in info:
            by_target[target].append(old)
    records = defaultdict(dict)
    sheets = defaultdict(list)
    for ft in json.load(open(CACHE / "bi-full.geojson"))["features"]:
        p = ft["properties"]
        if p["type"] == "st:Building":
            sheets[p["data"]["sheetId"], p["validSince"]].append(ft)
    # A same-sheet map label must be inside exactly one footprint, with no rival labels.
    for items in sheets.values():
        polygons = [f for f in items if f["geometry"]["type"] == "Polygon"]
        tree = STRtree([shape(f["geometry"]) for f in polygons])
        labels = defaultdict(set)
        for ft in items:
            if ft["geometry"]["type"] != "Point":
                continue
            hits = tree.query(shape(ft["geometry"]), predicate="within")
            if len(hits) == 1:
                labels[hits[0]].add(clean(ft["properties"]["name"]))
        for i, ft in enumerate(polygons):
            rid = int(ft["properties"]["id"])
            if len(labels[i]) == 1:
                info[rid] = [next(iter(labels[i])), "", "", ""]
            elif len(by_target[rid]) == 1:
                prev = by_target[rid][0]
                info[rid] = [*info[prev], prev]
    for rid, row in info.items():
        if any(row):
            records[rid % 64][rid] = row
    publish("library", records, 64)


def city():
    landmarks = defaultdict(list)
    for r in rows("lpc"):
        if r.get("bin", "").isdigit():
            landmarks[int(r["bin"])].append(
                [
                    clean(r.get(key))
                    for key in (
                        "build_nme",
                        "des_addres",
                        "use_orig",
                        "arch_build",
                        "build_type",
                        "date_combo",
                        "style_prim",
                    )
                ]
            )
    lots = {}
    for r in rows("lot"):
        if r.get("bbl"):
            lots[int(float(r["bbl"]))] = [
                clean(r.get("address")).title(),
                int(r.get("landuse") or 0),
                int(r.get("numbldgs") or 0),
                clean(r.get("bldgclass")),
            ]
    records = defaultdict(dict)
    totals = Counter()
    ambiguous = set()
    for r in rows("site"):
        bid = int(r.get("bin") or 0)
        if bid % 1000000 == 0 or bid in ambiguous:
            continue
        lot = lots.get(int(r.get("mappluto_bbl") or 0), ["", 0, 0, ""])
        name = clean(r.get("name"))
        if not re.search("[a-zA-Z]{2}", name):
            name = ""
        row = [name, *lot]
        if len(landmarks.get(bid, [])) == 1:
            row.extend(landmarks[bid][0])
        if not any(row):
            continue
        group = records[bid % 256]
        if bid in group and group[bid] != row:
            del group[bid]
            ambiguous.add(bid)
            continue
        group[bid] = row
    for group in records.values():
        for bid, r in group.items():
            totals["lot"] += bool(r[2])
            totals["landmark"] += len(r) > 5
            totals["credits"] += len(r) > 5 and bool(r[8])
    # Keep contradictory dates with the existing on-demand story. Never
    # attach an exception solely by address or via an ambiguous BIN.
    evidence = defaultdict(dict)
    with (ROOT / "data/date-review.csv").open() as f:
        for row in csv.DictReader(f):
            source = row["comparison"]
            if source in ("PLUTO", "LPC"):
                evidence[int(row["bin"])][source] = int(row["comparisonYear"])
    for b, _, _, source, _, why in json.loads(
        (ROOT / "data/reconciled-dates.json").read_text()
    )["records"].values():
        if why == 9:
            evidence[b]["lotYear"] = source
    for bid, details in evidence.items():
        group = records[bid % 256]
        if bid % 1000000 and bid in group:
            row = group[bid]
            row.extend([""] * (12 - len(row)))
            row.append(details)
    print(totals)
    publish("city", records, 256)


if __name__ == "__main__":
    nypl()
    city()
