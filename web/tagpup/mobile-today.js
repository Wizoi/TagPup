/**
 * The phone's Today (docs/plans/on-this-day.md, cut 6): the first tab and the screen the page opens on. The device's date
 * in every past year (GET /api/today: the server chooses the window, the cards and the fallback), a tile a year, each its
 * best photo's 300 px thumbnail, sharp, swapped for the story's own 1,080 px copy once that has loaded (a tap finds it in
 * the browser's cache; a half tile is 3:4 and covered, so a wide photo is drawn at its height). A copy is asked only when
 * its tile comes near the screen (one IntersectionObserver), once an address, and dropped when a reply of another window
 * is drawn; a copy that never comes (a share asleep) leaves the thumbnail, said by nothing (DECISIONS 2026-12-08, PHONE
 * TODAY'S TILES ARE SHARP). Under them the cloud of the window's people and keywords (GET /api/today/cloud, the phone's
 * 15). A tap on a chip narrows Today to the photos holding it, as the desktop's cloud does (owner 2026-12-11; the same
 * window asked again with `among`, the cloud kept, since it is the window's): the chip pressed, "Only X · Show all" over
 * the tiles; a second tap, Show all, or another date or width shows every photo again.
 *
 * A tile opens its year's story, a step of history (the screen's place `{ year }`; Back closes it): the year's picks one
 * at a time, a segment each, the next after SLIDE_MS (none under Calm); a tap on the left third goes back, elsewhere on;
 * a swipe (web/common/swipe.js, the one swipe) moves a year, a tap after a drag does nothing. A picture shows its
 * thumbnail, blurred, until its 1,080 px copy has loaded, and only the next pick's copy is asked ahead; it fills the
 * screen only when its shape is close to the screen's (fillsFrame), else it is fitted over its own colours
 * (today-colours.js). A clip is its poster, played on a tap of its play mark; never a tile's cover when the year holds a
 * photo.
 *
 * The screen's menu (a sheet, a step of history as the Filter sheet is) holds the day, week or month, the date, the hides
 * (the photo shown, the month-day in every year, a person of the cloud) and the Hidden list with an Unhide each. A hide
 * says so with an Undo (an unhide) and reads Today again. Each read is numbered (state.today.asked): only the reply to
 * the last is drawn, whatever screen is shown; another library is another page. Its Share opens the image export
 * (web/common/today-export.js) on the year of the story open, else the window, over the menu: Back closes both.
 *
 * A tile's picture is seen once half of it has been on screen a second, and the story's pick on show is a photo opened
 * until the story closes or another screen is shown (web/common/usage.js).
 */
import { api, failureSaid } from './common/api.js';
import { can } from './common/me.js';
import { buildElement, replaceContent } from './common/dom.js';
import { photoFileUrl, videoRoute } from './common/file-addresses.js';
import { SLIDE_MS, cropOf, cssOf, fillsFrame, groundOf, treatmentFor } from './common/today-treatment.js';
import { paletteOf } from './common/today-colours.js';
import { closeExport, openExport } from './common/today-export.js';
import { enableSwipeNavigation } from './common/swipe.js';
import { leafOf } from './common/vocabulary.js';
import { agoSaid, deviceDate, monthDaySaid, monthSaid, whenSaid } from './format.js';
import { memberLabel } from './library-source.js';
import { state } from './mobile-state.js';
import { closeSheetStep, openScreen, openSheetStep, replacePlace, sheetShown, upAScreen, whenSheet } from './mobile-screens.js';
import { toast } from './mobile-edit.js';
import { usage } from './common/usage.js';

/** The long side of the copy a story shows (the phone's; the desktop stage asks 1,600), and the cloud's length. */
const HERO_PX = 1080;
const PHONE_CLOUD = 15;
/** How near the screen a tile comes before its copy is asked. */
const TILES_AHEAD = '200px';

const byId = (id) => document.getElementById(id);
const cards = () => (state.today.reply ? state.today.reply.years : []);
/** The index of the year whose story is open, or -1. */
const storyAt = () => (state.screen === 'today' && state.place ? cards().findIndex((card) => card.year === state.place.year) : -1);

/** A card's cover: its first photo, else its first clip's poster. */
const coverOf = (card) => card.picks.find((pick) => pick.kind !== 'video') || card.picks[0];

function sendJson(route, body) {
    return api.fetch(route, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
        .then((res) => api.answered(res, 'the server did not say why.'));
}

/** Does `cloud` (as drawn, or null) describe the window of `reply`? */
const sameWindow = (cloud, reply) => Boolean(cloud && cloud.window && reply.window && cloud.window.value === reply.window.value);

/** Is `source` the item Today is narrowed to? */
const narrowedTo = (source) => {
    const { among } = state.today;
    return Boolean(among) && among.source.kind === source.kind && String(among.source.value) === String(source.value);
};

/**
 * Ask Today of the date and width the state holds, narrowed to `state.today.among` when it names an item; only the reply
 * to the last ask is drawn. `keepCloud` (true: a chip tapped, Show all) keeps the cloud drawn when the window is the same.
 */
export function askToday(keepCloud = false) {
    const today = state.today;
    const asked = ++today.asked;
    const [year, month, day] = today.date.split('-');
    const { among } = today;
    const narrowed = among ? `&among=${encodeURIComponent(JSON.stringify({ kind: among.source.kind, value: among.source.value }))}` : '';
    today.busy = true;
    drawToday();
    return api.fetch(`/api/today?md=${month}-${day}&year=${year}&scope=${today.scope}${narrowed}`)
        .then((res) => api.answered(res, 'Today could not be read.'))
        .then((reply) => {
            if (asked !== today.asked) return;
            today.reply = reply && Array.isArray(reply.years) ? reply : null;
            today.failed = today.reply ? '' : 'Today could not be read.';
            // Narrowed or shown whole again, the window is the same: its cloud is the one drawn, not asked again.
            if (today.reply && !(keepCloud === true && sameWindow(today.cloud, today.reply))) askCloud(asked);
        }, (err) => {
            if (asked !== today.asked) return;
            today.reply = null;
            today.failed = failureSaid(err, 'Today could not be read: the server did not answer.');
        })
        .then(() => {
            if (asked !== today.asked) return;
            today.busy = false;
            drawToday();
        });
}

/**
 * Narrow Today to the photos holding a cloud item (`item`: {source, named}), or show them all again: null, or the item it
 * is narrowed to tapped again. The same date and width, asked again; the chip pressed at once.
 */
function narrowToday(item) {
    state.today.among = item && !narrowedTo(item.source) ? item : null;
    drawCloud();
    return askToday(true);
}

/** A new date or width: every photo of it, whatever the last one was narrowed to (its cloud is another). */
function askAnother() {
    state.today.among = null;
    return askToday();
}

function askCloud(asked) {
    const today = state.today;
    today.cloud = null;
    if (!today.reply.window) return;
    api.fetch(`/api/today/cloud?window=${encodeURIComponent(today.reply.window.value)}&limit=${PHONE_CLOUD}`)
        .then((res) => api.answered(res, ''))
        .then((cloud) => cloud, () => ({ items: [], failed: true }))
        .then((cloud) => {
            if (asked !== today.asked) return;
            today.cloud = cloud;
            drawCloud();
            drawMenu();
        });
}

/** The Hidden list read again (the sheet opened, a hide or an Undo landed). */
function askHidden() {
    const today = state.today;
    const asked = ++today.hiddenAsked;
    api.fetch('/api/today/hidden').then((res) => api.answered(res, 'The hidden list could not be read.'))
        .then((hidden) => ({ ...hidden, failed: '' }), (err) => ({ photos: [], people: [], days: [], failed: err.message }))
        .then((hidden) => {
            if (asked !== today.hiddenAsked) return;
            today.hidden = hidden;
            drawMenu();
        });
}

function tileOf(card, at) {
    const cover = coverOf(card);
    // A clip is its poster: it has no copy to swap in.
    const copy = cover.kind === 'video' ? {} : { copy: photoFileUrl(cover, HERO_PX) };
    // A copy already loaded is the picture drawn again: a rebuilt tile never blinks back to the thumbnail (#4119).
    const src = copy.copy && state.today.copies.get(copy.copy) === true ? copy.copy : api.image(cover.thumb);
    const tile = buildElement('button', { className: 'today-tile', attrs: { type: 'button' }, data: { at } }, [
        buildElement('img', { className: 'today-tile-pic', attrs: { alt: '', loading: 'lazy', decoding: 'async', src }, data: copy }),
        buildElement('span', { className: 'today-tile-words' }, [
            buildElement('b', { text: agoSaid(card.ago) }),
            buildElement('span', { text: card.title ? `${card.year} · ${card.title}` : String(card.year) }),
        ]),
    ]);
    usage.watch(tile, cover.id);
    return tile;
}

/** Tile picture `pic` came near the screen: its sized copy asked (once an address), shown in place of the thumbnail once loaded. */
function sharpen(pic) {
    const url = pic.dataset.copy;
    const held = state.today.copies.get(url);
    if (held === true) {
        pic.src = url;
        return;
    }
    const copy = held || new Image();
    copy.addEventListener('load', () => {
        state.today.copies.set(url, true);
        if (pic.isConnected) pic.src = url;
    }, { once: true });
    if (!held) {
        state.today.copies.set(url, copy);
        copy.src = url;
    }
}

/** Watch the tiles drawn: the copies of tiles no longer drawn dropped (one on its way stopped), the rest asked when near. */
function watchTiles() {
    const pics = [...byId('today-years').querySelectorAll('.today-tile-pic[data-copy]')];
    const wanted = new Set(pics.map((pic) => pic.dataset.copy));
    for (const [url, held] of state.today.copies) {
        if (wanted.has(url)) continue;
        if (held !== true) held.src = '';
        state.today.copies.delete(url);
    }
    state.today.near.disconnect();
    pics.forEach((pic) => state.today.near.observe(pic));
}

/** The line under the heading: the failure, the fallback's reason, Loading, or a day with nothing. */
function drawSaid() {
    const { reply, failed, busy, among } = state.today;
    let said = failed;
    if (!said && busy && !reply) said = 'Loading...';
    else if (!said && among && reply && !reply.years.length) said = `None of these photos has ${among.named} now.`;
    else if (!said && reply && reply.fallback) said = reply.fallback.reason;
    else if (!said && reply && !reply.years.length) said = 'No photos from past years to show.';
    byId('today-said').textContent = said;
    byId('today-said').classList.toggle('problem-text', Boolean(failed));
    byId('today-retry').classList.toggle('hidden', !failed);
}

/**
 * The heading's window: the day or days asked, over the years of the photos shown. The reply's window spans the years the
 * server searched, from the library's first, so one photo dated 1970 made every heading "December 13, 1970 to 2025".
 */
function headingWindow(reply) {
    const years = reply.years.map(card => card.year).filter(Number.isInteger);
    if (reply.window.kind !== 'day' || !years.length) return reply.window;
    return { ...reply.window, value: String(reply.window.value).replace(/,\d+\.\.\d+$/, `,${Math.min(...years)}..${Math.max(...years)}`) };
}

function drawToday() {
    const { reply } = state.today;
    byId('today-heading').textContent = reply && reply.window ? memberLabel(headingWindow(reply)) : '';
    byId('today-screen').setAttribute('aria-busy', String(state.today.busy));
    drawSaid();
    replaceContent(byId('today-years'), ...cards().map(tileOf));
    watchTiles();
    drawCloud();
    drawStory();
    drawMenu();
}

/** How a chip names a cloud item: a person their name, a keyword its leaf. */
const namedOf = (item) => (item.kind === 'person' ? item.name : leafOf(item.tag));

/** The cloud as the state holds it, the item Today is narrowed to pressed, and "Only X · Show all" over the tiles. */
function drawCloud() {
    const { cloud, among } = state.today;
    const items = cloud ? cloud.items : [];
    byId('today-all').classList.toggle('hidden', !among);
    byId('today-all').textContent = among ? `Only ${among.named} · Show all` : '';
    replaceContent(byId('today-cloud'), ...items.map((item, at) => buildElement('button', {
        className: `today-chip today-chip-${at < 3 ? 'big' : at < 8 ? 'mid' : 'small'}`,
        text: namedOf(item), attrs: { type: 'button', 'aria-pressed': String(narrowedTo(item.source)) }, data: { at },
    })));
    byId('today-cloud-said').textContent = cloud && cloud.failed ? 'The people and keywords of these photos could not be read.' : '';
}

/** The 1,080 px copy of `pick` asked; `then(img)` once it has loaded. */
function large(pick, then = null) {
    const img = new Image();
    if (then) img.addEventListener('load', () => then(img), { once: true });
    img.src = photoFileUrl(pick, HERO_PX);
}

/** The story of the year the screen's place names, at its pick state.today.at; none (the tiles) when there is no place. */
function drawStory() {
    const today = state.today;
    clearTimeout(today.timer);
    const index = storyAt();
    const player = byId('today-story');
    player.classList.toggle('hidden', index < 0);
    if (index < 0) {
        storyClosed();
        return;
    }
    const card = cards()[index];
    const at = Math.min(today.at, card.picks.length - 1);
    const pick = card.picks[at];
    today.at = at;
    replaceContent(byId('today-segments'), ...card.picks.map((each, i) => buildElement('span', {
        className: i < at ? 'done' : i === at ? 'on' : '' }, [buildElement('i')])));
    byId('today-ago').textContent = agoSaid(card.ago);
    byId('today-when').textContent = whenSaid(pick.taken);
    byId('today-caption').textContent = card.title || '';
    const clip = pick.kind === 'video';
    const aspect = pick.width && pick.height ? pick.width / pick.height : 0;
    const box = player.clientHeight ? player.clientWidth / player.clientHeight : 0;
    player.classList.toggle('fit', !fillsFrame(aspect, box));
    const [x, y] = cropOf(pick.focus, aspect, box);
    const picture = byId('today-picture');
    picture.style.objectPosition = `${x}% ${y}%`;
    picture.classList.toggle('small', !clip);
    if (picture.dataset.id !== String(pick.id)) picture.classList.add('waiting');   // never the pick before under its words
    picture.dataset.id = String(pick.id);
    picture.src = api.image(pick.thumb);
    usage.opened(pick.id);
    replaceContent(byId('today-clip'));
    byId('today-play').classList.toggle('hidden', !clip);
    if (!clip) {
        large(pick, (img) => {
            if (picture.dataset.id !== String(pick.id)) return;
            picture.src = img.src;
            picture.classList.remove('small');
        });
    }
    const next = at + 1 < card.picks.length ? card.picks[at + 1] : (cards()[index + 1] || { picks: [] }).picks[0];
    if (next && next.kind !== 'video') large(next);
    player.classList.toggle('calm', today.treatment.calm);
    if (!today.treatment.calm && !sheetShown()) today.timer = setTimeout(() => step(1), SLIDE_MS);
}

/**
 * The story's colours, once a pick, from whichever of its copies loads first: its thumbnail, or its large copy when that
 * was already at hand and replaced the thumbnail before it had loaded (a pick seen before, or asked ahead).
 */
function colour() {
    const picture = byId('today-picture');
    if (picture.dataset.coloured === picture.dataset.id) return;
    picture.dataset.coloured = picture.dataset.id;
    const { colours, fill } = paletteOf(picture, () => document.createElement('canvas'));
    const player = byId('today-story');
    player.style.setProperty('--today-bands', groundOf(colours));
    player.style.setProperty('--today-fill', `url("${fill}")`);
}

/** The story at year `index`, pick `at`: the place moved when the year changes (no new step), else drawn again. */
function storyTo(index, at) {
    state.today.at = at;
    const year = cards()[index].year;
    if (year !== state.place.year) replacePlace({ year });
    else drawStory();
}

/** `n` picks on (1) or back (-1), across years; on from the last pick of the last year closes the story. */
function step(n) {
    let index = storyAt();
    if (index < 0) return;
    let at = state.today.at + n;
    if (at >= cards()[index].picks.length) [index, at] = [index + 1, 0];
    else if (at < 0) [index, at] = index > 0 ? [index - 1, cards()[index - 1].picks.length - 1] : [0, 0];
    if (index >= cards().length) upAScreen();
    else storyTo(index, at);
}

/** A swipe: the next year (1) or the one before (-1), at its first pick. */
function yearStep(n) {
    const index = storyAt() + n;
    if (storyAt() >= 0 && index >= 0 && index < cards().length) storyTo(index, 0);
}

function play() {
    const index = storyAt();
    if (index < 0) return;
    const pick = cards()[index].picks[state.today.at];
    clearTimeout(state.today.timer);
    replaceContent(byId('today-clip'), buildElement('video', { className: 'today-video', attrs: {
        controls: true, autoplay: true, playsinline: true, poster: api.image(pick.thumb), src: api.url(videoRoute(pick)) } }));
    byId('today-play').classList.add('hidden');
}

function hideButton(text, body, said) {
    return buildElement('button', { className: 'today-hide', text, attrs: { type: 'button' }, data: { hide: JSON.stringify(body), said } });
}

function hiddenRow(content, body) {
    return buildElement('div', { className: 'today-hidden-row' }, [content,
        buildElement('button', { className: 'today-unhide', text: 'Unhide', attrs: { type: 'button' }, data: { unhide: JSON.stringify(body) } })]);
}

/** The menu as the state says: the width pressed, the date, the hides it offers and the Hidden list. */
function drawMenu() {
    if (!sheetShown() || state.screen !== 'today') return;
    const today = state.today;
    for (const button of byId('today-sheet').querySelectorAll('[data-scope]')) {
        button.setAttribute('aria-pressed', String(button.dataset.scope === today.scope));
    }
    byId('today-date').value = today.date;
    byId('today-date').max = deviceDate();
    byId('today-now').classList.toggle('hidden', today.date === deviceDate());
    byId('today-share').classList.toggle('hidden', !cards().length);
    const index = storyAt();
    const pick = index >= 0 ? cards()[index].picks[today.at] : null;
    const md = today.date.slice(5);
    const people = (today.cloud ? today.cloud.items : []).filter((item) => item.kind === 'person');
    replaceContent(byId('today-hides'),
        pick ? hideButton(pick.kind === 'video' ? 'This clip' : 'This photo', { photo: pick.id },
            pick.kind === 'video' ? 'the clip' : 'the photo') : null,
        hideButton(`${monthDaySaid(md)}, every year`, { day: md }, monthDaySaid(md)),
        ...people.map((item) => hideButton(item.name, { person: Number(item.person.slice(3)) }, item.name)));
    const hidden = today.hidden;
    const rows = hidden ? [
        ...hidden.photos.map((photo) => hiddenRow(buildElement('img', { className: 'today-hidden-pic', attrs: { alt: 'A hidden photo', src: api.image(photo.thumb) } }), { photo: photo.id })),
        ...hidden.people.map((person) => hiddenRow(buildElement('span', { text: person.name || 'No longer a person' }), { person: person.id })),
        ...hidden.days.map((day) => hiddenRow(buildElement('span', { text: `${monthDaySaid(day)}, every year` }), { day })),
    ] : [];
    replaceContent(byId('today-hidden'), ...rows);
    byId('today-hidden-said').textContent = !hidden ? 'Loading...' : hidden.failed
        || (rows.length ? 'A face no tag names can still show.' : 'Nothing is hidden from Today.');
}

/** Hide (or, `undo`, show again) what `body` names; said with an Undo, Today and the Hidden list read again. */
function hide(body, said, undo = false) {
    return sendJson(undo ? '/api/today/unhide' : '/api/today/hide', body).then(() => {
        if (!undo) toast(`Hidden from Today: ${said}.`, () => hide(body, said, true));
        askToday();
        if (sheetShown()) askHidden();
    }, (err) => toast(`${undo ? 'Not shown again' : 'Not hidden'}: ${err.message}`));
}

/** The menu's step shown or gone (its button, Back, a reload): the sheet and its scrim as it says. */
function sheetStep(open) {
    const shown = open && state.screen === 'today';
    if (!shown) closeExport();   // the export is opened from the menu: its step's Back takes both
    byId('today-sheet').classList.toggle('hidden', !shown);
    byId('today-scrim').classList.toggle('hidden', !shown);
    if (shown) {
        clearTimeout(state.today.timer);
        if (can('admin')) askHidden();   // the hidden list is the admin's: not asked for anyone else (#4318)
        drawMenu();
    } else if (state.screen === 'today') drawStory();
}

/** Today shown (opened, a tab, Back, a story's place moved): asked on its first showing, else drawn as it is. */
export function showToday() {
    const today = state.today;
    if (today.date) return drawToday();
    today.date = deviceDate();
    today.treatment = treatmentFor({ reduceMotion: window.matchMedia('(prefers-reduced-motion: reduce)').matches });
    const screen = byId('today-screen');
    Object.entries(cssOf(today.treatment)).forEach(([name, value]) => screen.style.setProperty(name, value));
    return askToday();
}

/** The story's pick is no longer on show: its view closed, and no other's. */
function storyClosed() {
    const shown = byId('today-picture').dataset.id;
    if (shown) usage.closed(Number(shown));
}

/** Another screen shown: the story's turning stops, and its pick is no longer on show. */
export function leaveToday() {
    clearTimeout(state.today.timer);
    storyClosed();
}

function chosen(event, selector) {
    return event.target.closest(selector);
}

export function wireToday() {
    whenSheet(sheetStep);
    state.today.near = new IntersectionObserver((entries) => entries.forEach((entry) => {
        if (!entry.isIntersecting) return;
        state.today.near.unobserve(entry.target);
        sharpen(entry.target);
    }), { rootMargin: TILES_AHEAD });
    byId('today-years').addEventListener('click', (event) => {
        const tile = chosen(event, '.today-tile');
        if (!tile || !cards()[Number(tile.dataset.at)]) return;
        state.today.at = 0;
        openScreen('today', { year: cards()[Number(tile.dataset.at)].year });
    });
    const player = byId('today-story');
    enableSwipeNavigation(player, yearStep);
    for (const [id, n] of [['today-back', -1], ['today-next', 1]]) {
        byId(id).addEventListener('click', () => {
            if (player.dataset.dragged) delete player.dataset.dragged;   // the end of a swipe, not a tap
            else step(n);
        });
    }
    byId('today-close').addEventListener('click', upAScreen);
    byId('today-play').addEventListener('click', play);
    for (const type of ['load', 'error']) byId('today-picture').addEventListener(type, () => byId('today-picture').classList.remove('waiting'));
    byId('today-picture').addEventListener('load', colour);
    byId('today-retry').addEventListener('click', askToday);
    byId('today-cloud').addEventListener('click', (event) => {
        const chip = chosen(event, '.today-chip');
        const item = chip && state.today.cloud && state.today.cloud.items[Number(chip.dataset.at)];
        if (item) narrowToday({ source: item.source, named: namedOf(item) });
    });
    byId('today-all').addEventListener('click', () => narrowToday(null));
    for (const button of document.querySelectorAll('.today-menu-open')) button.addEventListener('click', () => openSheetStep());
    byId('today-scrim').addEventListener('click', closeSheetStep);
    byId('today-date').addEventListener('change', (event) => {
        if (!event.target.value) return;
        state.today.date = event.target.value;
        askAnother();
    });
    byId('today-sheet').addEventListener('click', (event) => {
        const scope = chosen(event, '[data-scope]');
        const hides = chosen(event, '[data-hide]');
        const shows = chosen(event, '[data-unhide]');
        if (scope && scope.dataset.scope !== state.today.scope) {
            state.today.scope = scope.dataset.scope;
            askAnother();
        } else if (chosen(event, '#today-share')) {
            const card = cards()[storyAt()];
            openExport({
                reply: state.today.reply, md: state.today.date.slice(5), treatment: state.today.treatment, scope: state.today.scope,
                focus: card ? 'year' : 'window', year: card ? card.year : null, photoId: card ? card.picks[state.today.at].id : null,
                words: { ago: agoSaid, label: memberLabel, when: whenSaid, monthDay: monthDaySaid, month: monthSaid },
            });
        } else if (chosen(event, '#today-now')) {
            state.today.date = deviceDate();
            askAnother();
        } else if (hides) {
            hide(JSON.parse(hides.dataset.hide), hides.dataset.said);
            closeSheetStep();
        } else if (shows) hide(JSON.parse(shows.dataset.unhide), '', true);
    });
}
