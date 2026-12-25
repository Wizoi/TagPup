/**
 * The connected accounts' services, and the words a connection's callback leaves in the address of the page that began
 * its sign-in (`connected=<code>&service=<service>`: tagpup/web/connected_routes.py callback): a gathering's Select step
 * (web/tagpup/gathering-accounts.js, the gear's Your accounts, and a OneDrive card's Connect or Sign in again), or, for a
 * callback with no ceremony to name a page, Admin's Sign-in and addresses (web/workbench/connected.js). The page takes them out of its
 * address at once, so a reload says nothing, and asks their sentence of its first read of the connected accounts (GET
 * /api/connected?said=<code>&service=<service>), said once. A page that began the sign-in from somewhere of its own
 * names it in its way back (`begun`: the gear's dialog, `accounts`), so the sentence is said where it began.
 */

import { adminAddress } from './rail.js';

/** Where this PC's client of each service is set: Sign-in and addresses, in Admin. */
export const CLIENTS_SET_IN = Object.freeze({ hash: adminAddress('people', 'signin'), where: 'Admin, Sign-in and addresses' });

/** The services, by their name in the routes (connected_accounts.SERVICES, held alike by tests/test_connecting_accounts.py):
 * `at` the service's own name, `ownClient` whether its client has a form of its own (web/workbench/connected.js); Google's
 * is Sign in with Google's, set above it. */
export const SERVICES = Object.freeze([
    { id: 'google', title: 'Google Photos', at: 'Google' },
    { id: 'microsoft', title: 'OneDrive', at: 'Microsoft', scansFolder: true, ownClient: true },
]);

/** The words the callback, and the page's way back, add to its address. */
const WORDS = ['connected', 'service', 'begun'];

/** The page's query `search` without the callback's words: '?a=b', or '' when nothing is left. */
export function withoutCallbackWords(search) {
    const query = new URLSearchParams(search);
    for (const word of WORDS) query.delete(word);
    const left = query.toString();
    return left ? `?${left}` : '';
}

/** This page's address as a sign-in's `next`, the way the service sends the browser back: the callback's words left out,
 * `begun` (when given) naming where on the page it began, and `hash` kept. */
export function signInNext(begun = '', hash = window.location.hash) {
    const query = new URLSearchParams(withoutCallbackWords(window.location.search));
    if (begun) query.set('begun', begun);
    const left = query.toString();
    return window.location.pathname + (left ? `?${left}` : '') + hash;
}

/** The callback's words ({code, service, begun}), taken out of the address at once, which keeps `hash`; null when it holds
 * none. */
export function takeCallbackWords(hash = window.location.hash) {
    const query = new URLSearchParams(window.location.search);
    const code = query.get('connected');
    if (code === null) return null;
    window.history.replaceState(window.history.state, '', window.location.pathname + withoutCallbackWords(window.location.search) + hash);
    return { code, service: query.get('service') || '', begun: query.get('begun') || '' };
}

/** GET /api/connected's address, asking the callback's sentence (its `said`) when `back` holds its words. */
export const connectedRead = back => (back ? `/api/connected?${new URLSearchParams({ said: back.code, service: back.service })}`
    : '/api/connected');
