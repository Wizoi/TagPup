/**
 * The rail (docs/plans/workbench-cut-3-the-rail.md, cut 3a; DECISIONS 2026-12-08, THE RAIL OF DESTINATIONS): a column of
 * icons at the left of every desktop page, built by the header's `wireChrome` (chrome.js), so no page's markup or
 * `main.js` holds it. Its entries are the pages there are, and only those (an entry before its page exists is refused by
 * tests/test_every_rail_destination_is_served.py, which reads RAIL_ENTRIES below): Home (TagPup's page with `#today`,
 * On This Day, the page TagPup opens on: DECISIONS 2026-12-08, THE DESKTOP OPENS ON HOME), Recent (TagPup's page with
 * `#recent`, the folders of the photos taken last: docs/plans/recent-folders.md), Browse (TagPup's page of
 * this library), Collections (TagPup's page with `#collections`, the person's own: docs/plans/collections.md), Albums (TagPup's page
 * with `#albums`, the published albums: docs/plans/albums.md), Faces (the Faces page, /<library>/faces/: naming and matching faces; the people of
 * the library are browsed in Browse's navigator: DECISIONS 2026-12-11, THE FACE PAGE IS FACES), Gather (TagPup's page with
 * `?view=gathering`, the admin's: a new gathering's Name step and the gatherings not finished, web/tagpup/gathering-name.js;
 * docs/plans/gather-redesign.md, V4), Tags (the workbench page's `#tags`, web/workbench/tags.js) and, at its foot,
 * one entry of the two: Admin for an admin (the workbench page's `#admin`: what needs attention, how many on its icon,
 * and the pages Status, People & access, Activity, Settings and Security; web/workbench/admin.js), History for a contributor (its
 * `#history`, their own changes: web/workbench/history.js). The phone's page builds no header, so it has no rail.
 *
 * Every page is the one server's (DECISIONS 2026-12-11, FACES IS A PAGE OF TAGPUP), so every entry is an address on it,
 * relative to no host or port: a page under this library's address (`page`, PAGE_PATHS). From a page of no library (Status) a page's address is the library opened last's, else the one naming none,
 * which the server sends to the page that chooses one. The entry of the page shown is marked current, and a click
 * on it does nothing. A move within the page (Home on TagPup's, and back to Browse) changes the address's hash
 * and leaves nothing (`showHash`); a move to another page goes through the page's `beforeLeaving(go, stay)` as the
 * pill's choice of a library does (chrome.js `leaving`): a second click while that is asked replaces where it goes, and
 * once the page goes nothing more is done. At the remote door the rail's foot also holds Account, the person's own
 * account (/account, web/signin/account.js; its title names who is signed in, never the rail, where a long name would
 * spill), and Sign out, which ends the session (POST /api/signout) and goes to /signin (web/common/me.js, `tagpup:me`);
 * this PC's own door shows neither. A click with Ctrl, Shift or the middle button opens the entry's address in a
 * new tab, and leaves this page as it is.
 */
import { ACCOUNT_ADDRESS, can, openingAccountFrom, signOut, whoIsSignedIn } from './me.js';
import { api } from './api.js';
import { buildElement, isPlainClick } from './dom.js';
import { albumsShown } from './features.js';
import { icon } from './icons.js';
import { libraryOfThePage, rememberedLibrary } from './library.js';
import { answerOf, poller, SHOWN } from './poll.js';

/**
 * The rail's entries, in its order, one a line (the guard reads them): a page of this library (`page`, PAGE_PATHS,
 * with `hash` the view of it, or `view` the kind of view of the library its address opens: Gather's `?view=gathering`);
 * `foot` at the rail's foot; `needs` what the person must be able to do to be shown it (web/common/me.js), `unless` what
 * they must not (History is in Admin for who has it). A view of the workbench is shown by its page only to whom its
 * entry's `needs` is met (web/workbench/views.js); `unless` is the rail's alone.
 */
export const RAIL_ENTRIES = Object.freeze([
    { id: 'home', page: 'tagpup', hash: '#today', label: 'Home', title: 'Home: this date in every past year' },
    { id: 'recent', page: 'tagpup', hash: '#recent', label: 'Recent', title: 'Recent: the folders of the photos taken last' },
    { id: 'browse', page: 'tagpup', hash: '', label: 'Browse', title: 'Browse: folders, keywords, people, dates' },
    { id: 'collections', page: 'tagpup', hash: '#collections', label: 'Collections', title: 'Collections: your own sets of photos and folders' },
    { id: 'albums', page: 'tagpup', hash: '#albums', label: 'Albums', title: "Albums: the family's published albums, on their shelves" },
    { id: 'faces', page: 'faces', hash: '', needs: 'contribute', label: 'Faces', title: 'Faces: identify faces and match them to people' },
    { id: 'gather', page: 'tagpup', hash: '', view: 'gathering', needs: 'admin', label: 'Gather', title: "Gather: an event's photos from Google Photos, OneDrive and guests, into a folder" },
    { id: 'tags', page: 'workbench', hash: '#tags', needs: 'admin', label: 'Tags', title: 'Tags: the tag tree, its people and groups' },
    { id: 'history', page: 'workbench', hash: '#history', foot: true, needs: 'contribute', unless: 'admin', label: 'History', title: "History: the library's last changes, each undoable" },
    { id: 'admin', page: 'workbench', hash: '#admin', foot: true, needs: 'admin', label: 'Admin', title: 'Admin: what needs attention, Status, people, activity, settings and security' },
]);

/** Each entry's icon, by a name written out (tests/frontend/icons.test.mjs reads it). */
const ICONS = Object.freeze({
    home: () => icon('home'), recent: () => icon('folder'), browse: () => icon('browse'), collections: () => icon('photo'), albums: () => icon('album'), faces: () => icon('people'), gather: () => icon('download'), tags: () => icon('tag'),
    history: () => icon('clock'), admin: () => icon('admin'),
});

/** Where each page of a library is under its address (tagpup.core.library: FACES_PAGE, WORKBENCH_PAGE). */
const PAGE_PATHS = Object.freeze({ tagpup: '/', faces: '/faces/', workbench: '/workbench/' });

/** Each entry's move, by its id, once the page's rail is built: what goByTheRail calls. */
const RAIL_MOVES = new Map();

/** Go where the rail's entry `id` goes, the rail's way (the page asked first): for a control of the page that leads there. */
export function goByTheRail(id) {
    const move = RAIL_MOVES.get(id);
    if (move) move();
}

/**
 * The page `page` (PAGE_PATHS) of `library`: by default this library, else the library opened last; with `hash`; on none
 * the server chooses one. What every way to another page of a library is spelled with: the rail's, a page's own links,
 * and a page of no library linking into one it names (Status's Storage section, a gathering in its library).
 */
export function pageAddress(page, hash = '', library = libraryOfThePage() || rememberedLibrary()) {
    return (library ? '/' + encodeURIComponent(library) : '') + PAGE_PATHS[page] + hash;
}

/** What a view of a page is known by: its address's first part, before a `/` or a `?` (`#history?by=wren` is `#history`,
 * `#admin/people` is `#admin`). */
export function viewPart(hash) {
    return hash.split(/[/?]/)[0];
}

/** The hash of the Admin page `page`, its tab `tab` (one named for the page is the page's own address) and `query`, a
 * string without its `?`; of the overview for no page. */
export function adminAddress(page = '', tab = '', query = '') {
    return ['#admin', page, tab === page ? '' : tab].filter(Boolean).join('/') + (query ? `?${query}` : '');
}

/** Status's page, a page of Admin's that is no view of the workbench (its own: web/activity/), and its tabs, in order: the
 * one place each is spelled (Admin's card for it, its own tab row, the job line and the account page's link read them). */
export const STATUS_ADDRESS = '/activity/';
export const STATUS_TABS = Object.freeze([['now', 'Now'], ['jobs', 'Jobs'], ['libraries', 'Libraries'],
    ['resources', 'Resources'], ['logs', 'Logs']].map(([id, text]) => Object.freeze({ id, text })));

/** Where in Admin `hash` is: `{ page, tab, query }`, each '' when it names none: adminAddress's inverse. */
export function adminPlace(hash) {
    const [, page, tab, query] = hash.match(/^[^/?]*\/?([^/?]*)\/?([^?]*)\??(.*)$/);
    return { page, tab: tab || page, query };
}

/** What waits for the admin was read, or could not be: `{ count, old }` (`count` null when never read, `old` when not all
 * of it was read just now). The rail asks it for the page; a page's own line hears it here (Status's Now). */
export const ATTENTION_READ = 'tagpup:attention';

/**
 * How many things need attention, on the rail's Admin: asked (`attention`, web/common/poll.js) once /api/me said the
 * person is an admin -- anyone else's ask is refused, which asks /api/me again -- and each time the page is looked at
 * again. One that failed, or could not read a source, leaves the last count marked old, never 0.
 */
function wireAttention(link, label) {
    const badge = buildElement('span', { className: 'rail-count', attrs: { 'aria-hidden': 'true' } });
    badge.hidden = true;
    link.append(badge);
    let count = null;
    const show = (old) => {
        badge.hidden = !count && !old;
        badge.textContent = count ? String(count) : old ? '?' : '';
        badge.classList.toggle('old', old);
        link.setAttribute('aria-label', `${label}${count ? `, ${count} to look at` : ''}${old ? ', not all read just now' : ''}`);
        document.dispatchEvent(new CustomEvent(ATTENTION_READ, { detail: { count, old } }));
    };
    const poll = poller('attention', () => answerOf(api.site.json('/api/activity/attention')).then((said) => {
        if (poll.stopped || !said || said.success === false) return said;
        count = said.count;
        show(said.stale.length > 0);
        return said;
    }), SHOWN, (nextAt) => { if (nextAt) show(true); });
    document.addEventListener('tagpup:me', () => {
        if (can('admin')) {
            if (poll.stopped) poll.start();
        } else if (!poll.stopped) {
            poll.stop();
            count = null;
            show(false);
        }
    });
}

/** What a page's own move of its address (a step of history, or the address replaced: no hashchange, no popstate) is said
 * with: the rail's current entry follows it. */
const ADDRESS_MOVED = 'tagpup:address-moved';

/** Say the page moved its address itself (web/tagpup/history-entries.js: a view opened or closed in the page). */
export function addressMoved() {
    window.dispatchEvent(new Event(ADDRESS_MOVED));
}

/**
 * Show `hash` ('' for none) in the page's address without a step of history, and say so with a `hashchange`: the page's
 * own views (Today) and the rail's current entry follow it. A step of history would be the page's history of folders
 * and views (library-view.js), which a hash is not.
 */
export function showHash(hash) {
    const { pathname, search } = window.location;
    if (window.location.hash === hash) return;
    window.history.replaceState(window.history.state, '', pathname + search + hash);
    window.dispatchEvent(new HashChangeEvent('hashchange'));
}

/**
 * The rail's foot at the remote door: Account and Sign out, each an entry of a word and an icon as the rest are; hidden
 * until /api/me says it is not this PC. Account goes the page's way (`leave`, the edits waiting asked of first).
 */
function wireWho(leave) {
    const entry = (tag, picture, label, attrs) => buildElement(tag, { className: 'rail-entry rail-who-entry', attrs }, [
        picture, buildElement('span', { className: 'rail-label', text: label }),
    ]);
    const account = entry('a', icon('account'), 'Account', { href: ACCOUNT_ADDRESS, 'aria-label': 'My account' });
    account.dataset.rail = 'account';
    const button = entry('button', icon('sign-out'), 'Sign out', { type: 'button', 'aria-label': 'Sign out', title: 'Sign out' });
    button.dataset.rail = 'sign-out';
    const box = buildElement('div', { className: 'rail-who' }, [account, button]);
    box.dataset.rail = 'who';
    box.hidden = true;
    const show = () => {
        const who = whoIsSignedIn();
        box.hidden = !who;
        account.title = who ? `My account: signed in as ${who.name}` : '';
    };
    document.addEventListener('tagpup:me', show);
    show();
    account.addEventListener('click', (event) => {
        openingAccountFrom();   // My account's Back comes straight here, a tab opened by Ctrl too (it copies the tab's storage)
        if (!isPlainClick(event)) return;
        event.preventDefault();
        leave((gone) => {
            gone();
            account.classList.add('going');
            window.location.href = ACCOUNT_ADDRESS;
        }, { page: 'My account' });
    });
    button.addEventListener('click', () => {
        if (button.disabled) return;
        button.disabled = true;
        signOut();
    });
    return box;
}

/** The rail of `page` ('tagpup', 'faces', 'workbench' or 'status'); `leave(go)` is the page's one way out (chrome.js). */
export function wireRail(page, leave) {
    const nav = buildElement('nav', { className: 'rail', attrs: { 'aria-label': 'Pages' } });
    // Albums hidden (web/common/features.js): its entry is not drawn.
    const entries = RAIL_ENTRIES.filter(entry => entry.id !== 'albums' || albumsShown());
    const links = entries.map((entry, at) => {
        // The foot's entries gathered at the bottom, whichever of them the role shows (#4085): a spacer takes the free height.
        if (entry.foot && !(at && entries[at - 1].foot)) nav.append(buildElement('div', { className: 'rail-spacer' }));
        const link = buildElement('a', { className: entry.foot ? 'rail-entry rail-foot' : 'rail-entry' }, [
            ICONS[entry.id](), buildElement('span', { className: 'rail-label', text: entry.label }),
        ]);
        link.dataset.rail = entry.id;
        if (entry.needs) link.dataset.needs = entry.needs;
        link.setAttribute('aria-label', entry.label);
        link.addEventListener('click', (event) => {
            if (!isPlainClick(event)) {
                if (!link.hasAttribute('href')) event.preventDefault();
                return;   // a new tab or window, by the browser: this page stays
            }
            event.preventDefault();
            choose(entry, link);
        });
        nav.append(link);
        RAIL_MOVES.set(entry.id, () => choose(entry, link));
        return { entry, link };
    });

    const withinThePage = (entry) => entry.page === page;
    /** The hash of this page's own view shown, among the entries' (viewPart): '' for the page itself. */
    const viewShown = () => {
        const hash = viewPart(window.location.hash);
        return RAIL_ENTRIES.some(e => withinThePage(e) && e.hash && e.hash === hash) ? hash : '';
    };
    /** The kind of view of the library the address opens (`?view=`), among the entries' (Gather's `gathering`): '' for
     * any other, which is Browse's. */
    const kindShown = () => {
        const kind = new URLSearchParams(window.location.search).get('view');
        return RAIL_ENTRIES.some(e => withinThePage(e) && e.view && e.view === kind) ? kind : '';
    };
    // A view of a page is current by its hash (the workbench's views.js gives a bare address the first view's); the page
    // itself by the kind of view it shows (Browse any, Gather a gathering's). Status is a page of Admin's.
    const isCurrent = (entry) => (page === 'status' ? entry.id === 'admin' : withinThePage(entry) && entry.hash === viewShown()
        && Boolean(entry.hash || (entry.view || '') === kindShown()));

    /** The address of `entry`: within the page, a view's hash over what the page shows; Browse keeps the view shown, but
     * a gathering's (the page with no view named); Gather keeps only its Name step (a gathering with no value), else opens
     * it afresh. */
    function addressOf(entry) {
        const opens = entry.view ? `?view=${entry.view}` : '';
        if (!withinThePage(entry)) return pageAddress(entry.page, opens + entry.hash);
        const kind = kindShown();
        const keeps = entry.hash || (entry.view ? kind === entry.view && !new URLSearchParams(window.location.search).get('value') : !kind);
        return window.location.pathname + (keeps ? window.location.search : opens) + entry.hash;
    }

    function draw() {
        for (const { entry, link } of links) {
            if (isCurrent(entry)) link.setAttribute('aria-current', 'page');
            else link.removeAttribute('aria-current');
            link.href = addressOf(entry);
            link.title = entry.title;
        }
    }

    function choose(entry, link) {
        const { pathname, search } = window.location;
        const here = addressOf(entry) === pathname + search + (entry.hash || '');
        const inside = entry.id === 'admin' && adminPlace(window.location.hash).page;   // a page of Admin's: the overview is elsewhere
        if (isCurrent(entry) && here && !inside) return;   // shown already; Gather on an open gathering goes to its Name step
        if (withinThePage(entry) && here) {
            // Another view of the workbench may leave edits behind: asked as a move to another page is.
            if (entry.page === 'workbench') leave(() => showHash(entry.hash), { page: entry.label });
            else showHash(entry.hash);
            return;
        }
        const address = addressOf(entry);
        leave((gone) => {
            gone();
            link.classList.add('going');
            window.location.href = address;
        }, { page: entry.label });
    }

    const admin = links.find(({ entry }) => entry.id === 'admin');
    wireAttention(admin.link, admin.entry.label);
    document.addEventListener('tagpup:me', () => links.forEach(({ entry, link }) => {
        if (entry.unless) link.hidden = can(entry.unless);
    }));

    nav.append(wireWho(leave));
    draw();
    window.addEventListener('hashchange', draw);
    // Back or Forward to an address that differs in more than its hash fires no hashchange in a browser, only popstate.
    window.addEventListener('popstate', draw);
    window.addEventListener(ADDRESS_MOVED, draw);
    return nav;
}
