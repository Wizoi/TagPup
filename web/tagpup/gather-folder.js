// TagPup's page: a folder's Gather photos for this folder, in the Actions menu (docs/plans/event-gathering.md, N1; offered
// by verbs.js's table on a folder the library holds, the admin's): the Gather view of the workbench opened for the folder
// (/<library>/workbench/#gather?folder=<path>, web/workbench/gather-new.js), which opens the folder's gathering not
// finished, or the form of a new one with its dates from the folder's photos. Another page: unsaved edits are asked about
// as any way off the page asks.
import { libraryIn } from './common/api.js';
import { btnGatherFolder } from './elements.js';
import { workFolder } from './looking.js';

/** The workbench's Gather view for `folder`, in the library of this page. */
export const gatherAddress = (folder) => `/${libraryIn(window.location.pathname)}/workbench/#gather?folder=${encodeURIComponent(folder)}`;

export function wireGatherFolder() {
    btnGatherFolder.addEventListener('click', () => {
        const folder = workFolder();
        if (folder) window.location.assign(gatherAddress(folder));
    });
}
