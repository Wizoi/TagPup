/**
 * Import and the suggested folders of the Gather view (gather.js; docs/plans/event-gathering.md, F6), over POST
 * /api/gather/import and GET /api/gather/suggestions (docs/SPEC_TAGPUP_GUI.md).
 *
 * Import copies the approved candidates into the event folder (tagpup.services.gather_import) and says what happened to
 * each, by its name: imported, skipped with why, not imported with the server's sentence. An import cut off half way
 * (a share that stopped answering, an index that began on the folder) leaves the rest approved, and says so: Import
 * again carries on where it stopped. A refusal of the whole (no folder, the folder gone, being indexed, the share away)
 * is the server's sentence; the folder gone (renamed or moved outside TagPup) offers Choose the folder, the folder where it is
 * now, which points the gathering at it (POST /api/gather/folder) for Import again. One import at a time in a gathering: a press while its import is sent is told to wait; an
 * import waits for the decisions pressed before it to be sent and answered. What an import said is kept with its
 * gathering, shown whenever it is open, and the queue is read again after, whatever the answer.
 *
 * The out-of-window shots are offered as suggested folders, each the server's sentence: Select these selects its
 * candidates in the queue (to approve, reject or look at); a backfill (a gathering of no folder) picks the folder it
 * imports into from them; an event's gathering files a cluster offered to another folder into it alone (Import into
 * it, the cluster's approved, as Create folder's).
 *
 * A suggested new folder offers Create folder: its name (the server's, its day) and where it is made (the server's
 * place, or one chosen) editable, and one press makes the folder, adds it to the library and imports that cluster's
 * approved into it (POST /api/gather/import with `new_folder`), one import at a time as Import. A reply naming the
 * folder (made, or there already from another tab) keeps it for the suggestion, which then offers Import into it: an
 * import refused after the folder was made carries on there.
 */
import { api, failureSaid } from './common/api.js';
import { buildElement, replaceContent } from './common/dom.js';
import { baseName } from './common/paths.js';
import { decisionsSent } from './common/gather-decide.js';
import { folderChooser } from './gather-new.js';
import { state } from './state.js';

/**
 * What the import's `answer` did, `{ summary, lines }`, each photo by its name in `names` (id to name, as loaded when
 * Import was pressed) or as the server names it ("candidate 12").
 */
function resultsOf(answer, names) {
    const nameOf = id => names.get(id) || `candidate ${id}`;
    const nameInReply = what => {
        const id = /^candidate (\d+)$/.exec(what);
        return id ? nameOf(Number(id[1])) : what;
    };
    const left = (answer.not_imported || []).length;
    return {
        summary: `Imported ${answer.changed}.`
            + (left ? ` ${left} left approved: Import again carries on where it stopped.` : '')
            + (answer.indexing ? ' The folder is being indexed.' : ''),
        lines: [
            ...Object.keys(answer.imported || {}).map(id => `${nameOf(Number(id))}: imported`),
            ...(answer.skipped || []).map(([what, why]) => `${nameInReply(what)}: skipped: ${why}`),
            ...(answer.errors || []).map(([what, why]) => `${nameInReply(what)}: not imported: ${why}`),
        ],
    };
}

/** What the last import of the gathering shown said, if it said anything. */
function drawResults() {
    const g = state.gather;
    const results = g.results.get(g.gathering.id);
    replaceContent(g.parts.results, ...(results ? [buildElement('p', { className: 'gather-summary', text: results.summary }),
        buildElement('ul', {}, results.lines.map(text => buildElement('li', { text })))] : []));
}

/** Import; `cluster` `{ key, body }` files a suggested folder's alone (Create folder, Import into it). */
function importApproved(hooks, cluster = null) {
    const g = state.gather;
    const gathering = g.gathering;
    if (g.importing.has(gathering.id)) {
        hooks.said('An import is under way: wait for it to finish.', { problem: true });
        return;
    }
    if (!cluster && !gathering.folder_name && !g.folder) {   // folder_name: an event's, its folder made or planned
        hooks.said('Pick the folder this backfill is imported into, from the suggested folders below.', { problem: true });
        return;
    }
    const act = hooks.act();
    const names = new Map(g.candidates.map(each => [each.id, each.original_name]));
    const shown = () => g.parts && g.id === gathering.id;
    g.importing.add(gathering.id);
    drawImport(hooks);
    hooks.said('Importing...', { act });
    const body = cluster ? { id: gathering.id, ...cluster.body }
        : gathering.folder_name ? { id: gathering.id } : { id: gathering.id, folder: g.folder };
    let gone = false;
    const keep = reply => {
        if (reply && reply.folder_gone && !cluster) {
            g.folderGone.add(gathering.id);
            gone = true;
        }
        if (reply && reply.new_folder && cluster) g.made.set(cluster.key, reply.new_folder);
    };
    decisionsSent(g)
        .then(() => api.fetch('/api/gather/import', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }))
        .then(res => (res.ok ? api.answered(res, 'The server did not answer.').then(answer => (keep(answer), answer))
            : res.clone().json().then(keep, () => null).then(() => api.answered(res, 'The server did not answer.'))))
        .then(answer => {
            g.results.set(gathering.id, resultsOf(answer, names));
            if (shown()) hooks.said('', { act });
        }, err => {
            const said = failureSaid(err, 'The server did not answer: some may have been imported. The queue is read again.');
            g.results.set(gathering.id, { summary: said, lines: [], gone });
            if (shown()) hooks.said(said, { problem: true });
        })
        .finally(() => {
            g.importing.delete(gathering.id);
            if (!shown()) return;
            drawImport(hooks);
            hooks.reread();
            if (cluster) readSuggestions(hooks);
        });
}

/** Import into `folder`: the suggestion's cluster alone, its approved, filed there (a folder offered, or one made). */
function importInto(suggestion, folder, hooks) {
    const key = `${state.gather.gathering.id}:${suggestion.candidates[0]}`;
    const into = buildElement('button', { className: 'btn btn-secondary gather-into-folder', text: `Import into ${baseName(folder)}`, attrs: { type: 'button' } });
    into.addEventListener('click', () => importApproved(hooks, { key, body: { folder, candidates: suggestion.candidates } }));
    return into;
}

/** Create folder of a suggested new folder, or Import into the folder made for it: drawn once a suggestion, kept. */
function createFolder(suggestion, hooks) {
    const g = state.gather;
    const gathering = g.gathering.id;
    const key = `${gathering}:${suggestion.candidates[0]}`;
    if (!g.newFolders.has(key)) {
        const name = buildElement('input', { attrs: { type: 'text', value: suggestion.new_name || '', 'aria-label': 'The new folder\'s name' } });
        const chooser = folderChooser({ listId: `gather-new-parent-${suggestion.candidates[0]}`, value: suggestion.parent || '',
            label: 'Where the new folder is made', shown: () => g.id === gathering, said: text => hooks.said(text, { problem: true }) });
        g.newFolders.set(key, { name, chooser });
    }
    const { name, chooser } = g.newFolders.get(key);
    const made = g.made.get(key);
    const candidates = suggestion.candidates;
    if (made) return importInto(suggestion, made, hooks);
    const create = buildElement('button', { className: 'btn btn-secondary gather-create-folder', text: 'Create folder', attrs: { type: 'button' } });
    create.addEventListener('click', () => {
        const folder = chooser.input.value.trim();
        const named = name.value.trim();
        if (!named || !folder) {
            hooks.said(!named ? 'Name the new folder.' : 'Choose where the new folder is made.', { problem: true });
            return;
        }
        importApproved(hooks, { key, body: { folder, new_folder: named, candidates } });
    });
    return buildElement('span', { className: 'gather-new-folder' }, [name, buildElement('span', { text: ' in ' }), chooser.row, create]);
}

/** Choose the folder: the gathering shown pointed at the folder typed or picked; one choice sent at a time. */
function pointAt(hooks, folder) {
    const g = state.gather;
    const gathering = g.gathering.id;
    if (!folder) {
        hooks.said('Choose the folder where the event folder is now.', { problem: true });
        return;
    }
    if (g.pointing) {
        hooks.said('The folder chosen is being sent: wait for it.', { problem: true });
        return;
    }
    const act = hooks.act();
    g.pointing = true;
    hooks.said('Choosing the folder...', { act });
    api.fetch('/api/gather/folder', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id: gathering, folder }) })
        .then(res => api.answered(res, 'The server did not answer.'))
        .then(answer => {
            g.folderGone.delete(gathering);
            if ((g.results.get(gathering) || {}).gone) g.results.delete(gathering);   // its sentence said the folder was gone
            if (g.id !== gathering) return;
            g.chooser = null;
            hooks.said(`The gathering's folder is ${answer.gathering.folder_name || answer.gathering.folder} now: import again.`, { act });
            hooks.reread();
        }, err => {
            if (g.id === gathering) hooks.said(failureSaid(err, 'The server did not answer: the folder may not be chosen.'), { problem: true });
        })
        .finally(() => { g.pointing = false; });
}

/** Choose the folder, shown while the gathering's import found its event folder gone: drawn once while it is shown. */
function chooseFolder(hooks) {
    const g = state.gather;
    const gathering = g.gathering.id;
    if (!g.folderGone.has(gathering)) return null;
    if (!g.chooser || g.chooser.gathering !== gathering) {
        const chooser = folderChooser({ listId: 'gather-choose-folders', value: '', label: 'The event folder where it is now',
            shown: () => g.id === gathering, said: text => hooks.said(text, { problem: true }) });
        const choose = buildElement('button', { className: 'btn btn-secondary gather-choose', text: 'Choose the folder', attrs: { type: 'button' } });
        choose.addEventListener('click', () => pointAt(hooks, chooser.input.value.trim()));
        g.chooser = { gathering, row: buildElement('div', { className: 'gather-choose-folder' }, [
            buildElement('p', { text: 'The event folder is not where it was. Choose the folder where it is now, then import again.' }),
            chooser.row, choose]) };
    }
    return g.chooser.row;
}

function suggestionRow(suggestion, hooks) {
    const g = state.gather;
    const select = buildElement('button', { className: 'btn btn-secondary', text: `Select these ${suggestion.candidates.length}`, attrs: { type: 'button' } });
    select.addEventListener('click', () => hooks.select(suggestion.candidates));
    const pick = !g.gathering.folder_name && suggestion.folder
        ? buildElement('button', { className: 'btn btn-secondary', text: g.folder === suggestion.folder ? 'Importing into this folder' : 'Import into this folder',
            attrs: { type: 'button', 'aria-pressed': g.folder === suggestion.folder ? 'true' : 'false' } })
        : null;
    if (pick) {
        pick.addEventListener('click', () => {
            g.folder = suggestion.folder;
            drawImport(hooks);
        });
    }
    const make = !suggestion.folder ? createFolder(suggestion, hooks)
        : g.gathering.folder_name ? importInto(suggestion, suggestion.folder, hooks) : null;
    return buildElement('li', { className: 'gather-suggestion' }, [buildElement('span', { text: suggestion.sentence }), select, pick, make]);
}

/** Draw the import's button, where it imports into, and the suggested folders. `hooks`: `said`, `reread`, `select`. */
export function drawImport(hooks) {
    const g = state.gather;
    if (!g.parts || !g.gathering) return;
    drawResults();
    if (!g.gathering.open) {   // finished: nothing more is imported or decided in it (gather-sources.js says so)
        replaceContent(g.parts.importing);
        return;
    }
    const approved = (g.gathering.counts || {}).approved || 0;
    const importing = g.importing.has(g.gathering.id);
    const button = buildElement('button', { className: 'btn btn-primary gather-import',
        text: importing ? 'Importing...' : `Import ${approved} approved`, attrs: { type: 'button', disabled: importing || !approved } });
    button.addEventListener('click', () => importApproved(hooks));
    const into = g.gathering.planned ? `Into ${g.gathering.folder_name}, a new folder this import makes.`
        : g.gathering.folder_name ? `Into ${g.gathering.folder_name}.`
        : g.folder ? `Into ${g.folder}.` : 'A backfill: pick its folder from the suggested folders.';
    const suggestions = g.suggestions || [];
    replaceContent(g.parts.importing, button, buildElement('span', { className: 'gather-muted gather-into', text: ` ${into}` }),
        chooseFolder(hooks), g.suggestionsProblem ? buildElement('p', { className: 'gather-problem', text: g.suggestionsProblem }) : null,
        suggestions.length ? buildElement('h3', { text: 'Out of the window: suggested folders' }) : null,
        suggestions.length ? buildElement('ul', { className: 'gather-suggestions' }, suggestions.map(each => suggestionRow(each, hooks))) : null);
}

/** Read the suggested folders of the gathering shown, then draw them; a reply after another gathering opened is dropped. */
export function readSuggestions(hooks) {
    const g = state.gather;
    const gathering = g.id;
    return api.fetch(`/api/gather/suggestions?id=${gathering}`).then(res => api.answered(res, 'The server did not answer.'))
        .then(answer => {
            if (gathering !== g.id) return;
            g.suggestions = answer.suggestions || [];
            g.suggestionsProblem = '';
            drawImport(hooks);
        }, err => {
            if (gathering !== g.id) return;
            g.suggestions = [];
            g.suggestionsProblem = `The suggested folders could not be read: ${failureSaid(err, 'the server did not answer.')}`;
            drawImport(hooks);
        });
}
