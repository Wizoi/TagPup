/**
 * The changes of the libraries, and Undo beside each that can be undone (docs/findings.md, #266): one list, shown as two
 * views. A contributor's History (/<library>/workbench/#history) is their own changes of the page's library
 * (/api/history). An admin's is Admin's Changes (`#admin/activity/changes`; docs/plans/admin-redesign.md, AR11): every
 * library's as one list (/api/activity/changes), each line naming its library, one that could not be read named above;
 * or one library's, chosen by the Library filter (that library's own /api/history). An admin's line is undone in ITS
 * library (api.inLibrary), whatever library the page is on: two libraries number their changes alike, so a line is known
 * by its library and its id together.
 *
 * Every bulk edit, file write, save and settings change is a change of the library's journal. This lists what
 * the server answers -- each change's operation, when, who made it (the display name of the person signed in at the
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
 * `?by=<login>` (Looked at's "Their changes in History") lists that person's changes alone, the admin's: the line
 * above says whose, "Changes by <name> · Show everyone", and Show everyone drops it.
 *
 * The filter bar (docs/plans/usage-statistics-and-edit-audit.md, cut 3): who (the admin's: the people the server says made
 * a change), what (the kinds the journal holds), when (today, 7 days, 30 days, or from and to) and a folder (the changes
 * of photos under it, now or when they were made: a renamed folder's old changes too). Each filter lives in the hash
 * (`...?library=meadow&by=tern&what=bulk%20tags&when=7&folder=...`), so Back and a link keep it: a change of one sets the hash and
 * the view is shown again by it; a reply to a read asked before the last is dropped. A contributor is listed their own
 * changes whatever the hash says (the server's rule), and offered no one's name.
 */
import { api, libraryIn } from './common/api.js';
import { buildElement, replaceContent } from './common/dom.js';
import { stampChanged } from './common/changed-elsewhere.js';
import { adminAddress } from './common/rail.js';
import { undoRefusal } from './common/undo-answer.js';
import { addressWith, filterSelect, filtersOf, librarySelect, readLibraries, showWith, unreadLines } from './activity-parts.js';
import { state } from './state.js';

/** The filters of a contributor's list, in the address (activity-parts.js): by, what, when ('1', '7', '30' or 'range'),
 * from, to, folder; and of an admin's, which chooses the library too. */
const FILTERS = ['by', 'what', 'when', 'from', 'to', 'folder'];
const ADMIN_FILTERS = ['library', ...FILTERS];

/** The filters only one library's list has. */
const OF_ONE_LIBRARY = { from: '', to: '', folder: '' };

/** Lines asked at the first read, and added by each Show more. */
const HISTORY_PAGE = 20;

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

/** Show the list again with `changed` among its filters. */
function filterBy(changed) {
    showWith({ ...state.history.filters, ...changed });
}

/** Choose the library, or every one, which has no folder and no dates to choose between. */
function chooseLibrary(library) {
    const { when } = state.history.filters;
    filterBy(library ? { library } : { library, ...OF_ONE_LIBRARY, when: when === 'range' ? '' : when });
}

/**
 * The filters of the address. An admin's naming a folder or dates and no library (a bookmark of when History was the
 * page's library's) is of the page's library, the one it named them in.
 */
function filtersNow(admins) {
    const f = filtersOf(admins ? ADMIN_FILTERS : FILTERS);
    if (admins && !f.library && (f.folder || f.when === 'range')) f.library = libraryIn(window.location.pathname);
    return f;
}

/**
 * The filter bar, drawn from the filters and what a reply offers (`kinds`, and `people` to the admin): at once from the
 * last reply's, so another filter can be chosen while a read is out, and again from each reply.
 */
function drawFilters(data) {
    const { filters: f, admins } = state.history;
    const kinds = (data.kinds || []).map(each => [each.kind, each.label]);
    const people = (data.people || []).map(each => [each.login, each.name]);
    const ofOne = !admins || Boolean(f.library);   // a folder and dates are one library's to look in
    const when = [['', 'Any time'], ['1', 'Today'], ['7', 'Last 7 days'], ['30', 'Last 30 days'],
        ...(ofOne ? [['range', 'Between dates']] : [])];
    const dated = (name, label) => {
        const input = buildElement('input', { className: `activity-filter-${name}`, attrs: { type: 'date', 'aria-label': label } });
        input.value = f[name];
        input.addEventListener('change', () => filterBy({ [name]: input.value }));
        return input;
    };
    const folder = buildElement('input', { className: 'activity-filter-folder',
        attrs: { type: 'text', placeholder: 'Folder', title: 'A folder\'s name, its path under a root, or its full path',
            'aria-label': 'Changes of photos under this folder' } });
    folder.value = f.folder;
    folder.addEventListener('change', () => filterBy({ folder: folder.value.trim() }));
    const any = Object.values(f).some(Boolean);
    replaceContent(state.history.parts.filters,
        admins ? librarySelect(f.library, chooseLibrary) : null,
        people.length ? filterSelect('by', 'Who', f.by, [['', 'Everyone'], ...people], by => filterBy({ by })) : null,
        filterSelect('what', 'What', f.what, [['', 'Every kind'], ...kinds], what => filterBy({ what })),
        filterSelect('when', 'When', f.when, when, chosen => filterBy({ when: chosen })),
        f.when === 'range' ? dated('from', 'From') : null,
        f.when === 'range' ? dated('to', 'To') : null,
        ofOne ? folder : null,
        any ? buildElement('a', { className: 'history-clear', text: 'Clear filters', attrs: { href: addressWith({}) } }) : null);
}

/** "Changes by <name> · Show everyone" while one person's are listed; nothing otherwise. */
function drawBy(by) {
    const line = state.history.parts.by;
    if (!by) {
        replaceContent(line);
        return;
    }
    replaceContent(line, `Changes by ${by.name || by.login} · `,
        buildElement('a', { className: 'history-everyone', text: 'Show everyone', attrs: { href: addressWith({ ...state.history.filters, by: '' }) } }));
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

/** A line's own name in the list: its library (an admin's list) and its id. */
const keyOf = change => `${change.library || ''}#${change.id}`;

/** Undo pressed while another is asked: one at a time. */
function oneAtATime() {
    if (!state.history.asking) return false;
    historySay('An undo is being asked: wait for its answer.');
    return true;
}

/** The undo now asked, `making` or rehearsed; what it gives ends it, and leaves alone one asked since (the list shown again). */
function asking(making, button) {
    const h = state.history;
    const mine = h.asking = { making };
    button.disabled = true;
    return () => {
        if (h.asking === mine) h.asking = null;
        button.disabled = false;
    };
}

/** The rehearsal of another change waiting for Confirm undo is dropped: its button says Undo again. */
function dropRehearsal(but) {
    const waiting = state.history.confirming;
    if (!waiting || waiting.key === but) return;
    waiting.drop();
    state.history.confirming = null;
}

/** A change's status in words: an undone one says who undid it (`undone_by`, the server's words: a name, This PC, or
 * someone not recorded). */
function statusWords(change) {
    return change.status === 'undone' && change.undone_by ? `undone by ${change.undone_by}` : change.status;
}

function historyRow(change) {
    const grouped = Array.isArray(change.members);
    const when = change.undone || change.applied || change.created || '';
    const note = buildElement('div', { className: 'history-note', attrs: { role: 'status' } });
    const row = buildElement('li', { className: 'history-change', data: { change: String(change.id), library: change.library || '' } }, [
        buildElement('div', { className: 'history-what' }, [
            buildElement('span', { className: 'history-operation', text: grouped ? groupWords(change) : change.operation }),
            buildElement('span', { className: 'history-id', text: `#${change.id}` }),
        ]),
        buildElement('div', { className: 'history-detail' }, [
            buildElement('span', { className: 'history-when', text: when }),
            change.library ? buildElement('span', { className: 'history-library', text: change.library }) : null,
            buildElement('span', { className: 'history-who', text: change.actor || 'this PC' }),
            buildElement('span', { className: 'history-counts', text: touchedBy(change) }),
            buildElement('span', { className: `history-status history-status-${change.status}`, text: statusWords(change) }),
        ]),
        note,
    ]);
    state.history.notes.set(keyOf(change), note);
    if (!change.why_not) {
        const button = buildElement('button', {
            className: 'btn btn-secondary btn-sm history-undo',
            text: 'Undo',
            title: `Undo change ${change.id}: see what it would put back first`,
            attrs: { type: 'button' },
            data: { change: String(change.id) },
        });
        button.addEventListener('click', () => (grouped ? undoGroup : undoChange)(change, button, note));
        row.querySelector('.history-what').append(button);
    } else {
        // Why not, as the server's undo would refuse it: no button to press in vain.
        row.append(buildElement('div', { className: 'history-why', text: change.why_not }));
    }
    return row;
}

function renderHistory(data) {
    const h = state.history;
    h.confirming = null;
    h.notes = new Map();
    const { library } = h.filters;
    const changes = library ? data.changes.map(change => ({ ...change, library })) : data.changes;
    const filtered = Object.entries(h.filters).some(([name, value]) => value && name !== 'library');
    // A folder box naming no folder of the library (the server resolves a name or a path under a root) is said as such.
    const empty = data.folders === 0 ? `No folder ${h.filters.folder} in this library.`
        : filtered ? 'No changes match these filters.' : 'No changes yet.';
    replaceContent(h.parts.body, ...unreadLines(data.unread), changes.length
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

/** The list asked, its filters its words: a contributor's, an admin's of every library, or of the one chosen. */
function askChanges({ admins, filters, limit }) {
    const words = `limit=${limit}${askedOf(filters)}`;
    if (!admins) return api.json(`/api/history?${words}`);
    return filters.library ? api.inLibrary(filters.library).json(`/api/history?${words}`)
        : api.site.json(`/api/activity/changes?${words}`);
}

/**
 * Read the last `state.history.limit` lines and show them. A reply to a read asked before the last (Try again
 * or Show more pressed twice, an undo's read again) is dropped. Resolves when it is shown, or dropped.
 */
function readHistory() {
    const h = state.history;
    const read = ++h.reads;
    const current = () => read === h.reads;
    return askChanges(h).then(data => {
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

/** The undo of the change `id` of `library`, or of the page's when the list names none (a contributor's). */
function askUndo(library, id, apply) {
    return (library ? api.inLibrary(library) : api).json(`/api/history/${id}/undo`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ apply }),
    });
}

/**
 * An undo made: the list read again, then `text` said. One that changed something is told to the pages of the library it
 * was made in, and said above the list; one refused says why on its line, where it was pressed.
 */
function afterUndo(change, text, changed) {
    if (changed) stampChanged('undone', change.library);
    return readHistory().then(() => {
        const note = changed ? null : state.history.notes.get(keyOf(change));
        if (note) note.textContent = text;
        else historySay(text);
    });
}

/**
 * Undo, the first press: rehearsed, and the button becomes Confirm undo. The second press makes it, then the list is
 * read again. A request that failed while making it may have been made: the list read again says.
 */
export function undoChange(change, button, note) {
    if (oneAtATime()) return Promise.resolve(null);
    const h = state.history;
    dropRehearsal(keyOf(change));
    const making = Boolean(h.confirming);
    const read = h.reads;
    const settle = asking(making, button);
    note.textContent = making ? 'Undoing...' : 'Checking what undoing it would do...';
    return askUndo(change.library, change.id, making).then(answer => {
        settle();
        if (!making) {
            if (read !== h.reads) return answer; // the list was read again: this button is gone, its row says Undo
            if (!answer || answer.refused || !answer.success) {
                note.textContent = undoOutcome(answer, false);
                return answer;
            }
            h.confirming = { key: keyOf(change), drop: () => { button.textContent = 'Undo'; note.textContent = ''; } };
            button.textContent = 'Confirm undo';
            note.textContent = undoOutcome(answer, true);
            return answer;
        }
        h.confirming = null;
        return afterUndo(change, undoOutcome(answer, false), madeAny(answer)).then(() => answer);
    }).catch(err => {
        settle();
        console.error('Could not undo:', err);
        note.textContent = 'Could not undo it.';
        if (!making) return null;
        h.confirming = null;
        // Sent, and no answer: it may have been made. The list read again says which.
        return afterUndo(change, 'Could not tell whether it was undone: the list shows what the library holds now.', true).then(() => null);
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
    dropRehearsal(keyOf(change));
    const making = Boolean(h.confirming);
    const read = h.reads;
    const settle = asking(making, button);
    const asked = making ? change.members : change.members.filter(member => !member.why_not);
    const answers = [];
    const next = index => {
        if (index >= asked.length) return Promise.resolve();
        note.textContent = `${making ? 'Undoing' : 'Checking'} write ${index + 1} of ${asked.length}...`;
        return askUndo(change.library, asked[index].id, making).then(answer => {
            answers.push({ id: asked[index].id, answer });
            return next(index + 1);
        });
    };
    return next(0).then(() => {
        settle();
        if (!making) {
            if (read !== h.reads) return answers; // the list was read again: this button is gone, its row says Undo
            note.textContent = groupOutcome(answers, true);
            if (answers.some(({ answer }) => answer && answer.success && !answer.refused)) {
                h.confirming = { key: keyOf(change), drop: () => { button.textContent = 'Undo'; note.textContent = ''; } };
                button.textContent = 'Confirm undo';
            }
            return answers;
        }
        h.confirming = null;
        const changed = answers.some(({ answer }) => madeAny(answer));
        return afterUndo(change, groupOutcome(answers, false), changed).then(() => answers);
    }).catch(err => {
        settle();
        h.confirming = null;
        console.error('Could not undo:', err);
        note.textContent = 'Could not undo it.';
        if (!making) return null;
        // What the server answered before it stopped, and the one sent with no answer, which may have been made.
        return afterUndo(change, `Could not undo all of it. ${groupOutcome(answers, false)} The list shows what is left; Undo makes the rest.`,
            true).then(() => null);
    });
}

/**
 * The page's question before it is left, or the view changed (views.js `beforeLeaving`): an undo being made stays,
 * saying so; anything else goes at once, a rehearsal waiting for Confirm undo dropped (no undo ran).
 */
function historyLeaving(go, stay) {
    if (state.history.asking && state.history.asking.making) {
        historySay('An undo is being made: wait for it before leaving.');
        stay();
        return;
    }
    go();
}

/** The view, a contributor's or `admins`: the last changes, Show more, and the line of what an undo did. */
function showChanges(main, admins) {
    const status = buildElement('p', { className: 'history-status-line', attrs: { role: 'status' } });
    const body = buildElement('div', { className: 'history-body' },
        [buildElement('p', { className: 'history-loading', text: 'Reading the history...' })]);
    const more = buildElement('button', { className: 'btn btn-secondary hidden', text: 'Show more',
        title: `The ${HISTORY_PAGE} changes before these`, attrs: { type: 'button' } });
    const end = buildElement('p', { className: 'history-end' });
    const by = buildElement('p', { className: 'history-by' });
    const filters = buildElement('div', { className: 'activity-filters', attrs: { role: 'group', 'aria-label': 'Filters' } });
    Object.assign(state.history, { parts: { status, body, more, end, by, filters }, limit: HISTORY_PAGE, confirming: null,
        asking: null, notes: new Map(), admins, filters: filtersNow(admins) });
    const draw = () => drawFilters(state.history.offered || {});
    draw();
    if (admins) readLibraries(draw);
    more.addEventListener('click', () => {
        state.history.limit += HISTORY_PAGE;
        readHistory();
    });
    main.append(buildElement('div', { className: 'history-page' }, [
        buildElement('h2', { text: admins ? 'Changes' : 'History' }),
        filters,
        by,
        status,
        body,
        buildElement('div', { className: 'history-foot' }, [more, end]),
        admins ? buildElement('p', { className: 'activity-foot' }, ['Changes are kept for good. Undo says what it would put '
            + 'back before it does it. Sign-ins, invites and roles are not here: they are in ',
            buildElement('a', { text: 'People & access', attrs: { href: adminAddress('people') } }), '.']) : null,
    ]));
    readHistory();
}

/** The browser's own question when the tab is closed or loaded again while an undo is being made. */
export function wireHistory() {
    window.addEventListener('beforeunload', (event) => {
        if (!state.history.asking || !state.history.asking.making) return;
        event.preventDefault();
        event.returnValue = '';
    });
}

export const historyView = { title: 'History', show: main => showChanges(main, false), leaving: historyLeaving };

/** Admin's Changes (admin-activity.js). */
export const changesView = { show: main => showChanges(main, true), leaving: historyLeaving };
