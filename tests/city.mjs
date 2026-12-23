// Exercise all changes in both directions against the independent geometry
// path, including non-integer survey dates and every random-access snapshot.
import assert from 'node:assert/strict'
import { readFileSync, readdirSync } from 'node:fs'
import { gunzipSync } from 'node:zlib'
import { CityFrame } from '../src/city.ts'
import { advance, unpack } from '../src/footprints.ts'

const root = 'dist/evidence/wide/'
const index = JSON.parse(readFileSync(root + 'city.json'))
const exact = (b) => b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength)
const load = (a) => exact(gunzipSync(readFileSync(root + a.path + '.packed')))
const patches = []
const dates = new Set()
for (const file of readdirSync(root).filter((s) => s.endsWith('.bin'))) {
  for (const p of unpack(exact(readFileSync(root + file)))) {
    const width = Math.ceil(p.w / 8)
    const height = Math.ceil(p.h / 8)
    const pixels = new Uint32Array(width * height)
    const image = { width, height, data: new Uint8ClampedArray(pixels.buffer) }
    const raster = { image, scale: 1 / 8, sums: new Int16Array(image.data.length), at: 0, count: 0 }
    assert.deepEqual(index.layers[patches.length], [
      file.slice(0, -4),
      p.x + p.tx,
      p.y + p.ty,
      p.w,
      p.h,
      p.volume || 0,
    ])
    for (const e of p.events) dates.add(Math.floor(e / 2 ** 32))
    patches.push({ p, raster, pixels })
  }
}
assert.equal(patches.length, index.layers.length)
const frame = new CityFrame(index.layers)
const ticks = [...dates].sort((a, b) => a - b)
const chunks = index.chunks.map((a) => ({ ...a, data: load(a) }))
const snapshots = new Map(index.bases.filter((a) => a.path).map((a) => [a.t, a]))
const verify = (frame, id, pixels, count) => {
  const layer = frame.surfaces[id]
  assert.equal(layer?.count ?? 0, count, 'Count ' + frame.tick + '/' + id)
  for (let i = 0; i < pixels.length; i++) {
    const value = pixels[i] >>> 24 ? pixels[i] : 0
    if (value !== (layer?.pixels[i] ?? 0)) assert.fail('Pixel ' + frame.tick + '/' + id + '/' + i)
  }
}
const step = (t) => {
  const a = Math.min(t, frame.tick)
  const b = Math.max(t, frame.tick)
  for (const chunk of chunks) if (chunk.start <= b && chunk.end > a) frame.apply(chunk.data, t)
  const forward = frame.tick < t
  frame.tick = t
  const base = forward && snapshots.get(t)
  const snapshot = base && new CityFrame(index.layers)
  if (snapshot) snapshot.reset(t, load(base))
  let changed = false
  for (const [i, { p, raster, pixels }] of patches.entries()) {
    const dirty = advance(p, raster, t)
    if (dirty) changed = true
    if (dirty || snapshot || !t) verify(frame, i, pixels, raster.count)
    if (snapshot) verify(snapshot, i, pixels, raster.count)
  }
  if (changed && forward) assert(index.ticks.includes(t), 'Missing date ' + t)
}
for (const t of ticks) step(t)
for (const t of ticks.reverse()) step(t)
step(0)
console.log(
  'Verified',
  ticks.length,
  'dates forward and backward,',
  snapshots.size,
  'snapshots and',
  patches.length,
  'layers against source geometry',
)
