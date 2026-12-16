/**
 * The phone's review queue (docs/plans/event-gathering.md, F7; the routes: docs/SPEC_TAGPUP_GUI.md, `/api/gather`): an
 * admin's tab, Review. With no place it lists the library's gatherings not finished (GET /api/gather), newest first,
 * each with how many wait (a finished one's held files are let go: nothing of it can be reviewed); one opened is the screen's place (`{gathering}`), a step of history, so Back returns to the list. The open
 * gathering shows one candidate at a time over the whole screen, the bar of tabs put away (mobile-tabs.js): who sent it
 * and from where, when it was taken, the out-of-window and compressed-copy marks, and how many wait (the server's
 * `total` of pending, less what the page decided since). A swipe left to right or Keep approves it, right to left or
 * Turn down rejects it; Undo takes back the last decision. A candidate in a stack shows the stack's members (GET
 * `stack=`), each with Keep this one: that one approved, the others still pending turned down, one act.
 *
 * What is decided leaves the queue at once and is sent by mobile-review-sends.js, which says what is on its way, refused
 * or waiting for the network. The queue is read 50 at a time from the start of what is pending (what was decided has
 * left it; what is on its way is passed over), again when 3 or fewer are left to show, and again (recounted) each time
 * Review is shown on the open gathering. A read for more that fails is said with Try again and is not asked again by
 * itself (`readFailed`) until Try again or a decision the server accepts. A reply is drawn only while the screen still
 * shows the gathering it was asked for (stillShown): one opened, Back, and another opened draws the second. A swipe the
 * phone breaks off (locked, a call) is a pointercancel and decides nothing (web/common/swipe.js).
 *
 * Keep and Turn down are held from a decision until the next card has been drawn (one animation frame), so a double tap
 * decides one card. A decision or undo refused reads the gathering again (REVIEW_REFUSED): finished meanwhile on the
 * desktop, the screen says so, shows no candidate and holds its controls.
 *
 * The card's picture is asked through mobile-review-picture.js alone (F5's /api/gather/picture).
 */
import { api, failureSaid } from './common/api.js';
import { askNewest } from './common/newest-ask.js';
import { buildElement, replaceContent } from './common/dom.js';
import { enableSwipeNavigation } from './common/swipe.js';
import { fileSizeSaid, several } from './format.js';
import { state } from './mobile-state.js';
import { openScreen, stillShown } from './mobile-screens.js';
import { candidatePicture, pictureShown } from './mobile-review-picture.js';
import { REVIEW_CHANGED, REVIEW_REFUSED, decide, decidedIds, lastAct, sendingSaid, undoLast, wireReviewSends } from './mobile-review-sends.js';

/** How many candidates one read of the queue asks for, and how few left to show asks for more. */
export const REVIEW_PAGE = 50;
const READ_MORE_AT = 3;

/** Where each source's candidates came from, as the card says it. */
const FROM = { drop: 'the drop link', google_picker: 'Google Photos', onedrive: 'OneDrive', takeout: 'a Google Takeout' };

const reviewEl = (id) => document.getElementById(id);

function reviewSay(text, problem = false) {
    reviewEl('review-said').classList.toggle('problem', problem);
    reviewEl('review-said').textContent = text;
    reviewEl('review-retry').classList.toggle('hidden', !problem);
}

/** Ask `reading` as the newest ask of the screen: `draw(reply)` only while Review still shows the place asked. */
const askReview = (reading, draw, failed, onFail = null) => askNewest(state.review, reading,
    (reply) => { reviewSay(''); draw(reply); },
    (err) => { if (onFail) onFail(); reviewSay(failureSaid(err, failed), true); }, stillShown());

const readJson = (path, failed) => api.fetch(path).then(res => api.answered(res, failed));

/** The gathering's name: its folder's, or a backfill's. */
const gatheringName = (gathering) => gathering.folder_name || 'Takeout backfill';

/** How many wait in the open gathering: the server's pending, less what the page decided since it said so. */
export const waitingCount = () => Math.max(0, state.review.total - state.review.moved);

// ---- the list of gatherings ----

function drawList(reply) {
    const tiles = reply.gatherings.filter(gathering => !gathering.finished_at).map((gathering) => {
        const tile = buildElement('button', { className: 'today-tile review-gathering', attrs: { type: 'button' } }, [
            buildElement('span', { className: 'today-tile-words' }, [
                buildElement('b', { text: gatheringName(gathering) }),
                buildElement('span', { text: `${gathering.counts.pending.toLocaleString()} to review` })])]);
        tile.addEventListener('click', () => openScreen('review', { gathering: gathering.id }));
        return tile;
    });
    replaceContent(reviewEl('review-list'), ...tiles);
    if (!tiles.length) reviewSay('No gathering to review in this library: start one on the desktop.');
}

// ---- the open gathering ----

/** A reply of the pending queue landed: what is not decided on the page joins the queue; the count is the server's. */
function queueLanded(reply) {
    const decided = decidedIds();
    const review = state.review;
    const held = new Set(review.queue.map(c => c.id));
    review.queue.push(...reply.candidates.filter(c => !decided.has(c.id) && !held.has(c.id)));
    review.total = reply.total - reply.candidates.filter(c => decided.has(c.id)).length;
    review.moved = 0;
}

/** Read the queue from the start of what is pending (`first`: with the gathering's own read, for its name and zone). */
function readQueue(first = false) {
    const id = state.review.gathering;
    const failed = 'The gathering could not be read: the server did not answer.';
    // Those on their way are still pending at the server: asked for beyond the page, and passed over.
    const out = state.review.outbox.reduce((n, entry) => n + (entry.part ? entry.part.candidates.length : 0), 0);
    const limit = Math.min(1000, REVIEW_PAGE + out);
    const queue = readJson(`/api/gather/candidates?id=${id}&status=pending&limit=${limit}`, failed);
    const reading = first ? Promise.all([readJson(`/api/gather/one?id=${id}`, failed), queue]) : queue.then(q => [null, q]);
    state.review.reading = true;
    state.review.readFailed = false;
    return askReview(reading, ([one, reply]) => {
        if (one) state.review.open = one.gathering;
        // Finished since the list was read (on the desktop): its pending candidates' files are gone, none is shown.
        const finished = isFinished();
        state.review.full = !finished && reply.candidates.length >= limit;
        queueLanded(finished ? { ...reply, candidates: [], total: 0 } : reply);
    }, failed, () => { state.review.readFailed = true; }).finally(() => {
        state.review.reading = false;
        drawReview();
    });
}

/** When the candidate was taken, in the gathering's zone: "Nov 22, 2026, 10:00 AM"; undated, said so. */
function takenSaid(candidate) {
    if (!candidate.taken_at) return 'No date taken';
    const zone = state.review.open ? state.review.open.zone : undefined;
    return new Intl.DateTimeFormat('en-US', { dateStyle: 'medium', timeStyle: 'short', timeZone: zone })
        .format(new Date(candidate.taken_at));
}

/** The card of `candidate`: its name, its sender and source, when taken, its size, and its marks. */
function cardOf(candidate) {
    const size = [candidate.width && candidate.height ? `${candidate.width} × ${candidate.height}` : '', fileSizeSaid(candidate.size)]
        .filter(Boolean).join(' · ');
    const marks = [
        candidate.kind === 'video' ? 'Video' : '',
        candidate.out_of_window ? "Taken outside the event's dates" : '',
        candidate.compressed ? 'A compressed copy' : '',
    ].filter(Boolean).map(text => buildElement('span', { className: 'review-mark', text }));
    return [
        candidatePicture(candidate),
        buildElement('b', { className: 'review-name', text: candidate.original_name }),
        buildElement('span', { className: 'review-who', text: `Sent by ${candidate.contributor}, from ${FROM[candidate.source] || candidate.source}` }),
        buildElement('span', { text: takenSaid(candidate) }),
        buildElement('span', { text: size }),
        buildElement('span', { className: 'review-marks' }, marks),
    ];
}

/** Is the open gathering finished (on the desktop), as last read: nothing of it can be reviewed. */
const isFinished = () => Boolean(state.review.open && state.review.open.finished_at);

/** The candidate shown: the first of the queue, or null; none of a finished gathering. */
const shownCandidate = () => (isFinished() ? null : state.review.queue[0] || null);

/** Read the stack of the candidate shown, once a stack, while it is still the one shown. */
function readStack(candidate) {
    const review = state.review;
    if (review.stack && review.stack.top === candidate.stack) return;
    review.stack = { top: candidate.stack, members: null };
    const asked = review.stack;
    readJson(`/api/gather/candidates?id=${review.gathering}&stack=${candidate.stack}`, '').then((reply) => {
        if (review.stack !== asked) return;
        asked.members = reply.candidates;
        drawReview();
    }, () => {
        if (review.stack === asked) review.stack = null;   // read again when it is shown again
    });
}

/** The members of the stack shown, each with Keep this one; nothing for a candidate in none. */
function drawStack(candidate) {
    const box = reviewEl('review-stack');
    const members = candidate && candidate.stack !== null && state.review.stack && state.review.stack.members;
    box.classList.toggle('hidden', !members);
    if (!members) return replaceContent(box);
    const decided = decidedIds();
    const open = members.filter(m => m.status === 'pending' && !decided.has(m.id));
    const rows = open.map((member) => {
        const keep = buildElement('button', { className: 'today-chip review-keep-one', text: 'Keep this one', attrs: { type: 'button' } });
        keep.addEventListener('click', () => keepOne(member, open));
        return buildElement('div', { className: 'review-member' }, [
            buildElement('span', { text: `${member.original_name} · ${fileSizeSaid(member.size)} · ${member.contributor}` }), keep]);
    });
    return replaceContent(box, buildElement('b', { text: `A stack of ${several(members.length, 'photo')}: keep one` }), ...rows);
}

/** Keep `member` of the stack: it approved, the stack's other pending members turned down, as one act. */
function keepOne(member, open) {
    const others = open.filter(m => m.id !== member.id);
    const parts = [{ status: 'approved', candidates: [member] }];
    if (others.length) parts.push({ status: 'rejected', candidates: others });
    decide(state.review.gathering, parts, `Kept ${member.original_name} of its stack`);
}

/** Approve or turn down the candidate shown. */
function decideShown(status) {
    const candidate = shownCandidate();
    if (!candidate) return;
    decide(state.review.gathering, [{ status, candidates: [candidate] }],
        `${status === 'approved' ? 'Kept' : 'Turned down'} ${candidate.original_name}`);
}

/** The screen as the state holds it: the list, or the open gathering's candidate, count, stack and what is on its way. */
export function drawReview() {
    if (state.screen !== 'review') return;
    const review = state.review;
    const opened = review.gathering !== null;
    reviewEl('review-list').classList.toggle('hidden', opened);
    reviewEl('review-queue').classList.toggle('hidden', !opened);
    if (!opened) return;
    const candidate = shownCandidate();
    const waiting = isFinished() ? 0 : waitingCount();
    reviewEl('review-heading').textContent = review.open ? gatheringName(review.open) : 'Review';
    reviewEl('review-count').textContent = review.open ? `${waiting.toLocaleString()} to review` : '';
    const card = reviewEl('review-card');
    card.classList.toggle('hidden', !candidate);
    card.classList.toggle('review-outside', Boolean(candidate && candidate.out_of_window));
    replaceContent(card, ...(candidate ? cardOf(candidate) : []));
    if (candidate) pictureShown();
    reviewEl('review-keep').disabled = !candidate || review.held;
    reviewEl('review-reject').disabled = !candidate || review.held;
    const last = isFinished() ? null : lastAct();
    reviewEl('review-undo').disabled = !last;
    reviewEl('review-undo').textContent = last ? `Undo: ${last.label}` : 'Undo';
    reviewEl('review-sending').textContent = sendingSaid();
    if (candidate && candidate.stack !== null) readStack(candidate);
    drawStack(candidate);
    if (review.open && !reviewEl('review-said').classList.contains('problem')) {
        const name = gatheringName(review.open);
        const nothing = review.open.finished_at ? `${name} is finished: nothing more to review.` : `Nothing left to review in ${name}.`;
        reviewSay(candidate || review.reading || waiting ? '' : nothing);
    }
    // A full page read last, and few left to show: the next ones, from the start of what is still pending.
    if (review.open && !review.reading && !review.readFailed && review.full && review.queue.length <= READ_MORE_AT) readQueue();
}

/** Review shown, by a tap, Back or a reload: the list read afresh, or the gathering of its place opened. */
export function showReview() {
    const review = state.review;
    const id = state.place && Number.isInteger(state.place.gathering) ? state.place.gathering : null;
    reviewSay('');
    if (id !== review.gathering) {
        Object.assign(review, { gathering: id, open: null, queue: [], total: 0, moved: 0, stack: null, full: false });
    }
    drawReview();
    if (id === null) {
        replaceContent(reviewEl('review-list'));
        return askReview(readJson('/api/gather', ''), drawList, 'The gatherings could not be read: the server did not answer.');
    }
    // Shown again on the open gathering: read again, so the count is the server's and what was refused meanwhile is there.
    return readQueue(!review.open);
}

/** A decision or undo of `gathering` refused: the gathering read again, to show it finished when it is. */
function readAfterRefusal(event) {
    const id = event.detail.gathering;
    if (state.review.gathering !== id) return;
    // Its own failure is not said: the refusal's sentence is, and Review shown again reads the gathering afresh.
    readJson(`/api/gather/one?id=${id}`, '').then((one) => {
        if (state.review.gathering !== id) return;
        state.review.open = one.gathering;
        drawReview();
    }, () => {});
}

/** Decide the candidate shown by Keep or Turn down: held from a decision until the next card has been drawn. */
function decideByButton(status) {
    const review = state.review;
    if (review.held) return;
    review.held = true;
    decideShown(status);
    requestAnimationFrame(() => {
        review.held = false;
        drawReview();
    });
}

/** Wire the screen: Keep, Turn down, Undo, a swipe on the card, Try again. */
export function wireReview() {
    wireReviewSends();
    document.addEventListener(REVIEW_CHANGED, drawReview);
    document.addEventListener(REVIEW_REFUSED, readAfterRefusal);
    reviewEl('review-keep').addEventListener('click', () => decideByButton('approved'));
    reviewEl('review-reject').addEventListener('click', () => decideByButton('rejected'));
    reviewEl('review-undo').addEventListener('click', undoLast);
    reviewEl('review-retry').addEventListener('click', () => {
        state.review.open = null;
        showReview();
    });
    enableSwipeNavigation(reviewEl('review-card'), step => decideShown(step < 0 ? 'approved' : 'rejected'));
}
