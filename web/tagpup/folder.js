// TagPup's page: a folder from the disk -- opening (openFolder: the Folders tab, a `?path=` address, Back and Forward), scanning
// and closing it, and the list of its photos in the folder's strip -- and the sidebar's width. Its head is the one every view has
// (library-view.js libraryChanged); opening never adds (membership.js).
import { api } from './common/api.js';
import { usage } from './common/usage.js';
import { askYes } from './common/dialog.js';
import { baseName, pathKey, samePath } from './common/paths.js';
import { pressable } from './common/press.js';
import { upper } from './hooks.js';
import { state } from './state.js';
import {
    btnFolderAutoApply,
    emptyState, facesSection, folderViewContent, listStats, panelContent, photoList, photoPosition,
    photoSearch, sidebar, sidebarResizer, statusDot, statusText
} from './elements.js';
import { setStatus } from './status.js';
import { clearSelection, keepOnly } from './selected.js';
import { forgetSelectionFaces } from './selection-faces.js';
import { CACHE_TTL_MS, CACHE_VERSION, folderCacheKey, saveToLocalStorageCache, scanHolds } from './cache.js';
import { updatePeopleDatalist, updateTagsDatalist } from './tags.js';
import { discardDetailEdits, hasUnsavedEdits, leavePhotoThen, leaveThen } from './edits.js';
import { clearPhotoFaces } from './face-boxes.js';
import { kindsSaid, libraryPosition, viewCountSaid } from './library-source.js';
import { replaceAddress } from './history-entries.js';
import { isVideo } from './media.js';

/**
 * What choosing another library asks (web/common/chrome.js's beforeLeaving). Another library is another page, and the
 * folder open does not go with it: the same folder in another library is another index, other people, other
 * suggestions, and carried silently it was a quiet way to tag a folder into the wrong library. So with a folder open it
 * asks once, in TagPup's own dialog, and the folder is closed before the page goes; unsaved edits and changes waiting are
 * asked about after (edits.js leaveThen). The folder is closed in place, with no unload for the browser to catch. While it
 * is asked, the way out is held by chrome.js's leave: another choice of the pill or the rail takes this one's place, and
 * asks nothing more.
 */
export function leaveForLibrary(go, stay, why) {
    if (!state.scannedFolder) return leaveThen(go, stay, null, why);
    const leaf = baseName(state.scannedFolder) || 'the open folder';
    // The rail's move to another page of this library (`why.page`) names that page; the pill's, another library.
    const toPage = Boolean(why && why.page);
    const title = toPage ? `Leave this folder for ${why.page}?` : 'Switch to another library?';
    const text = toPage ? `${leaf} will be closed.`
        : `${leaf} will be closed. Its photos belong to this library's index, and another one has its own people, tags and suggestions.`;
    askYes(text, { title, yes: toPage ? 'Leave' : 'Switch' }).then((yes) => {
        if (!yes) return stay();
        leaveThen(() => { closeFolder(); go(); }, stay, null, why);
    });
    return false;
}

/**
 * The selection belongs to the folder it was made in: another folder starts with none, and the
 * same folder scanned again keeps what is still in it. Called with the folder that was open
 * before, as the new one is put in place.
 */
function carrySelection(previous, path, photos) {
    if (previous && samePath(previous, path)) keepOnly(photos.map(photo => photo.path));
    else {
        clearSelection();
        state.lastSelectedPath = null;
    }
    upper.updateSelectedThumbnailsCount();
}

function closeFolder() {
    clearSelection();
    state.lastSelectedPath = null;
    state.scannedFolder = null;
    state.folderPhotos = [];
    upper.forgetFolderSuggestions();
    forgetSelectionFaces();
    upper.checkFolderMembership(null);
    const url = new URL(window.location);
    url.searchParams.delete('path');
    replaceAddress(url);
    updateCurrentFolderLabel();
    // Close the photo too, and the list: both still showed the folder just
    // closed, editable and clickable. Edits were settled before this ran.
    openFolderView();
    renderFileList();
    updateListStats();
}

export function wireSidebarResizer() {
    // Sidebar resize logic
    let isResizing = false;
    sidebarResizer.addEventListener('mousedown', (e) => {
        isResizing = true;
        sidebarResizer.classList.add('resizing');
        document.body.style.cursor = 'col-resize';
        document.body.style.userSelect = 'none';
        e.preventDefault();
    });

    document.addEventListener('mousemove', (e) => {
        if (!isResizing) return;
        const sidebarRect = sidebar.getBoundingClientRect();
        let newWidth = e.clientX - sidebarRect.left;
        if (newWidth < 240) newWidth = 240;
        if (newWidth > 600) newWidth = 600;
        sidebar.style.width = `${newWidth}px`;
    });

    document.addEventListener('mouseup', () => {
        if (isResizing) {
            isResizing = false;
            sidebarResizer.classList.remove('resizing');
            document.body.style.cursor = '';
            document.body.style.userSelect = '';
        }
    });
}

/**
 * Open `path` from the disk: a folder of the Folders tab the library holds nothing in (navigator.js openFromDisk), a `?path=`
 * address, Back or Forward onto one. Nothing is added by opening it: the head says what the library holds of it, with Add to
 * the library (membership.js). The folder open, by any spelling, is not read again for nothing.
 */
export function openFolder(path) {
    if (!path) return;
    if (!state.library && state.scannedFolder && samePath(path, state.scannedFolder)) return;
    scanFolder(false, { path });
}

/** Which folder is open: its head (library-view.js libraryChanged, which names it in the window's title too). */
export function updateCurrentFolderLabel() {
    // What it offers (Show in library, Smart Rename, Time shift) is verbs.js's table, painted with the head.
    upper.libraryChanged();
}

/**
 * Is a scan of `path` out of date because an index holding its photos is under way or waits, as this page has heard
 * (state.indexFollow, suggestions.js indexesHeard)? One that ended is forgotten by its end (cache.js
 * forgetScansHolding), so a kept scan of it is not here to ask about. Shown, it was the list from before the index: no
 * faces, no new photos (#3408).
 */
function keptScanOutOfDate(path) {
    return [...state.indexFollow.known.values()].some(folder => scanHolds(path, folder));
}

/** Scan `path` (the folder open, unless another is named) from the disk, and show it. */
export function scanFolder(forceRefresh = false, { keepTyped = false, asked = false, path = state.scannedFolder } = {}) {
    if (!path) return;
    // Opening a folder, or refreshing this one, repopulates the panel from what was scanned -- so it asks first, like
    // any other way off the photo, (edits.js leaveThen). `keepTyped`: the open photo's file
    // changed and the folder is read again to show it (edits.js photoChangedOnDisk); what was typed stays in its fields,
    // so there is nothing to ask about. `asked`: the caller asked already.
    if (!keepTyped && !asked) {
        leaveThen(() => scanFolder(forceRefresh, { asked: true, path }), () => {}, path);
        return;
    }
    // A folder opened leaves the library view that was open (library-view.js).
    if (state.library) upper.leaveLibraryView();

    // Reset folder-specific suggestions state to prevent leaks
    upper.forgetFolderSuggestions();
    forgetSelectionFaces();

    // Cache lookup if not forcing refresh
    if (!forceRefresh) {
        const rawCache = localStorage.getItem(folderCacheKey(path));
        if (rawCache) {
            try {
                const cacheEntry = JSON.parse(rawCache);
                const age = Date.now() - cacheEntry.timestamp;
                if (age < CACHE_TTL_MS && cacheEntry.version === CACHE_VERSION
                    && !keptScanOutOfDate(path)) {
                    const previous = state.scannedFolder;
                    state.scannedFolder = path;
                    updateCurrentFolderLabel();
                    state.folderPhotos = cacheEntry.photos;
                    carrySelection(previous, path, state.folderPhotos);
                    state.folderSuggestions = cacheEntry.suggestions || {};
                    state.suggestionsInMemory = cacheEntry.inMemory && Object.keys(state.folderSuggestions).length > 0
                        ? path : null;
                    state.scanRefused = null;
                    updateListStats('(cached)');
                    upper.updateSuggestButtonState();
                    upper.updateFolderAutoApplyState();   // its one painter: nothing selected is nothing to apply
                    
                    renderFileList();
                    updateTagsDatalist();
                    updatePeopleDatalist();
                    upper.populateCameraModelsDropdown();
                    
                    // Update URL
                    const url = new URL(window.location);
                    url.searchParams.set('path', path);
                    replaceAddress(url);
                    
                    upper.checkSuggestionsStatus(path);
                    upper.checkFolderMembership(path);

                    // If active photo path is set, reload its data
                    if (state.activePhotoPath) {
                        const matched = state.folderPhotos.find(p => p.path === state.activePhotoPath);
                        if (matched) {
                            upper.selectPhoto(state.activePhotoPath);
                        } else {
                            showFolderView();
                        }
                    } else {
                        showFolderView();
                    }
                    
                    statusDot.className = 'status-indicator-dot';
                    statusText.textContent = 'Ready';
                    return;
                }
            } catch (e) {
                console.error("Error reading folder cache:", e);
            }
        }
    }

    if (state.scanAbortController) {
        state.scanAbortController.abort();
    }
    state.scanAbortController = new AbortController();
    const scanning = state.scanning = { path, stale: false };
    state.scanRefused = null;
    upper.libraryChanged();   // the head names the folder being read

    statusDot.className = 'status-indicator-dot busy';
    statusText.textContent = 'Scanning...';
    listStats.textContent = 'Scanning...';
    photoList.querySelectorAll('.photo-item-file').forEach(el => el.remove());

    api.fetch(`/api/folder/scan?path=${encodeURIComponent(path)}&force=${forceRefresh}`, { signal: state.scanAbortController.signal })
        .then(res => {
            if (!res.ok) return res.json().then(e => { throw new Error(e.error || 'Scan failed') });
            return res.json();
        })
        .then(data => {
            if (state.scanning === scanning) state.scanning = null;
            // An index holding its photos ended while it was out (library-view.js indexEnded): what it read may be from
            // before; read again, once for each such end.
            if (scanning.stale) {
                scanFolder(true, { asked: true, path });
                return;
            }
            // The scan asked about unsaved edits before it began; anything typed
            // while it ran has not been asked about. The photo being edited is
            // still here after a refresh, and showPhoto keeps what is being typed.
            // If it is not -- another folder -- ask now, before it is replaced.
            const stillHere = state.activePhotoPath && data.some(p => samePath(p.path, state.activePhotoPath));
            if (!stillHere && hasUnsavedEdits()) {
                leavePhotoThen(() => showScannedFolder(path, data), {
                    onStay: () => {
                        // Keep editing: the folder still open goes back on screen, and what was to be said of the scan is not.
                        state.afterScan = null;
                        upper.libraryChanged();
                        renderFileList();
                        updateListStats();
                        statusDot.className = 'status-indicator-dot';
                        statusText.textContent = 'Ready';
                    },
                });
                return;
            }
            showScannedFolder(path, data);
        })
        .catch(err => {
            if (err.name === 'AbortError') return;
            if (state.scanning === scanning) state.scanning = null;
            console.error(err);
            state.afterScan = null;
            // Said in the head, never as an empty folder (a share that does not answer says the server's sentence); the folder
            // open, if one is, stays on screen, and Refresh asks again.
            state.scanRefused = { path, message: `Could not open ${baseName(path) || path}: ${err.message}` };
            listStats.textContent = 'Scan failed';
            statusDot.className = 'status-indicator-dot';
            statusText.textContent = 'Error';
            upper.libraryChanged();
        });
}

/**
 * A Delete of the folder's selection has ended (bulk-run.js): the folder is read again, the one truth of a folder -- the deleted
 * leave its list, its kept scan and the selection (showScannedFolder, carrySelection keeps what is still listed) -- and the photo
 * open in the panel, when its file went, closes onto the next the list still holds, as the panel's Delete does. `folder` is the
 * folder the delete was asked in: once another folder or a view is open nothing is touched (#532). Resolves once the folder is
 * on screen again, so a clip stopped for the delete plays again only if the scan still lists it; a scan that fails says so
 * (scanFolder) and the promise stays unresolved: the clip stays stopped. `said` ({kind, sentence}, bulk-run.js) is how the delete
 * ended: the scan says Ready as it lands, so it is said again then, of this folder only (as the sidebar's Refresh does).
 */
export function folderPhotosDeleted(folder, said) {
    if (state.library || !state.scannedFolder || !samePath(state.scannedFolder, folder)) return Promise.resolve(false);
    const listed = state.folderPhotos.map(photo => photo.path);
    const open = state.activePhotoPath;
    return new Promise(resolve => {
        state.afterScan = () => {
            const here = !state.library && samePath(state.scannedFolder, folder);
            if (here && open && !state.activePhotoPath) openNextStillListed(listed, open);
            if (here && said) setStatus(said.kind, said.sentence, { transient: false });
            resolve(here);
        };
        scanFolder(true, { asked: true, path: folder });
    });
}

/** Open the photo the folder still lists that comes after `gone` in `listed` (the list before the scan), else the one before it. */
function openNextStillListed(listed, gone) {
    const now = new Map(state.folderPhotos.map(photo => [pathKey(photo.path), photo]));
    const still = path => now.get(pathKey(path));
    const at = listed.findIndex(path => samePath(path, gone));
    const next = nextOf(listed.map(still).filter(Boolean), listed.slice(0, at).filter(still).length);
    if (next) upper.selectPhoto(next.path);
}

/**
 * The photo to open when the open one has left the list: `at` is where it was in `list`, which no longer holds it. The next one,
 * else the one before it; undefined when the list is empty. The one rule of the panel's Delete (a view's order or a folder's list,
 * photo.js deleteActivePhoto) and the selection's (openNextStillListed): here, with the list the panel walks (updatePhotoPosition).
 */
export function nextOf(list, at) {
    return at < list.length ? list[at] : list[at - 1];
}

export function showScannedFolder(path, data) {
    const previous = state.scannedFolder;
    state.scannedFolder = path;
    updateCurrentFolderLabel();
    state.folderPhotos = data;
    state.scanRefused = null;
    carrySelection(previous, path, data);
    updateListStats();

    // Update URL search path parameter
    const url = new URL(window.location);
    url.searchParams.set('path', path);
    replaceAddress(url);

    // Save to cache
    saveToLocalStorageCache();

    // Enable suggest tags button
    upper.updateSuggestButtonState();
    btnFolderAutoApply.disabled = true;

    renderFileList();
    updateTagsDatalist();
    updatePeopleDatalist();
    upper.populateCameraModelsDropdown();

    // Start tracking background progress check
    upper.checkSuggestionsStatus(path);
    // Does the library hold it? If not, ask before anything is added (membership.js).
    upper.checkFolderMembership(path);

    // If active photo path is set, reload its data
    if (state.activePhotoPath) {
        const matched = state.folderPhotos.find(p => p.path === state.activePhotoPath);
        if (matched) {
            upper.selectPhoto(state.activePhotoPath);
        } else {
            showFolderView();
        }
    } else {
        showFolderView();
    }

    statusDot.className = 'status-indicator-dot';
    statusText.textContent = 'Ready';
    if (state.afterScan) {
        const after = state.afterScan;
        state.afterScan = null;
        after();
    }
}

/**
 * Read `folder` again and say `sentence` when the scan lands: the scan sets the line back to Ready as it ends, so the sentence
 * is said again then, of this folder only (as an undo's is, undo.js followUndo; an Apply All's end and failure, #4058, #4188).
 */
export function scanFolderSaying(folder, kind, sentence) {
    const here = () => !state.library && state.scannedFolder && samePath(state.scannedFolder, folder);
    if (here()) state.afterScan = () => { if (here()) setStatus(kind, sentence, { transient: kind === 'ready' }); };
    scanFolder(true);
}

/**
 * Has this photo been tagged at all?
 *
 * Deliberately a low bar: one tag, one person, or a title counts. The question a
 * tagging session asks is "have I been here yet", not "is this perfect", and a
 * stricter test would mark honest work as unfinished.
 */
export function isPhotoTagged(photo) {
    if (!photo) return false;
    return (photo.tags || []).length > 0
        || (photo.people || []).length > 0
        || (photo.title || '').trim().length > 0;
}

/**
 * A count of a folder's records as the page says one: "9 photos, 3 videos" where both are, "1 photo", "3 videos", and
 * "0 photos" for none. The one spelling of it (#2565): the folder view's line, the grid's menu, and the confirmations of
 * Smart Rename and Apply All, which count what they will do.
 */
export function countSaid(records) {
    const videos = records.filter(isVideo).length;
    return kindsSaid({ photos: records.length - videos, videos });
}

/** How much of the loaded folder has been tagged. */
export function taggedCounts() {
    const total = state.folderPhotos.length;
    const tagged = state.folderPhotos.filter(isPhotoTagged).length;
    return { total, tagged, remaining: total - tagged };
}

/**
 * The photos the sidebar and the grid should show.
 *
 * Both used to filter for themselves, with copies of the same predicate that had
 * already drifted apart -- the grid read `photo.filename` directly where the list
 * fell back to the path. One filter means the two panes cannot disagree about
 * what you are looking at, and a new rule lands in both at once.
 */
export function visiblePhotos() {
    const query = photoSearch.value.toLowerCase().trim();
    return state.folderPhotos.filter(photo => {
        if (!query) return true;
        const fname = photo.filename || baseName(photo.path) || '';
        return fname.toLowerCase().includes(query)
            || (photo.title && photo.title.toLowerCase().includes(query))
            || (photo.tags || []).some(t => t.toLowerCase().includes(query));
    });
}

/**
 * The count line under the search box.
 *
 * "N files loaded" answered a question nobody was asking. What a person wants to
 * know on returning to a folder is how much of it is left.
 */
export function updateListStats(suffix) {
    if (state.library) {
        listStats.textContent = `${viewCountSaid(state.library)} in this view`;
        return;
    }
    const { total, tagged, remaining } = taggedCounts();
    if (!total) {
        listStats.textContent = suffix || '0 files loaded';
        upper.libraryChanged();
        return;
    }
    const extra = suffix ? ` ${suffix}` : '';
    listStats.textContent = remaining === 0
        ? `${total} files, all tagged${extra}`
        : `${tagged} of ${total} tagged, ${remaining} to go${extra}`;
    upper.libraryChanged();   // the head's count
}

// Render list in Sidebar
export function renderFileList() {
    // Remove old files
    photoList.querySelectorAll('.photo-item-file').forEach(el => el.remove());
    // A library view has no list: tens of thousands of rows are what the grid's window is for.
    if (state.library) {
        updateListStats();
        updatePhotoPosition();
        return;
    }

    const filtered = visiblePhotos();
    updateListStats();

    const fragment = document.createDocumentFragment();
    filtered.forEach(photo => {
        const li = document.createElement('li');
        li.className = 'photo-item photo-item-file';
        // Announced as a choice rather than decoration, and focusable: the arrow keys used to work only while the
        // focus sat on <body>. One row of the list takes the Tab (markOpenRow), not each.
        li.tabIndex = -1;
        li.setAttribute('role', 'option');
        if (state.activePhotoPath === photo.path) {
            li.classList.add('active');
        }
        li.setAttribute('data-path', photo.path);
        if (isPhotoTagged(photo)) li.classList.add('is-tagged');

        // A dot rather than a word: it has to read at a glance down a long list,
        // and it is the first thing scanned when picking up where you left off.
        const doneDot = document.createElement('span');
        doneDot.className = 'photo-item-done';
        doneDot.textContent = isPhotoTagged(photo) ? '\u25CF' : '\u25CB';
        doneDot.title = isPhotoTagged(photo) ? 'Tagged' : 'Not tagged yet';
        li.appendChild(doneDot);

        const nameSpan = document.createElement('span');
        nameSpan.className = 'photo-item-name';
        const fullName = photo.filename || baseName(photo.path) || "";
        const lastDotIndex = fullName.lastIndexOf('.');
        const displayName = lastDotIndex !== -1 ? fullName.substring(0, lastDotIndex) : fullName;
        
        if (photo.title) {
            nameSpan.textContent = photo.title;
            nameSpan.style.fontStyle = 'italic';
            nameSpan.style.color = 'var(--accent-text)';
            nameSpan.title = `Title: ${photo.title}\nFile: ${fullName}`;
        } else {
            nameSpan.textContent = displayName;
            nameSpan.title = fullName;
        }
        li.appendChild(nameSpan);

        const tagCount = (photo.tags || []).length;
        if (tagCount) {
            const count = document.createElement('span');
            count.className = 'photo-item-tagcount';
            count.textContent = String(tagCount);
            count.title = `${tagCount} tag(s)`;
            li.appendChild(count);
        }

        // Display a badge if suggestion is ready for this file
        if (upper.suggested(state.folderSuggestions[photo.path])) {
            const badge = document.createElement('span');
            badge.className = 'photo-item-has-sugg';
            badge.textContent = 'AI';
            li.appendChild(badge);
        }

        li.addEventListener('click', () => upper.selectPhoto(photo.path));
        fragment.appendChild(pressable(li));       // Enter or Space opens it, as a click does
    });
    photoList.appendChild(fragment);
    markOpenRow(photoList.querySelector('.photo-item.active'));
    updatePhotoPosition();
}

/**
 * The open photo's row is marked, and the file rows are one Tab stop (a roving tabindex): the open photo's row takes it, the
 * others a click or the arrows, so a folder of 300 photos is not 300 Tabs. With no row open (the grid shown, or the open photo
 * filtered out of the list) the first row takes it: the list, in the folder's strip, is reached by one Tab. The way back to the grid
 * from a photo is the photo's Back (view-left.js).
 */
export function markOpenRow(row) {
    for (const el of photoList.querySelectorAll('.photo-item.active, .photo-item-file[tabindex="0"]')) {
        if (el === row) continue;
        el.classList.remove('active');
        el.tabIndex = -1;
    }
    if (row) row.classList.add('active');
    const stop = row || photoList.querySelector('.photo-item-file');
    if (!stop) return;
    stop.tabIndex = 0;
    // The focus was on the row the arrows just left: it goes with them, so Tab goes on from the open row, not onto it (#3047).
    const at = document.activeElement;
    if (at !== stop && at && photoList.contains(at) && at.classList.contains('photo-item-file')) stop.focus({ preventScroll: true });
}

/**
 * "12 of 48": where the open photo sits in the list, to see how far along you are.
 *
 * Counted over the rendered rows -- the same list stepPhoto walks -- so Next is
 * always N+1 of M, and a search that narrows the list narrows the count with it.
 * Called when the list is rebuilt (filter, rename, delete, rescan all go through
 * renderFileList) and when the open photo changes. Hidden with no photo open, or
 * when the open photo is not among the rows the search left.
 */
export function updatePhotoPosition() {
    if (!photoPosition) return;
    if (state.library) {
        // Where the open photo is in the view's order, by its ids -- not the rows of a list.
        const at = libraryPosition();
        photoPosition.classList.toggle('hidden', !at);
        photoPosition.textContent = at ? `${at.index.toLocaleString()} of ${at.total.toLocaleString()}` : '';
        return;
    }
    const items = Array.from(photoList.querySelectorAll('.photo-item-file'));
    const index = state.activePhotoPath
        ? items.findIndex(el => el.getAttribute('data-path') === state.activePhotoPath)
        : -1;
    photoPosition.classList.toggle('hidden', index === -1);
    photoPosition.textContent = index === -1 ? '' : `${index + 1} of ${items.length}`;
}

export function filterFileList() {
    if (state.library) return;   // the filter is off in a library view
    if (state.searchTimeout) clearTimeout(state.searchTimeout);
    state.searchTimeout = setTimeout(() => {
        renderFileList();
        if (!folderViewContent.classList.contains('hidden')) {
            upper.renderThumbnails();
        }
    }, 150);
}

// Select Folder Thumbnail View
export function showFolderView() {
    // Leaving the photo for the grid is leaving the photo.
    leavePhotoThen(openFolderView);
}

export function openFolderView() {
    state.activePhotoPath = null;
    usage.closed();
    discardDetailEdits();              // nothing pending by now; empty the fields
    state.facesRequestToken++;               // abandon any in-flight face lookup
    // Leaving the photo is leaving its faces: the same photo opened again reads them and says so, not hides them as if read.
    clearPhotoFaces();
    if (facesSection) facesSection.classList.add('hidden');
    
    markOpenRow(null);

    // Hide single views, show Folder Grid
    panelContent.classList.add('hidden');
    emptyState.classList.add('hidden');
    folderViewContent.classList.remove('hidden');

    upper.renderThumbnails();
    upper.updateSelectedThumbnailsCount();
    updatePhotoPosition();
    // The view of the library as it was left when a photo was opened over it (view-left.js).
    upper.restoreViewAsLeft();
}
