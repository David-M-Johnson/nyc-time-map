"""Reconcile BIN-level construction evidence before computing visibility.

Keep reported OTI years intact. The start field is a display decision. Store
the source, input year, and decision for independent checks and inspection.
"""

import csv, gzip, json, re, struct
from collections import Counter, defaultdict
from acquire_city import ROOT, CITY, building_inventory
from visibility import DIR
from evidence import inventory_year
import museum

DATA = ROOT / "data"
LANDMARKS = json.loads((DATA / "landmark-years.json").read_text())


def lpc_dates():
    groups = defaultdict(set)
    for f in CITY.glob("lpc-??.json.gz"):
        for row in json.load(gzip.open(f)):
            b = int(row.get("bin") or 0)
            if b % 1000000:
                groups[b].add(row.get("date_combo", ""))
    dates = {}
    for b, values in groups.items():
        if len(values) != 1:
            continue
        match = re.fullmatch(r"(\d{4})(?: - (\d{4}))?", next(iter(values)))
        if not match:
            continue
        lo = int(match[1])
        hi = int(match[2] or lo)
        if 1660 <= lo <= hi <= 2026 and hi - lo <= 6:
            dates[b] = hi
    return dates


def single_lots():
    with (CITY / "single-year.csv").open() as f:
        years = {
            int(float(r["bbl"])): int(float(r["yearbuilt"])) for r in csv.DictReader(f)
        }
    assert 500000 < len(years) < 1000000
    sites = {}
    for f in building_inventory().glob("site-??.json.gz"):
        for r in json.load(gzip.open(f)):
            lot = int(r.get("mappluto_bbl") or 0)
            if lot in years:
                sites[lot] = int(r.get("bin") or 0) if lot not in sites else 0
    return {
        b: years[lot]
        for lot, b in sites.items()
        if b % 1000000 and 1660 <= years[lot] <= 2026
    }


def observations():
    raw = json.loads((building_inventory() / "undated.json").read_text())
    assert 9000 < len(raw) < 50000
    return {
        (int(r["objectid"]), int(r["bin"])): int(r["last_edited_date"][:4])
        for r in raw
        if r.get("last_edited_date")
        and r.get("last_status_type")
        in {
            "Constructed",
            "Correction",
            "Geometry",
            "Alteration",
            "Initialization",
            "Merged",
            "Split",
        }
    }


def apply():
    lpc = lpc_dates()
    lots = single_lots()
    seen = observations()
    links = [
        json.loads(line) for line in (CITY / "matches.ndjson").read_text().splitlines()
    ]
    parents = {r[0]: r[2] for r in links if r[1] == 2}
    index = json.loads((DIR / "index.json").read_text())
    counts = Counter()
    decisions = {}
    for key in index["tiles"]:
        buf = (DIR / (key + ".bin")).read_bytes()
        i = 0
        while i < len(buf):
            s, e, y, n, r, b, t, _, w = struct.unpack_from("<4H2I2BH", buf, i)
            if t == 2:
                counts[b] += 1
            i += 20 + 4 * n

    invalid = set()
    for key in index["tiles"]:
        path = DIR / (key + ".bin")
        buf = bytearray(path.read_bytes())
        i = 0
        while i < len(buf):
            s, e, y, n, r, b, t, _, w = struct.unpack_from("<4H2I2BH", buf, i)
            if t == 5:
                assert key == museum.TILE
                del buf[i : i + 20 + 4 * n]
                continue
            if t == 2 and w not in (6, 7):
                prior = 10 * inventory_year(y)
                start, reason, source = prior, 0, y
                bound = seen.get((r, b), 2026)
                unique = counts[b] == 1 and b % 1000000
                if unique and str(b) in LANDMARKS:
                    source = museum.FINAL if b == museum.BIN else LANDMARKS[str(b)][0]
                    start, reason = source * 10, 11
                elif (
                    unique
                    and b in lpc
                    # A rounded pre-war estimate can be much later than the
                    # original building. Retain newer conflicting records
                    # where recent redevelopment may explain the difference.
                    and (
                        not y
                        or abs(lpc[b] - y) <= 10
                        or (y <= 1940 and y % 10 == 0 and lpc[b] < y)
                        or (y < 2018 and abs(lots.get(b, 0) - lpc[b]) <= 2)
                    )
                    and lpc[b] <= bound
                ):
                    source = lpc[b]
                    start, reason = source * 10, 8
                elif not y and unique and b in lots and lots[b] <= bound:
                    source = lots[b]
                    start, reason = (
                        source * 10,
                        9,
                    )
                elif not y and (r, b) in seen:
                    start, reason, source = bound * 10, 10, bound
                if reason:
                    decisions[r] = [b, y, prior, source, start, reason]
                struct.pack_into("<H", buf, i, start)
                struct.pack_into("<H", buf, i + 18, reason)
            i += 20 + 4 * n
        if key == museum.TILE:
            buf.extend(b"".join(museum.records()))
            count = 0
            i = 0
            while i < len(buf):
                count += 1
                i += 20 + 4 * struct.unpack_from("<H", buf, i + 6)[0]
            index["tiles"][key] = count
        path.write_bytes(buf)
    # A revised date can invalidate an inferred replacement. Keep the
    # observation open when its alleged successor already existed.
    for key in index["tiles"]:
        path = DIR / (key + ".bin")
        buf = bytearray(path.read_bytes())
        i = 0
        while i < len(buf):
            s, e, y, n, r, b, t, _, w = struct.unpack_from("<4H2I2BH", buf, i)
            if t == 1 and parents.get(r) in decisions:
                new = decisions[parents[r]][4]
                if new <= s:
                    assert w == 2
                    invalid.add(r)
                    struct.pack_into("<H", buf, i + 18, 0)
                    new = 65535
                struct.pack_into("<H", buf, i + 2, new)
            i += 20 + 4 * n
        path.write_bytes(buf)
    links = [item for item in links if item[0] not in invalid]
    index["counts"]["replacement"] -= len(invalid)
    index["counts"]["carried"] += len(invalid)
    for item in links:
        if item[1] == 2 and item[2] in decisions:
            item[5] = decisions[item[2]][4] / 10
    (CITY / "matches.ndjson").write_text(
        "".join(json.dumps(row) + "\n" for row in links)
    )
    index["counts"]["museumPhases"] = len(museum.WINGS)
    (DIR / "index.json").write_text(json.dumps(index, separators=(",", ":")))
    (DATA / "reconciled-dates.json").write_text(
        json.dumps(
            dict(
                columns=[
                    "bin",
                    "otiYear",
                    "priorStart10",
                    "evidenceYear",
                    "start10",
                    "reason",
                ],
                reasons={
                    8: "LPC completion",
                    9: "Single-building PLUTO estimate",
                    10: "OTI record by year",
                    11: "Documented site phase",
                },
                records=decisions,
            ),
            separators=(",", ":"),
        )
        + "\n"
    )
    print(Counter(d[-1] for d in decisions.values()), len(invalid), flush=True)


if __name__ == "__main__":
    apply()
