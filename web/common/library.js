/**
 * Listing, choosing, remembering and making a library: what the header's pill (web/common/chrome.js) and the phone's
 * list of libraries (web/tagpup/mobile-library.js) do with one.
 */
import { api, libraryIn, pageIn } from './api.js';
import { openNewLibrary } from './new-library.js';

// The library opened last, kept in this browser. The server used to keep it, in
// config.ini, and wrote that file whenever a library was chosen (docs/findings.md,
// #100); now a library is only ever reached by its URL, and this is where a bare
// URL learns which one.
const LIBRARY_KEY = 'tagpup.library';

export function rememberedLibrary() {
    try { return localStorage.getItem(LIBRARY_KEY); } catch (e) { return null; }
}

export function rememberLibrary(name) {
    try {
        if (name) localStorage.setItem(LIBRARY_KEY, name);
        else localStorage.removeItem(LIBRARY_KEY);
    } catch (e) { /* a browser that keeps nothing: the picker asks each time */ }
}

// The library this browser just made, and its root's folder, kept for the one page load that follows: that load opens
// Manage folders there.
const WELCOME_KEY = 'tagpup.new-library';

/** What Manage folders says when it opens on a library just made. */
export const NEW_LIBRARY_LINE = 'Add the folders this library holds.';

/**
 * `{ folder }` once, on the first load of a library made just now (and only if this page is that library): the folder of
 * its root, '' for none, where Manage folders opens; else null. The mark is taken whatever the answer -- one that does
 * not parse too (an older page's, the library's name alone) -- so a later reload, or another library, does not open
 * Manage folders.
 */
export function takeNewLibraryWelcome() {
    let held = null;
    try {
        held = sessionStorage.getItem(WELCOME_KEY);
        sessionStorage.removeItem(WELCOME_KEY);
    } catch (e) { return null; }
    let made = null;
    try {
        made = JSON.parse(held);
    } catch (e) { return null; }
    if (!made || made.library !== libraryIn(window.location.pathname)) return null;
    return { folder: made.folder || '' };
}

/**
 * The parameters of an address that name a view of a library (web/tagpup/library-source.js): its source, its order and what it
 * shows (`media`; a gathering's `show` and `aside`, and `folder`, the folder its Name step was opened for: gathering-view.js).
 * The one list: leaving a view, and going to another library, take all of them away (findings #697).
 */
export const VIEW_PARAMS = Object.freeze(['view', 'value', 'recursive', 'order', 'media', 'show', 'aside', 'folder']);

/**
 * The one spelling of a view's address (`?view=<kind>&value=<value>&...`): its kind, its value as text (none: null or ''),
 * then `parts`, [[name, value]] of VIEW_PARAMS, each left out when empty. The TagPup page's views (library-source.js
 * viewSearch) and the workbench's old Gather addresses (views.js gatherMovedTo) alike.
 */
export function viewAddress(kind, value, parts = []) {
    const params = new URLSearchParams([['view', kind]]);
    if (value !== null && value !== undefined && value !== '') params.set('value', value);
    for (const [name, text] of parts) if (text) params.set(name, text);
    return `?${params.toString()}`;
}

/** The parameter an address naming no library carries to say the page it was asked as (tagpup/web/workbench_routes.py),
 * and the pages it may name: the library chosen opens that page. */
export const PAGE_PARAM = 'page';
const CARRIED_PAGES = Object.freeze({ workbench: 'workbench/' });

/**
 * The same page's address for another library: the desktop's, the phone's (/<name>/mobile.html) or the workbench's
 * (/<name>/workbench/), with its folder (?path) and the view its hash names (#settings); a view of this library's
 * photos (VIEW_PARAMS) does not go with it. From an address naming no library, the page its PAGE_PARAM names.
 */
export function libraryAddress(name) {
    const params = new URLSearchParams(window.location.search);
    for (const own of VIEW_PARAMS) params.delete(own);
    let page = pageIn(window.location.pathname);
    if (!libraryIn(window.location.pathname) && params.has(PAGE_PARAM)) {
        page = CARRIED_PAGES[params.get(PAGE_PARAM)] || page;
        params.delete(PAGE_PARAM);
    }
    const search = params.toString();
    return '/' + name + '/' + page + (search ? '?' + search : '') + window.location.hash;
}

/** Go to the same page on another library: another library is another page, never this one reset. */
export function goToLibrary(name) {
    window.location.href = libraryAddress(name);
}

/** The library this page's URL names, or '' for none; one named is remembered as the one opened last. */
export function libraryOfThePage() {
    const name = libraryIn(window.location.pathname);
    if (name) rememberLibrary(name);
    return name;
}

/**
 * Where a page whose URL names no library goes: the library this browser opened last, while `listed` (the names
 * /api/databases gives) still holds it; otherwise '' and it is forgotten, and the page asks for one.
 */
export function rememberedAndListed(listed) {
    const remembered = rememberedLibrary();
    if (remembered && listed.includes(remembered)) return remembered;
    rememberLibrary(null);
    return '';
}

/** The libraries' names (/api/databases); a rejection when the server could not list them. */
export function listLibraries() {
    return api.fetch('/api/databases')
        .then((res) => api.answered(res, 'Could not list the libraries'))
        .then((data) => data.databases);
}

/** A library's Settings in Admin (web/workbench/admin-settings.js): where a library just made opens (Manage folders
 * once), and where a gathering's Select step sends the owner to connect an account. */
export function madeLibraryAddress(name) {
    return '/' + name + '/workbench/#admin/settings/library';
}

/**
 * New library: the dialog (new-library.js), then `going()` and the library made's Settings. Only a library made just
 * now opens Manage folders there, once, at its root (takeNewLibraryWelcome).
 */
export function newLibrary(going) {
    openNewLibrary({
        made: (reply) => {
            try {
                sessionStorage.setItem(WELCOME_KEY, JSON.stringify({ library: reply.db_name, folder: reply.folder || '' }));
            } catch (e) { /* no welcome, nothing lost */ }
            going();
            window.location.href = madeLibraryAddress(reply.db_name);
        },
    });
}
