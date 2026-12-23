import colonial from '../data/colonial-traces.json'
import traces from '../data/district-traces.json'
import index from '../data/district-index.json'
import { intersects } from './mosaic'
import { type Engraver, type View } from './map'

type Rect = [number, number, number, number]
type Sheet = keyof typeof index.sheets
type Cut = [Sheet, Rect, Rect, number[][]]
type Patch = { key: Sheet; rect: Rect; bounds: Rect; rings: number[][]; path: Path2D }
const root = '/reference/district/'
export const districtYears = index.years
// The digitising frame is the rectified print, in atlas units per pixel.
const routes = [...colonial, ...traces].map(
  ({ frame: [left, top, step], keys, year, places, lines }) => {
    const path = new Path2D()
    for (const line of lines) {
      path.moveTo(left + line[0] * step, top + line[1] * step)
      for (let i = 2; i < line.length; i += 2)
        path.lineTo(left + line[i] * step, top + line[i + 1] * step)
    }
    return {
      year,
      owner: year < 1800 ? keys[0] : undefined,
      path,
      places: places.map(([name, x, y]) => ({
        text: String(name),
        x: left + Number(x) * step,
        y: top + Number(y) * step,
        angle: 0,
        importance: 4,
      })),
    }
  },
)
export class DistrictInk {
  labels: (typeof routes)[number]['places'] = []
  center?: (typeof index.sheets)[Sheet]
  private probe = document.createElement('canvas').getContext('2d')!

  visible = new Set<Sheet>()
  private images = new Map<string, HTMLImageElement>()
  private editions = new Map<number, Patch[]>()
  private jobs = new Map<string, Promise<void>>()
  constructor(
    private engine: Engraver,
    private pending: Set<string>,
    private failed: Set<string>,
    private refresh: () => void,
  ) {}
  private request(id: string, load: () => Promise<void>) {
    if (this.failed.has(id)) return
    const running = this.jobs.get(id)
    if (running) return running
    this.pending.add(id)
    const job = load()
      .catch(() => {
        this.failed.add(id)
      })
      .finally(() => {
        this.pending.delete(id)
        this.jobs.delete(id)
        this.refresh()
      })
    this.jobs.set(id, job)
    return job
  }
  private edition(year: number) {
    return year < 1898 ? districtYears.filter((y) => y <= year).at(-1) : undefined
  }
  private load(year: number) {
    const url = root + year + '.json'
    return this.request(url, async () => {
      const response = await fetch(url)
      if (!response.ok) throw Error('Missing district cutlines')
      const rows: Cut[] = await response.json()
      this.editions.set(
        year,
        rows.map(([key, rect, bounds, rings]) => {
          const path = new Path2D()
          for (const r of rings) {
            path.moveTo(r[0], r[1])
            for (let i = 2; i < r.length; i += 2) path.lineTo(r[i], r[i + 1])
            path.closePath()
          }
          return { key, rect, bounds, rings, path }
        }),
      )
    })
  }
  private texture({ key, rect }: Patch, v: View) {
    return Math.max(rect[2], rect[3]) * this.engine.unit * v.z * this.engine.ratio < 900
      ? key + '-small'
      : key
  }
  private image(key: string) {
    const url = root + key + '.webp'
    return this.request(url, async () => {
      const img = new Image()
      img.src = url
      await img.decode()
      this.images.set(key, img)
    })
  }
  private patches(v: View, year: number) {
    const k = 2 * this.engine.unit * v.z
    return this.editions
      .get(year)
      ?.filter((p) => intersects(p, v, this.engine.width / k, this.engine.height / k))
  }
  async prepare(v: View, time: number) {
    const year = this.edition(time)
    if (!year) return
    if (!this.editions.has(year)) await this.load(year)
    const patches = this.patches(v, year) ?? []
    await Promise.all(
      patches
        .map((p) => this.texture(p, v))
        .map((key) => (this.images.has(key) ? undefined : this.image(key))),
    )
  }
  paint(c: CanvasRenderingContext2D, v: View, time: number) {
    this.visible.clear()
    this.labels = []
    this.center = undefined
    const year = this.edition(time)
    if (!year) return
    const patches = this.patches(v, year)
    if (!patches) {
      void this.load(year)
      return
    }
    const coverage = new Path2D()
    const scale = this.engine.unit * v.z
    for (const patch of patches) {
      const { key, rect, path } = patch
      coverage.addPath(path)
      if (this.probe.isPointInPath(path, v.x, v.y, 'evenodd')) this.center = index.sheets[key]
      const id = this.texture(patch, v)
      if (!this.images.has(id)) void this.image(id)
      const img = this.images.get(id) ?? this.images.get(key) ?? this.images.get(key + '-small')
      if (!img) continue
      this.visible.add(key)
      c.save()
      c.clip(path, 'evenodd')
      c.globalCompositeOperation = 'multiply'
      c.imageSmoothingQuality = 'high'
      c.globalAlpha =
        key === 'context-13077' || key === 'eddy-1828'
          ? Math.min(0.27, 0.009 / scale)
          : key === 'context-15264'
            ? Math.min(0.78, 0.57 / Math.sqrt(scale))
            : key === 'environs'
              ? Math.min(0.24, 0.014 / scale)
              : Math.min(
                  /context-(12809|16147|16216|27053)$/.test(key) ? 0.21 : 0.51,
                  0.17 / Math.sqrt(scale),
                )
      c.drawImage(img, ...rect)
      c.restore()
    }
    if (!patches.length) return
    // Keep the earlier routes across district revisions, but yield to parcel surveys.
    c.save()
    c.clip(coverage, 'evenodd')
    c.lineJoin = c.lineCap = 'round'
    c.globalAlpha = Math.min(1, 0.084 / scale)
    for (const route of routes) {
      if (time < route.year) continue
      const owner = route.owner ? patches.find((p) => p.key === route.owner) : undefined
      if (route.owner && !owner) continue
      c.save()
      if (owner) c.clip(owner.path, 'evenodd')
      c.strokeStyle = '#a6754b'
      c.lineWidth = Math.max(6, 2.35 / scale)
      c.stroke(route.path)
      c.strokeStyle = '#fff4d9'
      c.lineWidth = Math.max(4, 1.42 / scale)
      c.stroke(route.path)
      if (scale >= (route.owner ? 0.022 : 0.035) && scale < (route.year === 1776 ? 0.18 : 0.25))
        for (const place of route.places) {
          if (this.probe.isPointInPath(owner?.path ?? coverage, place.x, place.y, 'evenodd'))
            this.labels.push(place)
        }
      c.restore()
    }
    c.restore()
  }
  get sources() {
    return [...this.visible].map((key) => index.sheets[key])
  }
}
