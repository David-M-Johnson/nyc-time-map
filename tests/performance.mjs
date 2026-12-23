import { chromium } from 'playwright'
const browser = await chromium.launch({ channel: 'chrome' })
try {
  const p = await browser.newPage({
    viewport: { width: 1440, height: 900 },
    deviceScaleFactor: Number(process.env.DPR || 1),
  })
  p.on('pageerror', (e) => {
    throw e
  })
  for (const [name, year, lon, lat, z] of [
    ['scan', 1854, -74.0063, 40.708, 0.25],
    ['perris', 1854, -74.0063, 40.708, 1],
    ['seaport', 2026, -74.0031, 40.7079, 4.4],
    ['district', 1950, -73.988, 40.738, 0.34],
    ['borough', 2005, -73.977, 40.73, 0.11],
    ['city', 2026, -73.98, 40.704, 0.043],
  ]) {
    if (process.argv.length > 2 && !process.argv.slice(2).includes(name)) continue
    const t = Date.now()
    await p.goto(
      (process.env.ATLAS_URL || 'http://127.0.0.1:4173') +
        '/?original=' + (name === 'scan' ? 1 : 0) + '&year=' +
        year +
        '&lon=' +
        lon +
        '&lat=' +
        lat +
        '&zoom=' +
        z,
    )
    const ready = async () => {
      await p.locator('#evidence[data-ready=true]').waitFor({ timeout: 30000 })
      await p.evaluate(() => document.fonts.ready)
    }
    await ready()
    const first = Date.now() - t
    await p.waitForTimeout(200)
    const count = await p.locator('#evidence').getAttribute('data-count')
    await p.screenshot({ path: (process.env.SHOTS || 'cache/after') + '-' + name + '.png' })
    for (const action of ['pan', 'zoom', 'timeline']) {
      const result = await p.evaluate(async (action) => {
        const map = document.querySelector('#map')
        const tick = () => new Promise((r) => requestAnimationFrame(r))
        let last = await tick(),
          frames = []
        for (let i = 0; i < 48; i++) {
          if (action === 'pan')
            document.dispatchEvent(new KeyboardEvent('keydown', { key: 'd' }))
          if (action === 'zoom')
            map.dispatchEvent(
              new WheelEvent('wheel', {
                bubbles: true,
                cancelable: true,
                deltaY: i < 24 ? -4 : 4,
                clientX: 775,
                clientY: 550,
              }),
            )
          if (action === 'timeline')
            document.querySelector('[role=slider]').dispatchEvent(
              new KeyboardEvent('keydown', {
                key: i < 24 ? 'ArrowUp' : 'ArrowDown',
                shiftKey: true,
                bubbles: true,
              }),
            )
          const now = await tick()
          frames.push(now - last)
          last = now
        }
        frames.sort((a, b) => a - b)
        return {
          avg: Math.round(frames.reduce((a, b) => a + b, 0) / frames.length),
          p95: Math.round(frames[45]),
        }
      }, action)
      const settle = Date.now()
      await p.evaluate(
        () => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))),
      )
      await ready()
      console.log(name, action, first, count, result, Date.now() - settle)
    }
  }
} finally {
  await browser.close()
}
