/**
 * Recent's wall (docs/plans/recent-redesign.md, cut A): a card a folder that pops (lifted on hover or focus, none of it
 * under Calm) -- its cover large, the photo Today would pick of it (most faces, the largest face, the most stars), a
 * strip of its next picks, its name without the date in front, a chip of when its newest photo was taken ("3 days
 * ago", "Nov 22") and its count -- and its actions: Slideshow (web/common/slideshow.js), Share (Today's image export,
 * web/common/today-export.js, of the folder's picks) and Open in Browse; the card itself opens Browse too. The stage's
 * actions are these same three (recent-stage.js). A folder of clips alone is its posters, and offers no slideshow. Each
 * picture of a card, its cover and its strip, is seen once half of it has been on screen a second (web/common/usage.js).
 * What the phone's Recent says and asks the same way is web/common/recent-folders.js.
 */
import { failureSaid, libraryIn } from './common/api.js';
import { buildElement, replaceContent } from './common/dom.js';
import { folderExport, folderIds, folderPicture, hasPhotos, spanSaid, whenChip } from './common/recent-folders.js';
import { openExport } from './common/today-export.js';
import { openSlideshow } from './common/slideshow.js';
import { usage } from './common/usage.js';
import { countSaid } from './format.js';
import { state } from './state.js';

/** The thumbnails under a card's cover, after it. */
const STRIP = 4;

/** Share the folder's picks as a picture (Today's export), its title over it. */
export function shareFolder(folder, today) {
    openExport(folderExport(folder, today, state.recent.people, state.recent.treatment));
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
    return folderIds(folder)
        .then(ids => {
            if (current()) openSlideshow(ids, 0, { label: folder.title });
        })
        .catch(err => {
            if (!current()) return;
            const said = document.getElementById('recent-said');
            said.classList.add('problem');
            replaceContent(said, failureSaid(err, 'The photos of this folder could not be read.'));
        });
}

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

/** folderPicture, seen once it has been half on screen a second (web/common/usage.js). */
export function watched(pick, boxAspect) {
    const img = folderPicture(pick, boxAspect);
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
