// TagPup's page: the places this load made in the tab's history (#770), kept in one place.
//
// Each place the page makes (a view opened, a photo opened over it) is tagged with this load's id and its position, and
// `state.entries.at` is the position of the place the page shows. Positions are consecutive, since a new place drops the places
// after the one it is made from; a Back or Forward cancelled for unsaved edits goes back to `at` (library-view.js stayAfterMove).
// `state.entries.today` is the position of the place On This Day was left from for a new place (the place it was shown over,
// its address `#today`), while that place is still in the history: what the crumb "Back to On This Day" goes back to
// (today-crumb.js); null when there is none, or its position is not known.
// A place another load made, or one a folder's address replaced, has no position (null).
// Each move of the address made here is said to the rail (addressMoved), whose current entry follows the view shown.
import { addressMoved } from './common/rail.js';
import { state } from './state.js';

/**
 * A new place in the history, tagged with its position when the place the page is at has one: `entry` is its state, `url` its address.
 * A place is never a view over the page: a hash (`#today`, Home: today-page.js) stays with the place it was shown over,
 * for Back to return to, and the new place's address has none, said as the rail's showHash says it, so Home closes.
 */
export function pushEntry(entry, url) {
    const at = state.entries.at;
    const pos = at === null ? null : at + 1;
    const over = window.location.hash;
    const place = new URL(url, window.location.href);
    place.hash = '';
    // Left from Today: its place is the one to come back to. A new place made at or before it drops it from the history.
    if (over === '#today') state.entries.today = at;
    else if (state.entries.today !== null && (pos === null || pos <= state.entries.today)) state.entries.today = null;
    window.history.pushState(pos === null ? entry : { ...entry, entryLoad: state.entries.load, entryPos: pos }, '', place);
    state.entries.at = pos;
    if (over) window.dispatchEvent(new HashChangeEvent('hashchange'));
    addressMoved();
}

/**
 * The address of the place the page is at replaced -- a folder opened, or closed: no place is made or lost, so the place keeps its
 * position. What a view or a photo made it (a photo to open again, a search's distance back, a scroll) is not the folder's.
 */
export function replaceAddress(url) {
    const here = window.history.state;
    const kept = positionOf(here) !== null ? { entryLoad: here.entryLoad, entryPos: here.entryPos } : {};
    window.history.replaceState(kept, '', url);
    addressMoved();
}

/** The address of the place the page is at replaced by a view's (`entry` the place's state): a view opened or closed in its place. */
export function replaceView(url, entry = window.history.state) {
    window.history.replaceState(entry, '', url);
    addressMoved();
}

/** The position of a place in the history this load made, or null. */
export function positionOf(entry) {
    return entry && entry.entryLoad === state.entries.load && Number.isInteger(entry.entryPos) ? entry.entryPos : null;
}
