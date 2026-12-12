/**
 * A print shown large (docs/plans/on-this-day.md, cut 5b): one pick of the cards bigger, its 300 px thumbnail first and
 * the 1,600 px copy once that has loaded (as the stage swaps it); a clip plays, with its controls. The arrows step through
 * every pick of the cards, Escape or a click beside the photo closes it (web/common/dialog.js keeps the keys), and its
 * Hide hides the pick shown (today-hiding.js) and closes once the server has: the cards are then read again. It leads to
 * the Library (owner 2026-12-11): "Open in the Library" opens the grid of the pick's folder with the pick open over it, as
 * a click on its card there would; the folder's own button, that grid alone. Both leave Today as a card's See all does.
 * The pick shown is a photo opened (web/common/usage.js) until it is put away.
 */
import { api } from './common/api.js';
import { buildElement, replaceContent } from './common/dom.js';
import { holdFocus, releaseFocus } from './common/dialog.js';
import { photoFileUrl, videoRoute } from './common/file-addresses.js';
import { baseName, folderOf } from './common/paths.js';
import { upper } from './hooks.js';
import { withIcon } from './common/icons.js';
import { state } from './state.js';
import { agoSaid } from './format.js';
import { hideFromToday } from './today-hiding.js';
import { exportIsOpen } from './common/today-export.js';
import { usage } from './common/usage.js';

/** The long side of the copy shown large. */
const LARGE_PX = 1600;

const byId = (id) => document.getElementById(id);

/** What a pick is called in a sentence: "This photo", "This clip". */
export const pickNamed = (pick) => (pick.kind === 'video' ? 'This clip' : 'This photo');

function draw() {
    const { list, at } = state.today.lightbox;
    const { pick, card } = list[at];
    const clip = pick.kind === 'video';
    const shown = clip
        ? buildElement('video', { attrs: { controls: true, autoplay: true, playsinline: true, poster: api.image(pick.thumb), src: api.url(videoRoute(pick)) } })
        : buildElement('img', { attrs: { alt: '', decoding: 'async', src: api.image(pick.thumb) } });
    if (!clip) {
        const large = new Image();
        large.addEventListener('load', () => { if (shown.isConnected) shown.src = large.src; }, { once: true });
        large.src = photoFileUrl(pick, LARGE_PX);
    }
    replaceContent(byId('today-lb-pic'), shown);
    usage.opened(pick.id);
    replaceContent(byId('today-lb-said'), buildElement('b', { text: card.year }), ` · ${agoSaid(card.ago)}`,
        card.title ? ` · ${card.title}` : '', buildElement('span', { className: 'today-lb-count', text: `${at + 1} of ${list.length}` }));
    const hide = byId('today-lb-hide');
    withIcon(hide, 'hide', `Hide this ${clip ? 'clip' : 'photo'} from Today`);
    const folder = byId('today-lb-folder');
    folder.textContent = `Folder: ${baseName(folderOf(pick.path))}`;
    folder.title = `Open the folder ${folderOf(pick.path)} in the Library`;
    byId('today-lb-prev').hidden = byId('today-lb-next').hidden = list.length < 2;
}

/** Show the pick `id` of the cards drawn large. */
export function openLightbox(id) {
    const list = (state.today.reply ? state.today.reply.years : []).flatMap(card => card.picks.map(pick => ({ pick, card })));
    const at = list.findIndex(entry => entry.pick.id === id);
    if (at < 0) return;
    state.today.lightbox = { list, at };
    const box = byId('today-lightbox');
    box.classList.add('active');
    draw();
    holdFocus(box, { cancel: closeLightbox, focus: byId('today-lb-close') });
}

/** The Library's grid of the folder of `pick`, as a view: its own folder alone. */
function folderView(pick) {
    return { kind: 'folder', value: folderOf(pick.path), recursive: false };
}

/**
 * Leave Today for the grid of the pick's folder, landing on the pick, and opening it over the grid when `open`: once that
 * view is drawn with its ids (library-moves.js landInLibrary), never beside a view still to open.
 */
function toTheLibrary(open) {
    const shown = state.today.lightbox;
    if (!shown) return;
    const { pick } = shown.list[shown.at];
    const view = folderView(pick);
    closeLightbox();
    state.moves.anchor = { id: pick.id, folder: view.value, toKind: 'library', open };
    upper.leaveTodayFor(view, { pick: pick.id });
}

/** Put it away; a clip playing in it stops. */
export function closeLightbox() {
    if (!state.today.lightbox) return;
    state.today.lightbox = null;
    usage.closed();
    const box = byId('today-lightbox');
    box.classList.remove('active');
    replaceContent(byId('today-lb-pic'));
    releaseFocus(box);
}

function step(by) {
    const shown = state.today.lightbox;
    if (!shown || shown.list.length < 2) return;
    shown.at = (shown.at + by + shown.list.length) % shown.list.length;
    draw();
}

export function wireLightbox() {
    const box = byId('today-lightbox');
    byId('today-lb-close').addEventListener('click', closeLightbox);
    byId('today-lb-prev').addEventListener('click', () => step(-1));
    byId('today-lb-library').addEventListener('click', () => toTheLibrary(true));
    byId('today-lb-folder').addEventListener('click', () => toTheLibrary(false));
    byId('today-lb-next').addEventListener('click', () => step(1));
    box.addEventListener('click', (event) => { if (event.target === box) closeLightbox(); });
    document.addEventListener('keydown', (event) => {
        if (!state.today.lightbox || exportIsOpen() || event.ctrlKey || event.altKey || event.metaKey) return;
        if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
            event.preventDefault();
            step(event.key === 'ArrowLeft' ? -1 : 1);
        }
    });
    byId('today-lb-hide').addEventListener('click', () => {
        const shown = state.today.lightbox;
        if (!shown) return;
        const { pick } = shown.list[shown.at];
        hideFromToday('photo', pick.id, pickNamed(pick)).then(hidden => { if (hidden) closeLightbox(); });
    });
}
