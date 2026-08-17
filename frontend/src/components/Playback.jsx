import { useCallback, useEffect, useRef, useState } from 'react'
import Waveform from './Waveform'

/**
 * Audio playback over the waveform. PRODUCT.md job #4 — "let me hear it myself".
 *
 * This owns the <audio> element and nothing else; Waveform stays presentational and keeps
 * taking the `playhead` and `onScrub` props it already had. The point of the pairing is
 * that hearing and seeing arrive together: when the engineer's voice comes out of the
 * speakers, the engineer band under the cursor is the one lit. Speaker separation stops
 * being a claim in the README and becomes something the listener checks for themselves.
 *
 * Audio is optional by design. `public/audio/index.json` lists what was built, and a clip
 * without a file renders exactly as before — peaks, segments and transcript — with a line
 * saying why. That is the same degradation the app already performs when the backend is
 * unreachable, and it keeps `make score` usable on a machine with no ffmpeg.
 */

// Loaded once and shared. A per-clip fetch would fire on every arrow-key press through the
// tower, which is a request per keystroke for a file that never changes.
let indexPromise = null

function loadAudioIndex() {
  if (!indexPromise) {
    indexPromise = fetch('/audio/index.json')
      .then((r) => (r.ok ? r.json() : { clips: [] }))
      .catch(() => ({ clips: [] }))
  }
  return indexPromise
}

export default function Playback({ clipId, waveform, segments, separationRatio, autoPlayKey, uploadUrl }) {
  const audioRef = useRef(null)
  const [available, setAvailable] = useState(null)
  const [playing, setPlaying] = useState(false)
  const [playhead, setPlayhead] = useState(null)

  useEffect(() => {
    let cancelled = false
    loadAudioIndex().then((index) => {
      if (!cancelled) setAvailable(new Set(index.clips ?? []))
    })
    return () => { cancelled = true }
  }, [])

  // Changing clip must stop the previous one. Without this, arrowing down the tower leaves
  // the old call still talking over the new one's panel.
  useEffect(() => {
    setPlaying(false)
    setPlayhead(null)
    const el = audioRef.current
    if (el) {
      el.pause()
      el.currentTime = 0
    }
  }, [clipId])

  const has = available?.has(clipId) ?? false
  const src = uploadUrl ?? (has ? `/audio/${encodeURIComponent(clipId)}.mp3` : null)

  const toggle = useCallback(() => {
    const el = audioRef.current
    if (!el) return
    if (el.paused) {
      // A play() rejection is normal, not exceptional: browsers block playback that the
      // user did not initiate, and an unhandled rejection would surface as a console error
      // on a page that is otherwise fine.
      el.play().then(() => setPlaying(true)).catch(() => setPlaying(false))
    } else {
      el.pause()
      setPlaying(false)
    }
  }, [])

  // `P` rather than space: space is already Replay Mode's transport, and stealing it would
  // make one key mean two things depending on invisible state. Registered here rather than
  // in App so the component that owns the audio owns the key that drives it.
  useEffect(() => {
    if (!src) return undefined
    const onKey = (event) => {
      if (event.target.matches?.('input, textarea, select')) return
      if (event.key !== 'p' || event.metaKey || event.ctrlKey) return
      event.preventDefault()
      toggle()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [src, toggle])

  // Story Mode arms playback by bumping a counter. `S` and `→` are user gestures, so the
  // browser's autoplay policy permits the play() that follows — and the existing catch
  // already degrades to "not playing" if some other policy blocks it. Skipped at 0 so
  // merely mounting the component never starts talking.
  useEffect(() => {
    if (!autoPlayKey || !src) return undefined
    // One frame, so the <audio> has taken the new `src` before play() is called on it.
    const timer = setTimeout(() => {
      audioRef.current?.play().then(() => setPlaying(true)).catch(() => setPlaying(false))
    }, 60)
    return () => clearTimeout(timer)
  }, [autoPlayKey, src])

  const scrub = useCallback((time) => {
    const el = audioRef.current
    if (!el) return
    el.currentTime = time
    setPlayhead(time)
  }, [])

  return (
    <div className="playback">
      {src && (
        <audio
          ref={audioRef}
          src={src}
          preload="metadata"
          onTimeUpdate={(e) => setPlayhead(e.currentTarget.currentTime)}
          onEnded={() => { setPlaying(false); setPlayhead(null) }}
          onPause={() => setPlaying(false)}
          onPlay={() => setPlaying(true)}
        />
      )}

      <Waveform
        waveform={waveform}
        segments={segments}
        separationRatio={separationRatio}
        playhead={playhead}
        onScrub={src ? scrub : undefined}
      />

      {src ? (
        <div className="playback__bar">
          <button
            type="button"
            className={`playback__btn${playing ? ' is-playing' : ''}`}
            onClick={toggle}
            aria-label={playing ? 'Pause radio clip' : 'Play radio clip'}
          >
            {/* Colour is protocol here too: the glyph carries the state, not the hue. */}
            <span aria-hidden="true">{playing ? '❚❚' : '▶'}</span>
            <span className="playback__label">{playing ? 'Pause' : 'Play radio'}</span>
            <kbd>P</kbd>
          </button>
          <span className="playback__time num">
            {(playhead ?? 0).toFixed(1)}s / {(waveform?.duration_s ?? 0).toFixed(1)}s
          </span>
          {/* Over a screenshare the audio only reaches the viewer if the presenter ticked
              "share sound", and there is no way for this page to know whether they did.
              So say on screen that sound is playing: the moving playhead and the lit
              speaker band still carry the speaker-separation argument in silence, and
              this stops a silent viewer reading them as a bug. */}
          {playing && (
            <span className="playback__live" role="status">
              <i className="playback__live-dot" aria-hidden="true" />
              Sound playing
            </span>
          )}
          <span className="playback__hint muted">
            Click the waveform to scrub. The lit band is the speaker the pipeline assigned.
          </span>
        </div>
      ) : (
        available && (
          <p className="playback__none muted">
            No audio built for this clip — showing peaks only. Run{' '}
            <code>python scripts/14_build_audio_assets.py</code> after{' '}
            <code>scripts/06_fetch_audio.py</code>.
          </p>
        )
      )}
    </div>
  )
}
