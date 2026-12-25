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

/** A line saying there is nothing to show. */
export function none(text) {
    return buildElement('p', { className: 'none', text });
}

function clock(ms) {
    return new Date(ms).toTimeString().slice(0, 8);
}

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
 *  answer is Needs you too), whose last answer stays, marked old, until the next; Now's in the header's line of jobs as well. */
export function pollSaid(section) {
    return (nextAt) => {
        if (nextAt && section === 'now') jobsUnheard(nextAt);
        const since = state.read[section] ? `Not read since ${clock(state.read[section]).slice(0, 5)}` : 'Not read yet';
        for (const part of section === 'jobs' ? ['jobs', 'needs'] : [section]) {
            const line = document.getElementById(`${part}-status`);
            line.closest('section').classList.toggle('old', !!nextAt);
            if (nextAt) sayOld(line, section, `${since}: ${state.refused[section] || 'the server did not answer'}. Asking again at ${clock(nextAt)}.`);
            else sayRead(line);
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
