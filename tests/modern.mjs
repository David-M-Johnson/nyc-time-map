import assert from 'node:assert/strict'
import { chromium } from 'playwright'
const site = process.env.SITE || 'http://127.0.0.1:4173'
const browser = await chromium.launch({ channel: 'chrome' })
try {
  const p = await browser.newPage({ viewport: { width: 1000, height: 740 } })
  const errors = []
  p.on('pageerror', (e) => errors.push(e.message))
  p.on('response', (r) => {
    if (r.status() >= 400) errors.push(r.url())
  })
  for (const mode of ['aerial', 'satellite', 'topo']) {
    const start = mode === 'topo' ? 2012 : 2000
    await p.goto(
      site + '/?year=' + start + '&original=1&survey=' + mode + '&lon=-73.968&lat=40.697&zoom=.032',
    )
    for (let year = start; year <= 2026; year++) {
      if (year > start) await p.getByRole('slider').press('Shift+ArrowDown')
      await p
        .locator('main.original[data-observation="' + year + '"] #evidence[data-ready=true]')
        .waitFor({ timeout: 16000 })
      const ids = (await p.locator('#evidence').getAttribute('data-sheets')).split(' ')
      assert.equal(await p.locator('#survey').inputValue(), mode)
      if (mode === 'topo') {
        assert.equal(ids.length, 21)
        assert(ids.every((id) => id.startsWith('topo-') && Number(id.split('-')[1]) <= year))
      } else if (mode === 'satellite')
        assert.deepEqual(ids, ['sat-' + (year >= 2025 ? 2025 : Math.floor(year / 10) * 10)])
      else
        assert.deepEqual(ids, [
          String(year < 2002 ? 1996 : Math.min(2024, 2 * Math.floor(year / 2))),
        ])
      const ink = await p.locator('#atlas').evaluate((el) => {
        const ctx = el.getContext('2d')
        const pixels = ctx.getImageData(0, 0, el.width, el.height).data
        let dark = 0
        for (let i = 0; i < pixels.length; i += 16) if (pixels[i] < 165 && pixels[i + 3]) dark++
        return dark
      })
      assert(ink > 100, mode + ' ' + year + ' blank')
    }
    console.log(mode, start, 'through 2026 passed')
  }
  assert.deepEqual(errors, [])
} finally {
  await browser.close()
}
