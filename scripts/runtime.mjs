// Keep archival downloads intact. Split the browser's critical path at
// the first year that uses the municipal street network.
import { readFileSync, writeFileSync } from 'node:fs'
const read = (path) => JSON.parse(readFileSync('dist/' + path + '.json', 'utf8'))
const write = (path, value) => writeFileSync('dist/' + path + '.json', JSON.stringify(value))
const index = read('reference/index')
const planning = read('reference/planning')
const { parks } = planning
write('reference/later', { major: index.major, parks: parks.filter(([year]) => year >= 1855) })
write('reference/start', {
  index: { ...index, major: [] },
  planning: { ...planning, parks: parks.filter(([year]) => year < 1855) },
  years: parks.map(([year]) => year),
  crossings: read('reference/crossings'),
  review: { flags: read('reference/street-review').flags },
})
// The evidence tiles already supply the dated 1854 outlines.
const plate = read('plates/1854')
delete plate.buildings
write('plates/1854-base', plate)
const html = readFileSync('dist/index.html', 'utf8')
writeFileSync(
  'dist/index.html',
  html.replace(
    '<head>',
    '<head>\n    <link rel="preload" href="/reference/start.json?v=8" as="fetch" crossorigin />',
  ),
)
