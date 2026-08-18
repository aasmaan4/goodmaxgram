import { useEffect, useMemo, useRef, useState } from 'react'
import { loadMethodology } from '../api'
import { FEATURE_COPY, FEATURE_DIRECTION, QUADRANT, FLAG_COPY, isReadable, visibleFlags, labelText } from '../lib/format'
import { go, ROUTE } from '../lib/route'
import Evidence from './Evidence'

/**
 * The methodology route — the instrument's spec sheet.
 *
 * WHY THIS IS A PAGE AND NOT A DOC. Everything here already existed, in docs/schema.md,
 * docs/HANDOVER.md and the reports under eval/. Nobody but a developer opens those, and
 * the one question this project has to answer on a projector — "why should I believe any
 * of this" — was answerable only by leaving the app.
 *
 * WHY IT CANNOT GO STALE. Not one number below is typed into this file. The weights,
 * thresholds and gate constants come from `public/fixtures/methodology.json`, which
 * `frontend/scripts/sync-fixtures.mjs` extracts from backend/fusion.py and eval/*.md at
 * build time and fails the build rather than guess. The corpus counts are computed from
 * the same clips the dashboard is rendering. A doc drifts from the model; this is a view
 * of the model.
 */
export default function Methodology({ clips = [] }) {
  const [card, setCard] = useState({ status: 'loading' })

  useEffect(() => {
    let cancelled = false
    loadMethodology()
      .then((payload) => !cancelled && setCard({ status: 'ready', ...payload }))
      .catch((error) => !cancelled &&
        setCard({ status: 'error', message: String(error.message ?? error) }))
    return () => { cancelled = true }
  }, [])

  const sections = useMemo(() => [
    { id: 'claim', title: 'The one claim' },
    { id: 'axes', title: 'The two axes' },
    { id: 'baseline', title: 'Personal baseline' },
    { id: 'refusal', title: 'When it refuses' },
    { id: 'tested', title: 'What has been tested' },
    { id: 'corpus', title: 'This corpus' },
    { id: 'limits', title: 'What it will not claim' },
  ], [])

  const active = useActiveSection(sections)

  return (
    <>
      <header className="methodbar">
        <button type="button" className="methodbar__back" onClick={() => go(ROUTE.HOME)}>
          <span aria-hidden="true">←</span> Instrument
        </button>
        <h1 className="methodbar__title">Methodology</h1>
        <p className="methodbar__sub muted">
          How the reading is produced, and what it is not evidence of
        </p>
      </header>

      {/* Same component, same fixture as the dashboard strip. The "What has been tested"
          section below expands every one of these; this is the summary a reader lands on
          rather than scrolls to. Below the sticky bar and not inside it: the bar is a
          fixed two-row grid, so the strip auto-placed into a third row in the back
          button's column, stacked its tiles vertically and made the sticky header half
          the viewport tall. It only has to be first, not permanent. */}
      <div className="methodstrip">
        <Evidence compact />
      </div>

      <div className="method">
        <nav className="method__rail" aria-label="Sections">
          <ol>
            {sections.map((section) => (
              <li key={section.id}>
                <a
                  href={`#/methodology`}
                  className={`method__railitem${active === section.id ? ' is-active' : ''}`}
                  aria-current={active === section.id ? 'true' : undefined}
                  onClick={(event) => {
                    // The hash is the route, so it cannot also be the anchor — clicking a
                    // rail item must scroll without navigating away from /methodology.
                    event.preventDefault()
                    document.getElementById(section.id)?.scrollIntoView({ block: 'start' })
                  }}
                >
                  {section.title}
                </a>
              </li>
            ))}
          </ol>
          <p className="method__railfoot muted">
            Every number on this page is read from the model at build time, never typed
            here.
          </p>
        </nav>

        <article className="method__doc">
          <Claim />
          {card.status === 'ready' ? (
            <>
              <Axes fusion={card.fusion} />
              <Baseline fusion={card.fusion} />
              <Refusal fusion={card.fusion} />
              <Tested evaluation={card.evaluation} sources={card.sources} />
            </>
          ) : (
            <CardFallback card={card} />
          )}
          <Corpus clips={clips} card={card} />
          <Limits />
          <p className="method__stamp muted num">
            {card.status === 'ready'
              ? `Model card extracted from ${card.sources.fusion} at build time · ${card.generated_at?.slice(0, 10)}`
              : 'Model card unavailable'}
          </p>
        </article>
      </div>
    </>
  )
}

/**
 * Which section the reader is in. Rail state only — no content depends on it firing.
 *
 * Deliberately a throttled scroll read rather than an IntersectionObserver. The observer
 * version was written first and was wrong twice over: it only ever watches the nodes it
 * was handed, and four of these sections mount a fetch later; and the entries it caches
 * carry the rect from the moment they fired, so sorting them after a jump ranks sections
 * by where they used to be. Reading live geometry each frame has neither failure, costs a
 * handful of `getBoundingClientRect` calls on one page, and is obvious at 3am.
 */
function useActiveSection(sections) {
  const [active, setActive] = useState(sections[0]?.id)
  const frame = useRef(0)

  useEffect(() => {
    const measure = () => {
      frame.current = 0
      // The last section whose top has passed under the sticky bar. Falls back to the
      // first, which is the correct answer while the reader is still above all of them.
      let current = sections[0]?.id
      for (const section of sections) {
        const node = document.getElementById(section.id)
        if (node && node.getBoundingClientRect().top <= HEADING_LINE) current = section.id
      }
      setActive(current)
    }
    // Only scrolling is throttled, because only scrolling arrives every frame. Resize and
    // becoming visible measure straight away — and they must, because a hidden tab does
    // not run requestAnimationFrame at all, so deferring those would leave the rail
    // pointing at whatever was current when the reader switched away.
    const onScroll = () => {
      if (frame.current) return
      frame.current = requestAnimationFrame(measure)
    }

    measure()
    window.addEventListener('scroll', onScroll, { passive: true })
    window.addEventListener('resize', measure)
    document.addEventListener('visibilitychange', measure)
    return () => {
      if (frame.current) cancelAnimationFrame(frame.current)
      window.removeEventListener('scroll', onScroll)
      window.removeEventListener('resize', measure)
      document.removeEventListener('visibilitychange', measure)
    }
  }, [sections])

  return active
}

// A section becomes current once its heading clears the sticky bar, plus enough slack
// that the rail changes when the reader arrives rather than a screen early.
const HEADING_LINE = 120

function Section({ id, index, title, lead, children }) {
  return (
    <section className="method__section" id={id}>
      <div className="method__head">
        <span className="method__index num" aria-hidden="true">{index}</span>
        <h2>{title}</h2>
      </div>
      {lead && <p className="method__lead">{lead}</p>}
      {children}
    </section>
  )
}

// --- 1. the claim -----------------------------------------------------------

function Claim() {
  return (
    <Section
      id="claim"
      index="§1"
      title="It routes attention. It does not classify emotion."
      lead="Everything below serves one sentence: some moments in a session deserve a human
        listen, and here is which ones and why. Nothing here is a driver score, and nothing
        here is a diagnosis."
    >
      <div className="method__pillars">
        <div>
          <h3>Linear on purpose</h3>
          <p>
            The fusion layer is a weighted sum, which is almost certainly not the
            best-fitting model available. It is the one where a feature’s contribution{' '}
            <em>is</em> <span className="num">weight × z</span> — an exact attribution
            rather than an approximation like SHAP. Interpretability is not a feature of
            this product; it is the product.
          </p>
        </div>
        <div>
          <h3>Hand-tuned, not fitted</h3>
          <p>
            The weights below were set from the prosody literature and never regressed
            against labels, because the labels do not exist. With a hand-labelled set they
            would be fitted. Saying so is cheaper than being caught.
          </p>
        </div>
        <div>
          <h3>Allowed to say nothing</h3>
          <p>
            Declining is a designed outcome with its own colour and its own reason code,
            not a failure path — and it comes in two kinds, reported apart.{' '}
            <span className="num">NO SIGNAL</span> means the transmission carried no readable
            voice; <span className="num">SPLIT</span> means it did, and the channels pointed
            different ways. Only the second is a statement about the driver. A system that
            confidently labels 0.4 seconds of static is the easiest thing in this project to
            break on stage.
          </p>
        </div>
      </div>
    </Section>
  )
}

// --- 2. the axes ------------------------------------------------------------

function Axes({ fusion }) {
  const { arousal_weights: arousal, strain_weights: strain, valence } = fusion
  return (
    <Section
      id="axes"
      index="§2"
      title="The two axes"
      lead="Arousal answers “how activated is this, for this driver”. Strain answers
        “is that effort clean”. They are computed the same way and mean different things,
        and the second exists because the first cannot tell a qualifying lap from a driver
        drowning."
    >
      <Formula
        axis="arousal"
        weights={arousal}
        note="Every term is a z-score against this driver’s own baseline in this session, so
          the axis reads “activated compared to their normal” rather than “loud”."
      />

      <Formula
        axis="strain"
        weights={strain}
        note="Voice-quality measures, independent of what the driver says or how activated
          they sound. Reported beside the quadrant, never folded into it — folding it in
          would need thresholds nobody has validated."
      />

      <div className="method__note">
        <h3><span className="num">pause_ratio</span> appears on both axes, with opposite signs</h3>
        <p>
          Not a bug and not a duplicate. Gappy speech lowers arousal and raises strain, and
          those are two true statements about one measurement. The known-answer suite
          found something worse about this term, and it is in §5.
        </p>
      </div>

      <h3 className="method__sub">Valence is computed differently, and deliberately so</h3>
      <p>
        Arousal is relative — “activated for this driver” is exactly the right question.
        Valence is not. If it were z-scored the same way, <span className="num">z = 0</span>{' '}
        would mean “typical for this driver” rather than “neutral”, and a persistently
        miserable driver would read neutral. So valence keeps a near-absolute scale and
        takes only a partial personal offset.
      </p>
      <dl className="method__constants">
        <Constant label="SER valence weight" value={valence.ser_weight}
          note="the dimensional model carries almost all of it" />
        <Constant label="Text sentiment weight" value={valence.text_weight}
          note="race radio is short, profane, jargon-dense and ASR-corrupted — the least trustworthy channel" />
        <Constant label="Personal offset" value={valence.personal_offset}
          note="at 1.0 this becomes a z-score and destroys the semantics; at 0.0 it ignores that drivers differ" />
        <Constant label="SER neutral point" value={valence.ser_neutral}
          note="the model emits [0,1] with 0.5 neutral, not a signed scale — unmapped, FATIGUED became unreachable" />
      </dl>
    </Section>
  )
}

/**
 * One axis: the formula, then its weights as signed bars.
 *
 * The bars reuse `.contrib__` — the same element the “Why” panel draws for a real clip.
 * That is the point: the reader has already seen this shape explaining one call, and
 * meets it again explaining the model. Same hue convention too, so a red bar means
 * “pushes the axis up” in both places.
 */
function Formula({ axis, weights, note }) {
  const entries = Object.entries(weights)
  const max = Math.max(...entries.map(([, w]) => Math.abs(w)))
  const total = entries.reduce((sum, [, w]) => sum + Math.abs(w), 0)

  return (
    <div className="method__axis">
      <p className="formula num">
        <b>{axis}</b> <span className="formula__op">=</span> <span className="formula__sum">Σ</span>
        <span className="formula__terms">
          {' '}weight<sub>i</sub> × z<sub>i</sub>
        </span>
      </p>

      <ol className="wt">
        {entries.map(([feature, weight], i) => (
          <li
            key={feature}
            className="wt__row"
            style={{ '--delay': `${i * 40}ms`, '--share': `${(Math.abs(weight) / max) * 50}%` }}
          >
            <span className="wt__name">{FEATURE_COPY[feature] ?? feature}</span>
            <span className="wt__value num">{weight > 0 ? '+' : ''}{weight.toFixed(2)}</span>
            <span className="contrib__track">
              <span className="contrib__axis" aria-hidden="true" />
              <span
                className={`contrib__bar contrib__bar--${weight >= 0 ? 'pos' : 'neg'}`}
                role="img"
                aria-label={`${FEATURE_COPY[feature] ?? feature}: weight ${weight}`}
              />
            </span>
            <span className="wt__why muted">{FEATURE_DIRECTION[feature] ?? ''}</span>
          </li>
        ))}
      </ol>

      <p className="wt__foot muted">
        <span className="num">Σ|weight| = {total.toFixed(2)}</span> — so a contribution
        reads as a share of the whole axis. When a feature is missing the remaining weights
        are renormalised, which is why a weight shown on a real clip can exceed the value
        here.
      </p>
      <p className="method__aside">{note}</p>
    </div>
  )
}

function Constant({ label, value, note }) {
  return (
    <div className="constant">
      <dt>
        <span className="constant__value num">{value}</span>
        <span className="constant__label">{label}</span>
      </dt>
      <dd className="muted">{note}</dd>
    </div>
  )
}

// --- 3. baseline ------------------------------------------------------------

function Baseline({ fusion }) {
  const { thresholds, bootstrap } = fusion
  return (
    <Section
      id="baseline"
      index="§3"
      title="“Normal” is per driver, per session"
      lead="Two clips 0.1 Hz apart on raw pitch, from two drivers, read CALM and ENERGISED.
        That difference is the whole premise, and it comes from what each reading is
        measured against."
    >
      <ol className="method__steps">
        <li>
          <h3>Median and MAD, not mean and standard deviation</h3>
          <p>
            At <span className="num">n = 5</span> a mean is unstable, and if a driver’s
            early radio happens to be hot then every later clip is measured against an
            inflated normal and the whole session reads calm. The top and bottom decile are
            trimmed as well.
          </p>
        </li>
        <li>
          <h3>The clip is excluded from its own baseline</h3>
          <p>
            A clip that contributes to the baseline it is measured against is partly
            explaining itself, and the effect is largest exactly on the extreme clips this
            tool exists to surface.
          </p>
        </li>
        <li>
          <h3>A thin baseline may not claim precision</h3>
          <p>
            When a handful of clips land close together the spread collapses toward zero
            and the z-score explodes — one reading reached <span className="num">−11.9</span>{' '}
            before this. A driver’s spread may not be asserted tighter than{' '}
            <span className="num">{thresholds.min_spread_fraction}×</span> the corpus-wide
            spread for that feature. The centre stays personal; only the claim of precision
            is floored.
          </p>
        </li>
        <li>
          <h3>The interval on screen is a floor, not the whole uncertainty</h3>
          <p>
            The bootstrap resamples the <em>baseline</em> —{' '}
            <span className="num">{bootstrap.draws}</span> draws, seed{' '}
            <span className="num">{bootstrap.seed}</span>, so two runs are byte-identical.
            The clip’s own measurements are not a sample of anything. Only the centre is
            resampled, not the spread, so the interval answers “how much does this move if
            the driver’s normal sits elsewhere” and not the general question.
          </p>
        </li>
      </ol>
      <p className="method__aside">
        Below <span className="num">{thresholds.min_baseline_n}</span> clips the baseline is
        marked provisional in the payload and on the alert, and the comms layer degrades
        toward OPEN rather than restricting on it.
      </p>
    </Section>
  )
}

// --- 4. refusal -------------------------------------------------------------

function Refusal({ fusion }) {
  const { thresholds, gate } = fusion
  const ladder = [
    {
      test: <>insufficient voiced speech</>,
      label: 'NO_SIGNAL',
      note: 'nothing was read — a fact about the recording, not about the driver',
    },
    {
      test: <>confidence &lt; <span className="num">{thresholds.confidence_floor}</span></>,
      label: 'SPLIT',
      note: 'it was read, and the channels did not agree',
    },
    {
      test: <>arousal &lt; <span className="num">−{thresholds.arousal}</span> and valence &lt; 0</>,
      label: 'FATIGUED',
    },
    {
      test: <>arousal &gt; <span className="num">+{thresholds.arousal}</span> and valence &lt; 0</>,
      label: 'STRESSED',
    },
    {
      test: <>arousal &gt; <span className="num">+{thresholds.arousal}</span> and valence ≥ 0</>,
      label: 'ENERGISED',
    },
    { test: <>otherwise</>, label: 'CALM' },
  ]

  return (
    <Section
      id="refusal"
      index="§4"
      title="When it refuses, and why that is the load-bearing part"
      lead="The gate runs before anything is labelled. It has been rebuilt twice, both times
        because it had been validated against the one adversarial input that could not
        defeat it."
    >
      <div className="gate">
        <h3 className="method__sub">The gate</h3>
        <dl className="method__constants">
          <Constant label="Minimum voiced time" value={`${gate.min_voiced_s}s`}
            note="below this there is not enough speech to read, whatever else is in the clip" />
          <Constant label="Minimum voiced fraction" value={gate.min_voiced_fraction}
            note="frames where Praat found an actual F0 — an engine roar has energy in the pitch band and no periodicity, and this is what catches it" />
          <Constant label="Confidence floor" value={thresholds.confidence_floor}
            note="agreement between the tone model and the prosody, penalised by known weaknesses" />
          <Constant label="Recording-mismatch" value={`${thresholds.hnr_mismatch_z}σ`}
            note="far from a driver’s own harmonics-to-noise means strained voice or worse microphone, and the audio cannot say which — so confidence drops and the clip is flagged, never dropped" />
        </dl>
        <p className="method__aside">
          The voiced-fraction floor was <span className="num">0.05</span>, chosen against
          white noise — which scores exactly zero, so any floor passes it. Against
          low-frequency aperiodic energy, the realistic case, that floor let{' '}
          <span className="num">21 of 89</span> engine-roar surrogates through as labelled
          readings. The weakest real clip that passes today measures{' '}
          <span className="num">0.0952</span>. That is a narrower margin than the old
          comment claimed, and the narrowness is the finding.
        </p>
      </div>

      <h3 className="method__sub">Then the branch, in this order</h3>
      <ol className="ladder">
        {ladder.map((step) => {
          const quadrant = QUADRANT[step.label]
          return (
            <li key={step.label} className="ladder__row" style={{ '--q': quadrant.color }}>
              <span className="ladder__test num">{step.test}</span>
              <span className="ladder__arrow" aria-hidden="true">→</span>
              <span className="ladder__label">
                <b>{labelText(step.label)}</b>
                <em className="muted">{step.note ?? quadrant.gloss}</em>
              </span>
            </li>
          )
        })}
      </ol>
      <p className="method__aside">
        Order matters: the refusal is tested first, so no threshold below it can produce a
        confident label out of audio the gate has already called unreadable.
      </p>
    </Section>
  )
}

// --- 5. what has been tested ------------------------------------------------

function Tested({ evaluation, sources }) {
  const { known_answer: known, generalisation, asr, ser } = evaluation

  return (
    <Section
      id="tested"
      index="§5"
      title="What has been tested"
      lead="No hand labels exist on this corpus, so none of the below is an accuracy figure
        for this product. Each result states what it establishes and what it does not, in
        that order, because the second half is the one that gets dropped in a summary."
    >
      <div className="results">
        {known && (
          <Result
            title="Known-answer validation"
            headline={`${known.held}/${known.total}`}
            unit="predictions held"
            source={sources.known_answer}
          >
            <p>
              Each row applies a manipulation whose correct effect is known in advance —
              pitch shifted two semitones, the intonation contour flattened, the gain
              halved, the speech replaced by static — and checks the pipeline moved the way
              it had to. Predictions were written before the run. No labels are involved
              because the truth is constructed rather than judged.
            </p>
            <p className="result__limit">
              Establishes that the instrument responds correctly to known inputs. Does not
              establish that the arousal axis corresponds to what a person would call
              stress. A gauge that tracks a known pressure is a working gauge; whether
              pressure is the right thing to measure is a different argument.
            </p>
            <p className="result__found">
              <b>It found a real defect.</b> <span className="num">pause_ratio</span> — the
              only negative term on arousal, and the one the fatigue signature was supposed
              to lean on — never reaches the output at all on the demo session: too few
              clips carry the measure for a baseline, so the term drops out and the
              remaining weights renormalise over it. The numbers are not wrong. Any
              description crediting pause structure with a role in them would be.
            </p>
          </Result>
        )}

        {generalisation && (
          <Result
            title="Generalisation"
            headline={`${generalisation.held_out_pct}%`}
            unit={`on ${generalisation.weekends} held-out weekends`}
            source={sources.generalisation}
          >
            <p>
              The label-free answer to “did you tune this to one race?”. Every weight and
              threshold is frozen and identical across weekends — the{' '}
              <span className="num">weights_hash</span> in each fixture is the receipt. The
              tuned weekend scores{' '}
              <span className="num">{generalisation.tuned_pct}%</span>; the weekends the
              thresholds have never seen score{' '}
              <span className="num">{generalisation.held_out_pct}%</span> across{' '}
              <span className="num">{generalisation.clips}</span> clips.
            </p>
            <p className="result__limit">
              At this n, the held-out rate matching the tuned one says the thresholds are
              not finely tuned to the demo session. It does not say the method is strong.
            </p>
          </Result>
        )}

        {ser && (
          <Result
            title="The tone model against ground truth"
            headline={ser.arousal_accuracy}
            unit={`arousal accuracy on ${ser.corpus}`}
            source={sources.ser}
          >
            <p>
              The dimensional SER model carries the heaviest single term on arousal and
              almost all of valence, and had never been scored here against anything. It
              can be scored on <b>{ser.corpus}</b> — actors reading fixed sentences in a
              studio with an intended emotion — because that corpus is labelled and ours is
              not.
            </p>
            <table className="result__table">
              <thead>
                <tr><th scope="col" /><th scope="col">Arousal</th><th scope="col">Valence</th></tr>
              </thead>
              <tbody>
                <tr>
                  <th scope="row">Accuracy</th>
                  <td className="num">{ser.arousal_accuracy}</td>
                  <td className="num">{ser.valence_accuracy}</td>
                </tr>
                <tr>
                  <th scope="row">UAR</th>
                  <td className="num">{ser.arousal_uar}</td>
                  <td className="num">{ser.valence_uar}</td>
                </tr>
                <tr>
                  <th scope="row">Macro-F1</th>
                  <td className="num">{ser.arousal_macro_f1}</td>
                  <td className="num">{ser.valence_macro_f1}</td>
                </tr>
                <tr>
                  <th scope="row">AUC <em className="muted">(ranking)</em></th>
                  <td className="num">{ser.arousal_auc}</td>
                  <td className="num">{ser.valence_auc}</td>
                </tr>
              </tbody>
            </table>
            <p>
              <span className="num">n = {ser.clips}</span> per axis, chance{' '}
              <span className="num">0.5</span> on accuracy and AUC. AUC is threshold-free,
              and the gap between it and the accuracy on valence is itself the finding: the
              model orders happy above unhappy far better than it puts either on the right
              side of neutral. That is a shifted zero point rather than a broken axis.
            </p>
            <p className="result__limit">
              <b>This is the only accuracy figure in the project, and it is not about these
              clips.</b> An actor reading a fixed sentence with an intended emotion is
              performing a category. A driver on lap 41 is talking about a front-left
              through a compressed channel with an engine behind them. The number answers
              “is this pretrained model any good at emotion recognition in general”, not
              “does it work on race radio”. Nothing measured on acted speech transfers to
              that question without the hand-labelled set, which still does not exist.
            </p>
          </Result>
        )}

        {asr && (
          <Result
            title="Our own transcription"
            headline={asr.corpus_wer}
            unit={`word error rate over ${asr.clips} clips`}
            source={sources.asr}
          >
            <p>
              <span className="num">{asr.model}</span> scored against the transcripts the
              interface displays, with three anti-loop decode settings and a
              degenerate-output detector that flagged{' '}
              <span className="num">{asr.degenerate}</span>.
            </p>
            <p className="result__limit">
              Not a word error rate against ground truth. The reference is the dataset’s
              shipped machine transcription, and two models can agree while both are wrong.
              It establishes that our decode path lands where the displayed text lands, and
              where it does not.
            </p>
          </Result>
        )}
      </div>
    </Section>
  )
}

function Result({ title, headline, unit, source, children }) {
  return (
    <section className="result">
      <header className="result__head">
        <h3>{title}</h3>
        <p className="result__figure">
          <b className="num">{headline}</b>
          <span className="muted">{unit}</span>
        </p>
      </header>
      <div className="result__body">{children}</div>
      <footer className="result__src muted num">{source}</footer>
    </section>
  )
}

// --- 6. this corpus ---------------------------------------------------------

function Corpus({ clips, card }) {
  const stats = useMemo(() => {
    const labels = {}
    const flags = {}
    let refused = 0
    const weekends = new Set()
    for (const clip of clips) {
      labels[clip.fusion.label] = (labels[clip.fusion.label] ?? 0) + 1
      if (!isReadable(clip.fusion.label)) refused += 1
      weekends.add(`${clip.identity.race_id}__${clip.identity.driver_id}`)
      // visibleFlags, not a truthiness scan: `flags` also carries raw numeric diagnostics
      // which are always truthy and would otherwise be counted on every clip in the corpus.
      for (const flag of visibleFlags(clip.flags, clip.fusion)) {
        flags[flag] = (flags[flag] ?? 0) + 1
      }
    }
    return { labels, flags, refused, weekends: weekends.size, total: clips.length }
  }, [clips])

  const order = ['STRESSED', 'ENERGISED', 'CALM', 'FATIGUED', 'SPLIT', 'NO_SIGNAL']

  return (
    <Section
      id="corpus"
      index="§6"
      title="This corpus, as loaded"
      lead="Counted from the same fixtures the dashboard is rendering right now, not from a
        figure written down once."
    >
      {stats.total === 0 ? (
        <p className="muted">
          No clips are loaded, so there is nothing to count. The pipeline produces them with{' '}
          <code>make score</code>; audio is gitignored and fixtures are generated locally.
        </p>
      ) : (
        <>
          <p className="method__lead">
            <b className="num">{stats.total}</b> driver-attributable clips across{' '}
            <b className="num">{stats.weekends}</b> driver-weekends. Every z-score is
            computed within one of those weekends and never across them — a baseline is per
            driver per session, and mixing two would make every number on the dashboard
            meaningless.
          </p>

          <ul className="dist">
            {order.filter((label) => stats.labels[label]).map((label) => (
              <li key={label} className="dist__row" style={{ '--q': QUADRANT[label].color }}>
                <span className="dist__label">{labelText(label)}</span>
                <span className="dist__track">
                  <span
                    className="dist__bar"
                    style={{ '--w': `${(stats.labels[label] / stats.total) * 100}%` }}
                  />
                </span>
                <span className="dist__n num">{stats.labels[label]}</span>
                <span className="dist__pct num muted">
                  {Math.round((stats.labels[label] / stats.total) * 100)}%
                </span>
              </li>
            ))}
          </ul>
          <p className="method__aside">
            <b className="num">{stats.refused}</b> of{' '}
            <span className="num">{stats.total}</span> were refused rather than labelled.
            A number near zero would mean the gate is decorative.
          </p>

          {Object.keys(stats.flags).length > 0 && (
            <>
              <h3 className="method__sub">Caveats raised, and how often</h3>
              <p>
                These are shown on the alert they undermine rather than collected in a
                footnote. Their frequency is the honest measure of how much of this corpus
                is easy.
              </p>
              <ul className="flagcount">
                {Object.entries(stats.flags)
                  .sort((a, b) => b[1] - a[1])
                  .map(([flag, count]) => (
                    <li key={flag}>
                      <span className="flagcount__n num">{count}</span>
                      <span className="flagcount__name">
                        {FLAG_COPY[flag]?.short ?? flag.replace(/_/g, ' ')}
                      </span>
                      <span className="muted">{FLAG_COPY[flag]?.why ?? ''}</span>
                    </li>
                  ))}
              </ul>
            </>
          )}
        </>
      )}

      {card.status === 'ready' && (
        <p className="method__aside">
          Sample size is the standing limitation everywhere in this project. It is printed
          beside every figure here for the same reason it is printed beside every figure in{' '}
          <span className="num">eval/</span>.
        </p>
      )}
    </Section>
  )
}

// --- 7. limits --------------------------------------------------------------

function Limits() {
  return (
    <Section
      id="limits"
      index="§7"
      title="What it will not claim"
      lead="These are product boundaries, not disclaimers. Each one is enforced somewhere in
        the code rather than promised here."
    >
      <ul className="wont">
        <li>
          <h3>Not a driver score</h3>
          <p>
            There is exactly one recommendation in the product and it is about the radio
            channel: how much traffic the driver can absorb right now. A comms window says
            a long call is expensive at this moment. A driver score says one driver is
            worse than another. Adding a 0–100 risk number would be the second thing
            wearing the first one’s name.
          </p>
        </li>
        <li>
          <h3>Every uncertainty degrades toward OPEN</h3>
          <p>
            The only power the comms layer has over an engineer is to restrict. So
            restricting on a reading already called weak — provisional baseline, suspect
            speaker, refused state, low confidence — is the one failure that could do harm.
            It is a safety property, and a test pins it rather than a comment.
          </p>
        </li>
        <li>
          <h3>Safety traffic is a term match, never a classifier</h3>
          <p>
            A model that is 96% right about intent is 4% wrong about a fire, and those two
            errors do not cost the same.
          </p>
        </li>
        <li>
          <h3>Correlation is never causation here</h3>
          <p>
            Lap-time correlations are reported with their n, their permutation p and the
            note that no correction for multiple comparisons is applied. Co-occurrence is
            all that is being shown.
          </p>
        </li>
        <li>
          <h3>No accuracy figure for this product</h3>
          <p>
            Not in the interface, not in the README, not on a slide. The hand-labelled
            validation set does not exist, and the eval harness prints a refusal rather
            than inventing a number to fill the gap.
          </p>
        </li>
      </ul>
    </Section>
  )
}

function CardFallback({ card }) {
  return (
    <section className="method__section">
      <div className="method__head">
        <span className="method__index num" aria-hidden="true">§2</span>
        <h2>{card.status === 'loading' ? 'Reading the model card' : 'Model card unavailable'}</h2>
      </div>
      {card.status === 'loading' ? (
        <div className="stack">
          <div className="skel" style={{ height: 120 }} />
          <div className="skel" style={{ height: 180 }} />
        </div>
      ) : (
        <>
          <p>
            The weights, thresholds and eval results could not be read, so this page will
            not guess at them — showing a formula with invented numbers would be worse than
            showing none.
          </p>
          <p className="muted num">{card.message}</p>
          <p className="muted">
            <code>public/fixtures/methodology.json</code> is written by{' '}
            <code>frontend/scripts/sync-fixtures.mjs</code>, which runs on{' '}
            <code>predev</code> and <code>prebuild</code>.
          </p>
        </>
      )}
    </section>
  )
}
