// Each layer is one small piece of a dated building survey. Keep transparent
// pixels in straight RGBA here. Reading them back from a premultiplied canvas
// would lose color information on every rewind.
export type Tile = [key: string, left: number, top: number, w: number, h: number, volume: number]
type Asset = { path: string; bytes: number }
type Base = Asset & { t: number }
type Chunk = Asset & { start: number; end: number }
export type CityIndex = { layers: Tile[]; bases: Base[]; chunks: Chunk[]; ticks: number[] }
type Surface = {
  pixels: Uint32Array<ArrayBuffer>
  count: number
  canvas?: HTMLCanvasElement
  version: number
  drawn?: number
}

function decodeFrame(frame: ArrayBuffer) {
  const view = new DataView(frame)
  const length = view.getUint32(0, true)
  const palette = new Uint32Array(frame, 8, view.getUint32(4, true))
  const data = new Uint32Array(length)
  const bytes = new Uint8Array(frame)
  const start = 8 + palette.byteLength
  let pos = start + length
  for (let i = 0; i < length; i++) {
    const code = bytes[start + i]
    if (code < 240) data[i] = palette[code]
    else if (code < 255) data[i] = palette[((code - 240) << 8) + bytes[pos++]]
    else {
      data[i] = view.getUint32(pos, true)
      pos += 4
    }
  }
  if (pos !== bytes.length) throw Error('Invalid overview length')
  return data
}

export class CityFrame {
  readonly layers: Tile[]
  readonly groups = new Map<string, number[]>()
  readonly surfaces: (Surface | undefined)[] = []
  tick = 0

  constructor(layers: Tile[]) {
    this.layers = layers
    for (const [i, [key]] of layers.entries()) {
      if (!this.groups.has(key)) this.groups.set(key, [])
      this.groups.get(key)!.push(i)
    }
  }

  private surface(id: number) {
    const [, , , w, h] = this.layers[id]
    return (this.surfaces[id] ??= {
      count: 0,
      version: 0,
      pixels: new Uint32Array(Math.ceil(w / 8) * Math.ceil(h / 8)),
    })
  }

  reset(t: number, frame?: ArrayBuffer) {
    this.surfaces.length = 0
    this.tick = t
    if (!frame) return
    const data = decodeFrame(frame)
    for (let i = 0; i < data.length;) {
      const id = data[i++]
      const count = data[i++]
      const [, , , w, h] = this.layers[id]
      const end = i + Math.ceil(w / 8) * Math.ceil(h / 8)
      this.surfaces[id] = { count, pixels: data.subarray(i, end), version: 0 }
      i = end
    }
  }

  // A chunk contains independent tenths of years. Pixel XOR and signed
  // counts commute, so backward seeks can read the same stream in order.
  apply(buffer: ArrayBuffer, to: number) {
    const lo = Math.min(this.tick, to)
    const hi = Math.max(this.tick, to)
    const sign = to > this.tick ? 1 : -1
    const data = new Int32Array(buffer)
    const offsets = new Uint16Array(buffer)
    for (let i = 0; i < data.length;) {
      const date = data[i++]
      const words = data[i++]
      const end = i + words
      if (date <= lo || date > hi) {
        i = end
        continue
      }
      while (i < end) {
        const s = this.surface(data[i++])
        s.count += sign * data[i++]
        const n = data[i++]
        const start = 2 * i
        i += (n + 1) >>> 1
        for (let j = 0; j < n; j++) s.pixels[offsets[start + j]] ^= data[i++]
        if (n) s.version++
      }
    }
  }

  image(id: number) {
    const s = this.surfaces[id]!
    if (!s.canvas) {
      const canvas = document.createElement('canvas')
      const [, , , w, h] = this.layers[id]
      canvas.width = Math.ceil(w / 8)
      canvas.height = Math.ceil(h / 8)
      s.canvas = canvas
    }
    if (s.version !== s.drawn) {
      const canvas = s.canvas
      const rgba = new Uint8ClampedArray(s.pixels.buffer, s.pixels.byteOffset, s.pixels.byteLength)
      canvas
        .getContext('2d', { willReadFrequently: true })!
        .putImageData(new ImageData(rgba, canvas.width), 0, 0)
      s.drawn = s.version
    }
    return s.canvas
  }
}

const root = '/evidence/wide/'
type ReadBytes = (path: string, priority: RequestPriority) => Promise<ArrayBuffer>

export class City {
  private index?: CityIndex
  private job?: Promise<void>
  private frame?: CityFrame
  private data = new Map<string, ArrayBuffer>()
  private pending = new Map<string, Promise<void>>()
  private disabled = false

  private bytes: ReadBytes
  constructor(bytes: ReadBytes) {
    this.bytes = bytes
  }

  private tick(year: number) {
    const t = Math.floor(year * 10 + 1e-7)
    const dates = this.index!.ticks
    for (let i = dates.length - 1; i >= 0; i--) if (dates[i] <= t) return dates[i]
    return 0
  }

  available() {
    return !this.disabled && import.meta.env.PROD && typeof DecompressionStream !== 'undefined'
  }

  private load(asset: Asset, priority: RequestPriority) {
    const { path } = asset
    if (this.data.has(path)) return
    const job = this.pending.get(path)
    if (job) return job
    const task = this.bytes(root + path, priority)
      .then((buffer) => {
        this.data.set(path, buffer)
      })
      .finally(() => this.pending.delete(path))
    this.pending.set(path, task)
    return task
  }

  // Prefer the current pixels for nearby seeks. For long jumps compare the
  // remaining compressed bytes against starting from each periodic snapshot.
  private plan(to: number) {
    const { bases, chunks } = this.index!
    const cost = (a: Asset) => (this.data.has(a.path) ? 0 : a.bytes)
    const route = (from: number, base?: Base) => {
      const steps = chunks.filter(
        (a) => a.start <= Math.max(from, to) && a.end > Math.min(from, to) && from !== to,
      )
      return {
        base,
        steps,
        size: steps.reduce((n, a) => n + cost(a), base ? cost(base) : 0),
      }
    }
    let best = route(this.frame!.tick)
    for (const base of bases) {
      const next = route(base.t, base)
      if (next.size < best.size) best = next
    }
    return best
  }

  async prepare(year: number) {
    if (!this.available()) return
    try {
      if (!this.index) {
        await (this.job ??= fetch(root + 'city.json', { cache: 'no-cache' }).then(async (r) => {
          if (!r.ok) throw Error('Missing city index')
          const index: CityIndex = await r.json()
          this.index = index
          this.frame = new CityFrame(index.layers)
        }))
      }
      const t = this.tick(year)
      if (this.frame!.tick === t) return
      const { base, steps } = this.plan(t)
      await Promise.all([
        base?.path ? this.load(base, 'high') : undefined,
        ...steps.map((a) => this.load(a, 'high')),
      ])
    } catch {
      // A missing overview must still leave the dated vector path available.
      this.disabled = true
      this.data.clear()
      this.frame = undefined
    }
  }

  warm() {
    if (!this.index || !this.frame?.tick || this.disabled) return
    const t = this.frame.tick
    const chunks = this.index.chunks
    const upcoming = chunks.find((a) => a.end > t)
    const prior = [...chunks].reverse().find((a) => a.start <= t)
    for (const a of [upcoming, prior]) if (a) void this.load(a, 'low')?.catch(() => {})
  }

  // Stage bytes independently. Apply them only when painting the winning
  // request, never from an asynchronous completion for an abandoned year.
  present(year: number) {
    if (!this.index || !this.frame) return
    const t = this.tick(year)
    const frame = this.frame
    if (frame.tick === t) return frame
    const { base, steps } = this.plan(t)
    if (steps.some((a) => !this.data.has(a.path)) || (base?.path && !this.data.has(base.path)))
      return
    if (base) frame.reset(base.t, this.data.get(base.path))
    for (const a of steps) frame.apply(this.data.get(a.path)!, t)
    frame.tick = t
    // Discard expanded keyframes. Keep only nearby reversible updates.
    for (const a of this.index.bases) this.data.delete(a.path)
    const chunks = this.index.chunks
    const at = chunks.findIndex((c) => c.end >= t)
    chunks.forEach((c, i) => {
      if (Math.abs(i - at) > 3) this.data.delete(c.path)
    })
    return frame
  }
}
