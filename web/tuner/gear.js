// TagTuner's page: the gear in its header (web/common/gear.js) -- the tag editor, the
// library's settings (web/common/settings-dialog.js), its history of changes, each
// undoable (web/common/history-dialog.js), the folders to review (review.js), the roots
// and where this computer keeps them (web/common/roots-dialog.js), adding and removing folders
// (web/common/folder-manager.js), and TagPup on this library.
import { openFolderManager } from './common/folder-manager.js';
import { wireGear } from './common/gear.js';
import { NEW_LIBRARY_LINE, takeNewLibraryWelcome } from './common/library.js';
import { openHistory } from './common/history-dialog.js';
import { openSettings } from './common/settings-dialog.js';
import { openRoots } from './common/roots-dialog.js';
import { wireTagEditor } from './common/tag-editor.js';
import { fetchKnownPeople } from './shared.js';
import { fetchPhotos, refreshSidebarQuietly } from './sidebar.js';
import { indexingQueued } from './indexing.js';
import { startNamingFaces } from './name-faces.js';
import { openReview } from './review.js';

/**
 * The tag editor, reading the tree itself each time it opens: this page keeps none.
 * TagTuner has no status line, so the editor says what it is doing in its own footer.
 * After an edit the names offered while typing are read again, and an edit that
 * rewrote photos -- a rename, a delete -- refreshes the list beside the photo.
 */
export function wireTunerGear() {
    const editor = wireTagEditor({
        edited: ({ treeChanged, photosChanged }) => {
            if (treeChanged) fetchKnownPeople();
            if (photosChanged) refreshSidebarQuietly();
        },
    });
    const manageFolders = (welcome, parent) => openFolderManager({
        welcome, parent, queued: indexingQueued, removed: () => fetchPhotos() });
    const gear = wireGear(document.getElementById('btn-gear'), document.getElementById('gear-menu'), {
        'tag-editor': editor.open,
        'library-settings': openSettings,
        'folders-review': openReview,
        'name-faces': startNamingFaces,
        'library-roots': openRoots,
        // Queued folders show in the header's progress bar; a removal is read again in the list beside the photo.
        'manage-folders': () => manageFolders(),
        // An undo may have put back names and tags: the list beside the photo is read again.
        'library-history': () => openHistory({
            undone: () => {
                fetchKnownPeople();
                refreshSidebarQuietly();
            },
        }),
    });
    // A library made a moment ago opens on Manage folders, at its root, once (library.js).
    const welcome = takeNewLibraryWelcome();
    if (welcome) manageFolders(NEW_LIBRARY_LINE, welcome.folder);
    return gear;
}
