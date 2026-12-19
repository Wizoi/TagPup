/**
 * A gathering's cards in TagPup's grid (docs/plans/gather-redesign.md, V2; DECISIONS 2026-12-18, step 3): a candidate's
 * decision mark in a corner -- kept a green check, rejected a red x and the card dimmed, undecided an empty ring -- and what
 * it says on hover (who sent it, from where, when taken, its size); a photo the folder holds already greyed and marked In
 * folder. The status drawn is the server's (the card's `status`), or the one pressed and not answered yet, marked saving
 * (common/gather-decide.js `wanted`). A card the server says may be described (`describable`) carries a pencil that opens its title and caption
 * (gather-describe-row.js), and one in a near-match stack a mark that compares it with its pair (gather-compare.js). The sibling of face-mark.js: grid.js builds both into a card.
 */
import { buildElement } from './common/dom.js';
import { SOURCE_SAID } from './common/gather-decide.js';
import { icon } from './common/icons.js';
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

/** What a candidate's card says on hover: who sent it and from where, when it was taken, its size, its decision. */
export function candidateSaid(photo, takenSaid) {
    const from = SOURCE_SAID[photo.source];
    const sent = photo.contributor ? `Sent by ${photo.contributor} from ${from}` : `From ${from}`;
    const size = [photo.width && photo.height ? `${photo.width} x ${photo.height}` : '', fileSizeSaid(photo.size)].filter(Boolean).join(', ');
    return [photo.name, sent, `Taken ${takenSaid || 'at an unknown time'}`, size, DECISION_SAID[photo.status]]
        .filter(Boolean).join('\n');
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
 * `press()`) and hover, `wanted` the status pressed and not answered or undefined, and, while the server would take it
 * (the card's `describable`, gather_review's one rule), the pencil of its title and caption (`describe()`), and in a near-match stack its Near match mark (`compare()`); a folder
 * photo's In folder mark.
 */
export function markGathered(card, wrapper, photo, { wanted, press, takenSaid, describe, compare }) {
    if (photo.in_folder) {
        card.classList.add('in-folder');
        wrapper.appendChild(buildElement('span', { className: 'in-folder-mark', text: 'In folder', title: 'The folder holds this photo already' }));
        return;
    }
    const mark = buildElement('button', { attrs: { type: 'button', tabindex: '-1' } });
    paint(card, mark, wanted || photo.status, Boolean(wanted));
    mark.addEventListener('click', (event) => {
        event.stopPropagation();     // a click on the card selects it; the mark's decides
        press();
    });
    wrapper.appendChild(mark);
    if (photo.describable) {
        wrapper.appendChild(cardButton('gather-describe-pencil', 'Title and caption', icon('edit'), describe));
    }
    if (photo.stack !== null && photo.stack !== undefined) {
        wrapper.appendChild(cardButton('gather-near-mark', 'Near match: compare', 'Near match', compare));
    }
    wrapper.title = candidateSaid(photo, takenSaid);
}

/** A candidate card on screen drawn again as `wanted` (or its server status): a press, or its answer, landed. */
export function repaintMark(card, photo, wanted) {
    const mark = card.querySelector('.decision-mark');
    if (mark) paint(card, mark, wanted || photo.status, Boolean(wanted));
}
