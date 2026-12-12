/**
 * The phone's Recent (docs/plans/recent-redesign.md, cut B; the owner, 2026-12-12: "recent having a special button on the
 * bottom next to home, so recent photos can pop in easier"): the second tab, the folders holding the photos taken last,
 * newest first, from the reply the desktop's Recent reads (GET /api/library/recent-folders through
 * web/common/recent-folders.js; the server chooses the folders, each one's picks and the cloud, and withholds a viewer's
 * hidden photos). The newest folder a big cover at the top, its title, dates and count over it; the cloud of who and what
 * is on them a row of chips that scrolls sideways, a chip narrowing the list to the folders holding a photo with it
 * (`among`, the cloud kept), pressed again or "Only X · Show all" showing them all; then a card a folder, its cover, date
 * chip and count; Show more asks the next PAGE. A cover or card opens that folder's own photos in the Grid, a step of
 * history, so Back is Recent again; the top cover and each card offer Slideshow (web/common/slideshow.js; none for a folder
 * of clips alone) and Share (Today's image export, web/common/today-export.js), as the desktop's do.
 *
 * The screen is read afresh each time it is shown (a folder indexed since is in it), as many folders as were drawn, the
 * reply held drawn meanwhile, so Back from a folder is never a blank screen. Each ask is numbered (state.recent.asked):
 * only the reply to the last is drawn; another library is another page (goToLibrary), so nothing of one is drawn on another.
 * A read that fails says so with Try again and keeps what was drawn; Show more that fails says so and is offered again.
 *
 * Each picture drawn is seen once half of it has been on screen a second (web/common/usage.js); the slideshow counts what
 * it shows. Leaving the screen puts the slideshow and the export away.
 */
import { api, failureSaid } from './common/api.js';
import { buildElement, replaceContent } from './common/dom.js';
import { photoFileUrl } from './common/file-addresses.js';
import { RECENT_LIMITS, folderExport, folderIds, folderPicture, hasPhotos, heldReply, joinedReply, recentPath, spanSaid, whenChip }
    from './common/recent-folders.js';
import { closeSlideshow, openSlideshow } from './common/slideshow.js';
import { closeExport, openExport } from './common/today-export.js';
import { cssOf, treatmentFor } from './common/today-treatment.js';
import { usage } from './common/usage.js';
import { leafOf } from './common/vocabulary.js';
import { countSaid, deviceDate } from './format.js';
import { state } from './mobile-state.js';
import { openScreen } from './mobile-screens.js';
import { viewOf } from './mobile-browse.js';

/** How many folders the first page and each Show more ask. */
const PAGE = RECENT_LIMITS[0];
/** The width of the top cover's copy, swapped in for its thumbnail once loaded. */
const COVER_PX = 1080;

const byId = (id) => document.getElementById(id);

/** How many folders a fresh read asks: as many as are drawn, to the next the server takes (at most its last). */
function recentLimitFor(reply) {
    const drawn = reply ? reply.folders.length : 0;
    return RECENT_LIMITS.find(limit => limit >= drawn) || RECENT_LIMITS[RECENT_LIMITS.length - 1];
}

/** A folder's own photos in the Grid, as Library opens a folder: a step of history, Back returns here. */
function openRecentFolder(folder) {
    openScreen('grid', viewOf({ kind: 'folder', value: folder.path, recursive: false }));
}

/** The line under the cards: the failure, the wait, or why there is nothing. */
function drawRecentSaid() {
    const { reply, failed, failedMore, busy, among } = state.recent;
    const folders = reply ? reply.folders : [];
    let said = failed;
    if (!said && busy && !reply) said = 'Loading...';
    else if (!said && reply && !folders.length) said = among ? `No folder of these holds a photo with ${among.named}.` : 'No photo of this library has a Date Taken yet.';
    byId('recent-said').textContent = said;
    byId('recent-said').classList.toggle('problem-text', Boolean(failed));
    byId('recent-retry').classList.toggle('hidden', !failed || failedMore);
    // Not offered while a read is out: the list it would page may be on its way out (a chip pressed).
    byId('recent-more').classList.toggle('hidden', !(reply && reply.more) || busy);
    byId('recent-screen').setAttribute('aria-busy', String(busy));
}

/** The folder's photos large, one after another; only the last ask, while Recent is shown, opens it. */
function showRecentFolder(folder) {
    const asked = ++state.recent.shown;
    const stillHere = () => asked === state.recent.shown && state.screen === 'recent';
    return folderIds(folder).then(ids => {
        if (stillHere()) openSlideshow(ids, 0, { label: folder.title });
    }, err => {
        if (!stillHere()) return;
        byId('recent-said').textContent = failureSaid(err, 'The photos of this folder could not be read.');
        byId('recent-said').classList.add('problem-text');
    });
}

/** Slideshow (none for clips alone) and Share of a folder, as buttons of `className`. */
function recentActions(folder, className) {
    const button = (text, label, act) => {
        const made = buildElement('button', { className, text, attrs: { type: 'button', 'aria-label': label } });
        made.addEventListener('click', (event) => { event.stopPropagation(); act(); });
        return made;
    };
    return [
        hasPhotos(folder) ? button('Slideshow', `Show the photos of ${folder.title} large, one after another`, () => showRecentFolder(folder)) : null,
        button('Share', `Share ${folder.title} as a picture`,
            () => openExport(folderExport(folder, state.recent.today, state.recent.reply.people, state.recent.treatment))),
    ].filter(Boolean);
}

/** A pick's picture, seen once it has been half on screen a second. */
function recentPicture(pick, boxAspect, className = '') {
    const img = folderPicture(pick, boxAspect, className);
    usage.watch(img, pick.id);
    return img;
}

/** The newest folder, large: its cover (the 1,080 px copy once loaded; a clip its poster), chip, title, dates and count. */
function drawRecentTop(folder) {
    const top = byId('recent-top');
    top.classList.toggle('hidden', !folder);
    if (!folder) return replaceContent(top);
    const [cover] = folder.picks;
    const img = recentPicture(cover, 4 / 5, 'recent-top-pic');
    if (cover.kind !== 'video') {
        const large = new Image();
        large.addEventListener('load', () => { if (img.isConnected) img.src = large.src; }, { once: true });
        large.src = photoFileUrl(cover, COVER_PX);
    }
    const open = buildElement('button', { className: 'recent-top-cover', attrs: { type: 'button', 'aria-label': `Open ${folder.title}` } }, [
        img,
        buildElement('span', { className: 'recent-top-words' }, [
            buildElement('span', { className: 'recent-top-chip', text: `Newest · ${whenChip(folder.newest, state.recent.today)}` }),
            buildElement('b', { className: 'recent-top-title', text: folder.title }),
            buildElement('span', { text: `${spanSaid(folder.newest, folder.oldest)} · ${countSaid(folder.count)}` }),
        ]),
    ]);
    open.addEventListener('click', () => openRecentFolder(folder));
    return replaceContent(top, open, buildElement('div', { className: 'recent-actions' }, recentActions(folder, 'today-chip')));
}

function recentCard(folder) {
    const [cover] = folder.picks;
    const card = buildElement('article', { className: 'recent-card', data: { path: folder.path } }, [
        buildElement('button', { className: 'recent-card-cover', attrs: { type: 'button', 'aria-label': `Open ${folder.title}` } }, [
            cover ? recentPicture(cover, 4 / 3) : null,
            cover && cover.kind === 'video' ? buildElement('span', { className: 'today-play', attrs: { 'aria-hidden': 'true' } }) : null,
        ]),
        buildElement('div', { className: 'recent-card-about' }, [
            buildElement('b', { className: 'recent-name', text: folder.title }),
            buildElement('span', { className: 'recent-when', text: `${whenChip(folder.newest, state.recent.today)} · ${countSaid(folder.count)}` }),
        ]),
        buildElement('div', { className: 'recent-actions' }, recentActions(folder, 'today-chip')),
    ]);
    card.querySelector('.recent-card-cover').addEventListener('click', () => openRecentFolder(folder));
    return card;
}

/** How a chip names a cloud item: a person their name, a keyword its leaf. */
const recentNamed = (item) => (item.kind === 'person' ? item.name : leafOf(item.tag));

/** Is Recent narrowed to `source`? */
const recentNarrowedTo = (source) => {
    const { among } = state.recent;
    return Boolean(among) && among.source.kind === source.kind && String(among.source.value) === String(source.value);
};

/** The cloud's chips, the one Recent is narrowed to pressed, and "Only X · Show all" over the cards. */
function drawRecentChips() {
    const { cloud, among } = state.recent;
    const items = cloud ? cloud.items : [];
    byId('recent-chips').classList.toggle('hidden', !items.length);
    replaceContent(byId('recent-chips'), ...items.map((item, at) => buildElement('button', {
        className: 'today-chip', text: recentNamed(item), data: { at },
        attrs: { type: 'button', 'aria-pressed': String(recentNarrowedTo(item.source)) },
    })));
    byId('recent-all').classList.toggle('hidden', !among);
    byId('recent-all').textContent = among ? `Only ${among.named} · Show all` : '';
}

/** Draw the reply held: the top cover, the chips, the cards; `added`, Show more's folders, appended to the cards. */
function drawRecent(added = null) {
    const { reply } = state.recent;
    state.recent.today = deviceDate();
    if (added) byId('recent-list').append(...added.map(recentCard));
    else {
        const folders = reply ? reply.folders : [];
        const first = folders.length && folders[0].picks.length ? folders[0] : null;
        drawRecentTop(first);
        replaceContent(byId('recent-list'), ...folders.slice(first ? 1 : 0).map(recentCard));
    }
    drawRecentChips();
    drawRecentSaid();
}

/**
 * Ask the folders: `limit` from the top (narrowed or not), or (`more`) the next PAGE of the list drawn (its own `among`),
 * appended; `keep`, a read afresh that does not replace more folders than it returns (Show more went past the server's last limit).
 */
function askRecent({ more = false, limit = PAGE, keep = false } = {}) {
    const recent = state.recent;
    const asked = ++recent.asked;
    const held = recent.reply;
    const offset = more && held ? held.folders.length : 0;
    const among = offset ? held.among : recent.among;
    recent.busy = true;
    drawRecentSaid();
    return api.fetch(recentPath(more ? PAGE : limit, offset, among))
        .then(res => api.answered(res, 'The recent folders could not be read.'))
        .then(answer => {
            if (asked !== recent.asked) return;
            Object.assign(recent, { busy: false, failed: '', failedMore: false });
            if (offset) {
                recent.reply = joinedReply(held, answer);
                drawRecent(answer.folders);
                return;
            }
            if (keep && held && held.among === among && held.folders.length > answer.folders.length) return drawRecentSaid();
            if (answer.cloud) recent.cloud = answer.cloud;
            recent.reply = heldReply(answer, among);
            drawRecent();
        }, err => {
            if (asked !== recent.asked) return;
            // What was drawn stays; the failure is said, with Try again for the folders, Show more again for its page.
            Object.assign(recent, { busy: false, failed: failureSaid(err, 'The recent folders could not be read: the server did not answer.'), failedMore: Boolean(offset) });
            // A chip's read that failed leaves the folders of the list drawn: the chips say that list's.
            if (!offset && held) recent.among = held.among;
            drawRecentChips();
            drawRecentSaid();
        });
}

/** Narrow the folders to a cloud item's (`among`, {source, named}), or show them all (null): read again from the top. */
function narrowRecent(among) {
    state.recent.among = among;
    drawRecentChips();
    return askRecent();
}

/** Recent shown (its tab, Back from a folder, a reload): what is held drawn at once, and read afresh as many as it holds. */
export function showRecent() {
    const recent = state.recent;
    if (!recent.treatment) {
        // Today's look: the foot under the cover's words, the shade (cssOf), as Today's screen sets them.
        recent.treatment = treatmentFor({ reduceMotion: window.matchMedia('(prefers-reduced-motion: reduce)').matches });
        Object.entries(cssOf(recent.treatment)).forEach(([name, value]) => byId('recent-screen').style.setProperty(name, value));
    }
    if (recent.reply) drawRecent();
    return askRecent({ limit: recentLimitFor(recent.reply), keep: true });
}

/** Another screen shown: the slideshow and the export put away, and no slideshow asked here opens after it. */
export function leaveRecent() {
    state.recent.shown += 1;
    closeSlideshow();
    closeExport();
}

export function wireRecent() {
    byId('recent-retry').addEventListener('click', () => askRecent({ limit: recentLimitFor(state.recent.reply), keep: true }));
    byId('recent-more').addEventListener('click', () => { if (!state.recent.busy) askRecent({ more: true }); });
    byId('recent-all').addEventListener('click', () => narrowRecent(null));
    byId('recent-chips').addEventListener('click', (event) => {
        const chip = event.target.closest('.today-chip');
        const item = chip && state.recent.cloud && state.recent.cloud.items[Number(chip.dataset.at)];
        if (item) narrowRecent(recentNarrowedTo(item.source) ? null : { source: item.source, named: recentNamed(item) });
    });
}
