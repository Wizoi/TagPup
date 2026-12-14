/**
 * The phone's Albums (docs/plans/albums.md, cut 4), the first tab of the bar: the family's front door to the library's
 * published albums, as the desktop's Albums page (albums-page.js) shows them. The warm band (door.css's, the pup) titled
 * with the library's name, the album published last as a feature tile, the person's own drafts (the server sends a
 * person only their own), then the shelves in their order, each a row of covers scrolling sideways, and More albums. A
 * tile opens the album as a place of the screen (`{id}`), a step of history, so Back returns to the shelves: its header
 * in its style and crop, title, dates and count, the description, its feature buttons in a row (Slideshow, People,
 * Download: GET /api/albums/download), the People strip and its photos by day in three columns, PAGE at a time with Show
 * more; a photo opens the slideshow at it (web/common/slideshow.js), as the phone's Collections does. The album is edited
 * on the desktop: the phone has no editor, no Shelves and no Publish.
 *
 * What albums hold and how they are worded is album-page.js's (its reads, header, People strip and lines), one copy for
 * both pages. Only the reply to the last ask is drawn, and only while Albums is shown at the place it was asked for: a
 * reply landing after another tab, or another album, was opened is dropped. Leaving the screen closes the slideshow.
 * The covers and photos drawn are counted as the Grid's are (web/common/usage.js); the slideshow counts what it shows.
 * Another library is another page (goToLibrary), so nothing of one library is drawn on another's.
 */
import { api, failureSaid } from './common/api.js';
import { buildElement, replaceContent } from './common/dom.js';
import { holdWhileAsked } from './common/dialog.js';
import { icon } from './common/icons.js';
import { closeSlideshow, openSlideshow } from './common/slideshow.js';
import { usage } from './common/usage.js';
import { folderPicture } from './common/recent-folders.js';
import { PAGE, readCards } from './common/collections-calls.js';
import { state } from './mobile-state.js';
import { openScreen, samePlace } from './mobile-screens.js';
import { toast } from './mobile-edit.js';
import {
    NO_ALBUM_SAID, albumHeader, albumIds, albumMarks, albumPath, cardsWanted, dayHeading, downloadAlbum, listedOf, listedSaid,
    peopleStrip, readAlbums
} from './album-page.js';

const byId = (id) => document.getElementById(id);

function sayAlbum(text, problem = false) {
    byId('albums-said').classList.toggle('problem', problem);
    byId('albums-said').textContent = text;
    byId('albums-retry').classList.toggle('hidden', !problem);
}

/** Is the ask numbered `asked`, made at `place`, still the one to draw: the last, the screen and its place unchanged? */
const stillAsked = (asked, place) => asked === state.albums.asked && state.screen === 'albums' && samePlace(state.place, place);

/** Ask `path` as the newest ask: `draw(reply, asked)` only while it is still the one to draw. */
function askAlbum(path, draw) {
    const asked = ++state.albums.asked;
    const place = state.place;
    return readAlbums(path).then(reply => (stillAsked(asked, place) ? draw(reply, asked) : null), err => {
        if (stillAsked(asked, place)) sayAlbum(failureSaid(err, 'The albums could not be read: the server did not answer.'), true);
    });
}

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

function albumShelf(name, albums, hint = '', className = 'phone-album-shelf') {
    return buildElement('section', { className }, [
        buildElement('h2', {}, [name, hint ? buildElement('small', { text: hint }) : null]),
        buildElement('div', { className: 'phone-album-row' }, albums.map(album => albumTile(album))),
    ]);
}

/** The shelves: the band, the newest album, the person's drafts, the shelves holding an album, More albums. */
function drawShelves(reply) {
    const { newest, summary } = listedOf(reply);
    const shelves = reply.shelves.filter(each => each.albums.length);
    if (!newest && !reply.drafts.length) sayAlbum(NO_ALBUM_SAID);
    replaceContent(byId('albums-home'),
        buildElement('div', { className: 'albums-band door-band phone-albums-band' }, [
            buildElement('div', { className: 'albums-band-words' }, [
                buildElement('h1', { text: state.library || 'Albums' }),
                buildElement('p', { text: summary }),
            ]),
            buildElement('img', { className: 'albums-pup', attrs: { src: 'common/icons/welcome-pup.svg', alt: '', width: 520, height: 520 } }),
        ]),
        newest ? albumTile(newest, true) : null,
        reply.drafts.length ? albumShelf('Drafts', reply.drafts, 'only you see these', 'phone-album-shelf phone-album-drafts') : null,
        ...shelves.map(each => albumShelf(each.name, each.albums)),
        reply.more.length ? albumShelf(reply.shelves.length ? 'More albums' : 'Albums', reply.more) : null);
}

/** The album's feature buttons it turned on, each a column of a row of four (Stories joins them when it is built). */
function featureButtons(album, ids) {
    const button = (words, picture, act, primary = false) => {
        const made = buildElement('button', { className: primary ? 'phone-album-action primary' : 'phone-album-action', attrs: { type: 'button' } },
            [picture, buildElement('span', { text: words })]);
        made.addEventListener('click', (event) => holdWhileAsked(event.currentTarget, act));
        return made;
    };
    return buildElement('div', { className: 'phone-album-actions' }, [
        album.slideshow && ids.length ? button('Slideshow', icon('play'), () => openSlideshow(ids, 0, { label: album.title }), true) : null,
        album.people_shown && album.people.length ? button('People', icon('people'), () => byId('album-people').scrollIntoView({ behavior: 'smooth' })) : null,
        album.download && ids.length ? button('Download', icon('download'), () => toast(downloadAlbum(album))) : null,
    ].filter(Boolean));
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
    const days = album.days.map(day => {
        const shown = day.ids.filter(id => cards.has(id));
        return shown.length ? buildElement('section', { className: 'phone-album-day' }, [
            buildElement('h3', { text: dayHeading(day.day) }),
            buildElement('div', { className: 'phone-album-photos' }, shown.map(id => albumPhoto(cards.get(id), ids, album.title))),
        ]) : null;
    });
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
    const { album, asked, shown, cards } = state.albums;
    const place = state.place;
    const more = byId('albums-more');
    more.classList.add('hidden');
    if (!album) return Promise.resolve(false);
    const ids = albumIds(album);
    const wanted = cardsWanted(album, shown, cards);
    return (wanted.length ? readCards(wanted) : Promise.resolve({ cards: [] })).then(reply => {
        if (!stillAsked(asked, place)) return false;
        reply.cards.forEach(card => cards.set(card.id, card));
        state.albums.shown = Math.min(ids.length, shown + PAGE);
        drawAlbumOpen();
        more.classList.toggle('hidden', state.albums.shown >= ids.length);
        return true;
    }, err => {
        if (!stillAsked(asked, place)) return false;
        more.classList.remove('hidden');
        sayAlbum(failureSaid(err, 'The photos could not be read: the server did not answer.'), true);
        return false;
    });
}

/** The screen shown (its tab, Back, Forward, a reload): the shelves, or the album its place names, read afresh. */
export function showAlbums() {
    closeSlideshow();
    sayAlbum('');
    const place = state.place;
    Object.assign(state.albums, { album: null, cards: new Map(), shown: 0 });
    byId('albums-screen').classList.toggle('album-open', Boolean(place));
    byId('albums-more').classList.add('hidden');
    replaceContent(byId('albums-home'));
    replaceContent(byId('albums-album'));
    if (!place) return askAlbum('/api/albums', drawShelves);
    return askAlbum(albumPath(place.id), (album) => {
        Object.assign(state.albums, { album, shown: 0, cards: new Map() });
        return showMoreAlbum();
    });
}

/** Another screen shown: nothing asked here is drawn after it (stillAsked), and the slideshow is put away. */
export function leaveAlbums() {
    closeSlideshow();
}

export function wireAlbums() {
    byId('albums-more').addEventListener('click', (event) => holdWhileAsked(event.currentTarget, showMoreAlbum));
    byId('albums-retry').addEventListener('click', showAlbums);
}
