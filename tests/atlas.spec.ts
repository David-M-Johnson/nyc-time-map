import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { test, expect, type Page } from '@playwright/test'
const failures: string[] = []
const ready = async (p: Page, y: number) => {
  await expect(p.locator('main')).toHaveAttribute('data-observation', String(y))
  await expect(p.locator('#year')).toHaveText(String(y))
  await expect(p.getByRole('slider')).toHaveAttribute('aria-valuenow', String(y))
  await expect.poll(() => new URL(p.url()).searchParams.get('year')).toBe(String(y))
}
async function coverage(page: Page) {
  await page.evaluate(async () => {
    await document.fonts.ready
    await new Promise(requestAnimationFrame)
  })
  return page.locator('#evidence').evaluate((el) => {
    const c = el as HTMLCanvasElement
    // Repeated readbacks on the live canvas switch Chrome to a different
    // antialiasing backend. Sample a copy without changing the rendering path.
    const copy = document.createElement('canvas')
    copy.width = c.width
    copy.height = c.height
    const context = copy.getContext('2d', { willReadFrequently: true })!
    context.drawImage(c, 0, 0)
    const data = context.getImageData(0, 0, c.width, c.height).data
    let total = 0,
      edges = 0,
      hash = 0
    for (let i = 3; i < data.length; i += 4) {
      total += data[i]
      if (i >= 7 && Math.abs(data[i] - data[i - 4]) > 70) edges++
      hash = Math.imul(hash ^ data[i], 16777619)
    }
    return { total, edges, hash }
  })
}
const camera = (p: Page) => ['lon', 'lat', 'zoom'].map((k) => new URL(p.url()).searchParams.get(k))
test.beforeEach(async ({ page }) => {
  failures.length = 0
  page.on('pageerror', (e) => failures.push(e.message))
  page.on('response', (r) => {
    if (r.status() >= 400) failures.push(r.url())
  })
})
test.afterEach(() => {
  expect(failures).toEqual([])
})

test('smooth wheel, cumulative detail, reversibility and adjacent preloading', async ({ page }) => {
  const loaded: string[] = []
  page.on('request', (r) => loaded.push(r.url()))
  await page.goto('/?original=0&year=1854')
  await ready(page, 1854)
  const count = async () => {
    await expect(page.locator('#evidence')).toHaveAttribute('data-ready', 'true')
    return Number(await page.locator('#evidence').getAttribute('data-count'))
  }
  const initial = await count()
  const initialInk = await coverage(page)
  expect(initial).toBeGreaterThan(10000)
  const start = camera(page)
  await expect.poll(() => loaded.some((s) => s.endsWith('/region/1898/labels.json'))).toBe(true)
  const rail = (await page.locator('footer').boundingBox())!
  expect(rail.x).toBeGreaterThan(1300)
  await expect(page.getByRole('slider')).toHaveAttribute('aria-orientation', 'vertical')
  await page.mouse.move(rail.x + 20, 330)
  await page.mouse.wheel(0, 640)
  await ready(page, 1886)
  // The 1857 survey can consolidate several earlier tracings at the same site.
  // Guard visible coverage and fine detail, without rewarding duplicate records.
  await count()
  const laterInk = await coverage(page)
  expect(laterInk.total).toBeGreaterThan(initialInk.total * 0.7)
  expect(laterInk.edges).toBeGreaterThan(initialInk.edges * 0.75)
  await expect(page.locator('#caption')).toContainText('Manhattan · 1885 property map')
  await page.locator('#original').click()
  await expect(page.locator('main')).toHaveClass(/original/)
  await page.locator('#reconstruction').click()
  await expect(page.locator('main')).not.toHaveClass(/original/)
  await ready(page, 1886)
  expect(camera(page)).toEqual(start)
  await page.mouse.move(rail.x + 20, 330)
  await page.mouse.wheel(0, -640)
  await ready(page, 1854)
  expect(await count()).toBe(initial)
  // Chrome's path antialiasing can differ slightly after switching between
  // a source image and vector paths. Require the same count and ink coverage.
  const restored = await coverage(page)
  expect(Math.abs(restored.total / initialInk.total - 1)).toBeLessThan(0.02)
  expect(Math.abs(restored.edges / initialInk.edges - 1)).toBeLessThan(0.04)
  await page.keyboard.press('Home')
  await ready(page, 1660)
  await page.keyboard.press('End')
  await ready(page, 2026)
  await expect(page.locator('#original')).toHaveAttribute('href', /cityofnewyork.us/)
})
test('timeline scrub, keyboard, source image, dialogs and focus', async ({ page }) => {
  await page.goto('/?original=0&year=1854')
  await ready(page, 1854)
  const box = (await page.locator('.timeline__ruler').boundingBox())!
  await page.mouse.move(box.x + 23, box.y + box.height * 0.4)
  await page.mouse.down()
  await page.mouse.move(box.x + 23, box.y + (box.height * 6) / 10, { steps: 8 })
  await page.mouse.up()
  await ready(page, 1947)
  await page.getByRole('slider').press('ArrowRight')
  await ready(page, 1967)
  await page.getByRole('button', { name: 'Select 1803' }).click()
  await ready(page, 1803)
  const url = page.url()
  await page.locator('#original').click()
  await expect(page.locator('main')).toHaveClass(/original/)
  const signature = page.getByRole('navigation').getByRole('link', { name: 'DMJ' })
  await expect(signature).toBeVisible()
  await expect(signature).toHaveAttribute('href', 'https://davidmcqueston.com/')
  await expect(signature).toHaveAttribute('target', '_blank')
  await page.locator('#reconstruction').click()
  await expect(page.locator('main')).not.toHaveClass(/original/)
  await expect(signature).toBeVisible()
  for (const id of ['sources', 'about']) {
    await page.locator('#' + id).click()
    await expect(page.locator('dialog')).toBeVisible()
    if (id === 'about') {
      const credit = page.getByRole('link', { name: 'David McQueston Johnson', exact: true })
      await expect(credit).toHaveAttribute('href', 'https://mcqueston.com/')
      await expect(credit).toHaveAttribute('target', '_blank')
    }
    await page.keyboard.press('Escape')
    await expect(page.locator('dialog')).not.toBeVisible()
    await expect(page.locator('#' + id)).toBeFocused()
  }
  expect(page.url()).toBe(url)
})
test('geographic drag, zoom, reload and reset', async ({ page }) => {
  await page.goto('/?original=0&year=1854')
  await ready(page, 1854)
  await expect(page.locator('#plus, #minus, .zoom')).toHaveCount(0)
  const start = camera(page)
  await page.keyboard.press('=')
  await expect.poll(() => camera(page)[2]).toBe('1.360')
  await page.mouse.move(700, 400)
  await page.mouse.down()
  await page.mouse.move(765, 440, { steps: 4 })
  await page.mouse.up()
  await expect.poll(() => camera(page)[0]).not.toBe(start[0])
  const after = camera(page)
  await page.keyboard.press('ArrowLeft')
  await ready(page, 1803)
  expect(camera(page)).toEqual(after)
  await page.reload()
  await ready(page, 1803)
  expect(camera(page)).toEqual(after)
  await page.locator('#reset').click()
  await expect.poll(() => camera(page)).toEqual(start)
})
test('playback advances, pauses on manual change and stops at latest', async ({ page }) => {
  await page.goto('/?original=0&year=2000')
  await ready(page, 2000)
  const play = page.locator('.timeline__play')
  await play.click()
  await expect(play).toHaveAttribute('aria-label', 'Pause timeline')
  await expect
    .poll(async () => Number(await page.locator('#year').textContent()))
    .toBeGreaterThan(2000)
  await page.keyboard.press('ArrowLeft')
  await ready(page, 2000)
  await expect(play).toHaveAttribute('aria-label', 'Play timeline')
  await page.keyboard.press('ArrowRight')
  await ready(page, 2010)
  await play.click()
  await expect(play).toHaveAttribute('aria-label', 'Play timeline', { timeout: 12000 })
  await ready(page, 2026)
  await expect(play).toHaveAttribute('aria-label', 'Play timeline')
})
test('archive access and rendering under reduced motion', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.goto('/?original=0&year=1660')
  await ready(page, 1660)
  for (const year of [1660, 1695, 1755, 1803, 1854, 1898, 1947, 1967, 2000, 2010, 2026]) {
    await ready(page, year)
    if (year < 2000) {
      await page.locator('#original').click()
      await expect(page.locator('main')).toHaveClass(/original/)
      await page.keyboard.press('Escape')
      await expect(page.locator('main')).not.toHaveClass(/original/)
    } else await expect(page.locator('#original')).toHaveAttribute('href', /^https:/)
    expect(await page.locator('#atlas').evaluate((el) => el.getAnimations().length)).toBe(0)
    if (year !== 2026) await page.keyboard.press('ArrowRight')
  }
})
test('invalid links and recoverable data errors', async ({ page }) => {
  await page.goto('/?original=0&year=1854&zoom=NaN&lat=-450&lon=Infinity')
  await ready(page, 1854)
  expect(camera(page).every((x) => Number.isFinite(Number(x)))).toBe(true)
  await page.route('**/plates/1660.json', (route) => route.abort(), { times: 1 })
  await page.keyboard.press('Home')
  await expect(page.locator('#retry')).toBeVisible()
  await ready(page, 1854)
  await page.locator('#retry').click()
  await ready(page, 1660)
})
test.describe('mobile', () => {
  test.use({
    viewport: { width: 390, height: 844 },
    hasTouch: true,
    isMobile: true,
    deviceScaleFactor: 2,
  })
  test('touch selection, pinch, pan and active marker', async ({ page }) => {
    await page.goto('/?original=0&year=1854')
    await ready(page, 1854)
    await page.getByRole('button', { name: 'Select 1898' }).tap()
    await ready(page, 1898)
    const start = camera(page)
    const session = await page.context().newCDPSession(page)
    const send = (type: 'touchStart' | 'touchMove' | 'touchEnd', pts: number[][]) =>
      session.send('Input.dispatchTouchEvent', {
        type,
        touchPoints: pts.map(([x, y], id) => ({ x, y, id })),
      })
    await send('touchStart', [
      [125, 380],
      [235, 380],
    ])
    await send('touchMove', [
      [90, 380],
      [270, 380],
    ])
    await send('touchEnd', [])
    await expect.poll(() => Number(camera(page)[2])).toBeGreaterThan(1)
    await send('touchStart', [[150, 370]])
    await send('touchMove', [[215, 385]])
    await send('touchEnd', [])
    await expect.poll(() => camera(page)[0]).not.toBe(start[0])
    const m = (await page.locator('.timeline__active i').boundingBox())!
    await send('touchStart', [[m.x + 6, m.y + 6]])
    await send('touchMove', [[m.x + 6, m.y + 89]])
    await send('touchEnd', [])
    await expect
      .poll(async () => Number(await page.locator('#year').textContent()))
      .toBeGreaterThan(1940)
    expect(await page.evaluate(() => document.body.scrollWidth)).toBe(390)
  })
})
test('five borough views and fractional URLs', async ({ page }) => {
  await page.goto('/?original=0&year=1886.75')
  await expect(page.locator('#year')).toHaveText('1886')
  await expect(page.locator('main')).toHaveAttribute('data-observation', '1886.75')
  await page.reload()
  await expect(page.locator('main')).toHaveAttribute('data-observation', '1886.75')
  const centers = new Set()
  for (let index = 1; index <= 6; index++) {
    await page.goto('/?year=1886.75&original=0&area=' + index)
    await expect(page.locator('main')).toHaveAttribute('data-observation', '1886.75')
    await expect.poll(() => new URL(page.url()).searchParams.get('area')).toBe(String(index))
    await expect(page.locator('#evidence')).toHaveAttribute('data-ready', 'true')
    centers.add(camera(page)[0])
  }
  expect(centers.size).toBe(6)
  await page.keyboard.press('End')
  await ready(page, 2026)
  await page.reload()
  await ready(page, 2026)
  expect(centers.has(camera(page)[0])).toBe(true)
  await page.locator('#reset').click()
  await expect.poll(() => new URL(page.url()).searchParams.get('area')).toBe('0')
})
test('inspect an observed roof, follow the same location into a later map', async ({ page }) => {
  await page.goto('/?original=0&year=1854&lon=-74.009625&lat=40.706782&zoom=3')
  await ready(page, 1854)
  await expect(page.locator('#evidence')).toHaveAttribute('data-ready', 'true')
  const mapBox = (await page.locator('#map').boundingBox())!
  await page.mouse.click(mapBox.width / 2, mapBox.height / 2)
  await expect(page.locator('dialog')).toContainText('Merchants Bank')
  await expect(page.locator('dialog')).toContainText('42 Wall Street')
  await expect(page.locator('dialog dd')).toHaveText([
    'Bank',
    'Brick',
    'Not identified in these records',
  ])
  await page.locator('dialog summary').first().click()
  await expect(page.locator('dialog')).toContainText('NYPL record 35628409')
  await expect(page.locator('dialog')).toContainText('Matched with NYPL record 84408')
  await expect(page.locator('dialog')).toContainText('86%')
  await page.keyboard.press('Escape')
  await page.keyboard.press('ArrowRight')
  await ready(page, 1898)
  await expect(page.locator('#evidence')).toHaveAttribute('data-ready', 'true')
  expect(Number(await page.locator('#evidence').getAttribute('data-count'))).toBeGreaterThan(1000)
  await page.mouse.click(mapBox.width / 2, mapBox.height / 2)
  await expect(page.locator('dialog .earlier > summary')).toContainText('Earlier outlines')
  await page.locator('dialog .earlier > summary').click()
  await expect(page.locator('dialog .earlier')).toContainText('NYPL record 35628409')
})
test('map wheel preserves the location under the cursor and does not change time', async ({
  page,
}) => {
  await page.goto('/?original=0&year=1803')
  await ready(page, 1803)
  await expect(page.locator('#evidence')).toHaveAttribute('data-ready', 'true')
  const box = (await page.locator('#map').boundingBox())!
  const x = box.width * 0.72,
    y = box.height * 0.32
  const unit = Math.max(
    box.height / 2080,
    Math.min(box.height / 1330, box.width / Math.min(1930, 890 + (box.width / box.height) * 570)),
  )
  const point = () => {
    const [lon, lat, zoom] = camera(page).map(Number)
    const dx = x - box.width / 2,
      dy = y - box.height / 2
    return [
      lon + (Math.cos(0.10472) * dx - Math.sin(0.10472) * dy) / unit / zoom / 57392,
      lat - (Math.sin(0.10472) * dx + Math.cos(0.10472) * dy) / unit / zoom / 75520.8,
    ]
  }
  const start = point()
  await page.mouse.move(x, y)
  await page.mouse.wheel(0, -240)
  await expect.poll(() => Number(camera(page)[2])).toBeGreaterThan(1.7)
  await ready(page, 1803)
  expect(point()[0]).toBeCloseTo(start[0], 5)
  expect(point()[1]).toBeCloseTo(start[1], 5)
  await page.mouse.wheel(0, 240)
  await expect.poll(() => Number(camera(page)[2])).toBe(1)
  await ready(page, 1803)
})
test('early plans exclude modern street labels and NJ stays masked in maps and scans', async ({
  page,
}) => {
  await page.goto('/?original=0&year=1660&zoom=1')
  await ready(page, 1660)
  await expect(page.locator('#evidence')).toHaveAttribute('data-ready', 'true')
  await expect(page.locator('#reference')).toHaveAttribute('data-labels', '0')
  await page.keyboard.press('End')
  await ready(page, 2026)
  await expect(page.locator('#evidence')).toHaveAttribute('data-ready', 'true')
  await expect
    .poll(async () => Number(await page.locator('#reference').getAttribute('data-labels')))
    .toBeGreaterThan(6)
  for (const year of [1898, 1947, 1967]) {
    await page.goto('/?original=0&lon=-74.043&lat=40.728&zoom=.18&year=' + year)
    await ready(page, year)
    await expect(page.locator('#evidence')).toHaveAttribute('data-ready', 'true')
    const center = (selector: string) =>
      page.locator(selector).evaluate((el) => {
        const canvas = el as HTMLCanvasElement
        return Array.from(
          canvas.getContext('2d')!.getImageData(canvas.width / 2, canvas.height / 2, 1, 1).data,
        )
      })
    expect(await center('#reference')).toEqual([103, 205, 212, 255])
    expect((await center('#atlas'))[3]).toBe(0)
    expect((await center('#evidence'))[3]).toBe(0)
    await page.locator('#original').click()
    await expect(page.locator('main')).toHaveClass(/original/)
    await expect(page.locator('#evidence')).toHaveAttribute('data-ready', 'true')
    expect(await center('#atlas')).toEqual([225, 223, 207, 255])
  }
})

test('building history separates original use, present-day lot use and professional credits', async ({
  page,
}) => {
  const fetched: string[] = []
  page.on('request', (r) => {
    if (r.url().includes('/stories/')) fetched.push(r.url())
  })
  await page.goto('/?original=0&year=2026&lon=-73.98566&lat=40.74844&zoom=3')
  await ready(page, 2026)
  await expect(page.locator('#evidence')).toHaveAttribute('data-ready', 'true')
  expect(fetched).toHaveLength(0)
  const box = (await page.locator('#map').boundingBox())!
  await page.mouse.click(box.width / 2, box.height / 2)
  const panel = page.locator('dialog')
  await expect(panel.getByText('Empire State Building', { exact: true })).toBeVisible()
  await expect(panel.getByText('350 Fifth Avenue')).toBeVisible()
  await expect(panel.locator('dt')).toHaveText([
    'Built',
    'Original use',
    'Lot use today',
    'Style',
    'Architect',
    'Builder',
    'Developer',
  ])
  await expect(panel.locator('dd')).toHaveText([
    '1929–1931',
    'Offices',
    'Offices',
    'Art Deco',
    'Shreve, Lamb & Harmon Associates',
    'Starrett Bros. & Eken',
    'Empire State, Inc.',
  ])
  expect(fetched).toHaveLength(1)
  await expect(panel.getByText(/BIN 1015862/)).toBeHidden()
  await panel.locator('summary').first().click()
  await expect(panel.getByText(/BIN 1015862/)).toBeVisible()
})
test('citywide rendering preserves fine roof and street detail across the zoom threshold', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1460, height: 930 })
  await page.goto('/?original=0&year=1877&lon=-73.983&lat=40.731&zoom=.238')
  await ready(page, 1877)
  const canvas = page.locator('#evidence')
  await expect(canvas).toHaveAttribute('data-layer', 'wide')
  await expect(canvas).toHaveAttribute('data-ready', 'true', { timeout: 12000 })
  const count = Number(await canvas.getAttribute('data-count'))
  const overviewInk = await coverage(page)
  expect(overviewInk.edges).toBeGreaterThan(40000)
  const edges = await canvas.evaluate((el) => {
    const c = el as HTMLCanvasElement
    const pixels = c.getContext('2d')!.getImageData(c.width * 0.32, c.height * 0.36, 220, 220).data
    let changes = 0
    for (let i = 7; i < pixels.length; i += 4)
      if (Math.abs(pixels[i] - pixels[i - 4]) > 70) changes++
    return changes
  })
  expect(edges).toBeGreaterThan(3000)
  await page.keyboard.press('=')
  await expect(canvas).toHaveAttribute('data-layer', 'detail')
  await expect(canvas).toHaveAttribute('data-ready', 'true')
  expect(Number(await canvas.getAttribute('data-count'))).toBeGreaterThan(count * 0.55)
  expect((await coverage(page)).edges).toBeGreaterThan(40000)
  await page.keyboard.press('-')
  await expect(canvas).toHaveAttribute('data-layer', 'wide')
  await expect(canvas).toHaveAttribute('data-count', String(count))
  expect(await coverage(page)).toEqual(overviewInk)
})
test('East River crossings appear at opening, persist through map changes and reverse', async ({
  page,
}) => {
  for (const [name, year, x, y] of [
    ['Brooklyn Bridge', 1883, 1447, 837.9],
    ['Manhattan Bridge', 1909, 1817, 760.8],
  ] as const) {
    const lon = -74.01 + (x - 700) / 57392,
      lat = 40.707 - (y - 770) / 75520.8
    await page.goto('/?original=0&lon=' + lon + '&lat=' + lat + '&zoom=.85&year=' + (year - 1))
    const canvas = page.locator('#evidence')
    const pixel = (selector: string) =>
      page.locator(selector).evaluate((el) => {
        const c = el as HTMLCanvasElement
        return Array.from(c.getContext('2d')!.getImageData(c.width / 2, c.height / 2, 1, 1).data)
      })
    const check = async (y: number, open: boolean) => {
      await ready(page, y)
      await expect(canvas).toHaveAttribute('data-ready', 'true')
      expect((await canvas.getAttribute('data-crossings'))!.includes(name)).toBe(open)
      expect(await pixel('#reference')).toEqual([103, 205, 212, 255])
      expect((await pixel('#evidence'))[3]).toBe(open ? 255 : 0)
    }
    await check(year - 1, false)
    const slider = page.getByRole('slider')
    await slider.press('Shift+ArrowDown')
    await check(year, true)
    await slider.press('Shift+ArrowUp')
    await check(year - 1, false)
    for (const y of [1947, 1967, 2000, 2010, 2026]) {
      if (y === 2026) await page.keyboard.press('End')
      else await page.getByRole('button', { name: 'Select ' + y, exact: true }).click()
      await check(y, true)
    }
    const box = (await page.locator('#map').boundingBox())!
    await page.mouse.click(box.width / 2, box.height / 2)
    await expect(page.locator('dialog h2')).toHaveText(name)
    await expect(page.locator('dialog')).toContainText(String(year))
  }
})
test('1715 holds Miller’s plan and never borrows a street or label from 1755', async ({ page }) => {
  await page.goto('/?original=0&year=1715')
  await ready(page, 1715)
  await expect(page.locator('#caption')).toContainText('1695')
  await expect(page.locator('#reference')).toHaveAttribute('data-labels', '0')
  await expect(page.locator('#original')).toHaveAttribute('href', /93680196/)
  const pixels = () =>
    page.locator('#atlas').evaluate((el) => (el as HTMLCanvasElement).toDataURL())
  const initial = await pixels()
  const slider = page.getByRole('slider')
  await slider.press('Shift+ArrowDown')
  await ready(page, 1716)
  expect((await pixels()) === initial).toBeTruthy()
  await slider.press('ArrowDown')
  await ready(page, 1755)
  expect((await pixels()) === initial).toBeFalsy()
  await page.keyboard.press('Home')
  await ready(page, 1660)
  await expect(page.locator('#caption')).toContainText('Castello')
})
test('Manhattan grid is a proposal and Central Park expands in two dated stages', async ({
  page,
}) => {
  async function land(year: number, lon: number, lat: number) {
    await page.goto('/?original=0&year=' + year + '&lon=' + lon + '&lat=' + lat + '&zoom=.8')
    await ready(page, year)
    await expect(page.locator('#evidence')).toHaveAttribute('data-ready', 'true')
    return page.locator('#reference').evaluate((el) => {
      const c = el as HTMLCanvasElement
      return Array.from(c.getContext('2d')!.getImageData(c.width / 2, c.height / 2, 1, 1).data)
    })
  }
  const green = [146, 201, 102, 255]
  expect(await land(1810, -73.968, 40.782)).toEqual([244, 217, 165, 255])
  await expect(page.locator('#reference')).toHaveAttribute('data-plan', 'false')
  await page.getByRole('slider').press('Shift+ArrowDown')
  await ready(page, 1811)
  await expect(page.locator('#reference')).toHaveAttribute('data-plan', 'true')
  expect(await land(1852, -73.968, 40.782)).not.toEqual(green)
  expect(await land(1853, -73.968, 40.782)).toEqual(green)
  expect(await land(1858, -73.9535, 40.7955)).not.toEqual(green)
  expect(await land(1859, -73.9535, 40.7955)).toEqual(green)
  expect(await land(1865, -73.97, 40.66)).not.toEqual(green)
  expect(await land(1866, -73.97, 40.66)).toEqual(green)
})
test('the Village avenue cuts remove historical conflicts and reverse', async ({ page }) => {
  for (const [name, year, x, y] of [
    ['7th Ave S', 1917, 1139, -1305],
    ['6th Ave', 1930, 1031, -588],
  ] as const) {
    await page.goto(
      '/?original=0&year=' +
        (year - 1) +
        '&lon=' +
        (-74.01 + (x - 700) / 57392) +
        '&lat=' +
        (40.707 - (y - 770) / 75520.8) +
        '&zoom=4',
    )
    const canvas = page.locator('#evidence')
    const count = async (y: number) => {
      await ready(page, y)
      await expect(canvas).toHaveAttribute('data-ready', 'true')
      expect((await canvas.getAttribute('data-crossings'))!.includes(name)).toBe(y >= year)
      return Number(await canvas.getAttribute('data-count'))
    }
    const before = await count(year - 1)
    const slider = page.getByRole('slider')
    await slider.press('Shift+ArrowDown')
    expect(await count(year)).toBeLessThan(before)
    await slider.press('Shift+ArrowUp')
    expect(await count(year - 1)).toBe(before)
  }
})

test('one Seaport roof takes precedence and alternatives remain inspectable', async ({ page }) => {
  await page.goto('/?original=0&year=2026&lon=-74.004242&lat=40.708431&zoom=5')
  const site = async (year: number, record: string) => {
    await ready(page, year)
    await expect(page.locator('#evidence')).toHaveAttribute('data-ready', 'true')
    const b = (await page.locator('#map').boundingBox())!
    await page.mouse.click(b.width / 2, b.height / 2)
    const panel = page.locator('dialog')
    await expect(panel.locator('#body > .building')).toHaveCount(1)
    await expect(panel.locator('#body > .building')).toContainText(record)
    return panel
  }
  const panel = await site(2026, 'current record 111679')
  await expect(panel.locator('.earlier')).toContainText('NYPL record 35635493')
  await expect(panel.locator('.earlier')).toContainText('NYPL record 181399')
  await page.keyboard.press('Escape')
  await page.goto('/?original=0&year=1894&lon=-74.004242&lat=40.708431&zoom=5')
  await site(1894, 'NYPL record 181399')
  await page.keyboard.press('Escape')
  await page.getByRole('slider').press('Shift+ArrowUp')
  await site(1893, 'NYPL record 35635493')
})
test('reversing a citywide seek restores exactly the same painted roofs', async ({ page }) => {
  await page.goto('/?original=0&year=2026&zoom=.043&lon=-73.98&lat=40.704')
  const canvas = page.locator('#evidence')
  const snapshot = async (y: number) => {
    await ready(page, y)
    await expect(canvas).toHaveAttribute('data-ready', 'true', { timeout: 15000 })
    return { count: Number(await canvas.getAttribute('data-count')), ...(await coverage(page)) }
  }
  const today = await snapshot(2026)
  expect(today.count).toBeGreaterThan(1000000)
  await page.getByRole('slider').press('ArrowUp')
  const past = await snapshot(2010)
  expect(past.hash).not.toBe(today.hash)
  await page.getByRole('slider').press('End')
  expect(await snapshot(2026)).toEqual(today)
  await page.getByRole('slider').press('ArrowUp')
  expect(await snapshot(2010)).toEqual(past)
})

test('1803 shows print detail and opens the printed landmark key at the mapped hospital', async ({
  page,
}) => {
  await page.goto('/?original=0&year=1803&lon=-74.00615&lat=40.71575&zoom=2.4')
  await ready(page, 1803)
  await expect(page.locator('#evidence')).toHaveAttribute('data-ready', 'true')
  const map = page.locator('#map')
  const bounds = (await map.boundingBox())!
  await expect(page.locator('#caption a')).toHaveAttribute('href', '/originals/1803-key.webp')
  // The hospital stands in an open yard, outside all shaded block polygons.
  await map.click({ position: { x: bounds.width / 2, y: bounds.height / 2 } })
  await expect(page.locator('dialog')).toContainText('Hospital')
  await expect(page.locator('dialog')).toContainText('Broadway · No. 36')
  await expect(page.locator('dialog a')).toHaveAttribute('href', '/originals/1803-key.webp')
  await page.keyboard.press('Escape')
  await page.locator('#original').click()
  await expect(page.locator('main')).toHaveClass(/original/)
  await map.click({ position: { x: bounds.width / 2, y: bounds.height / 2 } })
  await expect(page.locator('dialog')).not.toBeVisible()
})
test('the 1803 engraving contains open-ground detail and Collect Pond gives way to fill', async ({
  page,
}) => {
  const colors = async (year: number) => {
    await page.goto('/?original=0&year=' + year + '&lon=-74.00242&lat=40.71548&zoom=3')
    await ready(page, year)
    await expect(page.locator('#evidence')).toHaveAttribute('data-ready', 'true')
    return page.locator('#atlas').evaluate((el) => {
      const c = el as HTMLCanvasElement
      const data = c
        .getContext('2d')!
        .getImageData(c.width / 2 - 40, c.height / 2 - 40, 80, 80).data
      let water = 0,
        ink = 0
      for (let i = 0; i < data.length; i += 4) {
        if (data[i + 2] > data[i] + 18) water++
        if (data[i] < 90) ink++
      }
      return { water, ink }
    })
  }
  const pond = await colors(1803)
  expect(pond.water).toBeGreaterThan(5000)
  expect(pond.ink).toBeGreaterThan(30)
  expect((await colors(1812)).water).toBe(0)
})

async function mapPixels(page: Page, year: number) {
  await ready(page, year)
  await expect(page.locator('#evidence')).toHaveAttribute('data-ready', 'true')
  return page.evaluate(async () => {
    await document.fonts.ready
    await new Promise(requestAnimationFrame)
    const c = document.createElement('canvas')
    c.width = 360
    c.height = 225
    const ctx = c.getContext('2d')!
    ctx.imageSmoothingQuality = 'high'
    for (const id of ['reference', 'atlas', 'evidence']) {
      const layer = document.getElementById(id) as HTMLCanvasElement
      ctx.globalAlpha = Number(getComputedStyle(layer).opacity)
      ctx.drawImage(layer, 0, 0, c.width, c.height)
    }
    return Array.from(ctx.getImageData(0, 0, c.width, c.height).data)
  })
}

function expectContinuity(before: number[], after: number[]) {
  let sum = 0,
    changed = 0
  for (let i = 0; i < after.length; i += 4) {
    const delta =
      (Math.abs(after[i] - before[i]) +
        Math.abs(after[i + 1] - before[i + 1]) +
        Math.abs(after[i + 2] - before[i + 2])) /
      3
    sum += delta
    if (delta > 35) changed++
  }
  const pixels = after.length / 4
  expect(sum / pixels).toBeLessThan(5)
  expect(changed / pixels).toBeLessThan(0.035)
}
test('1898 retains the earlier city and Brooklyn street pattern in both directions', async ({
  page,
}) => {
  const backgrounds: string[] = []
  page.on('request', (r) => {
    if (/\/region\/1898(?:\.webp|\/[^/]+\.webp)/.test(r.url())) backgrounds.push(r.url())
  })
  const slider = page.getByRole('slider')
  for (const view of [
    'lon=-73.97724&lat=40.71826&zoom=.048',
    'lon=-73.92863&lat=40.68528&zoom=.19',
  ]) {
    await page.goto('/?original=0&year=1897&' + view)
    const before = await mapPixels(page, 1897)
    await slider.press('Shift+ArrowDown')
    const after = await mapPixels(page, 1898)
    expectContinuity(before, after)
    await slider.press('Shift+ArrowUp')
    const restored = await mapPixels(page, 1897)
    expect(restored.every((n, i) => n === before[i])).toBe(true)
    expect(backgrounds).toEqual([])
  }
})

test('intermediate plans have their own original scans and source links', async ({ page }) => {
  for (const [year, id] of [
    [1826, 2020587091],
    [1832, 75692381],
    [1836, 2007627512],
    [1844, 2020587093],
    [1850, 2020587060],
  ]) {
    await page.goto('/?original=0&year=' + year)
    await ready(page, year)
    const original = page.locator('#original')
    await expect(original).toHaveAttribute('href', `https://www.loc.gov/item/${id}/`)
    await original.click()
    await expect(page.locator('main')).toHaveClass(/original/)
    await expect(page.locator('#caption')).toContainText(String(year))
    await page.keyboard.press('Escape')
    await expect(page.locator('main')).not.toHaveClass(/original/)
    await ready(page, year)
  }
})

test('1854 adds detail to mapped districts and reverses cleanly', async ({ page }) => {
  await page.setViewportSize({ width: 1240, height: 855 })
  for (const zoom of [0.29, 0.1]) {
    const view = '&lon=-73.99885&lat=40.72421&zoom=' + zoom
    await page.goto('/?original=0&year=1853' + view)
    const before = await mapPixels(page, 1853)
    const slider = page.getByRole('slider')
    await slider.press('Shift+ArrowDown')
    const after = await mapPixels(page, 1854)
    expectContinuity(before, after)
    const start = await coverage(page)
    await slider.press('Shift+ArrowUp')
    const restored = await mapPixels(page, 1853)
    expect(restored.every((n, i) => n === before[i])).toBe(true)
    await page.goto('/?original=0&year=1854.75' + view)
    await expect(page.locator('main')).toHaveAttribute('data-observation', '1854.75')
    await expect(page.locator('#evidence')).toHaveAttribute('data-ready', 'true')
    expect((await coverage(page)).total).toBeGreaterThan(start.total * 1.05)
  }
})

test('Williamsburg property ink opens the dated local sheet and reports its uncertainty', async ({
  page,
}) => {
  await page.goto('/?original=0&year=1887&lon=-73.96226737&lat=40.71144910&zoom=3')
  await ready(page, 1887)
  await expect(page.locator('#evidence')).toHaveAttribute('data-ready', 'true')
  await expect.poll(() => new URL(page.url()).searchParams.get('area')).toBe('3')
  await expect(page.locator('main')).toHaveAttribute('data-sheet', '8021')
  await expect(page.locator('#original')).toHaveAttribute('href', /510d47e2-0b74/)
  const box = (await page.locator('#map').boundingBox())!
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2)
  await expect(page.locator('dialog h3').first()).toHaveText('Buildings mapped in 1886')
  await page.getByText('Original sheet and alignment').first().click()
  await expect(page.locator('dialog')).toContainText('3.5 m')
  await expect(page.getByText('Open the registered sheet').first()).toHaveAttribute(
    'href',
    '/originals/atlas/8021.webp',
  )
  await page.keyboard.press('Escape')
  const start = camera(page)
  await page.locator('#original').click()
  await expect(page.locator('main')).toHaveClass(/original/)
  await page.keyboard.press('Escape')
  await expect(page.locator('main')).not.toHaveClass(/original/)
  expect(camera(page)).toEqual(start)
  await page.getByRole('slider').press('Shift+ArrowUp')
  await page.getByRole('slider').press('Shift+ArrowUp')
  await ready(page, 1885)
  await expect(page.locator('main')).not.toHaveAttribute('data-sheet', '8021')
})

test('intervening NYPL surveys open at the same camera and never leave a blank scan outside coverage', async ({
  page,
}) => {
  for (const [time, year] of [
    [1767, 1767],
    [1796, 1767],
    [1797, 1797],
    [1802, 1797],
    [1817, 1817],
    [1825, 1817],
  ]) {
    await page.goto('/?original=0&year=' + time + '&lon=-74.006306&lat=40.708337&zoom=1.000')
    await ready(page, time)
    await expect(page.locator('main')).toHaveAttribute('data-source', String(year))
    await expect(page.locator('#original')).toHaveAttribute(
      'href',
      /^https:\/\/digitalcollections.nypl.org/,
    )
    const start = camera(page)
    await page.locator('#original').click()
    await expect(page.locator('main')).toHaveClass(/original/)
    await page.keyboard.press('Escape')
    await expect(page.locator('main')).not.toHaveClass(/original/)
    expect(camera(page)).toEqual(start)
  }
  await page.goto('/?year=1817&area=6&original=0')
  await ready(page, 1817)
  await expect(page.locator('#original')).toHaveText('Historical Maps')
  await page.locator('#original').click()
  await expect(page.locator('main')).toHaveClass(/original/)
  await expect(page.locator('#reconstruction')).toHaveText('Atlas')
  expect(page.context().pages()).toHaveLength(1)
})

test('the DeLancey proposals change by segment in both directions on the same plate', async ({
  page,
}) => {
  await page.goto('/?original=0&year=1781&lon=-73.9915&lat=40.7165&zoom=1.64')
  const slider = page.getByRole('slider')
  // Sample the actual dashed ink on the Atlas, independent of labels, the
  // wetland layer, and the text of the caption. Keep the live canvas on GPU.
  const dashes = async (year: number) => {
    await ready(page, year)
    await expect(page.locator('#evidence')).toHaveAttribute('data-ready', 'true')
    return page.locator('#atlas').evaluate((el) => {
      const atlas = el as HTMLCanvasElement
      const sample = document.createElement('canvas')
      sample.width = atlas.width
      sample.height = atlas.height
      const c = sample.getContext('2d')!
      c.drawImage(atlas, 0, 0)
      const { data } = c.getImageData(0, 0, sample.width, sample.height)
      let count = 0
      for (let i = 0; i < data.length; i += 4) {
        if (data[i] === 128 && data[i + 1] === 83 && data[i + 2] === 45 && data[i + 3] === 255)
          count++
      }
      return count
    })
  }
  const all = await dashes(1781)
  await expect(page.locator('#caption')).toContainText('Dashed')
  await slider.press('Shift+ArrowDown')
  const partial = await dashes(1782)
  expect(partial).toBeGreaterThan(300)
  expect(partial).toBeLessThan(all * 0.85)
  await slider.press('Shift+ArrowDown')
  expect(await dashes(1783)).toBe(partial)
  await slider.press('Shift+ArrowDown')
  expect(await dashes(1784)).toBeLessThan(10)
  await expect(page.locator('#caption')).not.toContainText('Dashed')
  await slider.press('Shift+ArrowUp')
  expect(await dashes(1783)).toBeCloseTo(partial, -2)
  await slider.press('Shift+ArrowUp')
  await slider.press('Shift+ArrowUp')
  expect(await dashes(1781)).toBeCloseTo(all, -2)
  await page.locator('#original').click()
  await expect(page.locator('main')).toHaveClass(/original/)
  await expect(page.locator('#caption')).not.toContainText('Dashed')
  expect(await dashes(1781)).toBeLessThan(10)
  await page.locator('#reconstruction').click()
  await expect(page.locator('main')).not.toHaveClass(/original/)
  expect(await dashes(1781)).toBeCloseTo(all, -2)
})

test('a narrower later plan leaves the correct earlier engraving and archive link in place', async ({
  page,
}) => {
  await page.goto('/?original=0&year=1810&lon=-73.986&lat=40.734&zoom=.8')
  await ready(page, 1810)
  const main = page.locator('main')
  await expect(main).toHaveAttribute('data-source', '1767')
  await expect(page.locator('#original')).toHaveAttribute('href', /510d47da-f071/)
  await page.locator('#original').click()
  await expect(main).toHaveClass(/original/)
  await expect(page.locator('#caption')).toContainText('Ratzer')
  await page.keyboard.press('Escape')
  await expect(main).not.toHaveClass(/original/)
  await expect(main).toHaveAttribute('data-source', '1767')
  await page.locator('#reset').click()
  await expect(main).toHaveAttribute('data-source', '1803')
})
test('a conflicting road and footprint get a dated warning in the inspector', async ({ page }) => {
  await page.goto(
    '/?original=0&year=2026&lon=' +
      (-74.01 + (-9558 - 700) / 57392) +
      '&lat=' +
      (40.707 - (7673 - 770) / 75520.8) +
      '&zoom=2',
  )
  await ready(page, 2026)
  await expect(page.locator('#evidence')).toHaveAttribute('data-ready', 'true')
  const box = (await page.locator('#map').boundingBox())!
  await page.mouse.click(box.width / 2, box.height / 2)
  await expect(page.locator('dialog')).toContainText('12th Ave')
  await expect(page.locator('dialog')).toContainText('This part of the map is uncertain')
})

async function visibleSheets(page: Page) {
  await expect(page.locator('main')).toHaveClass(/original/)
  const layer = page.locator('#evidence')
  await expect(layer).toHaveAttribute('data-layer', 'original')
  await expect(layer).toHaveAttribute('data-ready', 'true')
  return (await layer.getAttribute('data-sheets'))!.split(' ').filter(Boolean)
}

test('wide original view joins dated property sheets across the river and stays shareable', async ({
  page,
}) => {
  const requests: string[] = []
  page.on('request', (request) => requests.push(new URL(request.url()).pathname))
  await page.goto('/?original=0&year=1887&lon=-73.972&lat=40.712&zoom=.18')
  await ready(page, 1887)
  expect(requests.filter((x) => x.startsWith('/mosaic/'))).toHaveLength(0)
  const start = camera(page)
  await page.locator('#original').click()
  const sheets = await visibleSheets(page)
  expect(sheets.length).toBeGreaterThan(90)
  await expect(page.locator('#caption')).toHaveText(
    new RegExp('^' + sheets.length + ' sheets · 18[0-9]{2}–188[67]$'),
  )
  expect(sheets).toEqual(expect.arrayContaining(['atlas-8021', 'atlas-7799', 'context-27053']))
  expect(sheets.some((key) => key.startsWith('perris-'))).toBeTruthy()
  expect(requests.filter((x) => /^\/continuous\/(atlas|perris)-/.test(x)).length).toBeLessThan(10)
  expect(requests.some((x) => /^\/continuous\/tiles\/[a-f0-9]+\.webp$/.test(x))).toBeTruthy()
  expect(requests.filter((x) => /^\/continuous\/sheets-/.test(x))).toHaveLength(0)
  expect(camera(page)).toEqual(start)
  expect(new URL(page.url()).searchParams.get('original')).toBe('1')
  await page.locator('#sources').click()
  const sources = page.locator('dialog details').first()
  await expect(sources.locator('summary')).toHaveText('Sheets in view (' + sheets.length + ')')
  await expect(sources.locator('a')).toHaveCount(sheets.length)
  await page.keyboard.press('Escape')
  await page.reload()
  await ready(page, 1887)
  expect(await visibleSheets(page)).toEqual(sheets)
  await page.getByRole('button', { name: 'Select 1898' }).click()
  await ready(page, 1898)
  const regional = await visibleSheets(page)
  expect(regional.length).toBeGreaterThan(1)
  expect(regional.every((s) => s.startsWith('usgs-'))).toBeTruthy()
  await page.keyboard.press('Escape')
  await expect(page.locator('main')).not.toHaveClass(/original/)
  expect(camera(page)).toEqual(start)
  expect(new URL(page.url()).searchParams.get('original')).toBe('0')
})

test('Perris sheets have no added borders, pointing identifies a sheet, zoom refines it and failures recover', async ({
  page,
}) => {
  await page.route('**/mosaic/sheets-1852-0.webp', (route) => route.abort(), { times: 1 })
  await page.goto('/?year=1854&lon=-74.0063&lat=40.70834&zoom=1&original=1&sheets=1')
  await ready(page, 1854)
  await expect(page.locator('#retry')).toBeVisible()
  await page.locator('#retry').click()
  const before = await visibleSheets(page)
  expect(before.filter((key) => key.startsWith('perris-')).length).toBeGreaterThan(12)
  await expect(page.locator('#retry')).toBeHidden()
  const seamPixels = await page.locator('#atlas').evaluate((el) => {
    const source = el as HTMLCanvasElement,
      copy = document.createElement('canvas')
    copy.width = source.width
    copy.height = source.height
    const c = copy.getContext('2d')!
    c.drawImage(source, 0, 0)
    const data = c.getImageData(0, 0, copy.width, copy.height).data
    let seams = 0
    for (let i = 0; i < data.length; i += 4) {
      if (Math.abs(data[i] - 88) + Math.abs(data[i + 1] - 47) + Math.abs(data[i + 2] - 36) < 16)
        seams++
    }
    return seams
  })
  expect(seamPixels).toBeLessThan(1200)
  await page.mouse.move(630, 370)
  await expect(page.locator('#caption')).toContainText('Perris · Pl. 6')
  await page.mouse.move(760, 490)
  await expect(page.locator('#caption')).toContainText('Perris · Pl. 5')
  for (let i = 0; i < 5; i++) await page.keyboard.press('=')
  const zoomed = await visibleSheets(page)
  expect(zoomed.length).toBeLessThan(before.length)
  expect(
    await page.evaluate(() =>
      performance
        .getEntriesByType('resource')
        .some((r) => r.name.includes('/originals/mosaic/perris-')),
    ),
  ).toBeTruthy()
  await page.locator('#reconstruction').click()
  await expect(page.locator('main')).not.toHaveClass(/original/)
  await expect.poll(() => Number(camera(page)[2])).toBeGreaterThan(4)
})

test('an unmapped view stays in place and can find available sheets without leaving the map', async ({
  page,
}) => {
  await page.goto('/?original=0&year=1755&lon=-74.136&lat=40.603&zoom=.092')
  await ready(page, 1755)
  const start = camera(page)
  await page.locator('#original').click()
  expect(await visibleSheets(page)).toHaveLength(0)
  expect(camera(page)).toEqual(start)
  await expect(page.locator('#caption')).toContainText('No map here')
  await page.getByRole('button', { name: 'Show mapped area' }).click()
  expect(await visibleSheets(page)).toContain('plan-1755')
  await page.keyboard.press('Escape')
  await expect(page.locator('main')).not.toHaveClass(/original/)
  expect(camera(page)).not.toEqual(start)
})

test('USGS replacement quadrangles take effect only in their individual publication years', async ({
  page,
}) => {
  await page.goto('/?year=1967&lon=-73.98&lat=40.698&zoom=.039&original=1')
  await ready(page, 1967)
  const old = await visibleSheets(page)
  expect(old).toContain('usgs-62')
  expect(old).not.toContain('usgs-64')
  for (const year of [1968, 1969]) {
    await page.getByRole('slider').press('Shift+ArrowRight')
    await ready(page, year)
    const ids = await visibleSheets(page)
    expect(ids.includes('usgs-64')).toBe(year === 1969)
    expect(ids.includes('usgs-62')).toBe(year !== 1969)
  }
  await page.keyboard.press('End')
  await ready(page, 2026)
  await expect(page.locator('main')).toHaveClass(/original/)
  await expect(page.locator('#survey')).toHaveValue('aerial')
  await expect(page.locator('#original')).toHaveText('Historical Maps')
})

test.describe('originals on touch screens', () => {
  test.use({ hasTouch: true, viewport: { width: 390, height: 844 } })
  test('tap identifies a plate, changing borough keeps the mosaic and return keeps the new camera', async ({
    page,
  }) => {
    await page.goto('/?year=1854&lon=-74.005&lat=40.709&zoom=.85&original=1')
    await ready(page, 1854)
    expect((await visibleSheets(page)).length).toBeGreaterThan(10)
    const caption = page.locator('#caption')
    const center = await caption.textContent()
    await page.touchscreen.tap(75, 334)
    await expect(caption).not.toHaveText(center!)
    await expect(caption).toContainText('Perris')
    await page.goto('/?year=1854&area=6&original=1')
    await ready(page, 1854)
    await expect.poll(() => camera(page)[2]).not.toBe('0.850')
    expect((await visibleSheets(page)).some((s) => s.startsWith('context-1706'))).toBeTruthy()
    const borough = camera(page)
    await page.locator('#reconstruction').tap()
    await expect(page.locator('main')).not.toHaveClass(/original/)
    expect(camera(page)).toEqual(borough)
  })
})

test('new survey outlines keep the same roof palette through 1895 and the fourth anniversary', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1314, height: 990 })
  const slider = page.getByRole('slider')
  async function tone(year: number) {
    await ready(page, year)
    const layer = page.locator('#evidence')
    await expect(layer).toHaveAttribute('data-ready', 'true')
    return layer.evaluate((el) => {
      // Sample only the building overlay. Street names, the regional base
      // map and age of the paper must not affect the comparison.
      const c = el as HTMLCanvasElement
      const copy = document.createElement('canvas')
      copy.width = c.width
      copy.height = c.height
      const ctx = copy.getContext('2d')!
      ctx.drawImage(c, 0, 0)
      const d = ctx.getImageData(0, 0, c.width, c.height).data
      let n = 0,
        red = 0,
        green = 0
      for (let i = 0; i < d.length; i += 16) {
        if (d[i + 3] < 100 || d[i] < 171) continue
        n++
        green += d[i + 1]
        if (d[i + 1] < 100) red++
      }
      return { n, red: red / n, green: green / n, count: Number(c.dataset.count) }
    })
  }
  for (const [camera, first, last] of [
    ['lon=-74.00435&lat=40.710575&zoom=5.45', 1893, 1899],
    ['lon=-74.0063&lat=40.70834&zoom=1', 1856, 1861],
    ['lon=-74.0063&lat=40.70834&zoom=.18', 1893, 1899],
  ] as const) {
    await page.goto('/?original=0&year=' + first + '&' + camera)
    const initial = await tone(first)
    expect(initial.n).toBeGreaterThan(5000)
    const counts = new Set([initial.count])
    for (let year = first + 1; year <= last; year++) {
      await slider.press('Shift+ArrowDown')
      const sample = await tone(year)
      expect(sample.n).toBeGreaterThan(initial.n * 0.7)
      counts.add(sample.count)
      expect(Math.abs(sample.red - initial.red), camera + ' in ' + year).toBeLessThan(0.05)
      expect(Math.abs(sample.green - initial.green), camera + ' in ' + year).toBeLessThan(7)
    }
    // The resurvey must still change actual outlines.
    expect(counts.size).toBeGreaterThan(1)
    for (let year = last - 1; year >= first; year--) await slider.press('Shift+ArrowUp')
    const restored = await tone(first)
    expect(restored.count).toBe(initial.count)
    expect(restored.red).toBeCloseTo(initial.red, 2)
  }
})

test('Central Park roads survive the park wash and the Met expands from its original core', async ({
  page,
}) => {
  test.setTimeout(90000)
  await page.setViewportSize({ width: 1250, height: 820 })
  async function site(year: number) {
    await page.goto('/?original=0&year=' + year + '&lon=-73.96365&lat=40.77949&zoom=3.5')
    await ready(page, year)
    await expect(page.locator('#evidence')).toHaveAttribute('data-ready', 'true', {
      timeout: 20000,
    })
    return page.evaluate(() => {
      const c = document.createElement('canvas')
      c.width = 1250
      c.height = 820
      const ctx = c.getContext('2d', { willReadFrequently: true })!
      for (const id of ['reference', 'atlas', 'evidence'])
        ctx.drawImage(document.getElementById(id) as HTMLCanvasElement, 0, 0, c.width, c.height)
      const pixels = ctx.getImageData(300, 120, 430, 580).data
      let road = 0,
        roof = 0
      for (let i = 0; i < pixels.length; i += 4) {
        if (pixels[i] > 245 && pixels[i + 1] > 240 && pixels[i + 2] > 220) road++
        if (pixels[i] > 160 && pixels[i + 1] < 125 && pixels[i + 2] < 110) roof++
      }
      return { road, roof }
    })
  }
  const old = await site(1879)
  expect(old.road).toBeGreaterThan(3000)
  const core = await site(1880)
  expect(core.roof).toBeGreaterThan(old.roof + 2000)
  const map = (await page.locator('#map').boundingBox())!
  await page.mouse.click(map.width / 2, map.height / 2)
  await expect(page.locator('dialog')).toContainText('Metropolitan Museum of Art')
  await expect(page.locator('dialog')).toContainText('1880')
  const expanded = await site(1926)
  expect(expanded.roof).toBeGreaterThan(core.roof * 3)
  const last = await site(2025)
  expect(last.roof).toBeGreaterThan(expanded.roof)
  const today = await site(2026)
  expect(today.roof / last.roof).toBeCloseTo(1, 1)
})

test('both view controls preserve the camera and selection', async ({ page }) => {
  await page.goto('/?year=1854&original=1')
  await ready(page, 1854)
  const scan = page.getByRole('button', { name: 'Historical Maps' })
  const atlas = page.getByRole('button', { name: 'Atlas' })
  await expect(scan).toHaveAttribute('aria-pressed', 'true')
  await expect(page.locator('#area')).toHaveCount(0)
  await expect(page.locator('#year')).toHaveCSS('font-family', /Libre Caslon Display/)
  expect((await visibleSheets(page)).length).toBeGreaterThan(1)
  const start = camera(page)
  await scan.click()
  await expect(page.locator('main')).toHaveClass(/original/)
  await atlas.click()
  await expect(atlas).toHaveAttribute('aria-pressed', 'true')
  await page.reload()
  await ready(page, 1854)
  await expect(atlas).toHaveAttribute('aria-pressed', 'true')
  expect(camera(page)).toEqual(start)
  await scan.press('Space')
  await expect(scan).toHaveAttribute('aria-pressed', 'true')
  await page.keyboard.press('End')
  await ready(page, 2026)
  await expect(scan).toHaveAttribute('aria-pressed', 'true')
  await expect(page.locator('#caption')).toContainText('NYC aerial · 2024')
  await page.keyboard.press('Home')
  await ready(page, 1660)
  await expect(scan).toHaveAttribute('aria-pressed', 'true')
  expect(camera(page)).toEqual(start)
})
test('map controls and scale stay readable from phone to desktop', async ({ page }) => {
  for (const [width, height] of [
    [320, 640],
    [390, 844],
    [768, 1024],
    [1440, 900],
  ]) {
    await page.setViewportSize({ width, height })
    for (const zoom of [0.025, 0.12, 0.4, 1, 3, 5.6]) {
      await page.goto('/?year=2024&zoom=' + zoom)
      await ready(page, 2024)
      await page.evaluate(() => document.fonts.ready)
      const boxes = await page
        .locator('header,nav,#scale,.measure span,.views > *')
        .evaluateAll((els) => els.map((el) => el.getBoundingClientRect().toJSON()))
      const [head, left, right, nav, scale, zero, label] = boxes
      expect(head.right).toBeLessThanOrEqual(nav.left)
      expect(left.top).toBe(right.top)
      expect(left.right).toBeLessThan(right.left)
      expect(zero.right + 4).toBeLessThan(label.left)
      expect(label.right).toBeLessThan(scale.right)
      await expect(page.locator('#distance')).toHaveText(/^[0-9,]+ (ft|mi)$/)
    }
  }
})

test('the compass rewinds to the 1660 atlas and releases the map', async ({ page }) => {
  await page.goto('/')
  const intro = page.locator('#rewind')
  await expect(intro).toBeVisible()
  await expect(intro.locator('.counter')).toHaveText(/^1[0-9]{3}$/)
  await expect(intro).toHaveCount(0, { timeout: 10000 })
  await ready(page, 1660)
  await expect(page.getByRole('button', { name: 'Atlas' })).toHaveAttribute(
    'aria-pressed',
    'true',
  )
  await expect(page.locator('main')).not.toHaveAttribute('inert', '')
})
test('skip, saved links and reduced motion bypass the rewind', async ({ page }) => {
  const intro = page.locator('#rewind')
  await page.goto('/')
  await page.getByRole('button', { name: 'Skip intro' }).click()
  await expect(intro).toHaveCount(0)
  await ready(page, 1660)
  await page.goto('/?year=1854')
  await ready(page, 1854)
  await expect(intro).toHaveCount(0)
  await page.goto('/?year=oops')
  await ready(page, 1660)
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.goto('/')
  await ready(page, 1660)
  await expect(intro).toHaveCount(0)
})

test('timeline scroll widens the opening view reversibly until the first manual zoom', async ({
  page,
}) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.goto('/')
  await ready(page, 1660)
  const opening = camera(page)
  const rail = (await page.locator('footer').boundingBox())!
  await page.mouse.move(rail.x + 20, 330)
  await page.mouse.wheel(0, 880)
  await ready(page, 1695)
  const middle = camera(page)
  expect(Number(middle[2])).toBeLessThan(Number(opening[2]))
  await page.mouse.wheel(0, 880)
  await ready(page, 1755)
  expect(Number(camera(page)[2])).toBeLessThan(Number(middle[2]))
  await page.keyboard.press('Home')
  await ready(page, 1660)
  expect(camera(page)).toEqual(opening)
  await page.mouse.move(800, 350)
  await page.mouse.wheel(0, 200)
  await expect.poll(() => Number(camera(page)[2])).toBeLessThan(Number(opening[2]))
  const manual = camera(page)
  await page.mouse.move(rail.x + 20, 330)
  await page.mouse.wheel(0, 880)
  await ready(page, 1695)
  expect(camera(page)).toEqual(manual)
  await page.keyboard.press('End')
  await ready(page, 2026)
  expect(camera(page)).toEqual(manual)
})
test('phone framing fits the city and manual keyboard zoom holds through rewind', async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/?year=1660')
  await ready(page, 1660)
  await page.keyboard.press('End')
  await ready(page, 2026)
  expect(Number(camera(page)[2])).toBeLessThan(0.05)
  await page.keyboard.press('=')
  await expect.poll(() => Number(camera(page)[2])).toBeGreaterThan(0.03)
  const manual = camera(page)
  await page.keyboard.press('Home')
  await ready(page, 1660)
  expect(camera(page)).toEqual(manual)
})

test('playback continues across slow original map loads, repeat clicks and atlas switches', async ({
  page,
}) => {
  await page.route('**/mosaic/index.json', async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 300))
    await route.continue()
  })
  await page.goto('/?year=1660&zoom=1')
  await ready(page, 1660)
  const play = page.locator('.timeline__play')
  const scan = page.locator('#original')
  const atlas = page.locator('#reconstruction')
  const year = async () => Number(await page.locator('#year').textContent())
  await play.click()
  for (const button of [scan, scan, atlas, scan]) {
    await button.click()
    await expect(button).toHaveAttribute('aria-pressed', 'true')
    await expect(play).toHaveAttribute('aria-label', 'Pause timeline')
    const before = await year()
    await expect.poll(year).toBeGreaterThan(before)
  }
  await page.keyboard.press('Escape')
  await expect(atlas).toHaveAttribute('aria-pressed', 'true')
  await expect(play).toHaveAttribute('aria-label', 'Pause timeline')
  await play.click()
  await scan.click()
  await expect(scan).toHaveAttribute('aria-pressed', 'true')
  await expect(play).toHaveAttribute('aria-label', 'Play timeline')
})

test('an incoming scan waits for ink before replacing the last painted map', async ({ page }) => {
  await page.goto('/?year=1897&original=1&zoom=.11')
  await ready(page, 1897)
  await visibleSheets(page)
  let release!: () => void
  const delay = new Promise<void>((resolve) => {
    release = resolve
  })
  await page.route('**/continuous/1898-scan.webp', async (route) => {
    await delay
    await route.continue()
  })
  const request = page.waitForRequest('**/continuous/1898-scan.webp')
  await page.getByRole('slider').press('Shift+ArrowRight')
  await request
  try {
    await page.evaluate(
      () => new Promise<void>((r) => requestAnimationFrame(() => requestAnimationFrame(() => r()))),
    )
    await expect(page.locator('#year')).toHaveText('1897')
    await expect(page.locator('main')).toHaveAttribute('data-observation', '1897')
  } finally {
    release()
  }
  await ready(page, 1898)
  expect((await visibleSheets(page)).some((k) => k.startsWith('usgs-'))).toBeTruthy()
})

test('scans skip unused plates and only detailed atlas views request display masks', async ({
  page,
}) => {
  const mask = page.waitForRequest((r) => r.url().includes('display.bin'))
  const paths: string[] = []
  page.on('request', (r) => paths.push(new URL(r.url()).pathname))
  const canvas = page.locator('#evidence')
  await page.goto('/?year=1854&original=1&zoom=1')
  await ready(page, 1854)
  await expect(canvas).toHaveAttribute('data-ready', 'true')
  expect(paths.filter((path) => path.startsWith('/plates/') || path.includes('.bin'))).toEqual([])
  await page.locator('#reconstruction').click()
  await expect(canvas).toHaveAttribute('data-layer', 'detail')
  await expect(canvas).toHaveAttribute('data-ready', 'true')
  expect(paths.filter((path) => path.includes('display.bin'))).toHaveLength(1)
  const hash = createHash('sha256').update(readFileSync('public/evidence/display.bin')).digest('hex')
  expect(new URL((await mask).url()).searchParams.get('v')).toBe(hash.slice(0, 16))
  expect(Number(await canvas.getAttribute('data-count'))).toBeGreaterThan(10000)
})

test('dense district panning restores exact building coverage after settling', async ({ page }) => {
  await page.goto('/?original=0&year=1950&lon=-73.988&lat=40.738&zoom=0.34')
  await ready(page, 1950)
  const canvas = page.locator('#evidence')
  await expect(canvas).toHaveAttribute('data-ready', 'true')
  await page.evaluate(() => document.fonts.ready)
  expect(Number(await canvas.getAttribute('data-count'))).toBeGreaterThan(25000)
  const initial = await coverage(page)
  await page.evaluate(async () => {
    for (const key of ['d', 'd', 'a', 'a']) {
      document.dispatchEvent(new KeyboardEvent('keydown', { key }))
      await new Promise(requestAnimationFrame)
    }
  })
  await expect(canvas).toHaveAttribute('data-ready', 'true')
  expect(await coverage(page)).toEqual(initial)
})

test('native city overviews agree with live geometry across all six dates', async ({ page }) => {
  test.setTimeout(90000)
  const canvas = page.locator('#evidence')
  const requests: string[] = []
  page.on('request', (req) => requests.push(new URL(req.url()).pathname))
  for (const year of [1898, 1947, 1967, 2000, 2010, 2026]) {
    const url = '/?original=0&year=' + year + '&lon=-73.98&lat=40.704&zoom=.043'
    requests.length = 0
    await page.goto(url)
    await ready(page, year)
    await expect(canvas).toHaveAttribute('data-ready', 'true', { timeout: 12000 })
    await page.evaluate(() => document.fonts.ready)
    const count = await canvas.getAttribute('data-count')
    const ink = await coverage(page)
    expect(requests.some((path) => path.includes('/wide/' + year + '/'))).toBeTruthy()
    expect(requests.some((path) => /wide\/[^/]+\.bin/.test(path))).toBeFalsy()
    const slider = page.getByRole('slider')
    await slider.press('Shift+ArrowUp')
    await ready(page, year - 1)
    await expect(canvas).toHaveAttribute('data-ready', 'true', { timeout: 12000 })
    expect(requests.some((path) => path.includes('/wide/changes/'))).toBeTruthy()
    expect(requests.some((path) => /wide\/[^/]+\.bin/.test(path))).toBeFalsy()
    await slider.press('Shift+ArrowDown')
    await ready(page, year)
    await expect(canvas).toHaveAttribute('data-ready', 'true', { timeout: 12000 })
    expect(await canvas.getAttribute('data-count')).toBe(count)
    const live = await coverage(page)
    expect(Math.abs(live.total - ink.total)).toBeLessThan(ink.total * 0.001)
    expect(Math.abs(live.edges - ink.edges)).toBeLessThan(ink.edges * 0.005)
  }
})

test('district engravings follow local surveys in Atlas and on rewind', async ({ page }) => {
  const layer = page.locator('#reference')
  async function district(year: number, x: number, y: number, expected: RegExp) {
    await page.goto(
      '/?year=' +
        year +
        '&lon=' +
        (-74.01 + (x - 700) / 57392) +
        '&lat=' +
        (40.707 - (y - 770) / 75520.8) +
        '&zoom=.093',
    )
    await ready(page, year)
    await expect(page.locator('#evidence')).toHaveAttribute('data-ready', 'true')
    await expect(layer).toHaveAttribute('data-districts', expected)
  }
  await district(1766, 2047, 1918, /^$/)
  await district(1767, 2047, 1918, /15264/)
  await district(1775, 11202, -3218, /^(?!.*13077)/)
  await district(1779, 11202, -3218, /13077/)
  await district(1779, 2047, 1918, /15264/)
  await district(1775, 11202, -3218, /^(?!.*13077)/)
  await district(1831, 11202, -3218, /eddy-1828/)
  await district(1852, -7600, 10500, /^(?!.*17066)/)
  await district(1865, -7600, 10500, /17066/)
  for (const id of ['17065', '5082499', '5082500'])
    await expect(layer).toHaveAttribute('data-districts', new RegExp(id))
  await expect(page.locator('#caption')).toContainText('Butler')
  const slider = page.getByRole('slider')
  await slider.press('Shift+ArrowDown')
  await expect(layer).toHaveAttribute('data-districts', /17075/)
  await slider.press('Shift+ArrowUp')
  await expect(layer).toHaveAttribute('data-districts', /17066/)
  await district(1898, -7600, 10500, /^$/)
  await district(1852, 10300, -1440, /27588/)
  await district(1865, 5700, 6200, /27053/)
  await district(1875, 7300, -7900, /8331/)
})

test('modern surveys stay in place and use only completed editions', async ({ page }) => {
  await page.goto('/?year=1999&original=1&lon=-74.01&lat=40.707&zoom=.032')
  await ready(page, 1999)
  const start = camera(page)
  const select = page.locator('#survey')
  await page.getByRole('slider').press('Shift+ArrowDown')
  await ready(page, 2000)
  await expect(select).toHaveValue('aerial')
  await expect(page.locator('#caption')).toContainText('1996')
  await select.selectOption('satellite')
  await expect(page.locator('#caption')).toContainText('2000-10-20')
  await expect(select.locator('[value=topo]')).toBeDisabled()
  await page.getByRole('slider').press('End')
  await ready(page, 2026)
  await expect(page.locator('#caption')).toContainText('2025-03-23')
  await select.selectOption('topo')
  await expect(page.locator('#caption')).toContainText('2023')
  await expect.poll(() => new URL(page.url()).searchParams.get('survey')).toBe('topo')
  expect(camera(page)).toEqual(start)
  await page.reload()
  await ready(page, 2026)
  await expect(select).toHaveValue('topo')
  await page.locator('#reconstruction').click()
  await expect(select).toBeHidden()
  expect(camera(page)).toEqual(start)
})

test('joined scans and original sheets share coverage and camera', async ({ page }) => {
  await page.goto('/?year=1854&lon=-74.0063&lat=40.70834&zoom=1&original=1')
  await ready(page, 1854)
  const sheets = await visibleSheets(page)
  const start = camera(page)
  const toggle = page.locator('#sheets')
  await expect(toggle).toHaveAttribute('aria-pressed', 'false')
  for (const pressed of [true, false]) {
    await toggle.click()
    await expect(toggle).toHaveAttribute('aria-pressed', String(pressed))
    await expect
      .poll(() => new URL(page.url()).searchParams.get('sheets'))
      .toBe(pressed ? '1' : null)
    expect(await visibleSheets(page)).toEqual(sheets)
    expect(camera(page)).toEqual(start)
    if (pressed) {
      await page.reload()
      await ready(page, 1854)
      await expect(toggle).toHaveAttribute('aria-pressed', 'true')
    }
  }
})

test('all aerial overviews use one ocean background and identify the earlier fallback', async ({
  page,
}) => {
  await page.setViewportSize({ width: 940, height: 700 })
  // Exercise local previews without relying on the remote tile service.
  await page.route('https://tiles.arcgis.com/**', (route) =>
    route.fulfill({
      contentType: 'image/png',
      body: Buffer.from(
        'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNgYGBgAAAABQABpfZFQAAAAABJRU5ErkJggg==',
        'base64',
      ),
    }),
  )
  for (const year of [
    2000, 2003, 2004, 2006, 2008, 2010, 2012, 2014, 2016, 2018, 2020, 2022, 2024,
  ]) {
    await page.goto('/?original=1&year=' + year + '&lon=-74.00&lat=40.56&zoom=.015')
    await ready(page, year)
    await visibleSheets(page)
    const result = await page.locator('#atlas').evaluate((el) => {
      const canvas = el as HTMLCanvasElement
      const p = canvas.getContext('2d')!.getImageData(0, 0, canvas.width, canvas.height).data
      let sea = 0,
        white = 0,
        cyan = 0
      for (let i = 0; i < p.length; i += 4) {
        if (p[i] === 35 && p[i + 1] === 63 && p[i + 2] === 70) sea++
        if (p[i] > 244 && p[i + 1] > 244 && p[i + 2] > 244) white++
        if (p[i] === 192 && p[i + 1] === 218 && p[i + 2] === 221) cyan++
      }
      return { sea: (sea * 4) / p.length, white, cyan }
    })
    expect(result.sea).toBeGreaterThan(0.45)
    expect(result.sea).toBeLessThan(0.99)
    expect(result.white).toBeLessThan(100)
    expect(result.cyan).toBeLessThan(20)
    if (year === 2003) await expect(page.locator('#caption')).toContainText('gaps from 1996')
  }
})

test('1836 retains its palette without CSS colors and repaints a restored surface', async ({
  page,
}) => {
  await page.addInitScript(() => {
    const read = CSSStyleDeclaration.prototype.getPropertyValue
    CSSStyleDeclaration.prototype.getPropertyValue = function (name) {
      return name.startsWith('--') ? '' : read.call(this, name)
    }
  })
  await page.setViewportSize({ width: 960, height: 640 })
  await page.goto('/?year=1836&zoom=.104&lat=40.752&lon=-73.985')
  await ready(page, 1836)
  const layer = page.locator('#reference')
  const pixel = () =>
    layer.evaluate((el) =>
      Array.from((el as HTMLCanvasElement).getContext('2d')!.getImageData(3, 3, 1, 1).data),
    )
  const water = [103, 205, 212, 255]
  await expect.poll(pixel).toEqual(water)
  const start = camera(page)
  await layer.evaluate((el) => {
    const canvas = el as HTMLCanvasElement
    canvas.width = canvas.width
    canvas.dispatchEvent(new Event('contextrestored'))
  })
  await expect.poll(pixel).toEqual(water)
  expect(camera(page)).toEqual(start)
})

test('1831 uses Eddy outside the detailed plans', async ({ page }) => {
  await page.goto('/?original=1&year=1831&lon=-74.136&lat=40.603&zoom=.092')
  await ready(page, 1831)
  await expect.poll(() => visibleSheets(page)).toContain('eddy-1828')
  expect(await visibleSheets(page)).not.toContain('context-13077')
})

test('Barber keeps the unchanged NYPL scan in both historical views', async ({ page }) => {
  const src = '/continuous/city/barber-1776-nypl.jpg'
  expect(createHash('sha256').update(readFileSync('public' + src)).digest('hex'))
    .toBe('3af29ec06cd5c521014e8fe45fcd8aa7eb3394346ac02382a54acb1964d2dfef')
  for (const year of [1776, 1826]) {
    await page.goto('/?original=1&collection=regional&year=' + year + '&lon=-73.95&lat=40.71&zoom=.045')
    await ready(page, year)
    expect(await visibleSheets(page)).toEqual(['context-13077'])
    const frame = () => page.locator('#atlas').evaluate(el => (el as HTMLCanvasElement).toDataURL())
    const before = await frame()
    await page.locator('#sheets').click()
    await expect(page.locator('#sheets')).toHaveAttribute('aria-pressed','true')
    expect(await visibleSheets(page)).toEqual(['context-13077'])
    expect(await frame()).toBe(before)
    const sources = await page.evaluate(() => performance.getEntriesByType('resource')
      .map(r => new URL(r.name).pathname).filter(path => /barber-1776|context-13077/.test(path)))
    expect(sources).toEqual([src])
  }
})

test('the regional print reaches Staten Island by 1817', async ({ page }) => {
  await page.goto('/?original=1&year=1817&lon=-74.136&lat=40.603&zoom=.092')
  await ready(page, 1817)
  await expect.poll(() => visibleSheets(page)).toContain('context-13077')
})

test('panning moves map layers together, redraws labels and restores the exact atlas', async ({ page }) => {
  await page.goto('/?year=1854&lon=-74.0063&lat=40.708&zoom=1')
  const evidence = page.locator('#evidence')
  await expect(evidence).toHaveAttribute('data-ready', 'true')
  const before = await coverage(page)
  const frames = await page.evaluate(async () => {
    const tick = () => new Promise(requestAnimationFrame)
    // Only the map imagery is overscanned. Labels stay at screen resolution.
    const layers = ['reference', 'atlas', 'evidence'].map(id => document.getElementById(id)!)
    const labels = document.getElementById('labels')!
    const samples: { imagery: string[]; labels: string }[] = []
    for (const key of ['a', 'd']) {
      document.dispatchEvent(new KeyboardEvent('keydown', { key }))
      await tick()
      samples.push({ imagery: layers.map(c => c.style.transform), labels: labels.style.transform })
    }
    return samples
  })
  for (const { imagery, labels } of frames) {
    expect(new Set(imagery).size).toBe(1)
    expect(imagery[0]).toContain('scale')
    expect(labels).toBe('')
  }
  await expect(evidence).toHaveAttribute('data-ready', 'true')
  expect(await page.locator('#map canvas').evaluateAll((cs) =>
    cs.every((c) => !(c as HTMLElement).style.transform))).toBe(true)
  expect(await coverage(page)).toEqual(before)
})

test('zoom reprojects labels without scaling their lettering', async ({ page }) => {
  await page.goto('/?year=1771&lon=-74.003&lat=40.7138&zoom=1')
  await ready(page, 1771)
  await page.evaluate(() => document.fonts.ready)
  const samples = await page.evaluate(async () => {
    const layer = document.querySelector<HTMLCanvasElement>('#labels')!
    const map = document.querySelector<HTMLCanvasElement>('#atlas')!
    const c = layer.getContext('2d')!
    const fill = c.fillText.bind(c)
    const rows: { name: string; size: number; moving: boolean; x: number }[] = []
    c.fillText = (name, x, y) => {
      const t = c.getTransform()
      rows.push({
        name, x: t.e, moving: !!map.style.transform,
        size: c.measureText(name).width * Math.hypot(t.a, t.b) * layer.getBoundingClientRect().width / layer.width,
      })
      fill(name, x, y)
    }
    for (let i = 0; i < 9; i++) {
      map.dispatchEvent(new WheelEvent('wheel', { bubbles: true, deltaY: -21, clientX: 630, clientY: 420 }))
      await new Promise(requestAnimationFrame)
    }
    await new Promise(resolve => setTimeout(resolve, 300))
    c.fillText = fill
    return rows
  })
  const shared = samples.filter(s => s.moving && samples.some(t => !t.moving && t.name === s.name))
  expect(shared.length).toBeGreaterThan(3)
  for (const row of shared) {
    const final = samples.find(s => !s.moving && s.name === row.name)!
    expect(row.size).toBeCloseTo(final.size, 1)
  }
  expect(shared.some(s => shared.some(t => t.name === s.name && Math.abs(t.x - s.x) > 2))).toBe(true)
})

test('early maps preserve engraved names without duplicate labels', async ({ page }) => {
  await page.goto('/?original=1&year=1803&lon=-73.968&lat=40.697&zoom=.032')
  await ready(page, 1803)
  const before = await visibleSheets(page)
  expect(before).toContain('context-13077')
  const frame = () => page.locator('#atlas').evaluate((el) => (el as HTMLCanvasElement).toDataURL())
  const joined = await frame()
  await expect.poll(() => page.locator('#labels').evaluate((el) => {
    const c = el as HTMLCanvasElement
    return c.getContext('2d')!.getImageData(0,0,c.width,c.height).data.some((a,i) => i%4===3 && a>0)
  })).toBeFalsy()
  await page.locator('#sheets').click()
  await expect(page.locator('#sheets')).toHaveAttribute('aria-pressed','true')
  expect(before).toContain('plan-1803')
  expect(await visibleSheets(page)).toEqual(expect.arrayContaining(['context-13077', 'plan-1803']))
  expect(await frame() === joined).toBe(false)
  await page.locator('#sheets').click()
  await expect(page.locator('#sheets')).toHaveAttribute('aria-pressed','false')
  await expect.poll(async () => (await frame()) === joined).toBe(true)
})

test('citywide historical surveys stay inside the five boroughs at overview scale', async ({ page }) => {
  for (const [year, lon, lat] of [
    [1850, -74.043, 40.728], // Jersey City
    [1860, -73.71, 40.72], // Nassau County
    [1897, -73.87, 40.94], // Westchester
  ]) {
    await page.goto('/?original=1&collection=regional&year=' + year + '&lon=' + lon + '&lat=' + lat + '&zoom=.046')
    await ready(page, year)
    for (const original of [false, true]) {
      if (original) {
        await page.locator('#sheets').click()
        await expect(page.locator('#sheets')).toHaveAttribute('aria-pressed', 'true')
      }
      const sheets = await visibleSheets(page)
      if (original) {
        expect(sheets.length).toBeGreaterThan(1)
        if (year === 1850) expect(sheets).toContain('plan-1850')
      } else {
        expect(sheets).toEqual([year === 1850 ? 'eddy-1828' : year === 1860 ? 'environs' : 'colton-1893'])
      }
      const center = await page.locator('#atlas').evaluate((el) => {
        const canvas = el as HTMLCanvasElement
        return Array.from(canvas.getContext('2d')!.getImageData(canvas.width/2, canvas.height/2, 1, 1).data)
      })
      expect(center).toEqual([225, 223, 207, 255])
    }
  }
})

test('1854 keeps the selected print through zooms and allows explicit source changes', async ({page}) => {
  const requests: string[] = []
  page.on('request', r => requests.push(new URL(r.url()).pathname))
  const go = async (zoom: number) => {
    await page.goto('/?original=1&collection=regional&year=1854&lon=-74.006&lat=40.71&zoom=' + zoom)
    await ready(page, 1854)
    return visibleSheets(page)
  }
  expect(await go(.04)).toEqual(['colton-1854'])
  await expect(page.locator('#caption')).toContainText('Colton · 1854')
  expect(requests.filter(p => p.startsWith('/continuous/') && p.endsWith('.webp')))
    .toEqual(['/continuous/city/colton-1854.webp'])
  const start = camera(page)
  await page.locator('#sheets').click()
  await expect(page.locator('#sheets')).toHaveAttribute('aria-pressed','true')
  expect(await visibleSheets(page)).toContain('plan-1851')
  expect(camera(page)).toEqual(start)
  await page.locator('#sheets').click()
  await expect(page.locator('#sheets')).toHaveAttribute('aria-pressed','false')
  expect(await visibleSheets(page)).toEqual(['colton-1854'])
  await page.mouse.move(720,450)
  for (const direction of [-1, -1, -1, 1, 1, 1]) {
    const previous = Number(camera(page)[2])
    await page.mouse.wheel(0, direction * 340)
    await expect.poll(() => Number(camera(page)[2])).not.toBe(previous)
    expect(await visibleSheets(page)).toEqual(['colton-1854'])
  }
  expect(await go(.55)).toEqual(['colton-1854'])
  await page.locator('#collection').selectOption('district')
  await expect.poll(() => visibleSheets(page)).toContain('context-16147')
  await page.locator('#collection').selectOption('local')
  await expect.poll(async () => (await visibleSheets(page)).some(s => s.startsWith('perris-'))).toBeTruthy()
  await page.mouse.move(720,450)
  for (let i = 0; i < 4; ++i) {
    const previous = Number(camera(page)[2])
    await page.mouse.wheel(0, 340)
    await expect.poll(() => Number(camera(page)[2])).toBeLessThan(previous)
    expect((await visibleSheets(page)).some(s => s.startsWith('perris-'))).toBeTruthy()
  }
})

test('print dates advance independently of district editions and never anticipate a survey', async ({ page }) => {
  await page.goto('/?original=1&collection=regional&year=1856&lon=-74&lat=40.71&zoom=.04')
  await ready(page,1856)
  expect(await visibleSheets(page)).toEqual(['colton-1855'])
  for (const [key, year, expected] of [['Shift+ArrowRight',1857,1857],['Shift+ArrowLeft',1856,1855]] as const) {
    await page.getByRole('slider').press(key)
    await ready(page,year)
    expect(await visibleSheets(page)).toEqual(['colton-' + expected])
    await expect(page.locator('#caption')).toContainText(String(expected))
  }
})

test('missing overview falls back to the dated sheets inside the city', async ({page}) => {
  await page.route('**/city/colton-1854.webp', r => r.abort())
  await page.goto('/?original=1&collection=regional&year=1854&lon=-74.006&lat=40.71&zoom=.04')
  await ready(page,1854)
  const sheets = await visibleSheets(page)
  expect(sheets).toContain('plan-1851')
  expect(sheets).not.toContain('colton-1854')
})

test('panning a district does not change the survey tier during overscan', async ({page}) => {
  await page.goto('/?original=1&collection=district&year=1854&lon=-74.006&lat=40.71&zoom=.09')
  await ready(page,1854)
  expect(await visibleSheets(page)).toContain('context-16147')
  await page.mouse.move(740, 450)
  await page.mouse.down()
  await page.mouse.move(788, 445, {steps:4})
  await expect(page.locator('#evidence')).toHaveAttribute('data-sheets', /context-16147/)
  await page.mouse.up()
  expect(await visibleSheets(page)).toContain('context-16147')
})

test('zoom preserves regional ink and paper colors in Local maps', async ({ page }) => {
  for (const [year, lon, lat, source] of [
    [1881, -73.894, 40.862, 'environs'],
    [1831, -74.137, 40.599, 'eddy-1828'],
  ] as const) {
    const samples: number[][] = []
    for (const zoom of [0.08, 0.2, 0.5, 1]) {
      await page.goto(`/?original=1&year=${year}&lon=${lon}&lat=${lat}&zoom=${zoom}`)
      await ready(page, year)
      expect(await visibleSheets(page)).toContain(source)
      samples.push(await page.locator('#atlas').evaluate((el, z) => {
        // Same geographic square at each resolution, including the switch
        // from overview tiles to the full scan. Allow small resampling errors.
        const canvas = el as HTMLCanvasElement
        const r = Math.round(canvas.height * z * 0.26)
        const { data } = canvas.getContext('2d')!.getImageData(
          canvas.width / 2 - r, canvas.height / 2 - r, 2 * r, 2 * r,
        )
        return [0, 1, 2].map(channel => {
          let sum = 0
          for (let i = channel; i < data.length; i += 4) sum += data[i]
          return sum * 4 / data.length
        })
      }, zoom))
    }
    for (const channel of [0, 1, 2]) {
      const values = samples.map(rgb => rgb[channel])
      expect(Math.max(...values) - Math.min(...values)).toBeLessThan(4)
    }
  }
})

test('Fordham retains ink on every frame while zoom replacements are delayed', async ({ page }) => {
  for (const [zoom, delta] of [[0.55, -340], [1, 340], [0.45, 340]]) {
    await page.goto(`/?original=1&year=1881&lon=-73.894&lat=40.862&zoom=${zoom}`)
    await ready(page, 1881)
    expect(await visibleSheets(page)).toContain('environs')
    let release!: () => void
    const blocked = new Promise<void>(resolve => { release = resolve })
    const pattern = '**/continuous/**/*.webp'
    await page.route(pattern, async route => { await blocked; await route.continue() })
    try {
      const result = await page.evaluate(async dy => {
        const canvas = document.querySelector<HTMLCanvasElement>('#atlas')!
        const ctx = canvas.getContext('2d')!
        const samples: number[] = []
        const box = canvas.getBoundingClientRect()
        canvas.dispatchEvent(new WheelEvent('wheel', {
          bubbles: true, cancelable: true, deltaY: dy,
          clientX: box.left + box.width / 2, clientY: box.top + box.height / 2,
        }))
        const start = performance.now()
        do {
          await new Promise(requestAnimationFrame)
          const { data } = ctx.getImageData(canvas.width/2-24, canvas.height/2-24, 48, 48)
          let ink = 0
          for (let i = 0; i < data.length; i += 4) if (data[i] < 205 && data[i+3]) ink++
          samples.push(ink)
        } while (performance.now() - start < 320)
        return { minimum: Math.min(...samples), waiting: document.querySelector('#evidence')?.getAttribute('data-ready') }
      }, delta)
      expect(result.waiting).toBe('false')
      expect(result.minimum).toBeGreaterThan(100)
    } finally {
      release()
      await page.unrouteAll({ behavior: 'wait' })
    }
    expect(await visibleSheets(page)).toContain('environs')
  }
})

test('source menu arrows leave the year alone', async ({ page }) => {
  await page.goto('/?year=1881&original=1')
  await ready(page, 1881)
  const menu = page.locator('#collection')
  // Native menus may open without committing on ArrowDown. Check that
  // the atlas leaves the key to the browser, then commit an enabled option.
  const handledByBrowser = await menu.evaluate(el =>
    el.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowDown', bubbles: true, cancelable: true })),
  )
  expect(handledByBrowser).toBe(true)
  const value = await menu.locator('option:enabled:not(:checked)').first().getAttribute('value')
  await menu.selectOption(value!)
  await expect(menu).toHaveValue(value!)
  await ready(page, 1881)
})

test('long source list keeps Close within reach', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 690 })
  await page.goto('/?year=1881&original=1')
  await ready(page, 1881)
  await page.locator('#sources').click()
  await page.locator('dialog').evaluate(el => { el.scrollTop = el.scrollHeight })
  await expect(page.locator('.close')).toBeInViewport({ ratio: 1 })
  await page.locator('.close').click()
  await expect(page.locator('#sources')).toBeFocused()
})
