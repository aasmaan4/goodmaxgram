import { isReadable, labelText } from '../lib/format'
/**
 * How many independent channels support this moment.
 *
 * Every fact here is already on screen somewhere — in the context strip, the alert list,
 * the lap chart. What it adds is the count, in one place, which is the actual answer to
 * the hardest question a judge asks: "how do you know this is real and not noise?"
 *
 * The three channels share no preprocessing, no model and no failure mode:
 *
 *   voice    the fusion output itself — the microphone
 *   car      brake variance from telemetry — the driver's hands, never heard by the model
 *   timing   an overtake or a race-control message near the call — the timing feed
 *
 * One witness is reported as loudly as three. A moment supported only by the voice is
 * exactly the moment a reader should treat most carefully, and hiding that would invert
 * the point of the panel.
 */

const CHANNELS = [
  {
    key: 'voice',
    label: 'Voice',
    detail: 'the reading itself',
    // Present whenever the pipeline was willing to commit to a label at all.
    test: (clip) => isReadable(clip.fusion.label) && clip.fusion.confidence > 0,
    describe: (clip) => `${labelText(clip.fusion.label)} at ${clip.fusion.confidence.toFixed(2)} confidence`,
  },
  {
    key: 'car',
    label: 'Car',
    detail: 'brake variance',
    test: (clip) => clip.context?.brake_variance != null,
    describe: (clip) => `brake variance ${clip.context.brake_variance.toFixed(1)} — from telemetry, not audio`,
  },
  {
    key: 'timing',
    label: 'Timing',
    detail: 'overtake or race control',
    test: (clip) => Boolean(clip.context?.overtake_nearby || clip.context?.race_control_nearby?.length),
    describe: (clip) => {
      const overtake = clip.context?.overtake_nearby
      if (overtake) {
        const when = overtake.seconds_after_radio
        return `${overtake.direction === 'made' ? 'passed' : 'was passed by'} #${overtake.other_driver_number}, ` +
          `${Math.abs(when)}s ${when >= 0 ? 'after' : 'before'} the call`
      }
      const rc = clip.context.race_control_nearby[0]
      return `race control: ${(rc.message ?? rc.category ?? 'message').toLowerCase()}`
    },
  },
]

export default function Witnesses({ clip }) {
  if (!clip) return null
  const present = CHANNELS.filter((c) => c.test(clip))

  return (
    // The id is Story Mode's scroll target: beat 2 argues from these channels, and they
    // sit near the bottom of a tall panel — centring the panel is not the same as showing
    // the row the caption is about.
    <div className="witnesses" id="panel-witnesses">
      <div className="witnesses__head">
        <span className="label">Independent channels</span>
        <span className="witnesses__count num">{present.length}/3</span>
      </div>

      <ul className="witnesses__list">
        {CHANNELS.map((channel) => {
          const on = channel.test(clip)
          return (
            <li key={channel.key} className={`witnesses__item${on ? ' is-on' : ''}`}>
              <span className="witnesses__dot" aria-hidden="true" />
              <span className="witnesses__label">{channel.label}</span>
              <span className="witnesses__detail muted">
                {on ? channel.describe(clip) : `no ${channel.detail} for this call`}
              </span>
            </li>
          )
        })}
      </ul>

      {/* Three cases, not two. At zero the voice channel is off precisely because the
          pipeline declined to read the clip, so "only the voice supports this" would be
          the opposite of what happened. */}
      <p className="witnesses__note muted">
        {present.length >= 2
          ? 'These channels share no model and no failure mode, so agreement between them is not circular.'
          : present.length === 1
            ? 'One channel only. Treat it as a prompt to listen, not as evidence.'
            : 'Nothing supports this moment — the voice reading was declined and no other channel ' +
              'has anything to say. It is in the list for completeness, not as a finding.'}
      </p>
    </div>
  )
}
