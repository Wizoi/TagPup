// What the sections share: a section's body, a badge, an empty line, a tree of runs and how an outcome looks (a run's
// link to its lines is the logs' own: runLinks, logs.js). Elements are built from text (web/common/dom.js).
import { buildElement, replaceContent } from './common/dom.js';
import { jobsUnheard } from './common/job-line.js';
import { askAgain } from './common/poll.js';
import { state } from './state.js';

/** Show `children` in `body`, a section's body (none when it is not there). */
export function fill(body, ...children) {
    if (body) replaceContent(body, ...children);
    return body;
}

/** A small label saying how something stands: kind is ok, bad, busy or quiet. */
export function badge(text, kind = 'quiet') {
    return buildElement('span', { className: `badge badge-${kind}`, text });
}

/** A cell of a rowsTable, its column's name kept for a phone, where a row is a block (style.css). */
export function cell(label, ...content) {
    return buildElement('td', { data: { label } }, content);
}

/** A table of `rows` (tr elements) under `columns`; at a phone's width each row a block, its cells named. */
export function rowsTable(columns, rows) {
    return buildElement('div', { className: 'card table-wrap' }, [buildElement('table', { className: 'rows-table' }, [
        buildElement('thead', {}, [buildElement('tr', {}, columns.map(text => buildElement('th', { text })))]),
        buildElement('tbody', {}, rows)])]);
}

/** A line saying there is nothing to show. */
export function none(text) {
    return buildElement('p', { className: 'none', text });
}

function clock(ms) {
    return new Date(ms).toTimeString().slice(0, 8);
}

/** The interval of a section asked when its tab is shown and by Try again alone: the longest a timer takes (24 days). */
export const SHOWN = 2 ** 31 - 1;

/** Say in the heads of `parts` when they were read: they are not asked again until their tab is shown again. */
export function readAt(...parts) {
    for (const part of parts) document.getElementById(`${part}-read`).textContent = `read ${clock(Date.now())}`;
}

/** The parts drawn from a poll's answer, when they are not one of its own name. */
const PARTS = { jobs: ['jobs', 'needs', 'library-jobs'], home: ['doors', 'version'], server: ['server', 'models'] };

/** A section's status line while its poll fails: since when it has not been read, why, when it is asked again, and Try
 *  again. The button stays the same one from ask to ask, so a press keeps its focus. */
function sayOld(line, section, words) {
    if (!line.firstChild) {
        const again = buildElement('button', { className: 'link try-again', text: 'Try again', attrs: { type: 'button' } });
        again.addEventListener('click', () => askAgain(section));
        line.append(buildElement('span'), ' ', again);
    }
    line.firstChild.textContent = words;
}

/** The section answered: its line is empty, the focus its button had on the panel. */
function sayRead(line) {
    if (line.contains(document.activeElement)) line.closest('[role="tabpanel"]').focus();
    line.replaceChildren();
}

/** What the poll `section` says after each ask (web/common/poll.js `said`): in the head of each part drawn from it (the jobs'
 *  answer is Needs you too), whose last answer stays, marked old, until the next; Now's in the header's line of jobs as well.
 *  A section of several answers (Libraries) has a line for each, named by its data-of. `ms` is the poll's interval. */
export function pollSaid(section, ms) {
    return (nextAt) => {
        if (nextAt && section === 'now') jobsUnheard(nextAt);
        const since = state.read[section] ? `Not read since ${clock(state.read[section]).slice(0, 5)}` : 'Not read yet';
        const again = ms === SHOWN ? '' : ` Asking again at ${clock(nextAt)}.`;
        for (const part of PARTS[section] || [section]) {
            const line = document.getElementById(`${part}-status`);
            const of = line.dataset.of ? `${line.dataset.of}: ` : '';
            if (nextAt) sayOld(line, section, `${of}${since}: ${state.refused[section] || 'the server did not answer'}.${again}`);
            else sayRead(line);
            const box = line.closest('section');
            box.classList.toggle('old', [...box.querySelectorAll('.poll-status')].some(each => each.firstChild));
        }
    };
}

/** The load of section `section`, keeping what the server says when it answers that it could not read it. */
export function heeding(section, load) {
    return () => {
        delete state.refused[section];
        return load().then(answer => {
            if (answer && answer.success === false) state.refused[section] = answer.error;
            else if (answer) state.read[section] = Date.now();   // a load that asked nothing (Logs, none followed) read nothing
            return answer;
        });
    };
}

/**
 * Runs as a tree, Now's and Recent runs': a `ul.run-tree` of `nodes` ([{ children }]), each an `li` built from
 * `attributes(node)` holding `lines(node)` and, beneath them, its children's tree.
 */
export function runTree(nodes, lines, attributes) {
    return buildElement('ul', { className: 'run-tree' }, nodes.map(node => buildElement('li', attributes(node), [
        ...lines(node),
        node.children.length ? runTree(node.children, lines, attributes) : null,
    ])));
}

/** How an outcome looks: done is ok, failed and abandoned are bad, running is busy. */
export function outcomeKind(outcome) {
    if (outcome === 'done' || outcome === 'completed' || outcome === 'in step' || outcome === 'applied'
        || outcome === 'moved') return 'ok';
    if (outcome === 'failed' || outcome === 'abandoned' || outcome === 'not in step') return 'bad';
    if (outcome === 'running' || outcome === 'queued' || outcome === 'preparing') return 'busy';
    return 'quiet';
}
