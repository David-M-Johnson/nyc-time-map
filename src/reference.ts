import { DistrictInk, districtYears } from './district'
import {
  surveyOpacity,
  water,
  land,
  park as parkFill,
  clamp,
  type Engraver,
  type Label,
  unrotate,
  type View,
  rotation,
} from './map'

type Context = CanvasRenderingContext2D
type Lines = number[][]
type Crossing = {
  name: string
  year: number
  source: string
  line: number[]
  length: number
  label: [number, number, number]
}
type Conflict = [
  kind: number,
  id: number,
  name: string,
  year: number,
  from: number,
  to: number,
  present: boolean,
  length: number,
  x: number,
  y: number,
  left: number,
  top: number,
  right: number,
  bottom: number,
]
function inPeriod(row: Conflict, year: number) {
  return year >= 2026 ? row[6] : row[4] <= year * 10 && year * 10 < row[5]
}
type Street = [number, string, number[], number, number]
type Planning = {
  outer: Lines
  natural: { wet: Lines; creek: Lines; pond: Lines; path: Lines }
  regions: Record<string, Lines>
  surrounding: Lines
  water: Record<number, Lines>
  waterfront: { coast: number[]; piers: Lines; parks: Lines }
  parks: [number, Lines][]
  names: [number, string, number, number, number][]
  plan: [number, Lines][]
  cuts: [number, string, number[]][]
  source: string
}
type DatedPath = { year: number; path: Path2D }
type Index = {
  clip: Lines
  land: Lines
  major: Street[]
  size: number
  keys: string[]
}
type RoadLabel = { text: string; x: number; y: number; angle: number; importance: number }
type Roads = {
  paths: { level: number; from: number; to: number; path: Path2D }[]
  streets: Street[]
}
type Start = {
  index: Index
  crossings: Crossing[]
  planning: Planning
  review: { flags: Conflict[] }
  years: number[]
}
type Later = { major: Street[]; parks: Planning['parks'] }

async function start(): Promise<Start> {
  if (import.meta.env.PROD) return load<Start>('start', 'high')
  const [index, crossings, planning, review] = await Promise.all([
    load<Index>('index'),
    load<Crossing[]>('crossings'),
    load<Planning>('planning'),
    load<{ flags: Conflict[] }>('street-review'),
  ])
  return { index, crossings, planning, review, years: planning.parks.map(([year]) => year) }
}

function trace(lines: Lines, close = true) {
  const path = new Path2D()
  for (const line of lines) {
    path.moveTo(line[0], line[1])
    for (let i = 2; i < line.length; i += 2) path.lineTo(line[i], line[i + 1])
    if (close) path.closePath()
  }
  return path
}
function prepare(streets: Street[]): Roads {
  const intervals = new Map<string, Street[]>()
  for (const row of streets) {
    const key = [row[0], row[3], row[4]].join('/')
    if (!intervals.has(key)) intervals.set(key, [])
    intervals.get(key)!.push(row)
  }
  return {
    streets,
    paths: Array.from(intervals.values(), (rows) => ({
      level: rows[0][0],
      from: rows[0][3],
      to: rows[0][4],
      path: trace(
        rows.map((row) => row[2]),
        false,
      ),
    })),
  }
}
async function load<T>(key: string, priority: RequestPriority = 'auto'): Promise<T> {
  const response = await fetch('/reference/' + key + '.json?v=8', { priority })
  if (!response.ok) throw Error('Street map unavailable')
  return response.json()
}

export function streetTransition(year: number) {
  return (
    [
      1857, 1880, 1885, 1886, 1887, 1907, 1947, 1967, 2000, 2010, 2011, 2012, 2013, 2014, 2015,
      2020, 2023,
    ].includes(Math.floor(year)) && year % 1 < 0.85
  )
}
export class Reference {
  crossings: (Crossing & { path: Path2D })[] = []
  clip!: Path2D
  natural!: { wet: Path2D; creek: Path2D; pond: Path2D; path: Path2D }
  regions: [number, Path2D][] = []
  reviewed = new Map<string, Conflict[]>()
  roadConflicts(kind: number, id: number, year: number) {
    const names = new Set<string>()
    for (const [name, rows] of this.reviewed)
      if (rows.some((r) => r[0] === kind && r[1] === id && inPeriod(r, year))) names.add(name)
    return Array.from(names)
  }
  local = document.createElement('canvas').getContext('2d')!
  areaAt(v: View) {
    if (v.z < 0.057) return 1
    for (const [i, path] of this.regions) {
      if (this.local.isPointInPath(path, v.x, v.y, 'evenodd'))
        return i === 2 && v.y > -1460 && v.z > 0.15 ? 0 : i
    }
    return 1
  }
  land!: Path2D
  parks: DatedPath[] = []
  proposals: DatedPath[] = []
  shore = new Map<number, Path2D>()
  parkNames: Planning['names'] = []
  changes: number[] = []
  era(year: number) {
    return this.changes.find((y) => year >= y) ?? 1660
  }
  waterfront!: { coast: Path2D; piers: Path2D; parks: Path2D }
  major!: Roads
  size = 0
  keys = new Set<string>()
  roads = new Map<string, Roads>()
  pending = new Set<string>()
  failed = new Set<string>()
  district: DistrictInk
  revision = 0
  labels: RoadLabel[] = []
  constructor(
    public engine: Engraver,
    public canvas: HTMLCanvasElement,
    public refresh: () => void,
  ) {
    this.district = new DistrictInk(engine, this.pending, this.failed, () => {
      this.revision++
      this.refresh()
    })
  }
  private later?: Promise<void>
  prepare(year: number) {
    if (year < 1855 || !import.meta.env.PROD) return
    return (this.later ??= load<Later>('later')
      .then(({ major, parks }) => {
        this.major = prepare(major)
        for (const [year, lines] of parks) this.parks.push({ year, path: trace(lines) })
        this.revision++
      })
      .catch((err) => {
        this.later = undefined
        throw err
      }))
  }
  async init() {
    const { index, crossings, planning, review, years } = await start()
    for (const row of review.flags) {
      const group = this.reviewed.get(row[2]) ?? []
      group.push(row)
      this.reviewed.set(row[2], group)
    }
    this.crossings = crossings.map((row) => ({ ...row, path: trace([row.line], false) }))
    this.clip = trace(index.clip)
    const fields = planning.natural
    this.natural = {
      wet: trace(fields.wet),
      creek: trace(fields.creek, false),
      pond: trace(fields.pond),
      path: trace(fields.path, false),
    }
    this.regions = Object.entries(planning.regions).map(([code, rings]) => [
      [1, 2, 5, 3, 4, 6][+code],
      trace(rings),
    ])
    this.land = trace(index.land)
    // A modern deep link can finish loading the later surveys first.
    this.parks.unshift(...planning.parks.map(([year, lines]) => ({ year, path: trace(lines) })))
    this.proposals = planning.plan
      .map(([year, lines]) => ({ year, path: trace(lines, false) }))
      .reverse()
    this.waterfront = {
      coast: trace([planning.waterfront.coast], false),
      piers: trace(planning.waterfront.piers),
      parks: trace(planning.waterfront.parks),
    }
    this.parkNames = planning.names
    for (const [year, lines] of Object.entries(planning.water))
      this.shore.set(
        Number(year),
        trace([...(Number(year) < 1826 ? planning.outer : planning.surrounding), ...lines]),
      )
    this.changes = [
      ...new Set([
        1660,
        1695,
        1755,
        1767,
        1797,
        1817,
        1880,
        1885,
        1887,
        1907,
        1803,
        1811,
        1826,
        1832,
        1836,
        1838,
        1844,
        1850,
        1851,
        1852,
        1853,
        1854,
        1855,
        1857,
        1859,
        1860,
        1862,
        1863,
        1865,
        1868,
        1886,
        1888,
        1889,
        1891,
        1893,
        1894,
        1897,
        1898,
        1903,
        1909,
        1912,
        1915,
        1917,
        1921,
        1930,
        1947,
        1964,
        1967,
        2000,
        2010,
        2011,
        2012,
        2013,
        2014,
        2015,
        2020,
        2023,
        2025,
        2026,
        ...districtYears,
        ...years,
      ]),
    ].sort((a, b) => b - a)
    for (const [year, name, line] of planning.cuts) {
      this.crossings.push({
        year,
        name,
        source: planning.source,
        line,
        length: 0,
        label: [0, 0, 0],
        path: trace([line], false),
      })
    }
    this.major ??= prepare(index.major)
    this.size = index.size
    this.keys = new Set(index.keys)
  }
  private previous?: View
  private forecast = new Map<string, Promise<Roads>>()
  predict(v: View) {
    const prior = this.previous
    this.previous = v
    const scale = this.engine.unit * v.z
    if (!prior || !this.size || scale < 0.068 || this.forecast.size >= 2) return
    const dx = v.x - prior.x,
      dy = v.y - prior.y
    if (!dx && !dy) return
    const horizontal = Math.abs(dx) > Math.abs(dy)
    const x = Math.floor(
      (v.x + (horizontal ? (Math.sign(dx) * (this.engine.width / 2 + 160)) / scale : 0)) /
        this.size,
    )
    const y = Math.floor(
      (v.y + (horizontal ? 0 : (Math.sign(dy) * (this.engine.height / 2 + 160)) / scale)) /
        this.size,
    )
    const key = x + '_' + y
    if (
      !this.keys.has(key) ||
      this.roads.has(key) ||
      this.pending.has(key) ||
      this.forecast.has(key)
    )
      return
    const task = load<Street[]>(key, 'low').then(prepare)
    this.forecast.set(key, task)
    task
      .then((roads) => this.roads.set(key, roads))
      .catch(() => {})
      .finally(() => this.forecast.delete(key))
  }
  private tile(key: string) {
    if (!this.keys.has(key)) return
    const hit = this.roads.get(key)
    if (hit) return hit
    if (this.pending.has(key) || this.failed.has(key)) return
    this.pending.add(key)
    ;(
      this.forecast.get(key)?.catch(() => load<Street[]>(key).then(prepare)) ??
      load<Street[]>(key).then(prepare)
    )
      .then((roads) => {
        this.roads.set(key, roads)
        this.revision++
      })
      .catch(() => this.failed.add(key))
      .finally(() => {
        this.pending.delete(key)
        this.refresh()
      })
  }
  coastline(year: number, base: number) {
    const y =
      year >= 1886 && year < 1947 ? 1886 : base === 1836 ? 1832 : base === 1850 ? 1844 : base
    return this.shore.get(y) ?? this.land
  }
  paintParks(c: Context, year: number) {
    c.fillStyle = parkFill
    for (const park of this.parks) {
      if (park.year > year) break
      // The local plans in these intervals carry their own Bowling Green.
      if (
        park.year === 1733 &&
        ((year >= 1755 && year < 1797) || (year >= 1803 && year < 1817) || year >= 1826)
      )
        continue
      c.fill(park.path, 'evenodd')
    }
  }
  render(v: View, year: number, base: number) {
    const { width: w, height: h, unit, ratio: r } = this.engine
    const c = this.canvas.getContext('2d', { alpha: false })!
    const scale = unit * v.z
    const dx = (w + 0.106 * h) / (2 * scale),
      dy = (h + 0.106 * w) / (2 * scale)
    const roads: Roads[] = []
    if (year < 1855) roads.length = 0
    else if (scale < 0.068) roads.push(this.major)
    else {
      for (let y = Math.floor((v.y - dy) / this.size); y <= (v.y + dy) / this.size; y++)
        for (let x = Math.floor((v.x - dx) / this.size); x <= (v.x + dx) / this.size; x++) {
          const item = this.tile(x + '_' + y)
          if (item) roads.push(item)
        }
      if (!roads.length) roads.push(this.major)
    }
    c.setTransform(r, 0, 0, r, 0, 0)
    c.fillStyle = water
    c.fillRect(0, 0, w, h)
    c.save()
    c.translate(w / 2, h / 2)
    c.scale(scale, scale)
    c.rotate(rotation)
    c.translate(-v.x, -v.y)
    c.clip(this.clip, 'evenodd')
    c.lineJoin = c.lineCap = 'round'
    c.fillStyle = land
    const coastline = this.coastline(year, base)
    c.fill(coastline, 'evenodd')
    c.strokeStyle = '#3e8277'
    c.lineWidth = 1 / scale
    c.stroke(coastline)
    c.clip(coastline, 'evenodd')
    if (year < 1826) {
      const { wet, creek, pond, path } = this.natural
      c.save()
      c.fillStyle = year < 1797 ? '#bccc86' : '#cfce8c'
      c.strokeStyle = '#7aa77a'
      c.lineWidth = 0.6 / scale
      c.fill(wet, 'evenodd')
      c.stroke(wet)
      if (year < 1797) {
        c.strokeStyle = '#559d99'
        c.lineWidth = Math.max(3, 1.15 / scale)
        c.stroke(creek)
      }
      if (year < 1797) {
        c.fillStyle = water
        c.fill(pond)
        c.strokeStyle = '#3e8277'
        c.lineWidth = 1 / scale
        c.stroke(pond)
      }
      if (year < 1767) {
        c.strokeStyle = '#a07647'
        c.lineWidth = Math.max(3.2, 1.1 / scale)
        c.stroke(path)
        c.strokeStyle = '#fff1cc'
        c.lineWidth = Math.max(2, 0.48 / scale)
        c.stroke(path)
      }
      c.restore()
    }
    this.district.paint(c, v, year)
    this.canvas.dataset.districts = [...this.district.visible].join(' ')
    const proposed = year < 1891 ? this.proposals.find((row) => year >= row.year) : undefined
    if (proposed) {
      c.strokeStyle = '#8c6d4b'
      c.lineWidth = clamp(1.7 * scale, 0.58, 1.15) / scale
      c.setLineDash([4 / scale, 3 / scale])
      c.stroke(proposed.path)
      c.setLineDash([])
    }
    this.paintParks(c, year)
    this.canvas.dataset.era = String(this.era(year))
    this.canvas.dataset.plan = String(!!proposed)
    for (const outline of [true, false]) {
      c.strokeStyle = outline ? '#ae7752' : '#fffaed'
      for (const k of [0, 1, 2]) {
        if (outline && scale < 0.14) continue
        c.lineWidth =
          Math.max([0.68, 0.89, 1.05][k] / scale, [5.5, 7.6, 8.6][k]) + (outline ? 1.12 / scale : 0)
        for (const item of roads)
          for (const row of item.paths)
            if (row.level === k && year >= row.from && year < row.to) {
              c.globalAlpha =
                streetTransition(year) && row.from === Math.floor(year)
                  ? surveyOpacity(row.from, year)
                  : 1
              c.stroke(row.path)
            }
      }
    }
    c.restore()
    this.labels = [...this.district.labels]
    for (const [from, text, x, y, span] of this.parkNames) {
      if (
        year >= from &&
        span * scale > text.length * 4.5 &&
        Math.abs(x - v.x) < dx &&
        Math.abs(y - v.y) < dy
      )
        this.labels.push({ text, x, y, angle: 0, importance: 5 })
    }
    if (scale < 0.085) return
    // Choose anchors on straight stretches. Keep labels upright after map rotation.
    for (const { streets } of roads) {
      for (const [level, text, line, from, to] of streets) {
        if (year < from || year >= to) continue
        if (!text || (!level && scale < 0.22)) continue
        const span = Math.max(49, 6 * text.length + 10) / scale
        let start = 0,
          run = 0
        for (let j = 2; j < line.length; j += 2) {
          run += Math.hypot(line[j] - line[j - 2], line[j + 1] - line[j - 1])
          if (run < span) continue
          const vx = line[j] - line[start],
            vy = line[j + 1] - line[start + 1]
          const length = Math.hypot(vx, vy)
          if (length >= 0.965 * run) {
            const count = Math.max(1, Math.floor((length * scale) / 215))
            for (let n = 0; n < count; n++) {
              const x = line[start] + (vx * (n + 0.5)) / count,
                y = line[start + 1] + (vy * (n + 0.5)) / count
              if (Math.abs(x - v.x) > dx || Math.abs(y - v.y) > dy) continue
              if (year < 1947 && !this.local.isPointInPath(coastline, x, y, 'evenodd')) continue
              let angle = Math.atan2(vy, vx) + rotation
              if (angle > Math.PI / 2) angle -= Math.PI
              if (angle < -Math.PI / 2) angle += Math.PI
              this.labels.push({
                text,
                x,
                y,
                angle,
                importance: level + Math.min((length * scale) / 500, 1),
              })
            }
          }
          start = j
          run = 0
        }
      }
    }
    this.labels.sort((a, b) => b.importance - a.importance)
  }
  drawCrossings(c: Context, v: View, year: number) {
    const { width, height, unit } = this.engine,
      scale = unit * v.z
    c.save()
    c.translate(width / 2, height / 2)
    c.scale(scale, scale)
    c.rotate(rotation)
    c.translate(-v.x, -v.y)
    c.clip(this.clip, 'evenodd')
    c.lineCap = 'round'
    for (const row of this.crossings) {
      if (year < row.year) continue
      const tunnel = row.name.endsWith('Tunnel')
      const cut = !row.length
      const width = cut ? Math.max(1.4 / scale, 16) : clamp(11 * scale, 1.7, 15) / scale
      c.setLineDash(tunnel ? [4 / scale, 4 / scale] : [])
      c.strokeStyle = cut ? '#a39982' : tunnel ? '#445e62' : '#624b38'
      c.lineWidth = tunnel ? 1.35 / scale : width + 1.4 / scale
      c.stroke(row.path)
      if (!tunnel) {
        c.strokeStyle = '#fff3cc'
        c.lineWidth = width
        c.stroke(row.path)
        if (!cut && width * scale > 4) {
          c.strokeStyle = '#b68c68'
          c.lineWidth = 0.7 / scale
          c.stroke(row.path)
        }
      }
    }
    c.restore()
  }
  crossingLabels(scale: number, year: number) {
    const labels: Label[] = []
    for (const row of this.crossings) {
      if (year >= row.year && row.length * scale > row.name.length * 9)
        labels.push([row.name, ...row.label, 12])
    }
    return labels
  }
  crossingAt(c: Context, v: View, year: number, x: number, y: number) {
    const { width, height, unit } = this.engine,
      scale = unit * v.z
    const offset = unrotate(x - width / 2, y - height / 2)
    c.save()
    c.resetTransform()
    c.lineWidth = Math.max(10, 8 / scale)
    const hit = this.crossings.find(
      (row) =>
        year >= row.year &&
        c.isPointInStroke(row.path, v.x + offset.x / scale, v.y + offset.y / scale),
    )
    c.restore()
    return hit
  }
  annotate(c: Context, v: View, boxes: number[][], historical: string[], year: number) {
    const { width: w, height: h, unit } = this.engine,
      scale = unit * v.z
    const named = new Set(historical.map((s) => s.replaceAll('.', '').toLowerCase()))
    const size = clamp(w / 104, 12, 14)
    const co = Math.cos(rotation),
      si = Math.sin(rotation)
    c.save()
    c.font = '500 ' + size + 'px "EB Garamond",serif'
    c.textAlign = 'center'
    c.textBaseline = 'middle'
    c.letterSpacing = '.3px'
    c.fillStyle = '#174b53'
    c.strokeStyle = '#fff7e0'
    c.lineWidth = 3.3
    let count = 0
    for (const { text, x, y, angle } of this.labels) {
      const name = text.replaceAll('.', '').toLowerCase()
      if (named.has(name)) continue
      // A label can imply a street is passable across an uncertain site.
      // Keep the name on an unambiguous section of that same route.
      const flagged = this.reviewed.get(text)
      if (flagged) {
        const pad = (6 * text.length) / scale
        if (
          flagged.some(
            (row) =>
              inPeriod(row, year) &&
              x >= row[10] - pad &&
              y >= row[11] - pad &&
              x <= row[12] + pad &&
              y <= row[13] + pad,
          )
        )
          continue
      }
      const cx = w / 2 + scale * ((x - v.x) * co - (y - v.y) * si)
      const cy = h / 2 + scale * ((x - v.x) * si + (y - v.y) * co)
      if (cx < 0 || cy < 0 || cx > w || cy > h) continue
      const length = c.measureText(text).width
      const dx = (Math.abs(Math.cos(angle)) * length + Math.abs(Math.sin(angle)) * size) / 2 + 6
      const dy = (Math.abs(Math.sin(angle)) * length + Math.abs(Math.cos(angle)) * size) / 2 + 6
      if (cx - dx < 3 || cy - dy < 3 || cx + dx > w - 3 || cy + dy > h - 3) continue
      if (boxes.some(([l, t, r, b]) => l < cx + dx && r > cx - dx && t < cy + dy && b > cy - dy))
        continue
      named.add(name)
      const gap = clamp(35 / scale, 19, 60)
      boxes.push([cx - dx - gap, cy - dy - gap * 0.68, cx + dx + gap, cy + dy + gap * 0.68])
      c.save()
      c.translate(cx, cy)
      c.rotate(angle)
      c.strokeText(text, 0, 0)
      c.fillText(text, 0, 0)
      c.restore()
      count++
    }
    c.restore()
    this.canvas.dataset.labels = String(count)
  }
}
