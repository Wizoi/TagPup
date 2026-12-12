/**
 * The phone's Collections (docs/plans/collections.md, cut 3): a tab of its own, the person's collections in this library
 * (GET /api/collections), a tile each with its cover, name and count. A tile opens the collection as a place of the screen
 * (`{id}`), a step of history, so Back returns to the list: its folders as tiles that open the live folder, with its
 * subfolders, in the Grid (a folder renamed or gone is marked Missing and does not open), then its photos, PAGE at a time
 * with Show more; a photo opens the slideshow there (web/common/slideshow.js), and Slideshow shows them all from the first.
 * Share opens the desktop's sheet (web/common/share-sheet.js); Edit puts a Remove on each folder and each photo the person
 * put there (one there through a folder is the folder's), and a Remove reads the collection again, as many photos shown.
 * Renaming and deleting a collection are the desktop's.
 *
 * Only the reply to the last ask is drawn, and only while the Collections screen is shown at the place it was asked for:
 * a reply landing after another tab, or another collection, was opened is dropped. Leaving the screen closes the slideshow.
 * The pictures drawn are counted as the Grid's are (web/common/usage.js); the slideshow counts what it shows.
 *
 * The add sheet: the Photo screen's Add to... (collections-calls.js addAsked) lists the person's collections, those
 * holding the photo marked, with New collection; the photo is added to the one picked, and the server's count is said.
 * Held while its question or write is out (holdWhileAsked), so rapid taps add once. The phone has no selection: one photo.
 */
import { api, failureSaid } from './common/api.js';
import { holdWhileAsked } from './common/dialog.js';
import { buildElement, replaceContent } from './common/dom.js';
import { icon } from './common/icons.js';
import { closeSlideshow, openSlideshow } from './common/slideshow.js';
import { usage } from './common/usage.js';
import { countSaid } from './format.js';
import { state } from './mobile-state.js';
import { openScreen, samePlace } from './mobile-screens.js';
import { viewOf } from './mobile-browse.js';
import { photoShown } from './mobile-photo.js';
import { toast } from './mobile-edit.js';
import { PAGE, addAsked, addedSaid, listPath, openedPath, readCards, readCollections, sendCollections } from './common/collections-calls.js';
import { shareCollection } from './common/share-sheet.js';

const byId = (id) => document.getElementById(id);

function say(text, problem = false) {
    byId('collections-said').classList.toggle('problem', problem);
    byId('collections-said').textContent = text;
    byId('collections-retry').classList.toggle('hidden', !problem);
}

/** Is the ask numbered `asked`, made at `place`, still the one to draw: the last, the screen and its place unchanged? */
const current = (asked, place) => asked === state.collections.asked && state.screen === 'collections' && samePlace(state.place, place);

/** Ask `path` as the newest ask: `draw(reply)` only while it is current. */
function ask(path, draw) {
    const asked = ++state.collections.asked;
    const place = state.place;
    return readCollections(path).then(reply => {
        if (current(asked, place)) { say(''); draw(reply); }
    }, err => {
        if (current(asked, place)) say(failureSaid(err, 'The collections could not be read: the server did not answer.'), true);
    });
}

/** A picture of `card` for a tile, counted seen as the Grid's are. */
function pictureOf(card, tile) {
    usage.watch(tile, card.id);
    return buildElement('img', { className: 'today-tile-pic', attrs: { alt: '', loading: 'lazy', decoding: 'async', src: api.image(card.thumb) } });
}

/** A tile: its cover's picture, or `glyph` (a collection with no photo, a folder); no `open` holds it. */
function tile(name, count, { cover = null, glyph = null, open = null }) {
    const made = buildElement('button', { className: 'today-tile collections-tile', attrs: { type: 'button' } });
    made.append(cover ? pictureOf(cover, made) : glyph,
        buildElement('span', { className: 'today-tile-words' }, [buildElement('b', { text: name }), buildElement('span', { text: count })]));
    if (open) made.addEventListener('click', open);
    else made.disabled = true;
    return made;
}

function heading(title, reply) {
    state.collections.reply = reply;
    state.collections.shown = 0;
    byId('collections-heading').textContent = title;
    byId('collections-actions').classList.toggle('hidden', !reply);
    byId('collections-more').classList.add('hidden');
    replaceContent(byId('collections-photos'));
    if (reply) heldChanged(reply);
}

/** What the actions say of what the collection open holds: Slideshow with a photo, Edit with an item the person put there
 * (a folder, or a photo of its own; one there through a folder is the folder's to take out). */
function heldChanged(reply) {
    byId('collections-slideshow').classList.toggle('hidden', !reply.ids.length);
    const removable = reply.held.length > 0 || reply.folders.length > 0;
    if (!removable) state.collections.editing = false;
    byId('collections-edit').classList.toggle('hidden', !removable);
    editingShown();
}

/** Edit on or off, as the state holds it: the Removes shown, the button's words. */
function editingShown() {
    const on = state.collections.editing;
    document.querySelector('.collections-screen').classList.toggle('editing', on);
    byId('collections-edit').setAttribute('aria-pressed', String(on));
    byId('collections-edit').textContent = on ? 'Done' : 'Edit';
}

/** `made` (a tile) with a Remove over its corner, shown under Edit, taking `body` out of the collection open. */
function removable(made, body, name) {
    const remove = buildElement('button', { className: 'collections-remove', text: 'Remove',
        attrs: { type: 'button', 'aria-label': `Take ${name} out of this collection; it stays in the library` } });
    remove.addEventListener('click', (event) => holdWhileAsked(event.currentTarget, () => removeItem(body)));
    return buildElement('div', { className: 'collections-item' }, [made, remove]);
}

/** Take `body` (`{photos: [id]}`, or a folder's `{item}`) out of the collection open, then read it again, as many photos
 * shown as were; a reply landing after another collection or screen was opened is not drawn (ask's current()). */
function removeItem(body) {
    const { reply, shown } = state.collections;
    if (!reply) return null;
    return sendCollections('remove', { id: reply.id, ...body })
        .then(() => ask(openedPath(reply.id), (fresh) => drawOpened(fresh, Math.max(shown, PAGE))),
            err => toast(failureSaid(err, 'It could not be taken out: the server did not answer.')));
}

function drawList({ collections }) {
    heading('Collections', null);
    if (!collections.length) say('No collection yet: add a photo to one from its Add to...');
    replaceContent(byId('collections-list'), ...collections.map(kept =>
        tile(kept.name, countSaid(kept.count), {
            cover: kept.cover, glyph: kept.cover ? null : icon('photo'), open: () => openScreen('collections', { id: kept.id }),
        })));
}

/** A folder of the collection, live: its photos and its subfolders' in the Grid. */
const folderTile = (item) => removable(tile(item.name, item.missing ? 'Missing: renamed or gone' : countSaid(item.count), {
    glyph: icon('folder'), open: item.missing ? null : () => openScreen('grid', viewOf({ kind: 'folder', value: item.folder, recursive: true })),
}), { item: item.item }, item.name);

/** A photo of the collection open: the slideshow from it; under Edit, a Remove when the person put it there itself. */
function photoTile(card) {
    const { reply } = state.collections;
    const made = buildElement('button', { className: 'collections-photo', attrs: { type: 'button', 'aria-label': card.title || 'A photo' } });
    made.append(buildElement('img', { attrs: { alt: '', loading: 'lazy', decoding: 'async', src: api.image(card.thumb) } }));
    usage.watch(made, card.id);
    made.addEventListener('click', () => openSlideshow(reply.ids, Math.max(0, reply.ids.indexOf(card.id)), { label: reply.name }));
    return reply.held.includes(card.id) ? removable(made, { photos: [card.id] }, card.title || 'this photo')
        : buildElement('div', { className: 'collections-item' }, [made]);
}

/** The next PAGE photos of the collection open, appended while its ask is still current: true when they were. */
function showMore() {
    const { reply, asked, shown } = state.collections;
    const place = state.place;
    const ids = reply ? reply.ids.slice(shown, shown + PAGE) : [];
    const more = byId('collections-more');
    more.classList.add('hidden');
    if (!ids.length) return Promise.resolve(false);
    return readCards(ids).then(({ cards }) => {
        if (!current(asked, place)) return false;
        state.collections.shown = shown + ids.length;
        byId('collections-photos').append(...cards.map(photoTile));
        more.classList.toggle('hidden', state.collections.shown >= reply.ids.length);
        return true;
    }, err => {
        if (!current(asked, place)) return false;
        more.classList.remove('hidden');
        say(failureSaid(err, 'The photos could not be read: the server did not answer.'), true);
        return false;
    });
}

/** Pages of photos until `wanted` are shown, or all, or a read fails or is overtaken. */
const showUpTo = (wanted) => showMore().then(drawn => (drawn && state.collections.shown < wanted ? showUpTo(wanted) : null));

/** One collection open: its folders, then its photos, `keep` of them at first (a page, or as many as were shown before a
 * Remove). */
function drawOpened(reply, keep = PAGE) {
    heading(reply.name, reply);
    if (!reply.ids.length && !reply.folders.length) say('Nothing in this collection yet.');
    replaceContent(byId('collections-list'), ...reply.folders.map(folderTile));
    return showUpTo(keep);
}

/** The screen shown (its tab, Back, Forward, a reload): the list, or the collection its place names, read afresh. */
export function showCollections() {
    closeSlideshow();
    state.collections.editing = false;
    editingShown();
    say('');
    heading(state.place ? '' : 'Collections', null);
    replaceContent(byId('collections-list'));
    const place = state.place;
    return place ? ask(openedPath(place.id), (reply) => drawOpened(reply)) : ask(listPath(), drawList);
}

/** Another screen shown: nothing asked here is drawn after it (current()), and the slideshow is put away. */
export function leaveCollections() {
    closeSlideshow();
}

/** The add sheet: the photo shown added to a collection picked or made, the server's count said. */
function addPhoto() {
    const id = photoShown();
    if (id === null) return null;
    return addAsked({ photos: [id] }, { title: 'Add to a collection', photos: [id], stillHere: () => photoShown() === id })
        .then(done => done && toast(addedSaid(done.added, done.name)),
            err => toast(failureSaid(err, 'Nothing was added: the server did not answer.')));
}

export function wireCollections() {
    byId('collections-more').addEventListener('click', showMore);
    byId('collections-retry').addEventListener('click', showCollections);
    byId('collections-slideshow').addEventListener('click', () => {
        const { reply } = state.collections;
        if (reply) openSlideshow(reply.ids, 0, { label: reply.name });
    });
    byId('collections-share').addEventListener('click', () => {
        const { reply } = state.collections;
        if (reply) shareCollection({ id: reply.id, name: reply.name });
    });
    byId('collections-edit').addEventListener('click', () => {
        state.collections.editing = !state.collections.editing;
        editingShown();
    });
    byId('photo-collect').addEventListener('click', (event) => holdWhileAsked(event.currentTarget, addPhoto));
}
