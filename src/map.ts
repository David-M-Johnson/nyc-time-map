import { surveyOpacity } from './pigment'
export type View = { x: number; y: number; z: number }
export type Label = [string, number, number, number, number]
type Ring = number[]
type Polygon = Ring[]
interface Plate {
  engraving?: string
  country?: boolean
  context?: {
    areas: [number, Polygon[]][]
    image: string
    bounds: [number, number, number, number]
  }
  lanes?: Ring[]
  streetPhases?: { year: number; label: Label; confirmed: Ring[]; planned: Ring[] }[]
  sites?: { number: number; name: string; street: string; ring: Ring }[]
  pond?: Polygon[]
  reserve?: Polygon[]
  wall?: Ring[]
  canals?: Polygon[]
  year: number
  land: Polygon[]
  blocks: Polygon[]
  districts?: { land: Polygon[]; blocks: Polygon[] }
  expansion?: { land: Polygon[]; groups: Polygon[][][] }
  piers?: Polygon[]
  parks?: Polygon[]
  unknown?: Polygon[]
  coast?: Ring[]
  limit?: Ring[]
  labels: Label[]
  original?: [number, number, number, number]
  checkMetres?: number
}
export const clamp = (n: number, min: number, max: number) => Math.max(min, Math.min(max, n))
export { clay, surveyClay, surveyOpacity } from './pigment'
export const origin = { x: 912, y: 669, z: 1 }
export const restrict = ({ x, y, z }: View): View => ({
  x: clamp(x, -13600, 18400),
  y: clamp(y, -15800, 16800),
  z: clamp(z, 0.025, 5.6),
})
const path = (rings: Ring[] = [], closed = false) => {
  const p = new Path2D()
  for (const line of rings) {
    p.moveTo(line[0], line[1])
    for (let i = 2; i < line.length; i += 2) p.lineTo(line[i], line[i + 1])
    if (closed) p.closePath()
  }
  return p
}
function groups(polys: Polygon[] = [], count = 1) {
  const result = Array.from({ length: count }, () => new Path2D())
  for (const rings of polys) {
    const key = Math.abs(Math.round(97 * rings[0][0] + 17 * rings[0][1])) % count
    result[key].addPath(path(rings, true))
  }
  return result
}
async function prepare(data: Plate) {
  let relief: HTMLImageElement | undefined
  if (data.engraving) {
    relief = new Image()
    relief.src = data.engraving
  }
  let surroundings: HTMLImageElement | undefined
  if (data.context) {
    surroundings = new Image()
    surroundings.src = data.context.image
  }
  await Promise.all([relief?.decode(), surroundings?.decode()])
  const reserve = data.reserve && groups(data.reserve)[0]
  const allowed = reserve && new Path2D(reserve)
  allowed?.rect(-40000, -40000, 80000, 80000)
  return {
    reserve,
    lanes: path(data.lanes),
    // Compile the dated overlays once. Each includes all its solid lanes
    // so the casing is painted behind every junction in a single pass.
    streetPhases: data.streetPhases
      ?.map(({ year, label, confirmed, planned }) => ({
        year,
        label,
        lanes: path([...(data.lanes ?? []), ...confirmed]),
        planned: planned.length ? path(planned) : undefined,
      }))
      .reverse(),
    allowed,
    impression: data.sites ? groups([...data.land, ...(data.piers ?? [])])[0] : undefined,
    sites: data.sites?.map((site) => ({ ...site, path: path([site.ring], true) })),
    pond: groups(data.pond)[0],
    data,
    relief,
    surroundings,
    priorAreas: data.context?.areas.map(([year, polygons]) => ({
      year,
      path: groups(polygons)[0],
    })),
    land: groups(data.land)[0],
    wall: path(data.wall),
    canals: groups(data.canals)[0],
    parks: groups(data.parks)[0],
    unknown: groups(data.unknown)[0],
    coast: data.coast ? path(data.coast) : groups(data.land)[0],
    limit: path(data.limit),
    piers: groups(data.piers)[0],
    blocks: groups(data.blocks, 5),
    earlyLand: groups(data.expansion?.land)[0],
    earlyBlocks: data.expansion?.groups.map((zone) => zone.map((b) => groups(b)[0])),
    districtLand: groups(data.districts?.land)[0],
    districtBlocks: groups(data.districts?.blocks)[0],
  }
}
export type Drawing = Awaited<ReturnType<typeof prepare>>
export function streetsAt(a: Drawing, year: number) {
  return a.streetPhases?.find((phase) => year >= phase.year)
}
const cache = new Map<number, Promise<Drawing>>()
// Scans only need the year to select a coastline. Their imagery and
// labels come entirely from the original sheets.
export function scanPlate(year: number) {
  return prepare({ year, land: [], blocks: [], labels: [] })
}
export function loadPlate(year: number) {
  const hit = cache.get(year)
  if (hit) {
    cache.delete(year)
    cache.set(year, hit)
    return hit
  }
  if (year >= 1898) {
    const job = fetch('/region/' + year + '/labels.json')
      .then(async (response) => {
        if (!response.ok) throw Error('Map labels unavailable')
        const labels = await response.json()
        return prepare({ year, land: [], blocks: [], labels })
      })
      .catch((err) => {
        cache.delete(year)
        throw err
      })
    cache.set(year, job)
    return job
  }
  const job = Promise.all([
    fetch('/plates/' + (import.meta.env.PROD && year === 1854 ? '1854-base' : year) + '.json'),
    year === 1854 ? fetch('/plates/districts.json') : undefined,
    year === 1854 ? fetch('/plates/expansion.json') : undefined,
  ])
    .then(async ([response, res, early]) => {
      if (!response.ok) throw Error('Map unavailable')
      const p = (await response.json()) as Plate
      if (p.year !== year || !p.land.length) throw Error('Invalid map')
      if (res && early) {
        if (!early.ok) throw Error('Early districts unavailable')
        p.expansion = await early.json()
        if (!res.ok) throw Error('Districts unavailable')
        p.districts = await res.json()
      }
      return prepare(p)
    })
    .catch((error) => {
      cache.delete(year)
      throw error
    })
  cache.set(year, job)
  if (cache.size > 4) cache.delete(cache.keys().next().value!)
  return job
}

function randomStream() {
  let seed = 6791
  return () => (seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0) / 4294967296
}
function tile(w: number, h: number, draw: (c: CanvasRenderingContext2D) => void) {
  const t = document.createElement('canvas')
  t.width = w
  t.height = h
  draw(t.getContext('2d')!)
  return t
}
const rand = randomStream()
const grain = tile(240, 240, (c) => {
  const pixels = c.createImageData(240, 240)
  for (let n = 0; n < pixels.data.length; n += 4) {
    const v = rand() * 255
    pixels.data.set([v, v, v, 255], n)
  }
  c.putImageData(pixels, 0, 0)
})
document.body.style.setProperty('--grain', 'url(' + grain.toDataURL() + ')')
const hatch = tile(10, 10, (c) => {
  c.strokeStyle = '#6745314d'
  c.lineWidth = 0.66
  c.beginPath()
  for (const x of [-10, -5, 0, 5, 10, 15]) {
    c.moveTo(x, 0)
    c.lineTo(x - 10, 10)
  }
  c.stroke()
})
const stipple = tile(143, 143, (c) => {
  for (let i = 0; i < 550; i++) {
    const x = rand() * 143,
      y = rand() * 143,
      r = rand() * 1.35 + 0.15
    c.fillStyle = i % 3 ? '#31733780' : '#fffab6ac'
    c.beginPath()
    c.arc(x, y, r, 0, Math.PI * 2)
    c.fill()
  }
})
export const rotation = -0.10472,
  co = Math.cos(rotation),
  si = Math.sin(rotation)
export const unrotate = (x: number, y: number) => ({ x: co * x + si * y, y: co * y - si * x })
// Canvas ignores invalid paint values, leaving its initial black fill in
// place. Keep map pigments independent of stylesheet availability at startup.
export const water = '#67cdd4',
  land = '#f4d9a5',
  park = '#92c966',
  ink = '#151511',
  graphite = '#64402a',
  road = '#fff4d9'
const soil = [land, '#f2be7d', '#f8ce8a', '#f7b578', '#f6c488']
const pigment = ['#f4965e', '#e77750', '#ffa766', '#f88753', '#ed8053']
export class Engraver {
  canvas: HTMLCanvasElement
  c: CanvasRenderingContext2D
  width = 0
  height = 0
  ratio = 1
  unit = 1
  constructor(canvas: HTMLCanvasElement) {
    this.canvas = canvas
    this.c = canvas.getContext('2d')!
    this.resize()
  }
  resize() {
    const { clientWidth: w, clientHeight: h } = this.canvas
    this.width = w
    this.height = h
    // Remain independent of temporary overscan during a gesture.
    this.ratio = Math.min(2.5, devicePixelRatio)
    this.canvas.width = Math.round(w * this.ratio)
    this.canvas.height = Math.round(h * this.ratio)
    this.unit = Math.max(h / 2080, Math.min(h / 1330, w / Math.min(1930, 890 + (w / h) * 570)))
  }
  render(
    a: Drawing,
    v: View,
    clip: Path2D,
    mainland: Path2D,
    year: number,
    original?: (ctx: CanvasRenderingContext2D) => void,
    paintParks?: (ctx: CanvasRenderingContext2D) => void,
    waterfront?: { coast: Path2D; piers: Path2D; parks: Path2D },
    background = '#e1dfcf',
  ) {
    const { c, width: w, height: h, ratio: r } = this
    const scale = this.unit * v.z
    c.setTransform(r, 0, 0, r, 0, 0)
    c.clearRect(0, 0, w, h)
    // At city scale the reference already contains the full dated coastline,
    // streets and parks. Avoid a second overprint of the local district wash.
    if (!original && year >= 1857 && scale < 0.135) return
    if (original) {
      c.fillStyle = background
      c.fillRect(0, 0, w, h)
    }
    c.lineJoin = 'round'
    c.lineCap = 'round'
    c.save()
    c.translate(w / 2, h / 2)
    c.scale(scale, scale)
    c.rotate(rotation)
    c.translate(-v.x, -v.y)
    // Apply the same five-borough limit before any atlas, scan or imagery pass.
    c.clip(clip, 'evenodd')
    if (original) {
      original(c)
      c.restore()
      return
    }
    const fill = (p: Path2D, col: string | CanvasPattern, rule: CanvasFillRule = 'nonzero') => {
      c.fillStyle = col
      c.fill(p, rule)
    }
    const outline = (p: Path2D, col: string, size: number) => {
      c.strokeStyle = col
      c.lineWidth = size / scale
      c.stroke(p)
    }
    const hatchPattern = c.createPattern(hatch, 'repeat')!
    const detailed = a.data.year === 1854
    const plan = a.data.year === 1803
    const country = !!a.data.country
    const colonial = a.data.year < 1826
    const streets = streetsAt(a, year)
    const growing = a.data.year >= 1826 && a.data.year <= 1850
    const s = clamp(Math.sqrt(scale / 0.7), 0.83, 1.95)
    const { coast, piers, parks } = waterfront ?? a
    if (detailed && year < 1857 && a.earlyBlocks) {
      c.save()
      c.clip(mainland, 'evenodd')
      fill(a.earlyLand, road, 'evenodd')
      for (const p of a.earlyBlocks[0]) {
        fill(p, land, 'evenodd')
        if (scale >= 0.32) outline(p, '#996c47', 0.52 * s)
      }
      c.restore()
    }
    if (detailed && year >= 1857) {
      fill(a.districtLand, road, 'evenodd')
      fill(a.districtBlocks, soil[0], 'evenodd')
      if (scale > 0.32) outline(a.districtBlocks, '#996c47', 0.52 * s)
    }
    if (detailed && waterfront) {
      c.save()
      c.clip(mainland, 'evenodd')
      fill(a.land, road, 'evenodd')
      c.restore()
    }
    // Keep water hatching outside the same dated shoreline as the base.
    c.save()
    if (waterfront || growing || colonial) {
      const offshore = new Path2D(mainland)
      offshore.rect(-40000, -40000, 80000, 80000)
      c.clip(offshore, 'evenodd')
    }
    // Successive hairline impressions follow the actual coast and pier outlines.
    c.lineCap = 'butt'
    for (let i = clamp(Math.floor(scale * 14), 0, 8); i >= 1; i--) {
      const d = i * 5.6 * s
      outline(coast, 'rgba(71,109,113,' + (0.28 - i * 0.015) + ')', d + 1.05)
      outline(coast, water, d)
    }
    c.lineCap = 'round'
    for (let i = clamp(Math.floor(scale * 10), 0, 4); i > 0; i--) {
      outline(piers, '#4d6b6b49', i * 5 * s + 1.1)
      outline(piers, water, i * 5 * s)
    }
    if (!waterfront && !growing && !colonial) fill(a.land, road, 'evenodd')
    outline(coast, '#4d463b', 1.45 * s)
    fill(piers, road)
    outline(piers, graphite, 0.92 * s)
    c.save()
    c.clip(piers)
    outline(piers, '#ae8769a8', 4.6 * s)
    fill(piers, hatchPattern)
    c.restore()
    c.restore()
    c.save()
    if ((detailed && waterfront) || growing || colonial) c.clip(mainland, 'evenodd')
    if (growing) fill(a.land, road, 'evenodd')
    if (a.surroundings && a.data.context) c.drawImage(a.surroundings, ...a.data.context.bounds)
    if (colonial) {
      // Trace the streets and alleys around actual blocks. The neatline of an
      // old sheet is not a district boundary and should never be painted as one.
      if (country && a.reserve) fill(a.reserve, road, 'evenodd')
      if (!country) {
        for (const p of a.blocks) outline(p, road, Math.max(1.75, scale * 11.2))
      }
      if (a.data.lanes) {
        const lanes = streets?.lanes ?? a.lanes
        outline(lanes, '#a27542', Math.max(1.4, scale * 7.2))
        outline(lanes, road, Math.max(0.79, scale * 5.9))
      }
    }
    // These two plates already carry the original block pigment in the
    // engraving. A second opaque fill would darken only segmented fragments.
    if (country && a.data.year !== 1767) c.globalAlpha = 0.24
    for (const [i, p] of a.blocks.entries()) {
      fill(
        p,
        growing || country
          ? ['#f1ad75', '#f6ba80', '#ef9d69', '#efb578', '#f5a873'][i]
          : detailed && scale < 0.14
            ? land
            : (detailed || plan ? soil : pigment)[i],
        'evenodd',
      )
      if ((country && a.data.year !== 1767) || ((detailed || growing) && scale < 0.14)) continue
      if (!detailed && !plan && (!growing || scale > 0.32)) fill(p, hatchPattern, 'evenodd')
      if ((!growing && !detailed) || scale > 0.32)
        outline(p, plan || growing ? '#866248' : '#5e4636', (plan || growing ? 0.54 : 0.76) * s)
    }
    c.restore()
    // Carry the mapped block wash until the relevant Perris volume supplies
    // individual outlines. This changes the resolution of observation only.
    if (detailed && year < 1856 && a.earlyBlocks) {
      c.save()
      c.clip(mainland, 'evenodd')
      for (const zone of a.earlyBlocks)
        zone.forEach((p, i) => {
          if (year < 1853 + i) {
            c.save()
            c.globalAlpha = year < 1852 + i ? 1 : 1 - surveyOpacity(1852 + i, year)
            fill(p, '#f0ad73', 'evenodd')
            if (scale > 0.32) fill(p, hatchPattern, 'evenodd')
            c.restore()
          }
        })
      c.restore()
    }
    if (country && a.relief && a.data.original) {
      c.save()
      c.clip(mainland, 'evenodd')
      c.globalAlpha = a.data.year === 1767 ? 0.79 : 0.84
      c.drawImage(a.relief, ...a.data.original)
      if (a.data.year !== 1767 && scale > 0.3) {
        // Contours come from the same plate as the wash. Keep the
        // broad wash where a whole block could not be identified.
        c.globalAlpha = 0.48
        for (const p of a.blocks) {
          outline(p, '#8f512d', 0.65 * s)
          fill(p, hatchPattern, 'evenodd')
        }
      }
      c.restore()
    }
    if (streets?.planned) {
      // Leave the engraving visible between the dashes, even at high zoom.
      c.save()
      c.clip(mainland, 'evenodd')
      c.lineCap = 'butt'
      const dash = clamp(10 * scale, 4.5, 12) / scale
      c.setLineDash([dash, dash * 0.72])
      const width = clamp(scale * 2.2, 1.2, 3.2)
      outline(streets.planned, road, width + 1.5)
      outline(streets.planned, '#80532d', width)
      c.restore()
    }
    if (!country && a.relief && a.data.original && (year < 1676 || (year >= 1695 && year < 1803))) {
      c.save()
      c.clip(a.land, 'evenodd')
      c.globalCompositeOperation = 'multiply'
      c.globalAlpha = a.data.year === 1660 ? 0.89 : a.data.year === 1695 ? 0.8 : 0.45
      c.drawImage(a.relief, ...a.data.original)
      c.restore()
    }
    if (year < 1699) {
      outline(a.wall, '#5b3a28', 3.8 * s)
      outline(a.wall, '#e5b077', 1.6 * s)
    }
    if (year >= 1676) fill(a.canals, road)
    else {
      fill(a.canals, water)
      outline(a.canals, '#405d63', 0.65 * s)
    }
    // Opaque block fills can cover later park designations in the same survey.
    c.save()
    if (year < 1947) c.clip(mainland, 'evenodd')
    if (year < 1898) {
      // Cut the district wash back to the reference layer. Painting another
      // opaque green here erases dated park drives but leaves their labels.
      c.save()
      if (year >= 1855) c.globalCompositeOperation = 'destination-out'
      paintParks?.(c)
      c.restore()
    }
    if (waterfront || growing) c.clip(mainland, 'evenodd')
    fill(parks, park, 'evenodd')
    fill(parks, c.createPattern(stipple, 'repeat')!, 'evenodd')
    outline(parks, '#517933', 0.96 * s)
    c.restore()
    if (a.data.year === 1797) {
      fill(a.pond, water)
      outline(a.pond, '#516b70', 0.84 * s)
    }
    if (plan && a.relief && a.data.original) {
      // Preserve printed hachures and names, without adding a second paper layer.
      if (year < 1812) fill(a.pond, water)
      c.save()
      c.clip(a.impression!, 'evenodd')
      c.globalCompositeOperation = 'multiply'
      c.globalAlpha = 0.72
      c.imageSmoothingQuality = 'medium'
      c.drawImage(a.relief, ...a.data.original)
      c.restore()
      if (year < 1812) outline(a.pond, '#516b70', 0.87 * s)
      else {
        fill(a.pond, road)
        outline(a.pond, road, 6 * scale)
      }
      for (const site of a.sites ?? []) {
        fill(site.path, '#c44528')
        outline(site.path, '#602b23', 0.92 * s)
      }
    } else if (!colonial) {
      c.setLineDash([3 / scale, 4 / scale])
      outline(a.limit, '#6e6750', 0.9)
      c.setLineDash([])
    }
    c.restore()
  }
  labels(
    a: Drawing,
    v: View,
    scale: number,
    c: CanvasRenderingContext2D,
    year: number,
    spans: Label[] = [],
  ) {
    const { width: w, height: h } = this
    const boxes: number[][] = []
    for (const element of document.querySelectorAll(
      'header,nav,#scale, #caption:not(:empty)',
    )) {
      const b = element.getBoundingClientRect()
      boxes.push([b.x - 9, b.y - 9, b.right + 9, b.bottom + 9])
    }
    const anchor = (x: number, y: number) => [
      w / 2 + scale * ((x - v.x) * co - (y - v.y) * si),
      h / 2 + scale * ((x - v.x) * si + (y - v.y) * co),
    ]
    function label(
      lines: string[],
      x: number,
      y: number,
      angle: number,
      size: number,
      type: 'river' | 'street' | 'park' | 'limit',
    ) {
      c.save()
      c.textAlign = 'center'
      c.textBaseline = 'middle'
      c.font = (type === 'river' ? 'italic 400 ' : '600 ') + size + 'px "EB Garamond",serif'
      c.letterSpacing = size * (type === 'river' ? 0.58 : type === 'park' ? 0.155 : 0.14) + 'px'
      const tw = Math.max(...lines.map((t) => c.measureText(t).width)),
        th = lines.length * size * 1.15
      const dx = (Math.abs(Math.cos(angle)) * tw + Math.abs(Math.sin(angle)) * th) / 2
      const dy = (Math.abs(Math.sin(angle)) * tw + Math.abs(Math.cos(angle)) * th) / 2
      if (
        x - dx < 3 ||
        x + dx > w - 3 ||
        y - dy < 4 ||
        y + dy > h - 5 ||
        boxes.some(([l, t, r, b]) => l < x + dx && r > x - dx && t < y + dy && b > y - dy)
      ) {
        c.restore()
        return
      }
      boxes.push([x - dx - 6, y - dy - 5, x + dx + 6, y + dy + 5])
      c.translate(x, y)
      c.rotate(angle)
      c.fillStyle = type === 'limit' ? '#4f513e' : ink
      lines.forEach((line, index) => {
        const yy = (index - (lines.length - 1) / 2) * size * (type === 'river' ? 1.57 : 1.13)
        if (type !== 'river') {
          c.strokeStyle = type === 'street' ? road : type === 'park' ? '#bbe58a' : '#d9ded1'
          c.lineWidth = size * (type === 'street' ? 0.39 : 0.26)
          c.strokeText(line, 0, yy)
        }
        c.fillText(line, 0, yy)
      })
      c.restore()
    }
    if (scale < 0.135) {
      for (const [name, x, y] of boroughs) {
        const [px, py] = anchor(x, y)
        label(name.split('|'), px, py, 0, clamp(w / 94, 11, 18), 'street')
      }
      return boxes
    }
    const factor = clamp(w / 1586, 0.75, 1.25)
    const streets = streetsAt(a, year)
    const names = [...spans, ...a.data.labels]
    if (streets) names.push(streets.label)
    for (const [name, x, y, deg, base] of names) {
      const [px, py] = anchor(x, y)
      if (
        a.data.year === 1803 &&
        ((year >= 1812 && name === 'COLLECT|POND') ||
          (scale < 0.9 && base < 10) ||
          (scale < 0.65 && base < 11))
      )
        continue
      const kind = name.includes('|') && base !== 8 ? 'park' : 'street'
      // Zoom controls which names fit, independently of their printed size.
      const size = base * factor * 1.13
      const detail = clamp(v.z ** 0.35, 1, 1.5)
      if ((size * detail < 9.5 && a.data.year > 1803) || (scale < 0.48 && base < 12)) continue
      label(
        name.split('|'),
        px,
        py,
        deg ? (deg * Math.PI) / 180 + rotation : 0,
        Math.max(11, size),
        kind,
      )
    }
    if (year < 1826 && scale < 0.54) {
      const [mx, my] = anchor(1820, -1670)
      label(['MANHATTAN'], mx, my, 0, clamp(w / 82, 11, 19), 'street')
      const [bx, by] = anchor(3650, 1360)
      label(['LONG ISLAND'], bx, by, 0, clamp(w / 88, 11, 18), 'street')
    }
    for (const [name, x, y] of [
      ['HUDSON', 21, 855],
      ['EAST', 1250, 1130],
    ] as const) {
      const [px, py] = anchor(x, y)
      label([name, 'RIVER'], px, py, 0, clamp(w * 0.014, 14, 30), 'river')
    }
    return boxes
  }
}

export const boroughs: [string, number, number][] = [
  ['MANHATTAN', 2996, -4894],
  ['BROOKLYN', 4200, 5150],
  ['QUEENS', 11605, -967],
  ['THE BRONX', 9080, -10256],
  ['STATEN|ISLAND', -7335, 10362],
]
