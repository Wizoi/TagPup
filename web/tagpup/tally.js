// TagPup's page: what the selected photos of a library view carry -- their tags and people, each with how many of the photos hold it --
// counted by the server (POST /api/library/selection/tally), because the page holds only the cards near the window and a count of a
// part would read as the whole (docs/ARCHITECTURE.md, phase 9d-2; 9d-1 for the route). Asked 250 ms after the selection stops changing,
// and a request the selection has left behind is aborted and its answer dropped. While it is out the lists say "counting...".
// Names are text, never markup. A folder view's panel is selection.js's own and is not touched.
import { icon } from './common/icons.js';
import { api } from './common/api.js';
import { buildElement, replaceContent } from './common/dom.js';
import { personLabelOf, personTitleOf, sortedTags } from './common/vocabulary.js';
import { state } from './state.js';
import { selectionPeopleList, selectionTagsList } from './elements.js';
import { selectionCount, tallyRequest } from './selected.js';
import { editByPill } from './bulk-edit.js';
import { lockBulkControls } from './bulk-run.js';
import { drawDateTaken, drawJumpNote, drawJumps } from './selection-panel.js';
import { paintVerbs } from './verbs.js';
import { upper } from './hooks.js';
import { dateTakenSaid, parseExifDateToLocalDate } from './format.js';

/** How long the selection must stand still before it is counted. */
export const TALLY_DELAY_MS = 250;

const QUIET = 'color: var(--text-secondary); font-size: 12px; padding: 4px 0;';

function note(text) {
    return buildElement('span', { style: QUIET, text });
}

function chip({ label, title, count, total, kind, name, person = null }) {
    const element = buildElement('span', { className: 'selection-summary-chip', text: `${label} (${count.toLocaleString()})`, title });
    if (count < total) {
        const apply = buildElement('span', { className: 'selection-summary-chip-apply', title: `Apply "${label}" to all selected photos` }, [icon('apply')]);
        apply.addEventListener('click', (event) => {
            event.stopPropagation();
            if (apply.getAttribute('aria-disabled') === 'true') return;
            editByPill({ kind, name, person, remove: false });
        });
        element.appendChild(apply);
    }
    const remove = buildElement('span', { className: 'selection-summary-chip-remove', text: ' ×', title: `Remove "${label}" from all selected photos` });
    remove.addEventListener('click', (event) => {
        event.stopPropagation();
        if (remove.getAttribute('aria-disabled') === 'true') return;
        editByPill({ kind, name, person, remove: true });
    });
    element.appendChild(remove);
    return element;
}

function listOf(entries, more, total, kind, key) {
    if (!entries.length && !more) return [note('None')];
    // A person is told by the id of their node and shown by their label (`Sam · Thackeray` where a name is shared); a click on
    // their chip names the person by that id, not by a name another person may have.
    const people = kind === 'person';
    const shown = sortedTags(entries, each => (people ? personLabelOf(each, key) : each[key])).map(each => chip({
        label: people ? personLabelOf(each, key) : each[key], title: people ? personTitleOf(each, key) : each[key],
        count: each.count, total, kind, name: each[key], person: people ? each.person || null : null,
    }));
    if (more) shown.push(note(`${more.toLocaleString()} more, not listed`));
    return shown;
}

/** Draw what the panel holds: counting, the tally, or why there is none. */
export function drawTally() {
    const tally = state.tally;
    if (!selectionPeopleList || !selectionTagsList) return;
    if (tally.status === 'counting' || tally.status === 'idle') {
        replaceContent(selectionPeopleList, note('counting…'));
        replaceContent(selectionTagsList, note('counting…'));
        drawJumpNote('counting…');
        drawDateTaken({ label: 'Date Taken', value: 'counting…' });
    } else if (tally.status === 'error') {
        replaceContent(selectionPeopleList, note(tally.message));
        replaceContent(selectionTagsList, note(tally.message));
        drawJumpNote(tally.message);
        drawDateTaken({ label: 'Date Taken', value: tally.message });
    } else if (tally.data) {
        const data = tally.data;
        replaceContent(selectionPeopleList, ...listOf(data.people, data.more_people, data.total, 'person', 'name'));
        replaceContent(selectionTagsList, ...listOf(data.tags, data.more_tags, data.total, 'tag', 'tag'));
        drawJumps(data);
        // The range of the whole selection, the server's (a view holds only the cards near the window).
        const taken = data.taken;
        drawDateTaken(taken ? dateTakenSaid(parseExifDateToLocalDate(taken.min), parseExifDateToLocalDate(taken.max), taken.undated || 0)
            : { label: 'Date Taken', value: '--' });
    }
    paintVerbs();          // Smart Rename's one folder and Time shift's photos are the tally's counts (verbs.js)
    if (state.library) upper.populateCameraModelsDropdown();     // a view's cameras are the tally's (rename.js)
    lockBulkControls();
}

function dropPending() {
    const tally = state.tally;
    window.clearTimeout(tally.timer);
    tally.timer = 0;
    if (tally.controller) tally.controller.abort();
    tally.controller = null;
    tally.asked += 1;
}

/**
 * A write to a photo finished (the details panel's save, a pill's edit, the queue's done path): what a selected photo carries may have
 * changed without the selection changing, so a view's selection is counted again (250 ms later, once for a run of writes).
 */
export function selectionWritten() {
    const lib = state.library;
    if (!lib || selectionCount() === 0) return;
    state.tally.key = '';
    selectionTallied();
}

/** Nothing is selected, or the view closed: nothing is counted, and what was out is let go. */
export function clearTally() {
    dropPending();
    const tally = state.tally;
    tally.data = null;
    tally.key = '';
    tally.status = 'idle';
}

/**
 * The selection of the open library view may have changed: count it again, 250 ms after the last change. The same selection (the page's
 * `version` of it) that was counted is not counted again, unless `selectionWritten` ran.
 */
export function selectionTallied() {
    const tally = state.tally;
    const lib = state.library;
    const key = lib ? `${lib.token}:${lib.sel.version}` : '';
    if (!lib || !key) {
        clearTally();
        return;
    }
    if (tally.key === key && (tally.status === 'ready' || tally.status === 'counting')) {
        drawTally();
        return;
    }
    dropPending();
    tally.key = key;
    const asked = tally.asked;
    const request = tallyRequest();
    if (!request.ok) {
        tally.status = 'error';
        tally.message = 'Not counted: see the note above.';
        drawTally();
        return;
    }
    tally.status = 'counting';
    drawTally();
    tally.timer = window.setTimeout(() => {
        tally.timer = 0;
        const controller = new AbortController();
        tally.controller = controller;
        api.fetch('/api/library/selection/tally', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ selection: request.body }), signal: controller.signal,
        })
            .then(res => res.json().catch(() => ({})).then(body => {
                if (!res.ok) throw new Error((body && body.error) || `TagPup answered ${res.status}`);
                return body;
            }))
            .then(body => {
                // Dropped when the selection moved on, or the view did.
                if (asked !== tally.asked || lib !== state.library) return;
                tally.controller = null;
                tally.data = {
                    total: Number.isFinite(body.total) ? body.total : 0,
                    tags: Array.isArray(body.tags) ? body.tags : [], more_tags: body.more_tags || 0,
                    people: Array.isArray(body.people) ? body.people : [], more_people: body.more_people || 0,
                    // The selection's facts, the server's: Smart Rename's refusal of a selection in more than one folder.
                    one_folder: typeof body.one_folder === 'string' ? body.one_folder : null,
                    // Its Date Taken range ({min, max, undated}) and its photos' cameras ([{name, count}], never a clip's).
                    taken: body.taken && typeof body.taken === 'object' ? body.taken : null,
                    cameras: Array.isArray(body.cameras) ? body.cameras : [],
                };
                tally.status = 'ready';
                drawTally();
            })
            .catch(err => {
                if (err.name === 'AbortError' || asked !== tally.asked || lib !== state.library) return;
                tally.controller = null;
                tally.status = 'error';
                tally.message = `Could not count what these photos carry (${err.message}).`;
                tally.key = '';
                drawTally();
            });
    }, TALLY_DELAY_MS);
}
