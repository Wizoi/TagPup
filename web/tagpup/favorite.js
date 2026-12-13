/**
 * Favorites on the desktop (docs/plans/favorites.md, cut 2): a heart puts a photo in the person's own Favorites
 * collection, made by the first heart, and takes it out again. Shown on the open photo (its head's heart), on a grid card
 * (always when hearted, on hover when not), by the key F (the open photo, else the card the keys are on), and for a
 * selection in the panel's Collections (collections-add.js, Favorite and Unfavorite).
 *
 * What is hearted is the server's: GET /api/collections/favorites for the cards a draw built that the page does not know
 * yet (one request of at most ASKABLE ids), POST /api/collections/favorite for a heart, its reply's `hearted` drawn, never
 * the click's guess. `state.favorites` holds what is known in the library it was read in; a change on the Collections
 * page (a rename, a delete, a photo taken out) forgets it (`forgetHearts`), to be read again. One write per photo at a
 * time: a click on a heart whose write is out sends nothing.
 */
import { failureSaid, libraryIn } from './common/api.js';
import { icon } from './common/icons.js';
import { ASKABLE, favoriteSaid, heartedPath, readCollections, sendCollections } from './common/collections-calls.js';
import { state } from './state.js';
import { setStatus } from './status.js';

const byId = (id) => document.getElementById(id);
const here = () => libraryIn(window.location.pathname);

/** What is known, for the library open: emptied when the page moved to another. */
function known() {
    const kept = state.favorites;
    if (kept.library !== here()) Object.assign(kept, { library: here(), hearted: new Set(), known: new Set(), pending: new Set(), asked: kept.asked + 1 });
    return kept;
}

/** Forget what is known, to be read again: the Collections page changed something. */
export function forgetHearts() {
    Object.assign(state.favorites, { library: null });
    known();
    askHearts();
    paintPhotoHeart();
}

const isHearted = (id) => known().hearted.has(id);

function drawHeart(button, id) {
    const on = isHearted(id);
    button.classList.toggle('hearted', on);
    button.setAttribute('aria-pressed', on ? 'true' : 'false');
    button.title = on ? 'Unfavorite (F)' : 'Favorite (F)';
    button.setAttribute('aria-label', on ? 'Unfavorite' : 'Favorite');
}

/** Every heart on the page drawn from what is known. */
function paintAll() {
    if (state.grid) state.grid.eachCard((card) => {
        const button = card.querySelector('.thumbnail-heart');
        if (button) drawHeart(button, Number(card.dataset.id));
    });
    paintPhotoHeart();
}

/** A library card's heart (grid.js builds it into the card's picture). */
export function cardHeart(id) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'thumbnail-heart';
    button.tabIndex = -1;            // the card is the tab stop: F hearts it
    button.append(icon('heart'));
    drawHeart(button, id);
    button.addEventListener('click', (event) => {
        event.stopPropagation();     // a click on the card selects it; the heart's does not
        heart([id], !isHearted(id));
    });
    return button;
}

/** Ask which of the cards just drawn are hearted, those not known yet: one request, its reply drawn while the library is
 * still the one asked about. */
export function askHearts() {
    if (!state.library || !state.grid) return;
    const kept = known();
    const ids = [];
    state.grid.eachCard((card) => {
        const id = Number(card.dataset.id);
        if (card.dataset.id && !kept.known.has(id) && !kept.pending.has(id) && ids.length < ASKABLE) ids.push(id);
    });
    if (!ids.length) return;
    ids.forEach(id => kept.pending.add(id));
    const asked = kept.asked;
    readCollections(heartedPath(ids)).then(({ hearted }) => {
        if (asked !== state.favorites.asked) return;
        learn(ids, hearted);
    }, () => { /* the hearts stay unknown: drawn empty, asked again at the next draw */ })
        .finally(() => { if (asked === state.favorites.asked) ids.forEach(id => kept.pending.delete(id)); });
}

/** `ids` known now, `hearted` those of them that are. */
function learn(ids, hearted) {
    const kept = known();
    const on = new Set(hearted);
    for (const id of ids) {
        kept.known.add(id);
        if (on.has(id)) kept.hearted.add(id); else kept.hearted.delete(id);
    }
    paintAll();
}

/** The open photo's heart: shown for a photo with an id (one of the library's), read when not known. `id` undefined
 * draws the one open again. */
export function paintPhotoHeart(id) {
    const button = byId('btn-photo-heart');
    if (!button) return;
    if (id !== undefined) state.favorites.photoId = Number.isInteger(id) ? id : null;
    const open = state.favorites.photoId;
    button.hidden = open === null;
    if (open === null) return;
    drawHeart(button, open);
    const kept = known();
    if (kept.known.has(open) || kept.pending.has(open)) return;
    kept.pending.add(open);
    const asked = kept.asked;
    readCollections(heartedPath([open])).then(({ hearted }) => asked === state.favorites.asked && learn([open], hearted),
        () => {}).finally(() => { if (asked === state.favorites.asked) kept.pending.delete(open); });
}

/**
 * Heart `ids` (`on`) or not, and say what the server did: `{changed, hearted}`, or null when a write for one of them is
 * out already. The Collections panel's list is read again after (its `listedIn`).
 */
export function heart(ids, on, { quiet = false } = {}) {
    const kept = known();
    if (!ids.length || ids.some(id => kept.writing.has(id))) return Promise.resolve(null);
    ids.forEach(id => kept.writing.add(id));
    const asked = kept.asked;
    state.collections.listedIn = null;
    return sendCollections('favorite', { ids, on }).then((reply) => {
        if (asked === state.favorites.asked) learn(ids, reply.hearted);
        if (!quiet) setStatus('ready', favoriteSaid(reply.changed, on, ids.length));
        return reply;
    }, (err) => {
        setStatus('error', failureSaid(err, on ? 'Not added to Favorites: the server did not answer.'
            : 'Not removed from Favorites: the server did not answer.'), { transient: false });
        return null;
    }).finally(() => ids.forEach(id => kept.writing.delete(id)));
}

/** F: the open photo hearted or not, else the card the keys are on. Whether it was one of them. */
export function heartByKey() {
    const open = state.favorites.photoId;
    if (open !== null && !byId('panel-content').classList.contains('hidden')) {
        heart([open], !isHearted(open));
        return true;
    }
    const card = document.activeElement && document.activeElement.closest && document.activeElement.closest('.thumbnail-card');
    if (!state.library || !card || !card.dataset.id) return false;
    const id = Number(card.dataset.id);
    heart([id], !isHearted(id));
    return true;
}

export function wireFavorites() {
    const button = byId('btn-photo-heart');
    if (button) button.addEventListener('click', () => {
        const open = state.favorites.photoId;
        if (open !== null) heart([open], !isHearted(open));
    });
}
