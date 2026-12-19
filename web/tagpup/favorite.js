/**
 * Favorites on the desktop (docs/plans/favorites.md, cut 2): a heart puts a photo in the person's own Favorites
 * collection, made by the first heart, and takes it out again. Shown on the open photo (its head's heart), on a grid card
 * (always when hearted, on hover when not), and by the key F (the open photo, else the card the keys are on); a
 * selection's is a row of the one checklist (collections-calls.js collectionsAsked, the panel's Add to collections).
 *
 * What is hearted is the server's: GET /api/collections/favorites for the cards a draw built that the page does not know
 * yet (ASKABLE at a time, asked again until none is left), POST /api/collections/favorite for a heart, its reply's
 * `hearted` drawn and said (collections-calls.js favoriteSaid), never the click's guess. `state.favorites` holds what is
 * known; any change on the Collections page or its panel (an add into Favorites, a rename, a delete, a photo taken out)
 * forgets it (`forgetHearts`), to be read again. A read's reply never overwrites a photo written since the read was sent
 * (`lastWrite`), nor one whose write is out. One write per photo at a time: a heart whose write is out sends nothing.
 */
import { failureSaid } from './common/api.js';
import { icon } from './common/icons.js';
import { ASKABLE, favoriteSaid, heartedPath, readCollections, sendCollections } from './common/collections-calls.js';
import { state } from './state.js';
import { setStatus } from './status.js';

const byId = (id) => document.getElementById(id);

/** Forget what is known, to be read again: something on the Collections page or its panel changed. */
export function forgetHearts() {
    Object.assign(state.favorites, { hearted: new Set(), known: new Set(), pending: new Set(), asked: state.favorites.asked + 1 });
    askHearts();
    paintPhotoHeart();
}

const isHearted = (id) => state.favorites.hearted.has(id);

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

/** `ids` read as `hearted`, by a read sent when `since` writes had been sent: a photo written since, or with its write
 * out, keeps what its write said. */
function learn(ids, hearted, since) {
    const kept = state.favorites;
    const on = new Set(hearted);
    for (const id of ids) {
        if (kept.writing.has(id) || (kept.lastWrite.get(id) || 0) > since) continue;
        kept.known.add(id);
        if (on.has(id)) kept.hearted.add(id); else kept.hearted.delete(id);
    }
    paintAll();
}

/** Ask which of `ids` are hearted: one request, its reply drawn while no forget came since; `then` after it lands. */
function read(ids, then = () => {}) {
    const kept = state.favorites;
    ids.forEach(id => kept.pending.add(id));
    const { asked, writes: since } = kept;
    readCollections(heartedPath(ids)).then(({ hearted }) => {
        if (asked !== state.favorites.asked) return;
        ids.forEach(id => kept.pending.delete(id));
        learn(ids, hearted, since);
        then();
    }, () => { if (asked === state.favorites.asked) ids.forEach(id => kept.pending.delete(id)); });   // unknown: asked at the next draw
}

/** Ask which of the cards drawn are hearted, those not known nor asked: ASKABLE at a time, the next as each lands. */
export function askHearts() {
    if (!state.library || !state.grid) return;
    const kept = state.favorites;
    const ids = [];
    state.grid.eachCard((card) => {
        const id = Number(card.dataset.id);
        if (card.dataset.id && !kept.known.has(id) && !kept.pending.has(id) && ids.length < ASKABLE) ids.push(id);
    });
    if (ids.length) read(ids, askHearts);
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
    const kept = state.favorites;
    if (!kept.known.has(open) && !kept.pending.has(open)) read([open]);
}

/**
 * The page's one write of hearts: `ids` hearted (`on`) or not, one write per photo at a time, the reply's `hearted`
 * drawn. Resolves the server's reply `{changed, hearted}`; rejects, nothing sent, when a write for one of them is out
 * already (`busy`, its sentence said), or with the server's sentence. The Collections panel's list is read again after
 * (its `listedIn`). The heart's and the checklist's Favorites row (collections-add.js askCollections) both write here.
 */
export function heartWrite(ids, on) {
    const kept = state.favorites;
    if (ids.some(id => kept.writing.has(id))) {
        return Promise.reject(Object.assign(new Error('A heart of one of these is still being saved: try again in a moment.'), { said: true, busy: true }));
    }
    kept.writes += 1;
    ids.forEach(id => { kept.writing.add(id); kept.lastWrite.set(id, kept.writes); });
    state.collections.listedIn = null;
    return sendCollections('favorite', { ids, on }).then((reply) => {
        ids.forEach(id => kept.writing.delete(id));
        learn(ids, reply.hearted, Infinity);
        return reply;
    }, (err) => {
        ids.forEach(id => kept.writing.delete(id));
        throw err;
    });
}

/** A heart pressed: `ids` written (heartWrite) and what the server did said; null when one of them is being written
 * already (nothing sent, nothing said) or when it failed (said). */
export function heart(ids, on) {
    if (!ids.length) return Promise.resolve(null);
    return heartWrite(ids, on).then((reply) => {
        setStatus('ready', favoriteSaid(reply, on));
        return reply;
    }, (err) => {
        if (!err.busy) {
            setStatus('error', failureSaid(err, on ? 'Not added to Favorites: the server did not answer.'
                : 'Not removed from Favorites: the server did not answer.'), { transient: false });
        }
        return null;
    });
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
