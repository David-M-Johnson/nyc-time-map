// Check the renderer independently of the offline cutline comparison.
import { chromium } from 'playwright'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
const site = process.env.ATLAS_URL || 'http://127.0.0.1:4173'
const catalog = JSON.parse(await readFile('public/mosaic/index.json'))
const browser = await chromium.launch({ channel: 'chrome' })
try {
  const page = await browser.newPage({
    viewport: { width: 1200, height: 900 },
    reducedMotion: 'reduce',
  })
  const errors = []
  page.on('pageerror', (e) => errors.push(e.message))
  page.on('response', (r) => {
    if (r.status() >= 400) errors.push(r.url())
  })
  await page.goto(site + '/?original=0&year=1828&lon=-73.968&lat=40.697&zoom=.025')
  const slider = page.getByRole('slider')
  for (let y = 1828; y <= 1898; y++) {
    if (y > 1828) await slider.press('Shift+ArrowDown')
    await page.locator('main[data-observation="' + y + '"] #evidence[data-ready="true"]').waitFor()
    const year = catalog.years.filter((n) => n <= y).at(-1)
    const keys = JSON.parse(await readFile('public/mosaic/' + year + '.json')).map((row) => row[0])
    const expected = keys.filter(
      (k) =>
        ['regional', 'district'].includes(catalog.sources[k].kind) &&
        k !== 'context-14721' &&
        y < 1898,
    )
    const seen = await page.locator('#reference').getAttribute('data-districts')
    assert.deepEqual(
      new Set(seen.split(' ').filter(Boolean)),
      new Set(expected),
      String(y) + ' ' + seen + ' vs ' + expected,
    )
  }
  assert.deepEqual(errors, [])
  console.log('All annual district sheet sets matched from 1828 through 1898.')
} finally {
  await browser.close()
}
