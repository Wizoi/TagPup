// Recent runs: what ran in every library -- recurring jobs, syncs, the indexer, the server's updates -- newest first, as
// trees in Now's look (a `ul.run-tree`): a run under the entry whose `id` is its row's `parent`, or whose `run` is among
// its `syncs` (a folder sync's index); a sync the `sync` job ran is one entry already (the server pairs them,
// tagpup.services.activity). The reply (/api/activity/timeline) holds the journal's changes too, which are History's: they are
// left out here. Each line says what ran, where, how it ended in a word and why it failed, how long it took, its counts and its
// logs; a library whose runs could not be read says so. More reads further back.
import { api } from './common/api.js';
import { buildElement } from './common/dom.js';
import { state } from './state.js';
import { answerOf, askAgain } from './common/poll.js';
import { ago, counts, duration } from './format.js';
import { badge, fill, none, outcomeKind, runTree } from './view.js';
import { runLinks } from './logs.js';

/** How many more things done More asks for, runs and changes alike. */
const MORE = 50;

/** Read what was done, as far back as it has been asked, and show its runs. */
export function loadRuns() {
    return answerOf(api.site.json(`/api/activity/timeline?limit=${state.runs.limit}`)).then(data => {
        if (!data || data.success === false) return data;
        state.runs.entries = (data.entries || []).filter(entry => entry.kind !== 'change');
        state.runs.more = !!data.more;
        state.runs.unreadable = data.unreadable || [];
        renderRuns();
        return data;
    });
}

/** More: read further back, by the runs' own poll (a read in flight of fewer is not drawn over More's). */
function readMore() {
    state.runs.limit += MORE;
    return askAgain('runs');
}

const known = value => value !== null && value !== undefined;

/** The entries as trees: [{ entry, children }], newest first at each level. */
function treeOf(entries) {
    const nodes = entries.map(entry => ({ entry, children: [] }));
    const byId = new Map();
    const byRun = new Map();
    for (const node of nodes) {
        const { entry } = node;
        if (known(entry.id)) byId.set(`${entry.library}|${entry.id}`, node);
        if (entry.run) byRun.set(entry.run, node);
    }
    const roots = [];
    for (const node of nodes) {
        const { entry } = node;
        const parent = (known(entry.parent) && byId.get(`${entry.library}|${entry.parent}`))
            || (entry.syncs || []).map(tag => byRun.get(tag)).find(Boolean) || null;
        (parent && parent !== node ? parent.children : roots).push(node);
    }
    return roots;
}

/** One entry's line: when, what ran, the library, how it ended, why it failed, how long, its counts and its logs. */
function entryLine({ entry }) {
    const said = counts(entry.counts);
    return [buildElement('div', { className: 'activity run-line' }, [
        buildElement('span', { className: 'when detail', text: entry.time || '', title: ago(entry.time) }),
        buildElement('span', { className: 'what', text: entry.what || entry.kind }),
        buildElement('span', { className: 'detail library', text: entry.library || '' }),
        entry.outcome ? badge(entry.outcome, outcomeKind(entry.outcome)) : null,
        entry.error ? buildElement('span', { className: 'error', text: entry.error }) : null,
        known(entry.seconds) ? buildElement('span', { className: 'detail took', text: `took ${duration(entry.seconds)}` }) : null,
        said ? buildElement('span', { className: 'detail counts', text: said }) : null,
        ...runLinks(entry.run, entry.logs, { title: `${entry.what || entry.kind}, ${entry.library}`,
                                             outcome: entry.outcome || (entry.finished ? 'done' : null) }),
    ])];
}

/** A library whose runs could not be read: a line saying so, first. */
function unreadableLine({ library, error }) {
    return buildElement('li', { className: 'entry unreadable', data: { library } }, [
        buildElement('div', { className: 'activity unreadable' }, [
            badge('unreadable', 'bad'),
            buildElement('span', { className: 'what', text: library }),
            buildElement('span', { className: 'error', text: `Could not read what ran in this library: ${error}` }),
        ])]);
}

/** Show what state.runs holds. */
function renderRuns() {
    const { entries, unreadable, more, limit } = state.runs;
    const tree = runTree(treeOf(entries), entryLine,
                         ({ entry }) => ({ className: `entry kind-${entry.kind}`, data: { kind: entry.kind, library: entry.library } }));
    tree.prepend(...unreadable.map(unreadableLine));
    const nothing = more ? `No run among the last ${limit} things done.` : 'Nothing has run yet.';
    fill(document.getElementById('runs-body'), entries.length || unreadable.length ? tree : none(nothing));
    document.getElementById('runs-more').disabled = !more;
}

/** More's listener. */
export function wireRuns() {
    document.getElementById('runs-more').addEventListener('click', () => readMore());
}
