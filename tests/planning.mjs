import { chromium } from 'playwright'
const browser = await chromium.launch({ channel: 'chrome' })
try {
  const p = await browser.newPage({ viewport: { width: 1240, height: 855 } })
  const failures = []
  p.on('pageerror', (e) => failures.push(e.message))
  p.on('response', (r) => {
    if (r.status() >= 400) failures.push(r.status() + ' ' + r.url())
  })
  const views = [
    ...[1720, 1797, 1855, 1886, 1907, 1947, 2000, 2026].map((year) => [
      'richmond' + year,
      year,
      -4600,
      7060,
      0.21,
    ]),
    ...[1660, 1720, 1755, 1767, 1796, 1797, 1802, 1803, 1810, 1817, 1826].flatMap((y) => [
      ['island' + y, y, 1400, -570, 0.39],
      ['street' + y, y, 830, 550, 1.2],
    ]),
    ...[1867, 1885, 1886, 1887, 1897, 1898, 1907, 1947, 2026].map((y) => [
      'williamsburg' + y,
      y,
      3440,
      440,
      0.94,
    ]),
    ...[1803, 1825, 1826, 1832, 1836, 1844, 1850, 1851, 1852, 1853, 1854, 1855, 1857].flatMap(
      (y) => [
        ['growth' + y, y, 1340, -530, 0.29],
        ['bank' + y, y, 907, 650, 1],
      ],
    ),
    ...[1885, 1889, 1891, 1894, 1897, 1898, 1899].flatMap((y) => [
      ['metro' + y, y, 2580, -80, 0.048],
      ['uptown' + y, y, 4600, -5050, 0.17],
      ['kings' + y, y, 5370, 2410, 0.19],
      ['lower' + y, y, 1200, 450, 0.49],
    ]),
    ...[1854, 1857, 1894, 1917, 1950, 2005, 2025, 2026].map((y) => [
      'seaport' + y,
      y,
      1120,
      694,
      5,
    ]),
    ['brooklyn1900', 1900, 2580, 1980, 1.4],
    ['harlem1920', 1920, 4588, -6738, 1.3],
    ['bronx1967', 1967, 5774, -8165, 1],
    ['queens1950', 1950, 6450, -2960, 1.2],
    ['staten2000', 2000, -4000, 5860, 1.2],
    ['dutch', 1660, 641, 850, 1.78],
    ['colonial', 1715, 781, 782, 1.38],
    ['bowling1733', 1733, 522, 951, 4],
    ['shore1755', 1755, 830, 625, 1],
    ['commons1803', 1803, 915, 245, 2.2],
    ['docks1803', 1803, 940, 830, 1.95],
    ['plan1803', 1803, 960, 460, 0.82],
    ['pond1812', 1812, 1100, 130, 2.3],
    ['shore1803', 1803, 890, 660, 0.9],
    ['cityplan', 1825, 3020, -3700, 0.17],
    ['park1854', 1854, 3020, -3700, 0.17],
    ['park1865', 1865, 3020, -3700, 0.17],
    ['village1912', 1912, 1139, -1285, 5],
    ['village1917', 1917, 1139, -1285, 5],
    ['village1950', 1950, 1139, -1285, 5],
    ['village2026', 2026, 1139, -1285, 5],
    ['grid1898', 1898, 3020, -3700, 0.17],
    ['present', 2026, 880, 624, 0.8],
  ]
  for (const [name, year, x, y, z] of views) {
    if (process.argv.length > 2 && !process.argv.slice(2).includes(name)) continue
    await p.goto(
      'http://127.0.0.1:4173/?original=0&year=' +
        year +
        '&lon=' +
        (-74.01 + (x - 700) / 57392) +
        '&lat=' +
        (40.707 - (y - 770) / 75520.8) +
        '&zoom=' +
        z +
        '&area=' +
        ({
          brooklyn1900: 3,
          queens1950: 4,
          bronx1967: 5,
          staten2000: 6,
          harlem1920: 2,
          cityplan: 2,
          park1854: 2,
          park1865: 2,
          grid1898: 2,
        }[name] || 0),
    )
    await p.locator('#evidence[data-ready=true]').waitFor({ timeout: 9000 })
    await p.evaluate(() => document.fonts.ready)
    if (failures.length) throw Error(name + ' ' + failures.join(' '))
    if ((await p.locator('#year').textContent()) !== String(year))
      throw Error(name + ' incorrect year')
    await p.screenshot({ path: 'screenshots/' + name + '.png' })
    console.log(name, await p.locator('#reference').evaluate((e) => ({ ...e.dataset })))
  }
} finally {
  await browser.close()
}
