// TagPup's page: the move between a folder on disk and its view of the library (docs/ARCHITECTURE.md, phase 9c).
//
//  * Show in library (a folder from the disk): the same folder's library view, with its subfolders. The selection is cleared
//    by the move (a view opening clears it, 9b-1). The photo at the top of the grid is the one to land on in the view, when it
//    is in both, found by its id (GET /api/library/find asks the library which id a path is). Best effort -- a photo that is
//    not there leaves the grid at the top.
//  * Open in the Library (On This Day's print shown large, today-lightbox.js): the anchor names the photo by its id and
//    `open`; once the folder's view is drawn with its ids, it is scrolled to and opened over the grid, as a click on its
//    card would. A view that never opens (the photo under Today kept for its edits) or does not hold it opens nothing.
// The strip's Show on disk and This folder only went with #670 (the owner: not needed in the Folders tab).
// The banner for photos the disk holds and the library does not is library-banner.js's.
import { api } from './common/api.js';
import { samePath } from './common/paths.js';
import { state } from './state.js';
import { btnShowInLibrary } from './elements.js';
import { checkNotHeld } from './library-banner.js';
import { openLibraryView } from './library-view.js';
import { upper } from './hooks.js';

/** The path of the photo at the top of the grid, in a folder view or a library view; null if there is none to name. */
export function topPhotoPath() {
    if (!state.grid) return null;
    const at = state.grid.extent().viewFrom;
    const lib = state.library;
    if (lib) {
        const id = lib.ids[at];
        const card = id === undefined ? null : lib.cards.get(id);
        return card ? card.path : null;
    }
    const record = state.shownPhotos[at];
    return record ? record.path : null;
}

export function showInLibrary() {
    const folder = state.scannedFolder;
    if (!folder || state.library) return;
    state.moves.anchor = { path: topPhotoPath(), folder, toKind: 'library' };
    openLibraryView({ kind: 'folder', value: folder, recursive: true });
}

function landInLibrary(lib) {
    const anchor = state.moves.anchor;
    if (!anchor) return;
    state.moves.anchor = null;
    if (anchor.toKind !== 'library' || !samePath(anchor.folder, lib.value)) return;
    const land = (id) => {
        const at = lib.ids.indexOf(id);
        if (at < 0 || lib !== state.library || !state.grid) return;
        state.grid.scrollToIndex(at, 'start');
        if (anchor.open) upper.openLibraryPhoto(id);
    };
    if (Number.isInteger(anchor.id)) return land(anchor.id);
    if (!anchor.path) return;
    api.json(`/api/library/find?path=${encodeURIComponent(anchor.path)}`).then(found => {
        if (found && Number.isInteger(found.id)) land(found.id);
    }).catch(() => {});   // best effort: the view stays where it is
}

/** A library view has been drawn (opened or refreshed): land where the move said, and ask what the disk holds. */
export function libraryViewPainted(lib, options) {
    landInLibrary(lib);
    checkNotHeld(lib, options);
}

export function wireMoves() {
    btnShowInLibrary.addEventListener('click', showInLibrary);
}
