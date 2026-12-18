/**
 * Gather, a view of the workbench page (/<library>/workbench/#gather; docs/plans/event-gathering.md, F6): the desktop
 * review queue of an event's gathering, over the gathering routes (docs/SPEC_TAGPUP_GUI.md, `/api/gather`), the admin's.
 *
 * `#gather` lists the library's gatherings; `#gather?id=N` opens one: its counts, its window in its zone, and its
 * candidates in the queue's order (those in the window first, the out-of-window ones dimmed at the end), each
 * near-match stack drawn together, the larger original first (gather-card.js). Show filters by status, duplicates or out
 * of the window; From by contributor; Show more reads the next page. A click selects a photo and opens its details
 * (gather-details.js: who sent it, its tags, title and caption); Approve, Reject and Back to pending act on those
 * selected, and each card has its own Approve, Reject and, in a stack, Keep this one (gather-decide.js). Import and the
 * suggested folders are gather-import.js's; each source's state, Fetch again and Finish this gathering
 * gather-sources.js's; By month, a month at a time of a gathering of many (a Takeout backfill), gather-months.js's. While the gathering is fetched it is read again every few seconds, while it is shown; a read that
 * fails keeps the cards, says the problem and is tried again later, each wait longer, up to half a minute.
 *
 * New gathering on the list, and a folder's Gather photos for this folder (`#gather?folder=<path>`, from TagPup's page),
 * open the form of gather-new.js; a gathering open and not finished offers Add source (gather-add.js).
 *
 * A finished gathering is listed apart and opened read-only: no Approve, Reject, editor, Import or Fetch again, and a
 * line saying it is finished. One finished in another tab mid-review is shown so at the next read: the refusal of a
 * decision, a save or a fetch reads the gathering again.
 *
 * Every read keeps its number and gathering: a reply to a read asked before the last, or of a gathering no longer
 * shown (another opened while it loaded), is dropped; Show more and a read of the queue from its start keep numbers of
 * their own, and a read from the start asks as many as are loaded. The selection is kept as ids, whether loaded or not
 * (Select these of a suggested folder), and each action sends them all. Another tab's writes are seen at the next read;
 * what the server refuses is said.
 */
import { api, failureSaid } from './common/api.js';
import { askYes } from './common/dialog.js';
import { buildElement, replaceContent } from './common/dom.js';
import { candidateCard, stacked } from './gather-card.js';
import { decide, keepOne } from './gather-decide.js';
import { drawDetails, lockEditor } from './gather-details.js';
import { drawAdding } from './gather-add.js';
import { drawImport, readSuggestions } from './gather-import.js';
import { monthAsks, readMonths } from './gather-months.js';
import { showNew } from './gather-new.js';
import { drawSources } from './gather-sources.js';
import { state } from './state.js';

/** The queue's filters (Show): the words of each, and what it asks the server. */
const QUEUE_FILTERS = Object.freeze([
    ['', 'Everything', {}], ['pending', 'Pending', { status: 'pending' }], ['approved', 'Approved', { status: 'approved' }],
    ['rejected', 'Rejected', { status: 'rejected' }], ['duplicate', 'Duplicates', { status: 'duplicate' }],
    ['out', 'Out of the window', { out_of_window: 1 }], ['imported', 'Imported', { status: 'imported' }],
]);
const QUEUE_PAGE = 200;
/** The most a read of the queue gives (gather_routes.MOST). */
const QUEUE_MOST = 1000;
/** How often a gathering being fetched is read again, and the longest wait between reads that fail. */
export const FETCHING_READ_MS = 5000;
export const FETCHING_READ_MOST_MS = 30000;

/**
 * Say `text` in the status line. A `problem` (a refusal, a failure) stays until the owner acts after it was shown: a
 * sentence of success of the press `act` (hooks.act's number; the last when left out) made before it is not said over it.
 */
function sayGather(text, { problem = false, act = state.gather.acts } = {}) {
    const g = state.gather;
    if (!g.parts) return;
    if (!problem && act < g.problemBefore) return;
    g.problemBefore = problem ? g.acts + 1 : 0;
    g.parts.status.textContent = text || '';
}

/** A press of the owner's that starts something: its number, its sentences said over a problem shown before it. */
function pressed() {
    state.gather.acts += 1;
    return state.gather.acts;
}

const hooks = Object.freeze({ said: sayGather, act: pressed, drawn: () => drawQueue(), reread: () => readGathering(), select: ids => selectOnly(ids),
    refilter: () => {
        refilter();
        drawImport(hooks);
    } });

function askGather(path) {
    return api.fetch(path).then(res => api.answered(res, 'The server did not answer.'));
}

/** The words of the address after `#gather?`. */
const askedWords = () => new URLSearchParams(window.location.hash.split('?')[1] || '');

/** The gathering the address names, by id, or 0. */
function askedId() {
    const id = Number(askedWords().get('id'));
    return Number.isInteger(id) && id > 0 ? id : 0;
}

/** A gathering's window as its zone reads it. */
function windowOf(gathering) {
    const shown = instant => {
        try {
            return new Date(instant).toLocaleString(undefined, { timeZone: gathering.zone, dateStyle: 'medium', timeStyle: 'short' });
        } catch (_) {
            return instant;
        }
    };
    return `${shown(gathering.window_start)} to ${shown(gathering.window_end)} (${gathering.zone})`;
}

function countsOf(counts = {}) {
    return ['pending', 'approved', 'rejected', 'duplicate', 'imported']
        .map(name => `${(counts[name] || 0).toLocaleString()} ${name === 'duplicate' ? 'duplicates' : name}`).join(', ');
}

function selectOnly(ids) {
    const g = state.gather;
    pressed();
    g.selected = new Set(ids);
    drawQueue();
    sayGather(`${ids.length} selected.`);
}

/** The card focused in the grid, `{ id, act }` (its button's act, or ''), or null. */
function focusedCard(grid) {
    const active = grid.ownerDocument.activeElement;
    const card = active && grid.contains(active) ? active.closest('.gather-card') : null;
    return card ? { id: card.dataset.candidate, act: (active.dataset && active.dataset.act) || '' } : null;
}

/**
 * Draw the cards from what was read, the selection and the decisions not answered yet; the focus kept on the card (and
 * its button) it was on, when it is still drawn.
 */
function drawQueue() {
    const g = state.gather;
    if (!g.parts) return;
    const focused = focusedCard(g.parts.grid);
    const groups = stacked(g.candidates);
    replaceContent(g.parts.grid, ...(!g.candidates.length
        ? [buildElement('p', { className: 'gather-muted', text: 'Nothing here.' })]
        : groups.map(group => {
            const cards = group.members.map(each => candidateCard(each, { selected: g.selected.has(each.id),
                wanted: g.wanted.get(each.id) || '', inStack: group.members.length > 1, gathering: g.gathering }));
            return group.members.length > 1
                ? buildElement('div', { className: 'gather-stack', attrs: { role: 'group', 'aria-label': `Near matches: ${group.members.length}` } },
                    [buildElement('div', { className: 'gather-stack-label', text: `Near matches: ${group.members.length}, the larger first` }), ...cards])
                : cards[0];
        })));
    if (focused) {
        const card = g.parts.grid.querySelector(`.gather-card[data-candidate="${focused.id}"]`);
        const button = card && focused.act ? card.querySelector(`button[data-act="${focused.act}"]`) : null;
        if (button || card) (button || card).focus();
    }
    g.parts.more.hidden = g.candidates.length >= g.total;
    const loaded = new Set(g.candidates.map(each => each.id));
    const unseen = [...g.selected].filter(id => !loaded.has(id)).length;
    g.parts.picked.textContent = g.selected.size ? `${g.selected.size} selected${unseen ? `, ${unseen} of them not shown` : ''}` : '';
    if (!g.dirty) drawDetails(g.parts.details, g.candidates.find(each => each.id === g.open), hooks, g.gathering);
    else if (g.gathering && g.gathering.finished_at) lockEditor(g.parts.details);
}

/** A read of the queue as filtered: `limit` candidates from `offset`. */
function askQueue(offset, limit) {
    const g = state.gather;
    const [, , asks] = QUEUE_FILTERS.find(([name]) => name === g.filter.status) || QUEUE_FILTERS[0];
    const query = new URLSearchParams({ id: g.id, ...asks, ...monthAsks(), offset, limit });
    if (g.filter.contributor) query.set('contributor', g.filter.contributor);
    return askGather(`/api/gather/candidates?${query}`);
}

/**
 * Read the queue as filtered from its start: as many as are loaded (with a Show more still out), at least a page, in
 * reads of the most the route gives. A Show more answered meanwhile keeps what it added beyond them.
 */
function readQueue() {
    const g = state.gather;
    const gathering = g.id;
    const read = ++g.reads;
    const wanted = Math.max(QUEUE_PAGE, g.candidates.length + (g.moreOut ? QUEUE_PAGE : 0));
    const step = got => askQueue(got.length, Math.min(QUEUE_MOST, wanted - got.length)).then(answer => {
        const all = [...got, ...answer.candidates];
        return all.length < Math.min(wanted, answer.total) && answer.candidates.length ? step(all) : { all, total: answer.total };
    });
    return step([]).then(({ all, total }) => {
        if (read !== g.reads || gathering !== g.id || !g.parts) return;
        const ids = new Set(all.map(each => each.id));
        g.candidates = [...all, ...g.candidates.slice(wanted).filter(each => !ids.has(each.id))];
        g.total = total;
        drawQueue();
    }, err => {
        if (read !== g.reads || gathering !== g.id || !g.parts) return;
        sayGather(failureSaid(err, 'Could not read the queue.'), { problem: true });
    });
}

/** Show more: the next page of the queue, added to what is loaded. */
function readMore() {
    const g = state.gather;
    const gathering = g.id;
    const read = ++g.moreReads;
    g.moreOut = true;
    return askQueue(g.candidates.length, QUEUE_PAGE).then(answer => {
        if (read !== g.moreReads || gathering !== g.id || !g.parts) return;
        const loaded = new Set(g.candidates.map(each => each.id));
        g.candidates = [...g.candidates, ...answer.candidates.filter(each => !loaded.has(each.id))];
        g.total = answer.total;
        drawQueue();
    }, err => {
        if (read !== g.moreReads || gathering !== g.id || !g.parts) return;
        sayGather(failureSaid(err, 'Could not read more of the queue.'), { problem: true });
    }).finally(() => {
        if (read === g.moreReads) g.moreOut = false;
    });
}

/** Read the queue again from its start, as the filters now say: a Show more of the last filters dropped. */
function refilter() {
    const g = state.gather;
    g.moreReads += 1;
    g.moreOut = false;
    g.candidates = [];
    readQueue();
}

/** Read the gathering shown again after `wait` ms. */
function readIn(wait) {
    const g = state.gather;
    const gathering = g.id;
    clearTimeout(g.poll);
    g.poll = setTimeout(() => {
        if (gathering === g.id && g.parts) readGathering();
    }, wait);
}

/**
 * Read the gathering (its counts, senders) and then its queue; a reply to an earlier read, or of a gathering no longer
 * shown, is dropped. On the list of gatherings there is nothing to read again. While it is fetched it is read again
 * every FETCHING_READ_MS; a read that fails keeps what is shown, says why, and is tried again after a wait twice the
 * last, up to FETCHING_READ_MOST_MS, back to FETCHING_READ_MS after a read that came back.
 */
function readGathering() {
    const g = state.gather;
    if (!g.id || !g.parts || !g.parts.grid) return Promise.resolve(null);
    const gathering = g.id;
    const read = ++g.oneReads;
    clearTimeout(g.poll);
    return askGather(`/api/gather/one?id=${gathering}`).then(({ gathering: shown, fetching }) => {
        if (read !== g.oneReads || gathering !== g.id || !g.parts) return null;
        if (g.readProblem && g.parts.status.textContent === g.readProblem) {   // read again: the problem is over
            g.parts.status.textContent = '';
            g.problemBefore = 0;
        }
        g.readProblem = '';
        g.readWait = FETCHING_READ_MS;
        g.fetching = Boolean(fetching);
        g.gathering = shown;
        g.parts.title.textContent = shown.folder_name || 'A backfill';
        g.parts.deciding.hidden = Boolean(shown.finished_at);
        g.parts.facts.textContent = `${windowOf(shown)}. ${countsOf(shown.counts)}.${fetching ? ' Fetching now.' : ''}`;
        drawSources(g.parts.sources, fetching, hooks);
        drawAdding(g.parts.adding, hooks);
        if (fetching) readIn(g.readWait);
        const from = g.parts.from;
        const chosen = g.filter.contributor;
        replaceContent(from, buildElement('option', { text: 'Everyone', attrs: { value: '' } }),
            ...shown.contributors.map(each => buildElement('option', { text: each.display_name, attrs: { value: each.id } })));
        from.value = chosen;
        drawImport(hooks);
        readMonths(hooks);
        return readQueue();
    }, err => {
        if (read !== g.oneReads || gathering !== g.id || !g.parts) return;
        const said = failureSaid(err, 'Could not read the gathering.');
        if (!g.gathering) {   // never read: nothing to keep
            replaceContent(g.parts.grid, buildElement('p', { className: 'gather-problem', text: said }));
            return;
        }
        g.readProblem = said;
        sayGather(said, { problem: true });
        if (g.fetching) {
            g.readWait = Math.min(FETCHING_READ_MOST_MS, g.readWait * 2);
            readIn(g.readWait);
        }
    });
}

function toolButton(text, onClick, className = 'btn btn-secondary') {
    const made = buildElement('button', { className, text, attrs: { type: 'button' } });
    made.addEventListener('click', onClick);
    return made;
}

/** Open the details of the candidate `id`, and select it or not. */
function openCard(id) {
    const g = state.gather;
    if (g.selected.has(id)) g.selected.delete(id);
    else g.selected.add(id);
    if (g.open !== id) g.dirty = false;
    g.open = id;
    drawQueue();
}

/**
 * A click in the grid: a card's own button, else the card selected or not, and its details opened: asked first when
 * fields typed in another's are not saved.
 */
function onGridClick(event) {
    const g = state.gather;
    const button = event.target.closest('button[data-act]');
    const card = event.target.closest('.gather-card');
    if (!card) return;
    const candidate = g.candidates.find(each => each.id === Number(card.dataset.candidate));
    if (!candidate) return;
    if (button) {
        pressed();
        if (button.dataset.act === 'keep') keepOne(candidate, hooks);
        else decide([candidate.id], button.dataset.act, hooks);
        return;
    }
    if (g.dirty && g.open !== candidate.id) {
        askYes('Open another photo without saving the tags, title and caption typed?', { title: 'Not saved', yes: 'Open it' })
            .then(yes => {
                if (yes && g.parts) openCard(candidate.id);
            });
        return;
    }
    openCard(candidate.id);
}

function showOne(main) {
    const g = state.gather;
    const select = (options, value, onChange) => {
        const made = buildElement('select', { className: 'gather-select' }, options.map(([name, text]) => buildElement('option', { text, attrs: { value: name } })));
        made.value = value;
        made.addEventListener('change', () => onChange(made.value));
        return made;
    };
    const show = select(QUEUE_FILTERS, g.filter.status, value => {
        g.filter.status = value;
        refilter();
    });
    const from = select([], '', value => {
        g.filter.contributor = value;
        refilter();
    });
    const parts = {
        title: buildElement('h2', { text: 'Gathering' }),
        facts: buildElement('p', { className: 'gather-muted' }),
        sources: buildElement('div', { className: 'gather-sources-part' }),
        adding: buildElement('div', { className: 'gather-adding' }),
        status: buildElement('p', { className: 'gather-status-line', attrs: { role: 'status' } }),
        importing: buildElement('div', { className: 'gather-importing' }),
        results: buildElement('div', { className: 'gather-results' }),
        months: buildElement('div', { className: 'gather-months-part' }),
        grid: buildElement('div', { className: 'gather-grid', attrs: { role: 'listbox', 'aria-multiselectable': 'true', 'aria-label': 'Candidates' } },
            [buildElement('p', { text: 'Reading the gathering...' })]),
        more: toolButton('Show more', () => readMore()),
        picked: buildElement('span', { className: 'gather-muted' }),
        deciding: buildElement('span', { className: 'gather-deciding' }),
        details: buildElement('aside', { className: 'gather-details' }),
        from,
    };
    const deciding = status => () => {
        pressed();
        decide([...g.selected], status, hooks);
    };
    parts.deciding.append(toolButton('Approve', deciding('approved')), toolButton('Reject', deciding('rejected')),
        toolButton('Back to pending', deciding('pending')));
    parts.grid.addEventListener('click', onGridClick);
    parts.grid.addEventListener('keydown', event => {
        if ((event.key === ' ' || event.key === 'Enter') && event.target.classList.contains('gather-card')) {
            event.preventDefault();
            event.target.click();
        }
    });
    g.parts = parts;
    main.append(buildElement('div', { className: 'gather-page' }, [
        buildElement('a', { className: 'gather-back', text: 'All gatherings', attrs: { href: '#gather' } }),
        parts.title, parts.facts, parts.sources, parts.adding, parts.importing, parts.results, parts.months,
        buildElement('div', { className: 'gather-toolbar' }, [
            buildElement('label', {}, ['Show ', show]), buildElement('label', {}, ['From ', from]),
            toolButton('Select all shown', () => selectOnly(g.candidates.map(each => each.id))),
            toolButton('Clear', () => selectOnly([])),
            parts.deciding,
            parts.picked,
        ]),
        parts.status,
        buildElement('div', { className: 'gather-body' }, [buildElement('div', {}, [parts.grid, parts.more]), parts.details]),
    ]));
    readGathering();
    readSuggestions(hooks);
}

function showList(main) {
    const g = state.gather;
    const list = buildElement('div', {}, [buildElement('p', { text: 'Reading the gatherings...' })]);
    g.parts = { list, status: buildElement('p', { attrs: { role: 'status' } }) };
    main.append(buildElement('div', { className: 'gather-page' }, [buildElement('h2', { text: 'Gather' }),
        buildElement('div', { className: 'gather-toolbar' }, [buildElement('a', { className: 'btn btn-primary', text: 'New gathering', attrs: { href: '#gather?new' } })]),
        g.parts.status, list]));
    const read = ++g.reads;
    askGather('/api/gather').then(({ gatherings }) => {
        if (read !== g.reads || !g.parts) return;
        const listed = each => buildElement('li', {}, [
            buildElement('a', { text: each.folder_name || 'A backfill', attrs: { href: `#gather?id=${each.id}` } }),
            buildElement('span', { className: 'gather-muted', text: ` ${windowOf(each)}. ${countsOf(each.counts)}.` })]);
        const open = gatherings.filter(each => !each.finished_at);
        const finished = gatherings.filter(each => each.finished_at);
        replaceContent(list, ...(!gatherings.length ? [buildElement('p', { className: 'gather-muted', text: 'No gathering in this library yet.' })]
            : [open.length ? buildElement('ul', { className: 'gather-list' }, open.map(listed)) : null,
                finished.length ? buildElement('h3', { text: 'Finished' }) : null,
                finished.length ? buildElement('ul', { className: 'gather-list gather-list-finished' }, finished.map(listed)) : null]));
    }, err => {
        if (read !== g.reads || !g.parts) return;
        replaceContent(list, buildElement('p', { className: 'gather-problem', text: failureSaid(err, 'Could not read the gatherings.') }));
    });
}

function showGather(main) {
    const g = state.gather;
    const id = askedId();
    if (id !== g.id) {
        Object.assign(g, { id, gathering: null, candidates: [], total: 0, selected: new Set(), open: 0, folder: '',
            suggestions: [], suggestionsProblem: '', filter: { status: '', contributor: '' }, moreOut: false, fetching: false,
            readWait: FETCHING_READ_MS, readProblem: '', adding: null, months: null, monthsProblem: '', month: null });
    }
    g.dirty = false;
    g.creating = null;
    const words = askedWords();
    if (id) showOne(main);
    else if (words.has('new') || words.get('folder')) showNew(main, words.get('folder') || '');
    else showList(main);
}

/** Leaving the view (another gathering opened, or another view): asked first when typed tags are not saved. */
function gatherLeaving(go, stay) {
    const g = state.gather;
    const leave = () => {
        clearTimeout(g.poll);
        g.parts = null;
        g.creating = null;
        g.adding = null;
        g.dirty = false;
        go();
    };
    if (!g.dirty) {
        leave();
        return;
    }
    askYes('Leave without saving the tags, title and caption typed?', { title: 'Not saved', yes: 'Leave' })
        .then(yes => (yes ? leave() : stay()));
}

export const gatherView = Object.freeze({ title: 'Gather', show: showGather, leaving: gatherLeaving });
