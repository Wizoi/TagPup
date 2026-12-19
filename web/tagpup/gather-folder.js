// TagPup's page: a folder's Gather photos for this folder, in the Actions menu (docs/plans/event-gathering.md, N1; offered
// by verbs.js's table on a folder the library holds, the admin's): a gathering's Name step opened for the folder, a step of
// history in this page (`?view=gathering&folder=<path>`, gathering-view.js gatheringOf; docs/plans/gather-redesign.md, V4),
// which opens the folder's gathering not finished, or the step with the folder chosen and its days from its photos
// (gathering-name.js). Unsaved edits of the photo open are asked about as any view left asks.
import { btnGatherFolder } from './elements.js';
import { upper } from './hooks.js';
import { state } from './state.js';
import { workFolder } from './looking.js';
import { gatheringOf } from './gathering-view.js';

export function wireGatherFolder() {
    btnGatherFolder.addEventListener('click', () => {
        const folder = workFolder();
        if (folder) upper.openLibraryView(gatheringOf(new URLSearchParams([['folder', folder]]), 'taken', state.nav.media));
    });
}
