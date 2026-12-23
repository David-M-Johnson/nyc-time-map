import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { chromium } from 'playwright'

const site = 'https://nycmap.davidmcqueston.com'
const query = '/?year=1854&lon=-74.0063&lat=40.70834&zoom=1&original=1'
if (!process.argv.includes('--primary-only')) {
  for (const domain of ['mcqueston.com', 'dmj68.org']) {
    for (const path of [query, '/preview.jpg']) {
      const url = 'https://nycmap.' + domain + path
      const response = await fetch(url, { redirect: 'manual' })
      assert.equal(response.status, 308, url)
      assert.equal(response.headers.get('location'), site + path, url)
    }
    console.log('Verified redirect for nycmap.' + domain)
  }
}
for (const path of [
  '',
  'preview.jpg',
  'sources.json',
  'reference/start.json',
  'reference/later.json',
  'continuous/tiles/1887.json',
  'evidence/detail/index.json',
  'evidence/wide/city.json',
  'plates/1660.json',
  'plates/1767.json',
  'reference/planning.json',
  'evidence/wide/2026/0_0.bin.packed',
  'originals/1660.webp',
  'robots.txt',
]) {
  const response = await fetch(site + '/' + path)
  assert.equal(response.status, 200, path)
  if (!path) assert.ok(response.headers.has('content-security-policy'))
  assert.ok(
    Buffer.from(await response.arrayBuffer()).equals(
      await readFile('dist/' + (path || 'index.html')),
    ),
    path + ' differs from build',
  )
}
const browser = await chromium.launch({ channel: 'chrome' })
try {
  const p = await browser.newPage()
  const errors = []
  p.on('pageerror', (e) => errors.push(e.message))
  p.on('response', (r) => {
    if (r.status() >= 400) errors.push(r.status() + ' ' + r.url())
  })
  p.on('console', (m) => {
    if (m.type() === 'error') errors.push(m.text().slice(0, 160))
  })
  await p.goto(site)
  await p.locator('#rewind').waitFor({ state: 'detached' })
  await p.locator('main[data-observation="1660"] #evidence[data-ready="true"]').waitFor()
  assert.equal(await p.locator('#reconstruction').getAttribute('aria-pressed'), 'true')
  await p.keyboard.press('ArrowRight')
  await p.locator('main[data-observation="1695"] #evidence[data-ready="true"]').waitFor()
  const play = p.locator('.timeline__play')
  await play.click()
  for (const selector of ['#original', '#reconstruction']) {
    await p.locator(selector).click()
    await p.waitForSelector(selector + '[aria-pressed="true"]')
    assert.equal(await play.getAttribute('aria-label'), 'Pause timeline')
    const year = Number(await p.locator('#year').textContent())
    await p.waitForFunction(
      (start) => Number(document.querySelector('#year').textContent) > start,
      year,
    )
  }
  await play.click()
  await p.goto(site + '/?year=1887&original=1&zoom=.18')
  await p.locator('main.original[data-observation="1887"] #evidence[data-ready="true"]').waitFor()
  assert.ok(
    await p.evaluate(() =>
      performance
        .getEntriesByType('resource')
        .some((r) => r.name.includes('/continuous/tiles/') && r.name.endsWith('.webp')),
    ),
  )
  await p.goto(site + query)
  await p.locator('main.original[data-observation="1854"] #evidence[data-ready="true"]').waitFor()
  await p.waitForLoadState('networkidle')
  await p.locator('#reconstruction').click()
  await p.locator('main:not(.original) #evidence[data-ready="true"]').waitFor()
  await p.waitForLoadState('networkidle')
  await p.goto(site + '/?year=2026&zoom=.043&lon=-73.98&lat=40.704')
  await p.locator('main[data-observation="2026"] #evidence[data-ready="true"]').waitFor()
  const count = await p.locator('#evidence').getAttribute('data-count')
  assert.ok(Number(count) > 900000)
  const slider = p.getByRole('slider')
  await slider.press('Shift+ArrowUp')
  await p.locator('main[data-observation="2025"] #evidence[data-ready="true"]').waitFor()
  assert.ok(
    await p.evaluate(() =>
      performance.getEntriesByType('resource').some((r) => r.name.includes('/wide/changes/')),
    ),
  )
  await slider.press('Shift+ArrowDown')
  await p.locator('main[data-observation="2026"] #evidence[data-ready="true"]').waitFor()
  assert.equal(await p.locator('#evidence').getAttribute('data-count'), count)
  assert.deepEqual(errors, [])
  console.log('Verified production assets, atlas, timeline, original sheets and map controls')
} finally {
  await browser.close()
}
