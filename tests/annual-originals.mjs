// Exercise each calendar year through the actual timeline, including the
// first painted frame (a settled screenshot alone misses blank transitions).
import { chromium } from 'playwright'
import assert from 'node:assert/strict'
import { mkdir, readFile, writeFile } from 'node:fs/promises'
const site = process.env.ATLAS_URL || 'http://127.0.0.1:4173'
const catalog = JSON.parse(await readFile('public/mosaic/index.json'))
const years = catalog.years

await mkdir('cache/review', { recursive: true })
const sheets = new Map(
  await Promise.all(
    years.map(async (year) => [
      year,
      JSON.parse(await readFile('public/mosaic/' + year + '.json')).map((x) => x[0]),
    ]),
  ),
)
const browser = await chromium.launch({ channel: 'chrome' })
const report = {}
const errors = []
try {
  for (const [name, query] of Object.entries({
    city: '&lon=-73.968&lat=40.697&zoom=.032',
    downtown: '&lon=-74.01&lat=40.707&zoom=1',
    automatic: '',
  })) {
    const p = await browser.newPage({
      viewport: { width: 960, height: 720 },
      reducedMotion: 'reduce',
    })
    p.on('pageerror', (e) => errors.push(e.message))
    p.on('response', (r) => {
      if (r.status() >= 400) errors.push(r.url())
    })
    await p.goto(site + '/?original=1&year=1660' + query)
    await p.locator('main[data-observation="1660"]').waitFor()
    report[name] = await p.evaluate(async () => {
      const main = document.querySelector('main'),
        slider = document.querySelector('[role=slider]'),
        evidence = document.querySelector('#evidence'),
        canvas = document.querySelector('#atlas')
      const c = document.createElement('canvas').getContext('2d', { willReadFrequently: true })
      c.canvas.width = canvas.width
      c.canvas.height = canvas.height
      function ink() {
        c.drawImage(canvas, 0, 0)
        const data = c.getImageData(0, 0, canvas.width, canvas.height).data
        let n = 0
        for (let i = 0; i < data.length; i += 4) if (data[i] < 180 && data[i + 3] > 0) n++
        return n
      }
      const result = []
      const frame = () => new Promise(requestAnimationFrame)
      for (let y = 1660; y <= 2026; y++) {
        if (y !== 1660)
          slider.dispatchEvent(
            new KeyboardEvent('keydown', {
              key: 'ArrowRight',
              shiftKey: true,
              bubbles: true,
              cancelable: true,
            }),
          )
        const start = performance.now()
        while (+main.dataset.observation !== y) {
          if (performance.now() - start > 20000) throw Error('year ' + y)
          await frame()
        }
        const first = ink()
        while (evidence.dataset.ready !== 'true') {
          if (performance.now() - start > 30000) throw Error('loading ' + y)
          await frame()
        }
        const ids = evidence.dataset.sheets.split(' ').filter(Boolean)
        result.push({
          year: y,
          original: main.classList.contains('original'),
          first,
          settled: ink(),
          ids,
          href: document.querySelector('#original').getAttribute('href'),
        })
      }
      return result
    })
    await p.close()
    const rows = report[name]
    console.log(
      name,
      rows.length,
      'first paint gaps',
      rows.filter((r) => r.first < r.settled * 0.5).map((r) => r.year),
      'blank',
      rows.filter((r) => !r.settled).map((r) => r.year),
    )
    for (const { year, first, settled, original, ids, href } of rows) {
      const edition = years.filter((y) => y <= year).at(-1)
      if (!original || !/^https?:/.test(href)) errors.push([name, year, 'mode or link'])
      if (year >= 2000) {
        if (
          !first ||
          !settled ||
          ids.length !== 1 ||
          Number(ids[0]) !== (year < 2002 ? 1996 : Math.min(2024, Math.floor(year / 2) * 2)) ||
          !href.startsWith('https://tiles.arcgis.com/')
        )
          errors.push([name, year, 'data link'])
        continue
      }
      if (!settled || first < settled * 0.5) errors.push([name, year, 'blank'])
      if (
        !ids.length ||
        ids.some((id) => !sheets.get(edition).includes(id) || catalog.sources[id].year > year)
      )
        errors.push([name, year, 'sheets'])
      if (name === 'city' && ids.length !== sheets.get(edition).length)
        errors.push([name, year, 'expected', sheets.get(edition).length, 'got', ids.length])
    }
  }
} finally {
  await browser.close()
  await writeFile('cache/review/annual-originals.json', JSON.stringify(report))
}
assert.deepEqual(errors.slice(0, 12), [])

const table = [
  'year,mode,edition,city_sheets,downtown_sheets,automatic_sheets,city_first_ink_ratio,downtown_first_ink_ratio,automatic_first_ink_ratio,data_url',
]
for (const [i, row] of report.city.entries()) {
  const views = [row, report.downtown[i], report.automatic[i]]
  const edition = years.filter((y) => y <= row.year).at(-1)
  table.push(
    [
      row.year,
      row.year >= 2000 ? 'aerial' : 'scan',
      row.year >= 2000 ? row.ids[0] : edition,
      ...views.map((v) => v.ids.length),
      ...views.map((v) => (v.original ? (v.first / v.settled).toFixed(3) : '')),
      row.year >= 2000 ? row.href : '',
    ].join(','),
  )
}
await writeFile('data/original-map-years.csv', table.join('\n') + '\n')
