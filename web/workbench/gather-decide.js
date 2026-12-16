/**
 * Approve, reject and back to pending in the Gather view (gather.js), and Keep this one of a near-match stack, over POST
 * /api/gather/decide (docs/SPEC_TAGPUP_GUI.md; tagpup.store.gather.set_status, the one writer of a candidate's status).
 *
 * Every press is a decision, sent one at a time in the order pressed, so rapid clicks on one card end as the last
 * click said and none is lost; a candidate already shown in the status pressed is not sent again. The cards show the
 * status pressed at once, marked saving, until its answer. The server decides: once the last decision is answered the
 * queue is read again, so what is shown is what the gather file holds (another tab's changes too), and one the server
 * did not move and that is not in the status asked (imported, or its import begun: placed in the event folder) is said
 * by name. A decision keeps the gathering it was pressed in: one sent after another gathering is opened still goes to
 * its own.
 *
 * Keep this one asks the stack's members, then rejects the others before it approves the one kept: cut off between the
 * two, nothing of the stack is left approved twice.
 */
import { api, failureSaid } from './common/api.js';
import { state } from './state.js';

const DECIDED_WORDS = Object.freeze({ approved: 'approved', rejected: 'rejected', pending: 'back to pending' });

function postDecision(path, body) {
    return api.fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
        .then(res => api.answered(res, 'The server did not answer.'));
}

const shownCandidate = id => state.gather.candidates.find(each => each.id === id);

/** The status each candidate of the gathering shown was pressed to and not answered yet (the cards show it). */
function wantedNow() {
    const g = state.gather;
    g.wanted = new Map();
    for (const each of [...g.sending, ...g.decisions]) {
        if (each.gathering === g.id) each.ids.forEach(id => g.wanted.set(id, each.status));
    }
}

/** Say the candidates the server did not move that are not, as read again, in the status asked. */
function sayUnmoved(hooks) {
    const g = state.gather;
    const left = g.unmoved.filter(each => each.gathering === g.id && (shownCandidate(each.id) || {}).status !== each.status);
    g.unmoved = [];
    if (left.length) {
        hooks.said(`Not moved: ${left.map(each => (shownCandidate(each.id) || { original_name: `candidate ${each.id}` }).original_name).join(', ')}.`
            + ' An imported one, or one whose import has begun, keeps its place.');
    }
}

function sendNext(hooks) {
    const g = state.gather;
    if (g.sending.length || !g.decisions.length) return;
    const next = g.decisions.shift();
    g.sending.push(next);
    postDecision('/api/gather/decide', { id: next.gathering, candidates: next.ids, status: next.status })
        .then(answer => {
            (answer.unchanged || []).forEach(id => g.unmoved.push({ gathering: next.gathering, id, status: next.status }));
            if (answer.changed && next.gathering === g.id) hooks.said(`${answer.changed} ${DECIDED_WORDS[next.status]}.`);
        }, err => hooks.said(failureSaid(err, 'The server did not answer: the decision was not saved.')))
        .finally(() => {
            g.sending = [];
            wantedNow();
            if (g.decisions.length) {
                hooks.drawn();
                sendNext(hooks);
                return;
            }
            Promise.resolve(hooks.reread()).then(() => sayUnmoved(hooks));
        });
}

/**
 * Move the candidates `ids` of the gathering `gathering` (the one shown when left out) to `status`. `hooks`:
 * `said(text)`, `drawn()` (draw the cards again) and `reread()` (read the gathering and its queue again: a promise).
 */
export function decide(ids, status, hooks, gathering = state.gather.id) {
    const g = state.gather;
    const asked = ids.filter(id => gathering !== g.id || (g.wanted.get(id) || (shownCandidate(id) || {}).status) !== status);
    if (!ids.length) {
        hooks.said('Select the photos first.');
        return;
    }
    if (!asked.length) return;
    g.decisions.push({ gathering, ids: asked, status });
    wantedNow();
    hooks.drawn();
    sendNext(hooks);
}

/** Keep `candidate` of its near-match stack: the stack's other members rejected, then it approved. */
export function keepOne(candidate, hooks) {
    const gathering = state.gather.id;
    const query = new URLSearchParams({ id: gathering, stack: candidate.stack, limit: 1000 });
    return api.fetch(`/api/gather/candidates?${query}`).then(res => api.answered(res, 'The server did not answer.'))
        .then(({ candidates }) => {
            const others = candidates.filter(each => each.id !== candidate.id
                && (each.status === 'pending' || each.status === 'approved')).map(each => each.id);
            if (others.length) decide(others, 'rejected', hooks, gathering);
            decide([candidate.id], 'approved', hooks, gathering);
        }, err => hooks.said(failureSaid(err, 'Could not read the stack: nothing was changed.')));
}
