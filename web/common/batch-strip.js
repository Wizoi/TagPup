/**
 * The one strip for the batches of photo files, on both pages (docs/ARCHITECTURE.md, "One batch model"). A batch is more than 25 photos
 * written as one journaled change, one at a time in a process; the server lists those running or waiting, in any process
 * (GET /api/activity/batches), and stops one of its own at its next chunk (POST /api/activity/batches/cancel).
 *
 * The strip asks once when the page opens, so a reload shows the batch that is still going, and every POLL_MS while the page has a write
 * in flight (api.js raises `tagpup:writes`) or the server lists a batch; it stops when neither. It draws what the server says: the
 * operation, the photos handled of the total, the time left from when it started and what it has done, Cancel for a batch of this
 * server, a waiting one with how many are ahead. A page's own request still awaits its reply and hands the result sentence to `showEnded`;
 * a batch that leaves the list with no such sentence (another tab's, a reload's) ends in one the strip makes from the last row it saw.
 * When the server cannot be asked the strip says it cannot tell: it never claims a write finished because the list was not read.
 *
 * The same reply counts this PC's resource warnings (`resource_warnings`, tagpup.services.resource_health): while there are any, the
 * strip carries one line, "TagPup needs you: N resource warnings", and Status, where Needs you says each. So a warning reaches a
 * library page left open, the strip also asks once every RESOURCES_MS while the page is in view (poll.js), when no write keeps it asking;
 * not at the remote door (me.js names who is signed in there), which refuses the list: the batches and the warnings are this PC's alone.
 */
import { api, libraryIn } from './api.js';
import { cancelByTicket } from './batch-cancel.js';
import { buildElement, replaceContent } from './dom.js';
import { whoIsSignedIn } from './me.js';
import { poller } from './poll.js';
import { goByTheRail } from './rail.js';

export const POLL_MS = 1500;
/** How often the strip asks for the resource warnings when nothing else has it asking. */
export const RESOURCES_MS = 60000;
/** Errors listed with their file's name; the rest are counted. The server names 50 as well. */
export const MOST_ERRORS_SHOWN = 50;
/** The operation name of a clip's conversion (tagpup.store.file_journal.CONVERT). */
const CONVERT = 'convert';
export const CANNOT_TELL = 'TagPup cannot tell how far the write has got: the server did not answer. It may still be going on; '
    + "the page's own request says when it is done.";

/** `1 photo`, `3,412 photos`. */
export function photosOf(count) {
    return `${count.toLocaleString()} ${count === 1 ? 'photo' : 'photos'}`;
}

/** How long `seconds` is, roughly: `about 3 minutes`, `less than a minute`, `about 1 hour 5 minutes`. */
export function howLong(seconds) {
    const minutes = Math.round(seconds / 60);
    if (minutes < 1) return 'less than a minute';
    if (minutes < 60) return `about ${minutes} ${minutes === 1 ? 'minute' : 'minutes'}`;
    const hours = Math.floor(minutes / 60);
    const rest = minutes % 60;
    const hourText = `${hours} ${hours === 1 ? 'hour' : 'hours'}`;
    return rest ? `about ${hourText} ${rest} ${rest === 1 ? 'minute' : 'minutes'}` : `about ${hourText}`;
}

/** The sentence an edit ends in: `what` was done, what was left out, and the errors, counted. */
export function endedSentence(what, result) {
    const parts = [what];
    const note = (key, words) => { if (result[key]) parts.push(`${result[key].toLocaleString()} ${words}`); };
    const skipped = (key, why) => note(key, `${why} ${result[key] === 1 ? 'was' : 'were'} skipped`);
    skipped('skipped_missing', 'missing on disk');
    note('unchanged', `already ${result.unchanged === 1 ? 'was' : 'were'} as asked`);
    const errors = result.error_count || 0;
    parts.push(`${errors.toLocaleString()} ${errors === 1 ? 'error' : 'errors'}`);
    return `${parts.join('; ')}.`;
}

/**
 * What a batch that left the list ended in. The last row seen is as old as the last poll (the last chunks were written after it),
 * so the journal is asked for the change's final counts (`final`, its files by state, from /api/history); only when it cannot be
 * read are the counts said as seen then.
 */
function batchLeftSentence(row, final) {
    // A conversion is a batch of one file and writes no photo count: its page says its own end; one the page did not see says no count.
    if (row.operation === CONVERT) {
        return row.state !== 'stopping' ? `${row.operation} has ended. History has the change.`
            : row.started ? `${row.operation} was stopped as asked.` : `${row.operation} was cancelled before it began: nothing was written.`;
    }
    const handled = final ? (final.done || 0) + (final.conflict || 0) : null;
    const seenAt = handled === null
        ? `${(row.done + row.conflict).toLocaleString()} of ${photosOf(row.photos)} handled when last seen`
        : `${handled.toLocaleString()} of ${photosOf(row.photos)} handled`;
    if (row.state !== 'stopping') return `${row.operation} has ended (${seenAt}).`;
    return row.started === null || row.started === undefined
        ? `${row.operation} was cancelled before it began: nothing was written.`
        : `${row.operation} was stopped as asked (${seenAt}).`;
}

/** The files-by-state of the change `row` was, from the journal's history; null when it cannot be read or is not there. */
async function finalCounts(row) {
    if (!row.id) return null;
    try {
        const found = ((await api.json('/api/history?limit=100')).changes || []).find(change => change.id === row.id);
        return found && found.files ? found.files : null;
    } catch {
        return null;
    }
}

const batchKey = row => (row.ticket === null || row.ticket === undefined ? `c${row.id}` : `t${row.ticket}`);
const sameBatchLibrary = (a, b) => String(a).toLowerCase() === String(b).toLowerCase();

/**
 * The strip's one state. `seen` is the rows listed at the last poll by batchKey; `ended` the one sentence a write ends in
 * ({ text, problem, errors, errorCount, byPage }); `note` what a Cancel answered; `unknown` that the list could not be read;
 * `writes` how many write requests of the page are out; `mine` the library the rows are of; `warnings` the resource warnings
 * the last answer counted (null: the records could not be read; undefined: not told, as on a page away from this PC).
 */
const batchStrip = {
    section: null, live: null, options: {}, seen: new Map(), rows: [], ended: null, note: '', unknown: false, timer: null, writes: 0, mine: '',
    warnings: undefined,
};

/** "TagPup needs you: 2 resource warnings", or that the records could not be read; null when there is nothing to say. */
export function warningsLine(count) {
    if (count === undefined || count === 0) return null;
    const text = count === null ? 'TagPup needs you: its resource records could not be read'
        : `TagPup needs you: ${count.toLocaleString()} resource ${count === 1 ? 'warning' : 'warnings'}`;
    const button = buildElement('button', { className: 'btn btn-secondary btn-sm', text: 'Status', attrs: { type: 'button' } });
    button.addEventListener('click', () => goByTheRail('status'));
    return buildElement('div', { className: 'batch-strip-row batch-strip-problem batch-strip-warnings' }, [
        buildElement('span', { className: 'batch-strip-sentence', text }), button,
    ]);
}

const stripLibrary = () => (batchStrip.options.library ? batchStrip.options.library() : libraryIn(location.pathname));

function sayEnded(words) {
    batchStrip.live.textContent = '';
    batchStrip.live.textContent = words;
}

function batchTimeLeft(row) {
    const handled = row.done + row.conflict;
    if (!row.started || !handled || handled >= row.photos) return '';
    return `, ${howLong((Date.now() / 1000 - row.started) / handled * (row.photos - handled))} left`;
}

function batchRow(row) {
    const queued = row.state === 'queued';
    const handled = row.done + row.conflict;
    const lead = queued ? `Waiting, ${row.position} ahead: ` : row.state === 'stopping' ? 'Stopping after this chunk: ' : '';
    const title = `${lead}writing ${photosOf(row.photos)} (${row.operation})${row.here ? '' : ', run by another program'}`;
    const parts = [buildElement('strong', { text: title })];
    if (!queued) {
        parts.push(buildElement('progress', { attrs: { max: row.photos, value: handled, 'aria-label': row.operation } }));
        parts.push(buildElement('span', { text: `${handled.toLocaleString()} of ${row.photos.toLocaleString()}${batchTimeLeft(row)}` }));
    }
    if (row.ticket !== null && row.ticket !== undefined && row.state !== 'stopping') {
        const button = buildElement('button', { className: 'btn btn-secondary btn-sm', text: 'Cancel', attrs: { type: 'button' } });
        button.addEventListener('click', () => cancelBatch(row, button));
        parts.push(button);
    }
    return buildElement('div', { className: 'batch-strip-row' }, parts);
}

function endedBlock(ended) {
    const button = (text, onClick) => {
        const each = buildElement('button', { className: 'btn btn-secondary btn-sm', text, attrs: { type: 'button' } });
        each.addEventListener('click', onClick);
        return each;
    };
    const listed = (ended.errors || []).slice(0, MOST_ERRORS_SHOWN);
    const total = ended.errorCount || listed.length;
    const more = total - listed.length;
    const errors = listed.length ? buildElement('details', {}, [
        buildElement('summary', { text: `${total.toLocaleString()} errors${more > 0 ? `: the first ${listed.length} are listed` : ''}` }),
        buildElement('ul', { className: 'batch-strip-errors' }, [
            ...listed.map(each => buildElement('li', {}, [buildElement('strong', { text: String(each.name || `photo ${each.id}`) }), ` — ${each.why}`])),
            more > 0 ? buildElement('li', { text: `${more.toLocaleString()} more, not listed` }) : null,
        ]),
    ]) : null;
    return buildElement('div', { className: ended.problem ? 'batch-strip-problem' : '' }, [
        buildElement('div', { className: 'batch-strip-row' }, [
            buildElement('span', { className: 'batch-strip-sentence', text: ended.text }),
            button('History', () => goByTheRail('history')),
            button('Dismiss', dismissEnded),
        ]),
        errors,
    ]);
}

function drawBatches() {
    const state = batchStrip;
    replaceContent(state.section, ...state.rows.map(batchRow),
        state.note ? buildElement('div', { text: state.note }) : null,
        state.unknown && (state.writes || state.seen.size) ? buildElement('div', { className: 'batch-strip-problem', text: CANNOT_TELL }) : null,
        state.ended ? endedBlock(state.ended) : null,
        warningsLine(state.warnings));
    state.section.hidden = !state.section.childNodes.length;
}

function pollAgain() {
    const state = batchStrip;
    clearTimeout(state.timer);
    state.timer = state.writes || state.seen.size ? setTimeout(pollBatches, POLL_MS) : null;
}

/** Ask the server which batches run or wait, and draw this page's library's. */
async function pollBatches() {
    const state = batchStrip;
    clearTimeout(state.timer);
    state.timer = null;
    const asked = stripLibrary();
    if (!asked) return;        // the picker page has no library, so nothing to write
    if (!sameBatchLibrary(asked, state.mine)) Object.assign(state, { mine: asked, seen: new Map(), rows: [], ended: null, note: '' });
    let listed;
    try {
        const answer = await api.site.json('/api/activity/batches');
        listed = answer.batches;      // a 403 or 404 answers {error}: no list
        if (!Array.isArray(listed)) throw new Error('no list');
        state.warnings = answer.resource_warnings;
    } catch {
        state.unknown = true;      // nothing is claimed: the batches seen stay as they were
        drawBatches();
        pollAgain();
        return;
    }
    state.unknown = false;
    if (!sameBatchLibrary(asked, stripLibrary())) return pollBatches();       // the library changed while asking: those rows are another's
    state.rows = listed.filter(row => sameBatchLibrary(row.library, state.mine));
    const now = new Map(state.rows.map(row => [batchKey(row), row]));
    const left = [...state.seen].filter(([key]) => !now.has(key)).map(([, row]) => row);
    state.seen = now;      // before the journal is asked, so a poll in between does not find the same batch gone again
    for (const row of left) {
        if (state.ended && state.ended.byPage) continue;
        state.ended = { text: batchLeftSentence(row, await finalCounts(row)), problem: false };
        sayEnded(state.ended.text);
    }
    if (!sameBatchLibrary(asked, stripLibrary())) return pollBatches();
    if (!state.rows.length) state.note = '';
    drawBatches();
    pollAgain();
}

async function cancelBatch(row, button) {
    button.disabled = true;
    batchStrip.note = await cancelByTicket(row.library, row.ticket);
    return pollBatches();
}

function dismissEnded() {
    const inside = batchStrip.section.contains(document.activeElement);
    batchStrip.ended = null;
    drawBatches();
    if (inside && batchStrip.options.restoreFocus) batchStrip.options.restoreFocus();
}

/** The page's own request has its reply: `text` is its sentence, `problem` when it is not a success; `errors` the first of them. */
export function showEnded({ text, problem = false, errors = [], errorCount = 0 }) {
    batchStrip.ended = { text, problem, errors, errorCount, byPage: true };
    drawBatches();
    sayEnded(text);
}

/** Start the strip: `library()` names the page's library (the URL's by default), `restoreFocus()` is where Dismiss leaves the focus. */
export function wireBatchStrip(options = {}) {
    const state = batchStrip;
    state.options = options;
    state.mine = stripLibrary();
    state.section = buildElement('section', { className: 'batch-strip', attrs: { 'aria-label': 'Writes to photo files', hidden: true } });
    state.live = buildElement('div', { className: 'batch-strip-live', attrs: { role: 'status', 'aria-live': 'polite' } });
    document.body.append(state.section, state.live);
    document.addEventListener('tagpup:writes', (event) => {
        const was = state.writes;
        state.writes = event.detail.writes;
        if (state.writes && !was) state.unknown = false;
        if (state.writes && !was && !state.timer) state.timer = setTimeout(pollBatches, POLL_MS);
        if (!state.writes && was && state.seen.size) pollBatches();       // it may have ended: ask now rather than in a moment
    });
    // The first ask, then one a minute while the page is in view; a write's own polls count the warnings meanwhile. At the remote
    // door the minute's ask is never answered (403), so it is not made: the first ask and a write's polls are, as before it.
    poller('batch-strip', () => (state.timer || whoIsSignedIn() ? null : pollBatches()), RESOURCES_MS).start();
}
