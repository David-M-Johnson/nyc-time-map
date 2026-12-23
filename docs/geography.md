# Rebuilding the geography

[Development](development.md) · [Source catalog](../public/sources.json) · [Validation](validation.md)

A normal installation uses the published files in `public/`. The full pipeline downloads and processes the original sources. Live APIs change and some registration inputs require the reviewed local cache. A fresh download can produce a different atlas. Keep a backup of the current data before replacing it, and run this workflow in a separate checkout.

## Source requirements

Use the [Python setup](development.md#testing), GDAL with `gdalwarp` and GeoPDF support, network access and at least 20 GB free for inputs and intermediate files. The local archive includes the inventory selection, dated municipal releases, NYPL exports, registered scans and regional RGB grids. To reproduce a reviewed run, restore that archive under `cache/`.

The source check reads `cache/vision/warper`, `cache/bi-full.geojson` and `cache/inventory.json`. The first two come from the atlas and city acquisition steps. Select a reviewed release before running the inventory refresh.

## Refresh records

Run `npm run check:sources` to compare seven publication versions and the two local NYPL exports. Run `npm run refresh:buildings` to stage the city inventories by publication date, check every object ID range and confirm aggregate counts and version stability. Review changes by BIN and geometry. Object IDs can be reassigned between publications. Run `.venv/bin/python scripts/refresh_inventory.py --select` to derive the site and undated records and switch the local input pointer. The prior snapshot remains available.

After reviewing any other changed inputs and rebuilding affected layers, run `.venv/bin/python scripts/check_sources.py --accept-reviewed` and `sh scripts/rebuild_inventory.sh`. Run `npm run check:sources` again before publication. A new NYPL export needs a new coverage review and regeneration of affected prints, cutlines, textures and traces. Metadata checks do not find uncatalogued material. No scheduled publication is enabled.

## Processing order

Run from the project root with the Python environment already created. These steps write to `data/` and `public/`. Some steps require existing control points and intermediate rasters.

```sh
.venv/bin/python scripts/build.py
.venv/bin/python scripts/acquire_city.py
.venv/bin/python scripts/record_sources.py
.venv/bin/python scripts/story_sources.py
.venv/bin/python scripts/planning_sources.py
.venv/bin/python scripts/regional.py
.venv/bin/python scripts/atlas_scans.py brooklyn manhattan bronx queens richmond 15264 15327 14716 16216
.venv/bin/python scripts/ink.py
.venv/bin/python scripts/country.py
.venv/bin/python scripts/context.py
.venv/bin/python scripts/basemap.py
.venv/bin/python scripts/districts.py
.venv/bin/python scripts/growth.py
.venv/bin/python scripts/planning.py
.venv/bin/python scripts/evidence.py
.venv/bin/python scripts/atlas_groups.py
.venv/bin/python scripts/mosaic_images.py
.venv/bin/python scripts/atlas_originals.py
.venv/bin/python scripts/overview.py
.venv/bin/python scripts/chronology.py
.venv/bin/python scripts/year_review.py
.venv/bin/python scripts/street_review.py
.venv/bin/python scripts/stories.py
.venv/bin/python scripts/catalog.py
.venv/bin/python scripts/mosaic_sources.py
.venv/bin/python scripts/colonial.py
.venv/bin/python scripts/mosaic.py
# Requires cached registration inputs and regional RGB grids
.venv/bin/python scripts/continuous.py
.venv/bin/python scripts/barber_print.py
.venv/bin/python scripts/city_prints.py
.venv/bin/python scripts/district_prints.py
.venv/bin/python scripts/blend_surveys.py
.venv/bin/python scripts/district_ink.py
.venv/bin/python scripts/quality.py
.venv/bin/python -m unittest discover tests
```

For modern imagery, run `.venv/bin/python scripts/modern.py` and `.venv/bin/python scripts/modern_surveys.py topo sat` after the reference boundary is built. Run `node tests/modern.mjs` with the production preview running to check each imagery year.

The [release checks](../data/quality.json) record counts for the shipped geometry, unresolved street conflicts, survey dates and registration checks. The overview step dates Perris records before compiling the display index and wide tiles together. The chronology step writes the [annual audit](../data/chronology.json). Review any new large changes flagged by the tests against the corresponding plans and update the documented findings. Rebuild both after any change to the ledger or road evidence. The first step builds the original study plates and label references. The early scans use registered junctions and thin-plate splines in [data/traces.py](../data/traces.py). Single withheld junctions measure local error only. The common east/south plane uses 0.68 units per metre near 40.707° N, 74.010° W. The browser rotates six degrees. Regional maps have an overview and 2,048-unit detail tiles. Building records occupy independent 1,024-unit tiles.

Keep the local cache for an exact reproduction. Municipal APIs are live. For a new inventory, use a fresh cache so paginated records and partition batches cannot mix releases. Review dates, counts, source terms and early [checksums](../data/checksums.json) before publishing. Rebuild the frontend after geographic changes.
