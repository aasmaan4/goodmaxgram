import { useEffect, useState } from 'react'

const API_BASE = import.meta.env.VITE_API_BASE ?? ''

// Scaffold only. The real dashboard is issue #10 and builds against
// data/mock_response.json (schema 1.0.0). This page exists so the deploy
// pipeline is proven end-to-end before there is anything to break.
export default function App() {
  const [health, setHealth] = useState({ state: 'checking' })

  useEffect(() => {
    if (!API_BASE) {
      setHealth({ state: 'unset' })
      return
    }
    let cancelled = false
    fetch(`${API_BASE}/health`)
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
      .then((body) => !cancelled && setHealth({ state: 'up', body }))
      .catch((err) => !cancelled && setHealth({ state: 'down', error: String(err.message) }))
    return () => {
      cancelled = true
    }
  }, [])

  return (
    <div className="wrap">
      <header>
        <h1>
          The Silent <span>Co-Driver</span>
        </h1>
        <p className="sub">Attention routing for F1 race radio — deploy scaffold</p>
      </header>

      <div className="panel">
        <div className="label">Backend</div>
        <div className="status">
          <span
            className={`dot ${health.state === 'up' ? 'ok' : health.state === 'down' ? 'err' : ''}`}
          />
          {health.state === 'checking' && <span>contacting {API_BASE}…</span>}
          {health.state === 'unset' && <span>VITE_API_BASE is not set</span>}
          {health.state === 'up' && <span>reachable — {API_BASE}</span>}
          {health.state === 'down' && (
            <span>
              unreachable — {API_BASE} ({health.error})
            </span>
          )}
        </div>
      </div>

      <div className="panel">
        <div className="label">Demo target</div>
        <div className="row">
          <div>
            <div className="label">Session</div>
            <div className="val">2024 Hungarian GP</div>
          </div>
          <div>
            <div className="label">Driver</div>
            <div className="val">Lando Norris</div>
          </div>
          <div>
            <div className="label">Session key</div>
            <div className="val">9566</div>
          </div>
          <div>
            <div className="label">Clips</div>
            <div className="val">32</div>
          </div>
        </div>
      </div>

      <div className="panel">
        <div className="label">Not yet built</div>
        <p className="quote">
          Waveform, transcript, arousal × valence scatter, contribution bars, lap chart and replay
          mode. This page proves the deploy path only.
        </p>
      </div>

      <footer>
        Audio: <a href="https://huggingface.co/datasets/MikCil/f1-team-radio">MikCil/f1-team-radio</a>,
        CC BY 4.0 — Michele Ciletti · transcriptions by Cohere Labs · source audio from Formula 1
        broadcasts. Context data from <a href="https://openf1.org">OpenF1</a>, an unofficial
        community API not affiliated with Formula 1. Decision support for driver welfare, not
        performance management.
      </footer>
    </div>
  )
}
