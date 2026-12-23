"""Extend the 1854 composite with NYPL's traced 1855 and 1857 street networks."""

import json, shapefile, shapely as shp, io, zipfile
import numpy as np
from sources import ROOT, CACHE
from regional import coords


def rings(shape):
    return [
        [round(c, 1) for pt in r.coords for c in pt]
        for r in (shape.exterior, *shape.interiors)
    ]


def build():
    plate = json.loads((ROOT / "public/plates/1854.json").read_text())
    covered = shp.union_all(
        [shp.Polygon(np.array(p[0]).reshape(-1, 2)) for p in plate["land"]]
    )
    streets = []
    with zipfile.ZipFile(CACHE / "streets.zip") as z:
        for layer in (859, 860):
            reader = shapefile.Reader(
                **{
                    ext: io.BytesIO(
                        z.read(f"nyc-historical-streets-master/{layer}/{layer}.{ext}")
                    )
                    for ext in ("shp", "dbf", "shx")
                }
            )
            for f in reader.iterShapes():
                streets.append(shp.LineString([coords(*p) for p in f.points]))
    network = shp.union_all(streets, grid_size=0.4)
    faces = [
        p
        for p in shp.get_parts(shp.polygonize(shp.get_parts(network)))
        if p.area < 130000
    ]
    # The outer edge marks tracing coverage only. It is not a claim about the coast.
    pavement = network.buffer(4, quad_segs=2)
    ground = shp.union_all([*faces, pavement]).difference(covered)
    district = ground.difference(pavement)
    result = {
        key: [
            rings(p)
            for p in shp.get_parts(obj.simplify(0.45))
            if p.geom_type == "Polygon" and p.area > 12
        ]
        for key, obj in [("land", ground), ("blocks", district)]
    }
    print(len(streets), len(faces), len(result["blocks"]))
    (ROOT / "public/plates/districts.json").write_text(
        json.dumps(result, separators=(",", ":"))
    )


if __name__ == "__main__":
    build()
