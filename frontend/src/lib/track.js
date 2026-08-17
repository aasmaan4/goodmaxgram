/**
 * The one world -> SVG transform.
 *
 * Both the static call map and the Race Simulation draw the same circuit from the same
 * OpenF1 samples. Two copies of this arithmetic is two chances to be wrong, and the
 * failure mode is silent and awful: cars that orbit half a metre off the racing line, or a
 * circuit outline that does not match the cars driving on it.
 *
 * OpenF1 reports position in tenths of a metre with y increasing north. SVG y increases
 * downward, so the vertical axis is flipped here — once, in this file, and nowhere else.
 */

export const PAD = 40

/**
 * @param {Array<[number, number]>} points world-space samples: the circuit outline
 * @param {number} W SVG viewBox width
 * @returns {{W:number,H:number,px:(x:number)=>number,py:(y:number)=>number}|null}
 */
export function makeProjection(points, W = 600, pad = PAD) {
  if (!points?.length) return null

  const xs = points.map((p) => (Array.isArray(p) ? p[0] : p.x))
  const ys = points.map((p) => (Array.isArray(p) ? p[1] : p.y))
  const x0 = Math.min(...xs)
  const x1 = Math.max(...xs)
  const y0 = Math.min(...ys)
  const y1 = Math.max(...ys)
  const w = x1 - x0 || 1
  const h = y1 - y0 || 1
  const H = Math.round((W * h) / w)

  return {
    W,
    H,
    bounds: { x0, x1, y0, y1, w, h },
    px: (x) => pad + ((x - x0) / w) * (W - pad * 2),
    py: (y) => pad + ((y1 - y) / h) * (H - pad * 2),
  }
}

/**
 * The circuit as ONE path element rather than N circles.
 *
 * Each sample becomes a zero-length subpath (`M x y h 0.01`); with `stroke-linecap: round`
 * that renders as a dot. 1,329 samples then cost one DOM node instead of 1,329.
 */
export function outlinePath(outline, projection) {
  return outline
    .map(([x, y]) => `M${projection.px(x).toFixed(1)} ${projection.py(y).toFixed(1)}h.01`)
    .join('')
}
