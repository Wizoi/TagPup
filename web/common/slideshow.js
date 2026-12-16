/**
 * A slideshow (docs/plans/recent-redesign.md, cut A; shared: Recent's folders, collections, albums): the photos of a list
 * of ids large, one after another, on the photo's canvas in the look of Today's print shown large (today.css, which the
 * page links; the phone's frame is mobile.css's). Each is shown at the device's size (`deviceSize`: the long side of the box
 * the photo is drawn in, in device pixels, rounded up to one of SIZES so the browser's kept copy serves the next show too), and the next AHEAD and the one before are read and decoded
 * while one is shown, so a step shows the large copy at once. A photo whose copy is not in yet (the first, or a jump past
 * what was read) shows its thumbnail until it is. Playing, the next comes after the chosen time, and not before its copy
 * is ready (at most WAIT_MS more); reduced motion starts paused. The speed slider (right is faster) sets the seconds a
 * photo, kept on this device (SPEED_KEY). The left and right halves of the screen step back and on, the photo included; the
 * arrows step; Pause holds; Close or Escape closes it: a click on the photo never leaves the show.
 * It knows nothing of the page that opens it: `openSlideshow(ids, startAt)` with the ids in the order to show them (a caller
 * wanting photos alone asks its ids with `media=photo`), and an optional `label` said before "3 of 40".
 *
 * Its cards are read BATCH at a time as the show reaches them (GET /api/library/cards, through api.js); every read is of
 * the show it was asked for: closing it, or opening another, drops what was still out. A photo gone since its id was read
 * shows nothing, its place kept.
 *
 * Each photo shown has its own small menu beside Pause (web/common/photo-menu.js: Download original, Copy link, and at this
 * PC's door its path and File Explorer; `more`, what the opener adds); opening it pauses the show, so the photo stays.
 *
 * Each frame drawn is a photo opened (web/common/usage.js), for as long as it stays; closing the show closes the view. A
 * frame drawn while the tab is hidden is not counted (usage.js opens only the one shown when the tab is shown again).
 */
import { api } from './api.js';
import { buildElement, replaceContent } from './dom.js';
import { holdFocus, releaseFocus } from './dialog.js';
import { icon } from './icons.js';
import { photoFileUrl } from './file-addresses.js';
import { closePhotoMenu, photoMenu } from './photo-menu.js';
import { SLIDE_MS } from './today-treatment.js';
import { usage } from './usage.js';

/** The long sides a copy is asked at, in pixels: the box's long side rounded up to one of these, the last the most. */
export const SIZES = Object.freeze([1280, 1600, 2048, 2560, 3200, 3840]);
/** The box a photo is drawn in, in CSS pixels (today.css and mobile.css): at most this wide, and this share of the height. */
const BOX = Object.freeze({ width: 1600, height: 0.76 });
/** The cards read at a time (the cards route's most); the photos read ahead of the one shown, and behind it. */
const BATCH = 200;
const AHEAD = 3;
const BEHIND = 1;
/** Playing waits at most this long past its time for the next copy before showing it anyway (its thumbnail first). */
export const WAIT_MS = 8000;
/** The seconds a photo the slider offers, and where this device keeps the choice. */
export const SPEED = Object.freeze({ min: 2, max: 20 });
const SPEED_KEY = 'tagpup.slideshowSeconds';

/** The show open now, or null: one at a time. */
let shown = null;

/** The long side, in pixels, of the copy for a window `view`: the long side of the box a photo is drawn in, either way
 * round, at its device pixels. */
export function deviceSize(view = window) {
    const wanted = Math.max(Math.min(view.innerWidth || 0, BOX.width), (view.innerHeight || 0) * BOX.height) * (view.devicePixelRatio || 1);
    return SIZES.find(px => px >= wanted) || SIZES[SIZES.length - 1];
}

/** The seconds a photo, as this device keeps it (the treatment's SLIDE_MS when none or out of range). */
function keptSeconds() {
    let kept = null;
    try { kept = Number(localStorage.getItem(SPEED_KEY)); } catch (e) { kept = null; }
    return kept >= SPEED.min && kept <= SPEED.max ? kept : Math.round(SLIDE_MS / 1000);
}

function keepSeconds(seconds) {
    try { localStorage.setItem(SPEED_KEY, String(seconds)); } catch (e) { /* a private window keeps it for this show */ }
}

const speedSaid = (seconds) => `${seconds} s a photo`;

/** One half of the screen, stepping `label`: the photo over it lets clicks through (today.css, .slideshow). */
const side = (className, label, drawn) => buildElement('button', { className: `slideshow-side ${className}`, attrs: { type: 'button', 'aria-label': label } },
    [buildElement('span', { className: 'today-lb-button' }, [drawn])]);

/** The dialog, made once a page and kept. */
function box() {
    let made = document.querySelector('.slideshow');
    if (made) return made;
    const seconds = keptSeconds();
    const speed = buildElement('input', { className: 'slideshow-speed', attrs: { type: 'range', min: SPEED.min, max: SPEED.max, step: 1,
        value: seconds, dir: 'rtl', 'aria-label': 'Speed: seconds a photo, faster to the right' } });
    made = buildElement('div', { className: 'modal-overlay today-lightbox slideshow', attrs: { id: 'slideshow', role: 'dialog', 'aria-modal': 'true', 'aria-label': 'Slideshow' } }, [
        side('slideshow-prev', 'Previous', icon('back')),
        side('slideshow-next', 'Next', icon('forward')),
        buildElement('figure', { className: 'today-lb-figure slideshow-figure' }, [
            buildElement('div', { className: 'today-lb-pic slideshow-pic' }),
            buildElement('figcaption', { className: 'today-lb-said slideshow-said' }),
            buildElement('div', { className: 'today-lb-actions slideshow-actions' }, [
                buildElement('button', { className: 'today-pill slideshow-pause', text: 'Pause', attrs: { type: 'button' } }),
                buildElement('span', { className: 'slideshow-menu' }),
                buildElement('label', { className: 'slideshow-pace' }, [
                    buildElement('span', { className: 'slideshow-pace-said', text: speedSaid(seconds) }), speed])]),
        ]),
        buildElement('button', { className: 'today-lb-button today-lb-close slideshow-close', attrs: { type: 'button', 'aria-label': 'Close' } }, [icon('close')]),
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
    speed.addEventListener('input', () => {
        const chosen = Number(speed.value);
        made.querySelector('.slideshow-pace-said').textContent = speedSaid(chosen);
        keepSeconds(chosen);
        if (!shown) return;
        shown.ms = chosen * 1000;
        if (shown.playing) playOn(shown, shown.turn);
    });
    document.addEventListener('keydown', (event) => {
        if (!shown || event.ctrlKey || event.altKey || event.metaKey || event.target === speed) return;
        if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
            event.preventDefault();
            step(event.key === 'ArrowLeft' ? -1 : 1)();
        }
    });
    document.body.append(made);
    return made;
}

const part = (name) => box().querySelector(`.slideshow-${name}`);
const around = (show, at) => (at + show.ids.length) % show.ids.length;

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

/** The device-sized copy of `card`, asked once a show: {img, ready: settles when it is loaded and decoded, or failed;
 * done: it is ready to show}. */
function largeOf(show, card) {
    let got = show.large.get(card.id);
    if (got) return got;
    const img = new Image();
    img.alt = '';
    img.decoding = 'async';
    got = { img, done: false };
    got.ready = new Promise(resolve => {
        img.addEventListener('load', () => resolve(img.decode ? img.decode().catch(() => null) : null), { once: true });
        img.addEventListener('error', () => resolve(null), { once: true });
    }).then(() => { got.done = img.complete && img.naturalWidth > 0; });
    img.src = photoFileUrl(card, show.px);
    show.large.set(card.id, got);
    return got;
}

/** The copies around photo `at` read, the next first, one after another, while the show stays on it (`turn`); those
 * further away let go. */
function readAround(show, at, turn) {
    const near = new Set();
    const order = [];
    for (let by = 1; by <= AHEAD; by++) order.push(around(show, at + by));
    for (let by = 1; by <= BEHIND; by++) order.push(around(show, at - by));
    [at, ...order].forEach(index => near.add(show.ids[index]));
    for (const id of show.large.keys()) if (!near.has(id)) show.large.delete(id);
    order.reduce((before, index) => before.then(() => cardsFor(show, index)).then(() => {
        const card = show.cards[show.ids[index]];
        if (shown === show && turn === show.turn && card) return largeOf(show, card).ready;
        return null;
    }).catch(() => null), Promise.resolve());
}

/** Held still while the photo's menu is open: the next photo would take the menu's photo away. */
function pause(show) {
    if (shown !== show || !show.playing) return;
    show.playing = false;
    clearTimeout(show.timer);
    clearTimeout(show.wait);
    part('pause').textContent = 'Play';
}

function draw(show) {
    const card = show.cards[show.ids[show.at]];
    replaceContent(part('said'), `${show.label ? `${show.label} · ` : ''}${show.at + 1} of ${show.ids.length}`);
    part('pause').textContent = show.playing ? 'Pause' : 'Play';
    closePhotoMenu();
    replaceContent(part('menu'), card ? photoMenu(card, { more: show.more, opened: () => pause(show) }) : null);
    if (!card) return replaceContent(part('pic'));
    usage.opened(card.id);
    const got = largeOf(show, card);
    if (got.done) return replaceContent(part('pic'), got.img);
    const thumb = buildElement('img', { attrs: { alt: '', decoding: 'async', src: api.image(card.thumb) } });
    got.ready.then(() => { if (thumb.isConnected && got.done) thumb.replaceWith(got.img); });
    return replaceContent(part('pic'), thumb);
}

/** While playing, the next photo after the chosen time, once its copy is ready (at most WAIT_MS more). */
function playOn(show, turn) {
    clearTimeout(show.timer);
    clearTimeout(show.wait);
    if (show.ids.length < 2) return;
    show.timer = setTimeout(() => {
        const next = around(show, show.at + 1);
        const go = () => { if (shown === show && turn === show.turn && show.playing) showAt(show, next); };
        cardsFor(show, next).then(() => {
            const card = show.cards[show.ids[next]];
            return card ? Promise.race([largeOf(show, card).ready, new Promise(resolve => { show.wait = setTimeout(resolve, WAIT_MS); })]) : null;
        }).then(go, go);
    }, show.ms);
}

/** Show photo `at` (around the ends) once its card is read; the next after the chosen time while playing. */
function showAt(show, at) {
    show.at = around(show, at);
    clearTimeout(show.timer);
    clearTimeout(show.wait);
    const turn = ++show.turn;
    cardsFor(show, show.at).then(() => {
        if (shown !== show || turn !== show.turn) return; // a later step owns the screen and the one timer
        draw(show);
        readAround(show, show.at, turn);
        if (show.playing) playOn(show, turn);
    }, err => {
        if (shown === show && turn === show.turn) replaceContent(part('said'), err && err.said ? err.message : 'The photos could not be read.');
    });
}

/** Show the photos `ids` large, one after another, from `startAt`; `label` says what they are, `more` what the photo's
 * menu offers besides its own (web/common/photo-menu.js). */
export function openSlideshow(ids, startAt = 0, { label = '', more = [] } = {}) {
    closeSlideshow();
    if (!ids || !ids.length) return;
    const calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    shown = { ids: [...ids], at: 0, label, more, cards: {}, batches: new Map(), large: new Map(), px: deviceSize(),
        ms: keptSeconds() * 1000, playing: !calm, timer: null, wait: null, turn: 0 };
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
    clearTimeout(shown.wait);
    shown = null;
    usage.closed();
    closePhotoMenu();
    const dialog = box();
    dialog.classList.remove('active');
    replaceContent(part('pic'));
    replaceContent(part('menu'));
    releaseFocus(dialog);
}
