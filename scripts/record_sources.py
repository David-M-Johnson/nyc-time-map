"""Supplement missing NYC dates and test newer alignments with older road surveys."""

from acquire_city import CITY, COUNTIES, NYC, fetch


def download():
    fetch(
        (
            CITY / "inspections.json",
            NYC
            + "yg3y-7juh.json?$select=prop_id,min(date)%20as%20first&$group=prop_id&$limit=50000",
        )
    )
    fetch(
        (
            CITY / "undated.json",
            NYC
            + "5zhs-2jue.json?$select=objectid,bin,last_edited_date,last_status_type,mappluto_bbl,name&$where=construction_year%20is%20null%20or%20construction_year=0&$order=objectid&$limit=50000",
        )
    )
    fetch(
        (
            CITY / "single-year.csv",
            NYC
            + "64uk-42ks.csv?$select=bbl,yearbuilt&$where=numbldgs=1%20and%20yearbuilt%3E0&$order=bbl&$limit=1000000",
        )
    )
    for year in (2011, 2012, 2013, 2014, 2015, 2020, 2023):
        for c in COUNTIES.values():
            fetch(
                (
                    CITY / f"{c}-roads-{year}.zip",
                    f"https://www2.census.gov/geo/tiger/TIGER{year}/ROADS/tl_{year}_36{c}_roads.zip",
                )
            )


if __name__ == "__main__":
    download()
