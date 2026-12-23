import type { Edition, Sheet } from './mosaic'
import { co, si, type Engraver, type View } from './map'

export type Survey = 'aerial' | 'satellite' | 'topo'
const x = (lon: number) => 700 + (lon + 74.01) * 57392
const y = (lat: number) => 770 + (40.707 - lat) * 75520.8
const col = (lon: number, n: number) => ((lon + 180) / 360) * n
const row = (lat: number, n: number) =>
  ((1 - Math.asinh(Math.tan((lat * Math.PI) / 180)) / Math.PI) * n) / 2
const west = (i: number, n: number) => x((i / n) * 360 - 180)
const north = (j: number, n: number) =>
  y((Math.atan(Math.sinh(Math.PI * (1 - (2 * j) / n))) * 180) / Math.PI)

type Topo = [string, string, string, string, number, number, number[][], [number, number, number]]
type Sat = [number, string, string]
const cache = new Map<string, Edition>()
async function list<T>(name: string): Promise<T[]> {
  const response = await fetch('/modern/' + name + '.json')
  if (!response.ok) throw Error('Missing survey index')
  return response.json()
}
export async function modern(time: number, choice: Survey) {
  const mode = choice === 'topo' && time < 2012 ? 'aerial' : choice
  const year =
    mode === 'aerial'
      ? time < 2002
        ? 1996
        : Math.min(2024, 2 * Math.floor(time / 2))
      : mode === 'topo'
        ? time >= 2023
          ? 2023
          : 2012
        : time >= 2025
          ? 2025
          : Math.floor(time / 10) * 10
  const key = mode + year
  const hit = cache.get(key)
  if (hit) return hit
  const edition: Edition = { year, tiles: {}, patches: [], mode }
  function add(
    id: string,
    name: string,
    title: string,
    url: string,
    l: number,
    t: number,
    r: number,
    b: number,
    published = year,
    rings = [[l, t, r, t, r, b, l, b]],
    label: [number, number, number] = [(l + r) / 2, (t + b) / 2, (r - l) / 2],
  ) {
    const path = new Path2D()
    for (const ring of rings) {
      path.moveTo(ring[0], ring[1])
      for (let i = 2; i < ring.length; i += 2) path.lineTo(ring[i], ring[i + 1])
      path.closePath()
    }
    const sheet: Sheet = {
      id,
      name,
      title,
      url,
      year: published,
      kind: mode,
      src: '/modern/' + id + '.webp' + (mode === 'aerial' ? '?shore=1' : ''),
      rect: [l, t, r - l, b - t],
      pixels: mode === 'topo' ? 5280000 : 0,
    }
    if (mode === 'topo') sheet.preview = ['/modern/' + id + '-small.webp', 0, 0, 400, 528]
    edition.patches.push({ sheet, bounds: [l, t, r, b], rings, path, label })
  }
  if (mode === 'aerial') {
    const service =
      (
        {
          1996: 'Ortho_1996_Mosaic',
          2002: 'NYC_Orthos_2001_2',
          2004: 'NYC_Ortho_2004',
          2020: 'NYC_Orthos_-_2020',
        } as Record<number, string>
      )[year] ?? 'NYC_Orthos_' + year
    add(
      String(year),
      'NYC aerial',
      'City of New York orthophotography · ' + (year === 2002 ? '2001–02' : year),
      'https://tiles.arcgis.com/tiles/yG5s3afENB5iO9fj/arcgis/rest/services/' +
        service +
        '/MapServer',
      west(601, 2048),
      north(768, 2048),
      west(605, 2048),
      north(772, 2048),
    )
  } else if (mode === 'satellite') {
    const entry = (await list<Sat>('sat')).find(([date]) => date === year)
    if (!entry) throw Error('Missing Landsat scene')
    const [, id, date] = entry
    add(
      'sat-' + year,
      'Landsat ' + Number(id.slice(2, 4)),
      date + ' · USGS surface reflectance, enhanced color · ' + id,
      'https://planetarycomputer.microsoft.com/api/stac/v1/collections/landsat-c2-l2/items/' + id,
      x(-74.27),
      y(40.93),
      x(-73.68),
      y(40.48),
    )
  } else {
    for (const [id, title, date, url, lon, lat, rings, label] of await list<Topo>('topo')) {
      if ((Number(date.slice(0, 4)) === 2023) === (year === 2023))
        add(
          id,
          title.split(' for ').pop()!.split(',')[0],
          title + ' · ' + date,
          url,
          x(lon),
          y(lat + 0.125),
          x(lon + 0.125),
          y(lat),
          Number(date.slice(0, 4)),
          rings,
          label,
        )
    }
  }
  cache.set(key, edition)
  return edition
}

export const priorAerial = '/modern/1996.webp?shore=1'
export const aerialWater = '#233f46'
const corrected = new WeakMap<HTMLImageElement, HTMLCanvasElement | HTMLImageElement>()
// The local overview's alpha identifies gaps. Restrict color keying to those
// locations so a white roof in the detailed photography stays white.
function cleanDetail(
  tile: HTMLImageElement,
  base: HTMLImageElement,
  i: number,
  j: number,
  z: number,
) {
  const hit = corrected.get(tile)
  if (hit) return hit
  const canvas = document.createElement('canvas')
  const w = (canvas.width = tile.naturalWidth),
    h = (canvas.height = tile.naturalHeight)
  const c = canvas.getContext('2d', { willReadFrequently: true })!
  const span = 256 / 2 ** (z - 11)
  c.drawImage(base, i * span - 601 * 256, j * span - 768 * 256, span, span, 0, 0, w, h)
  const mask = c.getImageData(0, 0, w, h).data
  c.clearRect(0, 0, w, h)
  c.drawImage(tile, 0, 0)
  const frame = c.getImageData(0, 0, w, h),
    p = frame.data
  let changed = false
  for (let k = 0; k < p.length; k += 4) {
    if (mask[k + 3] === 255) continue
    if (
      !p[k + 3] ||
      Math.min(p[k], p[k + 1], p[k + 2]) >= 240 ||
      p[k + 1] - Math.max(p[k], p[k + 2]) > 90
    ) {
      p[k + 3] = 0
      changed = true
    }
  }
  if (changed) c.putImageData(frame, 0, 0)
  const result = changed ? canvas : tile
  corrected.set(tile, result)
  return result
}

// The Atlas is linear in longitude and latitude. Invert Web Mercator at
// every tile edge so local refinements stay registered to the overview.
export function aerial(
  c: CanvasRenderingContext2D,
  engine: Engraver,
  v: View,
  sheet: Sheet,
  image: (url: string) => HTMLImageElement | undefined,
  restore: () => void,
) {
  const base = image(sheet.src)
  const prior = sheet.year === 2002 ? image(priorAerial) : undefined
  for (const overview of [prior, base])
    if (overview)
      for (let j = 0; j < 32; j++) {
        const t = north(768 + j / 8, 2048),
          b = north(768 + (j + 1) / 8, 2048)
        c.drawImage(
          overview,
          0,
          j * 32,
          1024,
          32,
          sheet.rect[0],
          t,
          sheet.rect[2],
          b - t + 0.6 / (engine.unit * v.z * engine.ratio),
        )
      }
  const scale = engine.unit * v.z
  const dx = (engine.width * co - engine.height * si) / (2 * scale),
    dy = (engine.height * co - engine.width * si) / (2 * scale)
  const lon = (a: number) => -74.01 + (a - 700) / 57392,
    lat = (b: number) => 40.707 - (b - 770) / 75520.8
  for (
    let z = Math.min(19, Math.ceil(Math.log2((scale * engine.ratio * 57392 * 360) / 256)));
    z > 11;
    z--
  ) {
    const n = 2 ** z
    const i0 = Math.floor(col(Math.max(-74.265, lon(v.x - dx)), n)),
      i1 = Math.floor(col(Math.min(-73.69, lon(v.x + dx)), n))
    const j0 = Math.floor(row(Math.min(40.92, lat(v.y - dy)), n)),
      j1 = Math.floor(row(Math.max(40.48, lat(v.y + dy)), n))
    if ((i1 - i0 + 1) * (j1 - j0 + 1) > 48) continue
    for (let i = i0; i <= i1; i++)
      for (let j = j0; j <= j1; j++) {
        const tile = image(sheet.url + '/tile/' + z + '/' + j + '/' + i)
        const extra = 0.65 / (scale * engine.ratio)
        const rect: [number, number, number, number] = [
          west(i, n),
          north(j, n),
          west(i + 1, n) - west(i, n) + extra,
          north(j + 1, n) - north(j, n) + extra,
        ]
        if (!tile) {
          // Keep the previous photograph inside this deck/land mask until
          // the new resolution is available. The overview covers new areas.
          c.save()
          c.beginPath()
          c.rect(...rect)
          c.clip()
          restore()
          c.restore()
          continue
        }
        const detail = sheet.year === 2002 && base ? cleanDetail(tile, base, i, j, z) : tile
        if (detail !== tile) {
          const earlier = image(
            sheet.url.replace('NYC_Orthos_2001_2', 'Ortho_1996_Mosaic') +
              '/tile/' +
              z +
              '/' +
              j +
              '/' +
              i,
          )
          if (earlier) c.drawImage(earlier, ...rect)
        }
        c.drawImage(detail, ...rect)
      }
    break
  }
}
