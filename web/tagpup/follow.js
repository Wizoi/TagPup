// TagPup's page: what it reads again when it is looked at after a change made on another page of this browser
// (web/common/changed-elsewhere.js). A tag edited on the Tags page: its tags and people, and the navigator's counts
// (tags.js followTagEdits). An undo made on the History page may have put back tags, titles, captions and names: the
// folders this browser kept from before the last one are forgotten as the page loads, and when the page is looked at
// again after one (Back, its tab, its window given the focus) what it shows is read again -- the open folder, or in a
// library view its cards and its open photo, read from the library by id (photo.js reloadChangedPhoto), whose panel
// showed the title and caption undone as the photo's.
import { followChangedElsewhere } from './common/changed-elsewhere.js';
import { samePath } from './common/paths.js';
import { upper } from './hooks.js';
import { state } from './state.js';
import { forgetFolderCaches } from './cache.js';
import { fetchKnownTagsAndPeople, followTagEdits } from './tags.js';
import { scanFolder } from './folder.js';
import { refreshHeldCards } from './library-source.js';

export function followChangesElsewhere() {
    followTagEdits();
    const lastUndo = followChangedElsewhere('undone', (at) => {
        forgetFolderCaches({ before: at });
        fetchKnownTagsAndPeople();
        if (state.library) {
            refreshHeldCards();
            const open = state.activePhotoPath && state.folderPhotos.find(photo => samePath(photo.path, state.activePhotoPath));
            if (open) upper.reloadChangedPhoto(open);
        } else if (state.scannedFolder) scanFolder(true);
    });
    if (lastUndo) forgetFolderCaches({ before: lastUndo });
}
