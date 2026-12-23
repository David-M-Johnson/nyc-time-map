import barber from '../data/barber-scan.json'
import colton from '../data/colton.json'
import { modern, aerial, aerialWater, priorAerial, type Survey } from './modern'
import { co, si, unrotate, type Engraver, type View } from './map'
import { ancestor, drawTile, scanTiles, type Pyramid } from './scan-tiles'

type Rect = [number, number, number, number]
export type Sheet = {
  id: string
  title: string
  name: string
  url: string
  src: string
  kind: 'plan' | 'property' | 'regional' | 'survey' | 'district' | Survey
  year: number
  group?: number
  pixels: number
  rect: Rect
  preview?: [string, number, number, number, number]
}
type Catalog = { sources: Record<string, Sheet>; years: number[]; tiles: Record<number, string[]> }
type Cut = [string, Rect, [number, number, number], number[][]]
type Patch = { sheet: Sheet; path: Path2D; bounds: Rect; label: Cut[2]; rings: number[][] }
export type Edition = {
  city?: Patch
  middle?: Patch[]
  pyramid?: Pyramid
  joined?: boolean
  edge?: string
  mode?: Survey
  year: number
  patches: Patch[]
  tiles: Catalog['tiles']
}
type Context = CanvasRenderingContext2D

let index: Promise<Catalog> | undefined
type Display = Record<string, Pick<Sheet, 'src' | 'pixels' | 'preview'>>
let display: Promise<Display> | undefined
const prints = colton as Record<number, { item: string }>
const printYears = [1776, 1828, 1860, ...Object.keys(prints).map(Number)].sort((a,b) => a-b)
let boundary: Promise<number[][]> | undefined

// Barber's Atlas registration moves individual towns. Keep the engraving
// on one uniform scale at every zoom, including original sheet mode.
function historicalSheet(raw: Sheet, images?: Display): Sheet {
  if (raw.id === 'context-13077') {
    return { ...raw, src: '/continuous/city/barber-1776-nypl.jpg', pixels: barber.pixels, preview: undefined }
  }
  if (!images) return raw
  return { ...raw, ...(raw.group ? { src: '/continuous/' + raw.group + '-scan.webp' } : images[raw.id]) }
}

function drawSheet(c: Context, sheet: Sheet, image: HTMLImageElement) {
  if (sheet.id !== 'context-13077') {
    c.drawImage(image, ...sheet.rect)
    return
  }
  // Draw the unchanged NYPL JPEG under the existing borough and sheet clips.
  const [a, b, d, e, x, y] = barber.matrix
  c.save()
  c.transform(a, b, d, e, x, y)
  c.drawImage(image, 0, 0)
  c.restore()
}

function cityPrint(year: number, catalog: Catalog, images: Display | undefined, rings: number[][]): Patch {
  let sheet: Sheet
  if (prints[year]) {
    sheet = {
      id: 'colton-' + year, name: 'Colton', year, kind: 'regional',
      title: 'Map of the country thirty-three miles around the city of New York · NYPL',
      url: 'https://digitalcollections.nypl.org/items/' + prints[year].item,
      src: '/continuous/city/colton-' + year + '.webp',
      rect: [-13720, -15260, 32340, 33460], pixels: 1617 * 1673,
    }
  } else {
    const id = year === 1776 ? 'context-13077' : year === 1828 ? 'eddy-1828' : 'environs'
    sheet = historicalSheet(catalog.sources[id], images)
  }
  const path = new Path2D()
  for (const ring of rings) {
    path.moveTo(ring[0], ring[1])
    for (let i = 2; i < ring.length; i += 2) path.lineTo(ring[i], ring[i+1])
    path.closePath()
  }
  const [x, y, w, h] = sheet.rect
  return { sheet, path, rings, bounds: [x, y, x + w, y + h], label: [700, 770, 0] }
}

const editions = new Map<string, Promise<Edition>>()
async function read<T>(path: string, directory = '/mosaic/'): Promise<T> {
  const response = await fetch(directory + path + '.json')
  if (!response.ok) throw Error('Map boundaries unavailable')
  return response.json()
}

// Keep the scan metadata, cutlines and imagery completely off the atlas startup path.
export type Collection = 'local' | 'regional' | 'district'

export async function loadEdition(time: number, mode: Survey = 'aerial', joined = true, collection: Collection = 'local') {
  if (time >= 2000) return modern(time, mode)
  const catalog = await (index ??= read<Catalog>('index').catch((error) => {
    index = undefined
    throw error
  }))
  const year = catalog.years.filter((n) => n <= time).at(-1)!
  // The overview can change between two local survey dates (e.g. 1857).
  const district = joined && collection === 'district' && ((year >= 1852 && year < 1898) || year === 1907)
  const rawBarber = !joined && collection === 'regional' && time >= 1776 && time < 1828
  const print = rawBarber ? 1776 : joined && (collection === 'regional' || district) && time < 1898 ? printYears.filter(y => y <= time).at(-1) : undefined
  const key = year + '/' + joined + '/' + print + '/' + district
  if (!editions.has(key)) {
    const variants = joined
      ? (display ??= fetch('/continuous/index.json')
          .then(async (r) => {
            if (!r.ok) throw Error('Display sheets unavailable')
            return r.json() as Promise<Display>
          })
          .catch((err) => {
            display = undefined
            throw err
          }))
      : undefined
    const edge =
      joined && year >= 1811 && year < 1829 ? '/continuous/edge-context-14721.webp' : undefined
    const job = Promise.all([
      edge ? read<Cut[]>('cuts-' + year, '/continuous/') : read<Cut[]>(String(year)),
      variants,
      print ? (boundary ??= read<number[][]>('boundary', '/continuous/city/').catch(() => {
        boundary = undefined
        return []
      })) : undefined,
      district && year < 1898
        ? read<Cut[]>(String(year), '/continuous/district/').catch(() => undefined)
        : district && year === 1907 ? read<Cut[]>('1898').catch(() => undefined) : undefined,
      joined && !district && !print && year >= 1829 && year < 1898
        ? read<Pyramid>(String(year), '/continuous/tiles/').catch(() => undefined)
        : undefined,
    ])
      .then(([cuts, images, rings, districts, pyramid]) => {
        const city = print && rings?.length ? cityPrint(print, catalog, images, rings) : undefined
        const makePatch = ([id, bounds, label, rings]: Cut): Patch => {
          const path = new Path2D()
          for (const ring of rings) {
            path.moveTo(ring[0], ring[1])
            for (let i = 2; i < ring.length; i += 2) path.lineTo(ring[i], ring[i + 1])
            path.closePath()
          }
          const sheet = historicalSheet(catalog.sources[id], images)
          return { sheet, bounds, label, rings, path }
        }
        // Source ownership is fixed for the lifetime of this edition.
        // Only the date and explicit user choices can select a different set.
        const patches = cuts.map(makePatch)
        const middle = districts?.map(cut => {
          const patch = makePatch(cut)
          if (city && patch.sheet.kind === 'regional') patch.sheet = city.sheet
          return patch
        })
        return { joined, edge, year, patches, tiles: catalog.tiles, pyramid, city, middle }
      })
      .catch((error) => {
        editions.delete(key)
        throw error
      })
    editions.set(key, job)
    if (editions.size > 5) editions.delete(editions.keys().next().value!)
  }
  return editions.get(key)!
}

const probe = document.createElement('canvas').getContext('2d')!
type Boundary = Pick<Patch, 'bounds' | 'rings' | 'path'>
function contains(p: Boundary, x: number, y: number) {
  const [l, t, r, b] = p.bounds
  return x >= l && x <= r && y >= t && y <= b && probe.isPointInPath(p.path, x, y, 'evenodd')
}

// A bounding box alone would fetch large sheets even inside a hole occupied by
// a smaller plate. Check the actual edges against the rotated screen rectangle.
export function intersects(p: Boundary, v: View, w: number, h: number) {
  const [l, t, r, b] = p.bounds
  const dx = w * co - h * si,
    dy = h * co - w * si
  if (r < v.x - dx || l > v.x + dx || b < v.y - dy || t > v.y + dy) return false
  if (contains(p, v.x, v.y)) return true
  for (const ring of p.rings) {
    let x = ring.at(-2)! - v.x,
      y = ring.at(-1)! - v.y
    let a = co * x - si * y,
      b = si * x + co * y
    for (let i = 0; i < ring.length; i += 2) {
      x = ring[i] - v.x
      y = ring[i + 1] - v.y
      const u = co * x - si * y,
        z = si * x + co * y
      // Separating axes for a segment and an axis-aligned box.
      if (
        Math.min(a, u) <= w &&
        Math.max(a, u) >= -w &&
        Math.min(b, z) <= h &&
        Math.max(b, z) >= -h &&
        Math.abs(a * z - b * u) <= Math.abs(z - b) * w + Math.abs(u - a) * h
      )
        return true
      a = u
      b = z
    }
  }
  return false
}

export class Mosaic {
  visible: Patch[] = []
  center?: Patch
  private range = ''
  revision = 0
  private cache = new Map<string, HTMLImageElement>()
  private pending = new Map<string, Promise<void>>()
  private staging = new Set<string>()
  private missing = new Set<string>()
  private requested = new Set<string>()
  private pixels = 0
  private focused?: { patch: Patch; x: number; y: number }
  private idle = true
  private blend?: CanvasRenderingContext2D
  private painted?: { edition: Edition; transform: DOMMatrix }
  private retained?: { edition: Edition; inverse: DOMMatrix; frame: HTMLCanvasElement }

  // Called before Engraver clears the canvas. Keep one complete frame, never
  // a resampled fallback. The transform includes rotation, DPR and overscan.
  beforeRender(edition: Edition) {
    const previous = this.painted
    this.painted = undefined
    if (this.retained?.edition !== edition) this.retained = undefined
    if (previous?.edition !== edition || !this.ready || edition.mode === 'satellite' ||
        (edition.city && !edition.middle)) return
    const source = this.engine.canvas
    const frame = this.retained?.frame ?? document.createElement('canvas')
    if (frame.width !== source.width) frame.width = source.width
    if (frame.height !== source.height) frame.height = source.height
    const copy = frame.getContext('2d', { alpha: false })!
    copy.drawImage(source, 0, 0)
    this.retained = { edition, inverse: previous.transform.inverse(), frame }
  }

  // The caller clips to the missing tile or sheet in map coordinates.
  private restoreInk(c: Context) {
    if (!this.retained) return
    const { frame, inverse: m } = this.retained
    c.save()
    c.transform(m.a, m.b, m.c, m.d, m.e, m.f)
    c.drawImage(frame, 0, 0)
    c.restore()
  }

  resetFrame() {
    this.painted = this.retained = undefined
  }

  constructor(
    private engine: Engraver,
    private refresh: () => void,
  ) {}

  get failed() {
    return [...this.requested].some((src) => this.missing.has(src))
  }
  get ready() {
    return this.idle && !this.failed
  }
  get selected() {
    return this.focused?.patch ?? this.center
  }
  get summary() {
    return this.focused ? '' : this.range
  }
  leave() {
    this.resetFrame()
    this.requested.clear()
    this.staging.clear()
    this.trim()
    this.range = ''
    this.focused = undefined
    this.blend = undefined
    this.visible = []
    this.center = undefined
  }
  retry() {
    this.missing.clear()
    this.revision++
    this.refresh()
  }

  focus(v: View, x?: number, y?: number) {
    const old = this.focused
    this.focused = undefined
    if (this.visible[0]?.sheet.kind === 'aerial' || this.visible[0]?.sheet.kind === 'satellite')
      return
    if (x !== undefined && y !== undefined) {
      const p = unrotate(x - this.engine.width / 2, y - this.engine.height / 2)
      const k = this.engine.unit * v.z
      const patch = this.visible.find((f) => contains(f, v.x + p.x / k, v.y + p.y / k))
      if (patch) this.focused = { patch, x, y }
    }
    if (old || this.focused) this.refresh()
  }

  private selectedEdition(edition: Edition): Edition {
    if (edition.city && this.missing.has(edition.city.sheet.src)) return edition
    if (edition.middle) return { ...edition, patches: edition.middle }
    if (edition.city) return { ...edition, patches: [edition.city], edge: undefined }
    return edition
  }

  private inView(v: View, edition: Edition) {
    const { width, height, unit } = this.engine
    const scale = 2 * unit * v.z
    return edition.patches.filter((p) => intersects(p, v, width / scale, height / scale))
  }

  // Choose one resolution per sprite page. A single large plate on a
  // shared page must not cause separate requests for its smaller neighbors.
  private previews(patches: Patch[], v: View) {
    const scale = this.engine.unit * v.z * this.engine.ratio
    const levels = new Map<string, number>()
    for (const {
      sheet: { preview, rect },
    } of patches) {
      if (!preview || !preview[0].startsWith('/continuous/sheets-')) continue
      const [src, , , w, h] = preview
      const demand = scale * Math.max(rect[2] / w, rect[3] / h)
      const level = demand <= 0.25 ? 4 : demand <= 0.5 ? 2 : 1
      levels.set(src, Math.min(level, levels.get(src) ?? 4))
    }
    return (sheet: Sheet): Sheet['preview'] => {
      if (!sheet.preview) return
      const [src, x, y, w, h] = sheet.preview
      const d = levels.get(src)
      if (!d || d === 1 || this.cache.has(src)) return sheet.preview
      const half = src.replace('.webp', '-half.webp')
      if (this.cache.has(half)) return [half, x / 2, y / 2, w / 2, h / 2]
      const url = d === 4 ? src.replace('.webp', '-quarter.webp') : half
      if (this.missing.has(url)) return sheet.preview
      return [url, x / d, y / d, w / d, h / d]
    }
  }

  // Keep the painted edition and its date together until every incoming
  // patch has at least a decoded preview. Higher resolution tiles can follow.
  async prepare(v: View, edition: Edition, current: () => boolean) {
    edition = this.selectedEdition(edition)
    const visible = this.inView(v, edition)
    const preview = this.previews(visible, v)
    const p = edition.pyramid
    const tiles = p && scanTiles(this.engine, v, p)
    const needed =
      tiles?.length && p
        ? new Set(
            tiles.map((t) => {
              if (t.step === 16 || tiles.length <= 6 || this.cache.has(t.src)) return t.src
              return ancestor(p, t, 16, v)?.src ?? t.src
            }),
          )
        : new Set(visible.map(({ sheet }) =>
            edition.city?.sheet === sheet ? sheet.src : preview(sheet)?.[0] ?? sheet.src,
          ))
    if (edition.mode === 'aerial' && edition.year === 2002 && needed.size) needed.add(priorAerial)
    if (edition.edge && this.nearEdge(v)) needed.add(edition.edge)
    this.staging = needed
    for (const src of needed) {
      while (current() && this.pending.size >= 6) await Promise.race(this.pending.values())
      if (!current()) return
      if (!this.cache.has(src) && !this.missing.has(src)) this.decode(src)
    }
    await Promise.all([...needed].map((src) => this.pending.get(src)))
  }

  private trim() {
    if (this.pixels <= 60_000_000) return
    for (const [key, prev] of this.cache) {
      if (this.requested.has(key) || this.staging.has(key)) continue
      this.pixels -= prev.naturalWidth * prev.naturalHeight
      this.cache.delete(key)
      if (this.pixels <= 60_000_000) break
    }
  }

  private decode(src: string) {
    if (this.pending.has(src)) return
    const img = new Image()
    img.decoding = 'async'
    if (src.startsWith('https:')) img.crossOrigin = 'anonymous'
    img.src = src
    const job = img
      .decode()
      .then(() => {
        if (!this.requested.has(src) && !this.staging.has(src)) return
        this.cache.set(src, img)
        this.pixels += img.naturalWidth * img.naturalHeight
        this.trim()
      })
      .catch(() => {
        if (this.requested.has(src) || this.staging.has(src)) this.missing.add(src)
      })
      .finally(() => {
        this.pending.delete(src)
        if (!this.idle) {
          this.revision++
          this.refresh()
        }
      })
    this.pending.set(src, job)
  }

  private image(src: string) {
    this.requested.add(src)
    const hit = this.cache.get(src)
    if (hit) {
      this.cache.delete(src)
      this.cache.set(src, hit)
      return hit
    }
    this.idle = false
    if (!this.missing.has(src) && this.pending.size < 6) this.decode(src)
  }

  private drawOverview(c: Context, p: Pyramid, v: View) {
    const tiles = scanTiles(this.engine, v, p)
    // Fall through to the registered sheets if a derivative is unavailable.
    if (!tiles?.length || tiles.some((t) => this.missing.has(t.src))) return false
    for (const t of tiles) {
      const img = this.image(t.src)
      if (img) {
        drawTile(c, p, t, t, img)
        continue
      }
      if (this.retained) {
        c.save()
        c.beginPath()
        c.rect(t.x, t.y, p.size * t.step, p.size * t.step)
        c.clip()
        this.restoreInk(c)
        c.restore()
      }
      for (let d = t.step * 2; d <= 16; d *= 2) {
        const parent = ancestor(p, t, d, v)
        if (!parent || !this.cache.has(parent.src)) continue
        drawTile(c, p, t, parent, this.image(parent.src)!)
        break
      }
    }
    this.trim()
    return true
  }

  private nearEdge(v: View) {
    const { width, height, unit } = this.engine
    const radius = Math.hypot(width, height) / (2 * unit * v.z)
    return v.x + radius > 300 && v.x - radius < 3756 && v.y + radius > -3400 && v.y - radius < -2270
  }

  private scratch(destination: Context) {
    const c = (this.blend ??= document.createElement('canvas').getContext('2d')!)
    if (
      c.canvas.width !== destination.canvas.width ||
      c.canvas.height !== destination.canvas.height
    ) {
      c.canvas.width = destination.canvas.width
      c.canvas.height = destination.canvas.height
    }
    c.resetTransform()
    c.clearRect(0, 0, c.canvas.width, c.canvas.height)
    c.globalCompositeOperation = 'source-over'
    c.setTransform(destination.getTransform())
    return c
  }

  // Composite in map coordinates. Magnification must never tint a scan
  // or change the geographic width of a blend.
  private finishJoined(c: Context, land: Path2D, clip: Path2D) {
    const water = new Path2D(land)
    water.rect(-60000, -60000, 120000, 120000)
    for (const { sheet, path } of this.visible) {
      if (sheet.id !== 'environs' && sheet.id !== 'eddy-1828') continue
      c.save()
      c.clip(path, 'evenodd')
      // Where detailed plans already establish the shore, the coarse
      // harbor contours look like a second Battery. Fade out over water only.
      c.clip(water, 'evenodd')
      const harbor = c.createRadialGradient(700, 770, 1100, 700, 770, 2600)
      harbor.addColorStop(0, '#f4e9d4')
      harbor.addColorStop(1, 'rgba(244,233,212,0)')
      c.fillStyle = harbor
      c.fillRect(-1900, -1830, 5200, 5200)
      c.restore()
    }
    // Soften the arbitrary municipal boundary in open water, preserving
    // land and local detail.
    c.save()
    c.clip(water, 'evenodd')
    c.strokeStyle = '#e1dfcf'
    c.lineJoin = 'round'
    for (let i = 12; i > 0; i--) {
      c.lineWidth = 2400 * i / 12
      c.globalAlpha = 1 / i
      c.stroke(clip)
    }
    c.restore()
  }

  paint(
    c: Context,
    v: View,
    edition: Edition,
    land: Path2D,
    clip: Path2D,
    crossings: { name: string; year: number; path: Path2D; length: number }[],
  ) {
    const { width, height, unit, ratio } = this.engine
    const s = unit * v.z
    const w = width / (2 * s),
      h = height / (2 * s)
    this.painted = { edition, transform: c.getTransform() }
    this.requested.clear()
    this.idle = true
    edition = this.selectedEdition(edition)
    this.visible = this.inView(v, edition)
    if (this.focused && !this.visible.includes(this.focused.patch)) this.focused = undefined
    this.center = this.visible.find((p) => contains(p, v.x, v.y))
    // A location in the river can be covered by a much older district plan.
    // Report the extent of the visible collection until a sheet is indicated.
    this.range = ''
    if (edition.mode && edition.mode !== 'topo') this.focused = undefined
    if (this.visible.length > 1 && (Math.max(w, h) > 2000 || !this.center)) {
      const dates = this.visible.map((p) => p.sheet.year)
      const first = Math.min(...dates),
        last = Math.max(...dates)
      this.range = dates.length + ' sheets · ' + first + (last === first ? '' : '–' + last)
    }
    if (edition.city && edition.patches[0] === edition.city) {
      const { sheet } = edition.city
      const img = this.image(sheet.src)
      if (img) {
        // map.render has already applied the municipal clip. Never draw a
        // rectangular frame, reconstructed geography, or a second sheet here.
        c.imageSmoothingQuality = 'high'
        drawSheet(c, sheet, img)
      }
      this.trim()
      return
    }
    if (edition.mode === 'aerial') {
      // Use the same shoreline mask for the local overview and all live zoom
      // levels. Union bridge decks with land before applying the photographs.
      const layer = this.scratch(c)
      layer.fillStyle = layer.strokeStyle = aerialWater
      layer.fill(land, 'evenodd')
      layer.lineWidth = 27
      layer.lineJoin = 'round'
      for (const row of crossings)
        if (row.length && row.year <= edition.year && !row.name.includes('Tunnel'))
          layer.stroke(row.path)
      layer.globalCompositeOperation = 'source-atop'
      for (const { sheet } of this.visible)
        aerial(layer, this.engine, v, sheet, (url) => this.image(url), () => this.restoreInk(layer))
      c.save()
      c.resetTransform()
      c.drawImage(layer.canvas, 0, 0)
      c.restore()
      this.trim()
      return
    }
    if (edition.joined || edition.mode) {
      // Neutral ink locates gaps without introducing modern streets or buildings.
      c.fillStyle = '#c0dadd'
      c.fillRect(-60000, -60000, 120000, 120000)
      c.fillStyle = '#f6eed8'
      c.fill(land, 'evenodd')
      c.strokeStyle = '#837c68'
      c.lineWidth = 0.85 / s
      c.stroke(land)
      if (edition.edge) {
        // The 1811 engraving ends before Ratzer reaches the Hudson. Leave
        // unprinted paper between the two surveyed edges here.
        const paper = c.createRadialGradient(880, -2790, 520, 880, -2790, 960)
        paper.addColorStop(0, '#f3e7d3')
        paper.addColorStop(1, 'rgba(243,231,211,0)')
        c.fillStyle = paper
        c.fillRect(-80, -3750, 1920, 1920)
      }
    }
    if (edition.mode === 'satellite') {
      for (const { sheet } of this.visible) {
        const img = this.image(sheet.src)
        if (img) drawSheet(c, sheet, img)
      }
      this.trim()
      return
    }
    if (edition.pyramid && this.drawOverview(c, edition.pyramid, v)) {
      this.finishJoined(c, land, clip)
      return
    }
    const distance = (p: Patch) => Math.hypot(p.label[0] - v.x, p.label[1] - v.y)
    const sorted = [...this.visible].sort(
      (a, b) => Number(b === this.center) - Number(a === this.center) || distance(a) - distance(b),
    )
    // Accumulate complementary antialias coverage into transparent pixels.
    // Source-over would let the background through between two half pixels.
    // Only the subpixel footprint at the cut is mixed, never two blocks of ink.
    const destination = c
    if (edition.joined) {
      c = this.scratch(destination)
      c.imageSmoothingQuality = 'high'
      c.globalCompositeOperation = 'lighter'
    } else this.blend = undefined
    let budget = 30_000_000
    const thumbnail = this.previews(this.visible, v)
    for (const patch of sorted) {
      const { sheet, path } = patch
      if (sheet === edition.city?.sheet && edition.patches === edition.middle) {
        // One continuous engraving below the district sheets. Keep the
        // coarser lettering quiet without showing it through local ink.
        const base = this.image(sheet.src)
        if (base) {
          destination.save()
          destination.fillStyle = '#f4e9d4'
          destination.fillRect(...sheet.rect)
          destination.globalAlpha = 0.56
          destination.drawImage(base, ...sheet.rect)
          destination.restore()
        }
        continue
      }
      const { rect, group } = sheet
      const preview = thumbnail(sheet)
      c.save()
      c.clip(path, 'evenodd')
      if (group) {
        const overview = this.image(sheet.src)
        if (overview) c.drawImage(overview, ...rect)
        else this.restoreInk(c)
        // Detail tiles replace their own overview.
        c.globalCompositeOperation = 'source-over'
        const dx = w * co - h * si,
          dy = h * co - w * si
        if (s * ratio > 0.105 && (1 + dx / 1024) * (1 + dy / 1024) < 28) {
          for (const key of edition.tiles[group]) {
            const [i, j] = key.split('_').map(Number)
            const x = i * 2048,
              y = j * 2048
            const [l, t, r, b] = patch.bounds
            if (
              x + 2048 <= Math.max(l, v.x - dx) ||
              x >= Math.min(r, v.x + dx) ||
              y + 2048 <= Math.max(t, v.y - dy) ||
              y >= Math.min(b, v.y + dy)
            )
              continue
            const tile = this.image(
              (edition.joined ? '/continuous/' : '/region/') + group + '-scan/' + key + '.webp',
            )
            if (tile) c.drawImage(tile, x, y, 2048.6, 2048.6)
          }
        }
      } else {
        const detail =
          !preview ||
          (Math.max(rect[2], rect[3]) * s * ratio > Math.max(preview[3], preview[4]) * 1.1 &&
            sheet.pixels <= budget)
        if (detail) budget -= sheet.pixels
        const full = detail ? this.image(sheet.src) : undefined
        if (full) drawSheet(c, sheet, full)
        else if (preview) {
          const [src, x, y, w, h] = preview
          const small = this.image(src)
          if (small) c.drawImage(small, x, y, w, h, ...rect)
          else if (this.cache.has(sheet.src)) drawSheet(c, sheet, this.image(sheet.src)!)
          else if (sheet.preview?.[0].startsWith('/continuous/sheets-')) {
            // Retain the last decoded level while zooming into the same scan.
            const [page, u, v, a, b] = sheet.preview
            let restored = false
            for (const divisor of [2, 4]) {
              const url = page.replace('.webp', divisor === 2 ? '-half.webp' : '-quarter.webp')
              if (!this.cache.has(url)) continue
              c.drawImage(
                this.image(url)!,
                u / divisor,
                v / divisor,
                a / divisor,
                b / divisor,
                ...rect,
              )
              restored = true
              break
            }
            if (!restored) this.restoreInk(c)
          } else this.restoreInk(c)
        } else this.restoreInk(c)
      }
      c.restore()
    }
    const district = edition.patches === edition.middle
    const regional = edition.joined && this.visible.find(p =>
      district ? p.sheet === edition.city?.sheet : p.sheet.id === 'context-13077')
    if (regional && edition.patches.length > 1) {
      // Only feather the shared perimeter. Keep internal street and plate
      // boundaries intact, including when the 1811 edge overlay is present.
      c.save()
      c.globalCompositeOperation = 'destination-out'
      c.strokeStyle = '#000'
      c.lineJoin = 'round'
      for (let i = 8; i > 0; i--) {
        c.lineWidth = 420 * i / 8
        c.globalAlpha = 1 / (district ? i : i + 1)
        c.stroke(regional.path)
      }
      c.restore()
    }
    if (edition.edge && this.nearEdge(v)) {
      const edge = this.image(edition.edge)
      if (edge) {
        c.globalCompositeOperation = 'source-atop'
        c.drawImage(edge, 300, -3400, 3456, 1130)
      }
    }
    this.trim()
    if (edition.joined) {
      destination.save()
      destination.resetTransform()
      destination.drawImage(c.canvas, 0, 0)
      destination.restore()
      this.finishJoined(destination, land, clip)
      return
    }
  }
}
