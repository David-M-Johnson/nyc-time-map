"""Audit every displayed year, counting additions and exits as well as net changes."""

import json, math
from collections import Counter
from visibility import DIR, masks, read_tile


def audit():
    index = json.loads((DIR / "index.json").read_text())
    starts, ends, streets = Counter(), Counter(), Counter()
    pigment = Counter()
    groupStarts, groupEnds = Counter(), Counter()
    limits = masks()
    today = 0
    finalAdd = finalExit = 0
    for k in index["tiles"]:
        cuts = limits.get(k, {})
        for i, ((start, stop, kind, _), _) in enumerate(read_tile(k)):
            end, current = cuts.get(i, (stop, kind == 2))
            if kind == 4:
                if end > start:
                    pigment[(start + 9) // 10] += 1
                    pigment[(end + 9) // 10] -= 1
                    groupStarts[(start + 9) // 10] += 1
                    groupEnds[(end + 9) // 10] += 1
                continue
            today += current
            was = start <= 20250 < end
            finalAdd += bool(current and not was)
            finalExit += bool(was and not current)
            if end > start:
                starts[(start + 9) // 10] += 1
                ends[(end + 9) // 10] += 1
    base = DIR.parent / "reference"
    for k in json.loads((base / "index.json").read_text())["keys"]:
        for _, _, p, start, end in json.loads((base / (k + ".json")).read_text()):
            length = (
                sum(
                    math.hypot(p[i] - p[i - 2], p[i + 1] - p[i - 1])
                    for i in range(2, len(p), 2)
                )
                / 680
            )
            streets[start] += length
            streets[end] -= length
    rows = []
    count = sum(n for y, n in starts.items() if y < 1660) - sum(
        n for y, n in ends.items() if y < 1660
    )
    km = groups = 0
    for year in range(1660, 2027):
        previous = count
        count = count + starts[year] - ends[year] if year < 2026 else today
        km += streets[year]
        groups += pigment[year]
        rows.append(
            dict(
                year=year,
                roofs=count,
                buildingGroups=groups,
                groupsEntered=groupStarts[year],
                groupsExited=groupEnds[year],
                delta=count - previous,
                entered=starts[year] if year < 2026 else finalAdd,
                exited=ends[year] if year < 2026 else finalExit,
                streetKm=round(km, 1),
                streetDelta=round(streets[year], 1),
            )
        )
    return rows


def review_years(rows):
    """Surface large changes even if a later survey has similar total coverage."""
    return [
        row
        for row in rows
        if row["entered"] >= 30000
        or row["exited"] >= 15000
        or abs(row["delta"]) >= 30000
        or abs(row["streetDelta"]) >= 400
        or row["groupsEntered"] >= 5000
        or row["groupsExited"] >= 5000
    ]


if __name__ == "__main__":
    rows = audit()
    for row in review_years(rows):
        print(row)
    (DIR.parents[1] / "data/chronology.json").write_text(
        json.dumps(rows, indent=1) + "\n"
    )
