import { chromium } from 'playwright'
const browser = await chromium.launch({ channel: process.env.CHROME_CHANNEL || 'chrome' })
const specs = [
  ['atlas', 1440, 900, 1854],
  ['scale', 1280, 850, 2024, 1, 1],
  ['narrow', 320, 640, 1660],
  ['desktop', 1586, 992, 1660],
  ['new-amsterdam', 1280, 820, 1660],
  ['eighteenth', 1280, 820, 1755],
  ['goerck-phone', 390, 844, 1803],
  ['goerck', 1280, 820, 1803],
  ['transition', 1280, 820, 1886],
  ['survey', 1280, 820, 1898],
  ['regional', 1440, 900, 1947, 1, 1],
  ['brooklyn', 1280, 820, 2026, 1, 3],
  ['topo', 1280, 820, 1947],
  ['modern', 1440, 900, 2026],
  ['neighborhood', 1366, 768, 1854, 2.5],
  ['tablet', 820, 1180, 1660],
  ['phone', 390, 844, 1660],
]
try {
  const page = await browser.newPage({ reducedMotion: 'reduce' })
  page.on('pageerror', (e) => console.error('Page error:', e))
  for (const [name, width, height, year, zoom = 1, area = 0] of specs) {
    if (process.argv.length > 2 && !process.argv.slice(2).includes(name)) continue
    await page.setViewportSize({ width, height })
    const query = new URLSearchParams({ year: String(year) })
    if (area) query.set('area', String(area))
    else query.set('zoom', String(zoom))
    if (!['desktop', 'tablet', 'phone', 'narrow'].includes(name)) query.set('original', '0')
    await page.goto('http://127.0.0.1:4173/' + (query.has('original') ? '?' + query : ''))
    await page
      .locator('#year')
      .filter({ hasText: String(year) })
      .waitFor({ timeout: 6000 })
    await page.waitForLoadState('networkidle')
    await page.locator('#evidence[data-ready="true"]').waitFor({ timeout: 8000 })
    await page.evaluate(async () => {
      await document.fonts.ready
      await new Promise(requestAnimationFrame)
    })
    await page.screenshot({ path: 'screenshots/' + name + '.png' })
    console.log(name)
  }
} finally {
  await browser.close()
}
