"""Compile archival shoreline substitutions, Commissioners' proposal and park chronology."""

import json
from collections import defaultdict
import numpy as np
import shapely as shp
from basemap import rings, project, points, json_file, OUT
from acquire_city import CACHE, CITY, ROOT
from interventions import CUTS, REPORT


def plate(y):
    return json.loads((OUT.parent / f"plates/{y}.json").read_text())


def waterfront():
    # Colton shows the Battery and adjacent quays. Carry forward the outer
    # waterfront beyond the two limits of the local sheet.
    from shapely.ops import substring

    old, new = plate(1854), plate(1886)
    base = shp.LineString(np.array(old["coast"][0]).reshape(-1, 2))
    surveyed = np.array(new["coast"][0]).reshape(-1, 2)
    start, end = [base.project(shp.Point(pt)) for pt in surveyed[[0, -1]]]
    before = substring(base, 0, start - 110)
    after = substring(base, end + 110, base.length)
    coast = shp.LineString([*before.coords, *surveyed, *after.coords])
    piers = []
    for source in [new, old]:
        for polygon in source["piers"]:
            pier = shp.Polygon(np.array(polygon[0]).reshape(-1, 2))
            if source is new or not start - 30 < base.project(pier.centroid) < end + 30:
                piers.append(pier)
    return dict(
        coast=points(coast),
        piers=rings(shp.union_all(piers), 0.1),
        parks=[p[0] for p in new["parks"]],
    )


def southwest(y, manhattan):
    # Replace only the seaward side of the surveyed open coast. Keep the modern
    # foundation beyond the two ends of the trace. Never close across the island.
    coast = np.array(
        waterfront()["coast"] if y == 1886 else plate(y)["coast"][0]
    ).reshape(-1, 2)
    if y <= 1844:
        from landscape import island

        return island(y, coast, manhattan)
    west, east = coast[0], coast[-1]
    # Taper the two unsurveyed joins upstream, rather than retaining
    # a second modern waterfront behind the older shore.
    wx, wy = west
    ex, ey = east

    def taper(start, a, b, end):
        return [
            (1 - t) ** 3 * start
            + 3 * t * (1 - t) ** 2 * np.array(a)
            + 3 * t * t * (1 - t) * np.array(b)
            + t**3 * np.array(end)
            for t in np.linspace(0, 1, 33)[1:]
        ]

    # Blend to the outer edge of the generalized foundation in unsurveyed areas.
    # The first tangent continues the observed shore. No additional piers.
    wy_end = min(-340, wy - 300)
    westjoin = taper(
        west,
        (wx + (40 if y < 1803 else 5), wy - 105),
        (540, wy_end + 95),
        (505, wy_end),
    )
    reach = 2570 - ex
    eastjoin = taper(
        east,
        (ex + reach * 0.15, ey - (125 if y < 1803 else 0)),
        (2200, 510),
        (2570, 538),
    )
    sea = shp.Polygon(
        [*coast, *eastjoin, (2600, 1750), (-600, 1800), (-600, wy_end), *westjoin[::-1]]
    ).buffer(0)
    return rings(manhattan.difference(sea), 0.6)


# Centerlines digitized from the 1811 Bridges print. Fifth Avenue provides
# a longitudinal baseline. Distinct avenue spacing on the east and west sides.
def gridpoint(st, av):
    street = [14, 23, 42, 59, 106, 110, 125, 155]
    X = [1640, 1872, 2371, 2823, 4080, 4188, 4588, 5384]
    Y = [-1420, -1839, -2740, -3556, -5822, -6020, -6738, -8175]
    a = np.interp(st, street, X) + min(st - 14, 0) * 26.5
    b = np.interp(st, street, Y) - min(st - 14, 0) * 47.7
    offset = np.interp(
        av,
        range(1, 13),
        [725, 570, 422, 211, 0, -190, -380, -584, -770, -956, -1142, -1328],
    )
    return (a + 0.875 * offset, b + 0.484 * offset)


def grid(manhattan):
    # Generalized to numbered avenues. Exclude the Grand Parade and principal
    # reserved squares. Omit uncertain southern fragments and lettered avenues.
    def area(s, t, a, b):
        return shp.Polygon(
            [gridpoint(s, a), gridpoint(t, a), gridpoint(t, b), gridpoint(s, b)]
        )

    parade = area(23, 33, 3, 7).buffer(-4)
    other = shp.union_all(
        [
            area(*box).buffer(-4)
            for box in [
                (40, 42, 5, 6),
                (53, 57, 3, 5),
                (66, 68, 3, 5),
                (77, 81, 8, 9),
                (86, 90, 4, 5),
                (117, 121, 6, 7),
            ]
        ]
    )
    base = manhattan.buffer(-22)
    lines = []
    for i in range(1, 156):
        start = 1
        end = 3 if i < 8 else 5 if i < 14 else 12
        lines.append(shp.LineString([gridpoint(i, start), gridpoint(i, end)]))
    for a in range(1, 13):
        start = 1 if a <= 3 else 8 if a <= 5 else 14
        lines.append(shp.LineString([gridpoint(i, a) for i in range(start, 156)]))
    north = area(59, 155, 1, 12).buffer(8)

    def paths(geometry):
        return [
            points(g.simplify(0.7))
            for g in shp.get_parts(geometry)
            if g.geom_type == "LineString" and g.length > 15
        ]

    result = []
    for year in (1811, 1838, 1857):
        clip = base.difference(other)
        if year == 1811:
            clip = clip.difference(parade)
        if year == 1857:
            clip = clip.intersection(north)
        result.append(
            [year, [p for line in lines for p in paths(line.intersection(clip))]]
        )
    return result


def collection(name):
    return json.loads((CACHE / name).read_text())["features"]


def build():
    land = shp.union_all(
        [project(shp.geometry.shape(f["geometry"])) for f in collection("nycbound")]
    )
    mainland = next(g for g in shp.get_parts(land) if g.contains(shp.Point(690, 720)))

    # Generalized modern land outside survey coverage. Remove the narrow
    # fingers of present-day dock infrastructure from the early background.
    def shore(g):
        return (
            g.simplify(2).buffer(-24, quad_segs=3).buffer(24, quad_segs=3).simplify(2)
        )

    from landscape import marshes

    manhattan = shore(mainland)
    natural = marshes(manhattan)
    regions = {
        int(f["properties"]["borocode"]): rings(
            project(shp.geometry.shape(f["geometry"])), 9
        )
        for f in collection("nycbound")
    }
    surrounding = shore(land.difference(mainland))
    dates = defaultdict(list)
    names = []
    documentary = json.loads((ROOT / "data/park-evidence.json").read_text())
    inspections = {
        r["prop_id"]: int(r["first"][:4])
        for r in json.loads((CITY / "inspections.json").read_text())
        if r.get("prop_id")
    }
    from housing import park_snapshot
    park_snapshot(collection("parksgeo"))
    park_dates = []
    for f in collection("parksgeo"):
        prop = f["properties"]
        if not f.get("geometry") or prop.get("retired"):
            continue
        code = prop["gispropnum"]
        acquired = int((prop.get("acquisitiondate") or "0000")[:4])
        # Exact property IDs only. Zone prefixes and neighboring parcels
        # cannot establish when a particular park entered the record.
        # A documented opening can precede formal title transfer.
        # A generic inspection may cover an earlier use of the same parcel.
        year = (
            documentary[code][0]
            if code in documentary
            else acquired or inspections.get(code, 2026)
        )
        shape = project(shp.geometry.shape(f["geometry"])).buffer(0).intersection(land)
        if shape.is_empty:
            continue
        # The Battery, City Hall and Bowling Green use earlier traced outlines.
        if code == "M007":
            # Use the small historical common, excluding today's surrounding medians.
            dates[1733].append(
                shp.Polygon(np.array(plate(1695)["common"][0][0]).reshape(-1, 2))
            )
            dates[1947].append(shape)
            park_dates.append(
                [code, prop["signname"], acquired, inspections.get(code), 1733]
            )
            continue
        if code == "M010":
            east = gridpoint(106, 5)
            north = shp.Polygon(
                [
                    (east[0] - 1800, east[1] - 996),
                    (east[0] + 800, east[1] + 443),
                    (east[0] + 1800, east[1] - 1900),
                    (east[0] - 1000, east[1] - 3000),
                ]
            )
            dates[1853].append(shape.difference(north))
            dates[1859].append(shape.intersection(north))
            year = 1853
        else:
            year = {"M005": 1947, "M013": 1947, "B073": 1866}.get(code, year)
            dates[year].append(shape)
        park_dates.append(
            [code, prop["signname"], acquired, inspections.get(code), year]
        )
        if code in (
            "M010",
            "B073",
            "M098",
            "M052",
            "M089",
            "M088",
            "B032",
            "X092",
            "X039",
            "M056",
            "M071",
            "M008",
        ):
            pt = shape.representative_point()
            names.append(
                [
                    year,
                    prop["signname"],
                    round(pt.x),
                    round(pt.y),
                    round(np.sqrt(shape.area)),
                ]
            )
    (ROOT / "data/park-dates.json").write_text(
        json.dumps(
            dict(
                columns=["id", "name", "acquired", "firstInspection", "shown"],
                parks=sorted(park_dates),
            ),
            indent=1,
        )
        + "\n"
    )
    groups = []
    for y, polys in sorted(dates.items()):
        groups.append([y, rings(shp.union_all(polys), 1.35)])
    json_file(
        "planning",
        dict(
            natural=natural,
            regions=regions,
            outer=rings(
                surrounding.buffer(-84, quad_segs=3).buffer(84, quad_segs=4), 6
            ),
            surrounding=rings(surrounding, 2),
            water={
                y: southwest(y, manhattan)
                for y in [
                    1660,
                    1695,
                    1755,
                    1767,
                    1797,
                    1803,
                    1817,
                    1826,
                    1832,
                    1844,
                    1854,
                    1886,
                ]
            },
            waterfront=waterfront(),
            parks=groups,
            names=names,
            plan=grid(manhattan),
            cuts=[[year, name, points(line)] for year, _, name, line in CUTS],
            source=REPORT,
        ),
    )
    print(len(groups), "park dates", len(names), "named parks")


if __name__ == "__main__":
    build()
