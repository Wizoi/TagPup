/**
 * Collections (docs/plans/collections.md, cut 2), the rail's `#collections`: the person's own in this library, each with
 * Rename, Delete and Share (collection-members.js: family members, Can view or Can add, and from there the public link,
 * share-sheet.js; Favorites' Share is the public link alone), then Shared with me (docs/plans/shared-collections.md):
 * those others share with them, with the owner's name. One opened by a member offers Remove only on what they added,
 * and says whose it is and what they may do; anything someone other than the owner added says "Added by". One opened
 * shows its folders (live, one entry each: its photos are not listed again; one gone marked, with Remove) and the photos
 * added on their own (`held`) PAGE at a time, with Remove, newest first or, with Oldest first, oldest (by Date Taken; the
 * choice kept in this browser), under the cloud of the people and keywords on its photos (cloud-item.js), each the larger
 * the more photos it is on: one pressed shows only the photos holding it, its folders' too and its folder tiles put away
 * (the server's `among`), the slideshow theirs; pressed again, or Show all, shows it all again; Slideshow shows all of it, folders' photos too, and,
 * to the admin of a collection shared publicly that now holds photos its link does not, how many with Update link. Only the last ask's reply (state.collections.asked), for the library still
 * open, is drawn; a refusal (this PC with no admin account) is the server's sentence.
 * Each photo, on its tile and in its slideshow, has its own small menu (web/common/photo-menu.js): Download original, Copy
 * link, at this PC its path, and first Open its folder in TagPup: the Library's grid of its folder, the photo open
 * over it (library-moves.js landInLibrary), as On This Day's Open in the Library does.
 */
import { failureSaid } from './common/api.js';
import { buildElement, replaceContent } from './common/dom.js';
import { askName, askYes } from './common/dialog.js';
import { icon } from './common/icons.js';
import { showHash } from './common/rail.js';
import { closeSlideshow, openSlideshow } from './common/slideshow.js';
import { closePhotoMenu, photoMenu } from './common/photo-menu.js';
import { folderOf } from './common/paths.js';
import { upper } from './hooks.js';
import { state } from './state.js';
import { titleBack, titleOver } from './page-title.js';
import { isOpen, openLibraryView } from './library-view.js';
import { watched } from './recent-wall.js';
import { countSaid, several } from './format.js';
import { askNewest, stillNewest } from './common/newest-ask.js';
import { PAGE, listPath, openedPath, readCards, readCollections, sendCollections } from './common/collections-calls.js';
import { maySharePublicly, shareCollection, updateLink } from './common/share-sheet.js';
import { shareWithFamily } from './common/collection-members.js';
import { forgetHearts } from './favorite.js';
import { can } from './common/me.js';
import { publishAsAlbum } from './album-editor.js';
import { albumsShown } from './common/features.js';
import { cloudItem, cloudName, sameItem } from './cloud-item.js';

const byId = (id) => document.getElementById(id);
export const COLLECTIONS_HASH = '#collections';
/** Where this browser keeps the order a collection open is shown in: one of ORDERS (the server's spellings). */
const ORDER_KEY = 'tagpup.collections.order';
const ORDERS = ['taken-desc', 'taken'];

/** The photos a collection open lists, and its slideshow shows: those holding the item it is narrowed to, else all. */
const shownIds = (reply) => reply.among || reply.ids;
/** The photos it lists as tiles: those holding the item, else the ones added on their own (a folder is its tile). */
const listedIds = (reply) => reply.among || reply.held;

/** POST `body` to /api/collections/<verb> (collections-calls.js): the panel's list, and which photos are hearted
 * (favorite.js: an add into Favorites, a rename or a delete of it, a photo taken out), are read again after. */
export function changeCollections(verb, body) {
    state.collections.listedIn = null;
    return sendCollections(verb, body).finally(forgetHearts);
}

function say(text, problem = false) {
    byId('collections-said').classList.toggle('problem', problem);
    byId('collections-said').textContent = text;
}

/** Ask `path` as the newest ask: `draw(reply)` only while it still is, for the library still open. */
const ask = (path, draw) => askNewest(state.collections, readCollections(path), reply => { say(''); draw(reply); }, err => {
    replaceContent(byId('collections-list'));
    say(failureSaid(err, 'The collections could not be read: the server did not answer.'), true);
});

/** A button of a tile; none to do (`act` null) is shown held. */
function chip(text, title, act) {
    const button = buildElement('button', { className: 'today-chip', text, title, attrs: { type: 'button' } });
    button.disabled = !act;
    if (act) button.addEventListener('click', act);
    return button;
}

function tile({ name, count, cover, title = name, open, actions }) {
    const opener = chip('', `Open ${name}`, open);
    opener.className = 'recent-cover';
    opener.append(cover);
    // The name wraps to two lines (style.css), the whole of it the card's title; a photo with no count shows none.
    const about = [name && buildElement('span', { className: 'recent-name', text: name }),
        count && buildElement('span', { className: 'recent-count', text: count })].filter(Boolean);
    return buildElement('article', { className: 'recent-card collections-card', title }, [opener,
        ...(about.length ? [buildElement('div', { className: 'recent-about' }, about)] : []),
        ...(actions.length ? [buildElement('div', { className: 'recent-actions' }, actions)] : [])]);
}

/** What a collection holds, under its name: "24 photos · 2 folders". */
function heldSaid(reply) {
    const parts = [reply.ids.length && countSaid(reply.ids.length), reply.folders.length && several(reply.folders.length, 'folder')];
    return parts.filter(Boolean).join(' · ');
}

/** Whose a collection open is and what the person may do, after what it holds: "Tern Holloway's · you can add", or
 * for its owner "shared with 2". */
function whoseSaid(reply) {
    if (reply.role !== 'owner') return `${reply.owner}'s · you can ${reply.role === 'add' ? 'add' : 'view'}`;
    return reply.members ? `shared with ${reply.members.toLocaleString()}` : '';
}

/** Share of a collection of the person's own: Favorites' is the public link alone (each person's own), another's the
 * family sheet, the public link offered from there; the list read again after a change. */
function share(kept) {
    return kept.favorites ? shareCollection(kept) : shareWithFamily(kept, { changed: () => (state.collections.reply
        ? openCollection(state.collections.reply.id, state.collections.shown) : askList()) });
}

function heading(title, reply, meta = '') {
    closePhotoMenu();
    state.collections.reply = reply;
    byId('collections-title').textContent = title;
    byId('collections-meta').textContent = reply ? [heldSaid(reply), whoseSaid(reply)].filter(Boolean).join(' · ') : meta;
    byId('collections-back').hidden = !reply;
    byId('collections-share').hidden = !(reply && reply.role === 'owner');
    byId('collections-slideshow').hidden = !(reply && shownIds(reply).length);
    byId('collections-order').hidden = !reply;
    drawOrder();
    drawCloud(reply);
    byId('collections-more').hidden = true;
    byId('collections-list').classList.toggle('collections-photos', Boolean(reply));
    // The server counts it from the photos it has just resolved (share_links.of_collection): no read of its own.
    const fresh = reply && reply.link && reply.link.new && maySharePublicly() ? reply.link.new : 0;
    byId('collections-shared').hidden = !fresh;
    byId('collections-shared-said').textContent = fresh ? `${fresh.toLocaleString()} new photos since you shared.` : '';
}

/** The order pressed: the one the collection open is asked in. */
function drawOrder() {
    document.querySelectorAll('#collections-order [data-order]').forEach(button => {
        button.setAttribute('aria-pressed', String(button.dataset.order === state.collections.order));
    });
}

/** The collection open asked again in `order`, as many photos shown as were, and the choice kept. */
function reorder(order) {
    if (!ORDERS.includes(order) || order === state.collections.order) return Promise.resolve();
    state.collections.order = order;
    window.localStorage.setItem(ORDER_KEY, order);
    drawOrder();
    const { reply, shown } = state.collections;
    return reply ? openCollection(reply.id, Math.max(shown, PAGE)) : Promise.resolve();
}

/** The collection open narrowed to a cloud item (`among`, {source, named}), or all of it again (null): the page's once
 * its reply is drawn, so a read that fails leaves the page as it was. */
const narrow = (among) => openCollection(state.collections.reply.id, PAGE, among);

/** The cloud of the collection open (none on the list): each item by how many of its photos it is on. */
function drawCloud(reply) {
    const items = reply && reply.cloud ? reply.cloud.items : [];
    const among = reply ? state.collections.among : null;
    byId('collections-cloud').hidden = !items.length && !among;
    const all = byId('collections-cloud-all');
    all.hidden = !among;
    all.textContent = among ? `Only ${among.named} (${(reply.among || []).length.toLocaleString()}) · Show all` : '';
    const top = Math.max(0, ...items.map(item => item.count));
    replaceContent(byId('collections-cloud-items'), ...items.map(item => {
        const pressed = sameItem(among, item.source);
        return cloudItem(item, {
            pressed, weight: top > 0 ? item.count / top : 0,
            title: pressed ? 'Show every photo again' : `${item.tag}: ${item.count.toLocaleString()} of these photos; show only these`,
            press: () => narrow(pressed ? null : { source: item.source, named: cloudName(item) }),
        });
    }));
}

/** Update link of the collection open, and the collection read again. */
function updateOpen() {
    const { reply, shown } = state.collections;
    if (!reply || !reply.link) return Promise.resolve();
    return updateLink(reply.link.id).then(said => said && openCollection(reply.id, shown).then(() => say(said)),
        err => say(failureSaid(err, 'The link could not be updated.'), true));
}

const collectionCover = (kept) => (kept.cover ? watched(kept.cover, 4 / 3) : icon('photo'));

function drawList(reply) {
    heading('Collections', null, reply.collections.length
        ? `${several(reply.collections.length, 'collection')} · to add photos or a folder, select them in Browse` : '');
    if (!reply.collections.length && !reply.shared.length) say("No collection yet: select photos in Browse and add them from the panel's Collections.");
    const own = reply.collections.map(kept => tile({
        name: kept.name, count: [countSaid(kept.count), kept.members && `shared with ${kept.members.toLocaleString()}`].filter(Boolean).join(' · '),
        cover: collectionCover(kept), open: () => openCollection(kept.id),
        actions: [chip('Rename', `Rename ${kept.name}`, () => rename(kept)),
            chip('Delete', `Delete ${kept.name}; its photos stay where they are`, () => forget(kept)),
            chip('Share', kept.favorites ? (maySharePublicly() ? `Share ${kept.name} publicly, by a link` : 'Ask the admin to share this')
                : `Share ${kept.name} with family`, () => share(kept)),
            // An album over it (docs/plans/albums.md, A-1: the admin's); Favorites is each person's own, never an album.
            // Asked at the click: the list may be drawn before /api/me has answered.
            kept.favorites || !albumsShown() ? null : chip('Publish as album', `Publish ${kept.name} as an album for the family`, () => (can('admin')
                ? publishAsAlbum(kept.id).catch(err => say(failureSaid(err, 'The album could not be made.'), true))
                : say('Ask the admin to publish this.', true)))].filter(Boolean),
    }));
    const shared = reply.shared.map(kept => tile({
        name: kept.name, count: `${countSaid(kept.count)} · ${kept.owner}'s`, cover: collectionCover(kept), open: () => openCollection(kept.id),
        title: `${kept.name}, ${kept.owner}'s: you can ${kept.role === 'add' ? 'add to it' : 'look at it'}`, actions: [],
    }));
    replaceContent(byId('collections-list'), ...own,
        ...(shared.length ? [buildElement('h2', { className: 'collections-group', text: 'Shared with me' }), ...shared] : []));
}

export const askList = () => ask(listPath(), drawList);

function rename(kept) {
    return askName('Rename collection', kept.name).then(name => name && changeCollections('rename', { id: kept.id, name })
        .then(askList, err => say(failureSaid(err, 'The collection could not be renamed.'), true)));
}

function forget(kept) {
    const unhearted = kept.favorites ? ' Every photo in it is no longer a favorite.' : '';
    return askYes(`Delete ${kept.name}? The photos in it stay where they are.${unhearted}`, { title: 'Delete collection', yes: 'Delete' })
        .then(yes => yes && changeCollections('delete', { id: kept.id })
            .then(askList, err => say(failureSaid(err, 'The collection could not be deleted.'), true)));
}

/** Take `body` (`{photos: [id]}` or a folder's `{item}`, as the reply holds it) out of the collection open, and read it
 * again, as many photos shown as were. */
function removeItem(body) {
    const { reply: { id }, shown } = state.collections;
    return changeCollections('remove', { id, ...body })
        .then(() => openCollection(id, shown), err => say(failureSaid(err, 'It could not be removed.'), true));
}

/** Leave for the live folder's photos in Browse, with its subfolders, as the collection holds it. */
function openFolder(folder) {
    const spec = { kind: 'folder', value: folder, recursive: true };
    return isOpen(spec) ? closeCollections() : openLibraryView(spec);
}

/** Leave for the Library's grid of the folder `card` is in, its own photos alone, with the photo open over it: once that
 * view is drawn with its ids (library-moves.js landInLibrary); the view open already, the photo is opened over it. */
function showInItsFolder(card) {
    const folder = folderOf(card.path);
    const spec = { kind: 'folder', value: folder, recursive: false };
    closeSlideshow();
    if (isOpen(spec)) {
        closeCollections();
        return upper.openLibraryPhoto(card.id);
    }
    state.moves.anchor = { id: card.id, folder, toKind: 'library', open: true };
    return openLibraryView(spec);
}

/** What a photo's menu adds here, on its tile and in the slideshow. */
const MORE = Object.freeze([{ words: 'Open its folder in TagPup', glyph: () => icon('folder'), act: showInItsFolder }]);

/** Show the collection open (its photos holding the item it is narrowed to) from photo `at`. */
const slideshowFrom = (reply, at) => openSlideshow(shownIds(reply), at, { label: reply.name, more: MORE });

/** "Added by Wren Holloway", for an item someone other than its owner added. */
const addedBySaid = (name) => (name ? `Added by ${name}` : '');

const folderTile = (item) => tile({
    name: item.name, title: item.folder, cover: icon('folder'),
    count: [item.missing ? 'Missing: renamed or gone' : countSaid(item.count), addedBySaid(item.added_by)].filter(Boolean).join(' · '),
    open: item.missing ? null : () => openFolder(item.folder),
    actions: item.removable ? [chip('Remove', `Take ${item.name} out of this collection`, () => removeItem({ item: item.item }))] : [],
});

function photoTile(card) {
    const { reply } = state.collections;
    return tile({
        name: card.title || '', count: addedBySaid(reply.added_by[card.id]), cover: watched(card, 4 / 3),
        open: () => slideshowFrom(reply, Math.max(0, shownIds(reply).indexOf(card.id))),
        // A photo there through a folder is not an item of its own: taking it out is the folder's Remove. A member takes
        // out only what they added (the server's `removable`).
        actions: [photoMenu(card, { more: MORE }), ...(reply.removable.includes(card.id)
            ? [chip('Remove', 'Take this photo out of the collection; the photo itself stays', () => removeItem({ photos: [card.id] }))] : [])],
    });
}

/** The next PAGE photos added on their own (`held`) of the collection open, or of those holding the item it is narrowed
 * to, appended: true when they were; a failure says so and offers Show more again. A folder's photos are its tile's, not
 * listed here unless narrowed. */
function showMore() {
    const { reply, shown } = state.collections;
    const wanted = stillNewest(state.collections);
    const ids = listedIds(reply).slice(shown, shown + PAGE);
    const more = byId('collections-more');
    more.hidden = true;
    if (!ids.length) return Promise.resolve(false);
    // Read for this reply: one drawn since (a narrowing, an order, a Remove asked before the press) takes nothing of it.
    const current = () => wanted() && state.collections.reply === reply;
    return readCards(ids).then(({ cards }) => {
            if (!current()) return false;
            state.collections.shown = shown + ids.length;
            byId('collections-list').append(...cards.map(photoTile));
            more.hidden = state.collections.shown >= listedIds(reply).length;
            return true;
        }, err => {
            if (!current()) return false;
            more.hidden = false;
            say(failureSaid(err, 'The photos could not be read: the server did not answer.'), true);
            return false;
        });
}

/** Pages of photos until `wanted` are shown, or all, or a read fails or is overtaken. */
const showUpTo = (wanted) => showMore().then(drawn => (drawn && state.collections.shown < wanted ? showUpTo(wanted) : null));

/** What a collection open is asked: its id, the order chosen, its cloud, and the cloud item it is narrowed to. */
function openedAsked(id, among) {
    const narrowed = among ? `&among=${encodeURIComponent(JSON.stringify(among.source))}` : '';
    return `${openedPath(id)}&order=${state.collections.order}&cloud=1${narrowed}`;
}

/** One collection open: its folders, then the photos added on their own a page at a time, `keep` of them at first (a page, or as many as were
 * shown before a Remove); narrowed to a cloud item (`among`; the one drawn, for the collection open again), the photos
 * holding it alone. Another collection opened is not narrowed. */
export function openCollection(id, keep = PAGE, among = (state.collections.reply && state.collections.reply.id === id
    ? state.collections.among : null)) {
    return ask(openedAsked(id, among), reply => {
        state.collections.among = among;
        heading(reply.name, reply);
        state.collections.shown = 0;
        if (!reply.ids.length && !reply.folders.length) say('Nothing in this collection yet.');
        else if (reply.among && !reply.among.length) say(`No photo in this collection has ${state.collections.among.named} now.`);
        replaceContent(byId('collections-list'), ...(reply.among ? [] : reply.folders.map(folderTile)));
        return showUpTo(keep);
    });
}

export function openCollections() {
    state.collections.open = true;
    byId('collections-page').hidden = false;
    document.body.classList.add('collections-open');
    showHash(COLLECTIONS_HASH);
    titleOver('Collections');
    return askList();
}

/** Back to what was open under Collections; nothing it asked is drawn after this. */
export function closeCollections() {
    state.collections.open = false;
    closeSlideshow();
    byId('collections-page').hidden = true;
    document.body.classList.remove('collections-open');
    if (window.location.hash === COLLECTIONS_HASH) showHash('');
    titleBack();
}

/** The address opens and closes it (the rail's entry, a new place, Back and Forward), as Recent's does. */
export function wireCollections() {
    const followAddress = () => {
        const asked = window.location.hash === COLLECTIONS_HASH;
        if (asked && !state.collections.open) openCollections();
        else if (!asked && state.collections.open) closeCollections();
    };
    const kept = window.localStorage.getItem(ORDER_KEY);
    if (ORDERS.includes(kept)) state.collections.order = kept;
    byId('collections-back').addEventListener('click', askList);
    document.querySelectorAll('#collections-order [data-order]').forEach(button => {
        button.addEventListener('click', () => reorder(button.dataset.order));
    });
    byId('collections-cloud-all').addEventListener('click', () => narrow(null));
    byId('collections-more').addEventListener('click', () => showMore());
    byId('collections-update').addEventListener('click', updateOpen);
    byId('collections-share').addEventListener('click', () => share(state.collections.reply));
    byId('collections-slideshow').addEventListener('click', () => slideshowFrom(state.collections.reply, 0));
    window.addEventListener('hashchange', followAddress);
    window.addEventListener('popstate', followAddress);
    queueMicrotask(followAddress);
}
