// Each row of the evidence ledger is 20 bytes followed by int16 (x, y)
// pairs. Restore its exact byte layout, including the ordinal used to join
// the display mask. Coordinates wrap modulo 65536 in both directions.
export function restoreRows(buffer: ArrayBuffer) {
  const input = new Uint8Array(buffer, 4)
  const rows = new DataView(buffer).getUint32(0, true)
  const header = 20 * rows
  const points = (input.length - header) / 4
  const out = new Uint8Array(input.length)
  const view = new DataView(out.buffer)
  let i = 0,
    p = header
  for (let row = 0; row < rows; row++) {
    for (let j = 0; j < 20; j++) out[i + j] = input[j * rows + row]
    const n = view.getUint16(i + 6, true)
    i += 20
    let x = 0,
      y = 0
    for (let j = 0; j < n; j++, p++, i += 4) {
      x += input[p] | (input[p + 2 * points] << 8)
      y += input[p + points] | (input[p + 3 * points] << 8)
      view.setUint16(i, x, true)
      view.setUint16(i + 2, y, true)
    }
  }
  if (i !== out.length || p !== header + points) throw Error('Invalid evidence columns')
  return out.buffer
}

// A wide record has seven metadata bytes, a four-byte origin, then
// either byte offsets from that origin or additional int16 coordinates.
export function restoreBand(buffer: ArrayBuffer) {
  const b = new Uint8Array(buffer)
  const out = new Uint8Array(b.length)
  const view = new DataView(out.buffer)
  for (let i = 0; i < b.length;) {
    out.set(b.subarray(i, i + 16), i)
    const n = view.getUint32(i + 12, true)
    i += 16
    const start = i
    let tail = start + n * 11
    for (let row = 0; row < n; row++) {
      for (let k = 0; k < 11; k++) out[i + k] = b[start + k * n + row]
      const size = (view.getUint16(i + 5, true) - 1) * (out[i + 4] & 8 ? 2 : 4)
      i += 11
      for (let j = 0; j < size; j++) out[i++] = b[tail++]
    }
    if (i !== tail) throw Error('Invalid band length')
  }
  return out.buffer
}
