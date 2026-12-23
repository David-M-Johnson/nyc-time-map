import { clamp, type View } from './map'

// Year, center in atlas coordinates, padded width and height in map units.
// Frame the developed blocks, not entire sheets (some include rural hinterland).
// Keep earlier coverage when a later edition covers only part of the city.
// The last frame fits the rotated five-borough outline in reference/planning.json.
const frames = [
  [1660, 643, 851, 565, 715],
  [1695, 688, 796, 675, 860],
  [1755, 834, 710, 1110, 1510],
  [1767, 990, 640, 1400, 1640],
  [1803, 1150, 470, 1810, 1990],
  [1817, 1490, -140, 2570, 3500],
  [1836, 1530, -75, 2900, 4500],
  [1850, 1790, -540, 3580, 5900],
  [1854, 1800, -640, 4000, 6450],
  [1886, 2700, -2100, 9300, 13700],
  [1898, 3250, -2700, 14900, 19400],
  [1947, 3130, 1525, 32600, 36900],
]

export function atlasFrame(
  year: number,
  viewport: { width: number; height: number; unit: number },
): View {
  const { width, height, unit } = viewport
  const fit = ([, x, y, w, h]: number[]) => ({
    x,
    y,
    z: clamp(Math.min(width / w, height / h) / unit, 0.025, 1.85),
  })
  const next = frames.findIndex(([date]) => date > year)
  if (next < 0) return fit(frames[frames.length - 1])
  if (!next) return fit(frames[0])
  const left = frames[next - 1],
    right = frames[next]
  const a = fit(left),
    b = fit(right)
  const t = (year - left[0]) / (right[0] - left[0])
  // Interpolate the visible span so the center and edges travel together.
  return { x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t, z: 1 / ((1 - t) / a.z + t / b.z) }
}
