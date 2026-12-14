/**
 * What both of TagPup's pages do with a person's collections (docs/plans/collections.md, cuts 2 and 3), holding nothing of
 * either page: the desktop's Collections and its panel (collections-page.js, collections-add.js) and the phone's tab and
 * add sheet (mobile-collections.js). The requests (/api/collections and its verbs), the question that picks a collection
 * (with New collection), and what an add says: the server's count, not the ones sent.
 *
 * The phone has no selection (its Grid opens a photo): its add sheet sends one photo; the desktop sends a selection or
 * a folder (`{folder}`, the Actions menu's Add this folder to a collection).
 */
import { api } from './api.js';
import { askName, askOwner } from './dialog.js';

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
 * `body` (`{photos: [ids]}` or `{folder}`) added to a collection the person picks, or to a new one: the list read
 * first (the light read, about `photos` when given: up to ASKABLE), then the question, then one write through `send`.
 * Resolves `{name, added}` (the server's count), or null when the person cancelled, or when `stillHere()` says, after the
 * list was read, that the page moved on (the phone: another photo shown); rejects with the server's sentence.
 */
export function addAsked(body, { title, photos = [], send = sendCollections, stillHere = () => true }) {
    return readCollections(listPath(photos.length <= ASKABLE ? photos : []))
        .then(reply => (stillHere() ? chooseCollection(addable(reply), title, { offerNew: true, asked: photos.length || 1 }) : null))
        .then(chosen => (chosen === 'new' ? newCollection(send) : chosen))
        .then(kept => kept && send('add', { id: kept.id, ...body }).then(reply => ({ name: kept.name, added: reply.added })));
}
