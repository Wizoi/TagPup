/**
 * The phone's page (docs/plans/phone-viewer.md): this only wires its parts, and starts it at the very end, as the
 * desktop page's main.js does. Each feature is a mobile-*.js module; what changes is `state` (mobile-state.js).
 *
 * It has no rail and no link to the Faces page (docs/plans/phone-viewer.md).
 */
import { wireRootsBanner } from './common/roots-banner.js';
import { wireMe } from './common/me.js';
import { wireImageZoom } from './common/image-zoom.js';
import { libraryOfThePage } from './common/library.js';
import { state } from './mobile-state.js';
import { startScreens, whenShown, wireScreens } from './mobile-screens.js';
import { drawTabs, wireTabs } from './mobile-tabs.js';
import { drawPill, showLibraries, wireLibraries } from './mobile-library.js';
import { linkedView, showBrowse, wireBrowse } from './mobile-browse.js';
import { forgetGrid, showGrid, wireGrid } from './mobile-grid.js';
import { filterFollows, wireFilter } from './mobile-filter.js';
import { leavePhoto, showPhoto, wirePhoto } from './mobile-photo.js';
import { leaveEdit, wireEdit } from './mobile-edit.js';
import { leaveToday, showToday, wireToday } from './mobile-today.js';
import { wireAccountTab } from './mobile-account.js';
import { leaveCollections, showCollections, showHeart, wireCollections } from './mobile-collections.js';
import { leaveRecent, showRecent, wireRecent } from './mobile-recent.js';
import { leaveAlbums, showAlbums, wireAlbums } from './mobile-albums.js';

// The browser's own bar wears the page's bar colour in the set this browser chose (theme-early.js): a meta tag cannot
// follow a cookie by itself, and the manifest's colours cannot at all (an installed app's splash stays the dark set's).
function wearTheBar() {
    const bar = getComputedStyle(document.documentElement).getPropertyValue('--bg-secondary').trim();
    if (bar) document.querySelector('meta[name="theme-color"]').setAttribute('content', bar);
}

document.addEventListener('DOMContentLoaded', () => {
    wearTheBar();
    wireRootsBanner();
    wireMe();   // what the person may do here: the rest is not shown
    wireAccountTab();
    wireScreens();
    wireTabs();
    for (const name of ['albums', 'today', 'recent', 'library', 'browse', 'grid', 'photo', 'collections']) whenShown(name, drawTabs);
    wireLibraries();
    for (const name of ['albums', 'today', 'recent', 'library', 'browse', 'grid', 'photo', 'collections']) whenShown(name, drawPill);
    wireAlbums();
    whenShown('albums', showAlbums);
    for (const name of ['today', 'recent', 'library', 'browse', 'grid', 'photo', 'collections']) whenShown(name, leaveAlbums);
    wireToday();
    whenShown('today', showToday);
    for (const name of ['albums', 'recent', 'library', 'browse', 'grid', 'photo', 'collections']) whenShown(name, leaveToday);
    whenShown('library', showLibraries);
    wireBrowse();
    whenShown('browse', forgetGrid);
    whenShown('browse', showBrowse);
    wireGrid();
    wireFilter();
    whenShown('grid', filterFollows);
    whenShown('grid', showGrid);
    wireImageZoom();
    wirePhoto();
    whenShown('photo', showPhoto);
    for (const name of ['albums', 'today', 'recent', 'library', 'browse', 'grid', 'collections']) whenShown(name, leavePhoto);
    wireEdit();
    wireCollections();
    whenShown('collections', showCollections);
    whenShown('photo', showHeart);
    for (const name of ['albums', 'today', 'recent', 'library', 'browse', 'grid', 'photo']) whenShown(name, leaveCollections);
    wireRecent();
    whenShown('recent', showRecent);
    for (const name of ['albums', 'today', 'library', 'browse', 'grid', 'photo', 'collections']) whenShown(name, leaveRecent);
    for (const name of ['albums', 'today', 'recent', 'library', 'browse', 'grid', 'photo', 'collections']) whenShown(name, leaveEdit);    // a swipe shows 'photo' anew

    // Last: the view and the library the URL names (the library remembered as the one opened last), then the first screen.
    state.linked = linkedView();
    state.library = libraryOfThePage();
    startScreens();
});
