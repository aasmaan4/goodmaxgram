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

  return hash.replace(/^#\/?/, '').split('?')[0]
}

export const ROUTE = { HOME: '', METHODOLOGY: 'methodology' }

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
