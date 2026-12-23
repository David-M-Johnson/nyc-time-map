import { restoreBand } from './columns'
import { City } from './city'
import { composite, type Sprite } from './compositor'
import { unpack, type Patch, resolution, drawPatches, type Refinement } from './footprints'
import { surveyOpacity } from './pigment'
import type { View } from './map'

let worker: Worker | undefined
let serial = 0,
  disabled = false
const jobs = new Map<number, { resolve: (p: Patch[]) => void; reject: () => void }>()
type Target = { scale: number; tick: number; x: number; y: number; w: number; h: number }
function decode(buffer: ArrayBuffer, band: boolean, target: Target): Promise<Patch[]> {
  if (!disabled && !worker) {
    try {
      worker = new Worker(new URL('./wide-worker.ts', import.meta.url), { type: 'module' })
      worker.onmessage = ({ data }) => {
        const job = jobs.get(data.id)
        jobs.delete(data.id)
        if (data.patches) job?.resolve(data.patches)
        else job?.reject()
      }
      worker.onerror = () => {
        worker?.terminate()
        worker = undefined
        disabled = true
        for (const job of jobs.values()) job.reject()
        jobs.clear()
      }
    } catch {
      disabled = true
    }
  }
  if (!worker) return Promise.resolve(unpack(band ? restoreBand(buffer) : buffer))
  return new Promise((resolve, reject) => {
    const id = ++serial
    jobs.set(id, { resolve, reject })
    worker!.postMessage({ id, buffer, band, target }, [buffer])
  })
}

export async function bytes(url: string, priority: RequestPriority = 'auto', signal?: AbortSignal) {
  const compressed = import.meta.env.PROD && typeof DecompressionStream !== 'undefined'
  const r = await fetch(compressed ? url.replace('.bin', '.bin.packed') : url, {
    priority,
    signal,
    cache: url.startsWith('/evidence/detail/') || /display\.bin\?v=[a-f0-9]{16}$/.test(url)
      ? 'default'
      : 'no-cache',
  })
  if (!r.ok) throw Error('Evidence tile unavailable')
  if (compressed && r.body)
    return new Response(r.body.pipeThrough(new DecompressionStream('gzip'))).arrayBuffer()
  return r.arrayBuffer()
}

export class WideTiles {
  private tiles = new Map<string, Patch[]>()
  bands?: Record<
    string,
    [name: string, first: number, left: number, top: number, right: number, bottom: number][]
  >
  private jobs = new Map<string, AbortController>()
  private city = new City(bytes)
  private inCity = false
  constructor(
    private refresh: () => void,
    private pending: Set<string>,
    private failed: Set<string>,
  ) {}
  cancel(keep?: Set<string>) {
    for (const [src, controller] of this.jobs) {
      if (keep?.has(src)) continue
      this.jobs.delete(src)
      this.pending.delete(src)
      controller.abort()
    }
    for (const src of this.failed)
      if ((src.includes('/wide/') || src.includes('/band-')) && !keep?.has(src))
        this.failed.delete(src)
  }
  private vectors(src: string, target: Target) {
    if (this.pending.has(src) || this.failed.has(src)) return
    const controller = new AbortController()
    const { signal } = controller
    const band = src.includes('/band-')
    this.jobs.set(src, controller)
    this.pending.add(src)
    void bytes(src, 'auto', signal)
      .then(async (buffer) => {
        if (signal.aborted) return
        try {
          return await decode(buffer, band, target)
        } catch {
          if (signal.aborted) return
          // A crashed worker may already own the first buffer.
          const raw = await bytes(src, 'auto', signal)
          return unpack(band ? restoreBand(raw) : raw)
        }
      })
      .then((patches) => {
        if (patches && !signal.aborted) this.tiles.set(src, patches)
      })
      .catch(() => {
        if (!signal.aborted) this.failed.add(src)
      })
      .finally(() => {
        if (signal.aborted) return
        this.jobs.delete(src)
        this.pending.delete(src)
        this.refresh()
      })
  }
  warm() {
    if (this.inCity) this.city.warm()
  }
  useCity(scale: number, w: number, h: number) {
    return this.city.available() && w * h > 35e6 && resolution(scale, w, h) === 0.125
  }
  preload(time: number, scale: number, w: number, h: number) {
    if (this.useCity(scale, w, h)) return this.city.prepare(time)
  }
  draw(
    c: CanvasRenderingContext2D,
    keys: string[],
    v: View,
    time: number,
    scale: number,
    w: number,
    h: number,
    refinement: Refinement,
    moving: boolean,
  ) {
    this.inCity = this.useCity(scale, w, h)
    let count = 0
    if (this.inCity) {
      this.cancel()
      const frame = this.city.present(time)
      if (!frame) {
        const id = 'city-' + time
        if (!this.pending.has(id)) {
          this.pending.add(id)
          void this.city.prepare(time).finally(() => {
            this.pending.delete(id)
            this.refresh()
          })
        }
        return 0
      }
      const sprites: Sprite[] = []
      // Keep the vector renderer's south/east traversal at shared edges.
      for (const key of keys)
        for (const i of frame.groups.get(key) ?? []) {
          const tile = frame.surfaces[i]
          if (!tile?.count) continue
          const [, left, top, width, height, volume] = frame.layers[i]
          if (left > v.x + w || top > v.y + h || left + width < v.x - w || top + height < v.y - h)
            continue
          sprites.push({
            canvas: frame.image(i),
            version: tile.version,
            left,
            top,
            alpha: volume ? surveyOpacity(volume, time) : 1,
          })
          count += tile.count
        }
      if (composite(c, sprites, moving)) refinement.deferred = true
      return count
    }
    const target = {
      tick: Math.floor(time * 10 + 1e-7),
      scale: resolution(scale, w, h),
      x: v.x,
      y: v.y,
      w,
      h,
    }
    const current = new Set<string>()
    for (const key of keys) {
      const bands = this.bands?.[key]
      if (!bands) {
        current.add('/evidence/wide/' + key + '.bin?v=8')
        continue
      }
      for (const [name, first, l, t, r, b] of bands) {
        if (first > target.tick || l > v.x + w || r < v.x - w || t > v.y + h || b < v.y - h)
          continue
        current.add('/evidence/detail/' + name + '.bin')
      }
    }
    this.cancel(current)
    for (const src of current) {
      const patches = this.tiles.get(src)
      if (patches) {
        count += drawPatches(c, patches, time, scale, v.x, v.y, w, h, refinement)
        // After the first visible draw only the normal raster LRU should
        // retain pixel memory. The camera may have moved during a decode.
        for (const patch of patches) patch.seed = undefined
      } else this.vectors(src, target)
    }
    return count
  }
}
