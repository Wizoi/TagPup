/**
 * The panel's Collections (docs/plans/collections.md, cut 2), a library view's (a folder from the disk has no ids): which
 * of the person's collections hold the selection (GET /api/collections?photos=, the light read of names and holding, up
 * to ASKABLE photos; for more, or a selection refused, or none, how many there are or why, never that none holds it; with
 * nothing selected not asked again once the list is known), and Add to... or New collection, the selection's ids at once. Read again once the clicks settle (selection.js), the last ask's reply
 * drawn; a button is held while its question or write is out (holdWhileAsked), so rapid clicks send one write.
 *
 * And a folder's Actions menu's Add this folder to a collection (docs/plans/collections.md, cut 3; offered by verbs.js's
 * table on a folder the library holds): `{folder}` sent to the one picked or a new one, the server's count said on the
 * status line.
 *
 * And the selection's Favorite and Unfavorite (docs/plans/favorites.md, cut 2): the ids at once through favorite.js, the
 * server's count said on the panel's line.
 */
import { failureSaid, libraryIn } from './common/api.js';
import { holdWhileAsked } from './common/dialog.js';
import { state } from './state.js';
import { isIdSelected, selectionCount, selectionRequest } from './selected.js';
import { btnCollectFolder, btnPublishFolder } from './elements.js';
import { workFolder } from './looking.js';
import { setStatus } from './status.js';
import { changeCollections } from './collections-page.js';
import { publishAsAlbum } from './album-editor.js';
import { baseName, folderOf } from './common/paths.js';
import { BUSY, heart } from './favorite.js';
import { ASKABLE, addAsked, addable, addedSaid, chooseCollection, favoriteSaid, folderAddedSaid, listPath, newCollection, readCollections } from './common/collections-calls.js';

const byId = (id) => document.getElementById(id);
const SETTLE_MS = 250;

function say(text, problem = false) {
    const line = byId('selection-collections-said');
    line.classList.toggle('problem', problem);
    line.textContent = text;
}

/** The selection's ids, or the sentence saying why they cannot be sent; none (`ids` empty) when nothing is selected. */
function selectedIds() {
    if (!selectionCount()) return { ids: [] };
    const plan = selectionRequest();
    if (!plan.ok) return { sentence: plan.sentence };
    // A Select all names the view, not its ids: the page holds them all (/api/library/ids reads up to 200,000 at once).
    return { ids: plan.body.ids || state.library.ids.filter(isIdSelected) };
}

/** The panel's line: which hold the selection when it was asked about; else why it was not (the selection refused), or
 * how many collections there are (nothing selected, or more than ASKABLE). */
function draw(collections, { ids, sentence }, library) {
    Object.assign(state.collections, { listed: collections, listedIn: library });
    byId('btn-collections-add').hidden = !collections.length;
    if (sentence) return say(sentence);
    if (!ids.length || ids.length > ASKABLE) return say(`${collections.length.toLocaleString()} collection${collections.length === 1 ? '' : 's'}.`);
    const holding = collections.filter(kept => kept.holding > 0);
    say(holding.length ? `In ${holding.map(kept => kept.holding === ids.length ? kept.name : `${kept.name} (${kept.holding})`).join(', ')}.`
        : 'In no collection.');
}

/** Read the person's collections, and which hold the selection, for the panel. */
function ask() {
    const mine = ++state.collections.panelAsked;
    const library = libraryIn(window.location.pathname);
    const chosen = selectedIds();
    const { ids = [] } = chosen;
    return readCollections(listPath(ids.length <= ASKABLE ? ids : []))
        .then(reply => mine === state.collections.panelAsked && library === libraryIn(window.location.pathname) && draw(addable(reply), chosen, library),
            err => mine === state.collections.panelAsked && say(failureSaid(err, 'The collections could not be read: the server did not answer.'), true));
}

/** The selection changed: shown in a library view only, and read again once the clicks settle; with nothing selected
 * and the list of this library known, drawn from it (a slower reply for an earlier selection not drawn after). */
export function paintCollections() {
    byId('selection-collections').hidden = !state.library;
    clearTimeout(state.collections.panelTimer);
    if (!state.library) return;
    const library = libraryIn(window.location.pathname);
    if (!selectionCount() && state.collections.listedIn === library) {
        state.collections.panelAsked++;
        draw(state.collections.listed, { ids: [] }, library);
    } else state.collections.panelTimer = setTimeout(ask, SETTLE_MS);
}

/** Add `body` to `kept`, and say how many it added: the server's count, not the ones sent. */
function addTo(kept, body) {
    if (!kept) return null;
    return changeCollections('add', { id: kept.id, ...body })
        .then(reply => ask().then(() => say(addedSaid(reply.added, kept.name))), err => say(failureSaid(err, 'Nothing was added: the server did not answer.'), true));
}

function addSelection(choose) {
    const { ids, sentence } = selectedIds();
    if (!ids || !ids.length) return say(sentence || 'Nothing is selected.', true);
    return choose(ids.length).then(kept => addTo(kept, { photos: ids }));
}

/** The selection hearted (`on`) or not, at once, and the panel's line read again: the server's count. */
function favoriteSelection(on) {
    const { ids, sentence } = selectedIds();
    if (!ids || !ids.length) return say(sentence || 'Nothing is selected.', true);
    return heart(ids, on, { quiet: true }).then(reply => (reply === BUSY
        ? say('A heart of one of these is still being saved: try again in a moment.', true)
        : reply && ask().then(() => say(favoriteSaid(reply, on, ids.length)))));
}

const madeHere = () => newCollection(changeCollections)
    .catch(err => { say(failureSaid(err, 'The collection could not be made.'), true); return null; });

/** The folder open, with its subfolders, added to a collection picked or made: the server's count on the status line. */
function addFolder() {
    const folder = workFolder();
    if (!folder) return null;
    return addAsked({ folder }, { title: 'Add this folder to a collection', send: changeCollections })
        .then(done => done && setStatus('ready', folderAddedSaid(done.added, done.name)),
            err => setStatus('error', failureSaid(err, 'The folder was not added: the server did not answer.'), { transient: false }));
}

/** The name a folder's collection takes: its own ("Christmas"), else with its parent ("Christmas (2024)"), else that
 * with the next free number ("Christmas (2024) 2"), none of `taken` (the person's collections' names, any case). */
function nameFor(folder, taken) {
    const used = new Set(taken.map(name => name.toLowerCase()));
    const own = baseName(folder);
    const parent = baseName(folderOf(folder));
    const withParent = parent ? `${own} (${parent})` : own;
    if (!used.has(own.toLowerCase())) return own;
    if (!used.has(withParent.toLowerCase())) return withParent;
    let n = 2;
    while (used.has(`${withParent} ${n}`.toLowerCase())) n++;
    return `${withParent} ${n}`;
}

/** The folder open published as an album: a collection named after it holding it (with its subfolders), then its
 * album's editor; a refusal (not the admin) is the server's sentence. A collection made for it that could not hold
 * the folder is deleted again, not left empty. */
function publishFolder() {
    const folder = workFolder();
    if (!folder) return null;
    let made = null;
    return readCollections(listPath())
        .then(listed => changeCollections('create', { name: nameFor(folder, listed.collections.map(kept => kept.name)) }))
        .then(created => { made = created; return changeCollections('add', { id: made.id, folder }); })
        .then(() => publishAsAlbum(made.id),
            err => {
                setStatus('error', failureSaid(err, 'The folder was not published: the server did not answer.'), { transient: false });
                return made && changeCollections('delete', { id: made.id }).catch(() => null);
            });
}

export function wireCollectionsPanel() {
    const held = (id, work) => byId(id).addEventListener('click', (event) => holdWhileAsked(event.currentTarget, work));
    held('btn-collections-add', () => addSelection((asked) => chooseCollection(state.collections.listed, 'Add to a collection', { asked })));
    held('btn-collections-new', () => addSelection(madeHere));
    held('btn-favorite-selection', () => favoriteSelection(true));
    held('btn-unfavorite-selection', () => favoriteSelection(false));
    btnCollectFolder.addEventListener('click', (event) => holdWhileAsked(event.currentTarget, addFolder));
    btnPublishFolder.addEventListener('click', (event) => holdWhileAsked(event.currentTarget, publishFolder));
}
