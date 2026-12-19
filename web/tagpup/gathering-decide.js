/**
 * Approving in a gathering's own grid (docs/plans/gather-redesign.md, V2; DECISIONS 2026-12-18, step 3): Keep, Reject and
 * Undo (back to undecided) of the candidates selected -- a row shown only while candidates are selected (verbs.js `decide`),
 * and the keys K, X and U -- and a press of a card's decision mark, which steps undecided, kept, rejected and round. Each is
 * sent by the gatherings' one sender (common/gather-decide.js: in the order pressed, one at a time, so the last press wins
 * and none is lost; the card shows the press, marked saving, until it is answered). Once the last is answered the view's ids
 * and the cards on screen are read again from the server (a fetch may have added candidates meanwhile; a refused decision,
 * a finished gathering, shows as the server holds it), and the server's sentence is said on the status line. Showing, in the
 * filter strip above the photos, reopens the gathering showing one part (gathering-view.js; DECISIONS 2026-12-19).
 *
 * A candidate is no photo of the library (gathering-view.js isCandidate): opened, it is its own picture in a tab of its own
 * (/api/gather/picture, view full), or nothing once its gathering is finished and its file let go.
 */
import { api } from './common/api.js';
import { decideCandidates } from './common/gather-decide.js';
import { upper } from './hooks.js';
import { state } from './state.js';
import { setStatus } from './status.js';
import { btnGatherShowing, gatherDecideRow, gatherShowingCurrent, gatherShowingMenu } from './elements.js';
import { BATCH, loadLibraryIds, refetchCards, refreshHeldCards } from './library-source.js';
import { isIdSelected, pinIdSelection } from './selected.js';
import { candidatePicture, gatheringShown, isCandidate } from './gathering-view.js';
import { repaintMark } from './decision-mark.js';
import { describeFollowsView } from './gather-describe-row.js';
import { compareFollowsView, openCompare } from './gather-compare.js';
import { ON, offered } from './verbs.js';
import { radioMenu } from './radio-menu.js';

/** What a press of a card's mark makes of the status it shows: a duplicate of a library photo pressed is kept anyway. */
const NEXT = Object.freeze({ pending: 'approved', approved: 'rejected', rejected: 'pending', duplicate: 'approved' });
/** The keys of the row's three verbs. */
const KEYS = Object.freeze({ k: 'approved', x: 'rejected', u: 'pending' });

/** The candidate `id` (the gather file's) as the view holds its card: { status, name }, or undefined when not held. */
function shown(id) {
    const card = state.library && state.library.cards.get(-id);
    return card && card.candidate === id ? { status: card.status, name: card.name } : undefined;
}

/** The candidate cards on screen drawn again as pressed or as the server holds them. */
function drawn() {
    if (!state.grid) return;
    state.grid.eachCard((card, photo) => {
        if (photo && isCandidate(photo.id)) repaintMark(card, photo, state.gatherDecide.wanted.get(photo.candidate));
    });
}

/**
 * The cards of the candidates the server left unchanged that the view does not hold (scrolled past, or out of the Show),
 * asked of it: `shown` answers for the cards held alone, and the sender says each unchanged one not in the status asked as
 * not moved, so it must read what the server holds of each, not "not shown" (one already in that status is no problem).
 */
function readUnmoved(lib) {
    if (lib !== state.library) return null;
    const g = state.gatherDecide;
    const missing = [...new Set(g.unmoved.filter(each => each.gathering === g.id).map(each => -each.id))].filter(id => !lib.cards.has(id));
    const asking = [];
    for (let start = 0; start < missing.length; start += BATCH) asking.push(refetchCards(missing.slice(start, start + BATCH)));
    return Promise.all(asking);
}

/** The view's ids, the cards on screen and the head read again: what the server holds now, the selection kept. Resolved
 * once all three are (the head's press waits for it: gathering-head.js). */
export function reread() {
    const lib = state.library;
    if (!lib || lib.kind !== 'gathering') return Promise.resolve();
    return loadLibraryIds(lib, true).then(() => {
        if (lib !== state.library) return null;
        upper.renderThumbnails();
        upper.updateSelectedThumbnailsCount();
        return Promise.all([upper.showGathering(), refreshHeldCards().then(() => readUnmoved(lib))]);
    }).then(drawn);
}

const said = (text, { problem } = {}) => setStatus(problem ? 'error' : 'ready', text, { transient: !problem });

/** What the gatherings' one sender asks of this page (common/gather-decide.js): the head's Keep all undecided too. */
export const DECIDE_HOOKS = Object.freeze({ said, drawn, reread, shown });

/** The status a candidate's card shows now: the one pressed and not answered, else the server's. */
export const wantedOf = (photo) => state.gatherDecide.wanted.get(photo.candidate);

/** Keep, Reject or Undo (`status`) the candidates selected: false when none is (the folder's own photos are not decided). */
export function decideSelected(status) {
    const lib = state.library;
    if (!state.gatherDecide.id || !lib) return false;
    const selected = lib.ids.filter(id => isIdSelected(id));
    const candidates = selected.filter(isCandidate);
    if (!candidates.length) return false;
    // What was selected stays so when the ids are read again with more candidates in them (Select all is by the view).
    pinIdSelection(selected);
    decideCandidates(state.gatherDecide, candidates.map(id => -id), status, DECIDE_HOOKS);
    return true;
}

/** A card's mark pressed: its candidate stepped from the status it shows to the next. */
export function decideByMark(photo) {
    if (!state.gatherDecide.id) return;
    const next = NEXT[wantedOf(photo) || photo.status];
    if (next) decideCandidates(state.gatherDecide, [photo.candidate], next, DECIDE_HOOKS);   // an imported card is settled
}

/** K, X or U: the row's verb, while it is offered. Whether the key was one of them. */
export function decideByKey(key) {
    const status = KEYS[String(key).toLowerCase()];
    if (!status || offered('decide').offer !== ON) return false;
    return decideSelected(status);
}

/**
 * The view's `id` opened (Enter, a card's details, a step from the photo open), when it is a candidate: its picture in a tab
 * of its own, or said why there is none. Whether it was one (photo.js opens a library photo otherwise).
 */
export function openCandidate(id) {
    if (!isCandidate(id)) return false;
    const card = state.library && state.library.cards.get(id);
    if (!card || !card.thumb) {
        setStatus('error', 'This gathering is finished: its photos were let go, so they cannot be opened.', { transient: false });
        return true;
    }
    window.open(api.url(candidatePicture(card.candidate)), '_blank', 'noopener');
    return true;
}

/** The gathering open, made (not its Name step): the one Showing is drawn for. */
const filtered = lib => Boolean(lib && !lib.invalid && lib.kind === 'gathering' && !lib.naming);

/** Showing's items checked as the view shows: its Set aside, else its Show (an older address naming both: its Set aside).
 * The item checked. */
function markShown(lib) {
    const { show, aside } = gatheringShown(lib);
    const current = showing.items().find(item => (aside ? item.dataset.aside === aside : item.dataset.show === show));
    for (const item of showing.items()) item.setAttribute('aria-checked', String(item === current));
    return current;
}

function prepareShowing() {
    const lib = state.library;
    return filtered(lib) ? { token: lib.token, target: markShown(lib) } : null;
}

/** A choice: the gathering reopened showing that part alone -- a Set aside with every Show beside it, one choice at a time
 * (DECISIONS 2026-12-19) -- in a new place of the history, so a reload keeps it; Near matches to check opens the compare
 * overlay over it. Choices made fast each open a view, and the view opened last is the one read (library-view.js
 * beginView drops the read of the one before). */
function chooseShowing(item) {
    const lib = state.library;
    if (!filtered(lib)) return;
    const show = item.dataset.show || 'all';
    const aside = item.dataset.aside || '';
    if (show === lib.show && aside === lib.aside) return;
    upper.openLibraryView({ kind: lib.kind, value: lib.value, recursive: false, order: lib.order, media: lib.media, show, aside });
    if (aside === 'near') openCompare(DECIDE_HOOKS);
}

const showing = radioMenu({ button: btnGatherShowing, menu: gatherShowingMenu, held: state.gatherShowing, prepare: prepareShowing,
    choose: chooseShowing });

/** Showing says what the gathering open shows, and closes if it was drawn for another view; a title and caption row of
 * another gathering closes. Called as the view changes (gathering-head.js showGathering). */
export function showGatheringFilter() {
    describeFollowsView();
    compareFollowsView();
    const lib = state.library;
    showing.follow(filtered(lib) ? lib.token : 0);
    if (!filtered(lib)) return;
    const current = markShown(lib);
    gatherShowingCurrent.textContent = current ? current.textContent : '';
}

/** A stacked card's mark pressed: its near matches compared, its own pair first (gather-compare.js). */
export const compareStack = (stack) => openCompare(DECIDE_HOOKS, stack);

export function wireGatheringDecide() {
    showing.wire();
    gatherDecideRow.addEventListener('click', (event) => {
        const button = event.target.closest('[data-decide]');
        if (button) decideSelected(button.dataset.decide);
    });
}
