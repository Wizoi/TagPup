/**
 * History, a view of the workbench page (/<library>/workbench/#history; docs/plans/workbench-cut-3-the-rail.md, cut 3d):
 * the library's last changes, and Undo beside each that can be undone (docs/findings.md, #266). It was the
 * History dialog, written once in web/common for both pages; the page is the same on either door, as Settings is.
 *
 * Every bulk edit, file write, save and settings change is a change of the library's journal. This lists what
 * /api/history answers -- each change's operation, when, who made it (the display name of the person signed in at the
 * remote door, or "this PC"), and how many rows and photo files it touched; never its values, which can name people;
 * a contributor is answered their own changes alone -- newest first, twenty at a time: Show more asks for twenty more, until the server answers fewer
 * than asked (the journal's end, or the most the route lists; the CLI's `history --limit` reads the rest). One read at a
 * time is shown: a reply to a read asked before the last is dropped.
 *
 * Undo asks the server to rehearse first (/api/history/<id>/undo, apply false): nothing is written, and the row says what
 * would be put back and what is refused. The button becomes Confirm undo, and a second press makes it. A photo file
 * changed since the change is refused, named by photo id, and never overwritten. One undo at a time: a press while one is
 * asked is told to wait. The writes of one action sent in chunks are ONE line, "Tags on 50 photos (3 writes)"
 * (/api/history's `members`, tagpup.services.journal.lines); its Undo posts each of them, newest first, through the same
 * per-change route. What the page then says is what the server answered it put back, summed, and each refusal: stopped
 * part-way (a server gone), the list read again shows what is left, and Undo makes the rest.
 *
 * An undo that changed something is stamped for the pages of this library open elsewhere (web/common/changed-elsewhere.js), which
 * read again what they show when they are next shown. Leaving drops a rehearsal waiting for Confirm undo (no undo ran);
 * leaving while an undo is being made stays, saying so, and closing the tab then is the browser's own question.
 *
 * `#history?by=<login>` (Usage's "Their changes in History") lists that person's changes alone, the admin's: the line
 * above says whose, "Changes by <name> · Show everyone", and Show everyone drops it.
 *
 * The filter bar (docs/plans/usage-statistics-and-edit-audit.md, cut 3): who (the admin's: the people the server says made
 * a change), what (the kinds the journal holds), when (today, 7 days, 30 days, or from and to) and a folder (the changes
 * of photos under it, now or when they were made: a renamed folder's old changes too). Each filter lives in the hash
 * (`#history?by=tern&what=bulk%20tags&when=7&folder=...`), so Back and a link keep it: a change of one sets the hash and
 * the view is shown again by it; a reply to a read asked before the last is dropped. A contributor is listed their own
 * changes whatever the hash says (the server's rule), and offered no one's name.
 */
import { api } from './common/api.js';
import { buildElement, replaceContent } from './common/dom.js';
import { stampChanged } from './common/changed-elsewhere.js';
import { undoRefusal } from './common/undo-answer.js';
import { state } from './state.js';

/** Lines asked at the first read, and added by each Show more. */
const HISTORY_PAGE = 20;

/** The filters the hash names, each '' when not: by, what, when ('1', '7', '30' or 'range'), from, to, folder. */
const FILTERS = ['by', 'what', 'when', 'from', 'to', 'folder'];

/** The filters of the address's hash (`#history?by=wren&when=7`). */
function filtersOf(hash) {
    const words = new URLSearchParams(hash.split('?')[1] || '');
    return Object.fromEntries(FILTERS.map(name => [name, words.get(name) || '']));
}

/** The hash of `filters`: the place History is shown at (#history, or Admin's Changes), and each filter given after a `?`. */
function hashOf(filters) {
    const words = new URLSearchParams(FILTERS.filter(name => filters[name]).map(name => [name, filters[name]]));
    return `${window.location.hash.split('?')[0]}${words.toString() ? `?${words}` : ''}`;
}

/** The request's words for `filters`: `when` as days, or from and to. */
function askedOf(filters) {
    const words = new URLSearchParams();
    for (const name of ['by', 'what', 'folder']) if (filters[name]) words.set(name, filters[name]);
    if (filters.when === 'range') {
        if (filters.from) words.set('from', filters.from);
        if (filters.to) words.set('to', filters.to);
    } else if (filters.when) words.set('days', filters.when);
    return words.toString() ? `&${words}` : '';
}

/** Show the view again by the hash of the filters with `changed` (a change of the hash is the one way: Back keeps it). */
function filterBy(changed) {
    window.location.hash = hashOf({ ...state.history.filters, ...changed });
}

/** A select of `options` ([value, label]) holding `value`, which calls filterBy({ [name]: its value }) when changed. */
function selectOf(name, label, value, options) {
    const select = buildElement('select', { className: `history-filter-${name}`, attrs: { 'aria-label': label } },
        options.map(([each, said]) => buildElement('option', { text: said, attrs: { value: each } })));
    select.value = value;
    select.addEventListener('change', () => filterBy({ [name]: select.value }));
    return select;
}

/**
 * The filter bar, drawn from the filters and what a reply offers (`kinds`, and `people` to the admin): at once from the
 * last reply's, so another filter can be chosen while a read is out, and again from each reply.
 */
function drawFilters(data) {
    const f = state.history.filters;
    const kinds = (data.kinds || []).map(each => [each.kind, each.label]);
    if (f.what && !kinds.some(([kind]) => kind === f.what)) kinds.push([f.what, f.what]);
    const people = (data.people || []).map(each => [each.login, each.name]);
    if (f.by && !people.some(([login]) => login === f.by) && people.length) people.push([f.by, f.by]);
    const dated = (name, label) => {
        const input = buildElement('input', { className: `history-filter-${name}`, attrs: { type: 'date', 'aria-label': label } });
        input.value = f[name];
        input.addEventListener('change', () => filterBy({ [name]: input.value }));
        return input;
    };
    const folder = buildElement('input', { className: 'history-filter-folder',
        attrs: { type: 'text', placeholder: 'Folder', title: 'A folder\'s name, its path under a root, or its full path',
            'aria-label': 'Changes of photos under this folder' } });
    folder.value = f.folder;
    folder.addEventListener('change', () => filterBy({ folder: folder.value.trim() }));
    const any = FILTERS.some(name => f[name]);
    replaceContent(state.history.parts.filters,
        people.length ? selectOf('by', 'Who', f.by, [['', 'Everyone'], ...people]) : null,
        selectOf('what', 'What', f.what, [['', 'Every kind'], ...kinds]),
        selectOf('when', 'When', f.when, [['', 'Any time'], ['1', 'Today'], ['7', 'Last 7 days'], ['30', 'Last 30 days'], ['range', 'Between dates']]),
        f.when === 'range' ? dated('from', 'From') : null,
        f.when === 'range' ? dated('to', 'To') : null,
        folder,
        any ? buildElement('a', { className: 'history-clear', text: 'Clear filters', attrs: { href: hashOf({}) } }) : null);
}

/** "Changes by <name> · Show everyone" while one person's are listed; nothing otherwise. */
function drawBy(by) {
    const line = state.history.parts.by;
    if (!by) {
        replaceContent(line);
        return;
    }
    replaceContent(line, `Changes by ${by.name || by.login} · `,
        buildElement('a', { className: 'history-everyone', text: 'Show everyone', attrs: { href: hashOf({ ...state.history.filters, by: '' }) } }));
}

function historySay(text) {
    const parts = state.history.parts;
    if (parts) parts.status.textContent = text || '';
}

function sumOf(counts) {
    let sum = 0;
    for (const value of Object.values(counts || {})) {
        sum += typeof value === 'number' ? value : sumOf(value);
    }
    return sum;
}

/** What a change touched, by count: "3 photo file(s)", "12 row(s)". */
function touchedBy(change) {
    const parts = [];
    const files = sumOf(change.files);
    const rows = sumOf(change.rows);
    if (files) parts.push(`${files} photo file(s)`);
    if (rows) parts.push(`${rows} row(s)`);
    return parts.join(', ');
}

/** A group's line, by what is left of it and what was written: "Tags on 50 photos (3 writes)". */
function groupWords(change) {
    const photos = sumOf(change.files);
    return `Tags on ${photos} ${photos === 1 ? 'photo' : 'photos'} (${change.writes} ${change.writes === 1 ? 'write' : 'writes'})`;
}

/**
 * Why `answer` was not made, or null: a rehearsal (`rehearsed`) by its refusal or failure; an undo made by the rule both
 * pages read it by (web/common/undo-answer.js): begun and stopped part-way, it was made in part.
 */
function notMade(answer, rehearsed) {
    if (!rehearsed) return undoRefusal(answer);
    return answer.refused || !answer.success ? (answer.refused || answer.error) : null;
}

/** Whether an undo's answer changed what the library holds: a file put back, or an undo begun (the change is being undone). */
function madeAny(answer) {
    return Boolean(answer && (answer.changed || answer.begun));
}

/** What an undo's answer says, for a person to read. */
function undoOutcome(answer, rehearsed) {
    if (!answer) return 'The server did not answer.';
    const why = notMade(answer, rehearsed);
    if (why) return `Cannot be undone: ${why}`;
    const refused = (answer.errors || []).map(e => `${e.what}: ${e.why}`);
    const differences = answer.differences || [];
    if (rehearsed) {
        const would = `Undoing it would put back ${answer.would_put_back || 0} item(s)`;
        const notes = differences.length ? `; not put back: ${differences.join('; ')}` : '';
        return `${would}${notes}. Press Confirm undo to do it.`;
    }
    const done = `Undone: ${answer.changed || 0} put back${refused.length ? `; not undone: ${refused.join('; ')}` : ''}`;
    // Begun and stopped part-way: the server's sentence says what it put back, and that the library's next settle puts
    // the rest back; the list read again shows the change being undone.
    return answer.refused ? `${done}; then it stopped: ${answer.refused}` : `${done}${refused.length ? '' : '.'}`;
}

/** What the answers to a group's undo ({id, answer} each) say, summed, for a person to read. */
function groupOutcome(answers, rehearsed) {
    const sum = key => answers.reduce((n, { answer }) => n + ((answer && answer[key]) || 0), 0);
    const refused = answers.flatMap(({ id, answer }) => {
        if (!answer) return [`#${id}: the server did not answer`];
        const why = notMade(answer, rehearsed);
        return why ? [`#${id}: ${why}`] : (answer.errors || []).map(e => `${e.what}: ${e.why}`);
    });
    if (rehearsed) {
        const notes = refused.length ? `; not now: ${refused.join('; ')}` : '';
        return `Undoing its ${answers.length} write(s) would put back ${sum('would_put_back')} item(s)${notes}. Press Confirm undo to do it.`;
    }
    const stopped = answers.filter(({ answer }) => answer && answer.begun && answer.refused)
        .map(({ id, answer }) => `#${id}: ${answer.refused}`);
    const done = `Undone: ${sum('changed')} put back${refused.length ? `; not undone: ${refused.join('; ')}` : ''}`;
    return stopped.length ? `${done}; then it stopped: ${stopped.join('; ')}` : `${done}${refused.length ? '' : '.'}`;
}

/** Undo pressed while another is asked: one at a time. */
function oneAtATime() {
    if (!state.history.busy) return false;
    historySay('An undo is being asked: wait for its answer.');
    return true;
}

/** The rehearsal of another change waiting for Confirm undo is dropped: its button says Undo again. */
function dropRehearsal(but) {
    const waiting = state.history.confirming;
    if (waiting && waiting.id !== but) waiting.drop();
    if (!waiting || waiting.id !== but) state.history.confirming = null;
}

function historyRow(change) {
    const grouped = Array.isArray(change.members);
    const when = change.undone || change.applied || change.created || '';
    const note = buildElement('div', { className: 'history-note', attrs: { role: 'status' } });
    const row = buildElement('li', { className: 'history-change', data: { change: String(change.id) } }, [
        buildElement('div', { className: 'history-what' }, [
            buildElement('span', { className: 'history-operation', text: grouped ? groupWords(change) : change.operation }),
            buildElement('span', { className: 'history-id', text: `#${change.id}` }),
        ]),
        buildElement('div', { className: 'history-detail' }, [
            buildElement('span', { className: 'history-when', text: when }),
            buildElement('span', { className: 'history-who', text: change.actor || 'this PC' }),
            buildElement('span', { className: 'history-counts', text: touchedBy(change) }),
            buildElement('span', { className: `history-status history-status-${change.status}`, text: change.status }),
        ]),
        note,
    ]);
    if (change.undoable) {
        const button = buildElement('button', {
            className: 'btn btn-secondary btn-sm history-undo',
            text: 'Undo',
            title: `Undo change ${change.id}: see what it would put back first`,
            attrs: { type: 'button' },
            data: { change: String(change.id) },
        });
        button.addEventListener('click', () => (grouped ? undoGroup : undoChange)(change, button, note));
        row.querySelector('.history-what').append(button);
    } else if (change.why_not) {
        // Why not, as the server's undo would refuse it: no button to press in vain.
        row.append(buildElement('div', { className: 'history-why', text: change.why_not }));
    }
    return row;
}

function renderHistory(data) {
    const h = state.history;
    h.confirming = null;
    const changes = data.changes || [];
    const filtered = FILTERS.some(name => h.filters[name]);
    // A folder box naming no folder of the library (the server resolves a name or a path under a root) is said as such.
    const empty = data.folders === 0 ? `No folder ${h.filters.folder} in this library.`
        : filtered ? 'No changes match these filters.' : 'No changes yet.';
    replaceContent(h.parts.body, changes.length
        ? buildElement('ul', { className: 'history-list' }, changes.map(historyRow))
        : buildElement('p', { className: 'history-empty', text: empty }));
    const all = changes.length < h.limit;
    h.parts.more.classList.toggle('hidden', all);
    h.parts.end.textContent = all && changes.length >= HISTORY_PAGE
        ? 'No more are listed here. The CLI lists older changes: tagpup_cli.py history --limit 500.'
        : '';
}

function historyFailed(text) {
    const again = buildElement('button', { className: 'btn btn-secondary btn-sm', text: 'Try again', attrs: { type: 'button' } });
    again.addEventListener('click', () => readHistory());
    replaceContent(state.history.parts.body, buildElement('p', { className: 'validation-error', text }), again);
    state.history.parts.more.classList.add('hidden');
}

/**
 * Read the library's last `state.history.limit` lines and show them. A reply to a read asked before the last (Try again
 * or Show more pressed twice, an undo's read again) is dropped. Resolves when it is shown, or dropped.
 */
function readHistory() {
    const h = state.history;
    const read = ++h.reads;
    const current = () => read === h.reads;
    return api.json(`/api/history?limit=${h.limit}${askedOf(h.filters)}`).then(data => {
        if (!current()) return;
        if (!data || !Array.isArray(data.changes)) historyFailed((data && data.error) || 'Could not read the history.');
        else {
            drawBy(data.by);
            h.offered = { kinds: data.kinds, people: data.people };
            drawFilters(h.offered);
            renderHistory(data);
        }
    }).catch(err => {
        if (!current()) return;
        console.error('Could not read the history:', err);
        historyFailed('Could not read the history.');
    });
}

function askUndo(change, apply) {
    return api.json(`/api/history/${change.id}/undo`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ apply }),
    });
}

/** An undo made: the list read again, then `text` said; an undo that changed something told to the other pages. */
function afterUndo(text, changed) {
    if (changed) stampChanged('undone');
    return readHistory().then(() => historySay(text));
}

/**
 * Undo, the first press: rehearsed, and the button becomes Confirm undo. The second press makes it, then the list is
 * read again. A request that failed while making it may have been made: the list read again says.
 */
export function undoChange(change, button, note) {
    if (oneAtATime()) return Promise.resolve(null);
    const h = state.history;
    dropRehearsal(change.id);
    const making = Boolean(h.confirming);
    const read = h.reads;
    h.busy = true;
    h.making = making;
    button.disabled = true;
    note.textContent = making ? 'Undoing...' : 'Checking what undoing it would do...';
    const settle = () => {
        h.busy = false;
        h.making = false;
        button.disabled = false;
    };
    return askUndo(change, making).then(answer => {
        settle();
        if (!making) {
            if (read !== h.reads) return answer; // the list was read again: this button is gone, its row says Undo
            if (!answer || answer.refused || !answer.success) {
                note.textContent = undoOutcome(answer, false);
                return answer;
            }
            h.confirming = { id: change.id, drop: () => { button.textContent = 'Undo'; note.textContent = ''; } };
            button.textContent = 'Confirm undo';
            note.textContent = undoOutcome(answer, true);
            return answer;
        }
        h.confirming = null;
        return afterUndo(undoOutcome(answer, false), madeAny(answer)).then(() => answer);
    }).catch(err => {
        settle();
        console.error('Could not undo:', err);
        note.textContent = 'Could not undo it.';
        if (!making) return null;
        h.confirming = null;
        // Sent, and no answer: it may have been made. The list read again says which.
        return afterUndo('Could not tell whether it was undone: the list shows what the library holds now.', true).then(() => null);
    });
}

/**
 * Undo of a group's line: each of its changes not undone posted newest first through the one per-change route (a newer
 * write of a file is undone before an older one). The first press rehearses those the server offers now, the second makes
 * every one; a refused one is said and the rest are made. Stopped part-way (a closed tab, a server gone), what was put
 * back before it stopped is said, the list read again shows what is left, and Undo makes the rest.
 */
export function undoGroup(change, button, note) {
    if (oneAtATime()) return Promise.resolve(null);
    const h = state.history;
    dropRehearsal(change.id);
    const making = Boolean(h.confirming);
    const read = h.reads;
    h.busy = true;
    h.making = making;
    button.disabled = true;
    const asked = making ? change.members : change.members.filter(member => !member.why_not);
    const answers = [];
    const next = index => {
        if (index >= asked.length) return Promise.resolve();
        note.textContent = `${making ? 'Undoing' : 'Checking'} write ${index + 1} of ${asked.length}...`;
        return askUndo(asked[index], making).then(answer => {
            answers.push({ id: asked[index].id, answer });
            return next(index + 1);
        });
    };
    const settle = () => {
        h.busy = false;
        h.making = false;
        button.disabled = false;
    };
    return next(0).then(() => {
        settle();
        if (!making) {
            if (read !== h.reads) return answers; // the list was read again: this button is gone, its row says Undo
            note.textContent = groupOutcome(answers, true);
            if (answers.some(({ answer }) => answer && answer.success && !answer.refused)) {
                h.confirming = { id: change.id, drop: () => { button.textContent = 'Undo'; note.textContent = ''; } };
                button.textContent = 'Confirm undo';
            }
            return answers;
        }
        h.confirming = null;
        const changed = answers.some(({ answer }) => madeAny(answer));
        return afterUndo(groupOutcome(answers, false), changed).then(() => answers);
    }).catch(err => {
        settle();
        h.confirming = null;
        console.error('Could not undo:', err);
        note.textContent = 'Could not undo it.';
        if (!making) return null;
        // What the server answered before it stopped, and the one sent with no answer, which may have been made.
        return afterUndo(`Could not undo all of it. ${groupOutcome(answers, false)} The list shows what is left; Undo makes the rest.`,
            true).then(() => null);
    });
}

/**
 * The page's question before it is left, or the view changed (views.js `beforeLeaving`): an undo being made stays,
 * saying so; anything else goes at once, a rehearsal waiting for Confirm undo dropped (no undo ran).
 */
function historyLeaving(go, stay) {
    if (state.history.making) {
        historySay('An undo is being made: wait for it before leaving.');
        stay();
        return;
    }
    go();
}

/** The view: the library's last changes, Show more, and the line of what an undo did. */
function showHistory(main) {
    const status = buildElement('p', { className: 'history-status-line', attrs: { role: 'status' } });
    const body = buildElement('div', { className: 'history-body' },
        [buildElement('p', { className: 'history-loading', text: 'Reading the history...' })]);
    const more = buildElement('button', { className: 'btn btn-secondary hidden', text: 'Show more',
        title: `The ${HISTORY_PAGE} changes before these`, attrs: { type: 'button' } });
    const end = buildElement('p', { className: 'history-end' });
    const by = buildElement('p', { className: 'history-by' });
    const filters = buildElement('div', { className: 'history-filters', attrs: { role: 'group', 'aria-label': 'Filters' } });
    Object.assign(state.history, { parts: { status, body, more, end, by, filters }, limit: HISTORY_PAGE, confirming: null,
        busy: false, making: false, filters: filtersOf(window.location.hash) });
    drawFilters(state.history.offered || {});
    more.addEventListener('click', () => {
        state.history.limit += HISTORY_PAGE;
        readHistory();
    });
    main.append(buildElement('div', { className: 'history-page' }, [
        buildElement('h2', { text: 'History' }),
        filters,
        by,
        status,
        body,
        buildElement('div', { className: 'history-foot' }, [more, end]),
    ]));
    readHistory();
}

/** The browser's own question when the tab is closed or loaded again while an undo is being made. */
export function wireHistory() {
    window.addEventListener('beforeunload', (event) => {
        if (!state.history.making) return;
        event.preventDefault();
        event.returnValue = '';
    });
}

export const historyView = { title: 'History', show: showHistory, leaving: historyLeaving };
