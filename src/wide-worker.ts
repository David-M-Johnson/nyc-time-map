import { unpack, seedRaster } from './footprints'
import { restoreBand } from './columns'

self.onmessage = ({ data: { id, buffer, band, target } }) => {
  try {
    const raw = band ? restoreBand(buffer) : buffer
    const patches = unpack(raw)
    const transfer = [raw]
    const { scale, tick, x, y, w, h } = target
    for (const p of patches) {
      transfer.push(p.events.buffer)
      const left = p.x + p.tx,
        top = p.y + p.ty
      if (
        left > x + w ||
        left + p.w < x - w ||
        top > y + h ||
        top + p.h < y - h ||
        p.events[0] >= (tick + 1) * 2 ** 32 ||
        (p.volume && p.events[p.events.length - 1] < (tick + 1) * 2 ** 32)
      )
        continue
      const s = (p.seed = seedRaster(p, tick, scale))
      transfer.push(s.image.data.buffer, s.sums.buffer)
    }
    self.postMessage({ id, patches }, { transfer })
  } catch {
    self.postMessage({ id, buffer }, { transfer: [buffer] })
  }
}
