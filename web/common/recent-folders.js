/**
 * Recent's folders as both pages read and say them (docs/plans/recent-redesign.md): the desktop's Recent
 * (web/tagpup/recent-page.js, recent-stage.js, recent-wall.js) and the phone's tab (web/tagpup/mobile-recent.js). One
 * reply, GET /api/library/recent-folders (tagpup.services.recent.folders): the server chooses the folders, their order,
 * each one's picks and the cloud, and withholds a viewer's hidden photos; a page only draws it.
 *
 * Here: the ask and Show more's page joined to the folders drawn; a folder's photo ids for its slideshow; its dates said
 * ("Dec 9, 2026", a span, a chip "3 days ago"); whether it holds a photo to show one after another; a pick's picture
 * cropped towards its faces; the folder as Today's image export (web/common/today-export.js) takes it.
 */
import { api } from './api.js';
import { buildElement } from './dom.js';
import { cropOf } from './today-treatment.js';

/** How many folders a page may ask at once (the server's services.recent LIMITS; refused above the last). */
export const RECENT_LIMITS = [12, 24, 48, 96];

/** The address of `limit` folders after the first `offset`, narrowed to a cloud item (`among`, {source, named}) or not. */
export function recentPath(limit, offset = 0, among = null) {
    const query = [`limit=${limit}`, `offset=${offset}`];
    if (among) query.push(`among=${encodeURIComponent(JSON.stringify(among.source))}`);
    return `/api/library/recent-folders?${query.join('&')}`;
}

/** A reply as held: it records the `among` it was asked for, so Show more pages the list drawn, not the one a chip is on its way to. */
export const heldReply = (answer, among) => ({ ...answer, among });

/** The reply drawn with Show more's page (`answer`) after it: its folders and people added, its `more` the page's. */
export function joinedReply(reply, answer) {
    return { ...reply, folders: [...reply.folders, ...answer.folders], more: answer.more, people: [...reply.people, ...answer.people] };
}

/**
 * The folder's photos for its slideshow, oldest first as its grid orders them, photos alone (`media=photo`): their ids, or
 * a refusal that says why (a folder emptied since the reply: a sentence of its own, `said`).
 */
export function folderIds(folder) {
    return api.fetch(`/api/library/ids?kind=folder&folder=${encodeURIComponent(folder.path)}&recursive=0&media=photo`)
        .then(res => api.answered(res, 'The photos of this folder could not be read.'))
        .then(reply => {
            if (!reply.ids.length) throw Object.assign(new Error(`${folder.title} holds no photo now.`), { said: true });
            return reply.ids;
        });
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

/** A Date Taken as stored ("2026:12:09 20:27:46", a zone after it in a few), or a day ("2026-12-09"), as its day: "Dec 9, 2026"; '' for none. */
export function daySaid(taken) {
    const match = /^(\d{4})[:-](\d{2})[:-](\d{2})/.exec(String(taken || ''));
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

/** Does the folder hold a photo to show one after another: its best pick is one (a clip comes after every photo). */
export const hasPhotos = (folder) => folder.picks.length > 0 && folder.picks[0].kind !== 'video';

/** A picture of a pick, cropped towards its faces in a box of `boxAspect`. */
export function folderPicture(pick, boxAspect, className = '') {
    const img = buildElement('img', { className, attrs: { alt: '', loading: 'lazy', decoding: 'async', src: api.image(pick.thumb) } });
    const [x, y] = cropOf(pick.focus, pick.width && pick.height ? pick.width / pick.height : 0, boxAspect);
    img.style.objectPosition = `${x}% ${y}%`;
    return img;
}

/** The ways the export says a folder (today-export.js `words`): its chip in place of "years ago", its dates for a window. */
const EXPORT_WORDS = Object.freeze({ ago: chip => chip, label: span => span, when: daySaid, monthDay: () => '', month: () => '' });

/**
 * What Today's image export opens on to share a folder's picks as a picture, its title over it: the folder as one card of
 * a Today reply, its picks, `people` the reply named; `treatment` the page's (today-treatment.js).
 */
export function folderExport(folder, today, people, treatment) {
    const year = Number(String(folder.newest).slice(0, 4));
    return {
        reply: {
            years: [{ year, ago: whenChip(folder.newest, today), title: folder.title, window: spanSaid(folder.newest, folder.oldest), picks: folder.picks, more: folder.more }],
            people,
        },
        md: String(folder.newest).slice(5, 10).replace(':', '-'), treatment, scope: 'folder', words: EXPORT_WORDS,
        title: `Recent · ${folder.title}`, stem: 'recent',
    };
}
