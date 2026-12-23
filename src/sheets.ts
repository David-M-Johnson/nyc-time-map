import type { View } from './map'

export type Sheet = {
  id: number
  title: string
  year: number
  url: string
  borough: string
  bounds: number[]
  area: number[][]
  original: [number, number, number, number]
  medianFitMetres: number
  controls: number
  path: Path2D
}

export const sheets = new Map<number, Sheet>()

export async function loadSheets() {
  const response = await fetch('/atlas-sheets.json')
  if (!response.ok) throw Error('Property atlas index unavailable')
  const index: Record<string, Sheet> = await response.json()
  for (const [id, row] of Object.entries(index)) {
    const path = new Path2D()
    for (const ring of row.area) {
      path.moveTo(ring[0], ring[1])
      for (let i = 2; i < ring.length; i += 2) path.lineTo(ring[i], ring[i + 1])
      path.closePath()
    }
    sheets.set(+id, { ...row, id: +id, path })
  }
}
const hit = document.createElement('canvas').getContext('2d')!
export function sheetAt(v: View, time: number) {
  if (time < 1855 || time >= 1947 || v.z < 0.22) return
  let chosen: Sheet | undefined
  for (const row of sheets.values()) {
    if (row.year > time || (row.year < 1898 && time >= 1898)) continue
    const [l, t, r, b] = row.bounds
    if (
      v.x < l ||
      v.x > r ||
      v.y < t ||
      v.y > b ||
      !hit.isPointInPath(row.path, v.x, v.y, 'evenodd')
    )
      continue
    if (
      !chosen ||
      row.year > chosen.year ||
      (row.year === chosen.year && row.medianFitMetres < chosen.medianFitMetres)
    )
      chosen = row
  }
  return chosen
}
export const boroughName = (s: Sheet) =>
  ({
    richmond: 'Staten Island',
    bronx: 'The Bronx',
    brooklyn: 'Brooklyn',
    manhattan: 'Manhattan',
    queens: 'Queens',
  })[s.borough] ?? s.borough
