// Compile the same sampled building events used by the live renderer.
// Coordinates in a patch never move. XOR reverses a change without a
// second download or another rasterization of a million outlines.
import { mkdirSync, writeFileSync } from 'node:fs'
import { gzipSync } from 'node:zlib'
import { createHash } from 'node:crypto'
import { advance } from '../src/footprints.ts'

// A small number of exact RGBA values cover most of the city. Store the
// common 240 in one byte, up to 3840 in two bytes, and escape literal
// values (including headers). Keep the control bytes together for gzip.
function encodeFrame(parts) {
  const raw = Buffer.concat(parts)
  const words = new Uint32Array(raw.buffer, raw.byteOffset, raw.length / 4)
  const frequency = new Map()
  for (const word of words) frequency.set(word, (frequency.get(word) ?? 0) + 1)
  const palette = [...frequency]
    .sort((a, b) => b[1] - a[1])
    .slice(0, 3840)
    .map(([word]) => word)
  const codes = new Map(palette.map((w, i) => [w, i]))
  const tags = Buffer.alloc(words.length)
  const values = Buffer.alloc(raw.length)
  let pos = 0
  for (let i = 0; i < words.length; i++) {
    const code = codes.get(words[i])
    if (code === undefined) {
      tags[i] = 255
      pos = values.writeUInt32LE(words[i], pos)
    } else if (code < 240) tags[i] = code
    else {
      tags[i] = 240 + (code >>> 8)
      values[pos++] = code & 255
    }
  }
  return [
    Buffer.from(new Uint32Array([words.length, palette.length, ...palette]).buffer),
    tags,
    values.subarray(0, pos),
  ]
}

export function cityChanges(root, dates) {
  const layers = []
  const frames = new Map(dates.map((y) => [y * 10, []]))
  const changes = new Map()
  const header = (...values) => Buffer.from(new Int32Array(values).buffer)

  function record(key, p) {
    const id = layers.length
    const width = Math.ceil(p.w / 8),
      height = Math.ceil(p.h / 8)
    if (width * height > 65535) throw Error('City patch needs larger offsets')
    layers.push([key, p.x + p.tx, p.y + p.ty, p.w, p.h, p.volume || 0])
    const pixels = new Uint32Array(width * height)
    const image = { width, height, data: new Uint8ClampedArray(pixels.buffer) }
    const s = { image, scale: 0.125, sums: new Int16Array(image.data.length), at: 0, count: 0 }
    const previous = new Uint32Array(pixels.length)
    const offsets = new Uint16Array(pixels.length + 1)
    const values = new Uint32Array(pixels.length)
    const times = new Set(frames.keys())
    for (const e of p.events) times.add(Math.floor(e / 2 ** 32))
    for (const t of [...times].sort((a, b) => a - b)) {
      const before = s.count
      const dirty = advance(p, s, t)
      if (dirty) {
        const [x, y, w, h] = dirty
        let n = 0
        for (let j = y; j < y + h; j++) {
          for (let i = j * width + x, end = i + w; i < end; i++) {
            // Skip invisible RGB left behind by a removal.
            const value = pixels[i] >>> 24 ? pixels[i] : 0
            if (previous[i] === value) continue
            offsets[n] = i
            values[n++] = previous[i] ^ value
            previous[i] = value
          }
        }
        if (n || s.count !== before) {
          if (!changes.has(t)) changes.set(t, [])
          if (n % 2) offsets[n] = 0
          changes
            .get(t)
            .push(
              header(id, s.count - before, n),
              Buffer.copyBytesFrom(offsets, 0, n + (n % 2)),
              Buffer.copyBytesFrom(values, 0, n),
            )
        }
      }
      if (frames.has(t) && s.count)
        frames.get(t).push(header(id, s.count), Buffer.copyBytesFrom(previous))
    }
  }

  function save(name, parts) {
    const bytes = gzipSync(Buffer.concat(parts), { level: 6 })
    const hash = createHash('sha256').update(bytes).digest('hex').slice(0, 16)
    const path = name + '-' + hash + '.bin'
    writeFileSync(root + '/' + path + '.packed', bytes)
    return { path, bytes: bytes.length }
  }

  function finish() {
    const bases = [{ t: 0, path: '', bytes: 0 }]
    for (const [t, parts] of frames)
      bases.push({ t, ...save(t / 10 + '/frame', encodeFrame(parts)) })
    mkdirSync(root + '/changes', { recursive: true })
    const chunks = []
    let batch = [],
      length = 0,
      start = 0,
      end = 0
    function flush() {
      if (!batch.length) return
      chunks.push({ start, end, ...save('changes/' + start, batch) })
      batch = []
      length = 0
    }
    const ticks = [...changes.keys()].sort((a, b) => a - b)
    for (const t of ticks) {
      const payload = Buffer.concat(changes.get(t))
      if (length + payload.length > 1050000 || frames.has(end) || t === 20260) flush()
      if (!length) start = t
      batch.push(header(t, payload.length / 4), payload)
      end = t
      length += payload.length
    }
    flush()
    writeFileSync(root + '/city.json', JSON.stringify({ layers, bases, chunks, ticks }))
  }
  return { record, finish }
}
