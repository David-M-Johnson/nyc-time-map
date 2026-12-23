// Preserve draw order while splitting each large borough file into short
// runs of neighboring patches. Skip runs outside the viewport altogether.
import { gzipSync } from 'node:zlib'
import { createHash } from 'node:crypto'
import { writeFileSync } from 'node:fs'
import { restoreBand } from '../src/columns.ts'

export function bandsFor(data, directory) {
  const result = []
  const parts = []
  let from = 0,
    length = 0,
    l,
    t,
    r,
    b,
    first,
    column
  function flush() {
    if (!parts.length) return
    const bytes = Buffer.concat(parts)
    const buffer = bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.length)
    if (!Buffer.from(restoreBand(buffer)).equals(data.subarray(from, from + bytes.length)))
      throw Error('Wide evidence round trip failed')
    const packed = gzipSync(bytes)
    const hash = createHash('sha256').update(packed).digest('hex').slice(0, 16)
    const name = 'band-' + hash
    writeFileSync(directory + '/' + name + '.bin.packed', packed)
    result.push([name, first, l, t, r, b])
    from += bytes.length
    length = parts.length = 0
  }
  for (let i = 0; i < data.length;) {
    const x = data.readInt16LE(i) * 1024,
      y = data.readInt16LE(i + 2) * 1024
    const n = data.readUInt32LE(i + 12)
    if (column !== x || length + n > 16000 || parts.length >= 6) flush()
    if (!parts.length) {
      column = x
      first = l = t = Infinity
      r = b = -Infinity
    }
    length += n
    l = Math.min(l, x + Math.floor(data.readInt16LE(i + 4) / 10) - 4)
    t = Math.min(t, y + Math.floor(data.readInt16LE(i + 6) / 10) - 4)
    r = Math.max(r, x + Math.ceil(data.readInt16LE(i + 8) / 10) + 4)
    b = Math.max(b, y + Math.ceil(data.readInt16LE(i + 10) / 10) + 4)
    const cols = Buffer.alloc(16 + 11 * n),
      rest = []
    data.copy(cols, 0, i, i + 16)
    i += 16
    for (let row = 0; row < n; row++) {
      const size = (data.readUInt16LE(i + 5) - 1) * (data[i + 4] & 8 ? 2 : 4)
      first = Math.min(first, data.readUInt16LE(i), data[i + 4] & 16 ? 20260 : Infinity)
      for (let k = 0; k < 11; k++) cols[16 + k * n + row] = data[i + k]
      i += 11
      rest.push(data.subarray(i, i + size))
      i += size
    }
    parts.push(cols, Buffer.concat(rest))
  }
  flush()
  return result
}
