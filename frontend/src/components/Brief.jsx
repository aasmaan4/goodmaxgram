import { clockUTC, isReadable, labelText } from '../lib/format'

/**
 * The thing that leaves the engineer's hands at the end of the session.
 *
 * A dashboard is a tool; a brief is a deliverable. Everything here is read straight off
 * the payload — no new analysis, no generated prose, and deliberately no LLM. Each line
 * names the field it came from, so the document can be checked against the fixtures
 * rather than believed.
 *
 * Native <details> rather than a modal and a piece of state: it is a disclosure widget,
 * the platform has one, and it prints correctly without any work.
 */

// Ranked the same way the tower ranks: distance from this driver's own normal, in either
// direction. A deeply flat reading is as worth a listen as a spike.
const rank = (a, b) => Math.abs(b.arousal) - Math.abs(a.arousal)

export default function Brief({ identity, clips = [], session, clipsById = {} }) {
  if (!clips.length) return null

  const readable = clips.filter((c) => isReadable(c.label))
  const declined = clips.filter((c) => !isReadable(c.label))
  const noSignal = declined.filter((c) => c.label === 'NO_SIGNAL')
  const split = declined.filter((c) => c.label === 'SPLIT')
  const flagged = readable.filter((c) => c.label !== 'CALM').sort(rank)

  const detail = (clip) => clipsById[clip.clip_id] ?? null
  const confounded = readable.filter((c) => detail(c)?.flags?.confounded)

  return (
    <details className="brief">
      <summary className="brief__summary">
        Session brief — {flagged.length} moment{flagged.length === 1 ? '' : 's'} for review
        <span className="muted"> · print or save as PDF</span>
      </summary>

      <article className="brief__body">
        <header className="brief__head">
          <h2>Driver welfare brief</h2>
          <p className="brief__meta num">
            {identity.driver_full_name ?? identity.driver_id} · {identity.grand_prix} ·{' '}
            {clips.length} driver-attributable radio calls
          </p>
        </header>

        <section>
          <h3>Moments for review</h3>
          {flagged.length === 0 ? (
            <p>
              No call in this session read outside the CALM band. That is a finding, not an
              empty result: it means nothing here asked for a second listen.
            </p>
          ) : (
            <ol className="brief__list">
              {flagged.map((clip) => {
                const full = detail(clip)
                const context = full?.context ?? {}
                const support = []
                if (context.brake_variance != null) support.push('car telemetry')
                if (context.overtake_nearby) {
                  const o = context.overtake_nearby
                  support.push(
                    `${o.direction === 'made' ? 'passed' : 'was passed by'} #${o.other_driver_number} ` +
                    `${Math.abs(o.seconds_after_radio)}s ${o.seconds_after_radio >= 0 ? 'after' : 'before'}`
                  )
                }
                if (context.race_control_nearby?.length) support.push('a race-control message')

                return (
                  <li key={clip.clip_id}>
                    <p className="brief__moment">
                      <strong className="num">
                        Lap {clip.lap_number ?? '—'} · {labelText(clip.label)}
                      </strong>{' '}
                      <span className="num muted">
                        arousal {clip.arousal >= 0 ? '+' : ''}{clip.arousal.toFixed(2)}
                        {clip.arousal_ci &&
                          ` (90% ${clip.arousal_ci.low.toFixed(2)} … ${clip.arousal_ci.high.toFixed(2)})`}
                        , confidence {clip.confidence.toFixed(2)}, {clockUTC(clip.message_timestamp_utc)}
                      </span>
                    </p>
                    {full?.transcript?.text && (
                      <p className="brief__quote">“{full.transcript.text}”</p>
                    )}
                    <p className="brief__support muted">
                      {support.length
                        ? `Corroborated by ${support.join('; ')}.`
                        : 'No independent channel corroborates this — voice only.'}
                      {full?.flags?.confounded &&
                        ' Lap is confounded (safety car, rain, or a pit stop), so the lap time is not attributable.'}
                      {full?.flags?.baseline_unstable &&
                        ' Baseline provisional: fewer clips than the stability threshold.'}
                    </p>
                  </li>
                )
              })}
            </ol>
          )}
        </section>

        <section>
          <h3>What could not be read</h3>
          <p>
            {declined.length} of {clips.length} calls were not placed on the axes — the
            pipeline declined rather than guessing, and the two reasons are different.{' '}
            {noSignal.length} carried no readable driver speech at all (NO SIGNAL): a fact
            about the transmission, not about the driver. {split.length} were read, but the
            tone model and the prosody disagreed past the confidence floor (SPLIT).
            {confounded.length > 0 &&
              ` A further ${confounded.length} readable call${confounded.length === 1 ? ' sits' : 's sit'} on a confounded lap.`}
          </p>
        </section>

        {session?.correlation?.caveat && (
          <section>
            <h3>Pace relationship</h3>
            <p className="num brief__caveat">{session.correlation.caveat}</p>
          </section>
        )}

        <footer className="brief__foot">
          <p>
            <strong>Scope.</strong> This is a triage record for driver welfare. It says
            certain moments deserve a human listen. It is not an emotion measurement, not a
            performance assessment, and nothing in it supports a disciplinary, contractual
            or selection decision. No accuracy figure is quoted because the hand-labelled
            validation set does not exist.
          </p>
          <p className="muted">
            Radio: MikCil/f1-team-radio, CC BY 4.0 — Michele Ciletti, transcriptions by
            Cohere Labs, source audio from Formula 1 broadcasts. Context from OpenF1, an
            unofficial community API not affiliated with Formula 1. SER model
            audeering/wav2vec2-large-robust-12-ft-emotion-msp-dim, CC-BY-NC-SA,
            non-commercial.
          </p>
        </footer>
      </article>
    </details>
  )
}
