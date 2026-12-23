import { aerialWater, type Survey } from './modern'
import './style.css'
import { atlasFrame } from './framing'
import { rewind } from './rewind'
import { sheetAt, loadSheets, boroughName } from './sheets'
import { Reference, streetTransition } from './reference'
import { Geography } from './region'
import { Mosaic, loadEdition, type Collection, type Edition } from './mosaic'
import { showBuildings } from './stories'
import { createTimeline, yearToIndex, indexToYear } from './timeline'
import {
  Engraver,
  co,
  si,
  boroughs,
  loadPlate,
  scanPlate,
  streetsAt,
  clamp,
  origin,
  restrict,
  unrotate,
  type View,
  type Drawing,
} from './map'

interface Source {
  year: number
  title: string
  institution: string
  url: string
  cartographer: string
  limitations: string
  rights: string
  sourceImage: boolean
  related?: string[][]
  perrisSheets?: Record<number, { url: string }>
  intermediate?: Source[]
}
const get = <T extends HTMLElement = HTMLElement>(s: string) => document.querySelector<T>(s)!
const main = get('main'),
  map = get('#map'),
  year = get('#year'),
  notice = get('#notice'),
  retry = get('#retry')
const original = get<HTMLAnchorElement>('#original'),
  caption = get('#caption')
const canvas = get<HTMLCanvasElement>('#atlas')
const dialog = get<HTMLDialogElement>('dialog')
const motion = matchMedia('(prefers-reduced-motion: reduce)')
const engine = new Engraver(canvas)
const params = new URLSearchParams(location.search)
function param(key: string, fallback: number) {
  const raw = params.get(key)?.trim()
  return raw && Number.isFinite(+raw) ? +raw : fallback
}
const home = () => ({ ...origin, ...(innerWidth / innerHeight < 0.96 ? { x: 728, y: 618 } : {}) })
const landing = !['year', 'original', 'lon', 'lat', 'zoom', 'area'].some((k) => params.has(k))
const intro = landing ? rewind(year, motion) : undefined
let following =
  param('year', 1660) === 1660 && !['lon', 'lat', 'zoom', 'area'].some((k) => params.has(k))
const startView = following ? atlasFrame(1660, engine) : home()
let view = restrict({
  x: 700 + (param('lon', -74.01 + (startView.x - 700) / 57392) + 74.01) * 57392,
  y: 770 - (param('lat', 40.707 - (startView.y - 770) / 75520.8) - 40.707) * 75520.8,
  z: param('zoom', startView.z),
})
const roofs = get<HTMLCanvasElement>('#evidence')
const ctx = roofs.getContext('2d')!
const labelCanvas = get<HTMLCanvasElement>('#labels')
const lettering = labelCanvas.getContext('2d')!
const reconstruction = get<HTMLButtonElement>('#reconstruction')
let area = 0
let preferOriginal = params.get('original') === '1'
const survey = get<HTMLSelectElement>('#survey')
const collection = get<HTMLSelectElement>('#collection')
const requestedCollection = params.get('collection')
let selection: Collection = requestedCollection === 'regional' || requestedCollection === 'district'
  ? requestedCollection : 'local'
collection.onchange = () => {
  selection = collection.value as Collection
  void choose(playing ? wanted : active, playing)
}
const sheets = get<HTMLButtonElement>('#sheets')
let showSheets = params.get('sheets') === '1'
sheets.onclick = () => {
  showSheets = !showSheets
  void choose(playing ? wanted : active, playing)
}
let choice: Survey =
  params.get('survey') === 'satellite'
    ? 'satellite'
    : params.get('survey') === 'topo'
      ? 'topo'
      : 'aerial'
survey.onchange = () => {
  choice = survey.value as Survey
  void choose(playing ? wanted : active, playing)
}
const geo = new Geography(engine, requestRender)
const mosaic = new Mosaic(engine, requestRender)
const reference = new Reference(engine, get<HTMLCanvasElement>('#reference'), requestRender)
let lastReference = ''
type Layer = {
  drawing: Drawing
  edition?: Edition
}
let lower: Layer | undefined
let originalMode = false,
  source: Source
let data: Source[] = [],
  years: number[] = [],
  active = 1660,
  wanted = active
let timeline: ReturnType<typeof createTimeline>
let playing = false,
  job = 0,
  frame = 0,
  preload = 0,
  urlTimer = 0,
  playFrame = 0,
  wheelFrame = 0
let lastInfo = ''
let lastBase = '',
  lastTime = 0,
  wheelTarget = 0
function requestRender() {
  if (!frame) frame = requestAnimationFrame(render)
}
function updateURL() {
  const state = new URLSearchParams({
    year: String(+active.toFixed(3)),
    lon: (-74.01 + (view.x - 700) / 57392).toFixed(6),
    lat: (40.707 - (view.y - 770) / 75520.8).toFixed(6),
    zoom: view.z.toFixed(3),
    area: String(area),
  })
  state.set('original', preferOriginal ? '1' : '0')
  if (selection !== 'local') state.set('collection', selection)
  if (showSheets) state.set('sheets', '1')
  if (choice !== 'aerial') state.set('survey', choice)
  history.replaceState(null, '', '?' + state)
}
function share() {
  clearTimeout(urlTimer)
  // Commit a complete pan or pinch on release, never an intermediate pointer position.
  if (pointers.size) return
  if (performance.now() - lastTime > 150) {
    lastTime = performance.now()
    updateURL()
  } else urlTimer = window.setTimeout(updateURL, 155)
}
const distances = [
  10, 20, 25, 50, 100, 200, 250, 500, 1000, 1500, 2000, 2500, 4000, 5280, 10560, 15840, 26400,
  52800, 105600, 264000,
].reverse()
const scaleElement = get('#scale')
const distanceLabel = get('#distance')
function scaleBar() {
  const pixelsPerFoot = engine.unit * view.z * 0.68 * 0.3048
  const available = clamp(engine.width * 0.36, 120, 180)
  const feet = distances.find((n) => n * pixelsPerFoot <= available) ?? 10
  scaleElement.style.setProperty('--length', feet * pixelsPerFoot + 'px')
  if (scaleElement.dataset.step === String(feet)) return
  scaleElement.dataset.step = String(feet)
  const miles = feet >= 5280
  const value = (miles ? feet / 5280 : feet).toLocaleString('en-US')
  distanceLabel.textContent = value + (miles ? ' mi' : ' ft')
  scaleElement.setAttribute(
    'aria-label',
    'Map scale, ' + value + (miles ? (feet === 5280 ? ' mile' : ' miles') : ' feet'),
  )
}
// Keep a margin around all three layers during a gesture. The backing
// stores never resize. A larger logical viewport at a lower pixel ratio
// gives the compositor room to pan without rasterizing every street again.
const layers = [reference.canvas, canvas, roofs]
const margin = 1.36
let anchor: View | undefined
let settle = 0
let stableDetail = false
function endGesture() {
  clearTimeout(settle)
  settle = 0
  if (anchor) requestRender()
}
function render() {
  frame = 0
  if (!lower) return
  const { width, height, ratio, unit } = engine
  if (!settle) {
    if (anchor) {
      anchor = undefined
      for (const layer of layers) layer.style.transform = ''
      lastReference = lastBase = ''
    }
    paint()
    return
  }
  scaleBar()
  if (anchor) {
    const k = (margin * view.z) / anchor.z
    const dx = (anchor.x - view.x) * unit * view.z
    const dy = (anchor.y - view.y) * unit * view.z
    const x = co * dx - si * dy
    const y = si * dx + co * dy
    // Only reuse pixels while the entire visible rectangle is covered.
    if (k < 1.68 && 2 * Math.abs(x) <= width * (k - 1) && 2 * Math.abs(y) <= height * (k - 1)) {
      for (const layer of layers) layer.style.transform = `translate3d(${x}px,${y}px,0) scale(${k})`
      paintLabels()
      return
    }
  }
  anchor = view
  for (const layer of layers) layer.style.transform = `scale(${margin})`
  engine.width = width * margin
  engine.height = height * margin
  engine.ratio = ratio / margin
  lastReference = lastBase = ''
  try {
    paint()
  } finally {
    Object.assign(engine, { width, height, ratio })
    roofs.dataset.ready = 'false'
  }
  paintLabels()
}

// Map pixels are overscanned and scaled during gestures. Project lettering
// into the real viewport on every frame, including cached map frames.
function paintLabels() {
  if (!lower) return
  const { width, height, ratio, unit } = engine
  lettering.setTransform(ratio, 0, 0, ratio, 0, 0)
  lettering.clearRect(0, 0, width, height)
  lettering.lineJoin = 'round'
  if (originalMode) return
  const drawing = lower.drawing
  const scale = unit * view.z
  const spans = reference.crossingLabels(scale, active)
  const boxes = engine.labels(drawing, view, scale, lettering, active, spans)
  const names = drawing.data.labels.map((row) => row[0])
  const streets = streetsAt(drawing, active)
  if (streets) names.push(streets.label[0])
  reference.annotate(lettering, view, boxes, names, active)
}
function paint() {
  if (!lower) return
  const displayYear = String(Math.floor(active))
  if (year.textContent !== displayYear) year.textContent = displayYear
  const tight = engine.width < 960 || engine.width / engine.height < 1.44
  const moved =
    view.z > 1.12 ||
    view.z < 0.94 ||
    Math.abs(view.x - home().x) > 78 ||
    Math.abs(view.y - home().y) > 100
  main.classList.toggle('backed', active >= 1854 || tight)
  main.classList.toggle('over', tight || moved || active > 1854)
  main.classList.toggle('original', originalMode)
  sheets.hidden = !originalMode || !!lower.edition?.mode
  sheets.setAttribute('aria-pressed', String(lower.edition?.joined === false))
  const regional = active >= 1776 && active < 1898
  const district = (active >= 1852 && active < 1898) || (active >= 1907 && active < 1947)
  collection.hidden = !originalMode || !lower.edition?.joined || !(regional || district)
  collection.options[1].disabled = !regional
  collection.options[2].disabled = !district
  collection.value = lower.edition?.middle ? 'district' : lower.edition?.city ? 'regional' : 'local'
  survey.hidden = !originalMode || !lower.edition?.mode
  survey.options[2].disabled = active < 2012
  if (survey.options[2].text !== (active < 2012 ? 'USGS maps from 2012' : 'USGS topographic maps'))
    survey.options[2].text = active < 2012 ? 'USGS maps from 2012' : 'USGS topographic maps'
  survey.value = lower.edition?.mode ?? choice
  if (!settle) scaleBar()
  const era = reference.era(active)
  const phase = Math.floor(active * 24)
  const cameraKey = [
    view.x,
    view.y,
    view.z,
    reference.revision,
    era,
    lower.drawing.data.year,
    streetTransition(active) ? phase : 0,
  ].join('/')
  const sameReference = lastReference === cameraKey
  if (!originalMode && !sameReference) {
    reference.render(view, active, lower.drawing.data.year)
    lastReference = cameraKey
  }
  const streets = streetsAt(lower.drawing, active)
  const key = [
    lower.drawing.data.year,
    streets?.year,
    active < 1898 ? era : 0,
    active >= 1676,
    active >= 1699,
    active >= 1812,
    active >= 1852 && active < 1856 ? phase : 0,
    originalMode,
    lower.edition?.joined,
    lower.edition?.mode,
    lower.edition?.year,
    lower.edition?.city?.sheet.id,
    !!lower.edition?.middle,
    view.x,
    view.y,
    view.z,
    originalMode ? mosaic.revision : 0,
  ].join('/')
  if (
    playing &&
    stableDetail &&
    !originalMode &&
    !settle &&
    sameReference &&
    lastBase === key &&
    geo.canHold(active)
  ) {
    geo.time = active
    main.dataset.observation = String(+active.toFixed(3))
    roofs.dataset.ready = 'true'
    return
  }
  if (lastBase !== key) {
    const l = lower
    const coast = reference.coastline(active, l.drawing.data.year)
    if (l.edition) mosaic.beforeRender(l.edition)
    engine.render(
      l.drawing,
      view,
      reference.clip,
      coast,
      active,
      l.edition ? (c) => mosaic.paint(c, view, l.edition!, coast, reference.clip, reference.crossings) : undefined,
      (c) => reference.paintParks(c, active),
      active >= 1886 && active < 1947 ? reference.waterfront : undefined,
      l.edition?.mode === 'aerial' ? aerialWater : undefined,
    )
    lastBase = key
  }
  canvas.style.opacity = String(originalMode || active < 1947 ? 1 : 0.78)
  const r = engine.ratio
  ctx.setTransform(r, 0, 0, r, 0, 0)
  ctx.clearRect(0, 0, engine.width, engine.height)
  ctx.lineJoin = 'round'
  if (!originalMode) {
    geo.overlay(
      ctx,
      view,
      active,
      reference.clip,
      lower.drawing.allowed,
      active < 1947 ? reference.coastline(active, lower.drawing.data.year) : undefined,
      settle ? margin : 1,
    )
  }
  const info = [
    source.year,
    streets?.year,
    currentSheet()?.id,
    reference.district.center?.[0],
    earlierSource()?.year,
    originalMode ? mosaic.selected?.sheet.id : undefined,
    originalMode ? mosaic.visible.length : undefined,
    originalMode ? mosaic.summary : undefined,
    originalMode ? lower.edition?.year : undefined,
    active >= 1851 && active < 1856 ? Math.floor(active) : 0,
    area,
    active < 1826 && view.z < 0.75,
    era,
    active >= 1676,
    active >= 1699,
    originalMode,
    geo.wide,
    gridInView(),
    streetTransition(active),
  ].join('/')
  if (lastInfo !== info) {
    originalLink(!!streets?.planned)
    lastInfo = info
  }
  if (!originalMode) reference.drawCrossings(ctx, view, active)
  if (!settle) paintLabels()
  // Commit the observation only once the matching plate has been painted.
  // A resolved fetch can otherwise expose a new date over the previous map.
  const observation = String(+active.toFixed(3))
  if (main.dataset.observation !== observation) main.dataset.observation = observation
  roofs.dataset.crossings = originalMode
    ? ''
    : reference.crossings
        .filter((row) => active >= row.year)
        .map((row) => row.name)
        .join('|')
  roofs.dataset.count = String(originalMode ? 0 : geo.count + geo.wideCount)
  roofs.dataset.layer = originalMode ? 'original' : geo.wide ? 'wide' : 'detail'
  roofs.dataset.sheets = originalMode ? mosaic.visible.map((p) => p.sheet.id).join(' ') : ''
  const failed = originalMode ? mosaic.failed : geo.failed.size + reference.failed.size > 0
  roofs.dataset.ready = String(
    originalMode
      ? mosaic.ready
      : !geo.pending.size && !reference.pending.size && !geo.refining && !failed,
  )
  stableDetail = !originalMode && !geo.wide && !settle && roofs.dataset.ready === 'true'
  if (failed) {
    notice.textContent = 'Some map details could not load.'
    retry.hidden = false
    retry.onclick = () => {
      geo.failed.clear()
      reference.failed.clear()
      reference.revision++
      mosaic.retry()
      notice.textContent = ''
      retry.hidden = true
      requestRender()
    }
  } else if (notice.textContent === 'Some map details could not load.') {
    notice.textContent = ''
    retry.hidden = true
  }
}
function yearView(year: number) {
  if (!following || year === active) return view
  const previous = atlasFrame(active, engine)
  const next = atlasFrame(year, engine)
  // Preserve any manual pan relative to the moving center.
  return restrict({ ...next, x: next.x + (view.x - previous.x), y: next.y + (view.y - previous.y) })
}
function move(next: View, preset = false) {
  if (preset || next.z !== view.z) following = false
  if (originalMode) mosaic.focus(view)
  const scale = engine.unit * next.z
  // City overviews already reuse GPU tiles, and closeups have few paths.
  if (preset || (!originalMode && (scale < 0.165 || scale > 1.5))) endGesture()
  else if (lower && !playing) {
    clearTimeout(settle)
    settle = window.setTimeout(endGesture, 72)
  }
  view = restrict(next)
  if (!preset && reference.regions.length) area = reference.areaAt(view)
  if (!saveData && !originalMode && active >= 1855 && !preset) reference.predict(view)
  roofs.dataset.ready = 'false'
  requestRender()
  if (lower) share()
}
function pause(selection = active) {
  if (playing && stableDetail) requestRender()
  playing = false
  cancelAnimationFrame(playFrame)
  cancelAnimationFrame(wheelFrame)
  wheelFrame = 0
  timeline?.update(selection, false)
}
function step(dir: number) {
  if (!years.length) return
  const i = yearToIndex(wanted, years)
  choose(years[clamp(dir > 0 ? Math.floor(i) + 1 : Math.ceil(i) - 1, 0, years.length - 1)])
}
function togglePlay() {
  if (playing) {
    pause()
    share()
    return
  }
  if (!lower) return
  pause()
  playing = true
  timeline.update(active, true)
  let last = performance.now()
  async function tick(now: number) {
    if (!playing) return
    const elapsed = clamp(now - last, 0, 220)
    last = now
    const t = indexToYear(
      yearToIndex(active, years) + elapsed / (motion.matches ? 6500 : 4400),
      years,
    )
    await choose(t, true)
    if (!playing) return
    if (active >= years.at(-1)!) {
      pause()
      share()
      return
    }
    playFrame = requestAnimationFrame(tick)
  }
  if (active === years.at(-1)) {
    void choose(active === years.at(-1) ? years[0] : active, true).then(() => {
      if (playing) playFrame = requestAnimationFrame(tick)
    })
  } else playFrame = requestAnimationFrame(tick)
}
function gridInView() {
  const scale = engine.unit * view.z
  const north = view.y - (engine.height + 0.106 * engine.width) / (2 * scale)
  const west = view.x - (engine.width + 0.106 * engine.height) / (2 * scale)
  const east = view.x + (engine.width + 0.106 * engine.height) / (2 * scale)
  return (
    active >= 1811 &&
    active < 1891 &&
    north < (active >= 1857 ? -3030 : -645) &&
    west < 6100 &&
    east > 450
  )
}
function planKey(text: string) {
  const link = document.createElement('a')
  link.textContent = text
  link.href = '/originals/1803-key.webp'
  link.target = '_blank'
  link.rel = 'noopener'
  return link
}
function currentSheet() {
  return sheetAt(view, active)
}
const locator = document.createElement('canvas').getContext('2d')!
function earlierSource() {
  const drawing = lower?.drawing
  if (
    originalMode ||
    !drawing?.priorAreas ||
    locator.isPointInPath(drawing.land, view.x, view.y, 'evenodd')
  )
    return
  const match = drawing.priorAreas.find((row) =>
    locator.isPointInPath(row.path, view.x, view.y, 'evenodd'),
  )
  return match && data.flatMap((s) => s.intermediate ?? []).find((row) => row.year === match.year)
}
function sheetCaption() {
  const item = mosaic.selected?.sheet ?? mosaic.visible[0]?.sheet
  const count = mosaic.visible.length
  if (!count) {
    const find = document.createElement('button')
    find.textContent = 'Show mapped area'
    find.onclick = () => {
      const patches = lower!.edition!.patches
      const l = Math.min(...patches.map((p) => p.bounds[0])),
        t = Math.min(...patches.map((p) => p.bounds[1]))
      const r = Math.max(...patches.map((p) => p.bounds[2])),
        b = Math.max(...patches.map((p) => p.bounds[3]))
      move({
        x: (l + r) / 2,
        y: (t + b) / 2,
        z: (0.82 * Math.min(engine.width / (r - l), engine.height / (b - t))) / engine.unit,
      })
    }
    caption.replaceChildren('No map here · ', find)
    return
  }
  if (item.kind === 'aerial') {
    caption.textContent =
      'NYC aerial · ' + (item.year === 2002 ? '2001–02 · gaps from 1996' : item.year)
    return
  }
  if (item.kind === 'satellite') {
    caption.textContent = item.name + ' · ' + item.title.split(' · ')[0] + ' · Enhanced color'
    return
  }
  if (mosaic.visible[0] === lower?.edition?.city) {
    caption.textContent = (item.id === 'context-13077' ? 'Barber' : item.name) + ' · ' + item.year + ' · Regional map'
    return
  }
  if (lower?.edition?.joined && item.id === 'context-13077' && !mosaic.summary) {
    caption.textContent = 'Barber · 1776 · Approximate regional map'
    return
  }
  if (mosaic.summary) {
    caption.textContent = mosaic.summary
    return
  }
  caption.textContent =
    (
      {
        'plan-1660': 'Castello Plan, 1916 redraft',
        'plan-1695': 'Miller plan, Hayward facsimile',
        'plan-1767': 'Ratzer · 1766–67 survey',
        'plan-1803': '1803 plan, 1856 reprint',
        'plan-1851': 'Wilson’s map, 1851',
      } as Record<string, string>
    )[item.id] ?? item.name + ' · ' + item.year
  if (item.id === 'plan-1803') caption.append(' · ', planKey('Key'))
}
function originalLink(hasStreetPlans: boolean) {
  const local = currentSheet()
  const earlier = earlierSource()
  const sheet = originalMode ? mosaic.selected?.sheet : undefined
  const district = originalMode ? undefined : reference.district.center
  main.dataset.source = String(sheet?.year ?? local?.year ?? earlier?.year ?? source.year)
  main.dataset.sheet = originalMode
    ? sheet?.kind === 'property'
      ? sheet.id.split('-')[1]
      : ''
    : String(local?.id ?? '')
  const scanLink =
    source.year === 1854
      ? source.related?.find(([label]) => label.startsWith('Wilson'))?.[1]
      : undefined
  original.href =
    sheet?.url ?? local?.url ?? earlier?.url ?? district?.[2]?.toString() ?? scanLink ?? source.url
  reconstruction.setAttribute('aria-pressed', String(!originalMode))
  if (source.sourceImage || active >= 2000) {
    original.setAttribute('role', 'button')
    original.setAttribute('aria-pressed', String(originalMode))
    original.title = 'Original maps'
  } else {
    original.removeAttribute('role')
    original.removeAttribute('aria-pressed')
    original.title = 'Open source data in a new tab'
  }
  if (originalMode) return sheetCaption()
  if (earlier) {
    caption.textContent = earlier.year + ' · Earlier survey here'
    return
  }
  if (local) {
    caption.textContent = boroughName(local) + ' · ' + local.year + ' property map'
    return
  }
  if (district && area !== 0) {
    caption.textContent = district[0] + ' · ' + district[1] + ' · Approximate'
  } else if (active >= 2000) {
    caption.textContent = ''
  } else if (streetTransition(active)) {
    caption.textContent = Math.floor(active) + ' · Survey transition'
  } else if (active >= 1826 && active < 1851) {
    caption.textContent = source.year + ' · Approximate blocks'
  } else if (active >= 1851 && active < 1856) {
    caption.textContent =
      active < 1852
        ? 'Wilson’s plan · 1851'
        : active >= 1855
          ? '1855 · Survey transition'
          : Math.floor(active) + ' · Perris transition'
  } else if (source.year === 1767) {
    caption.textContent = hasStreetPlans
      ? 'Ratzer 1766–67 · Dashed streets uncertain'
      : 'Ratzer survey · 1766–67'
  } else if (source.year === 1797) {
    caption.textContent = '1797 · Mapped blocks'
  } else if (source.year === 1817 && !gridInView()) {
    caption.textContent = 'Poppleton plan · 1817'
  } else if (active < 1767 && view.z < 0.75) {
    caption.textContent = source.year + ' plan · Earlier landscape'
  } else if (active < 1811 && area > 0) {
    caption.textContent = 'Lower Manhattan · ' + source.year
  } else if (gridInView() && area <= 2) {
    caption.textContent = 'Dashed grid · 1811 proposal'
  } else if (source.year === 1803) {
    caption.replaceChildren('Tap a landmark · ', planKey('1803 key'))
  } else {
    caption.textContent =
      active < 1676
        ? 'Castello Plan · 1660'
        : active < 1695
          ? '1660 streets · canal filled'
          : active < 1755
            ? 'Miller plan · 1695'
            : active < 1854
              ? 'Survey · ' + source.year
              : active < 1898
                ? area === 0
                  ? '1854 atlas · dated streets'
                  : 'Partial survey coverage'
                : ''
  }
}
function switchView(originals: boolean) {
  if (!source || preferOriginal === originals) return
  // The next playback frame may start before the first scan finishes loading.
  // Give it the new preference now and keep any in-flight year change.
  preferOriginal = originals
  void choose(playing ? wanted : active, playing)
}
reconstruction.onclick = () => switchView(false)
original.onclick = (e) => {
  if (
    (source?.sourceImage || active >= 2000) &&
    !e.metaKey &&
    !e.ctrlKey &&
    !e.shiftKey &&
    !e.altKey
  ) {
    e.preventDefault()
    switchView(true)
  }
}
original.onkeydown = (e) => {
  if ((source?.sourceImage || active >= 2000) && e.key === ' ') {
    e.preventDefault()
    original.click()
  }
}
async function layer(yr: number, scanTime?: number): Promise<Layer> {
  const [drawing, edition] = await Promise.all([
    scanTime === undefined ? loadPlate(yr) : scanPlate(yr),
    scanTime === undefined ? undefined : loadEdition(scanTime, choice, !showSheets, selection),
  ])
  return { drawing, edition }
}
function sourceAt(yr: number, left: number, rows: Source[]) {
  return yr >= 1851 && yr < 1854
    ? rows[left + 1]
    : (rows[left].intermediate?.filter((row) => row.year <= yr).at(-1) ?? rows[left])
}
const saveData = (navigator as Navigator & { connection?: { saveData: boolean } }).connection
  ?.saveData
let sheetIndex: Promise<void> | undefined
async function choose(yr: number, auto = false) {
  if (!years.length) return
  // A pending sheet must not reset the next keypress to the last painted year.
  if (!auto) pause(yr)
  const id = ++job
  let scan = false
  yr = clamp(yr, years[0], years.at(-1)!)
  wanted = yr
  const index = yearToIndex(yr, years)
  // Hold the latest observed geometry. Never interpolate a future street into a past year.
  const left = Math.floor(index)
  clearTimeout(preload)
  retry.hidden = true
  notice.textContent = lower ? '' : 'Loading map…'
  try {
    // Supplement the ruler's anchors without changing its scroll distances.
    const current = sourceAt(yr, left, data)
    scan = preferOriginal
    const [lo] = await Promise.all([
      layer(current.year, scan ? yr : undefined),
      !scan ? reference.prepare(yr) : undefined,
      !scan && lower ? geo.prepare(yearView(yr), yr) : undefined,
      yr >= 1855 && yr < 1947
        ? (sheetIndex ??= loadSheets().catch((error) => {
            sheetIndex = undefined
            throw error
          }))
        : undefined,
    ])
    if (id !== job) return
    const firstView = !lower
    if (!scan && lower && (originalMode || reference.era(yr) !== reference.era(active))) {
      await reference.district.prepare(yearView(yr), yr)
      if (id !== job) return
    }
    if (lo.edition && lo.edition !== lower?.edition) {
      await mosaic.prepare(yearView(yr), lo.edition, () => id === job)
      if (id !== job) return
    }
    if (following && yr !== active) {
      view = yearView(yr)
      area = reference.areaAt(view)
    }
    endGesture()
    active = yr
    lower = lo
    source = current
    if (originalMode) mosaic.focus(view)
    if (!scan && originalMode) mosaic.leave()
    const toggled = originalMode !== scan
    if (scan && toggled) {
      geo.cancelDetail()
      geo.wideTiles.cancel()
    }
    originalMode = scan
    notice.textContent = ''
    timeline.update(active, playing)
    roofs.dataset.ready = 'false'
    requestRender()
    if (
      firstView ||
      toggled ||
      (!auto && Number.isInteger(active) && performance.now() - lastTime > 120)
    ) {
      updateURL()
      lastTime = performance.now()
    } else share()
    if (playing && !saveData && left + 1 < years.length && index - left > 0.78) {
      const next = years[left + 1]
      if (scan) void loadEdition(next, choice, !showSheets, selection).catch(() => {})
      else if (!scan) void loadPlate(next).catch(() => {})
    }
    if (!scan && !saveData && geo.wide && (playing || wheelFrame)) geo.wideTiles.warm()
    if (!auto && !scan && !saveData)
      preload = window.setTimeout(() => {
        for (const adj of [years[left + 1], years[left - 1]])
          if (adj) void layer(adj).catch(() => {})
      }, 550)
  } catch {
    if (id !== job) return
    pause()
    wanted = active
    notice.textContent = scan
      ? 'Could not load the original map.'
      : 'Could not load the ' + Math.floor(yr) + ' map.'
    retry.hidden = false
    retry.onclick = () => choose(yr)
  }
}
// Preserve shared borough links that have no explicit camera.
function locate(i: number) {
  area = i
  if (!i) return move(home(), true)
  const [, x, y] = i === 1 ? (['', 2400, 900] as const) : boroughs[i - 2]
  const span = i === 1 ? 33800 : i === 2 ? 15100 : 14400
  const scale = Math.min(engine.width / (span * 0.95), engine.height / span)
  move({ x, y, z: scale / engine.unit }, true)
}
function reset() {
  pause()
  locate(0)
}
function zoom(factor: number, x = engine.width / 2, y = engine.height / 2) {
  following = false
  const z = clamp(view.z * factor, 0.025, 5.6),
    p = unrotate(x - engine.width / 2, y - engine.height / 2)
  const k = (1 / view.z - 1 / z) / engine.unit
  move({ x: view.x + p.x * k, y: view.y + p.y * k, z })
}
function pan(x: number, y: number) {
  const p = unrotate(x, y),
    s = engine.unit * view.z
  move({ ...view, x: view.x - p.x / s, y: view.y - p.y / s })
}
const pointers = new Map<number, { x: number; y: number }>()
const pinch = () => {
  const [a, b] = [...pointers.values()]
  return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, d: Math.hypot(a.x - b.x, a.y - b.y) }
}
map.onpointerdown = (e) => {
  if (e.button !== 0) return
  clearTimeout(urlTimer)
  map.setPointerCapture(e.pointerId)
  pointers.set(e.pointerId, { x: e.clientX, y: e.clientY })
}
map.onpointermove = (e) => {
  const old = pointers.get(e.pointerId)
  if (!old) {
    if (originalMode && e.pointerType === 'mouse') mosaic.focus(view, e.clientX, e.clientY)
    return
  }
  const before = pointers.size === 2 ? pinch() : null
  pointers.set(e.pointerId, { x: e.clientX, y: e.clientY })
  if (before) {
    const after = pinch()
    if (before.d > 3 && after.d > 3) zoom(after.d / before.d, before.x, before.y)
    pan(after.x - before.x, after.y - before.y)
  } else if (pointers.size === 1) pan(e.clientX - old.x, e.clientY - old.y)
}
map.onpointerup =
  map.onpointercancel =
  map.onlostpointercapture =
    (e) => {
      if (pointers.delete(e.pointerId) && pointers.size === 0 && lower) {
        endGesture()
        clearTimeout(urlTimer)
        updateURL()
        lastTime = performance.now()
      }
    }
let inspectTimer = 0
map.onpointerleave = (e) => {
  if (originalMode && e.pointerType === 'mouse') mosaic.focus(view)
}
map.ondblclick = (e) => {
  clearTimeout(inspectTimer)
  zoom(1.45, e.clientX, e.clientY)
}
get('#reset').onclick = reset
function scrollFrame() {
  const now = yearToIndex(wanted, years)
  const done = motion.matches || Math.abs(wheelTarget - now) < 0.001
  const index = done ? wheelTarget : now + (wheelTarget - now) * 0.33
  void choose(indexToYear(index, years), true)
  wheelFrame = done ? 0 : requestAnimationFrame(scrollFrame)
}
function scrollTime(e: WheelEvent) {
  if (dialog.open || !years.length) return
  if (Math.abs(e.deltaX) > Math.abs(e.deltaY) || !e.deltaY) return
  e.preventDefault()
  const target = wheelFrame ? wheelTarget : yearToIndex(wanted, years)
  pause()
  wheelTarget = clamp(
    target + (e.deltaY * (e.deltaMode === 0 ? 1 : e.deltaMode === 1 ? 20 : 120)) / 880,
    0,
    years.length - 1,
  )
  wheelFrame = requestAnimationFrame(scrollFrame)
}
get('footer').addEventListener('pointerenter', () => {
  if (!originalMode && geo.wide && !saveData) void geo.wideTiles.warm()
})
get('footer').addEventListener('wheel', scrollTime, { passive: false })
main.addEventListener(
  'wheel',
  (e) => {
    if (dialog.open || !e.deltaY) return
    e.preventDefault()
    const dy = e.deltaY * (e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? engine.height : 1)
    const rect = map.getBoundingClientRect()
    zoom(
      Math.exp(clamp(-dy * (e.ctrlKey ? 0.011 : 0.0025), -0.85, 0.85)),
      e.clientX - rect.left,
      e.clientY - rect.top,
    )
  },
  { passive: false },
)
let downX = 0,
  downY = 0,
  dragged = false
map.addEventListener('pointerdown', (e) => {
  downX = e.clientX
  downY = e.clientY
  dragged = pointers.size > 1
})
map.addEventListener('pointermove', (e) => {
  if (Math.hypot(e.clientX - downX, e.clientY - downY) > 5) dragged = true
})
map.onclick = (e) => {
  if (dragged || !lower || e.detail > 1) return
  if (originalMode) return mosaic.focus(view, e.clientX, e.clientY)
  const when = active,
    camera = view
  const span = reference.crossingAt(ctx, view, active, e.clientX, e.clientY)
  const { sites, reserve } = lower.drawing
  const d = unrotate(e.clientX - engine.width / 2, e.clientY - engine.height / 2)
  const scale = engine.unit * view.z
  const x = view.x + d.x / scale,
    y = view.y + d.y / scale
  ctx.save()
  ctx.resetTransform()
  const reserved =
    (reserve && ctx.isPointInPath(reserve, x, y, 'evenodd')) ||
    (active < 1947 &&
      !ctx.isPointInPath(reference.coastline(active, lower.drawing.data.year), x, y, 'evenodd'))
  ctx.lineWidth = 7 / scale
  const site =
    sites?.find((s) => ctx.isPointInPath(s.path, x, y)) ??
    (reserved && scale > 0.32 ? sites?.find((s) => ctx.isPointInStroke(s.path, x, y)) : undefined)
  ctx.restore()
  const rows = reserved ? [] : geo.inspect(ctx, view, e.clientX, e.clientY)
  if (!span && !site && !rows.length) return
  clearTimeout(inspectTimer)
  inspectTimer = window.setTimeout(() => {
    if (dialog.open || camera !== view || originalMode || when !== active) return
    pause()
    if (site) {
      get('#heading').textContent = site.name
      const p = document.createElement('p')
      p.textContent = site.street + ' · No. ' + site.number + ' on the 1803 Goerck–Mangin plan.'
      const note = document.createElement('p')
      note.textContent =
        'The engraved symbol marks an approximate location. The plan does not establish the exact footprint or how long this use continued.'
      const link = planKey('See the numbered key in the 1856 reprint')
      get('#body').replaceChildren(p, note, link)
      dialog.showModal()
      dialog.scrollTop = 0
      return
    }
    if (span) {
      get('#heading').textContent = span.name
      const link = document.createElement('a')
      link.textContent = span.length ? 'Read the crossing history' : 'Read the street history'
      link.href = span.source
      link.target = '_blank'
      link.rel = 'noopener'
      const p = document.createElement('p')
      p.textContent = !span.length
        ? 'The extension was completed in ' +
          span.year +
          '. Buildings along the route were removed or cut back. Earlier outlines that crossed the new avenue end here.'
        : 'Shown from ' +
          span.year +
          '. The line follows the modern route. Earlier crossings and later changes to the structure may differ.'
      get('#body').replaceChildren(p, link)
      dialog.showModal()
      dialog.scrollTop = 0
      return
    }
    get('#heading').textContent = 'Building history'
    showBuildings(get('#body'), rows, active)
    const roof = rows[0]
    const roads = reference.roadConflicts(roof.kind, roof.id, active)
    if (roads.length) {
      const note = document.createElement('p')
      note.textContent =
        'The mapped route of ' +
        roads.join(' and ') +
        ' passes through this outline. The sources may show different levels, dates or positions. This part of the map is uncertain.'
      get('#body').querySelector('article')?.append(note)
    }
    const sheet =
      roof?.kind === 1 && roof.year <= 1854
        ? data.find((s) => s.perrisSheets)?.perrisSheets?.[roof.ref]
        : undefined
    if (sheet) {
      const link = document.createElement('a')
      link.href = sheet.url
      link.target = '_blank'
      link.rel = 'noopener'
      link.textContent = 'View the matching Perris sheet'
      get('#body').querySelector('details')?.append(link)
    }
    dialog.showModal()
    dialog.scrollTop = 0
  }, 235)
}
document.addEventListener('keydown', (e) => {
  if (e.target instanceof HTMLSelectElement) return
  if (dialog.open || e.altKey || e.metaKey || e.ctrlKey || e.defaultPrevented) return
  if (e.key === ' ' && (e.target as HTMLElement).closest('a,button')) return
  const moves: Record<string, () => void> = {
    ArrowRight: () => step(1),
    ArrowDown: () => step(1),
    ArrowLeft: () => step(-1),
    ArrowUp: () => step(-1),
    Home: () => choose(years[0]),
    End: () => choose(years.at(-1)!),
    '+': () => zoom(1.36),
    '=': () => zoom(1.36),
    '-': () => zoom(1 / 1.36),
    '0': reset,
    ' ': togglePlay,
    Escape: () => {
      if (preferOriginal) switchView(false)
    },
    w: () => pan(0, 65),
    s: () => pan(0, -65),
    a: () => pan(65, 0),
    d: () => pan(-65, 0),
  }
  const fn = Object.hasOwn(moves, e.key) ? moves[e.key] : undefined
  if (typeof fn === 'function') {
    e.preventDefault()
    fn()
  }
})
// Restoring a context clears its pixels even when the camera hasn't moved.
for (const layer of layers) {
  layer.addEventListener('contextrestored', () => {
    mosaic.resetFrame()
    endGesture()
    lastReference = lastBase = ''
    requestRender()
  })
}
new ResizeObserver(() => {
  endGesture()
  mosaic.resetFrame()
  engine.resize()
  if (following) {
    view = { ...view, z: atlasFrame(active, engine).z }
    if (lower) share()
  }
  reference.canvas.width = canvas.width
  reference.canvas.height = canvas.height
  lastReference = ''
  labelCanvas.width = canvas.width
  labelCanvas.height = canvas.height
  roofs.width = canvas.width
  roofs.height = canvas.height
  lastBase = ''
  requestRender()
}).observe(map)
document.fonts.ready.then(() => {
  stableDetail = false
  render()
})
document.addEventListener('visibilitychange', () => {
  if (document.hidden) pause()
})

function openInfo(sources: boolean) {
  pause()
  get('#heading').textContent = sources ? 'Sources' : 'About'
  const body = get('#body')
  const copy = get<HTMLTemplateElement>(sources ? '#sources-copy' : '#about-copy')
  body.replaceChildren(copy.content.cloneNode(true))
  if (sources) {
    const local = currentSheet()
    if (originalMode && mosaic.visible.length) {
      const list = document.createElement('details')
      const title = document.createElement('summary')
      title.textContent = 'Sheets in view (' + mosaic.visible.length + ')'
      list.append(title)
      const note = document.createElement('p')
      note.textContent =
        'Original sheets retain their scan colors. Sheets are positioned and clipped to fit the map. District maps fill gaps in local coverage. Their positions are approximate. Proposed streets may appear in the original.'
      if (lower?.edition?.joined)
        note.textContent =
          'Paper colors are balanced across the scans. Local corrections use archival control points where they agree. Show original sheets to compare the underlying scans without color balancing or blending. Printed features and survey dates can differ at joins.'
      if (lower?.edition?.joined && mosaic.visible.some(p => p.sheet.id === 'context-13077'))
        note.textContent += ' Barber’s 1776 engraving fills gaps around the local plans. Positions are approximate. Select Regional map to see the engraving on its own.'
      if (lower?.edition?.city === mosaic.visible[0])
        note.textContent = 'This overview shows one original map, cropped to the five boroughs. The caption gives its publication year. Positions are approximate. Select Local maps for local surveys and building plans, or select Show original sheets to compare their coverage.'
      if (lower?.edition?.city === mosaic.visible[0] && mosaic.visible[0].sheet.id === 'context-13077')
        note.textContent = 'The 1776 Barber engraving is shown at a uniform scale, clipped to the five boroughs. Its coastlines and town locations are approximate. The date on the timeline can be later than the print.'
      if (lower?.edition?.mode)
        note.textContent =
          'The caption gives the survey date. Earlier imagery stays visible until a newer survey is available. In aerial views, a uniform water color follows the city shoreline and marks gaps in photography. These layers are for comparison. The Atlas uses the municipal and census records linked below.'
      if (lower?.edition?.mode === 'satellite')
        note.textContent =
          'Each satellite view uses one Landsat capture. Visible and near-infrared measurements help balance water, vegetation and city colors across seasons. The colors are enhanced for comparison and can understate seasonal changes.'
      list.append(note)
      list.open = true
      const byName = new Intl.Collator('en', { numeric: true })
      const sheets = [...mosaic.visible].sort(
        (a, b) => byName.compare(a.sheet.name, b.sheet.name) || a.sheet.year - b.sheet.year,
      )
      for (const { sheet } of sheets) {
        const p = document.createElement('p')
        const a = document.createElement('a')
        a.textContent = sheet.name + ' · ' + sheet.year
        a.href = sheet.url
        a.target = '_blank'
        a.rel = 'noopener'
        p.append(a, ' — ', sheet.title, sheet.kind === 'district' ? ' (district reference)' : '')
        list.append(p)
      }
      body.append(list)
    } else if (local) {
      const entry = document.createElement('p'),
        a = document.createElement('a')
      a.textContent = boroughName(local) + ' · ' + local.year + ' · ' + local.title
      a.href = local.url
      a.target = '_blank'
      a.rel = 'noopener'
      entry.append(a)
      body.append(entry)
    }
    if (!originalMode && reference.district.visible.size) {
      const list = document.createElement('details')
      const title = document.createElement('summary')
      title.textContent = 'District maps in view'
      const note = document.createElement('p')
      note.textContent =
        'Selected Staten Island routes follow Butler’s 1853 map. Settlement labels also draw on the 1852 Kings and Queens map and the 1860 regional survey. Fine brown lines come from the original district maps. They include terrain, lettering, boundaries and proposed roads. Positions are approximate. Only separately documented buildings have individual histories.'
      if (reference.district.visible.has('eddy-1828')) {
        note.textContent = 'Eddy’s 1828 map fills gaps between local surveys. Its landmarks can be hundreds of meters off. Use it for regional context only. Fine brown lines include lettering, terrain and boundaries as well as roads.'
      }
      list.append(title, note)
      for (const [name, date, url] of reference.district.sources) {
        const item = document.createElement('p'),
          link = document.createElement('a')
        link.textContent = name + ' · ' + date
        link.href = String(url)
        link.target = '_blank'
        link.rel = 'noopener'
        item.append(link)
        list.append(item)
      }
      list.open = true
      body.append(list)
    }
    const all = data.flatMap((s) => [s, ...(s.intermediate ?? [])])
    const selected = earlierSource() ?? source ?? data[0]
    for (const s of [selected, ...all.filter((s) => s !== selected)]) {
      const d = document.createElement('details')
      d.open = s === selected && (originalMode || !reference.district.center)
      const summary = document.createElement('summary')
      summary.textContent = s.year + ' · ' + s.title
      d.append(summary)
      for (const text of [
        s.cartographer === s.institution ? s.institution : s.cartographer + ' · ' + s.institution,
        s.limitations,
        s.rights,
      ]) {
        const p = document.createElement('p')
        p.textContent = text
        d.append(p)
      }
      const links = document.createElement('p')
      for (const [name, url] of [['Source record', s.url], ...(s.related ?? [])]) {
        const el = document.createElement('a')
        el.href = url
        el.target = '_blank'
        el.rel = 'noopener'
        el.textContent = name
        if (links.childNodes.length) links.append(' · ')
        links.append(el)
      }
      d.append(links)
      body.append(d)
    }
  }
  dialog.showModal()
  dialog.scrollTop = 0
}
get('#sources').onclick = () => {
  if (data.length) openInfo(true)
}
get('#about').onclick = () => openInfo(false)
get('.close').onclick = () => dialog.close()
dialog.onclick = (e) => {
  if (e.target === dialog) dialog.close()
}
async function init() {
  try {
    const target = param('year', 1660)
    if (landing) void loadPlate(1660).catch(() => {})
    if (!preferOriginal && !params.has('area')) void geo.prepare(view, clamp(target, 1660, 2026))
    const catalog = fetch('/sources.json').then(async (response) => {
      if (!response.ok) throw Error()
      const rows: Source[] = await response.json()
      const dates = rows.map((row) => row.year)
      const time = clamp(target, dates[0], dates.at(-1)!)
      const current = sourceAt(time, Math.floor(yearToIndex(time, dates)), rows)
      // Start the first plate while the much larger geography indexes stream.
      void (
        preferOriginal
          ? loadEdition(time, choice, !showSheets, selection).then((edition) =>
              mosaic.prepare(view, edition, () => !job),
            )
          : loadPlate(current.year)
      ).catch(() => {})
      return rows
    })
    ;[data] = await Promise.all([
      catalog,
      geo.init(),
      reference.init(),
      !preferOriginal ? reference.prepare(target) : undefined,
    ])
    years = data.map((row) => row.year)
    timeline = createTimeline(get('footer'), years, (yr) => choose(yr), togglePlay)
    if (params.has('lon') || params.has('lat')) area = reference.areaAt(view)
    else if (params.has('area')) locate(clamp(Math.trunc(param('area', 0)), 0, 6))
    await choose(target)
    if (!lower) intro?.stop()
    else if (intro) requestAnimationFrame(() => intro.painted())
  } catch {
    intro?.stop()
    notice.textContent = 'Could not load the atlas.'
    retry.hidden = false
    retry.onclick = () => location.reload()
  }
}
void init()
