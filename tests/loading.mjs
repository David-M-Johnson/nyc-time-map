// Usage: node tests/loading.mjs [baseline-dist] [candidate-dist]
// Cold browser contexts, same transport for both builds. Simulate CDN text compression.
import { chromium } from 'playwright'
import { createServer } from 'node:http'
import { readFileSync } from 'node:fs'
import { gzipSync } from 'node:zlib'
import { extname } from 'node:path'
import { once } from 'node:events'

function serve(root) {
  const cache = new Map()
  return createServer((req, res) => {
    const path = new URL(req.url, 'http://localhost').pathname
    const file = root + (path === '/' ? '/index.html' : path)
    const ext = extname(file)
    const type =
      {
        '.js': 'text/javascript',
        '.css': 'text/css',
        '.json': 'application/json',
        '.html': 'text/html',
        '.webp': 'image/webp',
        '.woff2': 'font/woff2',
        '.svg': 'image/svg+xml',
      }[ext] || 'application/octet-stream'
    const gzip = ['.js', '.css', '.json', '.html', '.svg'].includes(ext)
    try {
      if (!cache.has(file)) {
        const bytes = readFileSync(file)
        cache.set(file, gzip ? gzipSync(bytes) : bytes)
      }
      res.writeHead(200, { 'Content-Type': type, ...(gzip ? { 'Content-Encoding': 'gzip' } : {}) })
      res.end(cache.get(file))
    } catch {
      res.writeHead(404)
      res.end()
    }
  }).listen(0, '127.0.0.1')
}
const roots = process.argv.length > 2 ? process.argv.slice(2) : ['dist']
const browser = await chromium.launch({ channel: 'chrome' })
const servers = roots.map(serve)
try {
  await Promise.all(servers.map((server) => once(server, 'listening')))
  for (let run = 1; run <= Number(process.env.RUNS || 3); run++) {
    for (const path of [
      '',
      '?year=1854&zoom=1',
      '?year=1950&zoom=.34&lon=-73.988&lat=40.738',
      '?year=2005&zoom=.11&lon=-73.977&lat=40.73',
      '?year=2026&zoom=.043&lon=-73.98&lat=40.704',
      '?year=1887&zoom=.18&original=1',
    ]) {
      for (const [i, server] of servers.entries()) {
        const p = await browser.newPage({
          viewport: { width: 1440, height: 900 },
          deviceScaleFactor: Number(process.env.DPR || 1),
        })
        await p.addInitScript(() => performance.setResourceTimingBufferSize(5000))
        const c = await p.context().newCDPSession(p)
        await c.send('Network.emulateNetworkConditions', {
          offline: false,
          latency: 50,
          downloadThroughput: 5000000,
          uploadThroughput: 1000000,
        })
        await p.goto('http://127.0.0.1:' + server.address().port + '/' + path, {
          waitUntil: 'domcontentloaded',
        })
        await p.waitForFunction(() => document.querySelector('main').dataset.observation)
        const first = await p.evaluate(() => Math.round(performance.now()))
        await p.waitForFunction(() => document.querySelector('#evidence').dataset.ready === 'true')
        const metrics = await p.evaluate(() => ({
          ready: Math.round(performance.now()),
          KiB: Math.round(
            performance.getEntriesByType('resource').reduce((n, r) => n + r.transferSize, 0) / 1024,
          ),
        }))
        await p.waitForFunction(() => !document.querySelector('#rewind'))
        const interactive = await p.evaluate(() => Math.round(performance.now()))
        let seek
        if (path.startsWith('?year=2026')) {
          const start = await p.evaluate(() => performance.now())
          await p.getByRole('slider').press('Shift+ArrowUp')
          await p.waitForFunction(
            () =>
              !!document.querySelector('main[data-observation="2025"] #evidence[data-ready=true]'),
          )
          seek = await p.evaluate(
            (start) => ({
              seekMs: Math.round(performance.now() - start),
              seekKiB: Math.round(
                performance
                  .getEntriesByType('resource')
                  .reduce((n, r) => n + (r.startTime >= start ? r.transferSize : 0), 0) / 1024,
              ),
            }),
            start,
          )
        }
        console.log(
          JSON.stringify({
            run,
            root: roots[i],
            path: path || '1660',
            first,
            ...metrics,
            interactive,
            ...seek,
          }),
        )
        await p.close()
      }
    }
  }
} finally {
  await browser.close()
  servers.forEach((server) => server.close())
}
