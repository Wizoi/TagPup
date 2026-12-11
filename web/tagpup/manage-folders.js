// TagPup's page: Manage folders (web/common/folder-manager.js) opened over it, from the note of a photo whose file is
// gone (stale.js), where a gone folder is marked "not on disk". The Settings page opens the same dialog for the
// library; opened here, the page follows what it did. Folders queued: the header's line asks what runs at once,
// and their indexes are followed to their end from its answers,
// whichever folder or view is open (suggestions.js), and the open folder is asked again whether it is the library's
// (membership.js). A folder removed: the navigator's counts and the view that is open are read again. Open shows a
// folder typed or browsed to, to look at, never added (the `?path=` address's door, folder.js openFolder).
import { openFolderManager } from './common/folder-manager.js';
import { upper } from './hooks.js';
import { state } from './state.js';
import { openFolder, scanFolder } from './folder.js';
import { jobsChanged } from './common/job-line.js';
import { closeViewOntoFolder, refreshLibraryView } from './library-view.js';

/** The folder typed or browsed to, opened as the Folders tab opens one from the disk (navigator.js openFromDisk): a view open
 * closes onto it as a new place in the history, so Back returns to the view (#4050); else it is opened in the folder's place. */
function openFromDisk(path) {
    if (state.library) closeViewOntoFolder(path);
    else openFolder(path);
}

export function manageFolders() {
    return openFolderManager({
        open: (path, close) => {
            close();
            openFromDisk(path);
        },
        queued: (data) => {
            jobsChanged();   // the header's line asks what runs at once: its answer is followed (suggestions.js)
            if (state.scannedFolder) upper.checkFolderMembership(state.scannedFolder);
        },
        removed: () => {
            upper.navigatorCountsChanged();
            if (state.library) refreshLibraryView();
            else if (state.scannedFolder) scanFolder(true);
        },
    });
}
