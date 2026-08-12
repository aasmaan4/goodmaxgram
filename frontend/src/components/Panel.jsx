import { useEffect, useRef, useState } from 'react'

/**
 * Panel shell with a broadcast-style header sweep on data change.
 *
 * The sweep enhances an already-rendered element. Content visibility never depends on it
 * firing — a headless renderer or a background tab that never runs the animation still
 * shows the full panel.
 */
export default function Panel({ title, meta, sweepKey, children }) {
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
    <section className="panel">
      <header className="panel__head">
        <h2 className="panel__title">{title}</h2>
        {meta && <span className="panel__meta num">{meta}</span>}
        <span className={`panel__sweep${sweeping ? ' panel__sweep--run' : ''}`} aria-hidden="true" />
      </header>
      <div className="panel__body">{children}</div>
    </section>
  )
}
