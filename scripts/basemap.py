"""Build a vector reference map and an independent five-county display mask."""

import json
import shapefile
import shapely as shp
from acquire_city import CACHE, CITY, ROOT, COUNTIES, countyfile
from regional import coords
from crossings import build_crossings

OUT = ROOT / "public" / "reference"
OUT.mkdir(exist_ok=True)


def project(geometry):
    return shp.transform(geometry, coords, interleaved=False)


def points(line):
    return [round(t, 1) for pt in line.coords for t in pt[:2]]


def rings(poly, tolerance):
    # Snap while preserving topology. Independent coordinate rounding
    # can fold a narrow inlet or a traffic island back onto itself.
    snapped = shp.set_precision(shp.make_valid(poly.simplify(tolerance)), 0.1)
    return [
        points(r)
        for p in shp.get_parts(snapped)
        if p.geom_type == "Polygon"
        for r in (p.exterior, *p.interiors)
    ]


def study_area():
    # Include water blocks to retain New York's historical shorelines and piers.
    pieces = []
    for code in COUNTIES.values():
        reader = shapefile.Reader(str(countyfile(2010, code)))
        blocks = [shp.geometry.shape(f.__geo_interface__) for f in reader.iterShapes()]
        pieces.append(shp.coverage_union_all(blocks))
    return project(shp.union_all(pieces)).simplify(0.25)


def json_file(key, content):
    (OUT / (key + ".json")).write_text(json.dumps(content, separators=(",", ":")))


def build():
    extent = study_area()
    print("County mask", extent.bounds, extent.is_valid, flush=True)

    def collection(name):
        return [
            project(shp.geometry.shape(f["geometry"]))
            for f in json.loads((CACHE / name).read_bytes())["features"]
            if f.get("geometry")
        ]

    land = shp.union_all(collection("nycbound"))
    crossings, water_cut = build_crossings(project, points, land)
    json_file("crossings", crossings)
    nj = shp.union_all(
        [
            shp.box(-14000, 4000, -6400, 16000),
            shp.box(-500, -14000, 1150, -350),
            shp.box(3400, -10400, 4500, -9800),
        ]
    ).difference(land)
    shp.prepare(nj)
    # Individual road parts stay together across the edge of each delivery tile.
    lines = []

    size = 3072
    for code in COUNTIES.values():
        for item in shapefile.Reader(
            str(CITY / f"{code}-roads.zip")
        ).iterShapeRecords():
            kind = item.record.MTFCC
            if kind not in ("S1100", "S1200", "S1400", "S1630"):
                continue
            name = (item.record.FULLNAME or "").strip()
            if name in {
                "Brooklyn Brg",
                "Manhattan Brg",
                "Williamsburg Brg",
                "Queensboro Brg",
                "59th Street Brg",
                "Ed Koch Queensboro Brg",
                "Queens Midtown Tunl",
                "Brooklyn Battery Tunl",
                "Hugh L Carey Tunl",
                "Robert F Kennedy Brg",
                "Triborough Brg",
                "Throgs Neck Brg",
                "Verrazano Brg",
                "Bronx-Whitestone Brg",
                "Marine Pkwy Brg",
                "Cross Bay Brg",
                "Roosevelt Island Brg",
                "Kosciusko Brg",
                "Kosciuszko Brg",
                "Pulaski Brg",
                "Willis Avenue Brg",
                "Madison Avenue Brg",
                "Macombs Dam Brg",
                "145th St Brg",
                "George Washington Brg",
                "Lincoln Tunnel (Toll Rd)",
                "Holland Tunl",
                "Goethals Brg",
                "Bayonne Brg",
                "Outerbridge Xing",
            }:
                continue
            geometry = project(
                shp.geometry.shape(item.shape.__geo_interface__)
            ).intersection(extent)
            if water_cut.intersects(geometry):
                geometry = geometry.difference(water_cut)
            if nj.intersects(geometry):
                geometry = geometry.difference(nj)
            for g in shp.get_parts(geometry):
                if g.geom_type != "LineString" or g.length < 2:
                    continue
                g = g.simplify(0.6)
                level = (
                    2 if kind in ("S1100", "S1200") else (1 if g.length > 1700 else 0)
                )
                lines.append([level, name, points(g), kind, code])
    (CITY / "reference-lines.json").write_text(json.dumps(lines))
    from street_dates import compile_dates

    roads, major = compile_dates()
    for key, data in roads.items():
        json_file(key, data)
    json_file(
        "index",
        dict(
            clip=rings(extent, 0.3),
            land=rings(land, 1.4),
            major=major,
            size=size,
            keys=list(roads),
        ),
    )
    print(len(major), "through roads,", len(roads), "tiles", flush=True)


if __name__ == "__main__":
    build()
