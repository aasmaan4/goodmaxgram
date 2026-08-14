import { useEffect, useRef, useState } from 'react'

/**
 * Panel shell with a broadcast-style header sweep on data change.
 *
 * The sweep enhances an already-rendered element. Content visibility never depends on it
 * firing — a headless renderer or a background tab that never runs the animation still
 * shows the full panel.
 *
 * `id` exists so Story Mode can scroll to the panel a beat is arguing from, and `cited`
 * so that panel says so. Both are inert unless a beat is running.
 *
 * `tier` is visual rank, not a category. Tier 1 is reserved for the three panels that
 * carry a reading about the moment on screen — its chrome takes the live quadrant hue,
 * so the instrument recolours as the selection moves. Everything else is tier 2.
 */
export default function Panel({ id, cited, title, meta, sweepKey, tier = '2', children }) {
  const [sweeping, setSweeping] = useState(false)
  const first = useRef(true)

  useEffect(() => {
    if (sweepKey == null) return
    if (first.current) {
      first.current = false
      return
    }
    setSweeping(true)
    const timer = setTimeout(() => setSweeping(false), 460)
    return () => clearTimeout(timer)
  }, [sweepKey])

  return (
    <section className={`panel${cited ? ' is-cited' : ''}`} data-tier={tier}
             id={id ? `panel-${id}` : undefined}>
      <header className="panel__head">
        <h2 className="panel__title">{title}</h2>
        {meta && <span className="panel__meta num">{meta}</span>}
        <span className={`panel__sweep${sweeping ? ' panel__sweep--run' : ''}`} aria-hidden="true" />
      </header>
      <div className="panel__body">{children}</div>
    </section>
  )
}
