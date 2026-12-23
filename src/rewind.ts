import './rewind.css'

// A full revolution holds 400 years. The tick beneath the fixed index
// always corresponds to the large date, even on a slow first paint.
function dial() {
  const ticks: string[] = []
  for (let i = 0; i < 400; i++) {
    const date = 1660 + i
    const major = date % 25 === 0 || i === 0 || date === 2026
    const length = major ? 22 : i % 5 === 0 ? 13 : 6
    const label = major && date <= 2026 && ![1675, 2025].includes(date)
    ticks.push(`<g transform="rotate(${i * 0.9})">
      <path d="M0 -289 v${length}" stroke-width="${major ? 2 : 1}"/>
      ${label ? '<text y="-242">' + date + '</text>' : ''}
    </g>`)
  }
  return `<svg viewBox="-310 -310 620 620" aria-hidden="true">
    <defs>
      <path id="ray" d="M0 -299V-1200 M-4 -300L0 -312L4 -300Z"/>
      <path id="point" d="M0 -224L-9 -179L0 -159L9 -179Z M0 -224V-159"/>
    </defs>
    <g class="bearings">${Array.from({ length: 32 }, (_, i) => '<use href="#ray" transform="rotate(' + i * 11.25 + ')"/>').join('')}</g>
    <circle r="295" fill="#0b393d" fill-opacity=".93"/>
    <circle r="290"/><circle r="230"/>
    <g class="dates">${ticks.join('')}</g>
    <g class="rose">${Array.from({ length: 16 }, (_, i) => '<use href="#point" transform="rotate(' + i * 22.5 + ') scale(' + (i % 4 === 0 ? 1 : i % 2 ? 0.86 : 0.92) + ')"/>').join('')}
      <circle r="205" stroke-dasharray="1 5"/><circle r="178"/>
    </g>
    <circle r="170" fill="#0b393d"/>
    <path fill="#ff7146" stroke="none" d="M-10 -307H10L0 -275Z"/>
    <path transform="translate(0 -105)" fill="#f6c788" stroke="none" d="M0 -27L5 -5L21 0L5 5L0 23L-5 5L-21 0L-5 -5Z"/>
    <path d="M-30 93q15 -7 30 0t30 0 M-30 102q15 -7 30 0t30 0 M-30 111q15 -7 30 0t30 0" stroke-width="2"/>
  </svg>`
}

export function rewind(target: HTMLElement, motion: MediaQueryList) {
  if (motion.matches) return
  try {
    if (sessionStorage.getItem('atlas-intro')) return
  } catch {
    /* Storage can be disabled. The intro still works. */
  }
  const cover = document.createElement('div')
  cover.id = 'rewind'
  cover.innerHTML = `<div class="chart"></div><div class="dial">${dial()}
    <span class="counter" aria-hidden="true"></span></div>
    <button type="button">Skip intro</button>`
  document.body.append(cover)
  const dates = cover.querySelector<SVGGElement>('.dates')!
  const rose = cover.querySelector<SVGGElement>('.rose')!
  const counter = cover.querySelector<HTMLElement>('.counter')!
  const controls = document.querySelectorAll('main,footer')
  controls.forEach((el) => el.setAttribute('inert', ''))
  let frame = 0,
    finished = false,
    ready = false
  const start = performance.now()
  function stop() {
    if (!cover.isConnected) return
    cancelAnimationFrame(frame)
    motion.removeEventListener('change', stop)
    window.removeEventListener('keydown', key, true)
    cover.remove()
    controls.forEach((el) => el.removeAttribute('inert'))
    try {
      sessionStorage.setItem('atlas-intro', 'seen')
    } catch {
      /* Keep the atlas usable in private browsing. */
    }
  }
  function key(e: KeyboardEvent) {
    if (e.key === 'Tab' || e.metaKey || e.ctrlKey || e.altKey) return
    e.preventDefault()
    e.stopImmediatePropagation()
    stop()
  }
  window.addEventListener('keydown', key, true)
  motion.addEventListener('change', stop)
  cover.onclick = stop
  cover.addEventListener('wheel', stop, { passive: true })
  cover.addEventListener('touchmove', stop, { passive: true })
  function reveal() {
    if (!finished || !ready || !cover.isConnected) return
    const a = counter.getBoundingClientRect(),
      b = target.getBoundingClientRect()
    const dx = b.x + b.width / 2 - a.x - a.width / 2,
      dy = b.y + b.height / 2 - a.y - a.height / 2
    cover.classList.add('landing')
    const flight = counter.animate(
      [
        { transform: 'none' },
        { transform: `translate(${dx}px,${dy}px) scale(${b.height / a.height})`, color: '#151511' },
      ],
      { duration: 180, easing: 'cubic-bezier(.65,0,.15,1)', fill: 'forwards' },
    )
    flight.onfinish = stop
    flight.oncancel = stop
  }
  function tick(now: number) {
    const t = Math.min(1, Math.max(0, (now - start) / 520))
    const remaining = 366 * (1 - t) ** 3 * (1 + 3 * t)
    dates.setAttribute('transform', 'rotate(' + -remaining * 0.9 + ')')
    rose.setAttribute('transform', 'rotate(' + remaining * 0.35 + ')')
    counter.textContent = String(1660 + Math.round(remaining))
    if (t < 1) frame = requestAnimationFrame(tick)
    else {
      finished = true
      reveal()
    }
  }
  tick(start)
  return {
    stop,
    painted() {
      ready = true
      reveal()
    },
  }
}
