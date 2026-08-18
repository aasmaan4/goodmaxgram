/**
 * Story Mode — the three-minute demo, as data.
 *
 * PRODUCT.md names "a hackathon judge, 3 minutes, possibly on a projector" as a primary
 * user. This is that user's path through the session, so the demo does not depend on
 * someone remembering the right order under stage pressure.
 *
 * Every beat points at a clip that is actually scored and committed. Nothing here is
 * narration over a static screen: each beat selects a real clip, and the panels render the
 * same payload they always render. If a clip_id ever stops existing, the beat is skipped
 * rather than faked — see useStory.
 *
 * The arc is the race's own. docs/part0-findings.md picked this weekend partly because the
 * Norris/Piastri team-orders standoff is genuinely present in the transcripts, and it is:
 * the session opens with a position dispute and ends with a driver being congratulated
 * while sounding flat.
 *
 * The last beat is the argument. The words are "well done, good load of points, congrats"
 * and the voice reads FATIGUED. A model that classifies the TEXT cannot produce that
 * reading, and a categorical emotion model has no fatigue class to produce it with. It is
 * also one of the two moments the Blind Pit Wall shows lap time could not surface.
 *
 * `focus` names the panel the beat argues FROM, matching a `<Panel id>` in App.jsx. It is
 * not decoration: beat 2's evidence is the Witnesses row inside Driver state, which sits
 * below the fold at 720p, and beat 5's is the lap chart further down still. Without it the
 * tour asserted things that were off screen while it asserted them.
 */

export const STORY = [
  {
    clip_id: '2024_Hungarian_Grand_Prix_LANNOR01_4_20240721_150346',
    lap: 1,
    focus: 'state',
    title: 'The dispute opens',
    caption:
      'Lap 1. A position is contested and the driver reads STRESSED — high arousal, ' +
      'negative valence, against his own baseline rather than a global scale.',
  },
  {
    clip_id: '2024_Hungarian_Grand_Prix_LANNOR01_4_20240721_150439',
    lap: 2,
    focus: 'witnesses',
    title: 'Something else saw it too',
    caption:
      'Lap 2. Race control logged "TURN 1 INCIDENT INVOLVING CAR 1 (VER)" 9.6 seconds ' +
      'before this call. That is corroboration from a channel which has never heard the ' +
      'audio — the strongest kind available here.',
  },
  {
    clip_id: '2024_Hungarian_Grand_Prix_LANNOR01_4_20240721_161953',
    lap: 56,
    focus: 'state',
    title: 'It declines to answer',
    caption:
      'Lap 56. Confidence 0.00, label NO SIGNAL. There is not enough usable driver speech ' +
      'in the clip, so the system refuses rather than guessing. This state is designed, ' +
      'not a failure — and eval/perturbation.py tests that it holds on pure noise.',
  },
  {
    clip_id: '2024_Hungarian_Grand_Prix_LANNOR01_4_20240721_162801',
    lap: 61,
    focus: 'why',
    title: 'The peak',
    caption:
      'Lap 61. The highest arousal of the session. The contribution bars beside it are the ' +
      'exact weight x z used to produce the number — a linear model, so this attribution ' +
      'is not an approximation of the reasoning, it is the reasoning.',
  },
  {
    clip_id: '2024_Hungarian_Grand_Prix_LANNOR01_4_20240721_164251',
    lap: 70,
    focus: 'lapchart',
    title: 'Listen to the last one',
    caption:
      'Lap 70. The words are "well done, good load of points, congrats". The voice reads ' +
      'FATIGUED. Text sentiment would call this positive; a categorical emotion model has ' +
      'no fatigue class at all. This is the moment the project exists for — and lap time ' +
      'could not have surfaced it, because the lap has no comparable pace at all.',
  },
]
