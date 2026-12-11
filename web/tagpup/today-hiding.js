/**
 * Hiding from Today (docs/plans/on-this-day.md, cut 5b): a photo (from its print or the print shown large), a person
 * (from the cloud) or a month-day of every year (from the bar), each one change of the library's settings and so a line
 * of its History (POST /api/today/hide); the toast says so, with Undo -- an unhide, a change of its own (POST
 * /api/today/unhide), as the Hidden sheet's Unhide is.
 *
 * Nothing on the page moves until the server has answered; then Today and its cloud are read again (upper.todayChanged),
 * since the server is the one that knows what Today shows. A change that fails says why in the toast and moves nothing;
 * one answered for a library left since, or after Today was closed, is dropped. A second hide while the first is out is
 * sent at once: the server makes each on the list as it is then (#3935), and the toast offers the Undo of the last.
 */
import { api, libraryIn } from './common/api.js';
import { buildElement, replaceContent } from './common/dom.js';
import { state } from './state.js';
import { upper } from './hooks.js';

const JSON_HEADERS = { 'Content-Type': 'application/json' };
/** How long the toast stays, in ms. */
export const TOAST_MS = 10000;

const byId = (id) => document.getElementById(id);

/** Is Today still open on the library a request was sent from? */
function stillOn(library) {
    return state.today.open && library === libraryIn(window.location.pathname);
}

/** The toast: `text`, with a button (`label`, `act`) when there is one; a failure in the problem's colour. */
function toast(text, { label = '', act = null, problem = false } = {}) {
    const box = byId('today-toast');
    clearTimeout(state.today.toastTimer);
    const button = label ? buildElement('button', { className: 'today-pill', text: label, attrs: { type: 'button' } }) : null;
    if (button) {
        button.addEventListener('click', () => {
            box.hidden = true;
            act();
        }, { once: true });
    }
    replaceContent(box, buildElement('span', { text }), button);
    box.classList.toggle('problem', problem);
    box.hidden = false;
    state.today.toastTimer = setTimeout(() => { box.hidden = true; }, TOAST_MS);
}

/** Put the toast away (Today closed). */
export function dropToast() {
    clearTimeout(state.today.toastTimer);
    byId('today-toast').hidden = true;
}

/**
 * Ask the server to `route` ("hide" or "unhide") {kind: key}: resolves true once it has (and the page has asked Today
 * again), false when it failed or was answered for a library left since. `said(changed)` is the toast's sentence.
 */
function change(route, kind, key, said, undo) {
    const library = libraryIn(window.location.pathname);
    return api.fetch(`/api/today/${route}`, { method: 'POST', headers: JSON_HEADERS, body: JSON.stringify({ [kind]: key }) })
        .then(res => api.answered(res, `TagPup could not ${route} it.`))
        .then(reply => {
            if (!stillOn(library)) return false;
            toast(said(reply.changed), reply.changed && undo ? { label: 'Undo', act: undo } : {});
            upper.todayChanged();
            return true;
        }, err => {
            if (!stillOn(library)) return false;
            toast(err && err.said ? err.message : `TagPup did not answer: nothing was ${route === 'hide' ? 'hidden' : 'shown again'}.`,
                { problem: true });
            return false;
        });
}

/** Hide {kind: key} ("photo" and its id, "person" and their node's id, "day" and "MM-DD") from Today; `named` says what. */
export function hideFromToday(kind, key, named) {
    return change('hide', kind, key,
        changed => (changed ? `${named}: hidden from Today. A line in History says so.` : `${named}: hidden from Today already.`),
        () => unhideFromToday(kind, key, named));
}

/** Show again in Today what a hide hid (the toast's Undo, the Hidden sheet's Unhide). */
export function unhideFromToday(kind, key, named) {
    return change('unhide', kind, key,
        changed => (changed ? `${named}: shown in Today again.` : `${named}: not hidden.`), null);
}
