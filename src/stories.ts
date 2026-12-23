import landmarks from '../data/landmark-years.json'
import { sheets, boroughName } from './sheets'
import { shown } from './region'
import { describe, showMatch, type Roof } from './region'

const siteDates: Record<string, (string | number)[]> = landmarks

type Library = [name: string, address: string, use: string, material: string, earlier?: number]
type City = [
  name: string,
  address: string,
  landuse: number,
  buildings: number,
  code: string,
  landmark?: string,
  street?: string,
  original?: string,
  credit?: string,
  type?: string,
  date?: string,
  style?: string,
  comparison?: { LPC?: number; PLUTO?: number; lotYear?: number },
]
const uses = [
  '',
  'One- or two-family housing',
  'Apartments in a walk-up building',
  'Apartments in an elevator building',
  'Homes and businesses',
  'Commercial or office space',
  'Industrial or manufacturing space',
  'Transportation or utilities',
  'Public facilities or institutions',
  'Open space or recreation',
  'Parking',
  'Vacant land',
]
const classes: Record<string, string> = {
  A: 'One-family home',
  B: 'Two-family home',
  C: 'Walk-up apartments',
  D: 'Elevator apartments',
  E: 'Warehouse',
  F: 'Factory or industrial building',
  G: 'Garage or parking',
  H: 'Hotel',
  I: 'Health care',
  J: 'Theater',
  K: 'Stores',
  L: 'Loft building',
  M: 'Place of worship',
  O: 'Offices',
  S: 'Homes and businesses',
  W: 'Education',
}
const historicUses: Record<string, string> = {
  Residential: 'Housing',
  'Mixed Commercial Residential': 'Homes and businesses',
  Commercial: 'Business',
  Educational: 'Education',
  Worship: 'Place of worship',
  Transport: 'Transportation',
  Industrial: 'Industry',
  Manufactory: 'Manufacturing',
  Foundary: 'Foundry',
  Health: 'Health care',
}
const credits: Record<number, [string, string, string, string]> = {
  1015862: [
    'Shreve, Lamb & Harmon Associates',
    'Starrett Bros. & Eken',
    'Empire State, Inc.',
    'https://www.esbnyc.com/about/history',
  ],
  1087167: [
    'Cass Gilbert',
    'Thompson-Starrett',
    '',
    'https://old.skyscraper.org/EXHIBITIONS/WOOLWORTH/casec_construction.php',
  ],
  1036156: ['William Van Alen', '', '', 'https://www.skyscrapercenter.com/pdf/complex/422'],
}
// The LPC combines these roles. Split only fully labelled entries, keeping
// uncertainty and any more complicated credit exactly as transcribed.
function professions(credit: string, fact: (label: string, value: string) => void) {
  const parts = credit.split(/(?<=\))[,;] +/)
  const matches = parts.map((value) =>
    value.match(
      /^([^()]+) \((arch\.?|architect|bldr|builders?|architect, builder|mason|carpenter|engineer)\)$/i,
    ),
  )
  if (matches.some((item) => !item)) {
    fact('Architect or builder', credit)
    return
  }
  for (const item of matches) {
    const [, name, role] = item!
    const label = /^architect, builder$/i.test(role)
      ? 'Architect and builder'
      : /^arch/i.test(role)
        ? 'Architect'
        : /^b/i.test(role)
          ? 'Builder'
          : role[0].toUpperCase() + role.slice(1)
    fact(label, name)
  }
}
const cache = new Map<string, Promise<Record<number, City | Library>>>()
async function lookup(r: Roof) {
  if (r.kind === 3 || (r.kind === 2 && !r.ref)) return
  const id = r.kind === 1 ? r.id : r.ref
  const key = r.kind === 1 ? 'library-' + (id % 64) : 'city-' + (id % 256)
  let data = cache.get(key)
  if (!data) {
    data = fetch('/stories/' + key + '.json?v=8').then((res) => {
      if (!res.ok) throw Error('Building records unavailable')
      return res.json()
    })
    if (cache.size >= 14) cache.delete(cache.keys().next().value!)
    cache.set(key, data)
  }
  try {
    return (await data)[id]
  } catch (error) {
    cache.delete(key)
    throw error
  }
}
function element<K extends keyof HTMLElementTagNameMap>(tag: K, text = '') {
  const el = document.createElement(tag)
  el.textContent = text
  return el
}
function link(title: string, url: string) {
  const a = element('a', title)
  a.href = url
  a.target = '_blank'
  a.rel = 'noopener'
  return a
}
function record(r: Roof, time: number) {
  const article = element('article')
  article.className = 'building'
  if (r.reason === 11 && r.ref === 1083810) {
    article.append(
      element('h3', 'Metropolitan Museum of Art'),
      element('p', 'Fifth Avenue at East 82nd Street'),
      element(
        'p',
        'The museum opened here in 1880 in a building by Calvert Vaux and Jacob Wrey Mould.' +
          (time >= 1902 ? ' The Fifth Avenue entrance hall opened in 1902.' : ''),
      ),
      element(
        'p',
        r.kind === 5
          ? 'The outline estimates the size of the museum after the ' +
              r.year +
              ' phase. The drawing follows the museum’s wing plan.'
          : 'The city outline represents the expanded museum from 1990 onward. Later alterations are not dated separately.',
      ),
      link('Wing plan and construction dates', String(siteDates[r.ref][2])),
    )
    return article
  }
  if (r.kind === 4) {
    const sheet = sheets.get(r.ref)
    article.append(
      element('h3', 'Buildings mapped in ' + r.year),
      element(
        'p',
        'The colored mark on this property atlas may cover several attached buildings. It suggests buildings were mapped here by ' +
          r.year +
          '. The mark alone does not identify the builder, use or construction year.',
      ),
    )
    if (sheet) {
      const details = element('details')
      details.append(
        element('summary', 'Original sheet and alignment'),
        element('p', boroughName(sheet) + ' · ' + sheet.title),
        element(
          'p',
          'Median difference at the registration points was ' +
            sheet.medianFitMetres +
            ' m. The position of an individual wall can differ by more.',
        ),
        link('Open the registered sheet', '/originals/atlas/' + sheet.id + '.webp'),
        document.createTextNode(' · '),
        link('NYPL record', sheet.url),
      )
      article.append(details)
    }
    return article
  }
  const profile = element('div')
  profile.setAttribute('aria-live', 'polite')
  const evidence = element('details')
  // Only numeric record fields enter this template. Transcribed text always uses textContent.
  evidence.innerHTML = '<summary>Sources and matching evidence</summary>' + describe(r, time)
  evidence.querySelectorAll<HTMLElement>('[data-match]').forEach(showMatch)
  article.append(profile, evidence)
  const sources = element('p')
  evidence.append(sources)
  function cite(title: string, url: string) {
    if (sources.childElementCount) sources.append(' · ')
    sources.append(link(title, url))
  }
  function display(data?: Library | City, failed = false) {
    const historical = r.kind === 1
    let title = historical
      ? 'Building mapped in ' + r.year
      : r.kind === 3
        ? 'Former building'
        : 'Building in the city inventory'
    let address = '',
      note = ''
    const facts = element('dl')
    function fact(label: string, value?: string) {
      if (value) facts.append(element('dt', label), element('dd', value))
    }
    if (historical) {
      const [name, street, use, material, earlier] = (data ?? []) as Library
      const observed = earlier ? '1852–54' : r.year
      title = name || street || title
      if (name) address = street
      if (earlier) {
        note =
          'These details come from a matching site in the 1852–54 Perris atlas. The occupant may have changed by ' +
          r.year +
          '.'
        sources.append('Earlier NYPL record ' + earlier + '. ')
      } else if (time >= r.year + 4 && shown(r, time))
        note =
          'The last map observation here is from ' +
          r.year +
          '. We don’t know how long the building survived.'
      fact('Use in ' + observed, historicUses[use] || use)
      fact('Construction', material ? material[0].toUpperCase() + material.slice(1) : '')
      if (!earlier && r.year > 1854 && name) fact('Mapped in', String(r.year))
      if (!name && !use && !material)
        note =
          'The map shows the outline but gives no confirmed use or builder.' +
          (note ? ' ' + note : '')
      if (name || use || material) fact('Builder', 'Not identified in these records')
      if (r.year <= 1854)
        cite('Perris footprints', 'https://github.com/nypl-spacetime/etl-perris-atlas-footprints')
      else
        cite('NYPL Building Inspector', 'https://github.com/nypl-spacetime/etl-building-inspector')
    } else {
      const [
        name,
        street,
        landuse,
        count,
        code,
        landmark,
        designation,
        original,
        credit,
        type,
        date,
        style,
        comparison,
      ] = (data ?? []) as City
      const property = designation || street
      title = landmark || name || property || title
      if (landmark || name) address = property
      if (!designation && street && count > 1) {
        title = landmark || name || 'Building on a shared lot'
        address = 'Lot address · ' + street
      }
      const roles = credits[r.ref]
      const competing = comparison?.LPC || comparison?.PLUTO
      fact(
        competing ? 'Shown from' : r.reason === 11 ? 'At this site' : 'Built',
        competing || r.reason === 11
          ? String(Math.floor(r.start))
          : r.reason === 9
            ? 'Around ' + (comparison?.lotYear ?? Math.floor(r.start))
            : r.reason === 8 && !date
              ? String(r.start)
              : date?.replace(/(\d) - (\d)/g, '$1–$2') ||
                (r.year ? (r.year < 2018 ? 'Around ' : '') + r.year : 'Date unknown'),
      )
      if (r.kind === 3) fact('Demolished', String(r.end))
      fact('Original use', original === 'Commercial, offices' ? 'Offices' : original || type)
      if (landuse) {
        const use = count === 1 && landuse !== 4 && landuse !== 11 ? classes[code[0]] : undefined
        fact('Lot use today', use || uses[landuse])
        if (count > 1)
          note =
            'The city lists ' +
            count.toLocaleString('en-US') +
            ' buildings on this lot. Its current use may differ from this building’s use.'
        else if (time < 2026)
          note =
            'Today’s lot records may differ from how this building was used in ' +
            Math.floor(time) +
            '.'
      }
      if (r.year && time < r.year && r.kind === 2 && r.reason !== 8)
        note =
          'The city reports a later construction year. The outline appears early because the date is approximate. ' +
          note
      fact('Style', style)
      if (roles) {
        fact('Architect', roles[0])
        fact('Builder', roles[1] || 'Not identified in these records')
        fact('Developer', roles[2])
        if (roles[3]) cite('Building history', roles[3])
      } else if (credit) professions(credit, fact)
      else if (!landuse && !original)
        note = 'The city records give no confirmed use or builder for this outline.'
      else fact('Builder', 'Not identified in these records')
      if (competing) {
        const other = [
          comparison?.LPC && 'the Landmarks Commission gives ' + comparison.LPC,
          comparison?.PLUTO && 'the tax lot lists ' + comparison.PLUTO,
        ]
          .filter(Boolean)
          .join(' and ')
        note =
          'The dates disagree. ' +
          (r.year ? 'The city footprint lists ' + r.year + ', while ' : 'For this site, ') +
          other +
          '. The records may describe different structures or alterations.'
      }
      if (landmark || designation || date || comparison?.LPC || r.reason === 8)
        cite('Landmarks Commission', 'https://data.cityofnewyork.us/d/gpmc-yuvp')
      if (street || landuse || comparison?.PLUTO || r.reason === 9)
        cite('NYC tax lots', 'https://data.cityofnewyork.us/d/64uk-42ks')
      if (code) cite('Property classes', 'https://www.nyc.gov/assets/finance/jump/hlpbldgcode.html')
      cite(
        'City building records',
        'https://data.cityofnewyork.us/d/' + (r.kind === 3 ? 'ipkp-snf6' : '5zhs-2jue'),
      )
    }
    if (r.reason === 11 && siteDates[r.ref]) {
      const [year, place, url] = siteDates[r.ref]
      title = String(place)
      note = 'This site is shown from ' + year + '. Later renovations may have changed its outline.'
      cite('Site history', String(url))
    }
    if (r.reason === 10)
      note = 'Recorded by ' + r.start + '. The building may predate that city record. ' + note
    if (r.reason === 9)
      note = 'This date is estimated from the only building listed on the tax lot. ' + note
    if (r.reason >= 4 && r.reason <= 7) {
      const avenue = r.reason === 4 || r.reason === 6 ? 'Seventh Avenue South' : 'Sixth Avenue'
      note =
        r.reason < 6
          ? 'The ' +
            avenue +
            ' extension cut across this outline by ' +
            r.end +
            '. Some buildings lost only part of their frontage.'
          : 'This facade follows the ' +
            avenue +
            ' extension. Its shape before the street work is uncertain.'
      cite(
        'Street history',
        'https://media.villagepreservation.org/wp-content/uploads/2020/03/15123045/Greenwich-Village-Historic-District-Extension-II-Designation-Report.pdf#page=19',
      )
    }
    profile.replaceChildren(element('h3', title))
    if (address) profile.append(element('p', address))
    if (facts.childElementCount) profile.append(facts)
    if (failed || note)
      profile.append(
        element(
          'p',
          failed
            ? 'The extra building details could not load. The map evidence is still available below.'
            : note,
        ),
      )
  }
  profile.append(element('p', 'Looking up this building…'))
  lookup(r).then(
    (data) => display(data),
    () => display(undefined, true),
  )
  return article
}
export function showBuildings(body: HTMLElement, rows: Roof[], time: number) {
  const live = rows.filter((r) => shown(r, time)).slice(0, 1)
  const past = rows
    .filter((r) => r !== live[0] && !(r.kind === 5 && live[0]?.ref === r.ref))
    .sort((a, b) => b.end - a.end)
  body.replaceChildren(...live.map((r) => record(r, time)))
  if (past.length) {
    const history = element('details')
    history.className = 'earlier'
    history.open = !live.length
    history.append(
      element('summary', 'Earlier outlines and other records (' + past.length + ')'),
      ...past.map((r) => record(r, time)),
    )
    body.append(history)
  }
}
