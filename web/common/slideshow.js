/**
 * A slideshow (docs/plans/recent-redesign.md, cut A; shared: Recent's folders now, collections next): the photos of a list
 * of ids large, one after another, on the photo's canvas in the look of Today's print shown large (today.css, which the
 * page links): each its thumbnail first and the 1,600 px copy once that has loaded. The next comes after SLIDE_MS, but not
 * under reduced motion, which starts paused; the arrows step, Pause holds, Escape or a click beside the photo closes it.
 * It knows nothing of the page that opens it: `openSlideshow(ids, startAt)` with the ids in the order to show them (a caller wanting
 * photos alone asks its ids with `media=photo`), and an optional `label` said before "3 of 40".
 *
 * Its cards are read BATCH at a time as the show reaches them (GET /api/library/cards, through api.js); every read is of
 * the show it was asked for: closing it, or opening another, drops what was still out. A photo gone since its id was read
 * shows nothing, its place kept.
 *
 * Each frame drawn is a photo opened (web/common/usage.js), for as long as it stays; closing the show closes the view. A
 * frame drawn while the tab is hidden is not counted (usage.js opens only the one shown when the tab is shown again).
 */
import { api } from './api.js';
import { buildElement, replaceContent } from './dom.js';
import { holdFocus, releaseFocus } from './dialog.js';
import { icon } from './icons.js';
import { photoFileUrl } from './file-addresses.js';
import { SLIDE_MS } from './today-treatment.js';
import { usage } from './usage.js';

/** The long side of the copy shown; the cards read at a time (the cards route's most). */
const LARGE_PX = 1600;
const BATCH = 200;

/** The show open now, or null: one at a time. */
let shown = null;

const iconButton = (className, label, drawn) => {
    return buildElement('button', { className: `today-lb-button ${className}`, attrs: { type: 'button', 'aria-label': label } }, [drawn]);
};

/** The dialog, made once a page and kept. */
function box() {
    let made = document.querySelector('.slideshow');
    if (made) return made;
    made = buildElement('div', { className: 'modal-overlay today-lightbox slideshow', attrs: { id: 'slideshow', role: 'dialog', 'aria-modal': 'true', 'aria-label': 'Slideshow' } }, [
        iconButton('today-lb-close slideshow-close', 'Close', icon('close')),
        iconButton('slideshow-prev', 'Previous', icon('back')),
        buildElement('figure', { className: 'today-lb-figure' }, [
            buildElement('div', { className: 'today-lb-pic slideshow-pic' }),
            buildElement('figcaption', { className: 'today-lb-said slideshow-said' }),
            buildElement('div', { className: 'today-lb-actions' }, [buildElement('button', { className: 'today-pill slideshow-pause', text: 'Pause', attrs: { type: 'button' } })]),
        ]),
        iconButton('slideshow-next', 'Next', icon('forward')),
    ]);
    const step = (by) => () => { if (shown) showAt(shown, shown.at + by); };
    made.querySelector('.slideshow-close').addEventListener('click', closeSlideshow);
    made.querySelector('.slideshow-prev').addEventListener('click', step(-1));
    made.querySelector('.slideshow-next').addEventListener('click', step(1));
    made.querySelector('.slideshow-pause').addEventListener('click', () => {
        if (!shown) return;
        shown.playing = !shown.playing;
        showAt(shown, shown.at);
    });
    made.addEventListener('click', (event) => { if (event.target === made) closeSlideshow(); });
    document.addEventListener('keydown', (event) => {
        if (!shown || event.ctrlKey || event.altKey || event.metaKey) return;
        if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
            event.preventDefault();
            step(event.key === 'ArrowLeft' ? -1 : 1)();
        }
    });
    document.body.append(made);
    return made;
}

const part = (name) => box().querySelector(`.slideshow-${name}`);

/** The cards of the batch holding photo `at`, read once: {id: card}. */
function cardsFor(show, at) {
    const from = Math.floor(at / BATCH) * BATCH;
    if (!show.batches.has(from)) {
        show.batches.set(from, api.fetch(`/api/library/cards?ids=${show.ids.slice(from, from + BATCH).join(',')}`)
            .then(res => api.answered(res, 'The photos could not be read.'))
            .then(reply => { reply.cards.forEach(card => { show.cards[card.id] = card; }); }, err => {
                show.batches.delete(from); // a failed read is asked again by the next step
                throw err;
            }));
    }
    return show.batches.get(from);
}

function draw(show) {
    const card = show.cards[show.ids[show.at]];
    replaceContent(part('said'), `${show.label ? `${show.label} · ` : ''}${show.at + 1} of ${show.ids.length}`);
    part('pause').textContent = show.playing ? 'Pause' : 'Play';
    if (!card) return replaceContent(part('pic'));
    usage.opened(card.id);
    const img = buildElement('img', { attrs: { alt: '', decoding: 'async', src: api.image(card.thumb) } });
    const large = new Image();
    large.addEventListener('load', () => { if (img.isConnected) img.src = large.src; }, { once: true });
    large.src = photoFileUrl(card, LARGE_PX);
    return replaceContent(part('pic'), img);
}

/** Show photo `at` (around the ends) once its card is read; the next after SLIDE_MS while playing. */
function showAt(show, at) {
    show.at = (at + show.ids.length) % show.ids.length;
    clearTimeout(show.timer);
    const turn = ++show.turn;
    cardsFor(show, show.at).then(() => {
        if (shown !== show || turn !== show.turn) return; // a later step owns the screen and the one timer
        draw(show);
        cardsFor(show, (show.at + 1) % show.ids.length);
        if (show.playing && show.ids.length > 1) show.timer = setTimeout(() => showAt(show, show.at + 1), SLIDE_MS);
    }, err => {
        if (shown === show && turn === show.turn) replaceContent(part('said'), err && err.said ? err.message : 'The photos could not be read.');
    });
}

/** Show the photos `ids` large, one after another, from `startAt`; `label` says what they are. */
export function openSlideshow(ids, startAt = 0, { label = '' } = {}) {
    closeSlideshow();
    if (!ids || !ids.length) return;
    const calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    shown = { ids: [...ids], at: 0, label, cards: {}, batches: new Map(), playing: !calm, timer: null, turn: 0 };
    const dialog = box();
    dialog.classList.add('active');
    replaceContent(part('pic'));
    holdFocus(dialog, { cancel: closeSlideshow, focus: dialog.querySelector('.slideshow-close') });
    showAt(shown, Math.min(Math.max(0, startAt), ids.length - 1));
}

/** Is a slideshow open? */
export const slideshowIsOpen = () => shown !== null;

/** Put it away; nothing it asked is drawn after this. */
export function closeSlideshow() {
    if (!shown) return;
    clearTimeout(shown.timer);
    shown = null;
    usage.closed();
    const dialog = box();
    dialog.classList.remove('active');
    replaceContent(part('pic'));
    releaseFocus(dialog);
}
