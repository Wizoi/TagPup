// Indexing folders: following the library's index queue, to read the list again when an index ends and keep its closing
// sentence when it offers Re-examine. What runs, how far and what waits, with Cancel queue, is the header's line
// (web/common/job-line.js), and this page follows the queue from the answers the line hears (onJobsHeard, #3960), asking
// nothing of its own while an index runs. Folders are added to the library and removed from it in Manage Folders
// (web/common/folder-manager.js), on the library's Settings page; an index started there, by TagPup or by the watcher is
// followed all the same.
import { api, libraryIn } from './common/api.js';
import { tellOwner } from './common/dialog.js';
import { buildElement, replaceContent, withAction } from './common/dom.js';
import { endsHeard, libraryHeard } from './common/job-line.js';
import { state } from './state.js';
import { refreshSidebarQuietly } from './sidebar.js';
import { REEXAMINE_TITLE, reexamineFolderAt } from './reexamine.js';

// ---- Folder indexing ---------------------------------------------------
// The Faces page owns identity work, so it has to be able to bring new material in
// rather than requiring a trip through Browse first. Clustering is deliberately
// not requested here: it rewrites every name in the database, not just the folder
// being added, and would discard corrections made here.
const indexEnding = document.getElementById('index-ending');

/**
 * An ended index's closing sentence, the `folder` it offers Re-examine of (its status's `reexamine`: some of its new faces
 * have a likely name, or their matching failed; a batch's is its first folder, #3417): its Re-examine is a button that
 * runs Re-examine on that folder here (reexamine.js), on the sentence's word or after it. Not drawn again while it says
 * the same of the same folder.
 */
function sayEnding(message, folder) {
    indexEnding.classList.remove('hidden');
    indexEnding.title = message;
    if (indexEnding.dataset.said === message && indexEnding.dataset.folder === folder) return;
    indexEnding.dataset.said = message;
    indexEnding.dataset.folder = folder;
    replaceContent(indexEnding, ...withAction(message, 'Re-examine', () => {
        const button = buildElement('button', {
            className: 'btn-index-reexamine', text: 'Re-examine', title: REEXAMINE_TITLE, attrs: { type: 'button' },
        });
        button.addEventListener('click', () => reexamineFolderAt(folder, button));
        return button;
    }));
}

/** Another index under way: the last one's closing sentence is not kept past it (its bake still writes the folder). */
function forgetEnding() {
    state.indexEnding = null;
    indexEnding.classList.add('hidden');
}

/** With nothing indexing: the last index's closing sentence when it offers Re-examine, else nothing. */
function showEndOrHide() {
    const ending = state.indexEnding;
    if (ending) sayEnding(ending.message, ending.folder);
    else indexEnding.classList.add('hidden');
}

/**
 * One answer of what runs, as the header's line heard it: while the library's queue indexes, the last index's closing
 * sentence is not kept; each run the answer names as ended since the last answer heard (`indexing.ended`, by its run: one
 * that started and ended between two answers too) has its status asked once, of its first folder (runsEnded), and more
 * ended than it names read the list again (job-line.js endsHeard, #4247). The first answer names the runs that ended
 * before the page followed the queue: none is said.
 */
export function indexesHeard(data) {
    const follow = state.indexFollow;
    const own = libraryHeard(data, libraryIn(window.location.pathname));
    const indexing = own ? own.indexing : { running: null, queued: [], ended: [] };
    follow.running = Boolean(indexing.running);
    if (follow.running) forgetEnding();
    const { ends, missed, heard } = endsHeard(follow.ended, indexing);
    follow.ended = heard;
    if (ends.length || missed) follow.ends = follow.ends.then(() => runsEnded(ends, missed));
}

/**
 * One answer's runs that ended, each `{run, paths}`: each one's status, of its first folder (a batch's folders share one,
 * tagpup/jobs/indexing.py), says how. One whose folder is queued or indexed again since (a run once more for the files that
 * arrived, #3422) is said at that run's end; one whose status could not be read is asked again at the next answer naming
 * it. Any that ended reads the list again, as do `missed` more that ended unnamed (which, and what they offered, is not
 * known); its closing sentence stays on the bar when it offers Re-examine (`reexamine`, the folder it offers it of) and
 * nothing else is indexed. Resolves once the statuses are in.
 */
function runsEnded(runs, missed = 0) {
    const follow = state.indexFollow;
    return Promise.all(runs.map(run => api.json(`/api/folder/index-status?path=${encodeURIComponent(run.paths[0])}`)
        .then(status => ({ run, status }), () => ({ run, status: null }))))
        .then(heard => {
            let ended = missed > 0;
            for (const { run, status } of heard) {
                if (!status) {
                    follow.ended.retry.add(run.run);
                    continue;
                }
                if (status.status === 'queued' || status.status === 'running') continue;
                ended = true;
                state.indexEnding = status.status === 'completed' && status.reexamine
                    ? { message: status.message, folder: status.reexamine } : null;
                // One bad folder must not stop the rest of the queue: it is said, and the rest are followed on.
                if (status.status === 'failed') tellOwner('Indexing failed for this folder: ' + (status.message || 'Unknown error'));
            }
            if (!ended) return;
            // fetchPhotos dispatches on the selected mode. Calling fetchPeopleWithCounts directly rendered the people list
            // into the sidebar whatever Tune target said, so finishing an index while in Folder Matches left the list and
            // the dropdown disagreeing.
            refreshSidebarQuietly();
            if (!follow.running) showEndOrHide();
        });
}
