import { chromium } from 'playwright'
import { mkdir, writeFile } from 'node:fs/promises'
const root = process.argv[2] || 'cache/visual'
await mkdir(root, { recursive: true })
const browser = await chromium.launch({ channel: 'chrome' })
try {
  for (const [name, query] of Object.entries({
    city: '&lon=-73.968&lat=40.697&zoom=.032',
    detail: '&lon=-74.01&lat=40.707&zoom=.42',
    auto: '',
  })) {
    const page = await browser.newPage({
      viewport: { width: 960, height: 720 },
      reducedMotion: 'reduce',
    })
    await page.exposeFunction('saveFrame', (file, url) =>
      writeFile(root + '/' + name + file + '.jpg', Buffer.from(url.split(',')[1], 'base64')),
    )
    await page.goto(
      (process.env.ATLAS_URL || 'http://127.0.0.1:4173') + '/?original=1&year=1660' + query,
    )
    await page.locator('main[data-observation="1660"]').waitFor()
    const result = await page.evaluate(async () => {
      const main = document.querySelector('main'),
        slider = document.querySelector('[role=slider]'),
        e = document.querySelector('#evidence'),
        canvas = document.querySelector('#atlas')
      const frame = document.createElement('canvas')
      frame.width = canvas.width
      frame.height = canvas.height
      const c = frame.getContext('2d', { willReadFrequently: true }),
        next = () => new Promise(requestAnimationFrame)
      const sheet = document.createElement('canvas'),
        g = sheet.getContext('2d')
      sheet.width = 1440
      sheet.height = 1140
      const seen = new Map(),
        rows = []
      for (let y = 1660; y <= 2026; y++) {
        if (y > 1660)
          slider.dispatchEvent(
            new KeyboardEvent('keydown', {
              key: 'ArrowRight',
              shiftKey: true,
              bubbles: true,
              cancelable: true,
            }),
          )
        const start = performance.now()
        while (+main.dataset.observation !== y || e.dataset.ready !== 'true') {
          if (performance.now() - start > 40000) throw Error('not ready ' + y)
          await next()
        }
        await next()
        c.drawImage(canvas, 0, 0)
        c.drawImage(document.querySelector('#labels'), 0, 0, frame.width, frame.height)
        const pixels = c.getImageData(0, 0, canvas.width, canvas.height).data
        const hash = Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', pixels)))
          .map((v) => v.toString(16).padStart(2, '0'))
          .join('')
        if (!seen.has(hash)) {
          const i = seen.size % 12,
            x = (i % 4) * 360,
            t = Math.floor(i / 4) * 285
          if (!i) {
            g.fillStyle = '#fff'
            g.fillRect(0, 0, 1440, 1140)
          }
          g.drawImage(frame, x, t, 360, 265)
          g.fillStyle = '#111'
          g.font = 'bold 16px sans-serif'
          g.fillText(y, x + 5, t + 282)
          seen.set(hash, y)
          await window.saveFrame(y, frame.toDataURL('image/jpeg', 0.95))
          if (i === 11)
            await window.saveFrame(
              '-group' + Math.floor((seen.size - 1) / 12),
              sheet.toDataURL('image/jpeg', 0.94),
            )
        }
        rows.push({ y, hash, frame: seen.get(hash), sheets: e.dataset.sheets })
      }
      if (seen.size % 12)
        await window.saveFrame(
          '-group' + Math.floor(seen.size / 12),
          sheet.toDataURL('image/jpeg', 0.94),
        )
      return rows
    })
    await writeFile(root + '/' + name + '.json', JSON.stringify(result, null, 1))
    console.log(name, result.length, new Set(result.map((r) => r.hash)).size)
    await page.close()
  }
} finally {
  await browser.close()
}
