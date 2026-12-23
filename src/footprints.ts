import { clay, surveyClay, surveyOpacity } from './pigment.ts'

// Packed footprint events are sorted once, in both directions. Signed sample
// counts let a seek undo a roof without erasing its neighbors or replaying history.
type Raster = {
  image: { width: number; height: number; data: Uint8ClampedArray<ArrayBuffer> }
  sums: Int16Array
  scale: number
  at: number
  count: number
}
type Surface = Raster & {
  canvas: HTMLCanvasElement
  ctx: CanvasRenderingContext2D
  image: ImageData
}
export type Patch = {
  x: number
  y: number
  w: number
  h: number
  tx: number
  ty: number
  data: DataView
  volume?: number
  events: Float64Array
  seed?: Raster
  surface?: Surface
}
const cache = new Set<Patch>()
let pixels = 0
function release(p: Patch) {
  if (!p.surface) return
  const c = p.surface.canvas
  pixels -= c.width * c.height
  c.width = c.height = 0
  p.surface = undefined
  cache.delete(p)
}
const TODAY = 20260
// 32 bits for signed offset, upper bits for time. Adding and removing
// exactly the same coverage is reversible even for subpixel geometry.
const stride = 2 ** 32
export function unpack(buf: ArrayBuffer) {
  const data = new DataView(buf),
    patches: Patch[] = []
  const read = (i: number) => data.getInt16(i, true)
  for (let i = 0; i < buf.byteLength;) {
    const tx = read(i) * 1024,
      ty = read(i + 2) * 1024
    const x = Math.floor(read(i + 4) / 10) - 4,
      y = Math.floor(read(i + 6) / 10) - 4
    const w = Math.ceil(read(i + 8) / 10) - x + 4,
      h = Math.ceil(read(i + 10) / 10) - y + 4
    const n = data.getUint32(i + 12, true)
    i += 16
    const events = new Float64Array(3 * n)
    const volumes = new Map<
      number,
      { events: number[]; l: number; t: number; r: number; b: number }
    >()
    let m = 0
    for (let j = 0; j < n; j++) {
      const born = data.getUint16(i, true),
        end = Math.min(TODAY, data.getUint16(i + 2, true))
      const flags = data.getUint8(i + 4),
        points = data.getUint16(i + 5, true)
      const today = !!(flags & 16)
      if (flags & 32 && born < end) {
        // A property volume often covers only a corner of a delivery tile.
        // Allocate its raster for the actual ink bounds, including edge samples.
        const list = volumes.get(born) ?? {
          events: [],
          l: Infinity,
          t: Infinity,
          r: -Infinity,
          b: -Infinity,
        }
        list.events.push(born * stride + i * 2, end * stride + i * 2 + 1)
        const x0 = read(i + 7),
          y0 = read(i + 9)
        for (let q = 0, k = i + 7; q < points; q++) {
          const delta = q > 0 && flags & 8
          const a = delta ? x0 + (data.getUint8(k) - 128) * 5 : read(k)
          const b = delta ? y0 + (data.getUint8(k + 1) - 128) * 5 : read(k + 2)
          list.l = Math.min(list.l, a)
          list.r = Math.max(list.r, a)
          list.t = Math.min(list.t, b)
          list.b = Math.max(list.b, b)
          k += delta ? 2 : 4
        }
        volumes.set(born, list)
      } else if (born < end) {
        events[m++] = born * stride + i * 2
        if (!today || end < TODAY) events[m++] = end * stride + i * 2 + 1
      }
      if (today && (born >= end || end < TODAY)) events[m++] = TODAY * stride + i * 2
      i += 7 + (flags & 8 ? 2 * points + 2 : 4 * points)
    }
    for (const [date, list] of volumes) {
      const x = Math.floor(list.l / 10) - 4,
        y = Math.floor(list.t / 10) - 4
      const w = Math.ceil(list.r / 10) + 4 - x,
        h = Math.ceil(list.b / 10) + 4 - y
      patches.push({
        data,
        x,
        y,
        w,
        h,
        tx,
        ty,
        volume: date / 10,
        events: Float64Array.from(list.events).sort(),
      })
    }
    if (m) patches.push({ data, x, y, w, h, tx, ty, events: events.slice(0, m).sort() })
  }
  return patches
}
const asRgb = (col: string) => parseInt(col.slice(1), 16)
const palette = [...clay, '#79513b'].map(asRgb)
const surveyPalette = surveyClay.map(asRgb)
// Four horizontal scans with fractional coverage along each row. Keep separate
// weighted color totals rather than rounding after each individual building.
let xs = new Float64Array(512),
  ys = new Float64Array(512),
  cross = new Float64Array(512)
function add(s: Int16Array, i: number, q: number, color: number) {
  s[i] += q
  s[i + 1] += q * ((color >> 16) - 160)
  s[i + 2] += q * (((color >> 8) & 255) - 128)
  s[i + 3] += q * ((color & 255) - 96)
}
function raster(p: Patch, s: Raster, at: number, sign: number, dirty: number[]) {
  const { data } = p,
    { sums, scale } = s,
    width = s.image.width
  const flags = data.getUint8(at + 4),
    n = data.getUint16(at + 5, true)
  if (xs.length < n + 1) {
    xs = new Float64Array(n + 1)
    ys = new Float64Array(n + 1)
    cross = new Float64Array(n + 1)
  }
  const x0 = data.getInt16(at + 7, true) / 10,
    y0 = data.getInt16(at + 9, true) / 10
  const color = (flags & 64 ? surveyPalette : palette)[flags & 7]
  let l = (xs[0] = (x0 - p.x) * scale),
    t = (ys[0] = (y0 - p.y) * scale),
    r = l,
    b = t
  for (let j = 1, k = at + 11; j < n; j++) {
    let x, y
    if (flags & 8) {
      x = xs[0] + (data.getUint8(k) - 128) * 0.5 * scale
      y = ys[0] + (data.getUint8(k + 1) - 128) * 0.5 * scale
      k += 2
    } else {
      x = (data.getInt16(k, true) / 10 - p.x) * scale
      y = (data.getInt16(k + 2, true) / 10 - p.y) * scale
      k += 4
    }
    xs[j] = x
    ys[j] = y
    l = Math.min(l, x)
    t = Math.min(t, y)
    r = Math.max(r, x)
    b = Math.max(b, y)
  }
  xs[n] = xs[0]
  ys[n] = ys[0]
  dirty[0] = Math.min(dirty[0], Math.floor(l) - 1)
  dirty[1] = Math.min(dirty[1], Math.floor(t) - 1)
  dirty[2] = Math.max(dirty[2], Math.ceil(r) + 1)
  dirty[3] = Math.max(dirty[3], Math.ceil(b) + 1)
  for (let h = Math.ceil(t * 4 - 0.5); h < b * 4 - 0.5; h++) {
    const scan = (h + 0.5) / 4
    let m = 0
    for (let j = 0; j < n; j++) {
      if (ys[j] > scan === ys[j + 1] > scan) continue
      const x = xs[j] + ((xs[j + 1] - xs[j]) * (scan - ys[j])) / (ys[j + 1] - ys[j])
      let k = m++
      while (k && cross[k - 1] > x) {
        cross[k] = cross[k - 1]
        k--
      }
      cross[k] = x
    }
    for (let j = 0; j < m; j += 2) {
      const a = Math.round(cross[j] * 16),
        z = Math.round(cross[j + 1] * 16)
      for (let u = a >> 4; u * 16 < z; u++) {
        const q = Math.min(z, (u + 1) * 16) - Math.max(a, u * 16)
        add(sums, ((h >> 2) * width + u) * 4, q * sign, color)
      }
    }
  }
  // Hairline edge samples at larger overview scales.
  if (scale >= 0.25) {
    for (let j = 0; j < n; j++) {
      const dx = xs[j + 1] - xs[j],
        dy = ys[j + 1] - ys[j]
      const len = Math.sqrt(dx * dx + dy * dy)
      const steps = Math.ceil(len * 2)
      if (!steps) continue
      const weight = Math.round((64 * 0.85 * scale * len) / steps)
      for (let k = 0; k < steps; k++) {
        const x = xs[j] + (dx * (k + 0.5)) / steps,
          y = ys[j] + (dy * (k + 0.5)) / steps
        add(sums, (Math.floor(y) * width + Math.floor(x)) * 4, sign * weight, palette[7])
      }
    }
  }
}
export function seedRaster(p: Patch, t: number, scale: number) {
  const width = Math.ceil(p.w * scale),
    height = Math.ceil(p.h * scale)
  const data = new Uint8ClampedArray(width * height * 4)
  const s = {
    image: { width, height, data },
    sums: new Int16Array(data.length),
    scale,
    at: 0,
    count: 0,
  }
  advance(p, s, t)
  return s
}
function paint(p: Patch, t: number, res: number) {
  if (!p.surface || res !== p.surface.scale) {
    release(p)
    const canvas = document.createElement('canvas')
    canvas.width = Math.ceil(p.w * res)
    canvas.height = Math.ceil(p.h * res)
    const ctx = canvas.getContext('2d', { willReadFrequently: true })!
    const seed = p.seed?.scale === res ? p.seed : undefined
    p.seed = undefined
    const image = seed
      ? new ImageData(seed.image.data, canvas.width)
      : ctx.createImageData(canvas.width, canvas.height)
    if (seed) ctx.putImageData(image, 0, 0)
    pixels += canvas.width * canvas.height
    p.surface = {
      canvas,
      ctx,
      image,
      sums: seed?.sums ?? new Int16Array(image.data.length),
      scale: res,
      at: seed?.at ?? 0,
      count: seed?.count ?? 0,
    }
  }
  cache.delete(p)
  cache.add(p)
  while (pixels > 24000000 && cache.size > 1) release(cache.values().next().value!)
  const s = p.surface
  const dirty = advance(p, s, t)
  if (dirty) s.ctx.putImageData(s.image, 0, 0, ...dirty)
  return s
}
export function advance(
  p: Patch,
  s: Raster,
  t: number,
): [number, number, number, number] | undefined {
  const events = p.events,
    cutoff = (t + 1) * stride
  if (
    (s.at === events.length || events[s.at] >= cutoff) &&
    (s.at === 0 || events[s.at - 1] < cutoff)
  )
    return
  const { width, height, data } = s.image
  const dirty = [width, height, 0, 0]
  const forward = s.at === 0 || events[s.at - 1] < cutoff
  while (
    forward ? s.at < events.length && events[s.at] < cutoff : s.at > 0 && events[s.at - 1] >= cutoff
  ) {
    const code = events[forward ? s.at++ : --s.at] >>> 0
    const sign = (code & 1 ? -1 : 1) * (forward ? 1 : -1)
    raster(p, s, code >>> 1, sign, dirty)
    s.count += sign
  }
  const x = Math.max(0, dirty[0]),
    y = Math.max(0, dirty[1]),
    r = Math.min(width, dirty[2]),
    b = Math.min(height, dirty[3])
  const sums = s.sums
  for (let row = y; row < b; row++) {
    for (let i = (row * width + x) * 4, end = (row * width + r) * 4; i < end; i += 4) {
      const q = sums[i]
      data[i + 3] = q * 4
      if (!q) continue
      data[i] = 160 + sums[i + 1] / q
      data[i + 1] = 128 + sums[i + 2] / q
      data[i + 2] = 96 + sums[i + 3] / q
    }
  }
  return [x, y, r - x, b - y]
}
// Keep existing device-scale patches throughout a wheel gesture. Budget
// resolution changes across frames instead of rebuilding a borough in one RAF.
export type Refinement = { deadline: number; deferred: boolean }
export function resolution(pixelScale: number, w: number, h: number) {
  const target = Math.max(0.125, 2 ** (Math.ceil(Math.log2(pixelScale * 1.3) * 2) / 2))
  const budget = Math.sqrt(20e6 / ((w * 2 + 2080) * (h * 2 + 2080)))
  const res = Math.max(0.125, Math.min(target, 2 ** (Math.floor(Math.log2(budget) * 2) / 2)))
  return res
}
export function drawPatches(
  c: CanvasRenderingContext2D,
  patches: Patch[],
  time: number,
  pixelScale: number,
  x: number,
  y: number,
  w: number,
  h: number,
  refinement: Refinement,
) {
  const res = resolution(pixelScale, w, h)
  const t = Math.floor(time * 10 + 1e-7)
  let count = 0
  for (const p of patches) {
    const left = p.x + p.tx,
      top = p.y + p.ty
    if (
      left > x + w ||
      top > y + h ||
      left + p.w < x - w ||
      top + p.h < y - h ||
      (p.volume && p.events[p.events.length - 1] < (t + 1) * stride) ||
      p.events[0] >= (t + 1) * stride
    )
      continue
    let desired = res
    if (p.surface && p.surface.scale !== res && performance.now() > refinement.deadline) {
      desired = p.surface.scale
      refinement.deferred = true
    }
    const s = paint(p, t, desired)
    if (s.count) {
      c.globalAlpha = p.volume ? surveyOpacity(p.volume, time) : 1
      c.drawImage(s.canvas, left, top, s.canvas.width / desired, s.canvas.height / desired)
    }
    count += s.count
  }
  return count
}
