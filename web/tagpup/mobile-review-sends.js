/**
 * The phone's review queue's decisions (docs/plans/event-gathering.md, F7; the route: docs/SPEC_TAGPUP_GUI.md,
 * `/api/gather/decide`). A Keep, a Turn down or a stack's Keep this one is an act: its candidates leave the queue at
 * once and each of its parts (one status, its candidates) is sent at once, in the order made, one request at a time, and
 * said as on its way until the server answers. The server is the one record: a decision never sent leaves its candidate
 * pending there, so a page that went before it was sent (a phone locked and its tab let go) shows it again next time.
 *
 * - A part the server refuses with its sentence (a gathering gone, a server error) is undone on the page: its candidates
 *   back at the front of the queue, the sentence said.
 * - A part answered with candidates `unchanged` reads each again (`stack=<id>` lists a candidate with its stack): one
 *   now as asked was decided already (a part sent again after the network failed); one filed into the event folder, or
 *   being filed, or gone, is refused, said, and stays as the server holds it.
 * - A part that finds no network (the phone offline, a tunnel) stays first in line, said as waiting, and is sent again
 *   when the phone is back online, when the page is shown again, or after RETRY_MS. Sending it twice changes nothing.
 * - Undo takes back the gathering's last act: parts not sent yet are simply not sent; the rest are put back to pending,
 *   in line after them. A turn-down whose reply said its held file was let go (`released`) cannot be put back: a
 *   pending candidate with no file could never be imported, so it is said and stays turned down. One whose sending was
 *   only confirmed by a read again (its reply lost) is held to have let its file go.
 *
 * What it draws is the screen's (mobile-review.js), told by REVIEW_CHANGED on the document after each change.
 */
import { api, failureSaid } from './common/api.js';
import { state } from './mobile-state.js';
import { toast } from './mobile-edit.js';

/** How long a decision that found no network waits before it is sent again. */
export const RETRY_MS = 5000;

/** The event the screen draws again on: the queue, or what is on its way, changed. */
export const REVIEW_CHANGED = 'tagpup:review-changed';

const redrawReview = () => document.dispatchEvent(new CustomEvent(REVIEW_CHANGED));

const NO_ANSWER = 'The decision could not be sent: the server did not answer.';

/** Is the gathering `id` the one open on the screen now? */
const openNow = (id) => state.screen === 'review' && state.review.gathering === id;

/** Put `candidates` back at the front of the open queue, in their order, each once; the count follows. */
function putBack(act, candidates) {
    if (!openNow(act.gathering)) return;
    const queue = state.review.queue;
    const back = candidates.filter(c => !queue.some(q => q.id === c.id));
    queue.unshift(...back);
    state.review.moved -= back.length;
}

/** Take `candidates` out of the open queue (they stay as the server holds them); the count follows. */
function takeOut(act, candidates) {
    if (!openNow(act.gathering)) return;
    const ids = new Set(candidates.map(c => c.id));
    const before = state.review.queue.length;
    state.review.queue = state.review.queue.filter(c => !ids.has(c.id));
    state.review.moved += before - state.review.queue.length;
}

/** The candidates the page holds as decided and not taken back: a reply of the queue lists them only until they land. */
export function decidedIds() {
    const ids = new Set();
    for (const act of state.review.acts) {
        if (act.undone) continue;
        for (const part of act.parts) {
            if (part.sent === 'failed') continue;
            for (const c of part.candidates) if (!part.refused.includes(c.id)) ids.add(c.id);
        }
    }
    return ids;
}

/**
 * Decide: `parts` ([{status, candidates}]) of the gathering `gathering`, said as `label` ("Kept IMG_0001.jpg"). The
 * candidates leave the queue now; each part is sent in turn.
 */
export function decide(gathering, parts, label) {
    const act = { gathering, label, undone: false, parts: parts.map(p => ({ ...p, sent: 'queued', released: 0, refused: [] })) };
    state.review.acts.push(act);
    for (const part of act.parts) {
        takeOut(act, part.candidates);
        state.review.outbox.push({ act, part });
    }
    sendNext();
    redrawReview();
}

/** The open gathering's last act not taken back, or null: what Undo takes back. */
export function lastAct() {
    const acts = state.review.acts;
    for (let i = acts.length - 1; i >= 0; i--) {
        const act = acts[i];
        if (act.gathering === state.review.gathering && !act.undone && act.parts.some(p => p.sent !== 'failed')) return act;
    }
    return null;
}

/** Are the turned-down candidates of `part` past bringing back: their held file let go? */
const letGo = (part) => part.status === 'rejected' && part.released > 0;

/** The sentence for candidates that cannot be put back to pending. */
const lostSaid = (part) => (part.candidates.length === 1
    ? `${part.candidates[0].original_name} stays turned down: its file was let go when it was turned down.`
    : `${part.candidates.length} stay turned down: their files were let go when they were turned down.`);

/** Undo the open gathering's last act. */
export function undoLast() {
    const act = lastAct();
    if (!act) return;
    act.undone = true;
    let sentAny = false;
    for (const part of act.parts) {
        if (part.sent === 'failed') continue;
        if (part.sent === 'queued') {
            state.review.outbox = state.review.outbox.filter(entry => entry.part !== part);
            part.sent = 'dropped';
        } else if (letGo(part)) {
            toast(lostSaid(part));
            continue;
        } else {
            sentAny = true;
        }
        putBack(act, part.candidates.filter(c => !part.refused.includes(c.id)));
    }
    if (sentAny) state.review.outbox.push({ act, undo: true });
    sendNext();
    redrawReview();
}

/** Read the candidate `id` of `gathering` again, as the server holds it now; null when it is not there. */
async function readAgain(gathering, id) {
    const res = await api.fetch(`/api/gather/candidates?id=${gathering}&stack=${id}`);
    const reply = await api.answered(res, NO_ANSWER);
    return reply.candidates.find(c => c.id === id) || null;
}

/** Why `candidate`, now as `now` holds it (or null: gone), was not moved. */
function refusedSaid(candidate, now) {
    const name = candidate.original_name;
    if (!now) return `${name} is no longer in this gathering.`;
    if (now.status === 'imported' || now.status === 'approved') {
        return `${name} was filed into the event folder, or is being filed: it stays as it is.`;
    }
    return `${name} was not changed: it is ${now.status} now.`;
}

/**
 * The candidates of `candidates` the server left as they were (`unchanged`), read again: those now `status` were moved
 * already; the rest are refused, said once each. The refused, as [candidate, now].
 */
async function refusedOf(gathering, candidates, unchanged, status) {
    const refused = [];
    for (const candidate of candidates.filter(c => unchanged.includes(c.id))) {
        const now = await readAgain(gathering, candidate.id);
        if (now && now.status === status) continue;
        refused.push([candidate, now]);
    }
    return refused;
}

/** POST the decision `status` for `candidates` of `gathering`: the reply, or a rejection (`said` the server's sentence). */
async function sendDecision(gathering, candidates, status) {
    const res = await api.fetch('/api/gather/decide', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, keepalive: true,
        body: JSON.stringify({ id: gathering, candidates: candidates.map(c => c.id), status }),
    });
    return api.answered(res, NO_ANSWER);
}

/** Send a part of an act; refused candidates said and left as the server holds them. */
async function sendPart({ act, part }) {
    const reply = await sendDecision(act.gathering, part.candidates, part.status);
    const unchanged = reply.unchanged || [];
    part.released = reply.released || 0;
    const refused = await refusedOf(act.gathering, part.candidates, unchanged, part.status);
    // A part moved already when sent (its first sending's reply lost): whether its file was let go is not known.
    if (unchanged.length > refused.length && part.status === 'rejected') part.released = Math.max(part.released, 1);
    part.refused = refused.map(([c]) => c.id);
    for (const [candidate, now] of refused) toast(refusedSaid(candidate, now));
}

/** Send an undo: what the act moved and can come back, put back to pending. */
async function sendUndo({ act }) {
    const back = [];
    for (const part of act.parts) {
        if (part.sent !== 'done') continue;
        const moved = part.candidates.filter(c => !part.refused.includes(c.id));
        if (letGo(part)) {
            takeOut(act, moved);
            toast(lostSaid(part));
        } else {
            back.push(...moved);
        }
    }
    if (!back.length) return;
    const reply = await sendDecision(act.gathering, back, 'pending');
    const refused = await refusedOf(act.gathering, back, reply.unchanged || [], 'pending');
    takeOut(act, refused.map(([c]) => c));
    for (const [candidate, now] of refused) toast(refusedSaid(candidate, now));
}

/** Did `err` find no network (a fetch that never reached the server), not a refusal? */
const noNetwork = (err) => Boolean(err) && !err.said && err.name === 'TypeError';

/** The next decision in line, sent: one at a time, in the order made. */
function sendNext() {
    const review = state.review;
    if (review.sending || !review.outbox.length) return;
    const entry = review.outbox[0];
    review.sending = entry;
    if (entry.part) entry.part.sent = 'out';
    redrawReview();
    (entry.undo ? sendUndo(entry) : sendPart(entry)).then(() => {
        review.outbox.shift();
        review.waiting = false;
        if (entry.part) entry.part.sent = 'done';
    }, (err) => {
        if (noNetwork(err)) {
            review.waiting = true;
            clearTimeout(review.retry);
            review.retry = setTimeout(sendAgain, RETRY_MS);
            return;
        }
        review.outbox.shift();
        review.waiting = false;
        if (entry.part) {
            entry.part.sent = 'failed';
            if (!entry.act.undone) putBack(entry.act, entry.part.candidates);
        }
        toast(failureSaid(err, NO_ANSWER));
    }).finally(() => {
        review.sending = null;
        redrawReview();
        if (!review.waiting) sendNext();
    });
}

/** A decision waiting for the network, sent again now. */
function sendAgain() {
    const review = state.review;
    clearTimeout(review.retry);
    if (!review.waiting || review.sending) return;
    review.waiting = false;
    sendNext();
}

/** What is on its way, said: nothing, how many are sent, or how many wait for the network. */
export function sendingSaid() {
    const review = state.review;
    const count = review.outbox.length;
    if (!count) return '';
    if (review.waiting) return `No network: ${count === 1 ? '1 decision waits' : `${count} decisions wait`} to be sent.`;
    return count === 1 ? 'Sending 1 decision...' : `Sending ${count} decisions...`;
}

/** Wire the decisions: back online, or the page shown again, what waits is sent. */
export function wireReviewSends() {
    window.addEventListener('online', sendAgain);
    document.addEventListener('visibilitychange', () => {
        if (document.visibilityState === 'visible') sendAgain();
    });
}
