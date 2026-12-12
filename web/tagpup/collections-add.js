/**
 * The panel's Collections (docs/plans/collections.md, cut 2), a library view's (a folder from the disk has no ids): which
 * of the person's collections hold the selection (GET /api/collections?photos=, the light read of names and holding, up
 * to ASKABLE photos; for more, or a selection refused, or none, how many there are or why, never that none holds it; with
 * nothing selected not asked again once the list is known), and Add to... or New collection, the selection's ids at once. Read again once the clicks settle (selection.js), the last ask's reply
 * drawn; a button is held while its question or write is out (holdWhileAsked), so rapid clicks send one write.
 */
import { api, failureSaid, libraryIn } from './common/api.js';
import { askName, askOwner, holdWhileAsked } from './common/dialog.js';
import { state } from './state.js';
import { isIdSelected, selectionCount, selectionRequest } from './selected.js';
import { changeCollections } from './collections-page.js';

const byId = (id) => document.getElementById(id);
/** The most photos /api/collections?photos= is asked about (the server's /api/library/cards cap, MAX_CARDS). */
const ASKABLE = 200;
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
    const query = ids.length <= ASKABLE ? ids.join(',') : '';
    return api.fetch(`/api/collections?photos=${query}`).then(res => api.answered(res, 'The collections could not be read.'))
        .then(reply => mine === state.collections.panelAsked && library === libraryIn(window.location.pathname) && draw(reply.collections, chosen, library),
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

function chooseCollection(title) {
    const { listed } = state.collections;
    return askOwner({ title, choices: [...listed.map(kept => [String(kept.id), kept.name]), ['cancel', 'Cancel']],
        primary: listed.length ? String(listed[0].id) : 'cancel', cancel: 'cancel', className: 'collection-choice' })
        .then(choice => listed.find(kept => String(kept.id) === choice) || null);
}

/** Add `body` to `kept`, and say how many it added: the server's count, not the ones sent. */
function addTo(kept, body) {
    if (!kept) return null;
    return changeCollections('add', { id: kept.id, ...body })
        .then(reply => ask().then(() => say(`Added ${reply.added.toLocaleString()} to ${kept.name}.`)), err => say(failureSaid(err, 'Nothing was added: the server did not answer.'), true));
}

function addSelection(choose) {
    const { ids, sentence } = selectedIds();
    if (!ids || !ids.length) return say(sentence || 'Nothing is selected.', true);
    return choose().then(kept => addTo(kept, { photos: ids }));
}

function newCollection() {
    return askName('New collection').then(name => name && changeCollections('create', { name })
        .then(made => made, err => say(failureSaid(err, 'The collection could not be made.'), true)));
}

export function wireCollectionsPanel() {
    const held = (id, work) => byId(id).addEventListener('click', (event) => holdWhileAsked(event.currentTarget, work));
    held('btn-collections-add', () => addSelection(() => chooseCollection('Add to a collection')));
    held('btn-collections-new', () => addSelection(newCollection));
}
