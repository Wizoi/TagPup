/**
 * What both of TagPup's pages do with a person's collections (docs/plans/collections.md, cuts 2 and 3), holding nothing of
 * either page: the desktop's Collections and its panel (collections-page.js, collections-add.js) and the phone's tab and
 * add sheet (mobile-collections.js). The requests (/api/collections and its verbs), the question that picks a collection
 * (with New collection), and what an add says: the server's count, not the ones sent.
 *
 * One photo open (the phone's Photo screen, the desktop's photo page) is asked as a checklist of the collections holding
 * it (collectionsAsked); the desktop's panel adds a selection, and its Actions menu a folder (`{folder}`, Add this folder
 * to a collection), to one collection picked (addAsked).
 */
import { api } from './api.js';
import { askName, askOwner } from './dialog.js';
import { buildElement } from './dom.js';

/** How many photo cards one Show more reads (the server reads at most 200, /api/library/cards). */
export const PAGE = 60;
/** The most photos the light read is asked about (the server's /api/library/cards cap, MAX_CARDS). */
export const ASKABLE = 200;

/** POST `body` to /api/collections/<verb>: its reply, or a rejection in the server's sentence. */
export function sendCollections(verb, body) {
    return api.fetch(`/api/collections/${verb}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
        .then(res => api.answered(res, 'The collection could not be changed: the server did not answer.'));
}

/** GET `path`: its reply, or a rejection in the server's sentence. */
export const readCollections = (path) => api.fetch(path).then(res => api.answered(res, 'The collections could not be read.'));

/** The person's collections, each counted with its cover, and those shared with them (`shared`); or, `photos` given (an
 * array, maybe empty), the light read: names and how many of those photos each holds, nothing counted, `shared` only
 * those they may add to. */
export const listPath = (photos) => (photos ? `/api/collections?photos=${photos.join(',')}` : '/api/collections');
/** One collection open: its photos' ids, its photo items (`held`) and its folders. */
export const openedPath = (id) => `/api/collections/photos?id=${encodeURIComponent(id)}`;

/** The orders a collection open is shown in, by Date Taken (the server's spellings), newest first unless this browser
 * keeps another (ORDER_KEY): both pages' choice. */
export const ORDERS = ['taken-desc', 'taken'];
const ORDER_KEY = 'tagpup.collections.order';
export function orderKept() {
    const kept = window.localStorage.getItem(ORDER_KEY);
    return ORDERS.includes(kept) ? kept : ORDERS[0];
}
export const keepOrder = (order) => window.localStorage.setItem(ORDER_KEY, order);

/** A collection open as a page shows it: in `order`, with its cloud, narrowed to a cloud item (`among`, {source, named})
 * or not (null). */
export function shownPath(id, order, among) {
    const narrowed = among ? `&among=${encodeURIComponent(JSON.stringify(among.source))}` : '';
    return `${openedPath(id)}&order=${order}&cloud=1${narrowed}`;
}

/** The photos a collection open shows, its slideshow too: those holding the item it is narrowed to, else all. */
export const shownIds = (reply) => reply.among || reply.ids;
/** The photos it lists as tiles: those holding the item, else the ones added on their own (a folder is its tile). */
export const listedIds = (reply) => reply.among || reply.held;
/** The cards of these photos (at most PAGE asked at a time here). */
export const readCards = (ids) => api.fetch(`/api/library/cards?ids=${ids.join(',')}`)
    .then(res => api.answered(res, 'The photos could not be read.'));

/** Which of these photos the person's Favorites holds (docs/plans/favorites.md): `{hearted}`, at most ASKABLE asked. */
export const heartedPath = (ids) => `/api/collections/favorites?ids=${ids.join(',')}`;

/** What a heart says of `asked` photos hearted (`on`) or not: the server's reply, `changed` its count and `hearted` those
 * Favorites holds after it (a photo there through a folder item stays when taken out as a photo). */
export function favoriteSaid({ changed, hearted }, on, asked = 1) {
    const held = hearted.length;
    if (asked === 1) {
        if (on) return held ? (changed ? 'Added to Favorites.' : 'Already in Favorites.') : 'Not added: the library does not have this photo.';
        return held ? 'Still in Favorites: a folder in Favorites holds it.' : (changed ? 'Removed from Favorites.' : 'Not in Favorites.');
    }
    if (on) return `Added ${changed.toLocaleString()} to Favorites.`;
    return `Removed ${changed.toLocaleString()} from Favorites.${held ? ` ${held.toLocaleString()} stay, through a folder in Favorites.` : ''}`;
}

/** The collections a person may add to, from the light read's reply: their own, then those shared with them that they
 * can add to (docs/plans/shared-collections.md), each named with its owner's name ("Lake trip (Tern's)"). */
export const addable = ({ collections, shared }) => [...collections,
    ...shared.map(kept => ({ ...kept, name: `${kept.name} (${kept.owner}'s)` }))];

/** What an add says: the server's count. */
export const addedSaid = (added, name) => `Added ${added.toLocaleString()} to ${name}.`;

/** What a folder's add says: the server's count, 1 when the collection did not hold the folder and 0 when it did. */
export const folderAddedSaid = (added, name) => (added > 0 ? `Added this folder to ${name}.` : `${name} already has this folder.`);

/**
 * Which of `listed` (the light read's) to add to: a kept collection, 'new' (offered with `offerNew`), or null for
 * Cancel. One holding some of the `asked` photos says how many: "has it" (one asked), "has all", or "has N of M".
 */
export function chooseCollection(listed, title, { offerNew = false, asked = 1 } = {}) {
    const holds = (n) => (n === asked ? (asked === 1 ? 'has it' : 'has all') : `has ${n.toLocaleString()} of ${asked.toLocaleString()}`);
    const words = (kept) => (kept.holding > 0 ? `${kept.name} (${holds(kept.holding)})` : kept.name);
    const choices = [...listed.map(kept => [String(kept.id), words(kept)]), ...(offerNew ? [['new', 'New collection']] : []), ['cancel', 'Cancel']];
    const primary = listed.length ? String(listed[0].id) : offerNew ? 'new' : 'cancel';
    return askOwner({ title, choices, primary, cancel: 'cancel', className: 'collection-choice' })
        .then(choice => (choice === 'new' ? 'new' : listed.find(kept => String(kept.id) === choice) || null));
}

/** A name asked, and the collection made through `send` (a page's sendCollections): `{id, name}`, or null when no name
 * was given; a refusal is the server's sentence. */
export function newCollection(send = sendCollections) {
    return askName('New collection').then(name => (name ? send('create', { name }) : null));
}

/**
 * `body` (`{folder}`) added to a collection the person picks, or to a new one: the list read first (the light read, of
 * names alone), then the question, then one write through `send`. Resolves `{name, added}` (the server's count), or null
 * when the person cancelled; rejects with the server's sentence.
 */
export function addAsked(body, { title, send = sendCollections }) {
    return readCollections(listPath([]))
        .then(reply => chooseCollection(addable(reply), title, { offerNew: true }))
        .then(chosen => (chosen === 'new' ? newCollection(send) : chosen))
        .then(kept => kept && send('add', { id: kept.id, ...body }).then(reply => ({ name: kept.name, added: reply.added })));
}

/** The checklist's rows drawn: a box each, ticked as `row.ticked`, and a tick or untick kept there. One holding the photo
 * under a folder item is ticked and held, saying so. */
function checklist(rows) {
    return buildElement('div', { className: 'collection-checklist-rows' }, rows.map((row) => {
        const box = buildElement('input', { attrs: { type: 'checkbox', value: String(row.id), disabled: row.held } });
        box.checked = row.ticked;
        box.addEventListener('change', () => { row.ticked = box.checked; });
        return buildElement('label', { className: 'collection-checklist-row' }, [box, buildElement('span', { text: row.name }),
            row.held ? buildElement('span', { className: 'collection-checklist-note', text: 'through a folder' }) : null]);
    }));
}

/**
 * Which collections hold photo `id`, asked as a checklist (owner, 2026-12-16): each collection the person may add to
 * (their own, and those shared with them to add to), ticked when it holds the photo. Save adds the photo to each ticked
 * now and takes it out of each unticked now, one write each through `send`. One holding it under a folder item is ticked
 * and held: taking the photo out would leave it in (the folder's Remove, on the collection, is the way). New collection
 * makes one (a name asked), ticked, and asks again. Resolves the writes, `[{name, favorites, shared, on, changed}]` in
 * the list's order, `changed` the server's count (`[]` when nothing was changed); null when the person cancelled, or when
 * `stillHere()` says, after the list was read, that the page moved on (the phone: another photo shown). A write that
 * fails rejects with the server's sentence, its `done` the writes before it.
 */
export async function collectionsAsked(id, { title, send = sendCollections, stillHere = () => true }) {
    const reply = await readCollections(listPath([id]));
    if (!stillHere()) return null;
    const rows = addable(reply).map(kept => ({ id: kept.id, name: kept.name, favorites: Boolean(kept.favorites),
        shared: kept.owner !== undefined, was: kept.holding > 0, ticked: kept.holding > 0, held: kept.in_folders > 0 }));
    for (;;) {
        const choice = await askOwner({
            title, text: rows.length ? '' : 'No collections yet.', field: rows.length ? checklist(rows) : null,
            key: JSON.stringify(['collections of', id, rows.length]), className: 'collection-checklist',
            choices: [['new', 'New collection'], ['cancel', 'Cancel'], ['save', 'Save']], primary: 'save', cancel: 'cancel',
        });
        if (choice !== 'new') {
            if (choice !== 'save') return null;
            break;
        }
        const made = await newCollection(send);
        if (made) rows.push({ id: made.id, name: made.name, favorites: false, shared: false, was: false, ticked: true, held: false });
    }
    const done = [];
    for (const row of rows.filter(each => !each.held && each.ticked !== each.was)) {
        try {
            const answer = await send(row.ticked ? 'add' : 'remove', { id: row.id, photos: [id] });
            done.push({ name: row.name, favorites: row.favorites, shared: row.shared, on: row.ticked,
                changed: row.ticked ? answer.added : answer.removed });
        } catch (err) {
            throw Object.assign(err instanceof Error ? err : new Error(String(err)), { done });
        }
    }
    return done;
}

/** What the checklist's writes say: each the server's count, in the list's order. */
export function checklistSaid(done) {
    if (!done.length) return 'Nothing changed.';
    return done.map(({ name, shared, on, changed }) => {
        if (on) return changed ? `Added to ${name}.` : `${name} already had it.`;
        if (changed) return `Removed from ${name}.`;
        return shared ? `Not removed from ${name}: only the person who added it there can.` : `${name} did not have it.`;
    }).join(' ');
}
