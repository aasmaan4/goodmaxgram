import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { loadSession, loadSessionDetail, loadSessionDetailLive, SOURCE, API_BASE, LIVE_API_BASE, hasLiveHost, sessionKeyOf } from './api'
import { QUADRANT, clockUTC, num } from './lib/format'
import Panel from './components/Panel'
import Playback from './components/Playback'
import StatePanel from './components/StatePanel'
import Contributions from './components/Contributions'
import Comms from './components/Comms'
import Scatter from './components/Scatter'
import LapChart from './components/LapChart'
import ContextStrip from './components/ContextStrip'
import ClipTower from './components/ClipTower'
import TrackMap from './components/TrackMap'
import Brief from './components/Brief'
import SameVoice from './components/SameVoice'
import Garage from './components/Garage'
import ReplayBar from './components/ReplayBar'
import StoryBar from './components/StoryBar'
import SessionPicker, { Headshot } from './components/SessionPicker'
import DriverSelect from './components/DriverSelect'
import RaceMode from './components/RaceMode'
import { useGridAvailability, useGridFixture, useCircuit } from './lib/useGrid'
import NavRail from './components/NavRail'
import Methodology from './components/Methodology'
import Evidence from './components/Evidence'
import Adversarial from './components/Adversarial'
import { teamColor } from './lib/f1'
import { useHashRoute, go, ROUTE, readDeepLink, writeDeepLink } from './lib/route'
import { useReplay } from './lib/useReplay'

// The demo target. Story Mode's beats are this session's clip ids, and part0-findings
// picked it as the densest driver-weekend in the whole 2023+ range.
const DEMO_SESSION = '2024_Hungarian_Grand_Prix__LANNOR01'

export default function App() {
  const [data, setData] = useState({ status: 'loading' })
  const [selectedId, setSelectedId] = useState(null)
  const [demo, setDemo] = useState(false)
  // Blind Pit Wall. Hides every voice-derived panel, leaving exactly what a conventional
  // timing screen shows. The product's thesis is that some moments worth attention are not
  // visible in lap time; asserting that in a README is weak, and letting someone watch the
  // session with the voice channel switched off is not.
  const [blind, setBlind] = useState(false)
  const [story, setStory] = useState(false)
  // Which panel the current Story beat is arguing from, and a counter that arms playback.
  // Both are Story Mode's only reach into the dashboard: a beat selects a clip, scrolls to
  // the evidence it cites, rings that panel, and plays the audio. Nothing else moves.
  const [cited, setCited] = useState(null)
  const [autoPlayKey, setAutoPlayKey] = useState(0)
  // Which driver-weekend is on screen. The corpus holds several; the instrument shows one
  // at a time, because a baseline is per-driver-per-session and mixing two of them would
  // make every z-score meaningless.
  const [sessionId, setSessionId] = useState(null)
  const route = useHashRoute()

  // Upload has its own status, deliberately not folded into `data.status`. That field
  // also gates whether the WHOLE app renders <LoadingShell>/<ErrorShell> instead of the
  // dashboard (see the early returns below) — it exists for "can we even boot a
  // session", and reusing it here meant a rejected or slow upload replaced the entire
  // dashboard, SessionBar included, with a full-page error the retry button lived
  // inside of. An upload failing is a normal, recoverable event; it should not be able
  // to tear down a session that was already loaded and working.
  const [uploading, setUploading] = useState(false)
  const [uploadError, setUploadError] = useState(null)

  const onUpload = useCallback(async (event) => {
    const file = event.target.files?.[0]
    if (!file) return
    setUploadError(null)
    setUploading(true)
    const formData = new FormData()
    formData.append('file', file)
    try {
      const res = await fetch(`${LIVE_API_BASE || 'http://localhost:7860'}/analyze`, { method: 'POST', body: formData })
      if (!res.ok) {
        // The API reports errors as {error:{code,message}} (backend/app.py's handler) and
        // FastAPI's own validation uses {detail}. Read both, and never surface the raw JSON
        // envelope — production showed viewers a literal `{"error":{"code":503,...}}` blob.
        let msg = await res.text()
        try {
          const body = JSON.parse(msg)
          msg = body?.error?.message ?? body?.detail ?? msg
        } catch { /* not JSON: show the text as-is */ }
        throw new Error(msg)
      }
      const fixture = await res.json()

      // Inject local object URL for playback without needing the server to host it
      if (!fixture.meta) fixture.meta = {}
      fixture.meta.upload_url = URL.createObjectURL(file)

      const key = sessionKeyOf(fixture.identity)
      setData((d) => {
        const clips = [fixture, ...(d.clips || [])]
        return { ...d, clips, status: 'loaded' }
      })
      // An upload has no session fixture on disk to fetch, so it IS its own detail. Set it
      // directly, or the loader below would look for session__live_upload.json, fail, and
      // leave the dashboard with a selected clip it has no full payload for.
      setDetail((prev) => ({
        key,
        payload: null,
        clips: [fixture, ...(prev?.key === key ? prev.clips : [])],
      }))
      setSelectedId(fixture.identity.clip_id)
      setSessionId(key)
    } catch (error) {
      setUploadError(error.message)
    } finally {
      setUploading(false)
    }
  }, [])
  // C1 bumps this to re-read the session list after an ingest writes new fixtures. The
  // selection is held in refs rather than in the effect's deps so that reloading does not
  // re-run every time someone clicks a different clip.
  const [reloadKey, setReloadKey] = useState(0)
  const sessionIdRef = useRef(null)
  const selectedIdRef = useRef(null)

  useEffect(() => {
    let cancelled = false
    loadSession()
      .then((result) => {
        if (cancelled) return
        setData({ status: 'ready', ...result })

        // A deep link wins, then the demo session, then whatever sorted first. Story
        // Mode's beats are 2024 Hungarian clip ids, so landing anywhere else by default
        // would hide the guided tour on first paint — but a link someone was sent points
        // at a specific moment on purpose, and that outranks the default.
        //
        // On a RELOAD (C1 just ingested a session) the session already on screen outranks
        // all of it: the list grew, which is no reason to move the user somewhere else.
        const link = readDeepLink()
        const keys = result.clips.map((c) => sessionKeyOf(c.identity))
        const held = sessionIdRef.current
        const preferred =
          (held && keys.includes(held) ? held : null) ??
          (link.sessionId && keys.includes(link.sessionId) ? link.sessionId : null) ??
          keys.find((k) => k === DEMO_SESSION) ??
          keys[0] ??
          null
        setSessionId(preferred)

        // Then the moment most worth listening to WITHIN that session — rank 1 in the
        // tower. The product exists to route attention; landing on an arbitrary clip
        // undercuts that.
        const ranked = result.clips
          .filter((c) => sessionKeyOf(c.identity) === preferred)
          .sort((x, y) => Math.abs(y.fusion.arousal) - Math.abs(x.fusion.arousal))
        const stillThere = ranked.find((c) => c.identity.clip_id === selectedIdRef.current)
        const linked = ranked.find((c) => c.identity.clip_id === link.clipId)
        setSelectedId(
          stillThere?.identity?.clip_id ??
          linked?.identity?.clip_id ??
          ranked[0]?.identity?.clip_id ??
          null
        )
      })
      .catch((error) => {
        if (!cancelled) setData({ status: 'error', message: String(error.message ?? error) })
      })
    return () => {
      cancelled = true
    }
  }, [reloadKey])

  useEffect(() => { sessionIdRef.current = sessionId })
  useEffect(() => { selectedIdRef.current = selectedId })

  useEffect(() => {
    document.documentElement.dataset.demo = demo ? 'on' : 'off'
  }, [demo])

  // Scroll to whatever the current beat cites. An effect rather than a callback, because
  // this has to run AFTER the commit that renders the panel — the beat changes the
  // selected clip and the cited panel together. Keyed on `autoPlayKey` as well as
  // `cited`, so beats 1 and 3, which both cite Driver state, each scroll back to it.
  useEffect(() => {
    if (!cited) return
    // Instant, not smooth, and not because of reduced-motion. A smooth scroll across a
    // screenshare is hundreds of milliseconds of full-frame motion for the encoder to
    // chew through — it arrives as a smear, and the panel is unreadable until it settles.
    // A jump costs one keyframe and lands legible. It is also the only behaviour that
    // works in a backgrounded tab, which is what made this testable at all.
    document.getElementById(`panel-${cited}`)?.scrollIntoView({ block: 'center', behavior: 'instant' })
  }, [cited, autoPlayKey])

  // Keep the address bar pointing at what is on screen, so any moment can be sent as a
  // link. Skipped on the methodology route, which owns the hash while it is showing.
  useEffect(() => {
    // Both non-dashboard routes own the hash while they are showing. Writing the deep link
    // over the top would bounce the reader back to the dashboard on the next selection —
    // and Race Simulation changes the selection every time a scored call comes in.
    if (route === ROUTE.METHODOLOGY || route === ROUTE.RACE) return
    writeDeepLink(sessionId, selectedId)
  }, [route, sessionId, selectedId])

  // Every clip in the corpus, and the subset belonging to the session on screen. The
  // panels below only ever see the subset: a per-driver baseline is meaningless across
  // drivers, so showing Verstappen's clips under Norris's header would not merely look
  // wrong, it would misrepresent every z-score on the page.
  const allClips = data.clips ?? []
  const clips = useMemo(
    () => (sessionId ? allClips.filter((c) => sessionKeyOf(c.identity) === sessionId) : allClips),
    [allClips, sessionId]
  )

  // One entry per driver-weekend, carrying enough identity for the picker to be chosen
  // FROM rather than read after. `flagged` is the reason to switch, so it travels with it.
  const sessionOptions = useMemo(() => {
    const seen = new Map()
    for (const clip of allClips) {
      const key = sessionKeyOf(clip.identity)
      if (!seen.has(key)) {
        seen.set(key, {
          key,
          acronym: clip.identity.driver_acronym ?? clip.identity.driver_id,
          name: clip.identity.driver_full_name ?? clip.identity.driver_id,
          team: clip.identity.team_name,
          headshot: clip.identity.headshot_url,
          grandPrix: clip.identity.grand_prix,
          count: 0,
          flagged: 0,
        })
      }
      const entry = seen.get(key)
      entry.count += 1
      if (clip.fusion.label !== 'CALM' && clip.fusion.label !== 'UNCERTAIN') entry.flagged += 1
    }
    return [...seen.values()].sort((a, b) => b.count - a.count)
  }, [allClips])

  // The session on screen, fetched when it is chosen rather than with the corpus. `data`
  // now carries only summaries (api.js), so this is where the waveform, the contributions,
  // the laps and the track outline actually arrive.
  const [detail, setDetail] = useState(null)
  const [detailKey, setDetailKey] = useState(null)
  // Read inside the loader without making `detail` a dependency of it — that would
  // re-enter the effect on every successful load.
  const detailRef = useRef(null)
  useEffect(() => { detailRef.current = detail }, [detail])

  useEffect(() => {
    if (!sessionId) return undefined
    // An upload sets `detail` itself and has nothing on disk to fetch.
    if (detailRef.current?.key === sessionId && detailRef.current.payload === null
        && detailRef.current.clips.length) return undefined
    let cancelled = false
    setDetailKey(sessionId)
    const identity = allClips.find((c) => sessionKeyOf(c.identity) === sessionId)?.identity
    const load = API_BASE
      ? loadSessionDetailLive(sessionId, identity)
      : loadSessionDetail(sessionId)
    load
      .then((result) => { if (!cancelled && result.key === sessionId) setDetail(result) })
      .catch(() => { if (!cancelled) setDetail({ key: sessionId, payload: null, clips: [] }) })
    return () => { cancelled = true }
  }, [sessionId, allClips])

  const ready = detail?.key === sessionId
  const session = ready ? detail.payload : null
  // Full fixtures for the session on screen; the corpus-wide `allClips` are summaries and
  // must never feed the detail panels, which read waveforms and contributions.
  const detailClips = ready ? detail.clips : []

  const selected = useMemo(
    () => detailClips.find((c) => c.identity.clip_id === selectedId) ?? detailClips[0] ?? null,
    [detailClips, selectedId]
  )

  // Summaries for the plots: prefer the session fixture, fall back to deriving them from
  // the clips so the scatter and tower still work when /session is unavailable.
  const summaries = useMemo(() => {
    if (session?.clips?.length) return session.clips
    return clips.map((c) => ({
      clip_id: c.identity.clip_id,
      message_timestamp_utc: c.identity.message_timestamp_utc,
      lap_number: c.identity.lap_number,
      label: c.fusion.label,
      arousal: c.fusion.arousal,
      valence: c.fusion.valence,
      confidence: c.fusion.confidence,
      track_position: c.context?.track_position ?? null,
    }))
  }, [session, clips])


  const select = useCallback((id) => setSelectedId(id), [])

  // A Story beat lands. The panel it cites has to be on screen for the caption to mean
  // anything: beat 2 argues from Witnesses, which sits near the bottom of a tall panel,
  // and beat 5 from the lap chart further down. Selecting the clip and leaving the
  // viewport where it was is how the tour used to talk about evidence nobody could see.
  const onBeat = useCallback((beat) => {
    setCited(beat?.focus ?? null)
    setAutoPlayKey((n) => n + 1)
  }, [])

  // Switching driver-weekend must move the selection with it. Leaving `selectedId`
  // pointing into the previous session falls back to `clips[0]`, which silently shows a
  // different clip than the tower highlights.
  const chooseSession = useCallback((key) => {
    setSessionId(key)
    setStory(false)
    setBlind(false)
    setCited(null)
    const ranked = allClips
      .filter((c) => sessionKeyOf(c.identity) === key)
      .sort((x, y) => Math.abs(y.fusion.arousal) - Math.abs(x.fusion.arousal))
    setSelectedId(ranked[0]?.identity?.clip_id ?? null)
  }, [allClips])

  // The character-select overlay (DriverSelect.jsx) opens once on first load — but only
  // when nobody sent this exact link. A shared link points at a specific moment on
  // purpose (same reasoning as the deep-link precedence above); opening a picker over it
  // would bury the thing the link was for. Read once, via useState's lazy initializer,
  // which runs before anything else on mount: reading it later would race the app's own
  // deep-link-WRITING effect below, which fires the instant `sessionId` is set and fills
  // in the very hash this is trying to check was empty.
  const [initialLink] = useState(() => readDeepLink())
  const [pickerOpen, setPickerOpen] = useState(false)
  const pickerDecided = useRef(false)
  useEffect(() => {
    if (pickerDecided.current || !sessionOptions.length) return
    pickerDecided.current = true
    if (!initialLink.sessionId && !initialLink.clipId && sessionOptions.length > 1) setPickerOpen(true)
  }, [sessionOptions, initialLink])

  // Continuous whole-grid position for Race Mode, and the circuit traced from one real
  // lap of it. Both are per-race and both are optional: a race the fetch has not been run
  // for still renders everywhere else, so these must never gate the dashboard.
  const availability = useGridAvailability()
  const activeRaceId = useMemo(
    () => allClips.find((c) => sessionKeyOf(c.identity) === sessionId)?.identity?.race_id ?? null,
    [allClips, sessionId]
  )
  const { grid, status: gridStatus } = useGridFixture(activeRaceId, availability.grids)
  const circuit = useCircuit(activeRaceId, availability.circuits)

  // Replay Mode (#11). It owns a clock and nothing else: every panel below keeps
  // rendering exactly what it already rendered, from a list that is now filtered to
  // "what had arrived by this instant".
  const allLaps = session?.laps ?? []
  const replay = useReplay(allLaps, summaries, { onSelect: select })
  const visibleSummaries = replay.active ? replay.visibleClips : summaries
  const visibleLaps = replay.active ? replay.visibleLaps : allLaps

  // The key handler is registered once and must not re-register on every clock tick, so
  // it reads the live replay controls through a ref rather than closing over them.
  const replayRef = useRef(replay)
  useEffect(() => { replayRef.current = replay })

  // Scrubbing backwards can leave the selection pointing at a clip that has not happened
  // yet. Snap to the most recent arrival instead — showing a panel of data from the
  // future would undo the entire point of a replay.
  useEffect(() => {
    if (!replay.active || !visibleSummaries.length) return
    if (visibleSummaries.some((c) => c.clip_id === selectedId)) return
    select(visibleSummaries[visibleSummaries.length - 1].clip_id)
  }, [replay.active, visibleSummaries, selectedId, select])

  // Keyboard navigation through the tower — j/k and arrows, the vocabulary an engineer
  // already has. Skipped while typing in a field.
  useEffect(() => {
    const onKey = (event) => {
      // Cmd/Ctrl-K is global: it is the way OUT of anywhere, so it binds before the input
      // guard and before the route guard. It now opens the driver overlay, which is where
      // switching sessions lives since the rail replaced the command palette.
      if (event.key === 'k' && (event.metaKey || event.ctrlKey)) {
        event.preventDefault()
        setPickerOpen((v) => !v)
        return
      }
      if (event.target.matches?.('input, textarea, select')) return
      // The dashboard's single-letter shortcuts must not fire while the reader is on the
      // methodology page — pressing B there would silently arm Blind mode on a screen
      // that is not showing. The race route keeps R and Space, which are its transport.
      if (route === ROUTE.METHODOLOGY) return
      if (event.key === 'd' && !event.metaKey && !event.ctrlKey) {
        setDemo((value) => !value)
        return
      }
      if (event.key === 'b' && !event.metaKey && !event.ctrlKey) {
        setBlind((value) => !value)
        return
      }
      // Space is the transport control everyone already knows. It only binds once
      // Replay Mode is on, so it does not steal the key from ordinary scrolling.
      if (event.key === ' ' && replayRef.current?.active) {
        event.preventDefault()
        replayRef.current.toggle()
        return
      }
      if (event.key === 'r' && !event.metaKey && !event.ctrlKey) {
        event.preventDefault()
        replayRef.current?.active ? replayRef.current.exit() : replayRef.current?.enter()
        return
      }
      const order = [...summaries].sort((a, b) => Math.abs(b.arousal) - Math.abs(a.arousal))
      const index = order.findIndex((c) => c.clip_id === selectedId)
      if (['ArrowDown', 'j'].includes(event.key) && index < order.length - 1) {
        event.preventDefault()
        select(order[index + 1].clip_id)
      }
      if (['ArrowUp', 'k'].includes(event.key) && index > 0) {
        event.preventDefault()
        select(order[index - 1].clip_id)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [summaries, selectedId, select, route])

  // The methodology route reads the SAME clips the dashboard is rendering, which is the
  // whole point of it being a route rather than a doc: its corpus counts cannot disagree
  // with the instrument next door. Placed before the loading gate so it paints straight
  // away — none of its model card depends on fixtures, and the corpus section says so
  // when they have not arrived.
  if (route === ROUTE.METHODOLOGY) return <Methodology clips={allClips} />

  if (data.status === 'loading') return <LoadingShell />
  if (data.status === 'error') return <ErrorShell message={data.message} />
  // `allClips` empty means the corpus really is empty; `clips` empty only means this
  // driver-weekend has none. Gating on the latter used to be equivalent and is not any
  // more, now that the corpus arrives as summaries and details arrive per session.
  if (!allClips.length) return <EmptyShell />

  // Race mode reads the same `allClips`/`data.sessions` the dashboard does, filtered to
  // whichever race the on-screen driver belongs to — after the loading gates above,
  // unlike Methodology, because it has nothing to show before fixtures exist.
  if (route === ROUTE.RACE) {
    return (
      <>
        {pickerOpen && (
          <DriverSelect
            sessions={sessionOptions}
            currentKey={sessionId}
            onChoose={chooseSession}
            onClose={() => setPickerOpen(false)}
          />
        )}
        <RaceMode
          identity={selected?.identity ?? allClips.find((c) => sessionKeyOf(c.identity) === sessionId)?.identity}
          clips={allClips}
          sessions={data.sessions ?? []}
          activeKey={sessionId}
          sessionKeyOf={sessionKeyOf}
          onChoose={(key) => { chooseSession(key); go(ROUTE.HOME) }}
          onOpenPicker={() => setPickerOpen(true)}
          grid={grid}
          gridStatus={gridStatus}
          circuit={circuit}
          laps={allLaps}
        />
      </>
    )
  }

  // The corpus is loaded but this weekend's full fixtures are still in flight.
  if (!selected) return <LoadingShell />

  const identity = selected.identity
  const quadrant = QUADRANT[selected.fusion.label] ?? QUADRANT.UNCERTAIN
  // Replay has started but no radio has arrived yet.
  const awaiting = replay.active && !visibleSummaries.length

  return (
    <>
      {pickerOpen && (
        <DriverSelect
          sessions={sessionOptions}
          currentKey={sessionId}
          onChoose={chooseSession}
          onClose={() => setPickerOpen(false)}
        />
      )}
      <div className="app">
      <NavRail
        identity={identity}
        active=""
        clips={visibleSummaries}
        selectedId={selectedId}
        onSelect={select}
        onOpenPicker={() => setPickerOpen(true)}
      />
      <div className="app__main">
      <SessionBar
        identity={identity}
        source={data.source}
        degradedFrom={data.degradedFrom}
        reason={data.reason}
        clipCount={clips.length}
        sessions={sessionOptions}
        sessionId={sessionId}
        onOpenPicker={() => setPickerOpen(true)}
        onUpload={onUpload}
        uploading={uploading}
        uploadError={uploadError}
        liveEnabled={hasLiveHost || (data.version?.live_inference_enabled ?? !API_BASE)}
        onChooseSession={chooseSession}
        onIngested={() => setReloadKey((k) => k + 1)}
        demo={demo}
        onToggleDemo={() => setDemo((v) => !v)}
        blind={blind}
        onToggleBlind={() => setBlind((v) => !v)}
      />

      <main className="shell" style={{ '--q': quadrant.color }}>
        {/* First thing under the identity bar, because "why should I believe this" is the
            first question and it used to be answerable only by leaving the dashboard. */}
        <div className="span-12">
          <Evidence />
        </div>

        {/* One row, not two. Each of these was a full-width bar carrying a button and a
            sentence, so together they spent ~120px of vertical space to offer two
            controls — most of the "empty page" feeling above the fold. */}
        <div className="span-12 toolbar">
          <StoryBar
            clips={summaries}
            onSelect={select}
            onBeat={onBeat}
            active={story}
            onEnter={() => { setStory(true); setBlind(false) }}
            onExit={() => { setStory(false); setCited(null) }}
          />
          <ReplayBar replay={replay} clips={summaries} />
        </div>

        {/* Before the first radio call there is genuinely nothing to show. Saying so beats
            leaving the previous clip on screen, which would read as live data from a lap
            that has not happened. */}
        {awaiting ? (
          <div className="span-12 panel">
            <div className="panel__head">
              <span className="panel__title">Radio</span>
              <span className="panel__meta muted">
                {replay.currentLap ? `Lap ${replay.currentLap.lap_number}` : 'Grid'} · no radio yet
              </span>
            </div>
            <div className="panel__body">
              <p className="muted">
                Waiting for the first radio call. The session runs for{' '}
                {summaries.length} driver-attributable clips over {allLaps.length} laps — most of
                a race is silence, which is the reason this tool exists.
              </p>
            </div>
          </div>
        ) : blind ? (
          <BlindPitWall
            invisible={session?.invisible_to_pace}
            onReveal={() => setBlind(false)}
          />
        ) : (
        <>
        {/* Column pairing is load-bearing, not cosmetic. `align-items: start` lets each
            column end where its content ends, which is right — but only if the two columns
            carry comparable content. They did not: the right stack ran 1,390px past the
            Radio panel, and that gap rendered as a black hole down the middle of the page.
            Radio+Comms against Driver state+Why lands the two within ~0px of each other.
            The reading order survives the move: hear it -> what to say on the left,
            verdict -> why on the right. */}
        <div className="span-7 stack">
          <Panel id="radio" title="Radio" meta={`${clockUTC(identity.message_timestamp_utc)} · ${num(selected.meta?.waveform?.duration_s, 1, 's')} clip`} sweepKey={selectedId} cited={cited === 'radio'}>
            <Playback
              clipId={selectedId}
              waveform={selected.meta?.waveform}
              segments={selected.meta?.speaker_separation?.segments ?? []}
              separationRatio={selected.meta?.speaker_separation?.separation_ratio}
              autoPlayKey={autoPlayKey}
            />
            <blockquote className="transcript">
              <p>{selected.transcript.text || <span className="muted">No transcript.</span>}</p>
              <footer className="transcript__src muted">{selected.transcript.source_model}</footer>
            </blockquote>
          </Panel>
          {/* The only panel that makes a call, and it makes one about the radio channel
              rather than about the driver. Every uncertainty degrades it to "safe to
              talk" — see the fail-safe note in backend/advisor.py. */}
          {selected.advisory && (
            <Panel id="comms" title="Comms" tier="1" meta="channel capacity, not a driver score" sweepKey={selectedId} cited={cited === 'comms'}>
              <Comms clip={selected} />
            </Panel>
          )}

          {/* Alerts sits in THIS column, not the row below, because Comms is absent on most
              clips and without it the left column ended a few hundred pixels above the
              right — the gap the dashboard was being judged for. The tower is also the
              thing you reach for straight after hearing a clip, so it earns the position. */}
          <Panel
            id="alerts"
            title="Alerts"
            tier="1"
            meta={`${visibleSummaries.filter((c) => c.label !== 'CALM' && c.label !== 'UNCERTAIN').length} flagged of ${visibleSummaries.length} · ↑↓ to move`}
          >
            <ClipTower clips={visibleSummaries} selectedId={selectedId} onSelect={select} />
          </Panel>
        </div>

        <div className="span-5 stack">
          <Panel id="state" title="Driver state" tier="1" meta={`Lap ${identity.lap_number ?? '—'}`} sweepKey={selectedId} cited={cited === 'state' || cited === 'witnesses'}>
            {/* `witnesses` cites the independent-channels row inside this panel — the ring
                goes on the panel, the scroll goes to the row (Witnesses.jsx). */}
            <StatePanel clip={selected} />
          </Panel>
          <Panel id="why" title="Why" meta="exact attribution" cited={cited === 'why'}>
            <Contributions
              contributions={selected.fusion.contributions}
              arousal={selected.fusion.arousal}
            />
          </Panel>
          {/* Directly under Why on purpose: Why says what produced this reading, and this
              says what it takes to break it. The pair is the trust argument. */}
          <Panel
            id="adversarial"
            title="Break it"
            meta="precomputed, no live inference"
            cited={cited === 'adversarial'}
          >
            <Adversarial clipId={selectedId} clip={selected} />
          </Panel>
        </div>

        {/* Context and the lap chart against the two plots opposite, which is what keeps
            this row's columns level too. */}
        <div className="span-7 stack">
          <Panel id="context" title="Race context" meta={`Lap ${identity.lap_number ?? '—'}`} sweepKey={selectedId} cited={cited === 'context'}>
            <ContextStrip
              context={selected.context}
              confounded={selected.flags?.confounded}
              lapNumber={identity.lap_number}
            />
          </Panel>

          <SessionPanel
            laps={visibleLaps}
            clips={visibleSummaries}
            selectedId={selectedId}
            onSelect={select}
            session={session}
            blind={false}
            cited={cited === 'lapchart'}
          />

          {/* Moved up out of its own full-width row: this column ran ~320px short of the
              plots opposite, and the garage is exactly the height that closes it. It also
              belongs beside the lap chart — both answer "who else, and how does this
              compare" rather than anything about the selected clip. */}
          {!blind && (
            <Panel title="Every driver in this race" meta="routing attention between people, not moments">
              <Garage
                clips={allClips}
                activeKey={sessionId}
                onChoose={chooseSession}
                sessionKeyOf={sessionKeyOf}
              />
            </Panel>
          )}
        </div>

        <div className="span-5 stack">
          <Panel id="track" title="Where on track" meta={`${visibleSummaries.filter((c) => c.track_position).length} located`}>
            <TrackMap
              outline={session?.track_outline ?? []}
              circuit={circuit}
              clips={visibleSummaries}
              selectedId={selectedId}
              onSelect={select}
              live={replay.active && replay.playing}
            />
          </Panel>
          <Panel id="scatter" title="Arousal × Valence" tier="3" meta={`n=${visibleSummaries.length}`}>
            <Scatter clips={visibleSummaries} selectedId={selectedId} onSelect={select} />
          </Panel>
        </div>

        </>
        )}

        {/* Blind mode keeps the lap chart, because lap time is exactly what a pit wall
            already has — only the radio markers go, and that is the whole demonstration.
            It goes full-width here rather than staying in the left column, since the rest
            of that column is switched off. Same for `awaiting`, where the laps are the
            only thing that has happened yet. */}
        {(blind || awaiting) && (
          <div className="span-12">
            <SessionPanel laps={visibleLaps} clips={blind ? [] : visibleSummaries}
                          selectedId={null} onSelect={select} session={session} blind={blind} />
          </div>
        )}

        {/* The garage moved into the lap-chart column above; Same voice stays full-width
            below. Both read voice labels, so both belong behind the Blind Pit Wall —
            leaving a strip coloured by quadrant on screen while claiming the voice channel
            is switched off would give the whole demonstration away. */}

        {/* Reads the WHOLE corpus, not the selected session: the comparison only exists
            across drivers, so it is deliberately outside the session filter. */}
        {!blind && allClips.length > clips.length && (
          <div className="span-12">
            <Panel title="Same voice, different normal" tier="3" meta="differentiator #2, shown not claimed">
              <SameVoice clips={allClips} />
            </Panel>
          </div>
        )}

        <div className="span-12">
          <Brief
            identity={identity}
            clips={summaries}
            session={session}
            clipsById={Object.fromEntries(detailClips.map((c) => [c.identity.clip_id, c]))}
          />
        </div>

        <Attribution />
      </main>
      </div>
      </div>
    </>
  )
}

/**
 * The lap chart and its caveat. Extracted only because it renders in two places now — in
 * the left column normally, full-width under Blind and under `awaiting` — and a second
 * copy of the caveat logic is exactly how the two would drift apart.
 */
function SessionPanel({ laps, clips, selectedId, onSelect, session, blind, cited }) {
  return (
    <Panel
      id="lapchart"
      cited={cited}
      title="Session"
      meta={blind
        ? `${laps.length} laps · lap time only`
        : `${laps.length} laps · radio marked on the same axis`}
    >
      <LapChart laps={laps} clips={clips} selectedId={selectedId} onSelect={onSelect} />
      {!blind && (
        <p className="caveat">
          {session?.correlation?.caveat ??
            'No correlation has been computed. Co-occurrence only — never causation.'}
        </p>
      )}
    </Panel>
  )
}

function BlindPitWall({ invisible, onReveal }) {
  const total = invisible?.total_alerts
  const hidden = (invisible?.invisible ?? 0) + (invisible?.no_pace_data ?? 0)

  return (
    <div className="span-12 panel blind">
      <div className="panel__head">
        <span className="panel__title">Blind pit wall</span>
        <span className="panel__meta muted">voice channel off · lap time only</span>
      </div>
      <div className="panel__body stack">
        <p className="blind__lead">
          This is the session as a conventional pit wall sees it: lap time, tyre, position,
          gaps, flags. Every voice-derived panel is switched off.
        </p>

        {invisible ? (
          <>
            <p className="blind__stat num">
              <b>{hidden}</b> of <b>{total}</b>
              <span className="blind__stat-label"> flagged moments are not visible here</span>
            </p>
            <p className="muted">{invisible.note}</p>
            {invisible.laps?.length > 0 && (
              <ul className="blind__laps">
                {invisible.laps.map((lap) => (
                  <li key={`${lap.lap_number}-${lap.kind}`}>
                    <span className="num">Lap {lap.lap_number}</span> — {lap.kind.replace(/_/g, ' ').toLowerCase()},{' '}
                    {lap.pace_residual_s == null
                      ? 'no comparable lap time at all'
                      : `${lap.pace_residual_s > 0 ? '+' : ''}${lap.pace_residual_s}s vs the tyre model`}
                  </li>
                ))}
              </ul>
            )}
          </>
        ) : (
          <p className="muted">
            No session fixture is loaded, so the comparison cannot be computed. It is derived
            from tyre-age-adjusted pace residuals, not from anything the interface decides.
          </p>
        )}

        <button type="button" className="blind__reveal" onClick={onReveal}>
          Turn the voice channel back on <kbd>B</kbd>
        </button>
      </div>
    </div>
  )
}

function SessionBar({ identity, source, degradedFrom, reason, clipCount, demo, onToggleDemo,
                     blind, onToggleBlind, sessions = [], sessionId, onOpenPicker, onUpload,
                     uploading, uploadError, onChooseSession, onIngested,
                     liveEnabled = true }) {
  // The livery drives the header's accent. Quarantined to identity chrome — see lib/f1.js.
  const team = teamColor(identity.team_name)
  const surname = (identity.driver_full_name ?? '').split(' ').slice(1).join(' ')
  const first = (identity.driver_full_name ?? identity.driver_id ?? '').split(' ')[0]
  const pickable = sessions.length > 1

  return (
    <header className="sessionbar" style={{ '--team': team }}>
      {/* Was a static identity block; now the entry point back into the character-select
          overlay (DriverSelect.jsx) that replaced the racepick dropdown below. Only
          clickable when there is more than one driver-weekend to switch between —
          role="button" over a real <button> because it wraps other elements the way
          TrackMap's plotted calls already do for the same reason. */}
      <div
        className={`sessionbar__id${pickable ? ' is-pickable' : ''}`}
        role={pickable ? 'button' : undefined}
        tabIndex={pickable ? 0 : undefined}
        title={pickable ? 'Change driver' : undefined}
        onClick={pickable ? onOpenPicker : undefined}
        onKeyDown={pickable ? (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onOpenPicker() } } : undefined}
      >
        <Headshot src={identity.headshot_url} acronym={identity.driver_acronym}
                  className="shot--lg" />
        <i className="sessionbar__num num">{identity.driver_number}</i>
        <span className="sessionbar__acr">{identity.driver_acronym}</span>
        <span className="sessionbar__name">
          <span className="sessionbar__first">{first}</span>{' '}
          <b>{surname || identity.driver_id}</b>
        </span>
        <span className="sessionbar__team">{identity.team_name ?? '—'}</span>
      </div>

      <div className="sessionbar__race">
        {sessions.length > 1 ? (
          <SessionPicker
            sessions={sessions}
            sessionId={sessionId}
            onChoose={onChooseSession}
            onIngested={onIngested}
          />
        ) : (
          <strong>{identity.grand_prix}</strong>
        )}
        <span className="sessionbar__racemeta muted">
          {identity.session_date ? `${identity.session_date} · ` : ''}{clipCount} driver clips scored
        </span>
      </div>

      <div className="sessionbar__right">
        {/* Scoring an upload needs torch and the SER model, which the deployed API function
            deliberately does not ship (api/requirements.txt is the web layer only, which is
            what keeps it inside Vercel's size limit). Where that is the case the control
            says so rather than inviting a click that always returns 503.
            Point VITE_LIVE_API_BASE at a host that does carry the models and this enables
            itself — see api.js and docs/deploy.md. */}
        <label
          className={`demobtn${uploading ? ' is-on' : ''}${liveEnabled ? '' : ' is-off'}`}
          style={{ cursor: uploading ? 'wait' : liveEnabled ? 'pointer' : 'not-allowed' }}
          title={liveEnabled
            ? 'Score your own radio clip'
            : 'No live inference host is configured. Run it locally with ENABLE_LIVE=1, or set '
              + 'VITE_LIVE_API_BASE to a deployment that carries the models.'}
        >
          {uploading ? 'Uploading…' : liveEnabled ? 'Upload Audio' : 'Upload (local only)'}
          {!uploading && liveEnabled && <kbd>U</kbd>}
          <input type="file" accept="audio/mpeg, audio/mp3" style={{ display: 'none' }}
                 onChange={onUpload} disabled={uploading || !liveEnabled} />
        </label>
        <span className={`srcpill srcpill--${source}`}>
          <i className="srcpill__dot" />
          {source === SOURCE.LIVE ? 'Live API' : 'Bundled fixtures'}
        </span>
        <button type="button" className={`demobtn${blind ? ' is-on' : ''}`}
                onClick={onToggleBlind} aria-pressed={blind}>
          Blind <kbd>B</kbd>
        </button>
        <button type="button" className={`demobtn${demo ? ' is-on' : ''}`}
                onClick={onToggleDemo} aria-pressed={demo}>
          Demo mode <kbd>D</kbd>
        </button>
        {/* Route links used to sit here, which made them read as peers of the mode
            toggles beside them. They live in the rail now (NavRail.jsx) and this bar
            keeps only what acts on the session in front of you. */}
      </div>

      {degradedFrom && (
        <p className="sessionbar__degraded">
          Backend at <code>{degradedFrom}</code> did not respond ({reason}). Showing bundled
          precomputed fixtures — identical data, served statically.
        </p>
      )}
      {!degradedFrom && source === SOURCE.BUNDLED && !API_BASE && (
        <p className="sessionbar__degraded">
          <code>VITE_API_BASE</code> is not set, so this is reading bundled fixtures. Same data
          the API serves.
        </p>
      )}
      {uploadError && (
        <p className="sessionbar__degraded sessionbar__degraded--error">
          Upload failed: <code>{uploadError}</code>. The rest of the session is unaffected —
          pick a file to try again.
        </p>
      )}
    </header>
  )
}

function Attribution() {
  return (
    <footer className="span-12 attribution">
      <p>
        Audio:{' '}
        <a href="https://huggingface.co/datasets/MikCil/f1-team-radio">MikCil/f1-team-radio</a>,
        CC BY 4.0 — Michele Ciletti. Transcriptions by Cohere Labs. Source audio from Formula 1
        broadcasts. Context from <a href="https://openf1.org">OpenF1</a>, an unofficial community
        API not affiliated with Formula 1. SER model{' '}
        <code>audeering/wav2vec2-large-robust-12-ft-emotion-msp-dim</code>, CC-BY-NC-SA,
        non-commercial.
      </p>
      <p>
        Decision support for driver welfare, not performance management. This is a triage tool,
        not an emotion classifier — it routes attention and shows its reasoning. No accuracy
        figure is quoted <em>for this product</em>, because the hand-labelled validation set
        does not exist yet. The SER model itself has been scored against a labelled public
        corpus of acted speech, which is a different claim and is stated as one:{' '}
        <a href="#/methodology" onClick={(event) => { event.preventDefault(); go(ROUTE.METHODOLOGY) }}>
          how this works, and what it is not evidence of
        </a>.
      </p>
    </footer>
  )
}

function LoadingShell() {
  return (
    <main className="shell" aria-busy="true">
      <div className="span-7 stack">
        <div className="skel" style={{ height: 260 }} />
        <div className="skel" style={{ height: 200 }} />
      </div>
      <div className="span-5 stack">
        <div className="skel" style={{ height: 220 }} />
        <div className="skel" style={{ height: 240 }} />
      </div>
      <span className="sr-only">Loading session</span>
    </main>
  )
}

function ErrorShell({ message }) {
  return (
    <main className="shell">
      <div className="span-12 panel">
        <div className="panel__head">
          <span className="panel__title">Could not load</span>
        </div>
        <div className="panel__body stack">
          <p>Neither the backend nor the bundled fixtures could be read.</p>
          <p className="muted num">{message}</p>
          <p className="muted">
            Bundled fixtures are generated by <code>make score</code>, which writes{' '}
            <code>data/fixtures/</code>. The frontend copies them into <code>public/</code> on
            build.
          </p>
        </div>
      </div>
    </main>
  )
}

function EmptyShell() {
  return (
    <main className="shell">
      <div className="span-12 panel">
        <div className="panel__head">
          <span className="panel__title">Nothing scored yet</span>
        </div>
        <div className="panel__body stack">
          <p>
            The pipeline has not produced any driver clips. That is expected on a fresh clone —
            audio is gitignored and fixtures are generated locally.
          </p>
          <ol className="muted">
            <li><code>python scripts/06_fetch_audio.py</code> — fetch clip audio (~5 MB)</li>
            <li><code>make score</code> — segments → SER → fusion → fixtures</li>
            <li><code>npm run dev</code> — fixtures are copied into <code>public/</code></li>
          </ol>
        </div>
      </div>
    </main>
  )
}
