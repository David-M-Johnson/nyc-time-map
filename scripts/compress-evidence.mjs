// Retain raw tiles for development, older clients and source downloads.
import { mkdirSync, readdirSync, readFileSync, writeFileSync } from 'node:fs'
import { createHash } from 'node:crypto'
import { gzipSync } from 'node:zlib'
import { restoreRows } from '../src/columns.ts'
import { bandsFor } from './bands.mjs'

// Group repeated dates, IDs and flags by byte, then store short steps
// around each footprint. High bytes become long compressible runs.
function columns(data) {
  let rows = 0
  for (let i = 0; i < data.length; rows++) i += 20 + 4 * data.readUInt16LE(i + 6)
  const header = 20 * rows
  const points = (data.length - header) / 4
  const buffer = new ArrayBuffer(data.length + 4)
  new DataView(buffer).setUint32(0, rows, true)
  const out = new Uint8Array(buffer, 4)
  let i = 0,
    p = header
  for (let row = 0; row < rows; row++) {
    for (let j = 0; j < 20; j++) out[j * rows + row] = data[i + j]
    const n = data.readUInt16LE(i + 6)
    i += 20
    let x = 0,
      y = 0
    for (let j = 0; j < n; j++, p++, i += 4) {
      const nextX = data.readInt16LE(i),
        nextY = data.readInt16LE(i + 2)
      const dx = nextX - x,
        dy = nextY - y
      out[p] = dx
      out[p + points] = dy
      out[p + 2 * points] = dx >> 8
      out[p + 3 * points] = dy >> 8
      x = nextX
      y = nextY
    }
  }
  if (!Buffer.from(restoreRows(buffer)).equals(data)) throw Error('Evidence round trip failed')
  return new Uint8Array(buffer)
}

const root = 'dist/evidence'
const detail = root + '/detail'
mkdirSync(detail, { recursive: true })
const names = {},
  bands = {}
let before = 0,
  after = 0
for (const dir of [root, root + '/wide']) {
  for (const name of readdirSync(dir)) {
    if (!name.endsWith('.bin')) continue
    const path = dir + '/' + name
    const data = readFileSync(path)
    const original = gzipSync(data)
    writeFileSync(path + '.packed', original)
    if (dir !== root) bands[name.slice(0, -4)] = bandsFor(data, detail)
    if (dir !== root || !/^-?\d+_-?\d+\.bin$/.test(name)) continue
    const packed = gzipSync(columns(data))
    const key = name.slice(0, -4)
    const hash = createHash('sha256').update(packed).digest('hex').slice(0, 16)
    names[key] = key + '-' + hash + '.bin'
    writeFileSync(detail + '/' + names[key] + '.packed', packed)
    before += original.length
    after += packed.length
  }
}
const index = JSON.parse(readFileSync(root + '/index.json'))
if (Object.keys(index.bounds).some((key) => !names[key])) throw Error('Missing detail tile')
// The visibility mask is indexed by row within each detail tile. Publish its
// identity with those tiles so a cached mask cannot undo a new clearance.
const displayVersion = createHash('sha256').update(readFileSync(root + '/display.bin')).digest('hex').slice(0, 16)
writeFileSync(detail + '/index.json', JSON.stringify({ ...index, names, bands, displayVersion }))
console.log('Verified', Object.keys(names).length, 'lossless tiles.', before, 'bytes to', after)
