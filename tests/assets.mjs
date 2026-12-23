import { readdir, readFile } from 'node:fs/promises'
import { strict as assert } from 'node:assert'
import { join, relative } from 'node:path'

let count = 0
async function check(dir) {
  for (const file of await readdir(dir, { withFileTypes: true })) {
    const path = join(dir, file.name)
    if (file.isDirectory()) await check(path)
    else if (file.name !== '_headers') {
      const route = path === 'dist/index.html' ? '' : relative('dist', path)
      const response = await fetch('http://127.0.0.1:4173/' + route)
      assert.equal(response.status, 200, path)
      const bytes = Buffer.from(await response.arrayBuffer())
      assert.ok(bytes.equals(await readFile(path)), 'Stale or missing asset ' + path)
      count++
    }
  }
}
await check('dist')
console.log('Verified ' + count + ' production files over HTTP.')
