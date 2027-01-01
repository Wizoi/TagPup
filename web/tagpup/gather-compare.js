/**
 * A gathering's near matches compared, one pair at a time, over its grid (docs/plans/gather-redesign.md, V3; the canvas's
 * Compare): opened from the Near matches chip or a stacked card's mark (gathering-decide.js). The pairs are the gathering's
 * near matches as the server lists them (GET /api/library/ids, aside near, then their cards), paired by the one stack rule
 * (common/gather-stacks.js stacked: the larger original first, the suggested keep). Each pair shows its frames large with
 * only the fields that differ; ← and → choose a frame, K keeps it and rejects the others still open (the one rule of Keep
 * this one: common/gather-decide.js keepOfStack), X rejects it, B keeps them all,
 * a click on a frame switches it between kept and rejected, Esc gives the grid back, Next pair goes on.
 *
 * Every press goes through the gatherings' one sender (common/gather-decide.js: in the order pressed, the last press
 * winning, none lost; a frame shows the press, marked saving, until it is answered), and keeps its gathering. Once the last
 * is answered the grid is read again and so are the pairs' cards: a frame decided or saved in another tab meanwhile shows as
 * the server holds it (a saved one settled, pressing nothing). The overlay keeps its gathering: another opened closes it.
 */
import { api, failureSaid } from './common/api.js';
import { buildElement, replaceContent } from './common/dom.js';
import { holdFocus, releaseFocus } from './common/dialog.js';
import { SOURCE_SAID, decideCandidates, decisionsSent, keepOfStack } from './common/gather-decide.js';
import { stacked } from './common/gather-stacks.js';
import { TAKEN_DIGITS } from './common/photo-write.js';
import { state } from './state.js';
import { BATCH, idsRequest } from './library-source.js';
import { cardsWhose, isCandidate } from './gathering-view.js';
import { DECISION_SAID, glyphOf, sentSaid } from './decision-mark.js';
import { sizeSaid } from './common/sizes.js';
import { clockSaid } from './format.js';

const NO_ANSWER = 'The server did not answer.';

/** The cards of the gathering's candidates `ids` (their ids negated), asked a batch at a time. */
function frameCards(gathering, ids) {
    const asks = [];
    for (let at = 0; at < ids.length; at += BATCH) {
        asks.push(api.fetch(`/api/library/cards?${cardsWhose({ kind: 'gathering', value: String(gathering) })}ids=${ids.slice(at, at + BATCH).join(',')}`)
            .then(res => api.answered(res, NO_ANSWER)));
    }
    return Promise.all(asks).then(replies => replies.flatMap(reply => reply.cards || []));
}

/** The gathering's near matches as pairs, in the grid's order: each a stack of two or more. */
function readPairs(gathering, order) {
    const spec = { kind: 'gathering', value: String(gathering), recursive: false, order, media: 'both', show: 'all', aside: 'near' };
    return api.fetch(...idsRequest(spec)).then(res => api.answered(res, NO_ANSWER))
        .then(({ ids }) => frameCards(gathering, ids.filter(isCandidate)))
        .then(cards => stacked(cards, card => card.candidate).filter(group => group.members.length > 1));
}

/** The status a frame shows: the one pressed and not answered, else the server's. */
const statusOf = card => state.gatherDecide.wanted.get(card.candidate) || card.status;
const settled = card => card.status === 'imported';

/** Seconds since a fixed day of a card's Date Taken digits, a wall clock (format.js reads a date so), or null. */
function secondsOf(card) {
    const m = TAKEN_DIGITS.exec(String(card.taken || ''));
    return m ? Date.UTC(+m[1], m[2] - 1, +m[3], +m[4], +m[5], +m[6]) / 1000 : null;
}

/** The fields a frame is told apart by, each [label, value]. */
function fieldsOf(card) {
    const m = TAKEN_DIGITS.exec(String(card.taken || ''));
    return [['Taken', m ? clockSaid(m[4], m[5], m[6]) : 'No date taken'],
        ['Size', [sizeSaid(card.size), card.width && card.height ? `${card.width} x ${card.height}` : ''].filter(Boolean).join(', ')],
        ['From', card.added_by ? sentSaid(card) : `${SOURCE_SAID[card.source].name}${card.contributor ? ` (${card.contributor})` : ''}`],
        ['Kind', card.media === 'video' ? 'Video' : 'Photo']];
}

/** What the pair's head says of it: how far apart its frames were taken. */
function apartSaid(members) {
    const times = members.map(secondsOf);
    if (times.some(each => each === null)) return 'They look alike: keep one, or both.';
    const apart = Math.max(...times) - Math.min(...times);
    return `${apart ? `Taken ${apart} second${apart === 1 ? '' : 's'} apart` : 'Taken in the same second'} and look alike: keep one, or both.`;
}

/** The overlay's parts, made the first time it opens. */
function parts() {
    const c = state.gatherCompare;
    if (c.parts) return c.parts;
    const title = buildElement('h2', { id: 'gather-compare-title' });
    const apart = buildElement('span', { className: 'gather-compare-apart' });
    const close = buildElement('button', { className: 'btn btn-secondary btn-sm', text: '✕', attrs: { type: 'button', 'aria-label': 'Back to the grid' } });
    const pair = buildElement('div', { className: 'gather-compare-pair' });
    const both = buildElement('button', { className: 'btn btn-secondary', text: 'Keep both', attrs: { type: 'button' } });
    const next = buildElement('button', { className: 'btn btn-accent', text: 'Next pair →', attrs: { type: 'button' } });
    const box = buildElement('div', { className: 'modal-overlay gather-compare', attrs: { role: 'dialog', 'aria-modal': 'true', 'aria-labelledby': 'gather-compare-title' } }, [
        buildElement('div', { className: 'gather-compare-box' }, [
            buildElement('div', { className: 'gather-compare-head' }, [title, apart,
                buildElement('span', { className: 'gather-compare-keys', text: '← → choose · K keep · X reject · B keep both · Esc back to the grid' }), close]),
            pair,
            buildElement('div', { className: 'gather-compare-foot' }, [
                buildElement('span', { className: 'gather-compare-hint', text: 'Only the fields that differ are shown. Click a photo to switch it.' }), both, next]),
        ])]);
    document.body.append(box);
    c.parts = { box, title, apart, pair, both, next };
    close.addEventListener('click', closeCompare);
    both.addEventListener('click', () => keep('all'));
    next.addEventListener('click', nextPair);
    pair.addEventListener('click', (event) => {
        const frame = event.target.closest('[data-at]');
        if (!frame) return;
        c.focus = Number(frame.dataset.at);
        const card = c.pairs[c.at].members[c.focus];
        if (statusOf(card) === 'approved') decide([card], 'rejected');
        else decide([card], 'approved');
    });
    box.addEventListener('keydown', pressed);
    return c.parts;
}

/** The pair shown drawn: its frames, each as it is pressed or held, the one chosen marked. */
function paint() {
    const c = state.gatherCompare;
    if (!c.open) return;
    const { title, apart, pair, both, next } = parts();
    const { members } = c.pairs[c.at];
    title.textContent = `Near match ${c.at + 1} of ${c.pairs.length}`;
    apart.textContent = apartSaid(members);
    both.textContent = members.length > 2 ? `Keep all ${members.length}` : 'Keep both';
    next.textContent = c.at + 1 < c.pairs.length ? 'Next pair →' : 'Done';
    const fields = members.map(fieldsOf);
    const differ = fields[0].map((field, i) => fields.some(each => each[i][1] !== field[1]));
    replaceContent(pair, ...members.map((card, at) => {
        const status = statusOf(card);
        const saving = state.gatherDecide.wanted.has(card.candidate);
        return buildElement('div', { className: `gather-compare-one decision-${status}${at === c.focus ? ' chosen' : ''}`, data: { at },
            attrs: { 'aria-current': at === c.focus ? 'true' : null } }, [
            buildElement('div', { className: 'gather-compare-picture' }, [
                card.thumb ? buildElement('img', { attrs: { src: api.image(card.thumb), alt: '' } }) : null,
                buildElement('span', { className: `decision-mark decision-${status}${saving ? ' saving' : ''}`, text: glyphOf(status),
                    title: `${DECISION_SAID[status] || status}${saving ? ' (saving...)' : ''}` }),
                at === 0 ? buildElement('span', { className: 'gather-compare-suggested', text: 'Suggested: the larger file' }) : null,
            ]),
            buildElement('div', { className: 'gather-compare-name', text: card.name }),
            ...fieldsOf(card).filter((_, i) => differ[i]).map(([label, value]) => buildElement('div', { className: 'gather-compare-field' },
                [buildElement('span', { text: label }), buildElement('span', { text: value })])),
            buildElement('div', { className: 'gather-compare-status', text: DECISION_SAID[status] || status }),
        ]);
    }));
}

/** The pairs' cards read again (the grid was): what the server holds of each frame now. */
function readAgain() {
    const c = state.gatherCompare;
    if (!c.open) return null;
    const gathering = c.gathering;
    return frameCards(gathering, c.pairs.flatMap(group => group.members.map(card => card.id))).then((cards) => {
        if (!c.open || c.gathering !== gathering) return;
        const now = new Map(cards.map(card => [card.id, card]));
        c.pairs.forEach((group) => { group.members = group.members.map(card => now.get(card.id) || card); });
        paint();
    }, err => c.hooks.said(failureSaid(err, 'The near matches could not be read again: what is shown may be out of date.'), { problem: true }));
}

/** `cards` of the pair shown moved to `status` by the one sender. */
function decide(cards, status) {
    const c = state.gatherCompare;
    const open = cards.filter(card => !settled(card));
    if (!open.length) {
        c.hooks.said('This one is saved already: it keeps its place.', { problem: true });
        return;
    }
    decideCandidates(state.gatherDecide, open.map(card => card.candidate), status, c.hooks, { gathering: c.gathering });
}

/** K (the frame chosen kept, the pair's others still open rejected: keepOfStack) or B (`all`: every frame kept). */
function keep(which) {
    const c = state.gatherCompare;
    if (!c.open) return;
    const { members } = c.pairs[c.at];
    if (which === 'all') {
        decide(members, 'approved');
        return;
    }
    const chosen = members[c.focus];
    if (settled(chosen)) {
        decide([chosen], 'approved');      // says it keeps its place
        return;
    }
    keepOfStack(state.gatherDecide, chosen.candidate, members, c.hooks, { gathering: c.gathering, idOf: card => card.candidate, statusOf });
}

function nextPair() {
    const c = state.gatherCompare;
    if (c.at + 1 >= c.pairs.length) {
        closeCompare();
        c.hooks.said('That was the last near match.');
        return;
    }
    c.at += 1;
    c.focus = 0;
    paint();
}

function pressed(event) {
    const c = state.gatherCompare;
    if (!c.open || event.ctrlKey || event.metaKey || event.altKey) return;
    const key = event.key.length === 1 ? event.key.toLowerCase() : event.key;
    const size = c.pairs[c.at].members.length;
    if (key === 'ArrowLeft' || key === 'ArrowRight') c.focus = (c.focus + (key === 'ArrowLeft' ? size - 1 : 1)) % size;
    else if (key === 'Escape') closeCompare();
    else if (event.repeat) return;
    else if (key === 'k') keep('one');
    else if (key === 'x') decide([c.pairs[c.at].members[c.focus]], 'rejected');
    else if (key === 'b') keep('all');
    else return;
    event.preventDefault();
    event.stopPropagation();
    paint();
}

/** Put the overlay away: the grid behind it as the last read left it. */
export function closeCompare() {
    const c = state.gatherCompare;
    c.asked += 1;      // a read still out opens nothing
    if (!c.open) return;
    c.open = false;
    c.parts.box.classList.remove('active');
    replaceContent(c.parts.pair);
    releaseFocus(c.parts.box);
}

/**
 * Open the compare overlay over the gathering shown, at the pair of `stack` (the first when null: the chip), once the
 * decisions pressed before it are answered; a stack no longer a pair (the rest of it saved, or a duplicate of another) is said, the
 * overlay not opened on another. `hooks` the page's of the one sender (gathering-decide.js DECIDE_HOOKS).
 */
export function openCompare(hooks, stack = null) {
    const c = state.gatherCompare;
    const gathering = state.gatherDecide.id;
    const lib = state.library;
    if (!gathering || !lib) return Promise.resolve();
    const asked = ++c.asked;
    c.gathering = gathering;
    return decisionsSent(state.gatherDecide).then(() => readPairs(gathering, lib.order)).then((pairs) => {
        if (asked !== c.asked || state.gatherDecide.id !== gathering) return;
        const at = stack === null ? 0 : pairs.findIndex(group => group.stack === stack);
        if (at < 0) {
            hooks.said('This photo has no near match left to check: the rest of its stack is saved or set aside.');
            return;
        }
        if (!pairs.length) {
            hooks.said('No near matches to check in this gathering.');
            return;
        }
        const wrapped = { ...hooks, drawn: () => { hooks.drawn(); paint(); }, reread: () => Promise.resolve(hooks.reread()).then(readAgain) };
        Object.assign(c, { open: true, gathering, pairs, at, focus: 0, hooks: wrapped });
        const { box, next } = parts();
        box.classList.add('active');
        paint();
        holdFocus(box, { cancel: closeCompare, focus: next });
    }, err => hooks.said(failureSaid(err, 'The near matches could not be read: nothing was changed.'), { problem: true }));
}

/** The view changed (gathering-decide.js showGatheringFilter): the overlay of a gathering no longer shown closes. */
export function compareFollowsView() {
    if (state.gatherCompare.gathering !== state.gatherDecide.id) closeCompare();
}
