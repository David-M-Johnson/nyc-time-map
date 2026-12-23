"""Separate documented crossings from timeless road aliases, including dual carriageways."""

import json, math
import shapefile, shapely as shp
from shapely.ops import substring
from acquire_city import CITY, ROOT


def build_crossings(project, points, land):
    entries = json.loads((ROOT / "data/crossings.json").read_text())
    ids = {(s["county"], s["id"]) for e in entries for s in e["segments"]}
    lines = {}
    for code in sorted({c for c, _ in ids}):
        reader = shapefile.Reader(str(CITY / f"{code}-roads.zip"))
        for rec in reader.iterRecords():
            if (code, rec.LINEARID) in ids:
                lines[code, rec.LINEARID] = (
                    rec.FULLNAME,
                    project(
                        shp.geometry.shape(reader.shape(rec.oid).__geo_interface__)
                    ),
                )
    network = []
    for row in entries:
        coords = []
        for s in row.pop("segments"):
            name, g = lines[s["county"], s["id"]]
            assert name == s["name"]
            if "start" in s:
                g = shp.LineString(list(g.coords)[s["start"] :])
            if "length" in s:
                g = substring(g, 0, s["length"])
            if s.get("reverse"):
                g = g.reverse()
            if coords:
                assert math.dist(coords[-1], g.coords[0]) < 1
            coords.extend(list(g.coords)[int(bool(coords)) :])
        line = shp.LineString(coords).simplify(0.45)
        network.append(line)
        water = line.difference(land)
        mid = (
            line.project(
                max(shp.get_parts(water), key=lambda p: p.length).interpolate(
                    0.5, normalized=True
                )
            )
            if not water.is_empty
            else line.length / 2
        )
        a, b = line.interpolate(max(0, mid - 45)), line.interpolate(mid + 45)
        deg = math.degrees(math.atan2(b.y - a.y, b.x - a.x))
        pt = line.interpolate(mid)
        row.update(
            line=points(line),
            label=[round(pt.x, 1), round(pt.y, 1), round((deg + 84) % 180 - 84, 1)],
            length=round(line.length),
        )
    # Only cut unnamed or alternate roads on water, preserving junctions on land.
    water_cut = shp.union_all(network).buffer(45).difference(land)
    shp.prepare(water_cut)
    return entries, water_cut
