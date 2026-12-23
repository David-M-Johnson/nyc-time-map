# What the map can tell you

[Explore the atlas](https://nycmap.davidmcqueston.com/) · [Sources and methods](methods.md) · [Run the tests](development.md#testing)

The date of a survey is often the earliest date I can put on a building. Some streets were drawn before they opened. Other features disappear because the next survey covered less ground. The timeline makes those changes easy to see, but it takes a second source to explain them.

## Following a building

Compare the Metropolitan Museum of Art in [1880](https://nycmap.davidmcqueston.com/?year=1880&lon=-73.96365&lat=40.77949&zoom=3.5&original=0), [1926](https://nycmap.davidmcqueston.com/?year=1926&lon=-73.96365&lat=40.77949&zoom=3.5&original=0) and [2025](https://nycmap.davidmcqueston.com/?year=2025&lon=-73.96365&lat=40.77949&zoom=3.5&original=0). The [museum’s wing plan](https://www.nyc.gov/assets/lpc/downloads/pdf/presentation-materials/20241217/1000-Fifth-Avenue.pdf#page=8) let me approximate the exterior in 19 stages between 1880 and 1987. From 1990, I use the current footprint. The [1863 commissioners’ report](https://www.nyc.gov/html/records/pdf/govpub/4085annual_report_manhattan_central_park_1863.pdf#page=80) helped date the transverses and main drives through Central Park.

Most buildings have much less documentation. In the [comparison with tax lots and landmark records](../data/year-review.json), 3,439 of 592,144 comparable tax lot dates differed from the reported year by over a decade. The same was true of 936 of 23,847 landmark dates. These groups overlap. The [review table](../data/date-review.csv) records each discrepancy and the [date decisions](../data/reconciled-dates.json) preserve the original dates.

## Checking the whole city

The [annual audit](../data/chronology.json) counts the outlines eligible for display each year, before clipping to the shoreline or the visible part of the map. The [borough totals](../data/borough-years.csv) also track streets and parks. Early hand-drawn blocks and property groups can each stand for several buildings.

| Year | What changes on the map | How to read it |
| --- | --- | --- |
| 1852–1854 | Individual outlines increase by 14,156, 19,628 and 25,390 in successive years. | The Perris surveys introduce new evidence across whole districts. |
| 1885–1907 | Groups of buildings appear together, particularly in [Williamsburg in 1887](https://nycmap.davidmcqueston.com/?year=1887&lon=-73.962267&lat=40.711449&zoom=.94&original=0). | A property sheet dates an observation. Earlier construction remains possible. |
| 1947, 1967, 2000 | Street coverage changes substantially. | New regional surveys and Census files change which streets can be traced. |
| 2026 | The current inventory takes over. It adds 608 outlines and retires 14,901 outlines and 10,149 groups. | Of the additions, 441 carry a 2026 date and 167 have no earlier evidence. Retiring an outline here does not establish a demolition date. |

## Checking the geometry

The [published geometry audit](../data/quality.json) covers 1,315,030 records and all 367 years. The number of records exceeds the number of buildings because surveys revisit sites and some drawings represent groups.

- **Registration.** Leaving out one control point at a time gave median offsets of 65 m for the 1767 plan, 57.6 m for 1797 and 42 m for 1817. Use these maps for neighborhood comparisons. The earlier outer borough surveys are sparse.
- **Overlaps.** The [visibility tests](../tests/test_visibility.py) check whether competing records can appear at the same time. The [geometry review](../data/rings.json) documents 504 repaired outlines and 39 that were withheld. Small shared-wall discrepancies remain possible.
- **Streets.** Of 41,595 sections checked, the [street review](../public/reference/street-review.json) flagged 255 intersections involving 212 records. Underpasses, internal drives and registration errors can all put a road through a footprint on a map.
- **Scans.** The [mosaic index](../public/mosaic/index.json) lists 334 scans across 39 editions. The [annual browser check](../data/original-map-years.csv) compares the first frame with the loaded view. A continuous image can still contain misaligned streets.

## A rendering check

An early version gave new NYPL surveys a temporary darker tint. It looked as though a large part of Lower Manhattan had changed in 1894. The viewer now keeps the same shade across one-to-one survey matches. Compare [Spruce Street before](images/roof-before-1895.png) and [after the fix](images/roof-after-1895.png), or [open the same location](https://nycmap.davidmcqueston.com/?year=1895&lon=-74.00435&lat=40.710575&zoom=5.45&original=0). These comparison images show earlier versions of the interface.

The [timeline test](../tests/city.mjs) compares the compressed city views with the underlying geometry, runs the dates forward and backward, then checks the starting state again. The [browser tests](../tests/atlas.spec.ts) cover selection, map alignment, touch controls, deep links and recovery from missing tiles.
