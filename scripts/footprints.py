"""Pack actual dated outlines for small scales. No first-vertex density proxy."""

import json, struct
from collections import Counter, defaultdict
from pathlib import Path
from visibility import masks
from repair import rings
import numpy as np
import shapely as shp

DIR = Path(__file__).resolve().parents[1] / "public/evidence"


def survey_tones():
    """Carry an illustration shade through unambiguous NYPL redrawings only."""
    with (DIR.parents[1] / "cache/city/matches.ndjson").open() as matches:
        links = [
            (date, old, new)
            for old, kind, new, reason, _, date in map(json.loads, matches)
            if kind == 1 and reason == "reobserved"
        ]
    parents = Counter(new for _, _, new in links)
    tones = {}
    for _, old, new in sorted(links):
        if parents[new] == 1:
            tones[new] = tones.get(old, old % 3)
    return {rid: tone for rid, tone in tones.items() if tone != rid % 3}


def pack():
    out = DIR / "wide"
    out.mkdir(exist_ok=True)
    groups = defaultdict(list)
    source = json.loads((DIR / "index.json").read_text())
    tones = survey_tones()
    # Only the small subset of changed shades needs a detail lookup.
    source["surveyTones"] = [
        sorted(rid for rid, t in tones.items() if t == shade) for shade in range(3)
    ]
    for key, count in source["tiles"].items():
        x, y = map(int, key.split("_"))
        groups[f"{x // 4}_{y // 4}"].append((x, y, key, count))
    index = {}
    display = masks()
    bounds = {}
    for region, tiles in groups.items():
        data = bytearray()
        earliest = 65535
        for x, y, key, count in tiles:
            buf = (DIR / (key + ".bin")).read_bytes()
            # Deltas in the small-scale format use a coarser grid. Fall back
            # to exact coordinates if the quantized outline would cross itself.
            from visibility import read_tile

            shapes = [points.astype(np.int32) for _, points in read_tile(key)]
            lengths = np.array(list(map(len, shapes)))
            origins = np.repeat(np.array([a[0] for a in shapes]), lengths, axis=0)
            approximate = origins + np.rint((np.concatenate(shapes) - origins) / 5) * 5
            valid = shp.is_valid(rings(lengths.cumsum() - lengths, approximate))
            i = 0
            rows = []
            tile_start = 65535
            left = top = 32767
            right = bottom = -32768
            limits = display.get(key, {})
            for ordinal in range(count):
                born, end, _, n, rid = struct.unpack_from("<4HI", buf, i)
                end, today = limits.get(ordinal, (end, buf[i + 16] == 2))
                earliest = min(earliest, born)
                tile_start = min(tile_start, born)
                xy = struct.unpack_from("<" + "h" * (2 * n), buf, i + 20)
                kind = buf[i + 16]
                survey = (kind == 1 and 18520 <= born <= 18550) or kind == 4
                # Bit 6 selects the historic outline palette, independently
                # of bit 5, which controls the survey-year opacity ramp.
                pigment = 64 + tones.get(rid, rid % 3) if kind == 1 else rid % 7
                i += 20 + 4 * n
                left = min(left, *xy[::2])
                top = min(top, *xy[1::2])
                right = max(right, *xy[::2])
                bottom = max(bottom, *xy[1::2])
                # Store sub-metre deltas for small lots. Keep full vertices on large sites.
                small = (
                    valid[ordinal]
                    and n < 4096
                    and (
                        max(xy[::2]) - min(xy[::2]) < 600
                        and max(xy[1::2]) - min(xy[1::2]) < 600
                    )
                )
                if small:
                    body = struct.pack("<hh", *xy[:2]) + bytes(
                        128 + round((z - xy[j % 2]) / 5) for j, z in enumerate(xy[2:])
                    )
                else:
                    body = struct.pack("<" + "h" * (n * 2), *xy)
                rows.append(
                    (
                        born,
                        struct.pack(
                            "<HHB",
                            born,
                            end,
                            pigment
                            + (8 if small else 0)
                            + (16 if today else 0)
                            + (32 if survey else 0),
                        )
                        + struct.pack("<H", n)
                        + body,
                    )
                )
            assert i == len(buf)
            bounds[key] = [
                tile_start,
                (x * 10240 + left) / 10,
                (y * 10240 + top) / 10,
                (x * 10240 + right) / 10,
                (y * 10240 + bottom) / 10,
            ]
            rows.sort(key=lambda r: r[0])
            data.extend(struct.pack("<6hI", x, y, left, top, right, bottom, count))
            for _, row in rows:
                data.extend(row)
        (out / f"{region}.bin").write_bytes(data)
        index[region] = earliest
    (out / "index.json").write_text(json.dumps(index))
    source["bounds"] = bounds
    (DIR / "index.json").write_text(json.dumps(source, separators=(",", ":")) + "\n")
    print(len(index), "groups", sum(source["tiles"].values()), "outlines")


if __name__ == "__main__":
    pack()
