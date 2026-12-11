// TagPup's page: whether the folder open is being looked at without being added to the
// library (membership.js asks, and the choice is `state.justLooking`), and which library
// the page works in. A leaf module: the writers and the editors ask it too, without
// importing the dialog. What a looked-at folder offers, and the head's sentence for it, are verbs.js's.
import { libraryIn } from './common/api.js';
import { pathKey, samePath } from './common/paths.js';
import { state } from './state.js';

/** The library the page works in: the first part of its address. */
export function libraryName() {
    return libraryIn(window.location.pathname);
}

/**
 * Would Suggest only look in the folder open, keeping what it finds in memory? The server's answer in the membership reply
 * (`suggest_looks`, tagpup.services.libraries.suggest_how's rule), never the page's own: a held folder with a new subfolder
 * is the library's for every other verb and still only looked at by Suggest. Absent from an answer that could not check.
 */
export function suggestOnlyLooks() {
    const lib = state.library;
    if (lib) {
        // A folder's view: the membership reply its head's offer was made of (library-banner.js), once it was asked.
        const found = workFolder() ? state.moves.cache.get(pathKey(lib.value)) : null;
        return Boolean(found && found.suggest_looks);
    }
    return Boolean(state.scannedFolder && state.folderMembership && state.folderMembership.suggest_looks
        && samePath(state.folderMembership.folder || state.scannedFolder, state.scannedFolder));
}

/**
 * The folder Suggest works on where the page stands: the folder open from the disk, or a folder the library
 * holds opened as a view (kind `folder`, its subfolders shown or not); null in a keyword, person or date view and with nothing
 * open (docs/plans/workbench-cut-2-every-verb.md, Decided 1). Never the head's text (#4051).
 */
export function workFolder() {
    const lib = state.library;
    if (lib) return !lib.invalid && lib.kind === 'folder' ? lib.value : null;
    return state.scannedFolder || null;
}

/** Is the folder open one the library does not hold, looked at without adding it? */
export function isJustLooking() {
    return Boolean(state.justLooking && state.scannedFolder && samePath(state.justLooking, state.scannedFolder));
}
