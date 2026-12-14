// An app opened inside Overblik gets ?embed=overblik in its address.
// Then it hides its own logo line, keeps its bottom bar, and remembers the
// mode for the rest of the visit (links inside the app drop the query).

const KEY = 'overblik-embed';

export function isEmbedded(url: URL = new URL(location.href)): boolean {
  if (url.searchParams.get('embed') === 'overblik') {
    try { sessionStorage.setItem(KEY, '1'); } catch { /* private mode */ }
    return true;
  }
  try { return sessionStorage.getItem(KEY) === '1'; } catch { return false; }
}

/** Mark <html> so CSS can hide parts in embed mode: html[data-embed] .brand { display: none } */
export function applyEmbed(): boolean {
  const on = typeof location !== 'undefined' && isEmbedded();
  if (on) document.documentElement.dataset.embed = 'overblik';
  return on;
}

/** Tell Overblik which page the app shows, so the strip and "back" stay right. */
export function reportPath(path: string = location.pathname): void {
  if (window.parent !== window) window.parent.postMessage({ overblik: 1, type: 'path', path }, '*');
}
