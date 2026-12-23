// Use the interactive rasterizer at its lowest native resolution. Each layer
// keeps its own bounds, population and opacity so edge clipping stays identical.
import { readFileSync, readdirSync, mkdirSync, writeFileSync } from 'node:fs'
import { gzipSync } from 'node:zlib'
import { cityChanges } from './city-changes.mjs'
import { advance, unpack } from '../src/footprints.ts'
const root = 'dist/evidence/wide'
const years = [1898, 1947, 1967, 2000, 2010, 2026]
const city = cityChanges(root, years)
for (const year of years) mkdirSync(root + '/' + year, { recursive: true })
for (const file of readdirSync(root).filter((name) => name.endsWith('.bin'))) {
  const data = readFileSync(root + '/' + file)
  const patches = unpack(data.buffer.slice(data.byteOffset, data.byteOffset + data.length))
  const layers = years.map(() => [])
  for (const p of patches) {
    city.record(file.slice(0, -4), p)
    const width = Math.ceil(p.w / 8),
      height = Math.ceil(p.h / 8)
    const image = { width, height, data: new Uint8ClampedArray(width * height * 4) }
    const s = { image, scale: 1 / 8, sums: new Int16Array(image.data.length), at: 0, count: 0 }
    for (const [i, year] of years.entries()) {
      advance(p, s, year * 10)
      if (!s.count) continue
      const header = new Int32Array([p.x + p.tx, p.y + p.ty, p.w, p.h, s.count, p.volume || 0])
      layers[i].push(Buffer.from(header.buffer), Buffer.from(image.data))
    }
  }
  for (const [i, year] of years.entries())
    writeFileSync(root + '/' + year + '/' + file + '.packed', gzipSync(Buffer.concat(layers[i])))
}
city.finish()
