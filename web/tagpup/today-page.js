/**
 * On This Day's desktop page (docs/plans/on-this-day.md, cut 5a): the device's date -- or one picked -- in every past
 * year, as a day, a week or a month (GET /api/today; the server chooses the window, the cards, the hero and the
 * fallback), drawn as the stage (today-stage.js) over a wall of collage cards (today-wall.js). It is Home (cut 8;
 * DECISIONS 2026-12-08, THE DESKTOP OPENS ON HOME): the rail's first entry, and what the page opens on when its address
 * names nothing else (no view, no folder, no hash); the rail's Browse goes back to what was open under it. The address
 * says it is open, `#today` (web/common/rail.js showHash, no step of history): a reload stays on it, another page's
 * rail and the pill's other library open it so, and the rail marks it current. A grid opened from it (a card, a cloud
 * item) is a new place in the history whose address drops the hash (history-entries.js pushEntry), which
 * closes Home and leaves it for Back to return to.
 *
 * Each press of the date or the width sends a request, numbered (state.today.asked), with the library the page was on
 * when it was sent: only the reply to the last, for the library still open, is drawn. A fallback says what is shown and
 * why; a read that fails says so in a sentence. The page keeps its date past midnight and offers "Today" once it has
 * passed. Under the stage its cloud (today-cloud.js), whose item narrows Today to the photos holding it (`narrowToday`:
 * the same window, asked again with `among`; a new date or width shows them all); a print shown large (today-lightbox.js); a photo, a person or the
 * day hidden from Today and the toast's Undo (today-hiding.js), and what is hidden, inside Today (today-hidden.js). Share
 * (the bar's, the window; the print shown large's, that photo) opens the image export (web/common/today-export.js).
 */
import { api, libraryIn } from './common/api.js';
import { buildElement, replaceContent } from './common/dom.js';
import { cssOf, treatmentFor } from './common/today-treatment.js';
import { closeExport, openExport, windowWords } from './common/today-export.js';
import { agoSaid, deviceDate, monthDaySaid, monthSaid, whenSaid } from './format.js';
import { state } from './state.js';
import { titleBack, titleOver } from './page-title.js';
import { memberLabel, viewSpecFromSearch } from './library-source.js';
import { isOpen, openLibraryView } from './library-view.js';
import { drawStage, stopStage } from './today-stage.js';
import { drawWall } from './today-wall.js';
import { askCloud, cloudGrid, drawCloud, sameItem, wireCloud } from './today-cloud.js';
import { closeLightbox, openLightbox, wireLightbox } from './today-lightbox.js';
import { dropToast, hideFromToday } from './today-hiding.js';
import { askHidden, closeHidden, wireHidden } from './today-hidden.js';
import { showHash } from './common/rail.js';
import { showCrumb } from './today-crumb.js';

const byId = (id) => document.getElementById(id);

/** Is a reply to request `asked`, sent from `library`, still the one to draw? */
function current(asked, library) {
    return state.today.open && asked === state.today.asked && library === libraryIn(window.location.pathname);
}

/** The controls as the state says: the date, the width pressed, "Today" once the date shown is not the device's. */
function showControls() {
    byId('today-date').value = state.today.date;
    byId('today-date').max = deviceDate();
    byId('today-now').hidden = state.today.date === deviceDate();
    document.querySelectorAll('#today-page [data-scope]').forEach(button => {
        button.setAttribute('aria-pressed', String(button.dataset.scope === state.today.scope));
    });
    // The day asked, offered to hide when it holds what is shown (not under a fallback: that day is empty already).
    const { reply } = state.today;
    const hideDay = byId('today-hide-day');
    hideDay.hidden = !(reply && !reply.fallback && reply.years.length);
    hideDay.textContent = `Hide ${monthDaySaid(state.today.date.slice(5))} from Today`;
    byId('today-share').hidden = !(reply && reply.years.length);
}

/** The page's ways of saying a card's distance, a window, a photo's date, a month-day and a month (today-export.js). */
const WORDS = Object.freeze({ ago: agoSaid, label: memberLabel, when: whenSaid, monthDay: monthDaySaid, month: monthSaid });

/** The image export of what Today shows, starting on `focus` (the window, a year, a photo). */
function shareToday(focus) {
    openExport({
        reply: state.today.reply, md: state.today.date.slice(5), treatment: state.today.treatment, scope: state.today.scope,
        ...focus, words: WORDS,
    });
}

/** The address's hash while Today is open (the rail's On This Day, web/common/rail.js RAIL_ENTRIES). */
const TODAY_HASH = '#today';

/** The widths a place may name. */
const SCOPES = ['day', 'week', 'month'];

/**
 * Today as it is left for a new place, kept in the place it was shown over (owner 2026-12-11): its date, its width, the
 * item it is narrowed to, the cloud's sort, where it was scrolled to and the print shown large (`pick`, an id, or null).
 * Back, Forward or the crumb onto that place shows it so again (`cameBack`), after a reload of the place left to as well.
 */
function keepAsLeft(pick) {
    const { date, scope, among, raw } = state.today;
    const scrollTop = Math.round(byId('today-page').scrollTop);
    try {
        window.history.replaceState({ ...(window.history.state || {}), todayLeft: { date, scope, among, raw, scrollTop, pick } }, '');
    } catch (err) {
        console.error('Could not remember how On This Day was left:', err);
    }
}

/**
 * Leave Today for the Library grid of `spec` (a card's window, a cloud item's search, a print's folder with `pick` the id
 * of the print shown large): its new place closes Today (pushEntry), once any question about the photo open under it is
 * answered, and keeps Today as it was left for Back; the grid already open under it is shown.
 */
export function leaveTodayFor(spec, { pick = null } = {}) {
    if (isOpen(spec)) return closeToday();
    if (state.today.open) keepAsLeft(pick);
    return openLibraryView(spec);
}

/**
 * Today shown again on a place it was left from (`left`, the place's `todayLeft`, or nothing): the date, width, narrowing
 * and sort it had, and its scroll and print shown large put back once its reply is drawn (`putBack`). A place that names
 * none (Home opened on it, or another load's) keeps what the page holds.
 */
function cameBack(left) {
    state.today.restore = null;
    if (!left || typeof left !== 'object') return;
    if (typeof left.date === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(left.date)) state.today.date = left.date;
    if (SCOPES.includes(left.scope)) state.today.scope = left.scope;
    state.today.among = left.among && left.among.source ? left.among : null;
    state.today.raw = left.raw === true;
    state.today.restore = { scrollTop: Number(left.scrollTop) || 0, pick: Number.isInteger(left.pick) ? left.pick : null };
}

/** The first reply drawn after a return: Today scrolled to where it was left, its print shown large again. */
function putBack() {
    const { restore } = state.today;
    state.today.restore = null;
    if (!restore) return;
    byId('today-page').scrollTop = restore.scrollTop;
    if (restore.pick !== null) openLightbox(restore.pick);
}

/** The line under the stage: the failure, else the fallback's reason (with the Library offered when nothing is dated). */
function showSaid() {
    const said = byId('today-said');
    const { reply, failed, among } = state.today;
    said.classList.toggle('problem', Boolean(failed));
    if (failed) return replaceContent(said, failed);
    if (among && reply && !reply.years.length) return replaceContent(said, `None of these photos has ${among.named} now.`);
    if (!reply || !reply.fallback) return replaceContent(said);
    if (reply.fallback.shown !== 'none') return replaceContent(said, reply.fallback.reason);
    const open = buildElement('button', { className: 'today-pill', text: 'Open the library', attrs: { type: 'button' } });
    open.addEventListener('click', () => leaveTodayFor({ kind: 'all', value: null, recursive: false }));
    return replaceContent(said, reply.fallback.reason, ' ', open);
}

function drawToday() {
    const { reply } = state.today;
    showControls();
    showSaid();
    // The window in words, no years: the span of years is the library's, and each card says its own.
    byId('today-title').textContent = reply && reply.window ? windowWords(reply, state.today.date.slice(5), state.today.scope, WORDS) : '';
    drawStage(reply);
    // A card narrowed to an item opens the grid of its year and the item: what the card counts.
    const { among } = state.today;
    drawWall(reply, state.today.date.slice(5), state.today.treatment, (window) => leaveTodayFor(among ? cloudGrid(window, among) : window));
    byId('today-page').setAttribute('aria-busy', 'false');
    askCloud();
}

/** A hide or an unhide has landed: Today, its cloud and the Hidden sheet (when open) are read again from the server. */
export function todayChanged() {
    askToday();
    if (state.today.hiddenOpen) askHidden();
}

/**
 * Narrow Today to the photos holding a cloud item (`item`: {source, named}), or show them all again: null, or the item it
 * is narrowed to pressed again. The same date and width, asked again.
 */
export function narrowToday(item) {
    state.today.among = item && !sameItem(state.today.among, item.source) ? item : null;
    state.today.restore = null;
    drawCloud();   // pressed at once, while the photos are asked
    return askToday();
}

/** A new date or width: every photo of it, whatever the last one was narrowed to (its cloud is another). */
function askAnother() {
    state.today.among = null;
    state.today.restore = null;
    return askToday();
}

/** Ask for the date and width the state holds; the reply drawn only if it is still the last asked, of this library. */
export function askToday() {
    const asked = ++state.today.asked;
    const library = libraryIn(window.location.pathname);
    state.today.library = library;
    showControls();
    if (!library) {
        // No library known yet (the remote door's root while the pill goes to one, or asks): a quiet wait, no sentence.
        state.today.reply = null;
        state.today.failed = '';
        drawToday();
        byId('today-page').setAttribute('aria-busy', 'true');
        return Promise.resolve();
    }
    byId('today-page').setAttribute('aria-busy', 'true');
    const [year, month, day] = state.today.date.split('-');
    const { among } = state.today;
    const narrowed = among ? `&among=${encodeURIComponent(JSON.stringify({ kind: among.source.kind, value: among.source.value }))}` : '';
    return api.fetch(`/api/today?md=${month}-${day}&year=${year}&scope=${state.today.scope}${narrowed}`)
        .then(res => api.answered(res, 'Today could not be read.'))
        .then(reply => {
            if (!current(asked, library)) return;
            state.today.reply = reply;
            state.today.failed = '';
            drawToday();
            putBack();
        }, err => {
            if (!current(asked, library)) return;
            state.today.reply = null;
            state.today.restore = null;
            state.today.failed = err && err.said ? err.message : 'Today could not be read: the server did not answer.';
            drawToday();
        });
}

/** "Today" offered once the device's date moves on from the one the page opened on: at the next midnight. */
function offerTodayAtMidnight() {
    clearTimeout(state.today.midnight);
    const now = new Date();
    const next = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1);
    state.today.midnight = setTimeout(() => {
        showControls();
        offerTodayAtMidnight();
    }, next - now);
}

/** Open Today on the device's date (or the date it was left on), the treatment as this device asks. */
export function openToday() {
    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    state.today.treatment = treatmentFor({ reduceMotion: reduce });
    state.today.calm = state.today.treatment.calm;
    const page = byId('today-page');
    Object.entries(cssOf(state.today.treatment)).forEach(([name, value]) => page.style.setProperty(name, value));
    page.classList.toggle('calm', state.today.calm);
    state.today.open = true;
    if (!state.today.date) state.today.date = deviceDate();
    page.hidden = false;
    // The cards drawn when it was left are still there until the reply: shown where they were (a hidden page forgets it).
    if (state.today.restore) page.scrollTop = state.today.restore.scrollTop;
    document.body.classList.add('today-open');
    showHash(TODAY_HASH);
    titleOver('Home');
    showCrumb();
    offerTodayAtMidnight();
    return askToday();
}

/** Back to what was open under Today; nothing it asked is drawn after this. */
export function closeToday() {
    state.today.open = false;
    closeExport();
    closeLightbox();
    closeHidden();
    dropToast();
    stopStage();
    clearTimeout(state.today.midnight);
    byId('today-page').hidden = true;
    document.body.classList.remove('today-open');
    titleBack();
    // Closed in its place (Browse, Recent, a grid already open under it): the place no longer shows Today to come back to.
    // Left for a new place (pushEntry), the place it was shown over is behind and keeps it.
    if (state.entries.today === state.entries.at) state.entries.today = null;
    if (window.location.hash === TODAY_HASH) showHash('');
    showCrumb();
}

/**
 * Does the address name something to show other than Home: a view (`?view`, even one it cannot read: it says why), a
 * folder (`?path`) or a hash? A deep link -- a folder, a view, a person's -- opens its own page, never Home.
 */
function namesAPlace() {
    return Boolean(window.location.hash) || viewSpecFromSearch(window.location.search) !== null
        || Boolean(new URLSearchParams(window.location.search).get('path'));
}

/**
 * Browse from a Home with nothing under it -- the page opened on Home, no folder or view in its address -- opens the whole
 * library, newest first, in Home's place (the address becomes `?view=all`, no step of history), as the phone's All photos
 * does; a folder or view under Home is what Browse goes back to. It once showed "No Folder Open", and a person had to
 * find All photos in the Folders tree.
 */
function browseFromNothing() {
    if (window.location.hash || namesAPlace() || state.library || state.scannedFolder) return;
    openLibraryView({ kind: 'all', value: null, recursive: false }, { history: 'replace' });
}

/** The bar's "...": its menu open or shut (`open`); shut by a choice in it, a click elsewhere, or Escape. */
function showMore(open) {
    byId('today-more-menu').hidden = !open;
    byId('today-more-open').setAttribute('aria-expanded', String(open));
}

function wireMore() {
    const button = byId('today-more-open');
    const menu = byId('today-more-menu');
    button.addEventListener('click', () => {
        showMore(menu.hidden);
        if (!menu.hidden) menu.querySelector('button:not([hidden])').focus();
    });
    menu.addEventListener('click', (event) => { if (event.target.closest('button')) showMore(false); });
    document.addEventListener('click', (event) => {
        if (!menu.hidden && !menu.contains(event.target) && !button.contains(event.target)) showMore(false);
    });
    menu.addEventListener('keydown', (event) => {
        if (event.key !== 'Escape') return;
        event.stopPropagation();
        showMore(false);
        button.focus();
    });
}

/** The page's controls: the date picked, the width, "Today", hiding the day, and the pointer over the stage. */
export function wireToday() {
    byId('today-date').addEventListener('change', (event) => {
        if (!event.target.value) return;
        state.today.date = event.target.value;
        askAnother();
    });
    document.querySelectorAll('#today-page [data-scope]').forEach(button => button.addEventListener('click', () => {
        state.today.scope = button.dataset.scope;
        askAnother();
    }));
    byId('today-now').addEventListener('click', () => {
        state.today.date = deviceDate();
        askAnother();
    });
    byId('today-hide-day').addEventListener('click', () => {
        const md = state.today.date.slice(5);
        hideFromToday('day', md, `${monthDaySaid(md)}, every year`);
    });
    byId('today-share').addEventListener('click', () => shareToday({ focus: 'window' }));
    wireMore();
    byId('today-lb-share').addEventListener('click', () => {
        const shown = state.today.lightbox;
        if (shown) shareToday({ focus: 'photo', photoId: shown.list[shown.at].pick.id, year: shown.list[shown.at].card.year });
    });
    wireCloud();
    wireLightbox();
    wireHidden();
    // The address opens and closes it: the rail's Home and Browse here (showHash), a new place (pushEntry), Back and
    // Forward, and an address naming it, from another page's rail, once the page is wired and started (this runs while
    // main.js wires it). An address naming nothing else is Home: the page opens on it.
    const followAddress = () => {
        const asked = window.location.hash === TODAY_HASH;
        if (asked && !state.today.open) {
            cameBack(window.history.state && window.history.state.todayLeft);
            openToday();
        }
        else if (!asked && state.today.open) {
            closeToday();
            browseFromNothing();
        }
    };
    window.addEventListener('hashchange', followAddress);
    // Back or Forward between a grid's place and Home's: their addresses differ in more than the hash, and a browser
    // fires no hashchange for that, only popstate. Without this Home's address came back with Home shut, and the rail's
    // Home, current by the address, did nothing.
    window.addEventListener('popstate', followAddress);
    queueMicrotask(() => (namesAPlace() ? followAddress() : showHash(TODAY_HASH)));
}
