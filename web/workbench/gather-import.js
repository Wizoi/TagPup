/**
 * Import and the suggested folders of the Gather view (gather.js; docs/plans/event-gathering.md, F6), over POST
 * /api/gather/import and GET /api/gather/suggestions (docs/SPEC_TAGPUP_GUI.md).
 *
 * Import copies the approved candidates into the event folder (tagpup.services.gather_import) and says what happened to
 * each, by its name: imported, skipped with why, not imported with the server's sentence. An import cut off half way
 * (a share that stopped answering, an index that began on the folder) leaves the rest approved, and says so: Import
 * again carries on where it stopped. A refusal of the whole (no folder, the folder gone, being indexed, the share away)
 * is the server's sentence. One import at a time in a gathering: a press while its import is sent is told to wait; an
 * import waits for the decisions pressed before it to be sent and answered. What an import said is kept with its
 * gathering, shown whenever it is open, and the queue is read again after, whatever the answer.
 *
 * The out-of-window shots are offered as suggested folders, each the server's sentence: Select these selects its
 * candidates in the queue (to approve, reject or look at); a backfill (a gathering of no folder) picks the folder it
 * imports into from them. With a month open (gather-months.js) only the folders of its days are offered.
 */
import { api, failureSaid } from './common/api.js';
import { buildElement, replaceContent } from './common/dom.js';
import { decisionsSent } from './gather-decide.js';
import { inMonth, openApproved } from './gather-months.js';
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

function importApproved(hooks) {
    const g = state.gather;
    const gathering = g.gathering;
    if (g.importing.has(gathering.id)) {
        hooks.said('An import is under way: wait for it to finish.', { problem: true });
        return;
    }
    if (!gathering.folder && !g.folder) {
        hooks.said('Pick the folder this backfill is imported into, from the suggested folders below.', { problem: true });
        return;
    }
    const act = hooks.act();
    const names = new Map(g.candidates.map(each => [each.id, each.original_name]));
    const shown = () => g.parts && g.id === gathering.id;
    g.importing.add(gathering.id);
    drawImport(hooks);
    hooks.said('Importing...', { act });
    const body = gathering.folder ? { id: gathering.id } : { id: gathering.id, folder: g.folder };
    decisionsSent()
        .then(() => api.fetch('/api/gather/import', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }))
        .then(res => api.answered(res, 'The server did not answer.'))
        .then(answer => {
            g.results.set(gathering.id, resultsOf(answer, names));
            if (shown()) hooks.said('', { act });
        }, err => {
            const said = failureSaid(err, 'The server did not answer: some may have been imported. The queue is read again.');
            g.results.set(gathering.id, { summary: said, lines: [] });
            if (shown()) hooks.said(said, { problem: true });
        })
        .finally(() => {
            g.importing.delete(gathering.id);
            if (!shown()) return;
            drawImport(hooks);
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
    drawResults();
    if (g.gathering.finished_at) {   // finished: nothing more is imported or decided in it (gather-sources.js says so)
        replaceContent(g.parts.importing);
        return;
    }
    const approved = (g.gathering.counts || {}).approved || 0;
    const importing = g.importing.has(g.gathering.id);
    const button = buildElement('button', { className: 'btn btn-primary gather-import',
        text: importing ? 'Importing...' : `Import ${approved} approved`, attrs: { type: 'button', disabled: importing || !approved } });
    button.addEventListener('click', () => importApproved(hooks));
    const into = g.gathering.folder ? `Into ${g.gathering.folder_name || g.gathering.folder}.`
        : g.folder ? `Into ${g.folder}.` : 'A backfill: pick its folder from the suggested folders.';
    const suggestions = (g.suggestions || []).filter(inMonth);
    const open = openApproved();
    const others = open ? approved - open.approved : 0;
    const spans = others > 0 ? ` ${others.toLocaleString()} of them ${others === 1 ? 'is' : 'are'} of other months than ${open.said}: Import takes every month's approved.` : '';
    replaceContent(g.parts.importing, button, buildElement('span', { className: 'gather-muted gather-into', text: ` ${into}${spans}` }),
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
