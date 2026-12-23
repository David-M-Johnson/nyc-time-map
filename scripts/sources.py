"""Cached inputs for the atlas. URLs point to the precise crop or GIS snapshot used."""

import hashlib, json, sys
from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "cache"
LOC = "https://tile.loc.gov/image-services/iiif/service:gmd:gmd380:g3804:g3804n:"
NYPL = "https://spacetime-nypl-org.s3.amazonaws.com/datasets/perris-atlas-footprints/perris-atlas-footprints.geojson"
STREETS = "https://codeload.github.com/nypl-spacetime/nyc-historical-streets/zip/refs/heads/master"
USGS = "https://prd-tnm.s3.amazonaws.com/StagedProducts/Maps/HistoricalTopo/GeoTIFF/NJ/NJ_Jersey%20City_"
CENSUS = "https://www2.census.gov/geo/tiger/TIGER2010/TABBLOCK/"
FILES = {
    1660: {
        "1660.jpg": "https://newamsterdamhistorycenter.org/wp-content/uploads/2023/05/OldmapoftheCastelloPlan.jpg"
    },
    1695: {
        "1695.jpg": LOC.replace("g3804n:", "g3804m:")
        + "ct006575/full/pct:25/0/default.jpg"
    },
    1755: {"1755.jpg": LOC + "ar110100/full/3000,/0/default.jpg"},
    1803: {
        "goerck-hd.jpg": LOC + "wd000149/1186,1768,2588,3063/full/0/default.jpg",
        "goerck-key.jpg": LOC + "wd000149/144,222,1130,2120/full/0/default.jpg",
    },
    1854: {
        "1851hd.jpg": LOC + "wd000158/320,2320,2130,2150/full/0/default.jpg",
        "perris.geojson": NYPL,
        "streets.zip": STREETS,
    },
    1886: {"1886hd.jpg": LOC + "wd000163/1550,4440,1020,1060/full/0/default.jpg"},
    1947: {"1947.tif": USGS + "254499_1947_24000_geo.tif"},
    1967: {"1967.tif": USGS + "254502_1967_24000_geo.tif"},
    **{
        y: {f"{y}.zip": CENSUS + f"{y}/tl_2010_36061_tabblock{y % 100:02}.zip"}
        for y in (2000, 2010)
    },
    2026: {
        "roads": "https://data.cityofnewyork.us/resource/inkn-q76z.geojson?$limit=5000&$where=intersects(the_geom,%27POLYGON((-74.028%2040.695,-73.992%2040.695,-73.992%2040.725,-74.028%2040.725,-74.028%2040.695))%27)"
    },
}


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def fetch(year):
    CACHE.mkdir(exist_ok=True)
    checks = json.loads((ROOT / "data/checksums.json").read_text())
    for name, url in FILES[year].items():
        p = CACHE / name
        if not p.exists():
            response = requests.get(url, timeout=120)
            response.raise_for_status()
            tmp = p.with_suffix(".part")
            tmp.write_bytes(response.content)
            tmp.replace(p)
        if name in checks and digest(p) != checks[name]:
            raise ValueError(
                f"{name} changed. Inspect the source and review control points before revising checksums."
            )
    if year == 2026 and not all(
        (CACHE / f"modern/{k}.geojson").exists() for k in ("land", "buildings", "parks")
    ):
        import modern

        modern.main()


if __name__ == "__main__":
    for year in map(int, sys.argv[1:] or FILES):
        fetch(year)
