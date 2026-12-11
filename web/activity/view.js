// What the sections share: a section's body, a badge, an empty line, a tree of runs and how an outcome looks (a run's
// link to its lines is the logs' own: runLinks, logs.js). Elements are built from text (web/common/dom.js).
import { buildElement, replaceContent } from './common/dom.js';
import { jobsUnheard } from './common/job-line.js';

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

/** What section `section` says while its poll fails (web/common/poll.js `said`; '' once it answered): Now's in the top
 *  line (the page's pulse; now.js writes "Updated" there when it answers), any other's under its heading. */
export function pollSaid(section) {
    return (nextAt) => {
        if (section === 'now') {
            if (nextAt) jobsUnheard(nextAt);
            if (nextAt) document.getElementById('updated').textContent = `The server did not answer; asking again at ${clock(nextAt)}.`;
            return;
        }
        const line = document.getElementById(`${section}-status`);
        const title = document.getElementById(`${section}-title`);
        if (line) line.textContent = nextAt ? `${title ? title.textContent : section} could not be refreshed; asking again at ${clock(nextAt)}.` : '';
    };
}

/**
 * Runs as a tree, Now's and What happened's: a `ul.run-tree` of `nodes` ([{ children }]), each an `li` built from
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
