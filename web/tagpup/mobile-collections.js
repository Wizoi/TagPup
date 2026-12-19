/**
 * The phone's Collections (docs/plans/collections.md, cut 3): a tab of its own, the person's collections in this library
 * (GET /api/collections), a tile each with its cover, name and count. A tile opens the collection as a place of the screen
 * (`{id}`), a step of history, so Back returns to the list: its folders as tiles that open the live folder, with its
 * subfolders, in the Grid (a folder renamed or gone is marked Missing and does not open; its photos are not listed again:
 * the folder is one live entry), then the photos added on their own (`held`), PAGE at a time with Show more, newest
 * first or oldest (the choice this browser keeps, the desktop's too), under the chips of its people and keywords: one
 * pressed lists only the photos holding it, its folders' too, and Show all lists it all again; a photo
 * opens the slideshow there (web/common/slideshow.js), and Slideshow shows all of it, folders' photos too, from the first.
 * Share, the owner's, opens the desktop's sheets (web/common/collection-members.js: family members, and from there the
 * public link, share-sheet.js; Favorites' is the public link alone); Edit puts a Remove on each folder and each photo the
 * person may take out (the server's `removable`: the owner's every item of its own, a member's what they added; one there
 * through a folder is the folder's), and a Remove reads the collection again, as many photos shown. Delete, the owner's,
 * asks first, then deletes the collection (its photos stay where they are; Favorites' are no longer favorites) and shows
 * the list in its place, in the same step of history. Renaming a collection is the desktop's. Shared with me (docs/plans/shared-collections.md) lists after the person's own those
 * others share with them, with the owner's name; one opened says whose it is, and anything someone other than the owner
 * added says "Added by".
 *
 * Only the reply to the last ask is drawn, and only while the Collections screen is shown at the place it was asked for:
 * a reply landing after another tab, or another collection, was opened is dropped. Leaving the screen closes the slideshow,
 * and Back with it open closes it alone (mobile-screens.js). A Show more that succeeds after one that failed says again
 * what the collection said (openedSaid), its Try again put away.
 * The pictures drawn are counted as the Grid's are (web/common/usage.js); the slideshow counts what it shows.
 *
 * The add sheet: the Photo screen's Add to... (collections-calls.js collectionsAsked) is a checklist of the person's
 * collections, those holding the photo ticked, with New collection; Save adds the photo to each ticked and takes it out
 * of each unticked, and the server's counts are said (the heart read again when Favorites was one).
 *
 * Favorites (docs/plans/favorites.md, cut 3): the Photo screen's heart puts the photo shown in the person's own Favorites
 * or takes it out (the server's `hearted` drawn, a toast with Undo), read for each photo shown; Library's Favorites opens
 * that collection here, found by the light read's `favorites`.
 * Held while its question or write is out (holdWhileAsked), so rapid taps add once. The phone has no selection: one photo.
 */
import { api, failureSaid } from './common/api.js';
import { askNewest, stillNewest } from './common/newest-ask.js';
import { askYes, holdWhileAsked } from './common/dialog.js';
import { buildElement, replaceContent } from './common/dom.js';
import { icon } from './common/icons.js';
import { closeSlideshow, openSlideshow } from './common/slideshow.js';
import { usage } from './common/usage.js';
import { countSaid } from './format.js';
import { state } from './mobile-state.js';
import { openScreen, replacePlace, stillShown } from './mobile-screens.js';
import { viewOf } from './mobile-browse.js';
import { photoShown } from './mobile-photo.js';
import { toast } from './mobile-edit.js';
import { ORDERS, PAGE, checklistSaid, collectionsAsked, favoriteSaid, heartedPath, keepOrder, listPath, listedIds, orderKept,
    readCards, readCollections, sendCollections, shownIds, shownPath } from './common/collections-calls.js';
import { cloudName, sameItem } from './cloud-item.js';
import { shareCollection } from './common/share-sheet.js';
import { shareWithFamily } from './common/collection-members.js';

const byId = (id) => document.getElementById(id);

function say(text, problem = false) {
    byId('collections-said').classList.toggle('problem', problem);
    byId('collections-said').textContent = text;
    byId('collections-retry').classList.toggle('hidden', !problem);
}

/** Ask `path` as the newest ask: `draw(reply)` only while it is the last, Collections still shown at the place it was asked. */
const ask = (path, draw) => askNewest(state.collections, readCollections(path), reply => { say(''); draw(reply); },
    err => say(failureSaid(err, 'The collections could not be read: the server did not answer.'), true), stillShown());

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
    byId('collections-share').classList.toggle('hidden', !reply || reply.role !== 'owner');
    byId('collections-delete').classList.toggle('hidden', !reply || reply.role !== 'owner');
    byId('collections-more').classList.add('hidden');
    replaceContent(byId('collections-photos'));
    if (reply) heldChanged(reply);
    drawChips(reply);
}

/** The order pressed, and the chips of the collection open (none on the list), the one it is narrowed to pressed. */
function drawChips(reply) {
    byId('collections-order').querySelectorAll('[data-order]').forEach(button => {
        button.setAttribute('aria-pressed', String(button.dataset.order === state.collections.order));
    });
    const items = reply && reply.cloud ? reply.cloud.items : [];
    const among = reply ? state.collections.among : null;
    byId('collections-chips').classList.toggle('hidden', !items.length);
    replaceContent(byId('collections-chips'), ...items.map((item, at) => buildElement('button', {
        className: 'today-chip', text: cloudName(item), data: { at },
        attrs: { type: 'button', 'aria-pressed': String(sameItem(among, item.source)) },
    })));
    byId('collections-all').classList.toggle('hidden', !among);
    byId('collections-all').textContent = among ? `Only ${among.named} (${(reply.among || []).length.toLocaleString()}) · Show all` : '';
}

/** The collection open asked again, `among` (a cloud item, or null) its narrowing once drawn, `keep` photos shown. */
function askOpened(id, among, keep = PAGE) {
    return ask(shownPath(id, state.collections.order, among), (reply) => drawOpened(reply, keep, among));
}

/** The collection open narrowed to a cloud item (`among`), or all of it again (null). */
function narrow(among) {
    const { reply } = state.collections;
    return reply ? askOpened(reply.id, among) : null;
}

/** The collection open asked again in `order`, as many photos shown as were, and the choice kept. */
function reorder(order) {
    const { reply, shown } = state.collections;
    if (!ORDERS.includes(order) || order === state.collections.order) return null;
    state.collections.order = order;
    keepOrder(order);
    drawChips(reply);
    return reply ? askOpened(reply.id, state.collections.among, Math.max(shown, PAGE)) : null;
}

/** What the actions say of what the collection open holds: Slideshow with a photo, Edit with an item the person put there
 * (a folder, or a photo of its own; one there through a folder is the folder's to take out). */
function heldChanged(reply) {
    byId('collections-slideshow').classList.toggle('hidden', !shownIds(reply).length);
    const removable = reply.removable.length > 0 || reply.folders.some(item => item.removable);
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
 * shown as were; a reply landing after another collection or screen was opened is not drawn (stillShown). */
function removeItem(body) {
    const { reply, shown } = state.collections;
    if (!reply) return null;
    return sendCollections('remove', { id: reply.id, ...body })
        .then(() => askOpened(reply.id, state.collections.among, Math.max(shown, PAGE)),
            err => toast(failureSaid(err, 'It could not be taken out: the server did not answer.')));
}

const collectionTile = (kept, count) => tile(kept.name, count, {
    cover: kept.cover, glyph: kept.cover ? null : icon('photo'), open: () => openScreen('collections', { id: kept.id }),
});

function drawList({ collections, shared }) {
    heading('Collections', null);
    if (!collections.length && !shared.length) say('No collection yet: add a photo to one from its Add to...');
    replaceContent(byId('collections-list'), ...collections.map(kept => collectionTile(kept, countSaid(kept.count))),
        ...(shared.length ? [buildElement('h3', { className: 'collections-group', text: 'Shared with me' }),
            ...shared.map(kept => collectionTile(kept, `${countSaid(kept.count)} · ${kept.owner}'s`))] : []));
}

/** "Added by Wren Holloway", after a count, for an item someone other than its owner added. */
const withAdder = (count, name) => (name ? `${count ? `${count} · ` : ''}Added by ${name}` : count);

/** A folder of the collection, live: its photos and its subfolders' in the Grid; Remove when the person may take it out. */
function folderTile(item) {
    const made = tile(item.name, withAdder(item.missing ? 'Missing: renamed or gone' : countSaid(item.count), item.added_by), {
        glyph: icon('folder'), open: item.missing ? null : () => openScreen('grid', viewOf({ kind: 'folder', value: item.folder, recursive: true })),
    });
    return item.removable ? removable(made, { item: item.item }, item.name) : buildElement('div', { className: 'collections-item' }, [made]);
}

/** A photo of the collection open: the slideshow from it; under Edit, a Remove when the person put it there itself. */
function photoTile(card) {
    const { reply } = state.collections;
    const made = buildElement('button', { className: 'collections-photo', attrs: { type: 'button', 'aria-label': card.title || 'A photo' } });
    made.append(buildElement('img', { attrs: { alt: '', loading: 'lazy', decoding: 'async', src: api.image(card.thumb) } }));
    usage.watch(made, card.id);
    made.addEventListener('click', () => openSlideshow(shownIds(reply), Math.max(0, shownIds(reply).indexOf(card.id)), { label: reply.name }));
    const adder = reply.added_by[card.id];
    if (adder) made.title = withAdder('', adder);
    return reply.removable.includes(card.id) ? removable(made, { photos: [card.id] }, card.title || 'this photo')
        : buildElement('div', { className: 'collections-item' }, [made]);
}

/** Delete the collection open, asked first: the list shown in its place when the server has deleted it, while the
 * collection is still the one shown (a reply landing after another screen was opened moves nothing). */
function deleteOpen() {
    const { reply } = state.collections;
    if (!reply || reply.role !== 'owner') return null;
    const still = stillShown();
    const unhearted = reply.favorites ? ' Every photo in it is no longer a favorite.' : '';
    return askYes(`Delete ${reply.name}? The photos in it stay where they are.${unhearted}`, { title: 'Delete collection', yes: 'Delete' })
        .then(yes => yes && still() && sendCollections('delete', { id: reply.id }).then(() => {
            toast(`Deleted ${reply.name}.`);
            if (still()) replacePlace(null);
        }, err => toast(failureSaid(err, 'The collection could not be deleted: the server did not answer.'))));
}

/** The next PAGE photos of the collection open, appended while its ask is still current and its reply the one drawn (a
 * narrowing or an order asked before the tap takes nothing of it): true when they were. */
function showMore() {
    const { reply, shown } = state.collections;
    const newest = stillNewest(state.collections, stillShown());
    const wanted = () => newest() && state.collections.reply === reply;
    const ids = reply ? listedIds(reply).slice(shown, shown + PAGE) : [];
    const more = byId('collections-more');
    more.classList.add('hidden');
    if (!ids.length) return Promise.resolve(false);
    return readCards(ids).then(({ cards }) => {
        if (!wanted()) return false;
        say(openedSaid(reply));   // a failed Show more before this one said so, with Try again
        state.collections.shown = shown + ids.length;
        byId('collections-photos').append(...cards.map(photoTile));
        more.classList.toggle('hidden', state.collections.shown >= listedIds(reply).length);
        return true;
    }, err => {
        if (!wanted()) return false;
        more.classList.remove('hidden');
        say(failureSaid(err, 'The photos could not be read: the server did not answer.'), true);
        return false;
    });
}

/** Pages of photos until `wanted` are shown, or all, or a read fails or is overtaken. */
const showUpTo = (wanted) => showMore().then(drawn => (drawn && state.collections.shown < wanted ? showUpTo(wanted) : null));

/** What a collection open says under its heading: whose it is when not the person's, and that it is empty. */
function openedSaid(reply) {
    const whose = reply.role === 'owner' ? '' : `${reply.owner}'s collection: you can ${reply.role === 'add' ? 'add to it' : 'look at it'}.`;
    return [whose, !reply.ids.length && !reply.folders.length ? 'Nothing in this collection yet.' : ''].filter(Boolean).join(' ');
}

/** One collection open: its folders, then its photos, `keep` of them at first (a page, or as many as were shown before a
 * Remove); narrowed to `among`, the photos holding it alone, its folders' too, and no folder tile. */
function drawOpened(reply, keep = PAGE, among = null) {
    state.collections.among = among;
    heading(reply.name, reply);
    say(reply.among && !reply.among.length ? `No photo in this collection has ${among.named} now.` : openedSaid(reply));
    replaceContent(byId('collections-list'), ...(reply.among ? [] : reply.folders.map(folderTile)));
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
    return place ? askOpened(place.id, null) : ask(listPath(), drawList);
}

/** Another screen shown: nothing asked here is drawn after it (stillShown), and the slideshow is put away. */
export function leaveCollections() {
    closeSlideshow();
}

/** The add sheet: the photo shown put in the collections ticked and taken out of those unticked, the server's counts
 * said; its heart read again when Favorites changed and it is still shown. */
function addPhoto() {
    const id = photoShown();
    if (id === null) return null;
    const hearts = (done) => { if (done.some(each => each.favorites && each.changed) && photoShown() === id) showHeart(); };
    return collectionsAsked([id], { title: 'Collections', stillHere: () => photoShown() === id })
        .then(done => { if (done) { hearts(done); toast(checklistSaid(done)); } }, (err) => {
            const done = err.done || [];
            hearts(done);
            toast([done.length ? checklistSaid(done) : '', failureSaid(err, 'Not saved: the server did not answer.')].filter(Boolean).join(' '));
        });
}

function drawHeart(on) {
    const button = byId('photo-heart');
    button.classList.toggle('hearted', on);
    button.setAttribute('aria-pressed', String(on));
    button.setAttribute('aria-label', on ? 'Unfavorite' : 'Favorite');
}

/** The Photo screen shown (a swipe shows it anew): its heart read for the photo, drawn while it is still shown and no
 * heart was pressed since. */
export function showHeart() {
    const id = photoShown();
    ++state.heart.asked;
    drawHeart(false);
    if (id === null) return null;
    const wanted = stillNewest(state.heart, () => photoShown() === id);
    return readCollections(heartedPath([id])).then(({ hearted }) => {
        if (wanted()) drawHeart(hearted.includes(id));
    }, () => { /* drawn empty: a press still says what the server did */ });
}

/** `id` hearted (`on`) or not: the server's `hearted` drawn while it is still shown, and said, with Undo when it changed
 * what the heart shows (`undoable`). */
function heartPhoto(id, on, undoable = true) {
    return sendCollections('favorite', { ids: [id], on }).then((reply) => {
        state.heart.asked += 1;   // a read sent before this answer, even one sent while it was out, is not drawn over it
        const now = reply.hearted.includes(id);
        if (photoShown() === id) drawHeart(now);
        toast(favoriteSaid(reply, on), undoable && reply.changed && now === on ? () => heartPhoto(id, !on, false) : null);
    }, err => toast(failureSaid(err, on ? 'Not added to Favorites: the server did not answer.'
        : 'Not removed from Favorites: the server did not answer.')));
}

/** Library's Favorites: the person's own on this tab, or a toast saying how to make it. */
function openFavorites() {
    if (state.screen !== 'browse' || state.place !== null) return null;
    return readCollections(listPath([])).then(({ collections }) => {
        const kept = collections.find(each => each.favorites);
        if (!kept) toast('No favorites yet: tap the heart on a photo to add it.');
        else if (state.screen === 'browse' && state.place === null) openScreen('collections', { id: kept.id });
    }, err => toast(failureSaid(err, 'The collections could not be read: the server did not answer.')));
}

export function wireCollections() {
    byId('collections-more').addEventListener('click', showMore);
    byId('collections-retry').addEventListener('click', showCollections);
    byId('collections-slideshow').addEventListener('click', () => {
        const { reply } = state.collections;
        if (reply) openSlideshow(shownIds(reply), 0, { label: reply.name });
    });
    byId('collections-share').addEventListener('click', () => {
        const { reply } = state.collections;
        if (!reply) return null;
        const kept = { id: reply.id, name: reply.name };
        return reply.favorites ? shareCollection(kept) : shareWithFamily(kept);
    });
    byId('collections-delete').addEventListener('click', (event) => holdWhileAsked(event.currentTarget, deleteOpen));
    state.collections.order = orderKept();
    byId('collections-order').addEventListener('click', (event) => {
        const button = event.target.closest('[data-order]');
        if (button) reorder(button.dataset.order);
    });
    byId('collections-chips').addEventListener('click', (event) => {
        const chip = event.target.closest('.today-chip');
        const { reply, among } = state.collections;
        const item = chip && reply && reply.cloud && reply.cloud.items[Number(chip.dataset.at)];
        if (item) narrow(sameItem(among, item.source) ? null : { source: item.source, named: cloudName(item) });
    });
    byId('collections-all').addEventListener('click', () => narrow(null));
    byId('collections-edit').addEventListener('click', () => {
        state.collections.editing = !state.collections.editing;
        editingShown();
    });
    byId('photo-collect').addEventListener('click', (event) => holdWhileAsked(event.currentTarget, addPhoto));
    byId('photo-heart').addEventListener('click', (event) => holdWhileAsked(event.currentTarget, () => {
        const id = photoShown();
        return id === null ? null : heartPhoto(id, event.currentTarget.getAttribute('aria-pressed') !== 'true');
    }));
    byId('browse-favorites').addEventListener('click', (event) => holdWhileAsked(event.currentTarget, openFavorites));
}
