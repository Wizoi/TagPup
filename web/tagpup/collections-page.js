/**
 * Collections (docs/plans/collections.md, cut 2), the rail's `#collections`: the person's own in this library, each with
 * Rename, Delete and Share (coming later); one opened shows its folders (live; one gone marked, with Remove) and its photos
 * PAGE at a time, with Slideshow and Remove. Only the last ask's reply (state.collections.asked), for the library still
 * open, is drawn; a refusal (this PC with no admin account) is the server's sentence.
 */
import { api, libraryIn } from './common/api.js';
import { buildElement, replaceContent } from './common/dom.js';
import { askName, askYes } from './common/dialog.js';
import { icon } from './common/icons.js';
import { showHash } from './common/rail.js';
import { closeSlideshow, openSlideshow } from './common/slideshow.js';
import { usage } from './common/usage.js';
import { state } from './state.js';
import { isOpen, openLibraryView } from './library-view.js';
import { countSaid } from './recent-wall.js';

const byId = (id) => document.getElementById(id);
export const COLLECTIONS_HASH = '#collections';
/** How many photo cards one Show more reads (the server reads at most 200, /api/library/cards). */
const PAGE = 60;

/** POST `body` to /api/collections/<verb>: its reply, or a rejection in the server's sentence. */
export function changeCollections(verb, body) {
    return api.fetch(`/api/collections/${verb}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
        .then(res => api.answered(res, 'The collection could not be changed: the server did not answer.'));
}

/** What a failed read or write says: the server's own sentence, else `fallback`. */
export const failureSaid = (err, fallback) => (err && err.said ? err.message : fallback);

function say(text, problem = false) {
    byId('collections-said').classList.toggle('problem', problem);
    byId('collections-said').textContent = text;
}

/** Ask `path` as the newest ask: `draw(reply)` only while it still is, for the library still open. */
function ask(path, draw) {
    const asked = ++state.collections.asked;
    const library = libraryIn(window.location.pathname);
    const current = () => state.collections.open && asked === state.collections.asked && library === libraryIn(window.location.pathname);
    return api.fetch(path).then(res => api.answered(res, 'The collections could not be read.')).then(reply => {
        if (current()) { say(''); draw(reply); }
    }, err => {
        if (!current()) return;
        replaceContent(byId('collections-list'));
        say(failureSaid(err, 'The collections could not be read: the server did not answer.'), true);
    });
}

/** A card's picture, seen once it has been half on screen a second (web/common/usage.js). */
function picture(card) {
    const img = buildElement('img', { attrs: { alt: '', loading: 'lazy', decoding: 'async', src: api.image(card.thumb) } });
    usage.watch(img, card.id);
    return img;
}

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
    return buildElement('article', { className: 'recent-card', title }, [opener,
        buildElement('div', { className: 'recent-about' }, [
            buildElement('span', { className: 'recent-name', text: name }), buildElement('span', { className: 'recent-count', text: count }),
        ]),
        buildElement('div', { className: 'recent-actions' }, actions)]);
}

function heading(title, reply) {
    state.collections.reply = reply;
    byId('collections-title').textContent = title;
    byId('collections-back').hidden = !reply;
    byId('collections-slideshow').hidden = !(reply && reply.ids.length);
    byId('collections-more').hidden = true;
    byId('collections-list').classList.toggle('collections-photos', Boolean(reply));
}

function drawList(reply) {
    heading('Collections', null);
    if (!reply.collections.length) say("No collection yet: select photos in Browse and add them from the panel's Collections.");
    replaceContent(byId('collections-list'), ...reply.collections.map(kept => tile({
        name: kept.name, count: countSaid(kept.count), cover: kept.cover ? picture(kept.cover) : icon('photo'),
        open: () => openCollection(kept.id),
        actions: [chip('Rename', `Rename ${kept.name}`, () => rename(kept)),
            chip('Delete', `Delete ${kept.name}; its photos stay where they are`, () => forget(kept)),
            chip('Share', 'Sharing a collection is coming later', null)],
    })));
}

export const askList = () => ask('/api/collections', drawList);

function rename(kept) {
    return askName('Rename collection', kept.name).then(name => name && changeCollections('rename', { id: kept.id, name })
        .then(askList, err => say(failureSaid(err, 'The collection could not be renamed.'), true)));
}

function forget(kept) {
    return askYes(`Delete ${kept.name}? The photos in it stay where they are.`, { title: 'Delete collection', yes: 'Delete' })
        .then(yes => yes && changeCollections('delete', { id: kept.id })
            .then(askList, err => say(failureSaid(err, 'The collection could not be deleted.'), true)));
}

/** Take `body` (`{photos: [id]}` or a folder's `{item}`, as the reply holds it) out of the collection open, and read it again. */
function removeItem(body) {
    const { id } = state.collections.reply;
    return changeCollections('remove', { id, ...body })
        .then(() => openCollection(id), err => say(failureSaid(err, 'It could not be removed.'), true));
}

/** Leave for the live folder's photos in Browse, with its subfolders, as the collection holds it. */
function openFolder(folder) {
    const spec = { kind: 'folder', value: folder, recursive: true };
    return isOpen(spec) ? closeCollections() : openLibraryView(spec);
}

const folderTile = (item) => tile({
    name: item.name, title: item.folder, cover: icon('folder'),
    count: item.missing ? 'Missing: renamed or gone' : countSaid(item.count),
    open: item.missing ? null : () => openFolder(item.folder),
    actions: [chip('Remove', `Take ${item.name} out of this collection`, () => removeItem({ item: item.item }))],
});

function photoTile(card) {
    const { reply } = state.collections;
    return tile({
        name: card.title || '', count: '', cover: picture(card),
        open: () => openSlideshow(reply.ids, Math.max(0, reply.ids.indexOf(card.id)), { label: reply.name }),
        // A photo there through a folder is not an item of its own: taking it out is the folder's Remove.
        actions: reply.held.includes(card.id)
            ? [chip('Remove', 'Take this photo out of the collection; the photo itself stays', () => removeItem({ photos: [card.id] }))] : [],
    });
}

/** The next PAGE photos of the collection open, appended; a failure says so and offers Show more again. */
function showMore() {
    const { reply, asked, shown } = state.collections;
    const ids = reply.ids.slice(shown, shown + PAGE);
    const more = byId('collections-more');
    more.hidden = true;
    if (!ids.length) return Promise.resolve();
    return api.fetch(`/api/library/cards?ids=${ids.join(',')}`).then(res => api.answered(res, 'The photos could not be read.'))
        .then(({ cards }) => {
            if (asked !== state.collections.asked) return;
            state.collections.shown = shown + ids.length;
            byId('collections-list').append(...cards.map(photoTile));
            more.hidden = state.collections.shown >= reply.ids.length;
        }, err => {
            if (asked !== state.collections.asked) return;
            more.hidden = false;
            say(failureSaid(err, 'The photos could not be read: the server did not answer.'), true);
        });
}

/** One collection open: its folders, then its photos a page at a time. */
export function openCollection(id) {
    return ask(`/api/collections/photos?id=${encodeURIComponent(id)}`, reply => {
        heading(reply.name, reply);
        state.collections.shown = 0;
        if (!reply.ids.length && !reply.folders.length) say('Nothing in this collection yet.');
        replaceContent(byId('collections-list'), ...reply.folders.map(folderTile));
        return showMore();
    });
}

export function openCollections() {
    state.collections.open = true;
    byId('collections-page').hidden = false;
    document.body.classList.add('collections-open');
    showHash(COLLECTIONS_HASH);
    return askList();
}

/** Back to what was open under Collections; nothing it asked is drawn after this. */
export function closeCollections() {
    state.collections.open = false;
    closeSlideshow();
    byId('collections-page').hidden = true;
    document.body.classList.remove('collections-open');
    if (window.location.hash === COLLECTIONS_HASH) showHash('');
}

/** The address opens and closes it (the rail's entry, a new place, Back and Forward), as Recent's does. */
export function wireCollections() {
    const followAddress = () => {
        const asked = window.location.hash === COLLECTIONS_HASH;
        if (asked && !state.collections.open) openCollections();
        else if (!asked && state.collections.open) closeCollections();
    };
    byId('collections-back').addEventListener('click', askList);
    byId('collections-more').addEventListener('click', showMore);
    byId('collections-slideshow').addEventListener('click', () => openSlideshow(state.collections.reply.ids, 0, { label: state.collections.reply.name }));
    window.addEventListener('hashchange', followAddress);
    window.addEventListener('popstate', followAddress);
    queueMicrotask(followAddress);
}
