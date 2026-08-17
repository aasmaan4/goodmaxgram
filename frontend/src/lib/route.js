import { useEffect, useState } from 'react'

/**
 * The whole router. Two routes, one hash, no dependency.
 *
 * A router library would be eleven kilobytes and a build-config change to serve one
 * additional page, and this app is deployed as static files behind a CDN — a path-based
 * route would also need a rewrite rule per host, which is a second place to keep in sync.
 * The hash needs neither and is shareable, bookmarkable and back-button-correct.
 *
 * `hashchange` covers every way the hash can move: a link, the back button, or someone
 * editing the address bar.
 */
export function useHashRoute() {
  const [hash, setHash] = useState(() => window.location.hash)

  useEffect(() => {
    const onChange = () => setHash(window.location.hash)
    window.addEventListener('hashchange', onChange)
    return () => window.removeEventListener('hashchange', onChange)
  }, [])

  const path = hash.replace(/^#\/?/, '').split('?')[0]
  // `methodology` and `race` are pages. Everything else — including a deep link — is the
  // dashboard, so an unrecognised hash lands on the instrument rather than nowhere.
  const head = path.split('/')[0]
  return PAGES.has(head) ? head : ROUTE.HOME
}

export const ROUTE = { HOME: '', RACE: 'race', METHODOLOGY: 'methodology' }

const PAGES = new Set([ROUTE.RACE, ROUTE.METHODOLOGY])

/**
 * `#/s/<sessionKey>/c/<clipId>` — which driver-weekend and which call.
 *
 * Read once, at startup, and never again: after that the hash follows the selection
 * rather than driving it. Making it two-way would mean every arrow-key press through the
 * tower pushed a history entry, and the back button would then walk the tower backwards
 * instead of leaving the page.
 *
 * Returns nulls for anything it does not recognise. A stale or hand-edited link falls
 * back to the default session rather than rendering an empty dashboard.
 */
export function readDeepLink() {
  const parts = window.location.hash.replace(/^#\/?/, '').split('?')[0].split('/')
  const at = (key) => (parts[0] === key ? parts[1] : parts[2] === key ? parts[3] : null)
  return {
    sessionId: parts[0] === 's' ? decodeURIComponent(parts[1] ?? '') || null : null,
    clipId: at('c') ? decodeURIComponent(at('c')) : null,
  }
}

/**
 * Mirror the current selection into the address bar without touching history, so the
 * link is always copyable but the back button still means "leave", not "undo one clip".
 */
export function writeDeepLink(sessionId, clipId) {
  if (!sessionId) return
  const next = `#/s/${encodeURIComponent(sessionId)}${clipId ? `/c/${encodeURIComponent(clipId)}` : ''}`
  if (window.location.hash !== next) {
    window.history.replaceState(null, '', next)
  }
}

/**
 * Navigating within the app. Assigning `location.hash` fires `hashchange` for us, so
 * there is no state to push by hand — but the browser also restores the scroll position
 * of whatever the previous hash pointed at, which on a route change means landing
 * halfway down the new page. Reset it explicitly.
 */
export function go(route) {
  window.location.hash = route ? `/${route}` : '/'
  window.scrollTo({ top: 0, behavior: 'instant' })
}
