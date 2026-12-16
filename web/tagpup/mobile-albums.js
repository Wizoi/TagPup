/**
 * The phone's Albums (docs/plans/albums.md, cut 4), the first tab of the bar: the family's front door to the library's
 * published albums, as the desktop's Albums page (albums-page.js) shows them. The warm band (door.css's, the pup) titled
 * with the library's name, the album published last as a feature tile, the person's own drafts (the server sends a
 * person only their own), then the shelves in their order, each a row of covers scrolling sideways, and More albums. A
 * tile opens the album as a place of the screen (`{id}`), a step of history, so Back returns to the shelves, drawn as
 * they were at once (the last list drawn is kept, hidden under the album, as mobile-recent.js keeps its reply), each shelf
 * scrolled sideways where it was, then read afresh and drawn again only when the reply differs: its header
 * in its style and crop, title, dates and count, the description, its feature buttons in a row (Slideshow, People,
 * Download: GET /api/albums/download), the People strip and its photos by day in three columns, PAGE at a time with Show
 * more; a photo opens the slideshow at it (web/common/slideshow.js), as the phone's Collections does. The album is edited
 * on the desktop: the phone has no editor, no Shelves and no Publish.
 *
 * What albums hold and how they are worded is album-page.js's (its reads, header, People strip and lines), one copy for
 * both pages. Only the reply to the last ask is drawn, and only while Albums is shown at the place it was asked for: a
 * reply landing after another tab, or another album, was opened is dropped. Leaving the screen closes the slideshow, and
 * Back with it open closes it alone (mobile-screens.js).
 * The covers and photos drawn are counted as the Grid's are (web/common/usage.js); the slideshow counts what it shows.
 * Another library is another page (goToLibrary), so nothing of one library is drawn on another's.
 */
import { api, failureSaid } from './common/api.js';
import { askNewest, stillNewest } from './common/newest-ask.js';
import { buildElement, replaceContent } from './common/dom.js';
import { holdWhileAsked } from './common/dialog.js';
import { icon } from './common/icons.js';
import { albumsShown } from './common/features.js';
import { closeSlideshow, openSlideshow } from './common/slideshow.js';
import { usage } from './common/usage.js';
import { folderPicture } from './common/recent-folders.js';
import { state } from './mobile-state.js';
import { openScreen, stillShown } from './mobile-screens.js';
import { toast } from './mobile-edit.js';
import {
    NO_ALBUM_SAID, albumFeatures, albumHeader, albumIds, albumMarks, albumPath, daysOf, listedOf, listedSaid, peopleStrip, readAlbums,
    readPage
} from './album-page.js';

const byId = (id) => document.getElementById(id);

function sayAlbum(text, problem = false) {
    byId('albums-said').classList.toggle('problem', problem);
    byId('albums-said').textContent = text;
    byId('albums-retry').classList.toggle('hidden', !problem);
}

/** Ask `path` as the newest ask: `draw(reply)` only while it is the last, Albums still shown at the place it was asked. */
const askAlbum = (path, draw) => askNewest(state.albums, readAlbums(path), draw,
    err => sayAlbum(failureSaid(err, 'The albums could not be read: the server did not answer.'), true), stillShown());

/** A listed album's tile: its cover (counted seen as the Grid's are), its title, its line, and to its owner its marks. */
function albumTile(album, feature = false) {
    const made = buildElement('button', { className: feature ? 'phone-album-tile phone-album-feature' : 'phone-album-tile',
        attrs: { type: 'button', 'aria-label': `Open ${album.title}` } });
    const cover = buildElement('span', { className: 'phone-album-cover' }, [album.cover ? folderPicture(album.cover, feature ? 16 / 10 : 4 / 3) : icon('album')]);
    if (album.cover) usage.watch(made, album.cover.id);
    const marks = albumMarks(album);
    made.append(cover, buildElement('span', { className: 'phone-album-words' }, [
        feature ? buildElement('small', { text: 'Newest album' }) : null,
        buildElement('b', { text: album.title }),
        buildElement('span', { text: listedSaid(album) }),
        marks.length ? buildElement('span', { className: 'phone-album-marks', text: marks.join(' · ') }) : null,
    ]));
    made.addEventListener('click', () => openScreen('albums', { id: album.id }));
    return made;
}

/** A shelf's row of covers, `key` naming it among the shelves: its sideways scroll kept as it scrolls (scrolledBack). */
function albumShelf(key, name, albums, hint = '', className = 'phone-album-shelf') {
    const row = buildElement('div', { className: 'phone-album-row', attrs: { 'data-shelf': key } }, albums.map(album => albumTile(album)));
    row.addEventListener('scroll', () => state.albums.scrolled.set(key, row.scrollLeft), { passive: true });
    return buildElement('section', { className }, [
        buildElement('h2', {}, [name, hint ? buildElement('small', { text: hint }) : null]),
        row,
    ]);
}

/** Each shelf's row scrolled sideways where it was last scrolled. */
function scrolledBack() {
    for (const row of byId('albums-home').querySelectorAll('.phone-album-row')) row.scrollLeft = state.albums.scrolled.get(row.dataset.shelf) || 0;
}

/** The shelves: the band, the newest album, the person's drafts, the shelves holding an album, More albums. */
function drawShelves(reply) {
    const { newest, summary } = listedOf(reply);
    const shelves = reply.shelves.filter(each => each.albums.length);
    if (!newest && !reply.drafts.length) sayAlbum(NO_ALBUM_SAID);
    const listed = JSON.stringify(reply);
    if (listed === state.albums.listed) return;   // as drawn: nothing drawn again, nothing scrolled back
    state.albums.listed = listed;
    replaceContent(byId('albums-home'),
        buildElement('div', { className: 'albums-band door-band phone-albums-band' }, [
            buildElement('div', { className: 'albums-band-words' }, [
                buildElement('h1', { text: state.library || 'Albums' }),
                buildElement('p', { text: summary }),
            ]),
            buildElement('img', { className: 'albums-pup', attrs: { src: 'common/icons/welcome-pup.svg', alt: '', width: 520, height: 520 } }),
        ]),
        newest ? albumTile(newest, true) : null,
        reply.drafts.length ? albumShelf('drafts', 'Drafts', reply.drafts, 'only you see these', 'phone-album-shelf phone-album-drafts') : null,
        ...shelves.map(each => albumShelf(`shelf-${each.id}`, each.name, each.albums)),
        reply.more.length ? albumShelf('more', reply.shelves.length ? 'More albums' : 'Albums', reply.more) : null);
    scrolledBack();
}

/** The album's feature buttons (album-page.js albumFeatures), each a column of a row of four, held while what it does is out. */
function featureButtons(album, ids) {
    return buildElement('div', { className: 'phone-album-actions' }, albumFeatures(album, ids, toast).map(({ words, icon: picture, act, primary }) => {
        const made = buildElement('button', { className: primary ? 'phone-album-action primary' : 'phone-album-action', attrs: { type: 'button' } },
            [picture, buildElement('span', { text: words })]);
        made.addEventListener('click', (event) => holdWhileAsked(event.currentTarget, act));
        return made;
    }));
}

/** A photo of the album: the slideshow from it. */
function albumPhoto(card, ids, label) {
    const made = buildElement('button', { className: 'phone-album-photo', attrs: { type: 'button', 'aria-label': card.title || card.name || 'A photo' } },
        [buildElement('img', { attrs: { alt: '', loading: 'lazy', decoding: 'async', src: api.image(card.thumb) } })]);
    usage.watch(made, card.id);
    made.addEventListener('click', () => openSlideshow(ids, Math.max(0, ids.indexOf(card.id)), { label }));
    return made;
}

/** The album open, from the cards read so far. */
function drawAlbumOpen() {
    const { album, cards } = state.albums;
    const ids = albumIds(album);
    const days = daysOf(album, cards, card => albumPhoto(card, ids, album.title), { day: 'phone-album-day', photos: 'phone-album-photos' });
    const marks = album.mine ? albumMarks(album) : [];
    replaceContent(byId('albums-album'), albumHeader(album, cards, 1024),
        marks.length ? buildElement('p', { className: 'phone-album-marks phone-album-owner', text: marks.join(' · ') }) : null,
        buildElement('div', { className: 'album-body' }, [
            album.description ? buildElement('p', { className: 'album-description', text: album.description }) : null,
            featureButtons(album, ids),
            peopleStrip(album),
            ...days,
            ids.length ? null : buildElement('p', { className: 'today-said', text: 'Nothing in this album yet.' }),
        ]));
}

/** The next PAGE photos' cards of the album open read and drawn while its ask is still the one to draw. */
function showMoreAlbum() {
    const slot = state.albums;
    const more = byId('albums-more');
    more.classList.add('hidden');
    if (!slot.album) return Promise.resolve(false);
    return readPage(slot, stillNewest(slot, stillShown()), err => {
        more.classList.remove('hidden');
        sayAlbum(failureSaid(err, 'The photos could not be read: the server did not answer.'), true);
    }).then(read => {
        if (!read) return false;
        sayAlbum('');   // a failed Show more before this one said so, with Try again
        drawAlbumOpen();
        more.classList.toggle('hidden', slot.shown >= albumIds(slot.album).length);
        return true;
    });
}

/**
 * The screen shown (its tab, Back, Forward, a reload): the shelves, drawn as they were at once (hidden under an album, never
 * let go) and read afresh, or the album its place names, read afresh.
 */
export function showAlbums() {
    closeSlideshow();
    sayAlbum('');
    const place = state.place;
    Object.assign(state.albums, { album: null, cards: new Map(), shown: 0 });
    byId('albums-screen').classList.toggle('album-open', Boolean(place));
    byId('albums-more').classList.add('hidden');
    replaceContent(byId('albums-album'));
    if (!place) {
        scrolledBack();
        return askAlbum('/api/albums', drawShelves);
    }
    return askAlbum(albumPath(place.id), (album) => {
        Object.assign(state.albums, { album, shown: 0, cards: new Map() });
        return showMoreAlbum();
    });
}

/** Another screen shown: nothing asked here is drawn after it (stillShown), and the slideshow is put away. */
export function leaveAlbums() {
    closeSlideshow();
}

export function wireAlbums() {
    if (!albumsShown()) {
        // Hidden (web/common/features.js): no tab, and no screen, so a history entry that names it opens the first one.
        byId('albums-screen').remove();
        document.querySelector('#tabs [data-tab="albums"]').remove();
        return;
    }
    byId('albums-more').addEventListener('click', (event) => holdWhileAsked(event.currentTarget, showMoreAlbum));
    byId('albums-retry').addEventListener('click', showAlbums);
}
