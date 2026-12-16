/**
 * Import and the suggested folders of the Gather view (gather.js; docs/plans/event-gathering.md, F6), over POST
 * /api/gather/import and GET /api/gather/suggestions (docs/SPEC_TAGPUP_GUI.md).
 *
 * Import copies the approved candidates into the event folder (tagpup.services.gather_import) and says what happened to
 * each, by its name: imported, skipped with why, not imported with the server's sentence. An import cut off half way
 * (a share that stopped answering, an index that began on the folder) leaves the rest approved, and says so: Import
 * again carries on where it stopped. A refusal of the whole (no folder, the folder gone, being indexed, the share away)
 * is the server's sentence. One import at a time: a press while one is sent is told to wait. The queue is read again
 * after, whatever the answer.
 *
 * The out-of-window shots are offered as suggested folders, each the server's sentence: Select these selects its
 * candidates in the queue (to approve, reject or look at); a backfill (a gathering of no folder) picks the folder it
 * imports into from them.
 */
import { api, failureSaid } from './common/api.js';
import { buildElement, replaceContent } from './common/dom.js';
import { state } from './state.js';

const candidateName = id => (state.gather.candidates.find(each => each.id === id) || { original_name: `candidate ${id}` }).original_name;

/** The candidate a server's `[what, why]` names ("candidate 12"), by its name. */
function nameInReply(what) {
    const id = /^candidate (\d+)$/.exec(what);
    return id ? candidateName(Number(id[1])) : what;
}

function drawResults(answer) {
    const g = state.gather;
    const lines = [
        ...Object.keys(answer.imported || {}).map(id => [candidateName(Number(id)), 'imported']),
        ...(answer.skipped || []).map(([what, why]) => [nameInReply(what), `skipped: ${why}`]),
        ...(answer.errors || []).map(([what, why]) => [nameInReply(what), `not imported: ${why}`]),
    ];
    const left = (answer.not_imported || []).length;
    const summary = `Imported ${answer.changed}.`
        + (left ? ` ${left} left approved: Import again carries on where it stopped.` : '')
        + (answer.indexing ? ' The folder is being indexed.' : '');
    replaceContent(g.parts.results, buildElement('p', { className: 'gather-summary', text: summary }),
        buildElement('ul', {}, lines.map(([name, what]) => buildElement('li', { text: `${name}: ${what}` }))));
}

function importApproved(hooks) {
    const g = state.gather;
    if (g.importing) {
        hooks.said('An import is under way: wait for it to finish.', { problem: true });
        return;
    }
    const gathering = g.gathering;
    if (!gathering.folder && !g.folder) {
        hooks.said('Pick the folder this backfill is imported into, from the suggested folders below.', { problem: true });
        return;
    }
    const act = hooks.act();
    g.importing = true;
    drawImport(hooks);
    hooks.said('Importing...', { act });
    const body = gathering.folder ? { id: gathering.id } : { id: gathering.id, folder: g.folder };
    api.fetch('/api/gather/import', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
        .then(res => api.answered(res, 'The server did not answer.'))
        .then(answer => {
            hooks.said('', { act });
            if (g.parts && g.id === gathering.id) drawResults(answer);
        }, err => hooks.said(failureSaid(err, 'The server did not answer: some may have been imported. The queue is read again.'), { problem: true }))
        .finally(() => {
            g.importing = false;
            hooks.reread();
        });
}

function suggestionRow(suggestion, hooks) {
    const g = state.gather;
    const select = buildElement('button', { className: 'btn btn-secondary', text: `Select these ${suggestion.candidates.length}`, attrs: { type: 'button' } });
    select.addEventListener('click', () => hooks.select(suggestion.candidates));
    const pick = !g.gathering.folder && suggestion.folder
        ? buildElement('button', { className: 'btn btn-secondary', text: g.folder === suggestion.folder ? 'Importing into this folder' : 'Import into this folder',
            attrs: { type: 'button', 'aria-pressed': g.folder === suggestion.folder ? 'true' : 'false' } })
        : null;
    if (pick) {
        pick.addEventListener('click', () => {
            g.folder = suggestion.folder;
            drawImport(hooks);
        });
    }
    return buildElement('li', { className: 'gather-suggestion' }, [buildElement('span', { text: suggestion.sentence }), select, pick]);
}

/** Draw the import's button, where it imports into, and the suggested folders. `hooks`: `said`, `reread`, `select`. */
export function drawImport(hooks) {
    const g = state.gather;
    if (!g.parts || !g.gathering) return;
    if (g.gathering.finished_at) {   // finished: nothing more is imported or decided in it (gather-sources.js says so)
        replaceContent(g.parts.importing);
        return;
    }
    const approved = (g.gathering.counts || {}).approved || 0;
    const button = buildElement('button', { className: 'btn btn-primary gather-import',
        text: g.importing ? 'Importing...' : `Import ${approved} approved`, attrs: { type: 'button', disabled: g.importing || !approved } });
    button.addEventListener('click', () => importApproved(hooks));
    const into = g.gathering.folder ? `Into ${g.gathering.folder_name || g.gathering.folder}.`
        : g.folder ? `Into ${g.folder}.` : 'A backfill: pick its folder from the suggested folders.';
    const suggestions = g.suggestions || [];
    replaceContent(g.parts.importing, button, buildElement('span', { className: 'gather-muted', text: ` ${into}` }),
        g.suggestionsProblem ? buildElement('p', { className: 'gather-problem', text: g.suggestionsProblem }) : null,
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
