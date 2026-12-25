/**
 * A change made on another page of this browser, followed by the pages that show what it changed when they are next
 * looked at (docs/plans/workbench-cut-3-the-rail.md, cuts 3d and 3e). Two kinds, one stamp and one follower for both:
 * - `tags`: the Tags page (web/workbench/tags.js, through web/common/tag-editor.js) stamps each tag edit it sends;
 *   TagPup and the Faces page read their tags and people again (followTagEdits, web/tagpup/tags.js and web/faces/sidebar.js,
 *   called by each page's follow.js).
 * - `undone`: the History page (web/workbench/history.js) stamps each undo that changed something, for
 *   the library it was made in, which an admin's list may name another than the page's; TagPup and the Faces page
 *   read again what they show (web/tagpup/follow.js, web/faces/follow.js). TagPup's header Undo (web/tagpup/undo.js)
 *   stamps its own, and so reads again through the same follower.
 * A page looked at with nothing changed since it last looked reads nothing: an alt-tab back keeps what it shows, a name
 * half typed with it. Looked at is its tab shown again (visibilitychange), Back to it from the browser's cache of pages
 * (pageshow), or its window given the focus (focus): a page visible beside the Tags or History window is never hidden,
 * so only the focus says the owner came back to it. A page that stamps a change it follows itself reads it again at once,
 * through its own follower, and once only: the follower has seen that stamp, so its next look reads nothing.
 *
 * The stamp is a cookie, not localStorage, as the theme is (theme-early.js): localStorage is per origin, and the page
 * stamping may be reached on the local door's port (8090) while the page following is on the remote door's (8091); a cookie is per host and
 * ignores the port. Its value is when the change was made (ms), always later than the last of its kind, so two changes
 * in one millisecond are two. The tags' stamp is every library's of this browser (a page of one library looked at after
 * an edit in another reads its lists once, needlessly and harmlessly); an undo's is its library's (a library's name is
 * letters, digits, `-` and `_`, its case not its own: core.library). Kept a month: a page loaded afresh is given the
 * last undo's time, to drop what it kept in the browser from before it (TagPup's folder caches). A browser that keeps no
 * cookies keeps no stamp: its pages work, and follow nothing until they are loaded again.
 *
 * An edit is out for the time its POST takes, and its stamp is written when it answers: a page looked at in between
 * would see no stamp yet. So `whileChanging` also keeps a short-lived "changing" cookie of the kind (`tagpup-changing-tags`,
 * a minute at most: the Tags page closed mid-POST ends it) from the send to the answer, and a look that finds a follower's
 * kind changing looks again every half second, until the cookie is gone or the page is hidden (its next look is its
 * return), so the stamp written at the answer is followed without another focus. Stamping before the send as well would
 * read the lists before the change, and not after it.
 */
import { libraryIn } from './api.js';

/** What can change elsewhere: whether its stamp is the page's library's (else every library's). */
const KINDS = Object.freeze({ tags: { ofTheLibrary: false }, undone: { ofTheLibrary: true } });
const A_MONTH = 30 * 24 * 60 * 60;

const pageLibrary = () => libraryIn(window.location.pathname);

/** The cookie of `kind` for `library` (the page's by default): `tagpup-changed-tags`, `tagpup-changed-undone-birch-lane`. */
function cookieOf(kind, library = pageLibrary()) {
    return 'tagpup-changed-' + kind + (KINDS[kind].ofTheLibrary && library ? '-' + library.toLowerCase() : '');
}

/** When this browser last made a change of `kind` in `library`, the page's by default (ms), or 0. */
function lastChange(kind, library) {
    const name = cookieOf(kind, library) + '=';
    const found = document.cookie.split(/;\s*/).find(part => part.startsWith(name));
    return (found && Number(found.slice(name.length))) || 0;
}

/** The cookie saying a change of `kind` is being sent: `tagpup-changing-tags`. */
function changingCookie(kind) {
    return cookieOf(kind).replace('tagpup-changed-', 'tagpup-changing-');
}

function isChanging(kind) {
    const name = changingCookie(kind) + '=';
    return document.cookie.split(/;\s*/).some(part => part.startsWith(name));
}

const LOOK_AGAIN_MS = 500;
const TIME_OUT_S = 60;
const sending = {};
let lookAgain = null;

/**
 * Run `send()` (a change of `kind` on its way), keep the changing cookie from now until it has answered or failed, and
 * stamp the change then, whatever the answer: what a refusal left is known only by reading again. Two sends at once keep
 * the cookie until the last is done.
 */
export async function whileChanging(kind, send) {
    sending[kind] = (sending[kind] || 0) + 1;
    document.cookie = `${changingCookie(kind)}=1; Path=/; Max-Age=${TIME_OUT_S}; SameSite=Strict`;
    try {
        return await send();
    } finally {
        sending[kind] -= 1;
        if (!sending[kind]) document.cookie = `${changingCookie(kind)}=; Path=/; Max-Age=0; SameSite=Strict`;
        stampChanged(kind);
    }
}

/** This page's followers: each its kind, the stamp it last saw, and what it reads again. */
const followers = [];

/**
 * A change of `kind` was made on this page, in `library` (the page's by default): the other pages that follow it read
 * again when they are next looked at, and this page's own followers of `kind` read again now, having seen it, unless it
 * was another library's.
 */
export function stampChanged(kind, library = pageLibrary()) {
    const at = Math.max(Date.now(), lastChange(kind, library) + 1);
    document.cookie = `${cookieOf(kind, library)}=${at}; Path=/; Max-Age=${A_MONTH}; SameSite=Strict`;
    if (cookieOf(kind, library) !== cookieOf(kind)) return;
    for (const follower of followers) {
        if (follower.kind !== kind) continue;
        follower.seen = lastChange(kind);
        follower.reread(follower.seen || at);
    }
}

/** The page looked at: each follower whose kind was changed since it last looked reads again, once. */
function look() {
    if (document.visibilityState === 'hidden') return;
    for (const follower of followers) {
        const at = lastChange(follower.kind);
        if (at === follower.seen) continue;
        follower.seen = at;
        follower.reread(at);
    }
    if (!lookAgain && followers.some(follower => isChanging(follower.kind))) {
        lookAgain = setTimeout(() => {
            lookAgain = null;
            look();
        }, LOOK_AGAIN_MS);
    }
}

/**
 * Call `reread(at)` each time this page is looked at after a change of `kind` made since it last looked: the stamp seen
 * when this is called is the page's own read, made at its start. Returns that stamp (0: none), for what the page kept in
 * the browser from before it.
 */
export function followChangedElsewhere(kind, reread) {
    if (!followers.length) {
        document.addEventListener('visibilitychange', look);
        window.addEventListener('pageshow', (event) => {
            if (event.persisted) look();
        });
        window.addEventListener('focus', look);
    }
    const follower = { kind, seen: lastChange(kind), reread };
    followers.push(follower);
    return follower.seen;
}
