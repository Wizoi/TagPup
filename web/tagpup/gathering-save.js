/**
 * Saving a gathering's kept photos where its head's Save alone cannot (docs/plans/gather-redesign.md, V3; #5168; ported from
 * the workbench's Import, whose page is gone: V4), over POST /api/gather/import, GET /api/gather/suggestions and POST /api/gather/folder:
 * the one sender of a Save, its reply said on the status line. A backfill (no folder) is saved into folders from its
 * suggested folders, each taking its cluster's kept ones alone: one the library has, or a new one (Create folder: its name and
 * where it is made, the server's, editable) made for it, and a reply naming it (made, or there from another tab or a
 * second press) keeps it for the suggestion, which then offers Save into it. An event's Save that found its folder gone
 * (renamed or moved outside TagPup: `folder_gone`) offers Choose the folder, pointing the gathering at it for Save again; so
 * does a planned folder's first Save that found a folder made at its name (409 `folder`, filled in: never filed into unasked).
 * Each press is the head's one press out (gathering-head.js `pressed`), so two Saves never go at once; the server makes one
 * folder however many arrive. What it holds is of the gathering shown (`state.gatherSave.for`).
 */
import { api, failureSaid } from './common/api.js';
import { buildElement, replaceContent } from './common/dom.js';
import { baseName } from './common/paths.js';
import { decisionsSent } from './common/gather-decide.js';
import { isBackfill } from './common/gather-kinds.js';
import { state } from './state.js';
import { setStatus } from './status.js';
import { folderField, forgetFolders } from './gathering-folders.js';
import { gatherSave } from './elements.js';

const sayStatus = (text, problem = false) => setStatus(problem ? 'error' : 'ready', text, { transient: !problem });

const postSave = (path, body) => api.fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
    .then(res => api.answered(res, 'The server did not answer.'));

/** The suggestion's key: its gathering and its first candidate. */
const keyOf = (g, suggestion) => `${g.id}:${suggestion.candidates[0]}`;

/**
 * A Save of the gathering `g` (`body`: the head's `{id}`, a folder chosen, or Create folder's), once the decisions pressed
 * before it are answered; resolves whether every kept one was saved. A reply naming a new folder is kept for `key`.
 */
/** What a Save's reply (the import's, or step 4's finish's) says of the folder, kept for the gathering `g`: its folder gone
 * or one standing at its planned name (Choose the folder), a new folder made for the suggestion `key`. */
export function followSaveReply(g, extra, key = '') {
    const s = state.gatherSave;
    if (extra.folder_gone) s.gone.set(g.id, '');
    else if (extra.folder && !extra.new_folder) s.gone.set(g.id, extra.folder);   // a folder at the planned name
    if (extra.new_folder && key) s.made.set(key, extra.new_folder);
}

export function saveWith(g, body, key = '') {
    const keep = extra => followSaveReply(g, extra, key);
    sayStatus('Saving...');
    return decisionsSent(state.gatherDecide).then(() => postSave('/api/gather/import', body)).then((answer) => {
        keep(answer);
        const left = (answer.not_imported || []).length;
        const why = (answer.errors || []).map(([, sentence]) => sentence)[0];
        sayStatus(`Saved ${answer.changed}.` + (left ? ` ${left} left kept: Save again carries on where it stopped.` : '')
            + (why ? ` ${why}` : '') + (answer.indexing ? ' The folder is being indexed.' : ''), Boolean(left));
        return !left;
    }, (err) => {
        keep(err.extra || {});
        sayStatus(failureSaid(err, 'The server did not answer: some may have been saved. The gathering is read again.'), true);
        return false;
    });
}

/** Read the suggested folders of the gathering `g`, then draw them; a reply for another gathering is dropped. */
function readSuggestions(g, hooks) {
    const s = state.gatherSave;
    s.suggestions = null;   // "Reading...": a list read before a Save is not pressed again meanwhile
    forgetFolders();   // a folder a Save made is offered by the fields drawn next
    api.fetch(`/api/gather/suggestions?id=${g.id}`).then(res => api.answered(res, 'The server did not answer.')).then((answer) => {
        if (s.for !== g.id) return;
        Object.assign(s, { suggestions: answer.suggestions || [], problem: '' });
    }, (err) => {
        if (s.for === g.id) Object.assign(s, { suggestions: [], problem: `The suggested folders could not be read: ${failureSaid(err, 'the server did not answer.')}` });
    }).then(() => { if (s.for === g.id) drawSave(hooks); });
}

const saveButton = (text, onClick) => {
    const made = buildElement('button', { className: 'btn btn-secondary btn-sm', text, attrs: { type: 'button', 'data-needs': 'admin' } });
    made.disabled = Boolean(state.gatherHead.out);
    made.addEventListener('click', onClick);
    return made;
};

/** A Save from the suggested folders, then the list read again: a cluster saved is no longer offered (the workbench's re-read). */
function savedFromList(g, body, key, hooks) {
    const s = state.gatherSave;
    hooks.press('save', () => saveWith(g, body, key).then((whole) => {
        if (s.open && s.for === g.id) readSuggestions(g, hooks);
        return whole;
    }));
}

/** A suggestion's row: its sentence, and Save into its folder, or Create folder (Save into the one made once it is). */
function suggestionRow(g, suggestion, hooks) {
    const s = state.gatherSave;
    const key = keyOf(g, suggestion);
    const into = (folder, body) => saveButton(`Save into ${baseName(folder)}`, () => savedFromList(g, body, key, hooks));
    let offer;
    const there = suggestion.folder || s.made.get(key);
    if (there) offer = into(there, { id: g.id, folder: there, candidates: suggestion.candidates });
    else {
        if (!s.fields.has(key)) {
            s.fields.set(key, { name: buildElement('input', { className: 'gather-name-input', attrs: { type: 'text', value: suggestion.new_name || '', 'aria-label': 'The new folder\'s name' } }),
                inside: folderField({ listId: `gather-save-inside-${suggestion.candidates[0]}`, value: suggestion.parent || '', label: 'Where the new folder is made', place: true,
                    shown: () => s.for === g.id, said: text => sayStatus(text, true) }) });
        }
        const { name, inside } = s.fields.get(key);
        const create = saveButton('Create folder', () => {
            const named = name.value.trim();
            const parent = inside.input.value.trim();
            if (!named || !parent) sayStatus(!named ? 'Name the new folder.' : 'Choose where the new folder is made.', true);
            else savedFromList(g, { id: g.id, folder: parent, new_folder: named, candidates: suggestion.candidates }, key, hooks);
        });
        offer = buildElement('span', { className: 'gather-field-row' }, [name, ' in ', inside.row, create]);
    }
    return buildElement('li', { className: 'gather-card-row' }, [buildElement('span', { className: 'gather-card-text', text: suggestion.sentence }), offer]);
}

/** Choose the folder: the gathering pointed at the folder typed or picked (the one standing at its planned name filled in), then Save again. */
function chooseRow(g, hooks) {
    const s = state.gatherSave;
    const there = s.gone.get(g.id);
    if (!s.chooser) {
        s.chooser = folderField({ listId: 'gather-save-choose', value: there, label: there ? 'The gathering\'s folder' : 'The event folder where it is now',
            shown: () => s.for === g.id, said: text => sayStatus(text, true) });
    }
    const choose = saveButton('Choose the folder', () => {
        const folder = s.chooser.input.value.trim();
        if (!folder) {
            sayStatus('Choose the folder where the event folder is now.', true);
            return;
        }
        hooks.press('choose', () => postSave('/api/gather/folder', { id: g.id, folder }).then((answer) => {
            s.gone.delete(g.id);
            s.chooser = null;
            sayStatus(`The gathering's folder is ${answer.gathering.folder_name} now: Save again.`);
        }, err => sayStatus(failureSaid(err, 'The server did not answer: the folder may not be chosen.'), true)));
    });
    return buildElement('div', { className: 'gather-card-row' }, [buildElement('p', { className: 'gather-card-text',
        text: there ? 'A folder stands where the gathering\'s new folder was to be made. Choose it, or another folder, then Save again.'
            : 'The event folder is not where it was. Choose the folder where it is now, then Save again.' }), s.chooser.row, choose]);
}

/** The head's Save of a backfill: its suggested folders shown, or hidden again. */
export function toggleSuggestions(g, hooks) {
    const s = state.gatherSave;
    s.open = !s.open;
    if (s.open) readSuggestions(g, hooks);
    drawSave(hooks);
}

/** Draw what the gathering shown offers beyond its head's Save: a backfill's suggested folders, while asked; Choose the folder. */
export function drawSave(hooks) {
    const g = state.gatherHead.shown;
    const s = state.gatherSave;
    const id = g && g.open ? g.id : 0;
    if (s.for !== id) Object.assign(s, { for: id, open: false, suggestions: null, problem: '', fields: new Map(), chooser: null });
    const backfill = Boolean(id && isBackfill(g) && s.open);
    const gone = Boolean(id && s.gone.has(id));
    gatherSave.classList.toggle('hidden', !backfill && !gone);
    if (!backfill && !gone) return;
    const listed = s.suggestions;
    replaceContent(gatherSave, gone ? chooseRow(g, hooks) : null,
        backfill && !listed ? buildElement('p', { className: 'gather-muted', text: 'Reading the suggested folders...' }) : null,
        backfill && s.problem ? buildElement('p', { className: 'gather-problem', text: s.problem }) : null,
        backfill && listed && !listed.length && !s.problem ? buildElement('p', { className: 'gather-muted', text: 'No folder is suggested yet: keep more photos, or give the gathering a folder.' }) : null,
        backfill && listed && listed.length ? buildElement('ul', { className: 'gather-save-list' }, listed.map(each => suggestionRow(g, each, hooks))) : null);
}
