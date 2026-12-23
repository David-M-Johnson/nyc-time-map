"""Documented street cuts. Dates apply to the mapped geometry, not the whole building."""

import shapefile, shapely as shp
from shapely.ops import substring
from acquire_city import CITY
from regional import coords

REPORT = "https://media.villagepreservation.org/wp-content/uploads/2020/03/15123045/Greenwich-Village-Historic-District-Extension-II-Designation-Report.pdf#page=19"


def avenues():
    reader = shapefile.Reader(str(CITY / "061-roads.zip"))
    for rec in reader.iterRecords():
        if rec.LINEARID not in ("1104692416750", "1106087390739"):
            continue
        line = shp.LineString([coords(*pt) for pt in reader.shape(rec.oid).points])
        if rec.FULLNAME == "7th Ave S":
            yield 1917, 4, rec.FULLNAME, line
        else:
            # Only the new portion from Canal to Carmine, not the old northern avenue.
            yield (
                1930,
                5,
                rec.FULLNAME,
                substring(
                    line,
                    line.project(shp.Point(966, -356)),
                    line.project(shp.Point(1177, -1011)),
                ),
            )


def corrections(rows, geometry):
    """Retire old outlines that occupy a street cut. Do not infer whole-site demolition."""
    for year, reason, _, line in CUTS:
        bed = line.buffer(8.5, cap_style="flat")
        frontage = line.buffer(15, cap_style="flat")
        shp.prepare(frontage)
        for row in rows:
            kind, _, birth, _, _, xy = row[:6]
            if birth >= year or not (8000 < xy[0] < 13500 and -16000 < xy[1] < -2250):
                continue
            poly = geometry(xy)
            if not frontage.intersects(poly) or poly.area < 1:
                continue
            if kind == 1:
                cut = bed.intersection(poly).area
                if cut > max(3, poly.area * 0.06) or line.intersects(poly):
                    row.append((year, reason))
            if kind == 2 and birth:
                # A facade parallel to and bordering the new cut can be a clipped
                # survivor. Its present shape is evidence only after the street work.
                pts = list(zip(xy[::2], xy[1::2]))
                for a, b in zip(pts, pts[1:] + pts[:1]):
                    edge = shp.LineString(
                        [(a[0] / 10, a[1] / 10), (b[0] / 10, b[1] / 10)]
                    )
                    if edge.length < 5:
                        continue
                    ds = [line.distance(shp.Point(pt)) for pt in edge.coords]
                    if (
                        min(ds) >= 5
                        and max(ds) <= 15
                        and abs(ds[0] - ds[1]) < 0.09 * edge.length
                        and line.distance(edge) > 4
                    ):
                        row.append((year, reason + 2))
                        break


CUTS = list(avenues())
