/**
 * The rail (docs/plans/workbench-cut-3-the-rail.md, cut 3a; DECISIONS 2026-12-08, THE RAIL OF DESTINATIONS): a column of
 * icons at the left of every desktop page, built by the header's `wireChrome` (chrome.js), so no page's markup or
 * `main.js` holds it. Its entries are the pages there are, and only those (an entry before its page exists is refused by
 * tests/test_every_rail_destination_is_served.py, which reads RAIL_ENTRIES below): Home (TagPup's page with `#today`,
 * On This Day, the page TagPup opens on: DECISIONS 2026-12-08, THE DESKTOP OPENS ON HOME), Browse (TagPup's page of
 * this library), Faces (TagTuner's: naming and matching faces; the people of
 * the library are browsed in Browse's navigator: DECISIONS 2026-12-11, THE FACE PAGE IS FACES), Tags (the workbench page's `#tags`, web/workbench/tags.js) and, at its foot,
 * Status (every library's, `/activity/`), History (the workbench page's `#history`, web/workbench/history.js) and
 * Settings (its `#settings`). The phone's page builds no header, so it has no rail. A view of the workbench
 * (`page: 'workbench'`) is at /<library>/workbench/ on the port of the page asking, which both apps serve; from a
 * page of no library (Status) the library opened last, else the address naming none, which the server sends to the
 * page that chooses one.
 *
 * Where each app is comes from the server (`appUrls`, `/api/apps`): the ports are the process's, so a page served on
 * TagTuner's port goes to TagPup's where the launcher put it. An app the process was not told of is an entry shown
 * disabled, its title saying why; a read that failed is asked again at the next click. The entry of the page shown is marked current, and a click
 * on it does nothing. A move within the page (Home on TagPup's, and back to Browse) changes the address's hash
 * and leaves nothing (`showHash`); a move to another page goes through the page's `beforeLeaving(go, stay)` as the
 * pill's choice of a library does (chrome.js `leaving`): a second click while that is asked replaces where it goes, and
 * once the page goes nothing more is done. At the remote door the rail's foot also names who is signed in
 * (web/common/me.js, `tagpup:me`) and holds Sign out, which ends the session (POST /api/signout) and goes to /signin;
 * this PC's own door shows neither. A click with Ctrl, Shift or the middle button opens the entry's address in a
 * new tab, and leaves this page as it is.
 */
import { api, libraryIn } from './api.js';
import { whoIsSignedIn } from './me.js';
import { buildElement } from './dom.js';
import { icon } from './icons.js';
import { libraryOfThePage, rememberedLibrary } from './library.js';

/**
 * The rail's entries, in its order, one a line (the guard reads them): an app's page on this library (`app`, as
 * `/api/apps` names it, with `hash` the view of it), a view of this library's workbench page (`page`, `hash`), or an
 * address every app serves alike (`path`); `foot` at the rail's foot; `needs` what the person must be able to do
 * to be shown it (web/common/me.js: History a contributor's, the workbench's other views the admin's, the Status
 * page this PC's, and Faces this PC's too: TagTuner's address at the remote door is this PC's loopback port, which the
 * proxy the person is at does not answer). A view of the workbench is shown by its page only to whom its entry is (web/workbench/views.js).
 */
export const RAIL_ENTRIES = Object.freeze([
    { id: 'home', app: 'tagpup', hash: '#today', label: 'Home', title: 'Home: this date in every past year' },
    { id: 'browse', app: 'tagpup', hash: '', label: 'Browse', title: 'Browse: folders, keywords, people, dates' },
    { id: 'faces', app: 'tuner', hash: '', needs: 'this-pc', label: 'Faces', title: 'Faces: identify faces and match them to people (TagTuner)' },
    { id: 'tags', page: 'workbench', hash: '#tags', needs: 'admin', label: 'Tags', title: 'Tags: the tag tree, its people and groups' },
    { id: 'status', path: '/activity/', foot: true, needs: 'this-pc', label: 'Status', title: 'Status: what runs and what ran, in every library' },
    { id: 'history', page: 'workbench', hash: '#history', foot: true, needs: 'contribute', label: 'History', title: "History: the library's last changes, each undoable" },
    { id: 'users', page: 'workbench', hash: '#users', foot: true, needs: 'admin', label: 'Users', title: 'Users: who may sign in, and their role in each library' },
    { id: 'settings', page: 'workbench', hash: '#settings', foot: true, needs: 'admin', label: 'Settings', title: "Settings: the library's, and this browser's look" },
]);

/** Each entry's icon, by a name written out (tests/frontend/icons.test.mjs reads it). */
const ICONS = Object.freeze({
    home: () => icon('home'), browse: () => icon('browse'), faces: () => icon('people'), tags: () => icon('tag'),
    status: () => icon('status'), history: () => icon('clock'), users: () => icon('person'),
    settings: () => icon('settings'),
});

/** The app each page given wireChrome is, as /api/apps names it; Status is none. */
const APP_OF_PAGE = Object.freeze({ tagpup: 'tagpup', tagtuner: 'tuner' });
const APP_NAMES = Object.freeze({ tagpup: 'TagPup', tuner: 'TagTuner' });

/** Each entry's move, by its id, once the page's rail is built: what goByTheRail calls. */
const RAIL_MOVES = new Map();

/** Go where the rail's entry `id` goes, the rail's way (the page asked first): for a control of the page that leads there. */
export function goByTheRail(id) {
    const move = RAIL_MOVES.get(id);
    if (move) move();
}

/** The workbench page of this library, else of the library opened last, with `hash`; on none the server chooses one. */
function workbenchAddress(hash) {
    const library = libraryOfThePage() || rememberedLibrary();
    return (library ? '/' + encodeURIComponent(library) : '') + '/workbench/' + hash;
}

/** Each app's page on this library, `{ tagpup: url, tuner: url }`, from the server once. */
let appUrlsAsked = null;

/**
 * Each app's page on this library, asked of the server once (a page on no library, Status, asks for the site's: each
 * app's page on none, which opens the library this browser opened last); `{}` when it could not say (asked again next
 * time) or names none (an app told no ports).
 */
export function appUrls() {
    if (!appUrlsAsked) {
        const ask = libraryIn(window.location.pathname) ? api.json : api.site.json;
        appUrlsAsked = ask('/api/apps')
            .then((data) => {
                // The server names `apps` always, {} when it was told no ports; a reply without it is a failure.
                if (!data || !data.apps) throw new Error((data && data.error) || 'no answer');
                return data.apps;
            })
            .catch(err => {
                console.error('Could not ask where the other app is:', err);
                appUrlsAsked = null;   // ask again next time
                return {};
            });
    }
    return Promise.resolve(appUrlsAsked);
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

/** The rail's foot at the remote door: who is signed in and Sign out; hidden until /api/me says it is not this PC. */
function wireWho() {
    const name = buildElement('span', { className: 'rail-who-name' });
    const button = buildElement('button', { className: 'rail-signout', text: 'Sign out', attrs: { type: 'button' } });
    const box = buildElement('div', { className: 'rail-who' }, [name, button]);
    box.dataset.rail = 'who';
    box.hidden = true;
    const show = () => {
        const who = whoIsSignedIn();
        box.hidden = !who;
        name.textContent = who ? who.name : '';
        box.title = who ? `Signed in as ${who.name}` : '';
    };
    document.addEventListener('tagpup:me', show);
    show();
    button.addEventListener('click', () => {
        button.disabled = true;
        api.site.json('/api/signout', { method: 'POST' })
            .catch(err => console.error('Could not sign out:', err))
            .finally(() => { window.location.href = '/signin'; });
    });
    return box;
}

/** The rail of `page` ('tagpup', 'tagtuner' or 'status'); `leave(go)` is the page's one way out (chrome.js). */
export function wireRail(page, leave) {
    const mine = APP_OF_PAGE[page] || null;
    const nav = buildElement('nav', { className: 'rail', attrs: { 'aria-label': 'Pages' } });
    const links = RAIL_ENTRIES.map((entry) => {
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

    const withinThePage = (entry) => (entry.page ? entry.page === page : Boolean(mine) && entry.app === mine);
    /** The hash of this page's own view shown, among the entries': '' for the page itself. */
    const viewShown = () => (RAIL_ENTRIES.some(e => withinThePage(e) && e.hash && e.hash === window.location.hash)
        ? window.location.hash : '');
    // A view of the workbench is current by its hash (views.js gives a bare address the first view's); Status by its path.
    const isCurrent = (entry) => {
        if (entry.page) return withinThePage(entry) && entry.hash === window.location.hash;
        return mine ? withinThePage(entry) && entry.hash === viewShown() : page === 'status' && entry.path === '/activity/';
    };

    /** The address of `entry` with `urls` (/api/apps; null while it is read), or '' while it has none. */
    function addressOf(entry, urls) {
        if (entry.path) return entry.path;
        if (withinThePage(entry)) return window.location.pathname + window.location.search + entry.hash;
        if (entry.page) return workbenchAddress(entry.hash);
        return urls && urls[entry.app] ? urls[entry.app] + entry.hash : '';
    }

    function draw(urls) {
        for (const { entry, link } of links) {
            const current = isCurrent(entry);
            const address = addressOf(entry, urls);
            if (current) link.setAttribute('aria-current', 'page');
            else link.removeAttribute('aria-current');
            if (address) {
                link.href = address;
                link.removeAttribute('aria-disabled');
                link.removeAttribute('tabindex');
                link.title = entry.title;
            } else {
                // Shown, reached by Tab and saying why.
                link.removeAttribute('href');
                link.setAttribute('aria-disabled', 'true');
                link.tabIndex = 0;
                link.title = urls === null ? `${entry.label}: finding where ${APP_NAMES[entry.app]} is...`
                    : `${entry.label} is ${APP_NAMES[entry.app]}'s page, and this server could not say where `
                        + `${APP_NAMES[entry.app]} is: it was started without it, or did not answer.`;
            }
        }
    }

    function choose(entry, link) {
        if (isCurrent(entry)) return;
        if (withinThePage(entry)) {
            // Another view of the workbench may leave edits behind: asked as a move to another page is.
            if (entry.page) leave(() => showHash(entry.hash), { page: entry.label });
            else showHash(entry.hash);
            return;
        }
        appUrls().then((urls) => {
            known = urls;
            draw(urls);
            const address = addressOf(entry, urls);
            if (!address) return;
            leave((gone) => {
                gone();
                link.classList.add('going');
                window.location.href = address;
            }, { page: entry.label });
        });
    }

    nav.append(wireWho());
    let known = null;   // /api/apps' answer, once read
    draw(known);
    window.addEventListener('hashchange', () => draw(known));
    // Back or Forward to an address that differs in more than its hash fires no hashchange in a browser, only popstate.
    window.addEventListener('popstate', () => draw(known));
    appUrls().then((urls) => {
        known = urls;
        draw(urls);
    });
    return nav;
}
