/**
 * Approve, reject and back to pending of a gathering's candidates -- TagPup's grid of a gathering (gathering-decide.js;
 * docs/plans/gather-redesign.md, V2), its head and compare overlay, and the phone's review -- and Keep this one of a near-match
 * stack, over POST /api/gather/decide (docs/SPEC_TAGPUP_GUI.md; tagpup.store.gather.set_status, the one writer of a candidate's status).
 *
 * Every press is a decision, sent one at a time in the order pressed, so rapid clicks on one card end as the last
 * click said and none is lost; a candidate already shown in the status pressed is not sent again. The cards show the
 * status pressed at once, marked saving, until its answer. The server decides: once the last decision is answered the
 * queue is read again, so what is shown is what the gather file holds (another tab's changes too), and one the server
 * did not move and that is not in the status asked (imported, or its import begun: placed in the event folder) is said
 * by name. A decision keeps the gathering it was pressed in: one sent after another gathering is opened still goes to
 * its own.
 *
 * Keep this one asks the stack's members, then approves the one kept and, only once the server has taken it, rejects
 * the others: a refused approve leaves the stack as it was. A part refused, or not answered, stops the parts of its act
 * still to go, and what the server said stays shown: a decision's sentence of success, of a press made before it was
 * shown, is not said over it (gather.js sayGather).
 *
 * Each page keeps its own decisions, `g` (TagPup's state.gatherDecide, the phone's review): `id` the gathering
 * shown, `acts`, `decisions`, `sending`, `wanted`, `unmoved` and `waiting`; what it shows of a candidate is its hook
 * `shown(id)`: { status, name }, or undefined for one not shown.
 */
import { api, failureSaid } from './api.js';

/** The most a read of the queue gives (gather_routes.MOST): the page's one copy, gather.js's too. */
export const READ_MOST = 1000;

/**
 * Each source of a gathering's candidates, the one table of them: its `name` as the owner reads it -- a candidate's card in
 * TagPup's grid and its details (decision-mark.js), its compare overlay (gather-compare.js) and on the phone (mobile-review.js)
 * -- and its `logo`, the one its Select step's card and its candidates' cards show (decision-mark.js sourceLogo): its
 * service's image under common/icons/; the drop link, no service's, has none (sourceLogo draws the sprite's link icon).
 */
export const SOURCE_SAID = Object.freeze({
    drop: Object.freeze({ name: 'the drop link', logo: null }),
    google_picker: Object.freeze({ name: 'Google Photos', logo: 'google-photos.svg' }),
    onedrive: Object.freeze({ name: 'OneDrive', logo: 'onedrive.svg' }),
});

const DECIDED_WORDS = Object.freeze({ approved: 'approved', rejected: 'rejected', pending: 'back to pending' });

function postDecision(path, body) {
    return api.fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
        .then(res => api.answered(res, 'The server did not answer.'));
}

/** The status each candidate of the gathering shown was pressed to and not answered yet (the cards show it). */
function wantedNow(g) {
    g.wanted = new Map();
    for (const each of [...g.sending, ...g.decisions]) {
        if (each.gathering === g.id) each.ids.forEach(id => g.wanted.set(id, each.status));
    }
}

/** Say the candidates the server did not move that are not, as read again, in the status asked. */
function sayUnmoved(g, hooks) {
    const left = g.unmoved.filter(each => each.gathering === g.id && (hooks.shown(each.id) || {}).status !== each.status);
    g.unmoved = [];
    if (left.length) {
        hooks.said(`Not moved: ${left.map(each => (hooks.shown(each.id) || { name: `candidate ${each.id}` }).name).join(', ')}.`
            + ' An imported one, or one whose import has begun, keeps its place.', { problem: true });
    }
}

function sendNext(g, hooks) {
    if (g.sending.length || !g.decisions.length) return;
    const next = g.decisions.shift();
    g.sending.push(next);
    postDecision('/api/gather/decide', { id: next.gathering, candidates: next.ids, status: next.status })
        .then(answer => {
            const unchanged = answer.unchanged || [];
            unchanged.forEach(id => g.unmoved.push({ gathering: next.gathering, id, status: next.status }));
            if (answer.changed && next.gathering === g.id) hooks.said(`${answer.changed} ${DECIDED_WORDS[next.status]}.`, { act: next.act });
            // the act's next part goes next, before later presses, and only once the server took this one whole
            if (next.then && !next.ids.some(id => unchanged.includes(id))) g.decisions.unshift(next.then);
        }, err => hooks.said(failureSaid(err, 'The server did not answer: the decision was not saved.'), { problem: true }))
        .finally(() => {
            g.sending = [];
            wantedNow(g);
            if (g.decisions.length) {
                hooks.drawn();
                sendNext(g, hooks);
                return;
            }
            const waiting = g.waiting;
            g.waiting = [];
            waiting.forEach(resolve => resolve());
            Promise.resolve(hooks.reread()).then(() => sayUnmoved(g, hooks));
        });
}

/**
 * Move the candidates `ids` of the gathering `gathering` (the one shown when left out) to `status`, for the owner's press
 * `act` (gather.js hooks.act; the last when left out). `then`, a decision { gathering, ids, status, act }, is the act's
 * next part: sent once this one is taken, never when it is refused. `hooks`: `said(text, { problem, act })`, `drawn()`
 * (draw the cards again), `reread()` (read the gathering and its queue again: a promise) and `shown(id)`.
 */
export function decideCandidates(g, ids, status, hooks, { gathering = g.id, act = g.acts, then = null } = {}) {
    if (!ids.length) {
        hooks.said('Select the photos first.', { problem: true });
        return;
    }
    const asked = ids.filter(id => gathering !== g.id || (g.wanted.get(id) || (hooks.shown(id) || {}).status) !== status);
    const decision = asked.length ? { gathering, ids: asked, status, act, then } : then;
    if (!decision) return;
    g.decisions.push(decision);
    wantedNow(g);
    hooks.drawn();
    sendNext(g, hooks);
}

/** A promise resolved once every decision pressed has been sent and answered (an import waits for them). */
export function decisionsSent(g) {
    if (!g.sending.length && !g.decisions.length) return Promise.resolve();
    return new Promise(resolve => g.waiting.push(resolve));
}

/** The statuses of a stack's other members a Keep this one rejects: the open ones (a duplicate or a rejected one is left). */
const KEEP_REJECTS = Object.freeze(['pending', 'approved']);

/**
 * Keep this one of a near-match stack, the one rule (the phone's keepOne, TagPup's compare overlay): the member `kept`
 * (its gather file id) approved, then, once the server has taken it, the stack's other `members` that are pending or
 * approved rejected, as one act. `idOf` reads a member's id (a queue's `id`, a TagPup card's `candidate`), `statusOf` the
 * status the page shows of it.
 */
export function keepOfStack(g, kept, members, hooks, { gathering = g.id, idOf = each => each.id, statusOf = each => each.status } = {}) {
    const act = g.acts;
    const others = members.filter(each => idOf(each) !== kept && KEEP_REJECTS.includes(statusOf(each))).map(idOf);
    const rejects = others.length ? { gathering, ids: others, status: 'rejected', act, then: null } : null;
    decideCandidates(g, [kept], 'approved', hooks, { gathering, act, then: rejects });
}

/** Keep `candidate` of its near-match stack, its members read from the server first (keepOfStack). */
export function keepOne(g, candidate, hooks) {
    const gathering = g.id;
    const query = new URLSearchParams({ id: gathering, stack: candidate.stack, limit: READ_MOST });
    return api.fetch(`/api/gather/candidates?${query}`).then(res => api.answered(res, 'The server did not answer.'))
        .then(({ candidates }) => keepOfStack(g, candidate.id, candidates, hooks, { gathering }),
            err => hooks.said(failureSaid(err, 'Could not read the stack: nothing was changed.'), { problem: true }));
}
