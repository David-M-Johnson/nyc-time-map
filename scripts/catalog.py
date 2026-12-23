"""Machine-readable inventory used by both the website and the build."""

from sources import *
from early_streets import LOCAL, SURVEYS
from perris_dates import INDEX, plates


def record(
    y,
    title,
    author,
    institution,
    url,
    published,
    note,
    method,
    rights,
    crs="Unreferenced scan",
    survey=None,
):
    return dict(
        id=f"mm-{y}",
        year=y,
        title=title,
        institution=institution,
        cartographer=author,
        survey=survey,
        publication=published,
        extent="Lower Manhattan study window, coverage varies by sheet",
        crs=crs,
        url=url,
        downloads=list(FILES[y].values()),
        rights=rights,
        method=method,
        limitations=note,
        evidence="generalized from observed geometry",
        dateBasis="observation, not construction",
        sourceImage=y < 2000,
        position="approximate" if y < 2000 else "source GIS",
        coverage="Only the mapped portion is interpreted. Gaps are not evidence of absence.",
    )


loc = "Library of Congress, Geography and Map Division"
pd = "Public-domain map. Digitization credited to " + loc + "."
trace = "Manual trace and smoothed thin-plate registration to shared street junctions."
items = [
    record(
        1660,
        "Castello Plan of New Amsterdam",
        "Jacques Cortelyou, redrawn by John Wolcott Adams and I. N. Phelps Stokes",
        "New Amsterdam History Center",
        "https://newamsterdamhistorycenter.org/learn-explore/the-history-of-the-castello-plan/",
        1916,
        "The redraft shows the walled town, fort and canal in perspective. Block outlines and shore are approximate.",
        "Generalized blocks, canal and shore with a high-pass impression of the redraft. "
        + trace,
        "Public-domain historic redraft, image courtesy of the New Amsterdam History Center.",
        survey="1660",
    ),
    record(
        1695,
        "New Yorke 1695",
        "John Miller, facsimile by George Hayward",
        loc,
        "https://www.loc.gov/item/93680196/",
        "1850s",
        "A schematic facsimile. Blocks and waterfront are approximate. The drawing stops at the northern limit of the trace. From 1733, Bowling Green is approximated within the open ground in front of the fort.",
        trace,
        pd,
        survey="1695",
    ),
    record(
        1755,
        "A plan of the city of New York from an actual survey",
        "Francis Maerschalck and Gerardus Duyckinck",
        loc,
        "https://www.loc.gov/item/73691802/",
        1755,
        "The engraved plan includes open lots. Shading marks street divisions, not occupancy. Some wharves are generalized.",
        trace,
        pd,
        survey="1755",
    ),
    record(
        1803,
        "Plan of the City of New York",
        "Casimir Goerck and Joseph Mangin, engraved by George Hayward",
        loc,
        "https://www.loc.gov/item/2020587094/",
        1856,
        "The plan includes proposed streets and landfill. Pale linework shows the engraving. Tint follows shaded blocks and does not establish occupancy. Dark symbols refer to the printed key. Collect Pond disappears around 1812.",
        trace,
        pd,
        survey="plan dated November 1803",
    ),
    record(
        1854,
        "Maps of the City of New York",
        "William Perris, H. Wilson and NYPL Map Division",
        "New York Public Library and Library of Congress",
        "https://github.com/nypl-spacetime/etl-perris-atlas-footprints",
        "1851–1857",
        "Perris volumes I and II appeared in 1852 and III and IV in 1853. The atlas uses the collection date of 1854 for later or uncertain matches. Dates indicate survey coverage. The original view joins registered Perris plates with Wilson’s earlier plans. The fit of plate 74 is too uncertain to display.",
        "NYPL footprint polygons, buffered street centerlines and manually registered Wilson piers. South and West Street termini guide the shore. West wharf axes are generalized perpendicular to the bulkhead.",
        "NYPL Perris footprints CC0. NYC Historical Streets MIT © 2017 The New York Public Library. Wilson map public domain, Library of Congress.",
        "EPSG:4326 and unreferenced scan",
    ),
    record(
        1886,
        "Colton’s map of the cities of New York and Brooklyn",
        "G. W. & C. B. Colton & Co.",
        loc,
        "https://www.loc.gov/item/2024587484/",
        1886,
        "Street and pier detail is generalized at the scale of the city plan. Colored ward boundaries and transit overprints obscure some junctions.",
        trace,
        pd,
    ),
]
items[4]["related"] = [
    ["Wilson’s new map, 1851", "https://www.loc.gov/item/2020587061/"],
    [
        "NYPL historical street data",
        "https://github.com/nypl-spacetime/nyc-historical-streets",
    ],
    ["NYPL license", "/licenses/NYPL.txt"],
]
for y in (1947, 1967):
    items.append(
        record(
            y,
            "Jersey City quadrangle, 1:24,000",
            "U.S. Geological Survey",
            "USGS Historical Topographic Map Collection",
            next(iter(FILES[y].values())),
            y,
            (
                "Dark block symbols were extracted from the sheet. Labels interrupt some blocks."
                if y == 1947
                else "Selected street axes follow the printed plan. Overprints obscure lesser streets."
            )
            + " The eastern sheet edge cuts through Manhattan.",
            "GDAL reprojection. Manual waterfront and park traces. "
            + (
                "Threshold and morphological opening of dark block symbols."
                if y == 1947
                else "Generalized centerline buffers."
            ),
            "USGS, public domain in the United States.",
            "Native GeoTIFF projection to EPSG:4326",
        )
    )
for y in (2000, 2010):
    items.append(
        record(
            y,
            "New York County census blocks",
            "U.S. Census Bureau",
            "U.S. Census Bureau, TIGER/Line",
            CENSUS + f"{y}/",
            2010,
            "Statistical blocks for "
            + str(y)
            + " on 2010 TIGER geography. Gaps include nonstreet boundaries. Water edges can match across years and do not date construction.",
            "Dissolve contiguous land blocks, retain the main island and inset each block for legibility.",
            "U.S. Census Bureau, U.S. government public data.",
            "EPSG:4269, treated as WGS84 at atlas precision",
            survey=str(y) + " census geography",
        )
    )
modern = json.loads((ROOT / "data/modern.json").read_text())
items.append(
    record(
        2026,
        "Municipal land, buildings, streets and parks",
        "NYC DCP, OTI and NYC Parks",
        "NYC Open Data",
        "https://data.cityofnewyork.us/d/5zhs-2jue",
        "2026 snapshot",
        "A December 2026 snapshot of datasets updated at different times. Borough polygons approximate the shore. Individual piers can be absent.",
        "Intersect buildings, parks and street buffers with the main island.",
        "City of New York, NYC Open Data terms. No City endorsement implied.",
        "EPSG:4326",
    )
)
items[-1]["related"] = [[s["title"], s["url"]] for s in modern["sources"]] + [
    ["NYC street centerlines", "https://data.cityofnewyork.us/d/inkn-q76z"],
    ["NYC terms", "https://www.nyc.gov/home/terms-of-use.page"],
]
items[-1]["downloads"] += [s["download"] for s in modern["sources"]]
for i in items:
    p = json.loads((ROOT / f"public/plates/{i['year']}.json").read_text())
    xy = [
        pt
        for polygon in p["land"]
        for ring in polygon
        for pt in zip(ring[::2], ring[1::2])
    ]
    x, y = zip(*xy)
    i["extentWgs84"] = [
        round(v, 6)
        for v in (
            (min(x) - 700) / 57392 - 74.01,
            40.707 - (max(y) - 770) / 75520.8,
            (max(x) - 700) / 57392 - 74.01,
            40.707 - (min(y) - 770) / 75520.8,
        )
    ]
    if i["year"] == 1854:
        i["extent"] = (
            "NYPL footprint and street coverage in Manhattan and Brooklyn, detailed Lower Manhattan waterfront"
        )
        i["extentWgs84"] = [-74.03, 40.672, -73.95, 40.781]
    if "checkMetres" in p:
        i["singleCheckMetres"] = p["checkMetres"]
    if "registrationMetres" in p:
        i["withheldJunctionsMetres"] = p["registrationMetres"]
# The earlier single-sheet studies supply registered label points. The regional
# editions replace the sparse 1886 sketch and clipped 20th-century plates.
from acquire_city import SHEETS, COUNTIES, BI

pub = ROOT / "public"
(pub / "sheets.json").write_bytes((ROOT / "data/sheets.json").read_bytes())
items[4]["related"].append(
    [
        "NYPL Building Inspector",
        "https://github.com/nypl-spacetime/etl-building-inspector",
    ]
)
items[4]["downloads"].append(BI)
items[4]["limitations"] += (
    " Later Building Inspector sheets cover parts of Manhattan and Brooklyn. Multiple outlines can describe one site."
)
for item in items[5:]:
    old = item["year"]
    year = 1898 if old == 1886 else old
    item.update(
        id=f"mm-{year}",
        year=year,
        extent="Five boroughs, partial at sheet edges",
        extentWgs84=[-74.272, 40.48, -73.701, 40.934],
    )
    p = json.loads((pub / f"plates/{1854 if old == 1886 else year}.json").read_bytes())
    (pub / f"region/{year}/labels.json").write_text(json.dumps(p["labels"]))
    item.pop("singleCheckMetres", None)
    if year <= 1967:
        sheets = SHEETS[str(year)]
        notes = {
            1898: "Six sheets. Small parts of the shoreline fall beyond coverage. Lower Manhattan retains Colton’s 1886 shore, parks and wharves, with earlier wharves beyond that sheet. Earlier road sources are listed under 1854.",
            1947: "Fifteen 1947 sheets plus Weehawken from 1935.",
            1967: "Sixteen sheets surveyed or issued between 1966 and 1969.",
        }
        item.update(
            title="New York and vicinity",
            institution="USGS Historical Topographic Map Collection",
            cartographer="U.S. Geological Survey",
            publication=year,
            survey=year if year != 1967 else "1966–1969",
            url="https://ngmdb.usgs.gov/topoview/",
            rights="USGS, public domain in the United States.",
            crs="Source GeoTIFF projections to EPSG:4326",
            downloads=[s["url"] for s in sheets],
            method="Warp each GeoTIFF within its neatline, mosaic and tint ink. Preserve a separate full-color mosaic.",
            limitations=notes[year]
            + " Ink includes text and map symbols. Sheet seams and alignment errors remain visible.",
            related=[["Sheet dates and downloads", "/sheets.json"]],
        )
        if year == 1898:
            item["related"] += [
                [
                    "Colton’s 1886 reference plan",
                    "https://www.loc.gov/item/2024587484/",
                ],
                [
                    "NYPL tracing data",
                    "https://github.com/nypl-spacetime/etl-building-inspector",
                ],
            ]
    elif year < 2026:
        item.update(
            title="Five-county census blocks",
            method="Rasterize all land-bearing blocks and outline statistical boundaries.",
            downloads=[
                f"{CENSUS}{year}/tl_2010_36{code}_tabblock{year % 100:02}.zip"
                for code in COUNTIES.values()
            ],
        )
    else:
        item.update(
            method="NYC borough and park polygons with Census road centerlines and NYC footprint polygons.",
            downloads=[
                "https://data.cityofnewyork.us/d/" + v
                for v in ["5zhs-2jue", "ipkp-snf6", "gthc-hcne", "enfh-gkve"]
            ]
            + [
                f"https://www2.census.gov/geo/tiger/TIGER2025/ROADS/tl_2025_36{code}_roads.zip"
                for code in COUNTIES.values()
            ],
        )
        item["related"] = [
            [
                "Historical building footprints",
                "https://data.cityofnewyork.us/d/ipkp-snf6",
            ],
            [
                "Street centerlines",
                "https://www2.census.gov/geo/tiger/TIGER2025/ROADS/",
            ],
            ["NYC borough boundaries", item["downloads"][2]],
            ["NYC Parks", item["downloads"][3]],
            ["NYC terms", "https://www.nyc.gov/home/terms-of-use.page"],
        ]
items[0]["related"] = [
    [
        "Water Gate at Wall and Pearl",
        "https://s-media.nyc.gov/agencies/lpc/arch_reports/402.pdf#page=10",
    ],
    [
        "Broad Street canal",
        "https://www.nyc.gov/assets/designcommission/downloads/pdf/06-21-2021-pres-DOT-p%2Bf-ADNY-Signage.pdf#page=34",
    ],
]
items[1]["related"] = [
    [
        "Removal of the wall",
        "https://s-media.nyc.gov/agencies/lpc/arch_reports/826.pdf#page=14",
    ],
    ["Bowling Green", "https://nycgovparks.org/about/history/bowling-boules-bocce"],
]
items[3]["method"] = (
    "Manual traces of shaded blocks, slips, open spaces and keyed symbols with registered linework from the 1856 facsimile. "
    + trace
)
items[3]["related"] = [
    ["Printed key to landmarks", FILES[1803]["goerck-key.jpg"]],
    [
        "Goerck and Mangin’s proposed streets",
        "https://thegreatestgrid.mcny.org/greatest-grid//18th-century-city/7",
    ],
    [
        "Filling Collect Pond",
        "https://s-media.nyc.gov/agencies/lpc/arch_reports/1555.pdf#page=42",
    ],
    ["Commissioners’ Plan", "https://www.loc.gov/item/2005625335/"],
    [
        "1811 map and registration",
        "https://thegreatestgrid.mcny.org/interactive-1811-plan",
    ],
    [
        "Changes to planned squares",
        "https://thegreatestgrid.mcny.org/greatest-grid/square-parks-and-new-avenues/219",
    ],
    [
        "Central Park designation",
        "https://www.centralparknyc.org/articles/central-park-history",
    ],
    ["Central Park extension", "https://daviscenter.centralparknyc.org/about"],
]
items[4]["related"].extend(
    [
        [
            "Prospect Park history",
            "https://www.prospectpark.org/wp-content/uploads/filer_public/4e/cf/4ecfa943-b39a-44a0-9b3c-3eb69493fc49/alliance_backgrounder_for_press.pdf",
        ],
        [
            "Sixth and Seventh Avenue extensions",
            "https://media.villagepreservation.org/wp-content/uploads/2020/03/15123045/Greenwich-Village-Historic-District-Extension-II-Designation-Report.pdf#page=19",
        ],
    ]
)
early = items[4]
early["streetSurveys"] = SURVEYS
early["limitations"] += (
    " The 1860 regional map, circa 1865 Morrisania plan and 1868 Kings County plan identify early corridors and grids. Individual streets within them are estimates based on later survey alignments. Blank areas can indicate gaps in coverage."
)
early["method"] += (
    " For earlier regional streets, compare seventeen cross-sections along each route with USGS prints from 1888–97 and later mapped roads. Retain original NYPL geometry where available."
)
for year, name, key, record_id, width in LOCAL:
    url = (
        f"https://www.loc.gov/item/{record_id}/"
        if record_id
        else f"https://www.loc.gov/resource/g3804n.{key}/"
    )
    early["related"].append([f"{name}, {'c. ' if year == 1865 else ''}{year}", url])
    early["downloads"].append(LOC + f"{key}/full/{width},/0/default.jpg")
early["related"].append(
    ["Colton waterfront, 1886", "https://www.loc.gov/item/2024587484/"]
)
for sheet in SURVEYS:
    early["downloads"].append(sheet["url"])
    title = sheet["title"].split(" for ")[-1]
    early["related"].append([f"USGS {title} (GeoTIFF)", sheet["url"]])
items[5]["related"].extend(
    [
        [
            "Harlem River Speedway",
            "https://blog.mcny.org/2012/02/28/how-harlem-river-speedway-became-harlem-river-drive/",
        ],
        [
            "Grand Concourse opening",
            "https://s-media.nyc.gov/agencies/lpc/lp/1796.pdf#page=2",
        ],
    ]
)
items[-1]["related"].append(
    ["2010 Census road lines", "https://www2.census.gov/geo/tiger/TIGER2010/ROADS/"]
)
for item in items:
    item["referenceMap"] = (
        "Modern borough foundation with dated park acquisitions and designations. Local historic plans take precedence. Dashed grid from the 1811 proposal. NYPL streets, USGS line matches, Census blocks and road files date street sections. Names may be modern. Display clipped to five New York City counties including water using 2010 Census blocks."
    )
    if item["year"] in (1898, 1947, 1967):
        item["method"] = (
            "Display streets matched across surveys at all scales. The original view joins USGS quadrangles by date. The 1907 property atlas takes precedence where it covers a quadrangle. Later sheets enter in their individual survey years."
        )
items[4]["rights"] += " Building Inspector data from NYPL, CC0."
items[4]["evidence"] = (
    "Historical polygon observations with record IDs and any linked successors in evidence tiles"
)
items[-1]["related"].append(
    [
        "NYC construction date accuracy",
        "https://github.com/CityOfNewYork/nyc-geo-metadata/blob/master/Metadata/Metadata_BuildingFootprints.md",
    ]
)
items[-1]["related"].extend(
    [
        [
            "Individual landmarks and historic districts",
            "https://data.cityofnewyork.us/d/gpmc-yuvp",
        ],
        ["Current tax lots and land use", "https://data.cityofnewyork.us/d/64uk-42ks"],
        [
            "Property classifications",
            "https://www.nyc.gov/assets/finance/jump/hlpbldgcode.html",
        ],
        ["Dated crossing routes and sources", "/reference/crossings.json"],
    ]
)
items[-1]["related"].extend(
    [
        ["NYC Parks inspection dates", "https://data.cityofnewyork.us/d/yg3y-7juh"],
        [
            "Central Park roads, 1863 annual report",
            "https://www.nyc.gov/html/records/pdf/govpub/4085annual_report_manhattan_central_park_1863.pdf#page=80",
        ],
        [
            "Metropolitan Museum wing plan",
            "https://www.nyc.gov/assets/lpc/downloads/pdf/presentation-materials/20241217/1000-Fifth-Avenue.pdf#page=8",
        ],
        [
            "Census street files, 2011–15, 2020 and 2023",
            "https://www2.census.gov/geo/tiger/",
        ],
    ]
)
versions = pub.parent / "data/source-versions.json"
if versions.exists():
    items[-1]["inventoryVersions"] = json.loads(versions.read_text())
items[-1]["related"].extend([["NYCHA public housing development boundaries", "https://data.cityofnewyork.us/d/phvi-damg"], ["NYCHA Development Data Book", "https://data.cityofnewyork.us/d/evjd-dqpz"]])
items[-1]["buildingHistory"] = {
    "descriptions": "NYPL Perris attributes by record, map labels inside a unique footprint on the same sheet, and context from matching 1852–54 Perris outlines. Current building IDs join to unique LPC records and MapPLUTO lots. A lot can have several buildings.",
    "crossings": "Modern TIGER/Line centerlines shown from documented opening years. Dates represent crossings, including some predecessor spans. Original maps retain their own content.",
    "observed": "NYPL Perris and Building Inspector survey dates",
    "dateSampling": "Use the recorded construction year, including rounded estimates. Confirmed site dates and unambiguous LPC completion records take precedence. For missing dates we also check single-building lots and use a city edit as a latest observation. Unresolved dates enter at inventory time.",
    "sourceKeys": {
        "1": "NYPL",
        "2": "5zhs-2jue",
        "3": "ipkp-snf6",
        "4": "NYPL property atlas tint, /atlas-sheets.json",
        "5": "Metropolitan Museum of Art architectural phases, LPC wing diagram",
    },
    "endpoints": "Later NYPL tracing with IoU ≥ 0.55, later municipal building covering ≥ 80% with separated dates, or matching municipal demolition. Seventh Avenue South and Sixth Avenue cuts retire intersecting outlines at completion. Absence alone never ends a record.",
    "displaySelection": "Map visibility is separate from the evidence intervals. Outlines compete above 3% of the smaller area, with a threshold bounded between 0.28 and 1.85 square atlas units. Narrow shared-wall slivers of up to 8% are exempt if they have no interior after a 0.35-unit inset. A property-map group cannot displace an individual observation. Later observations and dated street crossings can displace an outline. A dated current building keeps priority over a contested tracing once it appears. Today uses the current city inventory. Suppression alone gives no demolition date. For new NYCHA construction, earlier historical outlines with more than half their area inside a development stop displaying by its completion year. This is a display estimate, not an individual demolition date. Rehabilitation projects are excluded.",
    "register": "/evidence/index.json",
    "possibleStreetConflicts": "/reference/street-review.json",
    "geometry": "Simple exterior repairs at delivery precision require area agreement within 2% or 0.01 square atlas units. Unresolved outlines are withheld. These checks do not certify the historic location.",
    "snapshot": "2026-12-20",
}
growth = json.loads((pub / "growth.json").read_text())
items[3]["intermediate"] = []
for row in growth:
    row.pop("bounds")
    row.update(
        institution="Library of Congress",
        sourceImage=True,
        limitations="The tinted districts follow mapped blocks. The outlines use later NYPL street tracings within those districts and are approximate. The registered scan is limited to the study area. Shading cannot establish the construction date of any building.",
        rights="Public domain map. NYPL street tracings under MIT license.",
    )
    items[3]["intermediate"].append(row)
    items[3]["related"].append([f"{row['cartographer']}, {row['year']}", row["url"]])
    items[3]["downloads"].append(row["download"])
items[4]["related"] += [
    [
        "Perris volume I, 1852",
        "https://old-digitalcollections.nypl.org/items/510d47e0-c7fc-a3d9-e040-e00a18064a99",
    ],
    [
        "Perris volume keys, 1852–53",
        "https://commons.wikimedia.org/wiki/Category:Perris_maps_of_Manhattan_published_1852%E2%80%931853",
    ],
    [
        "Perris volume IV, 1853",
        "https://s-media.nyc.gov/agencies/lpc/arch_reports/488.pdf#page=42",
    ],
    ["NYPL sheet boundaries", INDEX],
]
items[4]["perrisSheets"] = {
    str(row["id"]): {
        "year": row["year"],
        "url": "https://digitalcollections.nypl.org/items/" + row["uuid"],
    }
    for row in plates()
}
items[4]["method"] += (
    " Assign a volume year when one indexed sheet covers at least 90% of the footprint and no alternate year covers 10%. Keep the NYPL collection year otherwise."
)
country = json.loads((pub.parent / "data/country.json").read_text())
items[3]["limitations"] += (
    " Outside the 1803 crop we retain engraving from the 1797 plan and Ratzer survey. These areas were not resurveyed by the atlas."
)
country[1]["limitations"] += " Earlier engraving beyond this plan follows Ratzer."
country[0]["limitations"] += (
    " The East River extension follows the second panel across the binding. "
    "Its Brooklyn roads are approximate and the Manhattan controls do not measure error on the lower panel. "
    "Barber supplies regional context from 1776 through 1827. Its place positions can be kilometres off. "
    "Military annotations, field lines and printed symbols are preserved as engraving only."
)
items[2].setdefault("related", []).append(["Barber, The country twenty five miles round New York (1776)", "https://digitalcollections.nypl.org/items/510d47da-eecf-a3d9-e040-e00a18064a99"])
items[3].setdefault("related", []).append(["J. H. Eddy, A map of the country thirty miles round the city of New York (1828 edition, via Geographicus). Regional context only. Median error across 45 held-out landmarks was 658 m.", "https://commons.wikimedia.org/wiki/File:1828_Eddy_Map_of_New_York_City_and_30_Miles_Around_-_Geographicus_-_NewYorkCity-eddy-1828.jpg"])
items[2]["intermediate"] = country[:2]
items[3]["intermediate"].insert(0, country[2])
for rec in country:
    items[2 if rec["year"] < 1803 else 3].setdefault("related", []).append(
        [rec["title"], rec["url"]]
    )
items[0]["related"] += [
    [
        "Viele · original watercourses and made land",
        "https://digitalcollections.nypl.org/items/826b8fe0-084f-0131-f235-58d385a7b928",
    ],
    [
        "Early Bowery route · NYC Landmarks Preservation Commission",
        "https://s-media.nyc.gov/agencies/lpc/lp/2494.pdf#page=2",
    ],
]
items[0]["limitations"] += (
    " Early landscapes use Viele’s retrospective wetland shading and the natural shoreline, streams and approximate Bowery alignment from Ratzer’s 1766–67 survey. The path is documented earlier. These features show context and do not date individual changes in land cover."
)
for item in items[4:6]:
    item.setdefault("related", []).extend(
        [
            [
                "NYPL property atlases · individual sheets and registration",
                "/atlas-sheets.json",
            ]
        ]
    )
    item["limitations"] += (
        " Colored areas traced from the 1855, 1880, 1885, 1886, 1887 and 1907 property atlases can represent groups of buildings. Atlas coverage is partial."
    )
(pub / "sources.json").write_text(
    json.dumps(items, indent=2, ensure_ascii=False) + "\n"
)
