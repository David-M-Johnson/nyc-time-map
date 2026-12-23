"""Match undated segments to earlier Census roads. Distinguish named park routes."""

from collections import defaultdict
import shapefile, shapely as shp, numpy as np
from acquire_city import CITY, COUNTIES
from regional import coords, X0, Y0

# Board of Commissioners, annual report 1863, pp 75–77. The four
# transverses have explicit opening years. Use the surveyed network as
# a latest observation for the main drives, not a date for each bend.
PARK = {
    "65th St Transverse": 1859,
    "79th St Transverse": 1860,
    "79th St Transverse Rd": 1860,
    "85th St Transverse": 1862,
    "97th St Transverse": 1862,
    "East Dr": 1863,
    "West Dr": 1863,
    "Center Dr": 1863,
    "Central Park-Center Dr": 1863,
    "72nd St Transverse": 1863,
}


def refine(years, items, ids, x, y):
    xx, yy = x * 2 + X0, y * 2 + Y0
    for i, row in enumerate(items):
        _, name, xy, _, code = row
        if (
            code == "061"
            and name in PARK
            and 2200 < xy[0] < 4250
            and -6400 < xy[1] < -3500
        ):
            years[ids == i] = PARK[name]
    # Require the same name and class in the same county and agreement
    # along the full segment. A crossing or short offset stub is insufficient.
    for year in (2010, 2011, 2012, 2013, 2014, 2015, 2020, 2023):
        wanted = defaultdict(list)
        for j in np.flatnonzero(years == 2025):
            _, name, _, kind, c = items[ids[j]]
            wanted[c, name, kind].append(j)
        roads = defaultdict(list)
        for code in COUNTIES.values():
            for f in shapefile.Reader(
                str(CITY / f"{code}-roads-{year}.zip")
            ).iterShapeRecords():
                key = (code, (f.record.FULLNAME or "").strip(), f.record.MTFCC)
                if key in wanted:
                    roads[key].append(
                        shp.transform(
                            shp.geometry.shape(f.shape.__geo_interface__),
                            coords,
                            interleaved=False,
                        )
                    )
        for key, paths in roads.items():
            j = np.array(wanted[key])
            pts = shp.points(xx[j], yy[j])
            tree = shp.STRtree(paths)
            _, dist = tree.query_nearest(
                pts.ravel(), all_matches=False, return_distance=True
            )
            threshold = 10.2 if key[1] else 1.35
            good = (dist.reshape(pts.shape) < threshold).all(axis=1)
            years[j[good]] = year
        print("TIGER", year, int((years == year).sum()), flush=True)
