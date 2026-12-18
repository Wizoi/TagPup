/**
 * By month, in the Gather view (gather.js; docs/plans/event-gathering.md, T2): a gathering whose candidates were taken
 * in more than one month (a Takeout backfill of years above all) is reviewed a month at a time, over GET
 * /api/gather/months (docs/SPEC_TAGPUP_GUI.md): each month as the gathering's zone reads it, oldest first, with how many
 * it holds and how many wait, by year, and the undated apart. A month opened filters the queue to it (its `from` and
 * `before`, or `undated`, asked of /api/gather/candidates with the queue's own filters), read a page at a time as ever,
 * and the suggested folders (gather-import.js) to those of its days; Previous and Next go month by month, All months
 * shows the whole queue again. Opening another month clears the selection and the folder picked from a month's
 * suggested folders: a month is what is decided, so Approve never moves a month no longer shown, nor Import files the
 * next month into the last one's folder. Import is every month's approved: its line says so when they are more than the
 * month open's (gather-import.js, `openApproved`). Select the month's pending reads the ids of the month's pending candidates, the
 * route's most a read, and selects them for Approve or Reject.
 *
 * The months are read with each read of the gathering (after every decision, and while it is fetched), each read
 * numbered: a reply to an earlier read, or of a gathering no longer shown, is dropped, as is a page of a month asked
 * before another month was opened (gather.js's read numbers), and a Select the month's pending answered after another
 * month was opened selects nothing. A finished gathering keeps its months to look at, with nothing to select.
 */
import { api, failureSaid } from './common/api.js';
import { buildElement, replaceContent } from './common/dom.js';
import { READ_MOST } from './gather-decide.js';
import { state } from './state.js';

const MONTH_NAMES = Object.freeze(['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']);
const UNDATED = 'undated';

/** "Jul 2018" of "2018-07"; "Undated". */
export function monthSaid(key) {
    if (key === UNDATED) return 'Undated';
    const [year, month] = key.split('-').map(Number);
    return `${MONTH_NAMES[month - 1]} ${year}`;
}

/** What the queue asks of the month open: its bounds, or the undated; nothing when every month is shown. */
export function monthAsks() {
    const month = state.gather.month;
    if (!month) return {};
    return month.key === UNDATED ? { undated: 1 } : { taken_from: month.from, taken_before: month.before };
}

/** Whether a suggested folder (its `first` and `last`, UTC instants) shares a day with the month open; all, when none is. */
export function inMonth(suggestion) {
    const month = state.gather.month;
    if (!month) return true;
    return month.key !== UNDATED && suggestion.last >= month.from && suggestion.first < month.before;
}

/** The month open, as said, and how many of it are approved, by the last months read; null when every month is shown. */
export function openApproved() {
    const month = state.gather.month;
    if (!month) return null;
    const shown = listed().find(each => each.key === month.key);
    return { said: monthSaid(month.key), approved: shown ? shown.counts.approved || 0 : 0 };
}

/** The months as listed: each month read, then the undated when there are any. */
function listed() {
    const read = state.gather.months;
    if (!read) return [];
    const all = read.months.map(each => ({ key: each.month, from: each.from, before: each.before, total: each.total, counts: each.counts }));
    if (read.undated.total) all.push({ key: UNDATED, from: '', before: '', total: read.undated.total, counts: read.undated.counts });
    return all;
}

function button(text, onClick, className = 'btn btn-secondary') {
    const made = buildElement('button', { className, text, attrs: { type: 'button' } });
    made.addEventListener('click', onClick);
    return made;
}

/** Open the month `month` (one of `listed`), or every month (null): the selection cleared, the queue read for it. */
function openMonth(month, hooks) {
    const g = state.gather;
    hooks.act();
    g.month = month ? { key: month.key, from: month.from, before: month.before } : null;
    g.monthSelects += 1;
    g.selected = new Set();
    g.folder = '';
    drawMonths(hooks);
    hooks.refilter();
}

/** Select the month open's pending candidates, loaded or not: read the route's most at a time. */
function selectPending(hooks) {
    const g = state.gather;
    const { id: gathering, month } = g;
    const read = ++g.monthSelects;
    const act = hooks.act();
    hooks.said(`Reading ${monthSaid(month.key)}'s pending...`, { act });
    const asks = monthAsks();
    const step = got => api.fetch(`/api/gather/candidates?${new URLSearchParams({ id: gathering, status: 'pending', ...asks, offset: got.length, limit: READ_MOST })}`)
        .then(res => api.answered(res, 'The server did not answer.'))
        .then(answer => {
            const all = [...got, ...answer.candidates.map(each => each.id)];
            return all.length < answer.total && answer.candidates.length ? step(all) : all;
        });
    step([]).then(ids => {
        if (read !== g.monthSelects || gathering !== g.id || g.month !== month || !g.parts) return;
        hooks.select(ids);
    }, err => {
        if (read !== g.monthSelects || gathering !== g.id || g.month !== month || !g.parts) return;
        hooks.said(failureSaid(err, "Could not read the month's pending: nothing was selected."), { problem: true });
    });
}

function counted(month) {
    const pending = month.counts.pending || 0;
    return `${month.total.toLocaleString()} in all, ${pending.toLocaleString()} pending`;
}

/** The month open's line: its counts, Previous, Next, All months, and Select the month's pending. */
function openLine(all, hooks) {
    const g = state.gather;
    const at = all.findIndex(each => each.key === g.month.key);
    const shown = at >= 0 ? all[at] : null;
    const pending = shown ? shown.counts.pending || 0 : 0;
    return buildElement('div', { className: 'gather-toolbar gather-month-open' }, [
        buildElement('strong', { text: monthSaid(g.month.key) }),
        buildElement('span', { className: 'gather-muted', text: shown ? `${counted(shown)}.` : 'Nothing here now.' }),
        at > 0 ? button(`Previous: ${monthSaid(all[at - 1].key)}`, () => openMonth(all[at - 1], hooks)) : null,
        at >= 0 && at < all.length - 1 ? button(`Next: ${monthSaid(all[at + 1].key)}`, () => openMonth(all[at + 1], hooks)) : null,
        button('All months', () => openMonth(null, hooks)),
        pending && !(g.gathering && g.gathering.finished_at)
            ? button(`Select the month's ${pending.toLocaleString()} pending`, () => selectPending(hooks)) : null,
    ]);
}

/**
 * Draw the months of the gathering shown into its part: nothing for one whose candidates are all of one month (and
 * none open); the years' months, each with how many it holds, the open one pressed. `hooks`: gather.js's.
 */
export function drawMonths(hooks) {
    const g = state.gather;
    if (!g.parts || !g.parts.months) return;
    const all = listed();
    if (all.length < 2 && !g.month) {
        replaceContent(g.parts.months, g.monthsProblem ? buildElement('p', { className: 'gather-problem', text: g.monthsProblem }) : null);
        return;
    }
    const years = new Map();
    for (const month of all) {
        const year = month.key === UNDATED ? '' : month.key.slice(0, 4);
        if (!years.has(year)) years.set(year, []);
        const pending = month.counts.pending || 0;
        const made = button(`${month.key === UNDATED ? 'Undated' : MONTH_NAMES[Number(month.key.slice(5)) - 1]} ${month.total.toLocaleString()}`,
            () => openMonth(month, hooks), `btn btn-link gather-month${pending ? '' : ' gather-month-done'}`);
        made.title = `${monthSaid(month.key)}: ${counted(month)}`;
        made.dataset.month = month.key;
        made.setAttribute('aria-pressed', String(Boolean(g.month && g.month.key === month.key)));
        years.get(year).push(made);
    }
    replaceContent(g.parts.months, buildElement('section', { className: 'gather-months', attrs: { 'aria-label': 'By month' } }, [
        buildElement('h3', { text: 'By month' }),
        ...[...years].map(([year, buttons]) => buildElement('div', { className: 'gather-year' },
            [buildElement('span', { className: 'gather-year-label', text: year }), ...buttons])),
        g.month ? openLine(all, hooks) : null,
        g.monthsProblem ? buildElement('p', { className: 'gather-problem', text: g.monthsProblem }) : null,
    ]));
}

/** Read the months of the gathering shown, then draw them; a reply to an earlier read, or of another gathering, is dropped. */
export function readMonths(hooks) {
    const g = state.gather;
    const gathering = g.id;
    const read = ++g.monthsReads;
    return api.fetch(`/api/gather/months?id=${gathering}`).then(res => api.answered(res, 'The server did not answer.'))
        .then(answer => {
            if (read !== g.monthsReads || gathering !== g.id || !g.parts) return;
            g.months = { months: answer.months || [], undated: answer.undated || { total: 0, counts: {} } };
            g.monthsProblem = '';
            drawMonths(hooks);
        }, err => {
            if (read !== g.monthsReads || gathering !== g.id || !g.parts) return;
            g.monthsProblem = `The months could not be read: ${failureSaid(err, 'the server did not answer.')}`;
            drawMonths(hooks);
        });
}
