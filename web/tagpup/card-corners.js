/**
 * Which corner of a card's picture each mark takes: the one table of them, beside grid.js, the one builder of a card. Every
 * mark a card can carry is put into its picture by `placeMark` -- grid.js's select box, face mark, play mark and heart
 * (favorite.js), stale.js's badge and a gathering's marks (decision-mark.js) -- into the corner the table names. A corner
 * lays its marks out from the corner along the picture's side, in the table's order (the first at the corner), so two marks
 * of one card never lie one over the other: a stacked candidate's Near match sits under its select box, a video candidate's
 * play mark above its decision mark. The stylesheet places the four corners (`.card-corner`), never a mark.
 */
import { buildElement } from './common/dom.js';

/** Each mark's class and its corner, in the order a corner lays its marks out from the corner. */
export const CARD_CORNERS = Object.freeze([
    ['thumbnail-checkbox-container', 'top-left'],    // the select box, every card's
    ['gather-near-mark', 'top-left'],                // a stacked candidate's Near match, under it
    ['thumbnail-face-mark', 'top-right'],            // a library photo's faces
    ['gather-source', 'top-right'],                  // a candidate's source and the (i) of its details
    ['decision-mark', 'bottom-left'],                // a candidate's decision
    ['in-folder-mark', 'bottom-left'],               // a gathering's folder photo, In folder
    ['thumbnail-play-mark', 'bottom-left'],          // a video's, above either
    ['thumbnail-heart', 'bottom-right'],             // a library photo's heart
    ['gather-describe-pencil', 'bottom-right'],      // a candidate's title and caption
    ['thumbnail-stale', 'bottom-right'],             // a photo whose file is not as the library says, above the heart
]);

/** Where `mark` stands in the table: the class it carries. */
const rankOfMark = mark => CARD_CORNERS.findIndex(([name]) => mark.classList.contains(name));

/** `mark` put into its corner of the picture `wrapper`, after the marks the table lays out before it. The mark. */
export function placeMark(wrapper, mark) {
    const rank = rankOfMark(mark);
    if (rank === -1) throw new Error(`${mark.className}: a card's mark the corner table (card-corners.js) does not name`);
    const corner = `corner-${CARD_CORNERS[rank][1]}`;
    const box = [...wrapper.children].find(each => each.classList.contains(corner))
        || wrapper.appendChild(buildElement('div', { className: `card-corner ${corner}` }));
    box.insertBefore(mark, [...box.children].find(each => rankOfMark(each) > rank) || null);
    return mark;
}
