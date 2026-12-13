/**
 * Recent (docs/plans/recent-folders.md; designed, docs/plans/recent-redesign.md, cut A; owner 2026-12-12: "make the new
 * folders pop"): the folders holding the photos taken last, newest first (GET /api/library/recent-folders; the server
 * chooses the folders, their order and each one's picks, by Today's rule), in Home's look: the stage of the newest few
 * (recent-stage.js), the cloud of who and what is on them, and the wall of the rest (recent-wall.js). The rail's entry
 * under Home. The address says it is open, `#recent` (web/common/rail.js showHash, no step of history), as Home's says
 * `#today`. A card, or Open in Browse, opens the folder's photos in the Library grid, a new place in the history whose
 * address drops the hash (history-entries.js pushEntry), which closes Recent and leaves it for Back to return to.
 *
 * How many: "Last 12 / 24 / 48 / 96" (remembered in this browser) and Show more, which asks the next as many after those
 * drawn. The cloud is the first page's; an item pressed narrows Recent to the folders holding a photo with it, the stage
 * too, and pressed again (or "Show all") shows them all; a narrowing that holds no folder says so, the cloud kept.
 *
 * Each ask is numbered (state.recent.asked) and carries the library the page was on when it was sent: only the reply to
 * the last, for the library still open, is drawn. A read that fails says so in a sentence.
 */
import { api, failureSaid, libraryIn } from './common/api.js';
import { RECENT_LIMITS, heldReply, joinedReply, recentPath } from './common/recent-folders.js';
import { buildElement, replaceContent } from './common/dom.js';
import { leafOf } from './common/vocabulary.js';
import { showHash } from './common/rail.js';
import { cssOf, treatmentFor } from './common/today-treatment.js';
import { closeExport } from './common/today-export.js';
import { deviceDate } from './format.js';
import { state } from './state.js';
import { titleBack, titleOver } from './page-title.js';
import { isOpen, openLibraryView } from './library-view.js';
import { drawStage, stopStage } from './recent-stage.js';
import { drawWall } from './recent-wall.js';
import { closeSlideshow } from './common/slideshow.js';

const byId = (id) => document.getElementById(id);

/** The address's hash while Recent is open (the rail's Recent, web/common/rail.js RAIL_ENTRIES). */
export const RECENT_HASH = '#recent';

/** Where this browser keeps how many folders a page asks (one of RECENT_LIMITS). */
const LIMIT_KEY = 'tagpup.recent.limit';

/** The choice this browser remembers, else the server's default. */
function limitKept() {
    const kept = Number(window.localStorage.getItem(LIMIT_KEY));
    return RECENT_LIMITS.includes(kept) ? kept : 24;
}

/** Leave Recent for the grid of `folder`'s own photos: its new place closes Recent; the grid already open under it is shown. */
function openFolder(folder) {
    const spec = { kind: 'folder', value: folder.path, recursive: false };
    if (isOpen(spec)) return closeRecent();
    return openLibraryView(spec);
}

/** Is a reply to request `asked`, sent from `library`, still the one to draw? */
function current(asked, library) {
    return state.recent.open && asked === state.recent.asked && library === libraryIn(window.location.pathname);
}

/** Does `among` (Recent narrowed to, or null) name `source`? */
const sameItem = (among, source) => Boolean(among) && among.source.kind === source.kind && String(among.source.value) === String(source.value);

function cloudItem(item, top) {
    const named = item.kind === 'person' ? item.name : leafOf(item.tag);
    const pressed = sameItem(state.recent.among, item.source);
    const open = buildElement('button', {
        className: 'today-cloud-open',
        title: pressed ? 'Show every folder again' : `${item.tag}: ${item.count.toLocaleString()} of these photos; only the folders holding it`,
        attrs: { type: 'button', 'aria-pressed': String(pressed) },
    }, [named, ' ', buildElement('span', { className: 'today-cloud-count', text: item.count.toLocaleString() })]);
    open.style.setProperty('--weight', String(top > 0 ? Math.max(item.score, 0) / top : 0));
    open.addEventListener('click', () => narrow(pressed ? null : { source: item.source, named }));
    return buildElement('span', { className: `today-cloud-item is-${item.kind}`, data: { kind: item.kind } }, [open]);
}

function drawCloud() {
    const { cloud, among } = state.recent;
    const items = cloud ? cloud.items : [];
    byId('recent-cloud').hidden = !items.length && !among;
    const all = byId('recent-cloud-all');
    all.hidden = !among;
    all.textContent = among ? `Only ${among.named} · Show all` : '';
    const top = Math.max(0, ...items.map(item => item.score));
    replaceContent(byId('recent-cloud-items'), ...items.map(item => cloudItem(item, top)));
}

function drawControls() {
    document.querySelectorAll('#recent-page [data-limit]').forEach(button => {
        button.setAttribute('aria-pressed', String(Number(button.dataset.limit) === state.recent.limit));
    });
    const { reply } = state.recent;
    // Not offered while the list is read again from the top: the list it would page is on its way out.
    byId('recent-more').hidden = !(reply && reply.more) || state.recent.reading;
}

/** Draw the reply the state holds: `added`, Show more's folders, are appended to the wall; else all is drawn anew. */
function drawRecent(added = null) {
    const { reply, failed, among } = state.recent;
    const said = byId('recent-said');
    said.classList.toggle('problem', Boolean(failed));
    const folders = reply ? reply.folders : [];
    const empty = among ? `No folder of these holds a photo with ${among.named}.` : 'No photo of this library has a Date Taken yet.';
    replaceContent(said, failed || (reply && !folders.length ? empty : ''));
    state.recent.today = deviceDate();
    if (added) drawWall(added, state.recent.today, openFolder, true);
    else {
        drawStage(folders, openFolder);
        drawWall(folders.slice(state.recent.slides.length), state.recent.today, openFolder);
    }
    drawCloud();
    drawControls();
    byId('recent-page').setAttribute('aria-busy', 'false');
}

/** Ask the folders of the library open; `more`: the next page after those drawn, appended. */
export function askRecent({ more = false } = {}) {
    const asked = ++state.recent.asked;
    const library = libraryIn(window.location.pathname);
    if (!library) {
        // No library known yet (the remote door's root while the pill goes to one): a quiet wait, no sentence.
        state.recent.reply = null;
        state.recent.failed = '';
        return Promise.resolve();
    }
    const { limit, reply } = state.recent;
    const offset = more && reply ? reply.folders.length : 0;
    const among = offset ? reply.among : state.recent.among;
    state.recent.reading = !offset;
    byId('recent-page').setAttribute('aria-busy', 'true');
    drawControls();
    return api.fetch(recentPath(limit, offset, among))
        .then(res => api.answered(res, 'The recent folders could not be read.'))
        .then(answer => {
            if (!current(asked, library)) return;
            state.recent.failed = '';
            state.recent.reading = false;
            if (offset) {
                state.recent.reply = joinedReply(reply, answer);
                state.recent.people = state.recent.reply.people;
                return drawRecent(answer.folders);
            }
            if (answer.cloud) state.recent.cloud = answer.cloud;
            state.recent.reply = heldReply(answer, among);
            state.recent.people = answer.people;
            return drawRecent();
        }, err => {
            if (!current(asked, library)) return;
            const said = failureSaid(err, 'The recent folders could not be read: the server did not answer.');
            state.recent.reading = false;
            if (offset) {
                // Show more failed: the folders drawn stay, the failure is said, Show more is offered again.
                state.recent.failed = said;
                const line = byId('recent-said');
                line.classList.add('problem');
                replaceContent(line, said);
                byId('recent-page').setAttribute('aria-busy', 'false');
                return;
            }
            state.recent.reply = null;
            state.recent.failed = said;
            drawRecent();
        });
}

/** Narrow Recent to the folders holding a photo with a cloud item (`among`, {source, named}), or show them all (null). */
export function narrow(among) {
    state.recent.among = among;
    drawCloud();
    return askRecent();
}

/** Open Recent over the page, read afresh each time (a folder indexed since is in it), in this device's treatment. */
export function openRecent() {
    const treatment = treatmentFor({ reduceMotion: window.matchMedia('(prefers-reduced-motion: reduce)').matches });
    Object.assign(state.recent, { open: true, treatment, calm: treatment.calm, limit: limitKept(), among: null, cloud: null });
    const page = byId('recent-page');
    Object.entries(cssOf(treatment)).forEach(([name, value]) => page.style.setProperty(name, value));
    page.classList.toggle('calm', treatment.calm);
    page.hidden = false;
    document.body.classList.add('recent-open');
    showHash(RECENT_HASH);
    titleOver('Recent');
    drawControls();
    return askRecent();
}

/** Back to what was open under Recent; nothing it asked is drawn after this. */
export function closeRecent() {
    state.recent.open = false;
    stopStage();
    closeSlideshow();
    closeExport();
    byId('recent-page').hidden = true;
    document.body.classList.remove('recent-open');
    if (window.location.hash === RECENT_HASH) showHash('');
    titleBack();
}

/** The address opens and closes it: the rail's entries here (showHash), a new place (pushEntry), Back and Forward. */
export function wireRecent() {
    const followAddress = () => {
        const asked = window.location.hash === RECENT_HASH;
        if (asked && !state.recent.open) openRecent();
        else if (!asked && state.recent.open) closeRecent();
    };
    document.querySelectorAll('#recent-page [data-limit]').forEach(button => button.addEventListener('click', () => {
        state.recent.limit = Number(button.dataset.limit);
        window.localStorage.setItem(LIMIT_KEY, String(state.recent.limit));
        drawControls();
        askRecent();
    }));
    byId('recent-more').addEventListener('click', () => { if (!state.recent.reading) askRecent({ more: true }); });
    byId('recent-cloud-all').addEventListener('click', () => narrow(null));
    window.addEventListener('hashchange', followAddress);
    window.addEventListener('popstate', followAddress);
    queueMicrotask(followAddress);
}
