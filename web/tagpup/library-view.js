// TagPup's page: opening a view of the library -- the whole library, a year, a month, a keyword and
// everything under it, a person, or a folder and its subfolders -- in the grid that shows a folder
// (docs/ARCHITECTURE.md, phase 9b-2). The photos and their cards are library-source.js's; this is the
// page around them: the address that names the view, the strip that says which one is open, and the folder
// machinery put to rest while it is. The strip is the one head of anything open: a view, or a folder from the disk
// (folderChanged); a folder is opened from the navigator's Folders tab (navigator.js openFromDisk), its address, or Back.
//
// The address is the view: `?view=<kind>&value=<value>[&recursive=1]` (library-source.js,
// viewSpecFromSearch), pushed when a view is opened, so Back and Forward move between views and
// folders, and a bookmark opens one. A `?view` wins over a `?path`. The navigator (navigator.js) opens views
// through here and follows them (phase 9c): `upper.navigatorFollows` as one opens or closes; so does the search box
// (search.js, phase 9e-2: `upper.searchFollows`). A search's place in the history says how many places back the view before
// it is (`searchBack`), so clearing the search returns to that view: the search box's Clear and an emptied filter (filter-bar.js)
// both leave through leaveSearch, once.
import { api } from './common/api.js';
import { usage } from './common/usage.js';
import { VIEW_PARAMS } from './common/library.js';
import { baseName, samePath } from './common/paths.js';
import { upper } from './hooks.js';
import { state } from './state.js';
import { rowStatesFromSpec } from './navigator-model.js';
import {
    btnApplyRename, btnFolderAutoApply, btnLibraryRefresh,
    folderStrip, folderViewMain, folderViewTop,
    gatherStripCount, libraryStrip, libraryStripSource, libraryStripStatus, libraryStripTotal,
    photoList, statusText
} from './elements.js';
import { setStatus } from './status.js';
import { heldSaid, paintVerbs, standing } from './verbs.js';
import { clearTally } from './tally.js';
import { hasUnsavedEdits, leavePhotoThen, leaveThen, openPhotoWrite } from './edits.js';
import {
    countSaid, openFolderView, scanFolder, updateCurrentFolderLabel, updateListStats, updatePhotoPosition
} from './folder.js';
import { fetchKnownTagsAndPeople } from './tags.js';
import { clearSelection } from './selected.js';
import { forgetSelectionFaces } from './selection-faces.js';
import { positionOf, pushEntry, replaceView } from './history-entries.js';
import { scanHolds } from './cache.js';
import {
    backArrived, backToView, bestEffortScroll, forgetViewLeft, leavePhotoPlace, onPhotoPlace, photoPlaceMoved, saveScroll,
    searchPlacesBack
} from './view-left.js';
import { lockBulkControls } from './bulk-run.js';
import { forgetBanner } from './library-banner.js';
import { clearSyncInfo, loadSyncInfo } from './sync-state.js';
import { createDateStrip } from './date-strip.js';
import {
    destroyLibrary, forgetCards, loadLibraryIds, memberLabel, newLibrary, sameView, viewCountSaid, viewHeading, viewLabel,
    viewSearch, viewSpecFromSearch
} from './library-source.js';

/** Is this the view that is open (the same source in the same order)? */
export function isOpen(spec) {
    const lib = state.library;
    return Boolean(lib) && !lib.invalid && sameView(lib, spec);
}

// ---- The folder, put to rest -----------------------------------------------------------------

/**
 * What belongs to the open folder is idle while a view of the library is open: nothing of the folder
 * is asked, polled or written. Opening the folder again (Back, or a folder to Organize) reads it as it was
 * opened the first time, from this browser's cache of the scan or the disk. The library's indexes are not the
 * folder's: they are followed on (suggestions.js indexesHeard), and an end refreshes the view (indexEnded).
 */
function quietTheFolder() {
    if (state.scanAbortController) state.scanAbortController.abort();   // a scan under way would land in the folder
    state.scanning = null;
    state.scannedFolder = null;
    state.folderPhotos = [];
    forgetSelectionFaces();
    upper.checkFolderMembership(null);   // nothing is held back, no folder is asked to be added: every photo is held
    btnFolderAutoApply.disabled = true;
    btnApplyRename.disabled = true;
    updateCurrentFolderLabel();
}

/**
 * The page as a library view has it: no list, no filter; which verbs it offers is verbs.js's table. The top of the grid is
 * one floating header (#713): the strip -- the view, its total, Refresh view -- and the view's actions beside it (style.css,
 * `.in-library-view`).
 */
function showChrome() {
    photoList.querySelectorAll('.photo-item-file').forEach(el => el.remove());
    folderStrip.classList.add('hidden');
    headShown(true);
}

/** The one head (#library-strip) shows while a view or a folder is open. */
function headShown(shown) {
    libraryStrip.classList.toggle('hidden', !shown);
    folderViewTop.classList.toggle('in-library-view', shown);
}

function hideChrome() {
    btnLibraryRefresh.disabled = false;
    headerMenusFollow();     // their menus, if one was open, are of no view now
    forgetBanner();
    clearSyncInfo();
    updateCurrentFolderLabel();
}

/** Sort by and Show say what the view open is read in and shows, and a menu drawn for another view closes. */
function headerMenusFollow() {
    upper.showSortOrder();
    upper.showMediaFilter();
    upper.showGathering();
}

/**
 * The head as a folder from the disk has it (no view open): the folder's name and count, the folder being read or why the disk
 * refused it (folder.js scanFolder), and, while the library does not hold it, so in a sentence with Add to the library
 * (membership.js). Nothing open: no head.
 */
function folderChanged() {
    const reading = state.scanning ? state.scanning.path : '';
    const refused = state.scanRefused;
    const folder = reading || state.scannedFolder || (refused ? refused.path : '');   // the one being read, not the one still open
    headShown(Boolean(folder));
    folderStrip.classList.toggle('hidden', !folder);
    document.title = folder ? `${baseName(folder) || folder} — TagPup` : 'TagPup - Browse';
    if (!folder) return;
    libraryStripSource.textContent = baseName(folder) || folder;
    libraryStripSource.title = folder;
    const total = state.scannedFolder && samePath(state.scannedFolder, folder) ? countSaid(state.folderPhotos) : '';
    libraryStripTotal.textContent = total;
    libraryStripTotal.classList.toggle('hidden', !total);
    let status = '';
    if (reading) status = 'Reading the folder from the disk...';
    else if (refused) status = refused.message;
    else status = heldSaid();
    libraryStripStatus.textContent = status;
    libraryStripStatus.title = status;
    libraryStripStatus.classList.toggle('library-strip-problem', Boolean(refused) && !reading);
    headerMenusFollow();
}

/**
 * The date strip on the grid's right edge (date-strip.js; docs/plans/timeline-scrubber.md): the view's months, a jump to one;
 * none for a folder read from the disk. It follows the view from libraryChanged.
 */
export function wireDateStrip() {
    state.dateStrip = createDateStrip({
        rail: document.getElementById('date-strip'), scroller: folderViewMain, grid: () => state.grid, lib: () => state.library,
        label: month => memberLabel({ kind: 'month', value: month }),
    });
    state.dateStrip.follow();
}

/** The strip, the counts and the window's title say what the view is and where it stands (or the folder's: folderChanged). */
export function libraryChanged() {
    paintVerbs();    // what the thing open offers, where the page stands now
    if (state.dateStrip) state.dateStrip.follow();   // the view's months on the grid's edge, or none
    const lib = state.library;
    if (!lib) {
        folderChanged();
        return;
    }
    const label = lib.invalid ? 'This address does not name a view' : viewLabel(lib);
    // Short in the head (a folder or a keyword by its leaf, library-source.js viewHeading); the whole is its tooltip.
    libraryStripSource.textContent = lib.invalid ? label : viewHeading(lib);
    libraryStripSource.title = lib.invalid ? '' : label;
    let total = '';
    if (lib.status === 'loading') total = 'Opening...';
    else if (lib.status === 'ready' || lib.status === 'empty') {
        total = viewCountSaid(lib);
        if (!lib.complete) total += `, the first ${lib.ids.length.toLocaleString()} shown`;
    }
    // A gathering's is said in its filter strip, beside what it shows (gathering-decide.js), not beside the heading.
    const inStrip = !lib.invalid && lib.kind === 'gathering';
    libraryStripTotal.textContent = inStrip ? '' : total;
    libraryStripTotal.classList.toggle('hidden', inStrip || !total);
    gatherStripCount.textContent = inStrip ? total : '';
    let status = lib.notice;
    if (lib.loading && lib.status !== 'loading') {
        status = 'Refreshing...';
    } else if (lib.status === 'error') {
        status = lib.message;
    } else if (lib.status === 'empty') {
        status = lib.message;
    }
    // And the disk's photos of a folder's view the library does not hold, beside the head's Add: one line.
    status = [status, heldSaid()].filter(Boolean).join(' ');
    libraryStripStatus.textContent = status || '';
    libraryStripStatus.classList.toggle('library-strip-problem', lib.status === 'error' || Boolean(lib.notice));
    libraryStripStatus.title = status || '';
    // Held while a bulk write runs (bulk-run.js lockBulkControls), as the folder's Refresh is.
    btnLibraryRefresh.disabled = lib.invalid || lib.loading || btnLibraryRefresh.dataset.bulkTitle !== undefined;
    headerMenusFollow();
    document.title = `${label} — TagPup`;
    updateListStats();
    updatePhotoPosition();
    upper.searchFollows();   // the search box shows the search that is open, and what the library said of it
    upper.filterFollows();   // and the filter's chips, the filter that is open
}

// ---- The address ---------------------------------------------------------------------------

/**
 * How many places back the view before a search is, for the search's own place: 1 from another view, a folder or nothing; one
 * more than the search it replaces in a new place (a sort of it); 0 when that is not known (a search opened by its address).
 * A filter made over a search that is not a filter drops it, so it is no refinement: the view before it is that search, 1 back.
 */
function searchBackOf(previous, spec) {
    if (!previous || previous.invalid || previous.kind !== 'search') return 1;
    if (rowStatesFromSpec(spec) && !rowStatesFromSpec(previous)) return 1;
    const here = Number(window.history.state && window.history.state.searchBack);
    return here > 0 ? here + 1 : 0;
}

function writeAddress(spec, mode, back = 0) {
    if (mode === 'none' || spec.error) return;
    const url = new URL(window.location.href);
    url.search = viewSearch(spec);
    if (mode === 'push') {
        saveScroll();
        pushEntry(back > 0 ? { searchBack: back } : {}, url);
    } else {
        replaceView(url);
    }
}

function clearAddress() {
    const url = new URL(window.location.href);
    for (const name of VIEW_PARAMS) url.searchParams.delete(name);
    replaceView(url);
}

// ---- Opening and closing ---------------------------------------------------------------------

/**
 * Open a view of the library. `spec` is { kind, value, recursive } (or { error }, an address that cannot
 * be one: the page says so, in a sentence, and shows an empty view). `history` is how the address is
 * written: 'push' (a new place to go Back to), 'replace', or 'none' (the address is already right: Back
 * and Forward). Asks first about edits in the open photo. Replaces the view that is open.
 */
export function openLibraryView(spec, { history = 'push', scrollTop = 0 } = {}) {
    // A view opened without an order is read in the one chosen in the navigator (#671), and one without a filter shows what the
    // view before showed (filter-menu.js).
    if (!spec.error && !spec.order) spec = { ...spec, order: state.nav.order };
    if (!spec.error && !spec.media) spec = { ...spec, media: state.nav.media };
    if (!spec.error && isOpen(spec)) return;
    leavePhotoThen(() => beginView(spec, history, scrollTop), { onStay: keepAddress });
}

/** The person stayed on the photo: the address goes back to the place the page is still at, and the search box with it. */
function keepAddress() {
    state.nav.filter.leaving = false;
    const lib = state.library;
    if (lib && !lib.invalid) writeAddress(lib, 'replace');
    upper.searchFollows({ force: true });
}

/**
 * The person stayed on the photo after Back or Forward had already moved the history (#770): the history goes back to the place
 * the page shows (`from`), whose own state -- a search's `searchBack` -- is then the place's again; the popstate of that return
 * names what is shown and asks nothing. When either position is not known, the place moved to is given the view's address and
 * the view's own state, less `searchBack`, which no longer says where the view before the search is (Clear then closes the view).
 */
function stayAfterMove(from, to) {
    state.nav.filter.leaving = false;   // the search was not left: a click may leave it again
    if (from !== null && to !== null && from !== to) {
        window.history.go(from - to);
        upper.searchFollows({ force: true });
        return;
    }
    const lib = state.library;
    if (lib && !lib.invalid) {
        const kept = { ...(lib.entryState || {}) };
        for (const name of ['searchBack', 'entryLoad', 'entryPos', 'scrollTop', 'photo']) delete kept[name];
        const here = window.history.state || {};
        if (positionOf(here) !== null) Object.assign(kept, { entryLoad: here.entryLoad, entryPos: here.entryPos });
        const url = new URL(window.location.href);
        url.search = viewSearch(lib);
        replaceView(url, kept);
    }
    upper.searchFollows({ force: true });
}

/** Does the address name what the page shows: the view open, or no view while none is? A return to it asks nothing. */
function addressNamesWhatIsShown() {
    const spec = viewSpecFromSearch(window.location.search);
    if (!spec) return !state.library;
    return !spec.error && isOpen(spec);
}

function beginView(spec, history, scrollTop) {
    const previous = state.library;
    // A search pushed from a photo's place is one place further from the view before it (#862); one that replaces the photo's place is
    // not (it takes the place's index), and the place is the search's now.
    const back = !spec.error && spec.kind === 'search' ? searchBackOf(previous, spec) + (history === 'push' && onPhotoPlace() ? 1 : 0) : 0;
    if (history === 'replace') leavePhotoPlace(back);   // opened in the place of a photo's: the place is the view's now
    if (previous) {
        destroyLibrary(previous);
        clearTally();      // a count of the view left, still waiting or out, is not asked or answered into the next
    } else quietTheFolder();
    const lib = newLibrary(spec.error ? { kind: 'all' } : spec);
    if (spec.error) {
        lib.invalid = true;
        lib.status = 'error';
        lib.message = spec.error;
    } else if (spec.naming) {   // a gathering's Name step: nothing to read until it is made (gathering-name.js)
        lib.naming = true;
        lib.status = 'naming';
        lib.message = 'Name the folder above, then select its photos.';
    }
    state.library = lib;
    state.shownSource = null;
    clearSelection();
    state.lastSelectedPath = null;
    state.folderPhotos = [];
    upper.suggestFollows();    // Suggest's run of the folder left forgotten here; a folder's view follows its own (suggestions.js)
    forgetBanner();            // what the disk held of the view before is not this view's
    // The address is written while the view left is still known: the photo's place keeps where that view was scrolled to (#863).
    writeAddress(spec, history, back);
    forgetViewLeft();          // what was left of the view before is not this view's
    lib.entryState = { ...(window.history.state || {}) };   // the state of its place in the history (#770)
    showChrome();
    upper.navigatorFollows();  // the sidebar shows the source, in the tab it belongs to
    openFolderView();          // the grid, empty: 'Opening the view...' until the order is here
    libraryChanged();
    if (lib.invalid || lib.naming) {
        clearSyncInfo();
        return;
    }
    loadSyncInfo();            // when the library was last in step with its folders
    lockBulkControls();        // a bulk edit that is being written keeps the view's edit controls off
    loadLibraryIds(lib).then(replaced => {
        if (lib !== state.library) return;
        if (!replaced) {
            upper.renderThumbnails();   // the grid says why there is nothing in it
            libraryChanged();
            return;
        }
        upper.renderThumbnails();
        if (scrollTop > 0) {
            folderViewMain.scrollTop = scrollTop;
            state.grid.render();
        }
        libraryChanged();
        upper.libraryViewPainted(lib);   // land where a move said, and ask what the disk holds beyond the library
    });
}

/**
 * Close the library view. With `folder`, that folder is opened in its place; with none the page is left
 * as a page with no folder open. The address loses the view's parameters.
 */
export function closeLibraryView({ folder = '' } = {}) {
    const lib = state.library;
    if (!lib) return;
    forgetViewLeft();
    usage.closed();
    destroyLibrary(lib);
    state.library = null;
    state.shownSource = null;
    state.shownPhotos = [];
    state.shownIndex = new Map();
    clearSelection();
    state.lastSelectedPath = null;
    state.folderPhotos = [];
    state.activePhotoPath = null;
    upper.suggestFollows();     // the view's run is forgotten here (it goes on), its progress and Cancel with it
    clearAddress();
    hideChrome();
    lockBulkControls();
    upper.navigatorFollows();   // no source is open: the sidebar goes back to the pane a folder view has
    upper.searchFollows();      // and the search box, if it showed a search, is empty
    upper.filterFollows();      // and the filter's chips are gone
    if (folder) {
        scanFolder(false, { asked: true, path: folder });   // every caller asked before the view went (edits.js leaveThen)
        return;
    }
    openFolderView();
    updateListStats();
}

/** A folder is being opened from the folder box: the view that was open goes. */
export function leaveLibraryView() {
    closeLibraryView();
}

/**
 * Close the view onto `folder`, opened from the disk, as a new place in the history whose address names it (Back returns to the
 * view; a reload or a bookmark opens the folder): a folder of the Folders tab the library holds nothing in (navigator.js
 * openFromDisk). Asks first about edits in the open photo. A folder the disk then refuses says why in the head (folder.js).
 */
export function closeViewOntoFolder(folder) {
    leaveThen(() => {
        if (!state.library) return;
        const url = new URL(window.location.href);
        for (const name of VIEW_PARAMS) url.searchParams.delete(name);
        url.searchParams.set('path', folder);
        saveScroll();
        pushEntry({}, url);
        closeLibraryView({ folder });
    }, () => {}, folder);
}

/**
 * Close the view onto nothing, as a new place in the history (Back returns to the view): a search cleared that no view came
 * before in this page (it was opened by its address). Asks first about edits in the open photo.
 */
export function closeViewAsNewPlace() {
    const settled = () => { state.nav.filter.leaving = false; };
    leavePhotoThen(() => {
        if (!state.library) {
            settled();
            return;
        }
        const url = new URL(window.location.href);
        for (const name of VIEW_PARAMS) url.searchParams.delete(name);
        saveScroll();
        pushEntry({}, url);
        closeLibraryView();
    }, { onStay: settled });
}

/**
 * Leave the search open for the view before it (`searchBack` places back), or, for one opened by its address, close it as a
 * new place: the search box's Clear (search.js) and a filter emptied or turned off (filter-bar.js). Once: `leaving` holds until
 * the next view is followed (navigator.js navigatorFollows) or the person stays on the photo, so a second click before Back
 * has arrived does not go back twice.
 */
export function leaveSearch() {
    const filter = state.nav.filter;
    if (filter.leaving) return;
    filter.leaving = true;
    const back = searchPlacesBack();
    if (back > 0) window.history.go(-back);
    else closeViewAsNewPlace();
}

/** Ask the library for this view's order again, keeping the place near the same photo. A gathering's Name step holds no
 * order until the gathering is made (beginView reads none): an index ended, Refresh or a Delete asks nothing of it. */
export function refreshLibraryView() {
    const lib = state.library;
    if (!lib || lib.invalid || lib.naming || lib.loading) return Promise.resolve(false);
    const extent = state.grid ? state.grid.extent() : null;
    const anchor = extent ? lib.ids[extent.viewFrom] : undefined;
    forgetCards(lib);
    loadSyncInfo();
    return loadLibraryIds(lib, true).then(replaced => {
        if (!replaced || lib !== state.library) {
            // The order could not be read: the cards are asked for again as they are drawn, the order is as it was.
            if (lib === state.library) upper.renderThumbnails();
            return false;
        }
        upper.renderThumbnails();
        if (anchor !== undefined) {
            const at = lib.ids.indexOf(anchor);
            if (at >= 0) state.grid.scrollToIndex(at, 'start');
        }
        libraryChanged();
        upper.updateSelectedThumbnailsCount();          // a selection of the whole source is the new total less what was left out
        upper.navigatorCountsChanged({ now: true });   // the counts are read at each call: ask again
        upper.libraryViewPainted(lib, { refreshed: true });   // what the disk holds is asked again, whatever the view's size
        return true;
    });
}

/**
 * The indexes of `folders` have ended together (one answer of what runs: a sync's batch ends all at once), whoever queued it (suggestions.js indexesHeard, #3407): what it wrote is read
 * again -- the navigator's counts (marked stale: a new folder shows in the Folders tab), the names offered while typing,
 * the open view, or the open folder when its scan holds the folder's photos (scanHolds). A scan out for such a folder reads
 * again as it lands (folder.js); what was typed in the open photo stays. Resolves once what was read again is on screen,
 * so the index's closing sentence is said after the scan's "Ready" (unresolved when that scan fails: it says so itself).
 * `folders` null: which were indexed is not known (more ended than the queue names, #4247): whatever is open is read again.
 */
export function indexEnded(folders) {
    upper.navigatorCountsChanged();
    fetchKnownTagsAndPeople();
    if (state.library) return refreshLibraryView();
    const out = state.scanning;
    const open = out ? out.path : state.scannedFolder;
    if (!open || (folders && !folders.some(folder => scanHolds(open, folder)))) return Promise.resolve(false);
    return new Promise(resolve => {
        const before = state.afterScan;
        state.afterScan = () => {
            if (before) before();
            resolve(true);
        };
        if (out) {
            out.stale = true;
            return;
        }
        scanFolder(true, { keepTyped: true, path: open });
    });
}

/**
 * A Delete of the selection has ended (bulk-run.js, #674): the view's order is read again, so the deleted photos leave it, its
 * total and the selection; and the photo open in the details panel, if it was one of them, is closed onto the grid -- its file
 * is gone. Resolves whether the order was read again.
 */
export function photosDeleted() {
    const lib = state.library;
    if (!lib) return Promise.resolve(false);
    return refreshLibraryView().then(refreshed => {
        if (lib !== state.library) return false;
        if (state.activePhotoPath && lib.activeId !== null && !lib.ids.includes(lib.activeId)) {
            lib.activeId = null;
            state.folderPhotos = [];
            backToView();   // the grid, as it was left, less the photos that are gone (view-left.js)
        }
        return refreshed;
    });
}

/**
 * What a folder's Refresh found (POST /api/sync {folder, apply: true}: tagpup/web/sync_routes.py, recurring.refresh_folder),
 * as [kind, sentence] for the status line: `res` the Response (null when none came), `reply` its JSON (null when it held
 * none), `failure` what went wrong reaching it, `looking` whether the folder is one looked at without being added (its
 * refusal is calm: there is nothing to sync, and the list was read). The one wording of the answer: no other page says it.
 */
export function folderRefreshSaid(res, reply, failure, looking = false) {
    const answer = reply && typeof reply === 'object' && !Array.isArray(reply) ? reply : {};
    if (looking && res && res.status === 400) {
        return ['ready', 'This folder is not part of the library, so there is nothing to sync; its list was read from the disk.'];
    }
    // A refusal (the folder's, or the 409 while names are written from tags) says its own sentence, as every guarded write does.
    if (res && (res.status === 400 || res.status === 409) && answer.error) return ['error', answer.error];
    if (!res || res.status >= 500 || !answer.folder) {
        const why = answer.error || (failure && failure.message) || (res ? `the server answered ${res.status}` : 'no answer');
        return ['error', 'Could not check this folder against the library (' + why + '); its list was read again from the disk.'];
    }
    if (answer.folder === 'running') return ['ready', 'Another check of this library is under way; press Refresh again when it ends.'];
    if (answer.error) return ['error', answer.error];
    const counts = answer.counts || {};
    if (counts.folders_not_looked_at) {
        return ['error', 'This folder could not be looked at (a share that did not answer, or a folder that would not list); nothing was changed.'];
    }
    // `new` is the files of the folders queued for indexing; those of a folder that waits for review are counted apart.
    const found = ['new', 'changed', 'moved'].filter(name => counts[name]).map(name => {
        const said = `${counts[name]} ${name}`;
        return name === 'new' && !answer.queued ? said + ' (not queued for indexing)' : said;
    }).join(', ');
    const gone = counts.missing || 0;
    const review = counts.review_photos || 0;
    if (!found && !gone && !review) {
        return answer.in_step
            ? ['ready', 'This folder is in step.']
            : ['ready', 'Checked this folder; it is not fully in step yet (the Activity page says why).'];
    }
    let checked = found ? `Checked this folder: ${found}.` : 'Checked this folder.';
    if (review) checked += ` ${review} new ${review === 1 ? 'file is' : 'files are'} in folders that wait for your review.`;
    if (!gone) return ['ready', checked];
    const one = gone === 1;
    let whole;
    if (answer.whole === 'started') {
        whole = 'a full check was started and removes ' + (one ? 'it if it is' : 'them if they are') + ' gone from the whole library.';
    } else if (answer.whole === 'running') {
        whole = 'another check of this library is under way; press Refresh again when it ends.';
    } else {
        const why = String(answer.whole_why || answer.whole || 'not asked').replace(/\.$/, '');
        whole = 'no full check was started: ' + why.charAt(0).toLowerCase() + why.slice(1) + '.';
    }
    return ['ready', `${checked} ${gone} ${one ? 'file is' : 'files are'} gone; ${whole}`];
}

/**
 * The open folder synced, then its list read again: the sync re-reads changed files into the rows, so it goes first; then
 * one scan. One at a time: a press while one is out sends nothing. An answer for a folder no longer open, or once a view
 * of the library is, is dropped (another library is another page load).
 */
function syncFolderThenScan(folder) {
    if (state.folderRefresh) return;
    state.folderRefresh = folder;
    btnLibraryRefresh.disabled = true;
    setStatus('busy', 'Checking this folder...', { transient: false });
    api.fetch('/api/sync', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ folder, apply: true }),
    }).then(
        res => res.json().then(reply => folderRefreshSaid(res, reply, null, standing() === 'looked'),
                               err => folderRefreshSaid(res, null, err)),
        err => folderRefreshSaid(null, null, err),
    ).then(([kind, sentence]) => {
        state.folderRefresh = null;
        btnLibraryRefresh.disabled = false;
        lockBulkControls();     // unless a delete began while the sync was out: it holds the Refresh (bulk-run.js)
        if (state.library || !samePath(state.scannedFolder, folder)) {
            // A view opened meanwhile leaves the line it was given; it does not keep saying it is checking.
            if (state.library && statusText.textContent === 'Checking this folder...') setStatus('ready', 'Ready');
            return;
        }
        // Said once the list is on screen (the scan says Ready as it lands), and only of this folder.
        state.afterScan = () => {
            if (!state.library && samePath(state.scannedFolder, folder)) setStatus(kind, sentence);
        };
        // The gate asked before the sync; what is typed while it ran stays, as it does while a scan runs.
        scanFolder(true, { keepTyped: true, path: folder });
    });
}

/**
 * The head's Refresh: the view's order; or the open folder synced and its list read again, once the photo's unsaved edits are
 * answered (as scanFolder asks); or a folder the disk refused, asked again.
 */
export function refreshFolderOrView() {
    if (state.library) {
        refreshLibraryView();
        return;
    }
    const folder = state.scannedFolder;
    if (!folder) {
        if (state.scanRefused) scanFolder(true, { path: state.scanRefused.path });
        return;
    }
    if (state.folderRefresh) return;
    leavePhotoThen(() => syncFolderThenScan(folder));
}

// ---- The whole library, the address, Back and Forward ----------------------------------------------------

export function browseWholeLibrary() {
    openLibraryView({ kind: 'all', value: null, recursive: false });
}

/** What the address says, shown: a view, a folder, or neither. */
function showAddress(scrollTop) {
    const spec = viewSpecFromSearch(window.location.search);
    if (spec) {
        openLibraryView(spec, { history: 'none', scrollTop });
        return;
    }
    if (!state.library) return;
    const folder = new URLSearchParams(window.location.search).get('path') || '';
    closeLibraryView({ folder });
}

/**
 * Open the view the page's address names, if it names one: called as the page starts. Returns true if it
 * did, so that a remembered `?path` is left alone: a `?view` wins. A page loaded or reloaded shows both photos and videos
 * (the owner, 2026-11-08): the address loses its `media` first; Back and Forward within the page still show each view's own.
 */
export function openViewFromAddress() {
    const url = new URL(window.location.href);
    if (url.searchParams.has('media')) {
        url.searchParams.delete('media');
        window.history.replaceState(window.history.state, '', url);
    }
    const spec = viewSpecFromSearch(window.location.search);
    if (!spec) return false;
    openLibraryView(spec, { history: 'none' });
    return true;
}

export function wireLibraryView() {
    btnLibraryRefresh.addEventListener('click', refreshFolderOrView);
    // This place in the history is the first this load knows: position 0 (#770).
    window.history.replaceState({ ...(window.history.state || {}), entryLoad: state.entries.load, entryPos: 0 }, '');
    state.entries.at = 0;
    window.addEventListener('popstate', (event) => {
        backArrived();
        // Back or Forward between a folder and a view, or between two views.
        const from = state.entries.at;
        const to = positionOf(event.state);
        state.entries.at = to;
        if (addressNamesWhatIsShown()) {
            // A cancelled move put back (stayAfterMove): nothing to show, nothing to ask. Back from a photo's place to the view's, or
            // Forward onto it: the grid as it was left, or the photo again (view-left.js).
            if (!photoPlaceMoved(event, { namesWhatIsShown: true, stay: () => stayAfterMove(from, to) })) bestEffortScroll(event.state);
            return;
        }
        const scrollTop = (event.state && event.state.scrollTop) || 0;
        // Back or Forward onto a folder from a view: asked before the view goes, so staying leaves it standing.
        const folder = !viewSpecFromSearch(window.location.search) && new URLSearchParams(window.location.search).get('path');
        if (state.library && folder) {
            leaveThen(() => showAddress(scrollTop), () => stayAfterMove(from, to), folder);
            return;
        }
        if (hasUnsavedEdits() || openPhotoWrite()) {
            leavePhotoThen(() => showAddress(scrollTop), { onStay: () => stayAfterMove(from, to) });
            return;
        }
        showAddress(scrollTop);
    });
}
