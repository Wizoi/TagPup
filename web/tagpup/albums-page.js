/**
 * Albums (docs/plans/albums.md, cut 2), the rail's `#albums`: the family's front door to the library's published albums.
 * The warm band (door.css's, the pup) titled with the library's name, the album published last as a feature tile, the
 * owner's Drafts with how family see each and, on their own, a Live mark, then the shelves in their order and More
 * albums. The admin also gets Shelves (create, rename, reorder, delete: POST /api/albums/shelves); whether the person is
 * the admin is /api/me's `can` (me.js `data-needs`), never the albums reply's. The address also opens one album
 * (`#albums?album=<id>`, album-page.js). Only the last ask's reply, for the library still open, is drawn (album-page.js
 * askAlbums); a title reaches the page only as text.
 */
import { failureSaid } from './common/api.js';
import { buildElement, replaceContent } from './common/dom.js';
import { askYes, holdWhileAsked } from './common/dialog.js';
import { icon } from './common/icons.js';
import { libraryOfThePage } from './common/library.js';
import { showHash } from './common/rail.js';
import { closeSlideshow } from './common/slideshow.js';
import { ruleProblem } from './common/validate.js';
import { state } from './state.js';
import { titleBack, titleOver } from './page-title.js';
import { watched } from './recent-wall.js';
import { countSaid } from './format.js';
import {
    ALBUMS_HASH, albumHash, albumsById, askAlbums, openAlbum, sayAlbums, seenSaid, sendAlbums, showMoreOfAlbum, spanSaid
} from './album-page.js';
import { newAlbum, openEditor, wireAlbumEditor } from './album-editor.js';

const ALBUM_ADDRESS = /^#albums\?album=(\d+)(&edit)?$/;
/** What a shelf change holds while it is sent: one at a time, whichever of the panel's buttons asked it. */
const SHELVES_HELD = Object.freeze({ name: 'shelves' });

const several = (count, one, many = `${one}s`) => (count === 1 ? `1 ${one}` : `${count.toLocaleString()} ${many}`);

function albumTile(album, feature = false) {
    const open = buildElement('button', { className: 'album-cover', attrs: { type: 'button', 'aria-label': `Open ${album.title}` } },
        [album.cover ? watched(album.cover, feature ? 2 : 4 / 3) : icon('album')]);
    open.addEventListener('click', () => showHash(albumHash(album.id)));
    // Who sees it and whether it follows a folder are the owner's to know.
    const marks = [album.mine && album.published ? seenSaid(album) : null, album.mine && album.live ? 'Live' : null].filter(Boolean);
    return buildElement('article', { className: feature ? 'album-card album-feature' : 'album-card', title: album.title }, [open,
        buildElement('div', { className: 'album-card-words' }, [
            feature ? buildElement('span', { className: 'album-kicker', text: 'Newest album' }) : null,
            buildElement('span', { className: 'album-card-title', text: album.title }),
            buildElement('span', { className: 'album-card-meta', text: [spanSaid(album.first, album.last), countSaid(album.count)].filter(Boolean).join(' · ') }),
            marks.length ? buildElement('span', { className: 'album-card-marks' }, marks.map(text => buildElement('span', { className: 'album-mark', text }))) : null,
        ])]);
}

function shelf(name, albums, { hint = '', className = 'album-shelf' } = {}) {
    return buildElement('section', { className }, [
        buildElement('h2', {}, [name, hint ? buildElement('span', { className: 'album-shelf-hint', text: hint }) : null]),
        albums.length ? buildElement('div', { className: 'album-shelf-row' }, albums.map(album => albumTile(album)))
            : buildElement('p', { className: 'album-shelf-hint', text: 'Nothing on this shelf yet: put an album on it in its editor.' }),
    ]);
}

/** A shelf change sent, one at a time, and the page read again; a refusal is the server's sentence. */
const changeShelves = (body) => holdWhileAsked(SHELVES_HELD, () => sendAlbums('shelves', body)
    .then(() => askHome(), err => sayAlbums(failureSaid(err, 'The shelves could not be changed.'), true)));

/** A name's field, checked as typed as a shelf's name: `button` held while it breaks a rule, which its title says. */
function shelfName(value, label, button) {
    const field = buildElement('input', { className: 'album-field', attrs: { type: 'text', value, 'aria-label': label, maxlength: 60 } });
    const check = () => {
        const problem = ruleProblem('shelf name', field.value.trim());
        button.disabled = Boolean(problem);
        field.title = problem || '';
        field.setAttribute('aria-invalid', problem ? 'true' : 'false');
    };
    field.addEventListener('input', check);
    check();
    return field;
}

function shelvesPanel(shelves) {
    const chip = (text, act, title = text) => {
        const made = buildElement('button', { className: 'today-chip', text, title, attrs: { type: 'button' } });
        made.disabled = !act;
        if (act) made.addEventListener('click', act);
        return made;
    };
    const moved = (at, step) => {
        const order = shelves.map(each => each.id);
        [order[at], order[at + step]] = [order[at + step], order[at]];
        return () => changeShelves({ op: 'order', order });
    };
    const row = (each, at) => {
        const rename = chip('Rename', () => changeShelves({ op: 'rename', shelf: each.id, name: field.value }));
        const field = shelfName(each.name, `Name of the shelf ${each.name}`, rename);
        return buildElement('div', { className: 'album-shelf-edit' }, [field, rename,
            chip('Up', at ? moved(at, -1) : null, `Move ${each.name} up`), chip('Down', at < shelves.length - 1 ? moved(at, 1) : null, `Move ${each.name} down`),
            chip('Delete', () => askYes(`Delete the shelf ${each.name}? Its albums stay, on their other shelves or under More albums.`,
                { title: 'Delete shelf', yes: 'Delete' }).then(yes => yes && changeShelves({ op: 'delete', shelf: each.id })))]);
    };
    const add = chip('Add shelf', () => changeShelves({ op: 'create', name: fresh.value }));
    const fresh = shelfName('', 'A new shelf\'s name', add);
    fresh.placeholder = 'New shelf: Trips, Holidays...';
    return buildElement('section', { className: 'album-shelves-panel', attrs: { 'aria-label': 'Shelves', 'data-needs': 'admin' } }, [
        buildElement('h2', { text: 'Shelves' }), ...shelves.map(row),
        buildElement('div', { className: 'album-shelf-edit' }, [fresh, add]),
    ]);
}

function band(summary) {
    const shelves = buildElement('button', { className: 'today-pill', attrs: { type: 'button', 'data-needs': 'admin', 'aria-pressed': String(state.albums.shelving) } },
        [icon('album'), 'Shelves']);
    const made = buildElement('button', { className: 'today-pill collections-primary', text: 'New album', attrs: { type: 'button', 'data-needs': 'admin' } });
    made.addEventListener('click', (event) => holdWhileAsked(event.currentTarget, newAlbum));
    shelves.addEventListener('click', () => {
        state.albums.shelving = !state.albums.shelving;
        drawHome(state.albums.list);
    });
    return buildElement('div', { className: 'albums-band door-band' }, [
        buildElement('div', { className: 'albums-band-words' }, [
            buildElement('h1', { text: libraryOfThePage() || 'Albums' }),
            buildElement('p', { text: summary }),
        ]),
        buildElement('img', { className: 'albums-pup', attrs: { src: 'common/icons/welcome-pup.svg', alt: '', width: 520, height: 520 } }),
        buildElement('div', { className: 'albums-band-actions' }, [shelves, made]),
    ]);
}

function drawHome(reply) {
    state.albums.list = reply;
    const published = [...new Map([...reply.shelves.flatMap(each => each.albums), ...reply.more].map(album => [album.id, album])).values()];
    const newest = published.reduce((best, album) => (!best || album.published_at > best.published_at ? album : best), null);
    const summary = [several(published.length, 'album') + (reply.shelves.length ? ` on ${several(reply.shelves.length, 'shelf', 'shelves')}` : ''),
        reply.drafts.length ? several(reply.drafts.length, 'draft') : null].filter(Boolean).join(' · ');
    const shelved = reply.shelves.length > 0;
    replaceContent(albumsById('albums-home'), band(summary),
        state.albums.shelving ? shelvesPanel(reply.shelves) : null,
        newest ? buildElement('div', { className: 'album-features-row' }, [albumTile(newest, true)])
            : buildElement('p', { className: 'today-said', text: 'No album yet: an album is a collection published for the family to see.' }),
        reply.drafts.length ? shelf('Drafts', reply.drafts, { hint: 'only you see these', className: 'album-shelf album-drafts' }) : null,
        ...reply.shelves.map(each => shelf(each.name, each.albums)),
        reply.more.length ? shelf(shelved ? 'More albums' : 'Albums', reply.more) : null);
}

/** The Albums page read again (after a change: the band's counts, the shelves). */
export const askHome = () => askAlbums('/api/albums', (reply) => { sayAlbums(''); drawHome(reply); });

/** Which of the page's views shows: 'home', 'album' or 'editor'. */
export function showAlbumsView(view) {
    state.albums.view = view;
    albumsById('albums-home').hidden = view !== 'home';
    albumsById('album-view').hidden = view !== 'album';
    albumsById('album-editor').hidden = view !== 'editor';
    albumsById('album-more').hidden = true;
    sayAlbums('');
}

function openAlbums() {
    if (state.albums.open) return;
    state.albums.open = true;
    albumsById('albums-page').hidden = false;
    document.body.classList.add('albums-open');
    titleOver('Albums');
}

/** Back to what was open under Albums; nothing it asked is drawn after this. */
function closeAlbums() {
    Object.assign(state.albums, { open: false, at: '' });
    closeSlideshow();
    albumsById('albums-page').hidden = true;
    document.body.classList.remove('albums-open');
    titleBack();
}

/** The address opens it, an album or its editor (`#album=<id>&edit`): the rail's entry (showHash), Back and Forward, a link. */
function followAddress() {
    const hash = window.location.hash;
    const opened = ALBUM_ADDRESS.exec(hash);
    if (hash !== ALBUMS_HASH && !opened) {
        if (state.albums.open) closeAlbums();
        return;
    }
    if (state.albums.open && state.albums.at === hash) return;
    openAlbums();
    state.albums.at = hash;
    // What the last address showed goes now: no album, its buttons or its editor's form stays live under this one.
    replaceContent(albumsById('album-view'));
    replaceContent(albumsById('album-editor'));
    Object.assign(state.albums, { album: null, edit: null, cards: new Map(), shown: 0 });
    showAlbumsView(opened ? (opened[2] ? 'editor' : 'album') : 'home');
    if (opened && opened[2]) return openEditor(Number(opened[1]));
    return opened ? openAlbum(Number(opened[1])) : askHome();
}

export function wireAlbums() {
    albumsById('album-more').addEventListener('click', showMoreOfAlbum);
    wireAlbumEditor();
    window.addEventListener('hashchange', followAddress);
    window.addEventListener('popstate', followAddress);
    queueMicrotask(followAddress);
}
