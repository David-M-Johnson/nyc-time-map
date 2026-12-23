"""Additional public reference dates for the grid and street network."""

from concurrent.futures import ThreadPoolExecutor
from acquire_city import CACHE, CITY, COUNTIES, fetch
from sources import LOC
from early_streets import LOCAL, SURVEYS
from acquire_city import sheetfile


def acquire():
    jobs = [(CACHE / "commissioners.jpg", LOC + "ct000812/full/pct:12.5/0/default.jpg")]
    jobs.extend((sheetfile(row["key"]), row["url"]) for row in SURVEYS)
    for _, _, key, _, width in LOCAL:
        file = "ct000245-3000.jpg" if key == "ct000245" else key + "-hd.jpg"
        jobs.append((CACHE / file, LOC + f"{key}/full/{width},/0/default.jpg"))
    for code in COUNTIES.values():
        jobs.append(
            (
                CITY / f"{code}-roads-2010.zip",
                f"https://www2.census.gov/geo/tiger/TIGER2010/ROADS/tl_2010_36{code}_roads.zip",
            )
        )
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(fetch, jobs))


if __name__ == "__main__":
    acquire()
