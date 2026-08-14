import { useEffect, useState } from 'react'
import { loadMethodology } from '../api'
import { go, ROUTE } from '../lib/route'

/**
 * The five numbers that answer "why should I believe any of this", on the instrument.
 *
 * They already existed — `make perturb`, `make generalise`, `make wer`, `make ser` all
 * write them, and `sync-fixtures.mjs` extracts them into methodology.json. But they were
 * only rendered inside the methodology route, some way down an 856-line page, so the
 * answer to the first question a skeptical viewer asks was three clicks and a scroll away.
 *
 * Read from the same fixture the methodology page reads, through the same loader, so the
 * two cannot disagree. Nothing here is computed and nothing is typed in.
 *
 * Every tile carries its caveat inline rather than under the row. That is not decoration:
 * `94/104` is not an accuracy figure and `0.862` is not about race radio, and a number
 * shown without that next to it is the exact overclaim README's "What we won't claim"
 * section exists to prevent. If a tile cannot show its caveat, it does not ship.
 */

// `null` value means the fixture did not carry it — the tile is dropped rather than
// rendered as a dash, because a blank stat reads as a broken pipeline.
function tilesFrom(card) {
  const e = card?.evaluation
  if (!e) return []
  return [
    e.known_answer && {
      key: 'known',
      value: `${e.known_answer.held}/${e.known_answer.total}`,
      label: 'Known-answer tests',
      caveat: 'instrument response, not accuracy',
    },
    e.generalisation && {
      key: 'gen',
      value: `${e.generalisation.tuned_pct}% · ${e.generalisation.held_out_pct}%`,
      label: 'Tuned · held-out',
      caveat: `${e.generalisation.weekends} weekends never tuned on`,
    },
    e.ser && {
      key: 'ser',
      value: e.ser.arousal_auc,
      label: `Arousal AUC on ${e.ser.corpus}`,
      // The one number in the project that is an accuracy figure, and the one most
      // likely to be misquoted. The caveat is the loud one on purpose.
      caveat: 'acted studio speech — NOT race radio',
      warn: true,
    },
    e.asr && {
      key: 'asr',
      value: e.asr.corpus_wer,
      label: 'Our ASR, word error',
      caveat: 'vs machine transcripts, so agreement',
    },
  ].filter(Boolean)
}

export default function Evidence({ compact }) {
  const [card, setCard] = useState(null)

  useEffect(() => {
    let cancelled = false
    loadMethodology()
      .then((payload) => !cancelled && setCard(payload))
      .catch(() => {})
    return () => { cancelled = true }
  }, [])

  const tiles = tilesFrom(card)
  // No fixture, no strip. A credibility row that renders empty is worse than no row.
  if (!tiles.length) return null

  return (
    <section className={`evidence${compact ? ' evidence--compact' : ''}`}
             aria-label="What has been measured">
      <ul className="evidence__row">
        {tiles.map((tile) => (
          <li key={tile.key} className={`evidence__tile${tile.warn ? ' is-warn' : ''}`}>
            <b className="evidence__value num--display">{tile.value}</b>
            <span className="evidence__label">{tile.label}</span>
            <span className="evidence__caveat">{tile.caveat}</span>
          </li>
        ))}
      </ul>
      {!compact && (
        <a className="evidence__more" href="#/methodology"
           onClick={(event) => { event.preventDefault(); go(ROUTE.METHODOLOGY) }}>
          How each was measured →
        </a>
      )}
    </section>
  )
}
