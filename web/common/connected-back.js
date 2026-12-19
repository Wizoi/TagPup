/**
 * The words a connected account's callback leaves in the address of the page that began its sign-in
 * (`connected=<code>&service=<service>`: tagpup/web/connected_routes.py callback), Settings, Connected accounts
 * (web/workbench/connected.js) or a gathering's Select step (web/tagpup/gathering-sources.js). The page takes them out of
 * its address at once, so a reload says nothing, and asks their sentence of its first read of the connected accounts
 * (GET /api/connected?said=<code>&service=<service>), said once.
 */

/** The page's query `search` without the callback's words: '?a=b', or '' when nothing is left. */
export function withoutCallbackWords(search) {
    const query = new URLSearchParams(search);
    query.delete('connected');
    query.delete('service');
    const left = query.toString();
    return left ? `?${left}` : '';
}

/** The callback's words ({code, service}), taken out of the address at once, which keeps `hash`; null when it holds none. */
export function takeCallbackWords(hash = window.location.hash) {
    const query = new URLSearchParams(window.location.search);
    const code = query.get('connected');
    if (code === null) return null;
    window.history.replaceState(window.history.state, '', window.location.pathname + withoutCallbackWords(window.location.search) + hash);
    return { code, service: query.get('service') || '' };
}

/** GET /api/connected's address, asking the callback's sentence (its `said`) when `back` holds its words. */
export const connectedRead = back => (back ? `/api/connected?${new URLSearchParams({ said: back.code, service: back.service })}`
    : '/api/connected');
