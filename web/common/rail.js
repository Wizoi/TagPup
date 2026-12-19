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
 * Status (every library's, `/activity/`), Usage (the workbench page's `#usage`, the admin's: web/workbench/usage.js), History (the workbench page's `#history`, web/workbench/history.js) and
 * Settings (its `#settings`). The phone's page builds no header, so it has no rail.
 *
 * Every page is the one server's (DECISIONS 2026-12-11, FACES IS A PAGE OF TAGPUP), so every entry is an address on it,
 * relative to no host or port: a page under this library's address (`page`, PAGE_PATHS), or a path of the site's
 * (`path`). From a page of no library (Status) a page's address is the library opened last's, else the one naming none,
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
import { api } from './api.js';
import { ACCOUNT_ADDRESS, openingAccountFrom, whoIsSignedIn } from './me.js';
import { buildElement } from './dom.js';
import { albumsShown } from './features.js';
import { icon } from './icons.js';
import { libraryOfThePage, rememberedLibrary } from './library.js';

/**
 * The rail's entries, in its order, one a line (the guard reads them): a page of this library (`page`, PAGE_PATHS,
 * with `hash` the view of it, or `view` the kind of view of the library its address opens: Gather's `?view=gathering`), or an
 * address of the site's (`path`); `foot` at the rail's foot; `needs` what the person must be able to do
 * to be shown it (web/common/me.js: History a contributor's, the workbench's other views the admin's, the Status
 * page this PC's, Faces a contributor's at either door). A view of the workbench is shown by its page only to whom its entry is (web/workbench/views.js).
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
    { id: 'status', path: '/activity/', foot: true, needs: 'this-pc', label: 'Status', title: 'Status: what runs and what ran, in every library' },
    { id: 'usage', page: 'workbench', hash: '#usage', foot: true, needs: 'admin', label: 'Usage', title: 'Usage: which photos and folders people look at' },
    { id: 'history', page: 'workbench', hash: '#history', foot: true, needs: 'contribute', label: 'History', title: "History: the library's last changes, each undoable" },
    { id: 'users', page: 'workbench', hash: '#users', foot: true, needs: 'admin', label: 'Users', title: 'Users: who may sign in, and their role in each library' },
    { id: 'links', page: 'workbench', hash: '#links', foot: true, needs: 'admin', label: 'Public links', title: 'Public links: every link to a collection, and Revoke' },
    { id: 'settings', page: 'workbench', hash: '#settings', foot: true, needs: 'admin', label: 'Settings', title: "Settings: the library's, and this browser's look" },
]);

/** Each entry's icon, by a name written out (tests/frontend/icons.test.mjs reads it). */
const ICONS = Object.freeze({
    home: () => icon('home'), recent: () => icon('folder'), browse: () => icon('browse'), collections: () => icon('photo'), albums: () => icon('album'), faces: () => icon('people'), gather: () => icon('download'), tags: () => icon('tag'),
    status: () => icon('status'), usage: () => icon('chart'), history: () => icon('clock'), users: () => icon('person'),
    links: () => icon('link'), settings: () => icon('settings'),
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
 * The page `page` (PAGE_PATHS) of this library, else of the library opened last, with `hash`; on none the server
 * chooses one. What every way to another page of the library is spelled with: the rail's, and a page's own links.
 */
export function pageAddress(page, hash = '') {
    const library = libraryOfThePage() || rememberedLibrary();
    return (library ? '/' + encodeURIComponent(library) : '') + PAGE_PATHS[page] + hash;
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
        if (event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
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
        api.site.json('/api/signout', { method: 'POST' })
            .catch(err => console.error('Could not sign out:', err))
            .finally(() => { window.location.href = '/signin'; });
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
            if (event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) {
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
    /** The hash of this page's own view shown, among the entries' (its words after a `?` not part of it: #history?by=wren
     * is History's): '' for the page itself. */
    const viewShown = () => {
        const hash = window.location.hash.split('?')[0];
        return RAIL_ENTRIES.some(e => withinThePage(e) && e.hash && e.hash === hash) ? hash : '';
    };
    /** The kind of view of the library the address opens (`?view=`), among the entries' (Gather's `gathering`): '' for
     * any other, which is Browse's. */
    const kindShown = () => {
        const kind = new URLSearchParams(window.location.search).get('view');
        return RAIL_ENTRIES.some(e => withinThePage(e) && e.view && e.view === kind) ? kind : '';
    };
    // A view of a page is current by its hash (the workbench's views.js gives a bare address the first view's); the page
    // itself by the kind of view it shows (Browse any, Gather a gathering's); Status by its path.
    const isCurrent = (entry) => (entry.page ? withinThePage(entry) && entry.hash === viewShown()
        && Boolean(entry.hash || (entry.view || '') === kindShown())
        : page === 'status' && entry.path === '/activity/');

    /** The address of `entry`: within the page, a view's hash over what the page shows; Browse keeps the view shown, but
     * a gathering's (the page with no view named); Gather keeps only its Name step (a gathering with no value), else opens
     * it afresh. */
    function addressOf(entry) {
        if (entry.path) return entry.path;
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
        if (isCurrent(entry) && (entry.path || here)) return;   // shown already; Gather on an open gathering goes to its Name step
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

    // Users counts the people asking to join (the admin's, from /api/me): a small number on its icon.
    const users = links.find(({ entry }) => entry.id === 'users').link;
    const count = buildElement('span', { className: 'rail-count', attrs: { 'aria-hidden': 'true' } });
    count.hidden = true;
    users.append(count);
    document.addEventListener('tagpup:me', (event) => {
        const asking = (event.detail && event.detail.asking) || 0;
        count.hidden = !asking;
        count.textContent = asking ? String(asking) : '';
        users.setAttribute('aria-label', asking ? `Users, ${asking} asking to join` : 'Users');
    });

    nav.append(wireWho(leave));
    draw();
    window.addEventListener('hashchange', draw);
    // Back or Forward to an address that differs in more than its hash fires no hashchange in a browser, only popstate.
    window.addEventListener('popstate', draw);
    window.addEventListener(ADDRESS_MOVED, draw);
    return nav;
}
