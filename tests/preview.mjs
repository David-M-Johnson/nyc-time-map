import { chromium } from 'playwright'
const browser = await chromium.launch({ channel: process.env.CHROME_CHANNEL || 'chrome' })
try {
  const page = await browser.newPage({
    viewport: { width: 1200, height: 630 },
    reducedMotion: 'reduce',
  })
  await page.goto('http://127.0.0.1:4173/')
  await page.locator('main[data-observation="1660"]').waitFor()
  await page.locator('#evidence[data-ready="true"]').waitFor()
  await page.waitForLoadState('networkidle')
  await page.evaluate(async () => {
    await document.fonts.ready
    await new Promise(requestAnimationFrame)
  })
  await page.screenshot({ path: 'public/preview.jpg', quality: 89 })
} finally {
  await browser.close()
}
