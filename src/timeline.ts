import './timeline.css'

export type TimelineController = { update(year: number, playing: boolean): void }

/** Map an observation year to its equally spaced, fractional anchor position. */
export function yearToIndex(year: number, years: number[]): number {
  if (years.length < 2) return 0
  const clamped = Math.max(years[0], Math.min(years[years.length - 1], year))
  let upper = 1
  while (upper < years.length - 1 && clamped > years[upper]) upper++
  const lower = upper - 1
  return lower + (clamped - years[lower]) / (years[upper] - years[lower])
}

/** Map a fractional anchor position back to a clamped, piecewise linear year. */
export function indexToYear(index: number, years: number[]): number {
  if (!years.length) return NaN
  if (years.length === 1) return years[0]
  const clamped = Math.max(0, Math.min(years.length - 1, index))
  const lower = Math.floor(clamped)
  if (lower === years.length - 1) return years[lower]
  const fraction = clamped - lower
  return years[lower] + fraction * (years[lower + 1] - years[lower])
}

export function createTimeline(
  host: HTMLElement,
  years: number[],
  select: (year: number) => void,
  togglePlay: () => void,
): TimelineController {
  const observations = [...years]
  if (
    !observations.length ||
    observations.some((year, i) => !Number.isFinite(year) || (i > 0 && year <= observations[i - 1]))
  ) {
    throw new Error('Timeline years must be finite, strictly increasing observations.')
  }

  host.classList.add('timeline')
  host.innerHTML = `
    <button class="timeline__play" type="button" aria-label="Play timeline" title="Play timeline"><span aria-hidden="true"></span></button>
    <div class="timeline__viewport">
      <div class="timeline__content">
        <div class="timeline__ruler" role="slider" aria-orientation="vertical" tabindex="0" aria-label="Historical year" aria-valuemin="${observations[0]}" aria-valuemax="${observations.at(-1)}" aria-valuenow="${observations[0]}" aria-valuetext="${observations[0]}">
          <div class="timeline__line" aria-hidden="true"></div>
          <div class="timeline__stops"></div>
          <div class="timeline__active" aria-hidden="true"><i></i></div>
        </div>
      </div>
    </div>`

  const play = host.querySelector<HTMLButtonElement>('.timeline__play')!
  const viewport = host.querySelector<HTMLElement>('.timeline__viewport')!
  const content = host.querySelector<HTMLElement>('.timeline__content')!
  const ruler = host.querySelector<HTMLElement>('.timeline__ruler')!
  const stops = host.querySelector<HTMLElement>('.timeline__stops')!
  const active = host.querySelector<HTMLElement>('.timeline__active')!
  let current = observations[0]
  let isPlaying = false
  let dragging = false

  const yearLabel = (year: number) => (year === new Date().getFullYear() ? 'Today' : String(year))
  const position = (year: number) =>
    observations.length === 1
      ? 0
      : (yearToIndex(year, observations) / (observations.length - 1)) * 100
  const sizeContent = () => {
    const height = Math.max(viewport.clientHeight, (observations.length - 1) * 46 + 52)
    content.style.height = `${height}px`
    ruler.style.setProperty(
      '--tick',
      100 / ((observations.length - 1) * (viewport.clientHeight > 900 ? 7 : 4)) + '%',
    )
    ruler.style.height = `${Math.max(0, height - 52)}px`
  }

  observations.forEach((year, index) => {
    const marker = document.createElement('button')
    marker.type = 'button'
    marker.className = 'timeline__stop'
    marker.style.top = `${observations.length === 1 ? 0 : (index / (observations.length - 1)) * 100}%`
    marker.setAttribute('aria-label', `Select ${yearLabel(year)}`)
    marker.innerHTML = `<span class="timeline__dot" aria-hidden="true"></span><span class="timeline__date">${yearLabel(year)}</span>`
    marker.addEventListener('click', (event) => {
      event.stopPropagation()
      setYear(year)
    })
    stops.append(marker)
  })

  function setYear(year: number) {
    const clamped = Math.max(observations[0], Math.min(observations.at(-1)!, year))
    if (clamped !== current) {
      current = clamped
      select(current)
      render()
    }
  }
  function render() {
    const pct = position(current)
    if (!dragging && viewport.clientHeight && content.offsetHeight > viewport.clientHeight) {
      viewport.scrollTop =
        ((content.offsetHeight - 52) * pct) / 100 + 26 - viewport.clientHeight / 2
    }
    active.style.top = `${pct}%`
    ruler.setAttribute('aria-valuenow', String(+current.toFixed(3)))
    ruler.setAttribute('aria-valuetext', yearLabel(Math.floor(current)))
    stops
      .querySelectorAll('.timeline__stop')
      .forEach((stop, i) => stop.classList.toggle('is-active', observations[i] === current))
    play.classList.toggle('is-playing', isPlaying)
    play.setAttribute('aria-label', isPlaying ? 'Pause timeline' : 'Play timeline')
    play.title = isPlaying ? 'Pause timeline' : 'Play timeline'
  }
  function yearAtPointer(event: PointerEvent) {
    const viewportRect = viewport.getBoundingClientRect()
    const ratio = Math.max(
      0,
      Math.min(
        1,
        (event.clientY - viewportRect.top + viewport.scrollTop - 26) / ruler.offsetHeight,
      ),
    )
    const index = ratio * (observations.length - 1)
    const exact = Math.round(index)
    setYear(
      indexToYear(
        (Math.abs(exact - index) * ruler.offsetHeight) / (observations.length - 1) < 1.5
          ? exact
          : index,
        observations,
      ),
    )
  }

  play.addEventListener('click', togglePlay)
  ruler.addEventListener('pointerdown', (event) => {
    if (
      event.pointerType === 'touch' &&
      content.offsetHeight > viewport.clientHeight &&
      !(event.target as HTMLElement).closest('.timeline__active')
    )
      return
    event.preventDefault()
    dragging = true
    ruler.setPointerCapture(event.pointerId)
    const marker = (event.target as HTMLElement).closest('.timeline__stop')
    if (marker) setYear(observations[Array.from(stops.children).indexOf(marker)])
    else yearAtPointer(event)
  })
  ruler.addEventListener('pointermove', (event) => {
    if (!dragging) return
    if (content.offsetHeight > viewport.clientHeight) {
      const rect = viewport.getBoundingClientRect()
      if (event.clientY < rect.top + 14) viewport.scrollTop -= 12
      if (event.clientY > rect.bottom - 14) viewport.scrollTop += 12
    }
    yearAtPointer(event)
  })
  ruler.addEventListener('pointerup', () => {
    dragging = false
  })
  ruler.addEventListener('pointercancel', () => {
    dragging = false
  })
  ruler.addEventListener('keydown', (event) => {
    const index = yearToIndex(current, observations)
    let next: number | undefined
    const forward = event.key === 'ArrowRight' || event.key === 'ArrowDown'
    const backward = event.key === 'ArrowLeft' || event.key === 'ArrowUp'
    if (forward || backward) {
      if (event.shiftKey) next = current + (forward ? 1 : -1)
      else {
        const anchor = forward ? Math.floor(index + 1e-9) + 1 : Math.ceil(index - 1e-9) - 1
        next = observations[Math.max(0, Math.min(observations.length - 1, anchor))]
      }
    } else if (event.key === 'Home') next = observations[0]
    else if (event.key === 'End') next = observations.at(-1)
    if (next !== undefined) {
      event.preventDefault()
      event.stopPropagation()
      setYear(next)
    }
  })
  const resize = new ResizeObserver(() => {
    sizeContent()
    render()
  })
  resize.observe(viewport)
  sizeContent()
  render()

  return {
    update(year, playing) {
      isPlaying = playing
      current = Math.max(observations[0], Math.min(observations.at(-1)!, year))
      render()
    },
  }
}
