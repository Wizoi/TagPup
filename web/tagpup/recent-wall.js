/**
 * Recent's wall (docs/plans/recent-redesign.md, cut A): a card a folder that pops (lifted on hover or focus, none of it
 * under Calm) -- its cover large, the photo Today would pick of it (most faces, the largest face, the most stars), a
 * strip of its next picks, its name without the date in front, a chip of when its newest photo was taken ("3 days
 * ago", "Nov 22") and its count -- and its actions: Slideshow (web/common/slideshow.js), Share (Today's image export,
 * web/common/today-export.js, of the folder's picks) and Open in Browse; the card itself opens Browse too. The stage's
 * actions are these same three (recent-stage.js). A folder of clips alone is its posters, and offers no slideshow. Each
 * picture of a card, its cover and its strip, is seen once half of it has been on screen a second (web/common/usage.js).
 */
import { api, failureSaid, libraryIn } from './common/api.js';
import { buildElement, replaceContent } from './common/dom.js';
import { cropOf } from './common/today-treatment.js';
import { openExport } from './common/today-export.js';
import { openSlideshow } from './common/slideshow.js';
import { usage } from './common/usage.js';
import { state } from './state.js';

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

/** A Date Taken as stored ("2026:12:09 20:27:46", a zone after it in a few) as its day: "Dec 9, 2026"; '' for none. */
export function daySaid(taken) {
    const match = /^(\d{4}):(\d{2}):(\d{2})/.exec(String(taken || ''));
    if (!match) return '';
    const [, year, month, day] = match;
    return `${MONTHS[Number(month) - 1]} ${Number(day)}, ${year}`;
}

/** A folder's dates: its one day, or the span from its oldest photo's to its newest's ("Sep 12 \u2013 Dec 2, 2026"). */
export function spanSaid(newest, oldest) {
    const last = daySaid(newest);
    const first = daySaid(oldest);
    if (!first || first === last) return last;
    const sameYear = first.slice(-4) === last.slice(-4);
    return `${sameYear ? first.slice(0, -6) : first} \u2013 ${last}`;
}

/** The thumbnails under a card's cover, after it. */
const STRIP = 4;

/**
 * When a folder's newest photo was taken (as stored, "2026:12:09 20:27:46"), said against the device's day `today`
 * ("YYYY-MM-DD"): "Today", "Yesterday", "3 days ago" within the week, else "Nov 22", "Nov 22, 2019" in another year.
 */
export function whenChip(taken, today) {
    const match = /^(\d{4}):(\d{2}):(\d{2})/.exec(String(taken || ''));
    if (!match) return '';
    const [, year, month, day] = match.map(Number);
    const [ty, tm, td] = String(today).split('-').map(Number);
    const days = Math.round((Date.UTC(ty, tm - 1, td) - Date.UTC(year, month - 1, day)) / 86400000);
    if (days === 0) return 'Today';
    if (days === 1) return 'Yesterday';
    if (days > 1 && days < 7) return `${days} days ago`;
    return `${MONTHS[month - 1]} ${day}${year === ty ? '' : `, ${year}`}`;
}

/** "1 photo", "93 photos". */
export function countSaid(count) {
    return count === 1 ? '1 photo' : `${count.toLocaleString()} photos`;
}

/** The ways the export says a folder (today-export.js `words`): its chip in place of "years ago", its dates for a window. */
const EXPORT_WORDS = Object.freeze({ ago: chip => chip, label: span => span, when: daySaid, monthDay: () => '', month: () => '' });

/** The folder as the export takes a Today reply: one card, its picks, its people the reply named. */
function exportReply(folder, today) {
    const year = Number(String(folder.newest).slice(0, 4));
    return {
        years: [{ year, ago: whenChip(folder.newest, today), title: folder.title, window: spanSaid(folder.newest, folder.oldest), picks: folder.picks, more: folder.more }],
        people: state.recent.people,
    };
}

/** Share the folder's picks as a picture (Today's export), its title over it. */
export function shareFolder(folder, today) {
    const md = String(folder.newest).slice(5, 10).replace(':', '-');
    openExport({
        reply: exportReply(folder, today), md, treatment: state.recent.treatment, scope: 'folder', words: EXPORT_WORDS,
        title: `Recent · ${folder.title}`, stem: 'recent',
    });
}

/**
 * The folder's photos large, one after another (web/common/slideshow.js), oldest first as its grid orders them: its ids
 * read as the grid's are, photos alone (`media=photo`). A read that fails says so on Recent's line.
 */
export function showFolder(folder) {
    const asked = ++state.recent.shown;
    const library = libraryIn(window.location.pathname);
    // Only the last ask, while Recent is open on the same library, draws anything.
    const current = () => state.recent.open && asked === state.recent.shown && library === libraryIn(window.location.pathname);
    return api.fetch(`/api/library/ids?kind=folder&folder=${encodeURIComponent(folder.path)}&recursive=0&media=photo`)
        .then(res => api.answered(res, 'The photos of this folder could not be read.'))
        .then(reply => {
            if (!current()) return;
            if (!reply.ids.length) throw Object.assign(new Error(`${folder.title} holds no photo now.`), { said: true });
            openSlideshow(reply.ids, 0, { label: folder.title });
        })
        .catch(err => {
            if (!current()) return;
            const said = document.getElementById('recent-said');
            said.classList.add('problem');
            replaceContent(said, failureSaid(err, 'The photos of this folder could not be read.'));
        });
}

/** Does the folder hold a photo to show one after another: its best pick is one (a clip comes after every photo). */
export const hasPhotos = (folder) => folder.picks.length > 0 && folder.picks[0].kind !== 'video';

/** The three actions of a folder, as buttons of `className`: Slideshow (none for clips alone), Share, Open in Browse. */
export function actionsOf(folder, className, { today, open }) {
    const button = (text, title, act) => {
        const made = buildElement('button', { className, text, title, attrs: { type: 'button' } });
        made.addEventListener('click', (event) => { event.stopPropagation(); act(); });
        return made;
    };
    return [
        hasPhotos(folder) ? button('Slideshow', `Show the photos of ${folder.title} large, one after another`, () => showFolder(folder)) : null,
        button('Share', `Share ${folder.title} as a picture`, () => shareFolder(folder, today)),
        button('Open in Browse', `Open ${folder.path} in Browse`, open),
    ].filter(Boolean);
}

/** A picture of a pick, cropped towards its faces in a box of `boxAspect`. */
export function pictureOf(pick, boxAspect, className = '') {
    const img = buildElement('img', { className, attrs: { alt: '', loading: 'lazy', decoding: 'async', src: api.image(pick.thumb) } });
    const [x, y] = cropOf(pick.focus, pick.width && pick.height ? pick.width / pick.height : 0, boxAspect);
    img.style.objectPosition = `${x}% ${y}%`;
    return img;
}

/** pictureOf, seen once it has been half on screen a second (web/common/usage.js). */
export function watched(pick, boxAspect) {
    const img = pictureOf(pick, boxAspect);
    usage.watch(img, pick.id);
    return img;
}

function cardOf(folder, today, open) {
    const [cover, ...rest] = folder.picks;
    const strip = rest.slice(0, STRIP);
    const card = buildElement('article', { className: 'recent-card', title: folder.path, data: { path: folder.path } }, [
        buildElement('button', { className: 'recent-cover', attrs: { type: 'button', 'aria-label': `Open ${folder.title} in Browse` } }, [
            cover ? watched(cover, 4 / 3) : null,
            cover && cover.kind === 'video' ? buildElement('span', { className: 'today-play', attrs: { 'aria-hidden': 'true' } }) : null,
        ]),
        strip.length ? buildElement('div', { className: 'recent-strip' }, strip.map(pick => watched(pick, 1))) : null,
        buildElement('div', { className: 'recent-about' }, [
            buildElement('span', { className: 'recent-name', text: folder.title }),
            buildElement('span', { className: 'recent-chip', text: whenChip(folder.newest, today), title: spanSaid(folder.newest, folder.oldest) }),
            buildElement('span', { className: 'recent-count', text: countSaid(folder.count) }),
        ]),
        buildElement('div', { className: 'recent-actions' }, actionsOf(folder, 'today-chip', { today, open: () => open(folder) })),
    ]);
    card.addEventListener('click', () => open(folder));
    return card;
}

/** Draw `folders` as the wall's cards (`append`: after those drawn, Show more's); `open(folder)` opens one in Browse. */
export function drawWall(folders, today, open, append = false) {
    const wall = document.getElementById('recent-list');
    const cards = folders.map(folder => cardOf(folder, today, open));
    if (append) wall.append(...cards);
    else replaceContent(wall, ...cards);
}
