/**
 * The way back to On This Day from what was opened from it (owner 2026-12-11): "Back to On This Day" on the grid and on the
 * photo open over it, for as long as the place Today was left from is behind the place shown (history-entries.js keeps its
 * position, `state.entries.today`). A press goes back in the history to it, as many steps as it takes, so the browser's
 * Back and Forward and this agree; that place shows Today as it was left (today-page.js `cameBack`). A grid opened from
 * a grid opened from Today still offers it; a place made after going Back past Today does not.
 */
import { state } from './state.js';

const crumbs = () => document.querySelectorAll('.back-to-today');

/** Is the place Today was left from behind the place shown? */
export function todayBehind() {
    const { today, at } = state.entries;
    return !state.today.open && today !== null && at !== null && at > today;
}

/** The crumbs shown while Today is behind, hidden otherwise. */
export function showCrumb() {
    const shown = todayBehind();
    crumbs().forEach(crumb => { crumb.hidden = !shown; });
}

/** Back to the place Today was left from: the popstate shows it, asking first about edits in the photo open. */
export function backToToday() {
    if (!todayBehind()) return;
    window.history.go(state.entries.today - state.entries.at);
}

/** Wired after the library view's and Today's own listeners: they move `state.entries.at` and open or close Today first. */
export function wireCrumb() {
    crumbs().forEach(crumb => crumb.addEventListener('click', backToToday));
    window.addEventListener('popstate', showCrumb);
    window.addEventListener('hashchange', showCrumb);
    showCrumb();
}
