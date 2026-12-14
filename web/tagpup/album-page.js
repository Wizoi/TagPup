/**
 * An album open (docs/plans/albums.md, cut 2), the address's `#albums?album=<id>` (under Albums, so the rail's Albums is current): its header photo in the album's style (full,
 * fade or color) cropped at its height, title, dates and count; to its owner a strip of how family see it and Edit album
 * (the admin's: me.js); the description, the switches' buttons (Slideshow, People, Download), the People strip and its
 * photos by the day they were taken, PAGE at a time, each opening the slideshow at it. What the album holds is the
 * server's (GET /api/albums/one); the editor's preview draws the same (album-editor.js, `drawAlbum`). Titles,
 * descriptions and names reach the page only as text (dom.js).
 *
 * The phone's Albums (mobile-albums.js) reads and words albums as this does: the reads, the header, the People strip, a
 * listed album's line and marks, the Albums page's sentence and its newest album, the day's heading, the next page of
 * cards to read and Download are exported for it from here, one copy for both pages.
 */
import { api, failureSaid } from './common/api.js';
import { buildElement, replaceContent } from './common/dom.js';
import { holdWhileAsked } from './common/dialog.js';
import { icon } from './common/icons.js';
import { showHash } from './common/rail.js';
import { openSlideshow } from './common/slideshow.js';
import { photoFileUrl } from './common/file-addresses.js';
import { PAGE, readCards } from './common/collections-calls.js';
import { state } from './state.js';
import { countSaid, several } from './format.js';
import { askNewest } from './common/newest-ask.js';
import { spanSaid } from './common/recent-folders.js';

export const ALBUMS_HASH = '#albums';
/** The address of album `id`, or of its editor. */
export const albumHash = (id, edit = false) => `${ALBUMS_HASH}?album=${id}${edit ? '&edit' : ''}`;
export const albumPath = (id) => `/api/albums/one?id=${encodeURIComponent(id)}`;
const SEEN_BY = Object.freeze({ family: 'Family', unlisted: 'Anyone with the link', passcode: 'Passcode' });
/** Who sees an album of the person's own: its visibility in words, or that it is a draft. */
export const seenSaid = (album) => (album.published ? SEEN_BY[album.visibility] || album.visibility : 'Draft: only you see it');

export const albumsById = (id) => document.getElementById(id);

/** Say `text` under the page's head (a problem in its colour). */
export function sayAlbums(text, problem = false) {
    const said = albumsById('albums-said');
    said.classList.toggle('problem', problem);
    said.textContent = text;
}

/** GET `path`: its reply, or a rejection in the server's sentence. */
export const readAlbums = (path) => api.fetch(path).then(res => api.answered(res, 'The albums could not be read: the server did not answer.'));

/** POST `body` to /api/albums/<verb>: its reply, or a rejection in the server's sentence. */
export function sendAlbums(verb, body) {
    return api.fetch(`/api/albums/${verb}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
        .then(res => api.answered(res, 'The album could not be changed: the server did not answer.'));
}

/** Ask `path` as the newest ask: `draw(reply)` only while it still is, the page open, for the library still open. */
export const askAlbums = (path, draw) => askNewest(state.albums, readAlbums(path), draw,
    err => sayAlbums(failureSaid(err, 'The albums could not be read: the server did not answer.'), true));

const dayDate = (day) => new Date(`${day}T12:00:00`);
const dateSaid = (day, options) => dayDate(day).toLocaleDateString(undefined, options);
const FULL_DAY = Object.freeze({ weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' });
/** A day's heading over its photos: "Thursday, June 12, 2025", or Undated. */
export const dayHeading = (day) => (day ? dateSaid(day, FULL_DAY) : 'Undated');

/** The album's photo ids, day after day, as the server ordered them. */
export const albumIds = (album) => album.days.flatMap(day => day.ids);
const dated = (album) => album.days.filter(day => day.day).map(day => day.day);

/** A listed album's line: its dates and its count. */
export const listedSaid = (album) => [spanSaid(album.last, album.first), countSaid(album.count)].filter(Boolean).join(' · ');
/** The marks on a listed album of the person's own: who sees it, and Live when it follows a folder (the owner's to know). */
export const albumMarks = (album) => [album.mine && album.published ? seenSaid(album) : null, album.mine && album.live ? 'Live' : null].filter(Boolean);
export const NO_ALBUM_SAID = 'No album yet: an album is a collection published for the family to see.';

/**
 * The Albums page's reply (GET /api/albums) read for its band: the published albums each once (an album on two shelves
 * is one), the one published last, and the band's sentence.
 */
export function listedOf(reply) {
    const published = [...new Map([...reply.shelves.flatMap(each => each.albums), ...reply.more].map(album => [album.id, album])).values()];
    const newest = published.reduce((best, album) => (!best || album.published_at > best.published_at ? album : best), null);
    const summary = [several(published.length, 'album') + (reply.shelves.length ? ` on ${several(reply.shelves.length, 'shelf', 'shelves')}` : ''),
        reply.drafts.length ? several(reply.drafts.length, 'draft') : null].filter(Boolean).join(' · ');
    return { published, newest, summary };
}

/** A card's picture at `size` (a clip's still: its thumbnail). */
const pictureOf = (card, size) => (card.media === 'video' ? api.image(card.thumb) : photoFileUrl(card, size));

/** The album's header in its style, its photo at `size` px cropped at its height, the title, dates and count. */
export function albumHeader(album, cards, size = 2048) {
    const card = cards.get(album.header);
    const picture = card ? buildElement('img', { className: 'album-header-img', attrs: { alt: '', src: pictureOf(card, size) } }) : null;
    if (picture) picture.style.objectPosition = `50% ${album.header_y}%`;
    const days = dated(album);
    const meta = [spanSaid(days[days.length - 1], days[0]), countSaid(album.count)].filter(Boolean).join(' · ');
    return buildElement('header', { className: `album-header album-${album.header_style}` }, [
        buildElement('div', { className: 'album-header-photo' }, [picture]),
        buildElement('div', { className: 'album-header-words' }, [
            buildElement('h1', { className: 'album-title', text: album.title }),
            buildElement('p', { className: 'album-meta', text: meta }),
        ]),
    ]);
}

/** The owner's strip: who sees it, Live when a folder of it is followed, and Edit album (the admin's). */
function ownerStrip(album) {
    const mark = (text, live = false) => buildElement('span', { className: live ? 'album-mark live' : 'album-mark', text });
    const edit = buildElement('button', { className: 'today-pill collections-primary', text: 'Edit album', attrs: { type: 'button', 'data-needs': 'admin' } });
    edit.addEventListener('click', () => showHash(albumHash(album.id, true)));
    return buildElement('div', { className: 'album-owner' }, [
        mark(seenSaid(album)),
        album.live ? mark('Live: follows its folders', true) : null,
        buildElement('span', { className: 'album-owner-gap' }), edit,
    ]);
}

/**
 * Download: the album's ZIP of its originals, which the server makes as it sends it, one at a time a person (GET
 * /api/albums/download); the browser saves it, and the page stays. What reaches the person is the browser's to say:
 * the sentence returned says only that it started.
 */
export function downloadAlbum(album) {
    const link = buildElement('a', { attrs: { href: api.url(`/api/albums/download?id=${encodeURIComponent(album.id)}`), download: '' } });
    document.body.append(link);
    link.click();
    link.remove();
    return 'Download started: your browser saves the album as a ZIP.';
}

function features(album, ids) {
    const button = (words, picture, act, primary = false) => {
        const made = buildElement('button', { className: primary ? 'today-pill collections-primary' : 'today-pill', attrs: { type: 'button' } }, [picture, words]);
        made.addEventListener('click', (event) => holdWhileAsked(event.currentTarget, act));
        return made;
    };
    const people = album.people_shown && album.people.length;
    return [
        album.slideshow && ids.length ? button('Slideshow', icon('play'), () => openSlideshow(ids, 0, { label: album.title }), true) : null,
        people ? button('People', icon('people'), () => albumsById('album-people').scrollIntoView({ behavior: 'smooth' })) : null,
        album.download && ids.length ? button('Download', icon('download'), () => sayAlbums(downloadAlbum(album))) : null,
    ].filter(Boolean);
}

/** The People strip (family only: the server sends no names to anyone else), or null. */
export function peopleStrip(album) {
    if (!album.people_shown || !album.people.length) return null;
    const person = (one) => buildElement('span', { className: 'album-person', title: `${one.name}: ${countSaid(one.count)}` }, [
        buildElement('span', { className: 'album-person-dot', text: one.name.slice(0, 1) }),
        buildElement('span', { className: 'album-person-name', text: one.name }),
        buildElement('span', { className: 'album-person-count', text: countSaid(one.count) }),
    ]);
    return buildElement('section', { id: 'album-people', className: 'album-section' }, [
        buildElement('h2', { text: 'People' }),
        buildElement('div', { className: 'album-people' }, [...album.people.map(person),
            album.more_people ? buildElement('span', { className: 'album-person-more', text: `and ${album.more_people.toLocaleString()} more` }) : null]),
    ]);
}

/** A photo of the grid: as wide as its picture is, once it has loaded (the row's height is the stylesheet's). */
function photoTile(card, ids, label) {
    const img = buildElement('img', { attrs: { alt: '', loading: 'lazy', decoding: 'async', src: api.image(card.thumb) } });
    const tile = buildElement('button', { className: 'album-photo', attrs: { type: 'button', 'aria-label': card.title || card.name } }, [img]);
    img.addEventListener('load', () => { if (img.naturalHeight) tile.style.setProperty('--ratio', String(img.naturalWidth / img.naturalHeight)); });
    tile.addEventListener('click', () => openSlideshow(ids, Math.max(0, ids.indexOf(card.id)), { label }));
    return tile;
}

function daysOf(album, cards, ids) {
    return album.days.map(day => {
        const shown = day.ids.filter(id => cards.has(id));
        return shown.length ? buildElement('section', { className: 'album-day' }, [
            buildElement('h2', { text: dayHeading(day.day) }),
            buildElement('div', { className: 'album-day-photos' }, shown.map(id => photoTile(cards.get(id), ids, album.title))),
        ]) : null;
    }).filter(Boolean);
}

/** Album `album` (GET /api/albums/one's reply, or the editor's preview of one) drawn into `box`, from the cards read. */
export function drawAlbum(box, album, cards, { preview = false } = {}) {
    const ids = albumIds(album);
    return replaceContent(box, albumHeader(album, cards), !preview && album.mine ? ownerStrip(album) : null,
        buildElement('div', { className: 'album-body' }, [
            buildElement('p', { className: 'album-description', text: album.description, attrs: album.description ? {} : { hidden: '' } }),
            buildElement('div', { className: 'album-features' }, features(album, ids)),
            peopleStrip(album),
            ...daysOf(album, cards, ids),
            !ids.length ? buildElement('p', { className: 'today-said', text: 'Nothing in this album yet.' }) : null,
        ]));
}

/** The cards to read for the next PAGE photos of `album` after `shown` (the first time with its header's and cover's). */
export const cardsWanted = (album, shown, cards) => [...new Set([...albumIds(album).slice(shown, shown + PAGE), ...(shown ? [] : [album.header, album.cover])])]
    .filter(id => id !== null && id !== undefined && !cards.has(id));

/** The next PAGE photos' cards of the album open read (the first time with its header's and cover's): true when read. */
export function readMore(asked) {
    const { album, shown, cards } = state.albums;
    const ids = albumIds(album);
    const wanted = cardsWanted(album, shown, cards);
    const more = albumsById('album-more');
    more.hidden = true;
    return (wanted.length ? readCards(wanted) : Promise.resolve({ cards: [] })).then(reply => {
        if (asked !== state.albums.asked) return false;
        reply.cards.forEach(card => cards.set(card.id, card));
        state.albums.shown = Math.min(ids.length, shown + PAGE);
        more.hidden = state.albums.view !== 'album' || state.albums.shown >= ids.length;
        return true;
    }, err => {
        if (asked === state.albums.asked) sayAlbums(failureSaid(err, 'The photos could not be read: the server did not answer.'), true);
        return false;
    });
}

const drawOpen = () => drawAlbum(albumsById('album-view'), state.albums.album, state.albums.cards);

/** Album `id` open: read, then drawn a page of photos at a time (Show more). */
export function openAlbum(id) {
    return askAlbums(albumPath(id), (album, asked) => {
        Object.assign(state.albums, { album, shown: 0, cards: new Map() });
        sayAlbums('');
        return readMore(asked).then(read => read && drawOpen());
    });
}

/** Show more of the album open. */
export const showMoreOfAlbum = () => readMore(state.albums.asked).then(read => read && drawOpen());
