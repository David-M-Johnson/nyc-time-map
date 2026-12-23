import { type Refinement } from './footprints'
import { bytes, WideTiles } from './wide'
import { restoreRows } from './columns'
import { type View, type Engraver, clay, surveyClay, unrotate, clamp, surveyOpacity } from './map'

type Index = {
  surveyTones: number[][]
  bounds: Record<string, [number, number, number, number, number]>
  displayVersion?: string
  names?: Record<string, string>
  bands?: WideTiles['bands']
}
type Context = CanvasRenderingContext2D
export type Roof = {
  offset: number
  paint: number
  visibleUntil: number
  today: boolean
  left: number
  top: number
  right: number
  bottom: number
  x: number
  y: number
  start: number
  end: number
  year: number
  id: number
  ref: number
  kind: number
  ink: number
  reason: number
}
function bounds(engine: Engraver, v: View) {
  const k = 2 * engine.unit * v.z
  const w = (engine.width + 0.106 * engine.height) / k
  const h = (engine.height + 0.106 * engine.width) / k
  return { w, h }
}
function* visible(engine: Engraver, v: View, size: number, pad = 0) {
  const { w, h } = bounds(engine, v)
  for (let y = Math.floor((v.y - h - pad) / size); y <= (v.y + h + pad) / size; y++)
    for (let x = Math.floor((v.x - w - pad) / size); x <= (v.x + w + pad) / size; x++)
      yield { key: x + '_' + y, x: x * size, y: y * size }
}
// The evidence ledger remains unchanged. A sparse sidecar selects display
// intervals so a suppressed outline can still be inspected at its location.
function selection(data: DataView) {
  const masks = new Map<string, DataView>()
  for (let i = 0; i < data.byteLength;) {
    const key = data.getInt16(i, true) + '_' + data.getInt16(i + 2, true)
    const bytes = data.getUint32(i + 4, true) * 5
    masks.set(key, new DataView(data.buffer, i + 8, bytes))
    i += 8 + bytes
  }
  return masks
}
export function shown(r: Roof, time: number) {
  return time >= 2026 ? r.today : r.start <= time && r.visibleUntil > time
}

type Cell = {
  data: DataView
  x: number
  y: number
  left: number
  right: number
  top: number
  bottom: number
  rows: Roof[]
  from: number
  until: number
  paths: Path2D[]
  count: number
}
// A survey date controls when its ink arrives. It never starts a countdown
// to repaint the whole district in a different palette.
const paints: { fill: string; stroke: string; year?: number; historical: boolean }[] = []
function colors(fills: string[], stroke: string, historical: boolean, year?: number) {
  const first = paints.length
  for (const fill of fills) paints.push({ fill, stroke, historical, year })
  return first
}
const historical = colors(surveyClay, '#984327', true)
const municipal = colors(clay, '#662f22', false)
const perris = new Map(
  [1852, 1853, 1854, 1855].map((year) => [year, colors(surveyClay, '#984327', true, year)]),
)
const printedClay = ['#f99959', '#f58d53', '#ec7946']
const property = new Map(
  [1855, 1880, 1885, 1886, 1887, 1907].map((year) => [
    year,
    colors(printedClay, '#9a4b2d', false, year),
  ]),
)

function paintIndex(kind: number, year: number, id: number, tones: Map<number, number>) {
  if (kind === 1)
    return (perris.get(year) ?? historical) + (tones.get(id) ?? id % surveyClay.length)
  const print = kind === 4 ? property.get(year) : undefined
  if (print !== undefined) return print + (id % printedClay.length)
  return municipal + (id % clay.length)
}
function decode(
  buf: ArrayBuffer,
  x: number,
  y: number,
  tones: Map<number, number>,
  mask?: DataView,
) {
  const d = new DataView(buf),
    cells = new Map<number, Cell>()
  const u = (i: number) => d.getUint16(i, true)
  let m = 0,
    ordinal = 0
  for (let i = 0; i < buf.byteLength; ordinal++) {
    const n = u(i + 6)
    const firstX = x + d.getInt16(i + 20, true) / 10,
      firstY = y + d.getInt16(i + 22, true) / 10
    const cut = mask && m < mask.byteLength && mask.getUint16(m, true) === ordinal
    const year = u(i + 4),
      id = d.getUint32(i + 8, true),
      kind = d.getUint8(i + 16)
    const roof: Roof = {
      offset: i,
      paint: paintIndex(kind, year, id, tones),
      x: firstX,
      y: firstY,
      left: firstX,
      top: firstY,
      right: firstX,
      bottom: firstY,
      start: u(i) / 10,
      end: u(i + 2) / 10,
      year,
      id,
      ref: d.getUint32(i + 12, true),
      kind,
      ink: d.getUint8(i + 17),
      reason: u(i + 18),
      visibleUntil: cut ? mask!.getUint16(m + 2, true) / 10 : u(i + 2) / 10,
      today: cut ? !!mask!.getUint8(m + 4) : d.getUint8(i + 16) === 2,
    }
    if (cut) m += 5
    i += 24
    for (let j = 1; j < n; j++, i += 4) {
      const px = x + d.getInt16(i, true) / 10,
        py = y + d.getInt16(i + 2, true) / 10
      roof.left = Math.min(roof.left, px)
      roof.top = Math.min(roof.top, py)
      roof.right = Math.max(roof.right, px)
      roof.bottom = Math.max(roof.bottom, py)
    }
    const cellId = Math.floor((firstX - x) / 256) + 4 * Math.floor((firstY - y) / 256)
    let cell = cells.get(cellId)
    if (!cell) {
      cell = {
        data: d,
        x,
        y,
        left: firstX,
        top: firstY,
        right: firstX,
        bottom: firstY,
        rows: [],
        from: 0,
        until: 0,
        paths: [],
        count: 0,
      }
      cells.set(cellId, cell)
    }
    cell.left = Math.min(cell.left, roof.left)
    cell.top = Math.min(cell.top, roof.top)
    cell.right = Math.max(cell.right, roof.right)
    cell.bottom = Math.max(cell.bottom, roof.bottom)
    cell.rows.push(roof)
  }
  return [...cells.values()]
}
// Retain the packed coordinates once per tile. Trace only dated, visible
// outlines into the shared paint path. A hit test needs one isolated path.
function traceRoof(cell: Cell, roof: Roof, path = new Path2D()) {
  const { data, x, y } = cell
  const n = data.getUint16(roof.offset + 6, true)
  path.moveTo(roof.x, roof.y)
  for (let j = 1, i = roof.offset + 24; j < n; j++, i += 4)
    path.lineTo(x + data.getInt16(i, true) / 10, y + data.getInt16(i + 2, true) / 10)
  path.closePath()
  return path
}
function batch(cell: Cell, time: number) {
  if (time >= cell.from && time < cell.until) return
  cell.paths = []
  cell.count = 0
  let from = time >= 2026 ? 2026 : 0,
    until = time >= 2026 ? Infinity : 2026
  for (const r of cell.rows) {
    if (time < 2026) {
      if (r.start > time) {
        until = Math.min(until, r.start)
        continue
      }
      if (time >= r.visibleUntil) {
        from = Math.max(from, r.visibleUntil)
        continue
      }
      from = Math.max(from, r.start)
      until = Math.min(until, r.visibleUntil)
    } else if (!r.today) continue
    traceRoof(cell, r, (cell.paths[r.paint] ??= new Path2D()))
    cell.count++
  }
  cell.from = from
  cell.until = until
}
export class Geography {
  tiles = new Map<string, Cell[]>()
  pending = new Set<string>()
  failed = new Set<string>()
  wideIndex: Record<string, number> = {}
  wideTiles: WideTiles
  wideCount = 0
  wide = false
  extents: {
    key: string
    src: string
    x: number
    y: number
    left: number
    right: number
    top: number
    bottom: number
    first: number
  }[] = []
  lastScale = 0
  refineTimer = 0
  refining = false
  zoomUntil = 0
  cells: Cell[] = []
  count = 0
  time = 0
  private surveyTones = new Map<number, number>()
  constructor(
    public engine: Engraver,
    public refresh: () => void,
  ) {
    this.wideTiles = new WideTiles(refresh, this.pending, this.failed)
  }
  private displayVersion?: string
  private maskJob?: Promise<Map<string, DataView>>
  private loadMasks() {
    return (this.maskJob ??= bytes('/evidence/display.bin?v=' + (this.displayVersion ?? '9'))
      .then((data) => selection(new DataView(data)))
      .catch((err) => {
        this.maskJob = undefined
        throw err
      }))
  }
  prepare(v: View, time: number) {
    const { w, h } = bounds(this.engine, v)
    return this.wideTiles.preload(time, this.engine.unit * v.z * this.engine.ratio, w, h)
  }
  async init() {
    const compact = import.meta.env.PROD && typeof DecompressionStream !== 'undefined'
    const [r, index] = await Promise.all([
      fetch(compact ? '/evidence/detail/index.json' : '/evidence/index.json?v=8', {
        cache: 'no-cache',
      }),
      fetch('/evidence/wide/index.json', { cache: 'no-cache' }),
    ])
    if (!r.ok || !index.ok) throw Error('Missing evidence index')
    const indexData: Index = await r.json()
    this.displayVersion = indexData.displayVersion
    this.wideTiles.bands = indexData.bands
    indexData.surveyTones.forEach((ids, tone) => {
      for (const id of ids) this.surveyTones.set(id, tone)
    })
    this.extents = Object.entries(indexData.bounds).map(
      ([key, [first, left, top, right, bottom]]) => {
        const [x, y] = key.split('_').map(Number)
        const src = indexData.names
          ? '/evidence/detail/' + indexData.names[key]
          : '/evidence/' + key + '.bin?v=8'
        return { key, src, x: x * 1024, y: y * 1024, left, top, right, bottom, first }
      },
    )
    this.wideIndex = await index.json()
  }
  private requests = new Map<string, AbortController>()
  private batchTimer = 0
  cancelDetail(keep?: Set<string>) {
    for (const [src, controller] of this.requests) {
      if (keep?.has(src)) continue
      this.requests.delete(src)
      this.pending.delete(src)
      controller.abort()
    }
    for (const tile of this.extents)
      if (this.failed.has(tile.src) && !keep?.has(tile.src)) this.failed.delete(tile.src)
  }
  private get(tile: Geography['extents'][number], request: boolean) {
    const { src, key, x, y } = tile
    const hit = this.tiles.get(src)
    if (hit) {
      this.tiles.delete(src)
      this.tiles.set(src, hit)
      return hit
    }
    if (request && !this.pending.has(src) && !this.failed.has(src)) {
      this.pending.add(src)
      const controller = new AbortController()
      this.requests.set(src, controller)
      const { signal } = controller
      Promise.all([bytes(src, 'auto', signal), this.loadMasks()])
        .then(([data, masks]) => {
          if (signal.aborted) return
          const rows = src.startsWith('/evidence/detail/') ? restoreRows(data) : data
          this.tiles.set(src, decode(rows, x, y, this.surveyTones, masks.get(key)))
          if (this.tiles.size > 86) this.tiles.delete(this.tiles.keys().next().value!)
        })
        .catch(() => {
          if (!signal.aborted) this.failed.add(src)
        })
        .finally(() => {
          if (signal.aborted) return
          this.requests.delete(src)
          this.pending.delete(src)
          // Coalesce a burst of tile completions. Always draw the final
          // visible tile immediately, even if the next batch is scheduled.
          if (!this.requests.size) {
            clearTimeout(this.batchTimer)
            this.batchTimer = 0
            this.refresh()
          } else if (!this.batchTimer) {
            this.batchTimer = window.setTimeout(() => {
              this.batchTimer = 0
              this.refresh()
            }, 55)
          }
        })
    }
    return undefined
  }
  private lastView?: View
  private movingUntil = 0
  // A fixed-camera movie need only retrace a detailed neighborhood at a
  // change to its visible records. Keep actual survey fades continuous.
  canHold(time: number) {
    const year = Math.floor(time)
    if (this.wide || year !== Math.floor(this.time) || perris.has(year) || property.has(year))
      return false
    return this.cells.every((cell) => time >= cell.from && time < cell.until)
  }
  overlay(
    c: Context,
    v: View,
    time: number,
    clip: Path2D,
    allowed?: Path2D,
    shoreline?: Path2D,
    margin = 1,
  ) {
    if (this.lastView && this.lastView !== v && this.time === time)
      this.movingUntil = performance.now() + 85
    this.lastView = v
    this.cells = []
    this.count = 0
    this.time = time
    const { unit, width, height } = this.engine
    const scale = unit * v.z
    c.save()
    c.translate(width / 2, height / 2)
    c.scale(scale, scale)
    c.rotate(-0.10472)
    c.translate(-v.x, -v.y)
    c.clip(clip, 'evenodd')
    if (allowed) c.clip(allowed, 'evenodd')
    if (shoreline) c.clip(shoreline, 'evenodd')
    const viewport = bounds(this.engine, v)
    const w = viewport.w
    const h = viewport.h
    const detail = this.extents.filter(
      (tile) =>
        tile.first <= time * 10 &&
        tile.left <= v.x + w &&
        tile.right >= v.x - w &&
        tile.top <= v.y + h &&
        tile.bottom >= v.y - h,
    )
    // Extra paint outside the screen must not switch a detail view to
    // another tile pyramid, forcing a second download during a pan.
    const visibleDetail =
      margin === 1
        ? detail
        : detail.filter(
            (t) =>
              t.left <= v.x + w / margin &&
              t.right >= v.x - w / margin &&
              t.top <= v.y + h / margin &&
              t.bottom >= v.y - h / margin,
          )
    this.wide = scale < 0.165 || w * h > 10e6 * margin ** 2 || visibleDetail.length > 48
    if (this.requests.size || this.failed.size)
      this.cancelDetail(this.wide ? undefined : new Set(detail.map((t) => t.src)))
    const now = performance.now()
    if (this.lastScale && this.lastScale !== scale) this.zoomUntil = now + 95
    this.lastScale = scale
    this.refining = false
    clearTimeout(this.refineTimer)
    this.wideCount = 0
    if (this.wide) {
      const refinement: Refinement = {
        deadline: this.zoomUntil > now ? 0 : now + 7,
        deferred: false,
      }
      const keys = [...visible(this.engine, v, 4096, 450)]
        .map((t) => t.key)
        .filter((key) => this.wideIndex[key] <= time * 10)
      this.wideCount = this.wideTiles.draw(
        c,
        keys,
        v,
        time,
        scale * this.engine.ratio,
        w,
        h,
        refinement,
        now < this.movingUntil,
      )
      if (refinement.deferred) {
        this.refining = true
        this.refineTimer = window.setTimeout(
          this.refresh,
          Math.max(0, this.zoomUntil - performance.now(), this.movingUntil - performance.now()),
        )
      }
      c.restore()
      return
    }
    this.wideTiles.cancel()
    // Reuse cached geometry throughout the pan buffer. Give the network
    // only tiles that can be seen, with a short queue during a fast drag.
    for (const tile of detail) {
      const cells = this.get(
        tile,
        margin === 1 || (this.requests.size < 5 && visibleDetail.includes(tile)),
      )
      if (!cells) continue
      for (const cell of cells) {
        if (
          cell.left > v.x + w ||
          cell.right < v.x - w ||
          cell.top > v.y + h ||
          cell.bottom < v.y - h
        )
          continue
        batch(cell, time)
        this.cells.push(cell)
        this.count += cell.count
      }
    }
    c.lineJoin = 'round'
    c.lineWidth = clamp(0.55 / scale, 0.24, 1.25)
    const historicStrength = clamp(0.86 - (time - 1900) * 0.0026, 0.54, 0.9)
    for (let i = 0; i < paints.length; i++) {
      const paint = paints[i]
      if (paint.year && (time < paint.year || time >= 2026)) continue
      c.globalAlpha =
        (paint.historical ? historicStrength : 1) *
        (paint.year ? surveyOpacity(paint.year, time) : 1)
      c.strokeStyle = paint.stroke
      c.fillStyle = paint.fill
      for (const cell of this.cells) {
        const path = cell.paths[i]
        if (path) {
          c.fill(path)
          c.stroke(path)
        }
      }
    }
    c.restore()
  }
  inspect(c: Context, v: View, x: number, y: number) {
    const { unit, width, height } = this.engine
    const delta = unrotate(x - width / 2, y - height / 2)
    const px = v.x + delta.x / (unit * v.z),
      py = v.y + delta.y / (unit * v.z)
    c.save()
    c.resetTransform()
    const found: Roof[] = []
    for (const cell of this.cells) {
      if (cell.left > px || cell.right < px || cell.top > py || cell.bottom < py) continue
      for (const r of cell.rows) {
        if (
          r.start <= this.time &&
          r.left <= px &&
          px <= r.right &&
          r.top <= py &&
          py <= r.bottom &&
          c.isPointInPath(traceRoof(cell, r), px, py)
        )
          found.push(r)
      }
    }
    found.sort(
      (a, b) => Number(shown(b, this.time)) - Number(shown(a, this.time)) || b.start - a.start,
    )
    c.restore()
    return found
  }
}
export function describe(r: Roof, time: number) {
  const library = r.kind === 1
  const name = library ? 'NYPL · ' + r.year : 'NYC · ' + (r.ref ? 'BIN ' + r.ref : 'Record ' + r.id)
  const span = r.year < 2002 ? 5 : 1
  const date = library
    ? (r.year >= 1852 && r.year < 1854
        ? 'Matched by location to an atlas sheet published in ' + r.year
        : 'Mapped in ' + r.year) +
      (time >= r.year + 4 ? '. Carried forward from that survey.' : '.')
    : r.reason === 8
      ? 'The Landmarks Commission dates completion to ' +
        r.start +
        '.' +
        (r.year ? ' The city footprint lists ' + r.year + '.' : '')
      : r.reason === 9
        ? 'The city footprint has no date. A single building on the matching tax lot gives an estimated start of ' +
          r.start +
          '.'
        : r.reason === 10
          ? 'The city had recorded this footprint by ' +
            r.start +
            '. Its construction year is unknown.'
          : r.reason === 11
            ? 'The site history dates this phase to ' + r.start + '.'
            : !r.year
              ? 'Construction date unknown. This footprint is confirmed only in the current inventory.'
              : r.year >= 2018
                ? 'Construction year ' + r.year + '.'
                : 'Reported construction year ' +
                  r.year +
                  '. Estimated window ' +
                  (r.year - span) +
                  '–' +
                  (r.year + span) +
                  '. Shown from ' +
                  r.start +
                  '.'
  const end =
    r.reason === 4 || r.reason === 5
      ? 'This outline crossed the new ' +
        (r.reason === 4 ? 'Seventh Avenue South' : 'Sixth Avenue extension') +
        '. The street work was complete in ' +
        r.end +
        '. Part of the building may have survived.'
      : r.reason === 6 || r.reason === 7
        ? 'The present facade follows an avenue cut. This shape is shown only after the extension.'
        : r.kind === 3
          ? 'City demolition record, ' + r.end + '.'
          : r.reason === 1
            ? 'A matching outline takes over in ' + r.end + '.'
            : r.reason === 2
              ? 'Inferred replacement by a later building covering at least 80% of this footprint, around ' +
                Math.floor(r.end) +
                '.'
              : r.reason === 3
                ? 'Matched to a municipal demolition in ' + r.end + '.'
                : library
                  ? 'No verified end date. Survival remains uncertain.'
                  : 'Present in the 2026 inventory.'
  const selectionNote =
    !shown(r, time) && time < r.end
      ? ' This is an alternative outline for this location. The atlas favors a conflicting survey, street or current inventory here. This does not establish a demolition date.'
      : ''
  const survey = [1898, 1947, 1967].filter((_, i) => r.ink & (1 << i)).join(', ')
  const archive = library
    ? 'NYPL record ' + r.id + (r.ref ? ' · Map ' + r.ref : '')
    : 'OTI ' + (r.kind === 3 ? 'historical' : 'current') + ' record ' + r.id
  const link = r.reason > 0 && r.reason <= 3 ? '<p data-match="' + r.id + '"></p>' : ''
  return (
    '<h3>' +
    name +
    '</h3><p>' +
    date +
    ' ' +
    end +
    selectionNote +
    '</p><p>' +
    archive +
    '</p>' +
    link +
    (survey
      ? '<p>Nearby ink on USGS sheets from ' +
        survey +
        ' indicates mapped activity. It cannot identify this building.</p>'
      : '')
  )
}

// Only fetch the supporting record when a reader opens its history.
export async function showMatch(el: HTMLElement) {
  const id = Number(el.dataset.match)
  try {
    const response = await fetch('/evidence/match-' + (id % 64) + '.json?v=8')
    if (!response.ok) throw Error()
    const [kind, target, pct] = (await response.json())[id].map(Number)
    const owner = kind === 1 ? 'NYPL' : kind === 2 ? 'NYC current' : 'NYC historical'
    el.textContent =
      'Matched with ' +
      owner +
      ' record ' +
      target +
      ' · ' +
      pct +
      '% of the older outline covered.'
  } catch {
    el.textContent = 'The supporting record could not be loaded.'
  }
}
