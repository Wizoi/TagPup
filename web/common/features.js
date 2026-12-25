/**
 * Features built and kept, but not shown. Albums (docs/plans/albums.md) are hidden (the owner, 2026-12-15: until their
 * uses are thought through, beside the public links a collection already has): no rail entry, no phone tab, no Publish
 * as album on a collection or a folder, and `#albums` opens nothing. Their code, their routes and the albums already
 * made all stay; a link to an album already shared still opens. A browser shows them again where this browser's
 * `tagpup.albums` (localStorage) is `shown`, chosen in Admin's Settings, This browser (web/workbench/settings-here.js).
 */
const ALBUMS_KEY = 'tagpup.albums';

/** Are Albums shown in this browser? */
export function albumsShown() {
    try { return localStorage.getItem(ALBUMS_KEY) === 'shown'; } catch (e) { return false; }
}

/** Show Albums in this browser, or hide them, from the next page opened. A browser that keeps nothing keeps neither:
 * `albumsShown` says which it is. */
export function showAlbums(on) {
    try {
        if (on) localStorage.setItem(ALBUMS_KEY, 'shown');
        else localStorage.removeItem(ALBUMS_KEY);
    } catch (e) { /* albumsShown says it was not kept */ }
}
