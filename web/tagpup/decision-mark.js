/**
 * A gathering's cards in TagPup's grid (docs/plans/gather-redesign.md, V2; DECISIONS 2026-12-18, step 3): a candidate's
 * decision mark in a corner -- kept a green check, rejected a red x and the card dimmed, undecided an empty ring -- and in the
 * upper right corner, its source's logo and the (i) of its details (each mark in the corner card-corners.js gives it): what
 * candidateSaid says (who sent it, from where, when taken, its size, its decision), in a popover in the page beside it, one at a
 * time, placed by common/popup-place.js (DECISIONS 2026-12-19, "A CANDIDATE'S CARD SHOWS ITS SOURCE AND AN INFO BUTTON"); a
 * photo the folder holds already greyed and marked In folder. The status drawn is the server's (the card's `status`), or the one pressed and not answered yet, marked saving
 * (common/gather-decide.js `wanted`). A card the server says may be described (`describable`) carries a pencil that opens its title and caption
 * (gather-describe-row.js), and one in a near-match stack a mark that compares it with its pair (gather-compare.js). The sibling of face-mark.js: grid.js builds both into a card.
 */
import { buildElement } from './common/dom.js';
import { placeMark } from './card-corners.js';
import { SOURCE_SAID } from './common/gather-decide.js';
import { icon } from './common/icons.js';
import { placeBeside } from './common/popup-place.js';
import { state } from './state.js';
import { fileSizeSaid } from './format.js';

/**
 * Each status a candidate of a gathering's view has, as the owner reads it: a duplicate of a library photo is listed under Set
 * aside "Already in the library" (library_view.gathering_ids; an imported one is shown as its library photo, a duplicate of
 * another candidate nowhere); one saved in another tab and fetched since is 'imported', settled, and its mark presses nothing.
 */
export const DECISION_SAID = Object.freeze({ approved: 'Kept', rejected: 'Rejected', pending: 'Undecided', duplicate: 'Already in the library', imported: 'Imported' });

const GLYPH = Object.freeze({ approved: 0x2713, rejected: 0x2715 });

/** The glyph a decision mark shows for `status`: a check, an x, or none (the grid's cards and the compare overlay). */
export const glyphOf = status => (GLYPH[status] ? String.fromCodePoint(GLYPH[status]) : '');

/**
 * The logo of the source `source` (common/gather-decide.js SOURCE_SAID): its service's image, or for the drop link, which has
 * none, the sprite's link icon in a gather card's glyph frame (`gather-glyph`), as `className`; the words beside it say which source it is. A
 * Select step's source card (gathering-sources.js) and a candidate's card.
 */
export function sourceLogo(source, className) {
    const { logo } = SOURCE_SAID[source];
    return logo ? buildElement('img', { className, attrs: { src: `common/icons/${logo}`, alt: '' } })
        : buildElement('span', { className: `${className} gather-glyph` }, [icon('link')]);
}

/**
 * Who sent a candidate and from where, from its card's fields alone: an item its service credits to another than who added
 * it (`added_by`: an iCloud album's, the admin who pasted the link) "Sent by <Apple's contributor> to <the album>, added by
 * <the admin>" (the album's name while the album is in the gathering, else its source's); every other "Sent by <them> from
 * <its source>", or its source alone. A candidate's details and the compare overlay say it so (owner, 2026-12-22: "both
 * should be named").
 */
export function sentSaid(photo) {
    const from = SOURCE_SAID[photo.source].name;
    if (photo.added_by) return `Sent by ${photo.contributor} ${photo.album ? `to ${photo.album}` : `from ${from}`}, added by ${photo.added_by}`;
    return photo.contributor ? `Sent by ${photo.contributor} from ${from}` : `From ${from}`;
}

/**
 * What a candidate's details say, a line each: its name, who sent it and from where (sentSaid), when it was taken (outside
 * the gathering's dates, when it was), its size, its decision, and a near match of another when it is one.
 */
export function candidateSaid(photo, takenSaid) {
    const sent = sentSaid(photo);
    const size = [photo.width && photo.height ? `${photo.width} x ${photo.height}` : '', fileSizeSaid(photo.size)].filter(Boolean).join(', ');
    const near = photo.stack !== null && photo.stack !== undefined ? 'A near match of another photo gathered' : '';
    return [photo.name, sent, `Taken ${takenSaid || 'at an unknown time'}`, photo.out_of_window ? "Taken outside the gathering's dates" : '',
        size, DECISION_SAID[photo.status], near].filter(Boolean).join('\n');
}

// ---- A candidate's details ----------------------------------------------------------------------
// One popover in the page, its element the one state: which candidate's it is (its data-candidate) and of which view (its
// data-view, the view's token). It lies in the grid's column (data-popup-room), placed beside the (i) that opened it. Escape,
// the same (i) or a press outside puts it away (DECISIONS 2026-12-19); K, X, U and Delete put it away and do nothing else
// (gathering-decide.js decideByKey, navigation.js); every other key is the page's as ever. Each draw of the grid (vgrid.js
// afterDraw: a fetch, an answer, a scroll) takes it to its card's new (i), or away with a card gone from the page; the view
// left (gathering-decide.js showGatheringFilter) takes it away.

const INFO_ID = 'candidate-info';

const infoShown = () => document.getElementById(INFO_ID);
const infoButtonOf = candidate => document.querySelector(`.gather-info[data-candidate="${candidate}"]`);

/** The details put away, and the page's keys and presses its own again. Whether any were shown. */
export function closeCandidateInfo() {
    const open = infoShown();
    if (!open) return false;
    open.remove();
    const button = infoButtonOf(open.dataset.candidate);
    if (button) button.setAttribute('aria-expanded', 'false');
    window.removeEventListener('keydown', escapeWhileInfo, true);
    document.removeEventListener('pointerdown', pressWhileInfo, true);
    return true;
}

/** Escape while the details show puts them away and does nothing else: it leaves no view. */
function escapeWhileInfo(event) {
    if (event.key !== 'Escape') return;
    event.preventDefault();
    event.stopImmediatePropagation();
    closeCandidateInfo();
}

/** A press outside the details puts them away; one on the (i) that opened them is the (i)'s own (it puts them away). */
function pressWhileInfo(event) {
    const open = infoShown();
    if (!open || open.contains(event.target)) return;
    const button = event.target instanceof Element ? event.target.closest('.gather-info') : null;
    if (button && button.dataset.candidate === open.dataset.candidate) return;
    closeCandidateInfo();
}

/** The grid drawn (vgrid.js afterDraw): the details beside their card's (i), drawn again or not, or gone with their card. */
export function infoFollowsGrid() {
    const open = infoShown();
    if (!open) return;
    const button = infoButtonOf(open.dataset.candidate);
    if (!button) {
        closeCandidateInfo();
        return;
    }
    button.setAttribute('aria-expanded', 'true');
    placeBeside(open, button, { align: 'end' });
}

/** The view changed (gathering-decide.js showGatheringFilter): the details of a view no longer shown go. */
export function infoFollowsView() {
    const open = infoShown();
    if (open && open.dataset.view !== String(state.library ? state.library.token : 0)) closeCandidateInfo();
}

function fillInfo(popover, photo, takenSaid) {
    popover.replaceChildren(...candidateSaid(photo, takenSaid).split('\n').map(line => buildElement('div', { text: line })));
}

/** The (i) of `photo`'s card pressed: its details shown beside it, another card's put away; pressed again, put away. */
function toggleInfo(button, photo, takenSaid) {
    const open = infoShown();
    const again = Boolean(open) && open.dataset.candidate === String(photo.candidate);
    closeCandidateInfo();
    if (again) return;
    const popover = buildElement('div', { className: 'candidate-info',
        attrs: { id: INFO_ID, role: 'dialog', 'aria-label': `Details of ${photo.name}`, 'data-candidate': String(photo.candidate),
            'data-view': String(state.library ? state.library.token : 0) } });
    fillInfo(popover, photo, takenSaid);
    button.closest('[data-popup-room]').appendChild(popover);
    button.setAttribute('aria-expanded', 'true');
    placeBeside(popover, button, { align: 'end' });
    window.addEventListener('keydown', escapeWhileInfo, true);
    document.addEventListener('pointerdown', pressWhileInfo, true);
}

/** `photo`'s card drawn again while its details show: they say what it says now, beside its (i) once it is in the page (a card
 * built: the grid's draw places them, infoFollowsGrid). */
function infoRedrawn(button, photo, takenSaid) {
    const open = infoShown();
    if (!open || open.dataset.candidate !== String(photo.candidate)) return;
    fillInfo(open, photo, takenSaid);
    button.setAttribute('aria-expanded', 'true');
    if (button.isConnected) placeBeside(open, button, { align: 'end' });
}

/** A candidate's source in its picture's upper right corner: the source's logo and the (i) of its details. */
function sourceMark(photo, takenSaid) {
    const info = cardButton('gather-info', `Details: from ${SOURCE_SAID[photo.source].name}`, 'i', () => toggleInfo(info, photo, takenSaid));
    info.dataset.candidate = String(photo.candidate);
    info.setAttribute('aria-expanded', 'false');
    infoRedrawn(info, photo, takenSaid);
    return buildElement('span', { className: 'gather-source' }, [sourceLogo(photo.source, 'gather-source-logo'), info]);
}

/** Draw `mark` (a decision mark) and its card as `status`, `saving` while the press is not answered. */
function paint(card, mark, status, saving) {
    const said = DECISION_SAID[status];
    mark.className = `decision-mark decision-${status}${saving ? ' saving' : ''}`;
    mark.textContent = glyphOf(status);
    mark.title = `${said}${saving ? ' (saving...)' : ''}: click to change`;
    mark.setAttribute('aria-label', `${said}${saving ? ', saving' : ''}`);
    card.classList.toggle('decided-rejected', status === 'rejected');
}

/**
 * A button on a candidate's picture: `does()` on a press, which never selects the card.
 */
function cardButton(className, label, glyph, does) {
    const button = buildElement('button', { className, title: label, attrs: { type: 'button', tabindex: '-1', 'aria-label': label } }, [glyph]);
    button.addEventListener('click', (event) => {
        event.stopPropagation();
        does();
    });
    return button;
}

/**
 * Build what a gathering's card carries into `card` and its picture's `wrapper`: a candidate's mark (a press of it is
 * `press()`), its source and the (i) of its details, `wanted` the status pressed and not answered or undefined, and, while the server would take it
 * (the card's `describable`, gather_review's one rule), the pencil of its title and caption (`describe()`), and in a near-match stack its Near match mark (`compare()`); a folder
 * photo's In folder mark.
 */
export function markGathered(card, wrapper, photo, { wanted, press, takenSaid, describe, compare }) {
    if (photo.in_folder) {
        card.classList.add('in-folder');
        placeMark(wrapper, buildElement('span', { className: 'in-folder-mark', text: 'In folder', title: 'The folder holds this photo already' }));
        return;
    }
    const mark = buildElement('button', { attrs: { type: 'button', tabindex: '-1' } });
    paint(card, mark, wanted || photo.status, Boolean(wanted));
    mark.addEventListener('click', (event) => {
        event.stopPropagation();     // a click on the card selects it; the mark's decides
        press();
    });
    placeMark(wrapper, mark);
    if (photo.describable) {
        placeMark(wrapper, cardButton('gather-describe-pencil', 'Title and caption', icon('edit'), describe));
    }
    if (photo.stack !== null && photo.stack !== undefined) {
        placeMark(wrapper, cardButton('gather-near-mark', 'Near match: compare', 'Near match', compare));
    }
    placeMark(wrapper, sourceMark(photo, takenSaid));
}

/** A candidate card on screen drawn again as `wanted` (or its server status): a press, or its answer, landed. */
export function repaintMark(card, photo, wanted) {
    const mark = card.querySelector('.decision-mark');
    if (mark) paint(card, mark, wanted || photo.status, Boolean(wanted));
    const info = card.querySelector('.gather-info');
    if (info) infoRedrawn(info, photo, card.dataset.date);
}
