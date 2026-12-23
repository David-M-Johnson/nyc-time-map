import type { Engraver, View } from './map'
import { co, si } from './map'

export type Pyramid = {
  size: number
  gutter: number
  levels: Record<number, Record<string, string>>
}
export type ScanTile = {
  src: string
  x: number
  y: number
  step: number
  distance: number
}

function tile(p: Pyramid, i: number, j: number, step: number, v: View) {
  const hash = p.levels[step]?.[i + '_' + j]
  if (!hash) return
  const span = p.size * step
  const x = i * span,
    y = j * span
  const distance = Math.hypot(x + span / 2 - v.x, y + span / 2 - v.y)
  return { src: '/continuous/tiles/' + hash + '.webp', x, y, step, distance }
}

// Never use a baked overview for a close-up. At higher magnification the
// individual prints and their original registration stay authoritative.
export function scanTiles(engine: Engraver, v: View, p: Pyramid) {
  const scale = engine.unit * v.z
  const step = [16, 8, 4, 2].find((d) => scale * engine.ratio * d <= 1)
  if (!step) return
  const w = engine.width / (2 * scale),
    h = engine.height / (2 * scale)
  const dx = w * co - h * si,
    dy = h * co - w * si
  const span = p.size * step
  const result: ScanTile[] = []
  for (let j = Math.floor((v.y - dy) / span); j <= (v.y + dy) / span; j++)
    for (let i = Math.floor((v.x - dx) / span); i <= (v.x + dx) / span; i++) {
      const t = tile(p, i, j, step, v)
      if (t) result.push(t)
    }
  return result.sort((a, b) => a.distance - b.distance)
}

export function ancestor(p: Pyramid, t: ScanTile, step: number, v: View) {
  const span = p.size * step
  return tile(p, Math.floor(t.x / span), Math.floor(t.y / span), step, v)
}

// Draw one extra sample of the shared gutter. Rounding independently
// rotated rectangles to device pixels otherwise leaves hairline cracks.
export function drawTile(
  c: CanvasRenderingContext2D,
  p: Pyramid,
  t: ScanTile,
  source: ScanTile,
  img: HTMLImageElement,
) {
  const pad = t.step
  const size = p.size * t.step + 2 * pad
  const left = t.x - pad,
    top = t.y - pad
  c.drawImage(
    img,
    p.gutter + (left - source.x) / source.step,
    p.gutter + (top - source.y) / source.step,
    size / source.step,
    size / source.step,
    left,
    top,
    size,
    size,
  )
}
