/**
 * Recent (docs/plans/recent-folders.md; owner 2026-12-11, "seeing recent folders"): the folders holding the photos taken
 * last, newest first, each a card of its newest photos, its name, its dates and how many photos it holds (GET
 * /api/library/recent-folders; the server chooses the folders and their photos, by Date Taken). The rail's entry under Home.
 * The address says it is open, `#recent` (web/common/rail.js showHash, no step of history), as Home's says `#today`: a
 * reload stays on it, another page's rail opens it so, and the rail marks it current. A card opens the folder's photos in
 * the Library grid, a new place in the history whose address drops the hash (history-entries.js pushEntry), which closes
 * Recent and leaves it for Back to return to.
 *
 * Each open sends a request, numbered (state.recent.asked), with the library the page was on when it was sent: only the
 * reply to the last, for the library still open, is drawn. A read that fails says so in a sentence.
 */
import { api, libraryIn } from './common/api.js';
import { buildElement, replaceContent } from './common/dom.js';
import { showHash } from './common/rail.js';
import { state } from './state.js';
import { isOpen, openLibraryView } from './library-view.js';

const byId = (id) => document.getElementById(id);

/** The address's hash while Recent is open (the rail's Recent, web/common/rail.js RAIL_ENTRIES). */
export const RECENT_HASH = '#recent';

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

/** A Date Taken as stored ("2026:12:09 20:27:46", a zone after it in a few) as its day: "Dec 9, 2026"; '' for none. */
export function daySaid(taken) {
    const match = /^(\d{4}):(\d{2}):(\d{2})/.exec(String(taken || ''));
    if (!match) return '';
    const [, year, month, day] = match;
    return `${MONTHS[Number(month) - 1]} ${Number(day)}, ${year}`;
}

/** A folder's dates: its one day, or the span from its oldest photo's to its newest's ("Sep 12 – Dec 2, 2026"). */
export function spanSaid(newest, oldest) {
    const last = daySaid(newest);
    const first = daySaid(oldest);
    if (!first || first === last) return last;
    const sameYear = first.slice(-4) === last.slice(-4);
    return `${sameYear ? first.slice(0, -6) : first} – ${last}`;
}

/** "1 photo", "93 photos". */
function countSaid(count) {
    return count === 1 ? '1 photo' : `${count.toLocaleString()} photos`;
}

/** Leave Recent for the grid of `spec`: its new place closes Recent (pushEntry); the grid already open under it is shown. */
function leaveRecentFor(spec) {
    if (isOpen(spec)) return closeRecent();
    return openLibraryView(spec);
}

/** A folder's card: its newest photos, its name, its dates and its count; a click opens its photos in the grid. */
function folderCard(folder) {
    const thumbs = buildElement('div', { className: 'recent-thumbs' }, folder.photos.map(photo =>
        buildElement('img', { attrs: { src: api.image(photo.thumb), alt: '', loading: 'lazy' } })));
    const card = buildElement('button', { className: 'recent-card', title: folder.path, attrs: { type: 'button' } }, [
        thumbs,
        buildElement('span', { className: 'recent-name', text: folder.name }),
        buildElement('span', { className: 'recent-when', text: `${spanSaid(folder.newest, folder.oldest)} · ${countSaid(folder.count)}` }),
    ]);
    card.addEventListener('click', () => leaveRecentFor({ kind: 'folder', value: folder.path, recursive: false }));
    return card;
}

/** Is a reply to request `asked`, sent from `library`, still the one to draw? */
function current(asked, library) {
    return state.recent.open && asked === state.recent.asked && library === libraryIn(window.location.pathname);
}

function drawRecent() {
    const { reply, failed } = state.recent;
    const said = byId('recent-said');
    said.classList.toggle('problem', Boolean(failed));
    const folders = reply ? reply.folders : [];
    replaceContent(said, failed || (reply && !folders.length ? 'No photo of this library has a Date Taken yet.' : ''));
    replaceContent(byId('recent-list'), ...folders.map(folderCard));
    byId('recent-page').setAttribute('aria-busy', 'false');
}

/** Ask for the recent folders of the library open; the reply drawn only if it is still the last asked, of this library. */
export function askRecent() {
    const asked = ++state.recent.asked;
    const library = libraryIn(window.location.pathname);
    if (!library) {
        // No library known yet (the remote door's root while the pill goes to one): a quiet wait, no sentence.
        state.recent.reply = null;
        state.recent.failed = '';
        return Promise.resolve();
    }
    byId('recent-page').setAttribute('aria-busy', 'true');
    return api.fetch('/api/library/recent-folders')
        .then(res => api.answered(res, 'The recent folders could not be read.'))
        .then(reply => {
            if (!current(asked, library)) return;
            state.recent.reply = reply;
            state.recent.failed = '';
            drawRecent();
        }, err => {
            if (!current(asked, library)) return;
            state.recent.reply = null;
            state.recent.failed = err && err.said ? err.message : 'The recent folders could not be read: the server did not answer.';
            drawRecent();
        });
}

/** Open Recent over the page, read afresh each time: a folder indexed since is in it. */
export function openRecent() {
    state.recent.open = true;
    byId('recent-page').hidden = false;
    document.body.classList.add('recent-open');
    showHash(RECENT_HASH);
    return askRecent();
}

/** Back to what was open under Recent; nothing it asked is drawn after this. */
export function closeRecent() {
    state.recent.open = false;
    byId('recent-page').hidden = true;
    document.body.classList.remove('recent-open');
    if (window.location.hash === RECENT_HASH) showHash('');
}

/** The address opens and closes it: the rail's entries here (showHash), a new place (pushEntry), Back and Forward. */
export function wireRecent() {
    const followAddress = () => {
        const asked = window.location.hash === RECENT_HASH;
        if (asked && !state.recent.open) openRecent();
        else if (!asked && state.recent.open) closeRecent();
    };
    window.addEventListener('hashchange', followAddress);
    window.addEventListener('popstate', followAddress);
    queueMicrotask(followAddress);
}
