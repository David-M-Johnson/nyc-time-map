# Development

[Atlas](https://nycmap.davidmcqueston.com/) · [Sources and methods](methods.md) · [Data checks](validation.md)

## Run the site

Use Node.js 24 and npm from the project root. The browser loads the prepared maps directly from `public/`. Detailed modern aerial imagery also uses the City of New York’s ArcGIS tiles. A local overview stays visible while they load.

```sh
npm ci
npm run dev
```

Vite prints the local address. For a production preview, stop the development server and run

```sh
npm run build
npm run preview -- --host 127.0.0.1 --port 4173 --strictPort
```

Try [Lower Manhattan in 1854](http://127.0.0.1:4173/?year=1854&lon=-74.0063&lat=40.70834&zoom=1&original=0). Scroll over the map to zoom and over the timeline to change years. Space starts or pauses playback. With the timeline focused, Shift and an arrow key move one year at a time. Select the year to reset the camera.

## Where to start in the code

| Task | Files |
| --- | --- |
| Follow a change of year from the timeline to the map | [Timeline](../src/timeline.ts), [application state](../src/main.ts), [camera](../src/framing.ts) |
| See how historical sheets fit together | [Registration](../scripts/mosaic_sources.py), [sheet selection](../scripts/mosaic.py), [viewer](../src/mosaic.ts) |
| Check why a footprint appears or disappears | [Record matching](../scripts/evidence.py), [visibility](../scripts/visibility.py), [building information](../src/stories.ts) |
| Trace a citywide render | [Overview generation](../scripts/overviews.mjs), [change encoding](../scripts/city-changes.mjs), [playback](../src/city.ts) |

## Testing

After building, run these commands with Google Chrome installed. Playwright starts a preview on port 4173 if one is not running.

```sh
npm test
node tests/city.mjs
```

With the preview running, `node tests/assets.mjs` checks every served file against the build. `node tests/loading.mjs` measures six cold starts under network throttling. `node tests/performance.mjs` measures pan, zoom and timeline playback. Use `DPR=2` to test a high-density display.

The Python checks read the published data. They run without a download of the original surveys. Use Python 3.13 and [uv](https://docs.astral.sh/uv/) to install the pinned packages.

```sh
uv venv --python 3.13
uv pip install -r requirements.txt
.venv/bin/python -m unittest discover tests
```

The [GitHub workflow](../.github/workflows/checks.yml) builds the site and runs the citywide playback and Python checks. Run the Chrome suite locally for UI changes.

## Building and hosting

The build type-checks the TypeScript, bundles the app, splits the initial reference data and packs the building tiles. Each packed tile is decoded and checked against its original bytes. The raw tiles remain available for browsers without streaming decompression.

The viewer has six citywide snapshots, for 1898, 1947, 1967, 2000, 2010 and 2026. It can start at a snapshot and apply the changes in either direction. At street level it loads individual vector tiles. During a gesture the renderer draws a margin around the map and redraws labels at screen resolution.

Serve the contents of `dist/` at the site root. Preserve the [asset headers](../public/_headers). Serve `.bin.packed` as opaque bytes without a gzip Content-Encoding header. The browser decompresses the payload once. Different Node versions can produce different compressed bytes and filenames from identical geometry. For a byte comparison with the current deployment, build with Node 25.9.0.

The live atlas runs on Cloudflare. The [redirect worker](../deployment/redirect.js) forwards the alternate domains to the canonical URL. After a deployment, `node tests/production.mjs` checks the redirects, sample assets and interactive controls. Use `--primary-only` to skip the aliases.

## Rebuilding geographic data

Most changes only need the web build. The [geographic pipeline](geography.md) is for updating the surveys and city records. It uses external services, GDAL and a local archive that is excluded from Git.
