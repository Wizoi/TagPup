// TagPup's page: suggestions -- asking for them, following their progress and an index's,
// showing them for a photo, and applying them.
import { api } from './common/api.js';
import { askYes, holdWhileAsked, tellOwner } from './common/dialog.js';
import { buildElement, replaceContent, withAction } from './common/dom.js';
import { pageAddress } from './common/rail.js';
import { endsHeard, libraryHeard } from './common/job-line.js';
import { attachPersonFaces } from './common/person-faces.js';
import { pressable } from './common/press.js';
import { baseName, isUnder, pathKey, samePath } from './common/paths.js';
import { leafOf, peopleListHas, personLabelOf, photoAlreadyHas, sortedTags } from './common/vocabulary.js';
import { upper } from './hooks.js';
import { state } from './state.js';
import {
    btnApplyAllSingleSugg, btnFolderAutoApply, btnSuggestCancel, btnSuggestTags, btnSuggestTitleWand,
    inputPhotoTitle, statusDot, statusText,
    suggestedPeopleContainer, suggestedTagsContainer, suggestionsSection, suggestProgressBar,
    suggestProgressContainer, suggestProgressText
} from './elements.js';
import { setStatus } from './status.js';
import { forgetFolderCaches, forgetScansHolding, photosGone, recordsWritten, saveToLocalStorageCache } from './cache.js';
import { namesAPerson, resolveTagOrPerson } from './tags.js';
import { onThisPage, queuePhotoWrite, queueWriteOf, redrawIfShowing, saidOfSave } from './edits.js';
import { postOrSendAgain } from './common/photo-write.js';
import { libraryName, suggestOnlyLooks, workFolder } from './looking.js';
import { ABSENT, ON, offered } from './verbs.js';
import { countSaid, isPhotoTagged, renderFileList, scanFolder, scanFolderSaying } from './folder.js';
import { saveSingleTitle } from './photo.js';
import { recordUndo, undoSaid } from './undo.js';
import { updateSelectedThumbnailsCount } from './selection.js';
import { selectedRecords } from './selected.js';

/**
 * A photo the folder's run has suggestions for: an entry, and not one the run could not read (the server's _succeeded:
 * the next Suggest tries it again). The Suggest button, the list's row and the grid's card ask this.
 */
export function suggested(entry) {
    return Boolean(entry) && !entry.error;
}

/** Is `folder` the one Suggest works on where the page stands (looking.js workFolder)? */
function isHere(folder) {
    const here = workFolder();
    return Boolean(here && folder) && samePath(here, folder);
}

/** What the status line says from Suggest's press until its start is answered. */
const SUGGESTING = 'Suggesting...';

/** What the button says while its verb is on (verbs.js's table says where it is offered, and why not). */
const SUGGEST_TITLE = "Suggest people, keywords and a title for this folder's photos, and its subfolders'";

/**
 * Suggest's button: where verbs.js's table offers it, and then not while a run of the folder is asked for or under way (a second
 * press starts nothing), nor in a folder from the disk whose every photo has its suggestions. A view holds only the cards near
 * the window: its folder's next run is the server's to count.
 */
export function updateSuggestButtonState() {
    const { offer, why } = offered('suggest');
    btnSuggestTags.classList.toggle('hidden', offer === ABSENT);
    btnSuggestTags.title = offer === ON ? SUGGEST_TITLE : why;
    btnSuggestTags.disabled = offer !== ON || !somethingToSuggest();
}

/** Is a run of the folder open being asked for or under way? A second press starts nothing then. */
function suggestGoes() {
    const run = state.suggestRun;
    return Boolean(run) && (run.status === 'preparing' || run.status === 'running');
}

function somethingToSuggest() {
    if (suggestGoes()) return false;
    if (state.library) return true;
    if (state.folderPhotos.length === 0) return false;
    // What is on the page was found in memory, and the library holds the folder now: the run that saves
    // is the next Suggest, whatever the page holds already.
    if (state.suggestionsInMemory && isHere(state.suggestionsInMemory) && !suggestOnlyLooks()) return true;
    // A photo the run could not read is tried again by the next (the server's _succeeded): not done.
    return state.folderPhotos.some(photo => !suggested(state.folderSuggestions[photo.path]));
}

/**
 * The folder or the view open changed (library-view.js beginView, closeLibraryView): what Suggest showed is forgotten, and a folder's view follows
 * its folder's run, under way or done, as a folder opened from the disk does (folder.js). A run left behind goes on.
 */
export function suggestFollows() {
    forgetFolderSuggestions();
    updateSuggestButtonState();
    const folder = workFolder();
    if (folder) checkSuggestionsStatus(folder);
}

// Suggest Tags operations
export function startSuggestions() {
    const path = workFolder();
    if (!path || suggestGoes()) return;

    statusDot.className = 'status-indicator-dot busy';
    statusText.textContent = SUGGESTING;
    const press = {};
    state.suggestPress = press;
    state.suggestRun = { status: 'preparing', message: '', completed: 0, total: 0 };
    updateSuggestButtonState();
    btnFolderAutoApply.disabled = true;
    // Its reply after another folder or view was opened is that folder's run: it goes on, and nothing of it shows here.
    const failed = () => {
        if (state.suggestPress !== press || !isHere(path)) return false;
        state.suggestRun = null;
        updateSuggestButtonState();
        return true;
    };
    // The status line said "Suggesting..." of the place left: the place open now is not suggesting. Only this press's sentence
    // is taken back: one said since (a scan's failure, an index's end, another folder's Suggest) is the newer one (#4179).
    const leftBehind = () => {
        if (state.suggestPress !== press || statusText.textContent !== SUGGESTING) return;
        statusDot.className = 'status-indicator-dot';
        statusText.textContent = 'Ready';
    };

    api.json('/api/folder/suggest-start', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ folder_path: path })
    })
    .then(data => {
        if (data.success) {
            if (state.suggestPress !== press || !isHere(path)) {
                leftBehind();
                return;
            }
            state.suggestionsInMemory = data.in_memory ? path : null;
            suggestProgressContainer.classList.remove('hidden');
            checkSuggestionsStatus(path);
        } else {
            throw new Error(data.error);
        }
    })
    .catch(err => {
        if (!failed()) {
            leftBehind();
            return;
        }
        console.error(err);
        statusDot.className = 'status-indicator-dot';
        statusText.textContent = 'Error';
        tellOwner("Error starting suggestions: " + err.message);
    });
}

/**
 * Stop the folder's Suggest. While it waits -- for the folder's index, or for the graphics card another
 * program has -- it stops at once; under way, once the photos in hand are done. What it kept stays, and
 * the next poll says "cancelled".
 */
export function cancelSuggestions() {
    const path = workFolder();
    if (!path) return;
    btnSuggestCancel.disabled = true;
    api.json('/api/folder/suggest-cancel', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ folder_path: path })
    })
    .then(data => {
        if (!isHere(path)) return;
        // A progress reply asked before the cancel and answered after it does not take this back (#4053).
        if (data.cancelled && state.suggestRun) state.suggestRun.cancelling = true;
        if (data.cancelled) suggestProgressText.textContent = 'Cancelling...';
        else btnSuggestCancel.disabled = false;
    })
    .catch(err => {
        btnSuggestCancel.disabled = false;
        tellOwner('Could not cancel Suggest: ' + err.message);
    });
}

// ---- Following the library's indexes -------------------------------------------------------------------------------
// The page follows every run of the library's index queue, whoever queued it -- Manage folders here or on the Settings
// page, Add, the Faces page, the watcher's sync -- whichever folder or view is open, from the answers of what runs that the
// header's job line hears (web/common/job-line.js onJobsHeard: GET /api/activity/now every 3 s while the page is in view).
// The line is the page's one reader of what runs; this follower asks the queue nothing while it runs
// (tests/frontend/the-index-queue-has-one-follower.test.mjs, #3960). A run the answer names as ended (`indexing.ended`,
// by its run: one that started and ended between two answers too) has its status asked once, of its first folder
// (index-status): the status line keeps the index's closing sentence, and what it wrote is read again (upper.indexEnded).
// The Library pane's Folders tab, which marks the folders the queue holds, is read again from here (foldersHeard), and
// keeps no clock of its own. A read of what runs that fails, or a page hidden, is the line's to wait through (poll.js):
// its next answer names the last ten ends, and counts the rest (job-line.js endsHeard): of those, which folders is not
// known, so every scan kept of the library is forgotten and whatever is open read again, and their count is said (#4247).

/** What the queue says of a folder nobody has asked it about (tagpup/jobs/indexing.py READY): no index of it to speak of. */
const NOTHING_TO_SAY = 'Ready';
/** How often, at most, the Folders tab is read again while the queue indexes a folder and holds the same folders: its count
 * fills as the folder's photos are (about 30 ms of the server's on the largest live library's 2,625 folders, 2026-11-26). */
export const NAV_QUEUED_MS = 5000;

/**
 * One answer of what runs, as the header's line heard it: the library's index queue followed -- the folders it holds,
 * the open folder's progress for a Suggest that waits for it, and each run that ended since the last answer heard, with
 * how many more ended than it names (endsHeard). The first answer of a library names the runs that ended before the page
 * followed it: none is said.
 */
export function indexesHeard(data) {
    const follow = state.indexFollow;
    forgetAnotherLibrary(follow);
    const library = follow.library;
    const own = libraryHeard(data, library);
    const indexing = own ? own.indexing : { running: null, queued: [], ended: [] };
    follow.running = indexing.running;
    follow.waiting = indexing.queued.flatMap(job => job.paths);
    const running = follow.running ? follow.running.paths : [];
    follow.known = new Map([...running, ...follow.waiting].map(folder => [pathKey(folder), folder]));
    foldersHeard(running, follow.waiting);
    showIndexing();
    const { ends, missed, heard } = endsHeard(follow.ended, indexing);
    follow.ended = heard;
    if (ends.length || missed) follow.ends = follow.ends.then(() => runsEnded(ends, library, missed));
}

/**
 * One answer's runs that ended, each `{run, paths}`, and how many more ended unnamed (`missed`): each one's status, of its
 * first folder (a batch's folders share one, tagpup/jobs/indexing.py), says how; one whose folder is queued or indexed again
 * since (a run once more for the files that arrived) is said at that run's end; one whose status could not be read is asked
 * again at the next answer naming it. Resolves once the statuses are in, so the next answer's ends are said after these.
 */
function runsEnded(runs, library, missed) {
    const follow = state.indexFollow;
    return Promise.all(runs.map(run => api.json(`/api/folder/index-status?path=${encodeURIComponent(run.paths[0])}`)
        .then(status => ({ run, status }), () => ({ run, status: null }))))
        .then(heard => {
            if (libraryName() !== library) return;   // another library's: dropped
            const finished = [];
            for (const { run, status } of heard) {
                if (!status) follow.ended.retry.add(run.run);
                else if (status.status !== 'queued' && status.status !== 'running') finished.push({ folders: run.paths, status });
            }
            indexesFinished(finished, missed);
        });
}

/**
 * The folders the queue holds, as one answer heard them, for the Library pane's Folders tab, which marks each (queued,
 * indexing; a folder just added among them, cut F): when what it holds changed -- a folder queued from anywhere, started,
 * ended, cancelled -- the tab is out of date, and so it is every NAV_QUEUED_MS while a folder is being indexed, so its
 * count fills; it is read again when it is shown (navigator.js navigatorCountsChanged).
 */
function foldersHeard(running, waiting) {
    const follow = state.indexFollow;
    const held = [...running.map(folder => `indexing ${pathKey(folder)}`), ...waiting.map(folder => `queued ${pathKey(folder)}`)]
        .sort().join('\n');
    const now = Date.now();
    if (held === follow.held && !(running.length && now - follow.foldersMarked >= NAV_QUEUED_MS)) return;
    follow.held = held;
    follow.foldersMarked = now;
    upper.navigatorCountsChanged({ section: 'folders' });
}

/** What the page followed of another library is not this one's (a page is one library; its address moved on). */
function forgetAnotherLibrary(follow) {
    const library = libraryName();
    if (follow.library === library) return;
    Object.assign(follow, { library, ended: null, ends: Promise.resolve(), running: null, waiting: [],
                            known: new Map(), held: '', foldersMarked: 0 });
}

/** How far the open folder's index has got, as the last answer heard it: a percent while one holding it runs, 0 while one
 * waits, else null. A Suggest run waiting for the folder's index carries it in its own bar (one bar, #2355). */
export function indexPercent() {
    const follow = state.indexFollow;
    const open = state.library ? null : state.scannedFolder;
    const covers = folder => Boolean(open) && (samePath(folder, open) || isUnder(open, folder));
    if (follow.running && follow.running.paths.some(covers)) return follow.running.percent || 0;
    return follow.waiting.some(covers) ? 0 : null;
}

/** Suggest's bar, while it waits for the open folder's index, carries that index's progress; what indexes is said in the
 * header (web/common/job-line.js). */
function showIndexing() {
    const percent = indexPercent();
    const suggesting = !suggestProgressContainer.classList.contains('hidden');
    if (suggesting && state.suggestWaiting && percent !== null) suggestProgressBar.style.width = `${percent}%`;
}

/**
 * Runs of the queue ended in one answer, each `{folders, status}`: what they wrote is read again once
 * (upper.indexEnded), then the status line keeps their closing sentences (the bake, the new faces), not the "Ready" of
 * the scan that read it again. One cancelled wrote nothing, and is not read again. A batch's folders share one status
 * (tagpup/jobs/indexing.py: one run), named by its first folder: its sentence is said once (#3417), and its Re-examine
 * (its `reexamine`) is that folder's (sayIndexesEnded); two runs of one folder ended in one answer say its last once.
 * `missed` more ended unnamed (#4247): which folders they wrote is not known, so every scan this browser kept of the
 * library is forgotten and whatever is open is read again (upper.indexEnded(null)), and their count is said after the rest.
 */
function indexesFinished(finished, missed = 0) {
    const said = [];
    const heard = new Set();
    let kind = 'ready';
    const wrote = [];
    for (const { folders, status } of finished) {
        const named = status.folder || folders[0];
        const run = pathKey(named) + '\n' + (status.message || '');
        const first = !heard.has(run);
        heard.add(run);
        const head = `${baseName(named)}: `;
        const sentence = first && status.message && status.message !== NOTHING_TO_SAY ? head + status.message : '';
        if (status.status === 'cancelled') {
            if (sentence) setStatus('ready', sentence);
            continue;
        }
        folders.forEach(forgetScansHolding);
        wrote.push(...folders);
        if (status.status === 'failed') kind = 'error';
        if (sentence) said.push({ head, text: status.message, reexamine: status.reexamine || null });
        else if (first && status.status === 'failed') said.push({ head, text: 'indexing failed', reexamine: null });
    }
    if (missed) {
        forgetFolderCaches();
        said.push({ head: '', text: `${missed} more ${missed === 1 ? 'index' : 'indexes'} ended meanwhile: Status says how.`,
                    reexamine: null });
    }
    if (!wrote.length && !missed) return;
    Promise.resolve(upper.indexEnded(missed ? null : wrote)).then(() => {
        if (said.length) sayIndexesEnded(kind, said);
    });
}

/**
 * The status line after indexes ended: their sentences, each `{head, text, reexamine}` (the folder's name, its words,
 * and the folder it offers Re-examine of or null: its status's `reexamine`, some of its new faces with a likely name or
 * their matching failed); each that offers it has a link to the Faces page's Re-examine of that folder (its address's
 * `reexamine=`, web/faces/reexamine.js), on the sentence's word Re-examine or after it.
 */
function sayIndexesEnded(kind, said) {
    const line = said.map(each => each.head + each.text).join(' ');
    setStatus(kind, line, { transient: false });
    if (!said.some(each => each.reexamine)) return;
    replaceContent(statusText, ...said.flatMap((each, at) => [at ? ' ' : null, each.head, ...(each.reexamine
        ? withAction(each.text, 'Re-examine', () => reexamineLink(each.reexamine)) : [each.text])]));
}

/** A link to the Faces page, on this library, opened onto Re-examine of `folder` in its Folder Matches. */
function reexamineLink(folder) {
    const address = `${pageAddress('faces')}?mode=folder-match&reexamine=${encodeURIComponent(folder)}`;
    return buildElement('a', {
        className: 'status-reexamine', text: 'Re-examine', title: `Re-examine ${folder} on the Faces page`,
        attrs: { href: address, target: '_blank', rel: 'noopener' },
    });
}

/**
 * The open folder's suggestions, its run and its poll forgotten: a folder closed or another opened, or the server let
 * them go. A reply of the poll already under way lands nowhere (checkSuggestionsStatus).
 */
export function forgetFolderSuggestions() {
    clearInterval(state.progressTimer);
    state.progressTimer = null;
    state.folderSuggestions = {};
    state.suggestRun = null;
    suggestProgressContainer.classList.add('hidden');
}

/**
 * The server no longer holds what a Suggest that only looked found (it is kept in memory, for a while): it
 * let it go after a while, or the folder was added to the library and it was dropped. The page says which,
 * forgets the copy it held -- here and in this browser's cache -- and Suggest is run again.
 */
export function suggestionsLetGo() {
    state.suggestionsInMemory = null;
    forgetFolderSuggestions();
    saveToLocalStorageCache();
    btnFolderAutoApply.disabled = true;
    renderFileList();
    updateSelectedThumbnailsCount();
    updateSuggestButtonState();
    if (state.activePhotoPath) renderSuggestionsPanel(state.activePhotoPath);
    // The library holds the folder (it was added: what the membership says, and Add sets): not a thing gone
    // wrong, and the run that saves is the next Suggest.
    // Suggest's own answer of the folder (the membership reply's `suggest_looks`, #4129): no longer only looking.
    const held = state.folderMembership && !suggestOnlyLooks();
    if (held) {
        setStatus('ready', 'The folder was added: Suggest again to save its suggestions', { transient: false });
    } else {
        setStatus('error', 'The analysis was let go after a while; run Suggest again', { transient: false });
    }
}

export function checkSuggestionsStatus(folderPath) {
    if (state.progressTimer) clearInterval(state.progressTimer);
    let timer = null;

    function queryProgress() {
        api.json(`/api/folder/suggest-status?path=${encodeURIComponent(folderPath)}`)
            .then(data => {
                // A poll forgotten or replaced (forgetFolderSuggestions, another checkSuggestionsStatus) shows nothing:
                // its folder's scan may still be the open one while the next folder's is under way.
                if (timer !== state.progressTimer) return;
                // A reply for a folder left behind (another folder or view opened meanwhile) is that folder's: it shows
                // nothing here, and its poll stops; the run goes on.
                if (!isHere(folderPath)) {
                    clearInterval(timer);
                    return;
                }
                const goes = data.status === 'preparing' || data.status === 'running';
                const before = state.suggestRun;
                state.suggestRun = {
                    status: data.status, message: data.message || '',
                    completed: data.completed || 0, total: data.total || 0,
                    // Cancel was asked (or the server says so): until the run ends it is cancelling (#4053).
                    cancelling: goes && (data.message === 'Cancelling...' || Boolean(before && before.cancelling)),
                };
                // Where what it found is kept: in memory (a folder the library does not hold), or in the library.
                if (data.in_memory) {
                    state.suggestionsInMemory = folderPath;
                } else if (data.status === 'idle'
                    && state.suggestionsInMemory && samePath(state.suggestionsInMemory, folderPath)) {
                    // Nothing is shown that the server no longer holds.
                    if (Object.keys(state.folderSuggestions).length > 0) {
                        clearInterval(state.progressTimer);
                        suggestProgressContainer.classList.add('hidden');
                        suggestionsLetGo();
                        return;
                    }
                    state.suggestionsInMemory = null;
                } else if (state.suggestionsInMemory && samePath(state.suggestionsInMemory, folderPath)
                    && data.status !== 'idle') {
                    state.suggestionsInMemory = null;
                }
                if (goes) {
                    suggestProgressContainer.classList.remove('hidden');
                    updateSuggestButtonState();
                    const total = data.total || 0;
                    const completed = data.completed || 0;
                    const cancelling = state.suggestRun.cancelling;
                    const message = cancelling ? 'Cancelling...' : data.message;
                    if (!cancelling) btnSuggestCancel.disabled = false;
                    
                    state.suggestWaiting = data.status === 'preparing' || total === 0;
                    if (state.suggestWaiting) {
                        suggestProgressBar.style.width = `${indexPercent() || 0}%`;
                        // What it waits for, when it waits: the folder's index, or the graphics card and who has it.
                        suggestProgressText.textContent = message || `Preparing AI models & scanning folder...`;
                    } else {
                        const pct = Math.round((completed / total) * 100);
                        suggestProgressBar.style.width = `${pct}%`;
                        suggestProgressText.textContent = message
                            ? `${completed} / ${total}: ${message}`
                            : `Processing: ${completed} / ${total} (${pct}%)`;
                    }
                    
                    // Merge progressive suggestions
                    state.folderSuggestions = data.suggestions || {};
                    renderFileList(); // updates tags badge dynamically
                    // The open photo's box, hidden or a line, says how far the run has got until its own
                    // suggestions come; chips shown are left (a redraw under the pointer would close a face popup).
                    if (state.activePhotoPath && (suggestionsSection.classList.contains('hidden')
                        || suggestionsSection.querySelector('.suggestions-note'))) {
                        renderSuggestionsPanel(state.activePhotoPath);
                    }
                    updateSelectedThumbnailsCount();
                    saveToLocalStorageCache();
                } 
                else if (data.status === 'completed') {
                    clearInterval(state.progressTimer);
                    suggestProgressContainer.classList.add('hidden');
                    
                    state.folderSuggestions = data.suggestions || {};
                    updateFolderAutoApplyState();
                    
                    renderFileList();
                    // The selection panel shows suggestions too, and nothing
                    // refreshed it when they arrived. They appeared on the next
                    // unrelated click instead, which read as though that click
                    // had taken tags off the photos.
                    updateSelectedThumbnailsCount();
                    saveToLocalStorageCache();
                    
                    updateSuggestButtonState();
                    
                    // If active photo selected, refresh suggestions pane
                    if (state.activePhotoPath) {
                        renderSuggestionsPanel(state.activePhotoPath);
                    }

                    sayWhereTheyAre(data);
                }
                else {
                    // 'idle' (never run), 'not_started', 'error', or anything unexpected:
                    // stop polling rather than spinning on a status we cannot advance.
                    clearInterval(state.progressTimer);
                    suggestProgressContainer.classList.add('hidden');
                    updateSuggestButtonState();
                    // The box's waiting line goes: the run ended without this photo's suggestions.
                    if (state.activePhotoPath) renderSuggestionsPanel(state.activePhotoPath);
                    if (data.status === 'cancelled') {
                        setStatus('ready', 'Suggest was cancelled; what it suggested before is kept.', { transient: false });
                    }
                    if (data.status === 'error') {
                        // The server's sentence: another library's run holding other models, a folder with no photo.
                        setStatus('error', data.message || 'Suggest failed', { transient: false });
                    }
                }
            })
            .catch(err => {
                console.error("Error polling suggestions progress:", err);
            });
    }

    // Query once immediately, then poll
    queryProgress();
    timer = state.progressTimer = setInterval(queryProgress, 1500);
}

/**
 * A finished run's closing line. In a folder the library does not hold the run kept what it found
 * in memory (`in_memory`), and the line says nothing was added; what the library had too little of
 * to compare with, and the photos that could not be analysed, are in `notes`.
 */
function sayWhereTheyAre(data) {
    const notes = Array.isArray(data.notes) ? data.notes : [];
    if (!data.in_memory) {
        if (notes.length) {
            setStatus('ready', notes.join(' '), { transient: false });
        } else if (statusText.textContent === SUGGESTING) {
            // Only a run's own "Suggesting..." is taken back: a scan's poll of a folder with none kept ends here too, and
            // the sentence on the line then (an Apply All's, said again as its scan lands) is the newer one (#4058, #4179).
            statusDot.className = 'status-indicator-dot';
            statusText.textContent = 'Ready';
        }
        return;
    }
    const name = libraryName();
    setStatus('ready', [`Analysed against ${name}; nothing was added to ${name}.`, ...notes].join(' '),
        { transient: false });
}

/**
 * The line the box shows for a photo with nothing to offer yet (owner, 2026-11-05): while the folder's run waits or
 * is under way, the server's own line, else its count; after it, a photo the run could not read says why. Otherwise
 * none, and the box stays hidden as it was: a photo never analysed with no run says nothing.
 */
function suggestionsNote(sugg) {
    const run = state.suggestRun;
    if (run && (run.status === 'preparing' || run.status === 'running')) {
        return run.message || (run.total ? `Suggesting... ${run.completed} / ${run.total}` : 'Suggesting...');
    }
    if (sugg && sugg.error) {
        return `This photo could not be analysed: ${sugg.error}. Start Photo Analysis again to retry.`;
    }
    return null;
}

/** The label the Actions menu gives Suggest's item (index.html), the one words and the hint's button both use. */
const START_ANALYSIS = 'Start Photo Analysis';

/**
 * A photo never analysed, where Suggest can be started from this page (#5388): the run of the folder is known (its
 * status came back) and is not going, this photo has no entry, and verbs.js offers Suggest to this person here. Before
 * the status is known the box says nothing, so a photo that has suggestions never shows the hint first.
 */
function neverAnalysed(sugg) {
    const run = state.suggestRun;
    return !sugg && Boolean(run) && !suggestGoes() && offered('suggest').offer === ON && !btnSuggestTags.disabled;
}

/** The box holding only a line of words, as the faces' strip does while it loads (photo.js); null puts the lists back. */
function sayAboutSuggestions(words, withStart = false) {
    let note = suggestionsSection.querySelector('.suggestions-note');
    if (words && !note) {
        note = document.createElement('div');
        note.className = 'suggestions-note';
        note.setAttribute('role', 'status');
        suggestionsSection.appendChild(note);
    }
    if (note && !words) note.remove();
    else if (note) {
        note.textContent = words;
        if (withStart) {
            const start = document.createElement('button');
            start.type = 'button';
            start.className = 'btn btn-secondary btn-sm suggestions-start';
            start.textContent = START_ANALYSIS;
            start.addEventListener('click', startSuggestions);
            note.append(' ', start);
        }
    }
    suggestionsSection.querySelector('.suggestions-content').classList.toggle('hidden', Boolean(words));
    btnApplyAllSingleSugg.classList.toggle('hidden', Boolean(words));
}

// Render suggestions box in right pane for active photo
export function renderSuggestionsPanel(photoPath) {
    const sugg = state.folderSuggestions[photoPath];
    let note = !sugg || sugg.error ? suggestionsNote(sugg) : null;
    const hint = !note && neverAnalysed(sugg);
    if (hint) note = 'No suggestions yet. Start them from Actions > ' + START_ANALYSIS + ':';
    sayAboutSuggestions(note, hint);
    if (note || !sugg) {
        suggestionsSection.classList.toggle('hidden', !note);
        return;
    }

    suggestionsSection.classList.remove('hidden');

    // Configure Title Wand
    if (sugg.title) {
        btnSuggestTitleWand.disabled = false;
        btnSuggestTitleWand.title = `Suggested Title: "${sugg.title}"`;
        btnSuggestTitleWand.setAttribute('data-suggested-title', sugg.title);
    } else {
        btnSuggestTitleWand.disabled = true;
        btnSuggestTitleWand.title = "No AI title suggested";
        btnSuggestTitleWand.removeAttribute('data-suggested-title');
    }

    // Only what is not already on the photo.
    //
    // This listed every suggestion the analysis produced, applied or not, so after
    // Apply All the box sat there repeating the tags it had just written back at
    // you. A suggestion you have taken is not a suggestion; it is a tag, and it is
    // already shown as one a few inches above.
    const record = state.folderPhotos.find(p => p.path === photoPath);
    const photo = record && { tags: record.tags || [] };
    const outstanding = (list, key) =>
        (list || []).filter(item => !photoAlreadyHas(photo, item[key], namesAPerson, state.people));

    // A name two people have is offered as one chip for each (replacing the question "which folder?"), and what is already on
    // the photo is taken out after that, so the Sam the photo has is not offered and the other Sam is.
    const people = personChips(sugg.people).filter(item => !suggestedPersonOnPhoto(photo, item));
    const tags = outstanding(sugg.tags, 'tag');

    // Nothing left to act on: the box would be a heading over two empty lists.
    if (people.length === 0 && tags.length === 0 && !sugg.title) {
        suggestionsSection.classList.add('hidden');
        return;
    }

    function fill(container, items, key, isPerson) {
        container.innerHTML = '';
        const group = container.closest('.suggestion-item');
        // Hide the half that has nothing rather than label an empty row.
        if (group) group.classList.toggle('hidden', items.length === 0);
        // Ranked by how sure the analysis was, the most sure first; the alphabet breaks a tie.
        const shownOf = item => (isPerson ? personLabelOf(item, key) : item[key]);
        sortedTags(items, shownOf, { rank: item => item.score }).forEach(item => {
            const name = item[key];
            const shown = shownOf(item);
            const pct = Math.round((item.score || 0) * 100);
            const chip = document.createElement('span');
            chip.className = 'suggestion-chip';
            chip.style.cursor = 'pointer';
            chip.textContent = pct ? `${shown} · ${pct}%` : shown;
            // A person a clip's frames showed says in how many of those looked at (the suggester's `frames`).
            const seenIn = isPerson && item.frames ? `Seen in ${item.frames.seen} of ${item.frames.of} frames. ` : '';
            chip.title = `${seenIn}Click to add ${shown} to this photo.`;
            // A person's chip shows their faces on focus as on hover.
            if (isPerson) attachPersonFaces(chip, item.person);
            chip.addEventListener('click', () => applySuggestedTagDirect(name, isPerson, photoPath));
            container.appendChild(pressable(chip));
        });
    }

    fill(suggestedPeopleContainer, people, 'name', true);
    fill(suggestedTagsContainer, tags, 'tag', false);
}

/**
 * The people a run suggested, a name that two people have as one suggestion for each of them (the tag of each as its `name`, so a
 * click writes exactly that person). A suggestion that names one person, or whose people the page has not read, stays as it is.
 */
/**
 * Is a suggested person on the photo already? When one of its keywords is them, by the id of their node; a name two people have
 * is on it when either is (Apply All asks nothing of that photo either). A keyword only spelled like them names nobody (#1394).
 */
function suggestedPersonOnPhoto(photo, item) {
    const person = item.person || state.people.ofText(item.name);
    const candidates = person ? [person] : state.people.called(item.name);
    return candidates.some(each => photoAlreadyHas(photo, each.tag, namesAPerson, state.people));
}

export function personChips(list) {
    const chips = [];
    for (const item of list || []) {
        const person = item.person || state.people.ofTag(item.name);
        const called = person ? [] : state.people.called(item.name);
        if (called.length > 1) called.forEach(each => chips.push({ ...item, name: each.tag, person: each }));
        else chips.push(item);
    }
    return chips;
}

/**
 * Add a suggested tag or person to the open photo, as the tag they are filed under.
 *
 * This used to reduce whatever it was given to its leaf and write that. For a
 * keyword it threw away the level the taxonomy had just resolved; for a person it
 * wrote the bare name that the keyword convention does not allow, beside the
 * "People/<name>" the photo was already carrying. Clicking a face TagPup had
 * matched therefore added that person a second time, in the wrong form.
 *
 * Suggestions arrive as leaf names, so the name is resolved to its taxonomy path
 * first. The modal only appears where the name is genuinely ambiguous, which for a
 * recognised face means never: they are in the taxonomy already.
 */
export function applySuggestedTagDirect(tagName, isPerson, forPath = state.activePhotoPath) {
    return applySuggestedTagsDirect([tagName], isPerson, forPath);
}

/**
 * The tags of `tagNames` the open photo does not hold yet, added in one write of the file (Add all names each face of
 * the photo, and puts their people on it: one save, not one per person).
 */
export function applySuggestedTagsDirect(tagNames, isPerson, forPath = state.activePhotoPath) {
    // A chip or face card belongs to the photo it was drawn for. One left over
    // from another photo must not write that photo's suggestion to this one.
    const path = state.activePhotoPath;
    if (!path || forPath !== path) return;
    const photo = state.folderPhotos.find(p => p.path === path);
    if (!photo) return;

    return queueWriteOf(path, async (entry) => {
        const added = [];
        let had = null;
        for (const tagName of tagNames) {
            const resolved = await resolveTagOrPerson(tagName, isPerson);
            if (!resolved || added.includes(resolved)) continue;
            if (photoAlreadyHas(photo, resolved, namesAPerson, state.people)) had = resolved;
            else added.push(resolved);
        }
        // Say so rather than doing nothing. A click that silently no-ops reads as
        // a broken button, which is how this was reported.
        if (added.length === 0) {
            if (had) setStatus('ready', `${leafOf(had)} is already on this photo`);
            return true;
        }
        const updatedTags = [...(photo.tags || []), ...added];

        setStatus('busy', 'Saving...');
        let saved;
        try {
            saved = await postOrSendAgain(photo, { tags: updatedTags }, onThisPage(entry));
        } catch (err) {
            console.error(err);
            setStatus('error', 'Error');
            tellOwner("Error adding suggested tag: " + err.message);
            return false;
        }
        photo.tags = updatedTags;      // everyone in it the record took from the reply (photo-write.js takeStamp)
        recordsWritten([photo]);
        // The suggestion has been taken, so it is no longer a suggestion.
        redrawIfShowing(photo, saved);
        setStatus('ready', saidOfSave(saved, 'Ready', 'Saved'));
        return true;
    });
}

export function applySuggestedTitle() {
    const path = state.activePhotoPath;
    if (!path) return;
    const photo = state.folderPhotos.find(p => p.path === path);
    const sugg = state.folderSuggestions[path];
    if (!photo || !sugg || !sugg.title) return;

    inputPhotoTitle.value = sugg.title;
    saveSingleTitle();
}

export async function applyAllSingleSuggestions() {
    const path = state.activePhotoPath;
    if (!path) return;
    const photo = state.folderPhotos.find(p => p.path === path);
    const sugg = state.folderSuggestions[path];
    if (!photo || !sugg) return;

    return queueWriteOf(path, async (entry) => {
        // Resolve each suggestion to the tag it is filed under before writing it,
        // and skip anyone the photo already names -- as it is now, after whatever
        // was queued ahead. Applying the list raw wrote bare leaves.
        const wanted = [
            ...(sugg.tags || []).map(t => ({ name: t.tag, isPerson: false })),
            ...(sugg.people || []).map(p => ({ name: p.name, isPerson: true })),
        ];
        const resolvedSuggestions = [];
        for (const item of wanted) {
            const resolved = await resolveTagOrPerson(item.name, item.isPerson);
            if (!resolved) continue;
            if (photoAlreadyHas(photo, resolved, namesAPerson, state.people)) continue;
            if (resolvedSuggestions.includes(resolved)) continue;
            resolvedSuggestions.push(resolved);
        }
        if (resolvedSuggestions.length === 0) return true;

        // The suggested title is not applied automatically.
        const updatedTags = Array.from(new Set([...(photo.tags || []), ...resolvedSuggestions]));

        setStatus('busy', 'Saving...');
        let saved;
        try {
            saved = await postOrSendAgain(photo, { tags: updatedTags }, onThisPage(entry));
        } catch (err) {
            console.error(err);
            setStatus('error', 'Error');
            tellOwner("Error applying all suggestions: " + err.message);
            return false;
        }
        photo.tags = updatedTags;      // everyone in it the record took from the reply (photo-write.js takeStamp)
        recordsWritten([photo]);
        redrawIfShowing(photo, saved);
        setStatus('ready', saidOfSave(saved, 'Ready', 'Saved'));
        return true;
    });
}

/**
 * Apply All of the selection's suggestions, from its button: held from the click to the write's answer (dialog.js holdWhileAsked:
 * a second click, or Enter, while it is asked or written asks and sends nothing).
 */
export function applyFolderSuggestionsLevel() {
    return holdWhileAsked(btnFolderAutoApply, applySelectionSuggestions);
}

async function applySelectionSuggestions() {
    const folder = state.scannedFolder;
    if (!folder || state.selectedThumbnails.length === 0) return;
    // The scope asked about, read at the click: the folder and the photos selected. It is what is sent on a yes, whatever is
    // selected or open by the answer; it waits in the photo write queue (edits.js) behind every write clicked before it, as a
    // bulk tag write does (selection.js).
    const targets = state.selectedThumbnails.slice();

    // Say what will be written, and to how many photos that already carry work,
    // before writing it. The common mistake is not misreading the button -- it is
    // having the wrong selection, and a count of photos alone does not surface
    // that. This is the last point at which it costs nothing. Suggest offers a clip its tags as a photo its own: the
    // count is of both, as Smart Rename's (#2565).
    const records = selectedRecords();
    const alreadyTagged = records.filter(isPhotoTagged).length;
    const scope = [
        `Auto-apply AI suggestions to the ${countSaid(records)} selected?`,
        '',
        alreadyTagged
            ? `${alreadyTagged} of them already have tags. Suggestions are added to what is there; nothing is removed.`
            : 'None of them are tagged yet.',
        '',
        'This writes keywords into the files. Undo (Ctrl+Z) or History takes it back, except for photos of a folder '
            + 'this library does not hold: those are written to their files only.',
    ].join('\n');
    if (!(await askYes(scope, { title: 'Apply All suggestions', yes: 'Apply' }))) return;
    // Under the question the page may have forgotten them: another folder opened (forgetFolderSuggestions), or what a Suggest
    // that only looked found let go by the server (suggestionsLetGo). Then nothing is sent. A run that ended, or started
    // again, meanwhile left the page what the server holds now: applied if it holds any of the photos asked about.
    if (!targets.some(path => suggested(state.folderSuggestions[path]))) {
        setStatus('error', `Nothing applied: the suggestions of ${baseName(folder)} were let go while Apply All asked`,
            { transient: false });
        return;
    }
    return queueApplyAll(folder, targets, []);
}

/**
 * One Apply All of `targets`, in the write queue. `earlier`: when this is the Retry of an attempt that failed part-way,
 * the journal changes of the photos the attempts before wrote. Kept on the failed entry (`changesSoFar`), so that Undo
 * takes back every attempt: the Retry does not write again the photos the first attempt wrote, and its change alone
 * would leave those without a way back (findings #879).
 */
function queueApplyAll(folder, targets, earlier) {
    return queuePhotoWrite(() => targets, (entry) => {
        const label = `auto-apply to ${targets.length} photo(s)`;
        entry.changesSoFar = earlier;
        setStatus('busy', `Applying suggestions to ${targets.length} photo(s)...`);
        return api.json('/api/folder/auto-apply', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                folder_path: folder,
                // Everything the panel is showing: the server applies what was offered, with no floor. A button
                // called Apply All that applied 141 of 153 suggestions and left 12 on screen read as a failure.
                photo_paths: targets
            })
        })
        .then(data => {
            const wrote = Object.keys(data.written || {}).length;
            if (!data.success) {
                // Stopped part-way: the reply names the change of the photos it wrote, and Undo takes it back (findings
                // #391). One that wrote none leaves the operation before it to Ctrl+Z.
                entry.changesSoFar = recordUndo(label, { change: data.change, wrote, earlier });
                entry.error = Number.isInteger(data.change) ? `${data.error} (${wrote} written: Ctrl+Z takes them back)` : data.error;
                throw new Error(data.error);
            }
            recordUndo(label, { change: data.change, wrote, earlier });
            // What the server wrote, not what was asked: with a run in progress it applies the run's own, newer set (#4192).
            const differs = wrote !== targets.length
                ? ` (${targets.length.toLocaleString()} ${targets.length === 1 ? 'was' : 'were'} asked)` : '';
            const ended = `Suggestions applied to ${wrote.toLocaleString()} photo(s)` + differs + undoSaid(data.change, data.file_only);
            setStatus('ready', ended);
            // The reply names no stamps: every scan kept holding them is forgotten, and the folder read again.
            photosGone(targets);
            scanFolderSaying(folder, 'ready', ended);
            return true;
        })
        .catch(async err => {
            console.error(err);
            // What a Suggest that only looked found is kept in the server's memory for a while: gone, nothing
            // was written, and it is said so rather than shown as a failure of the write.
            if (state.suggestionsInMemory && /No suggestions found/.test(err.message || '')) {
                suggestionsLetGo();
                entry.error = 'The analysis was let go';
                return false;
            }
            // Some photos may have been written before the one that failed: the
            // folder is read again, so the page's records say what the files hold, and every scan kept of them forgotten.
            photosGone(targets);
            scanFolderSaying(folder, 'error', 'Applying suggestions failed');
            // A failure that would otherwise pass unnoticed still earns a modal.
            setStatus('error', 'Applying suggestions failed', { transient: false });
            entry.error = entry.error || err.message;
            tellOwner("Error applying suggestions: " + err.message);
            return false;
        });
    }, `Apply All suggestions (${targets.length} photos)`, (failed) => queueApplyAll(folder, targets, failed.changesSoFar || []));
}

/** Apply All's button: on where verbs.js's table offers it, while a photo selected has a suggestion it does not carry yet. */
export function updateFolderAutoApplyState() {
    const { offer, why } = offered('autoApply');
    btnFolderAutoApply.title = offer === ON ? '' : why;
    btnFolderAutoApply.disabled = offer !== ON || !state.scannedFolder || !state.selectedThumbnails.some(somethingToApply);
}

/**
 * Does the folder's run suggest for the photo at `path` something it does not carry: a keyword it lacks, or a person its
 * keywords are not (by id, suggestedPersonOnPhoto) and it does not list?
 */
function somethingToApply(path) {
    const sugg = state.folderSuggestions[path];
    const photo = sugg && state.folderPhotos.find(p => p.path === path);
    if (!photo) return false;
    const currentTags = photo.tags || [];
    return (sugg.tags || []).some(t => !currentTags.includes(t.tag))
        || (sugg.people || []).some(p => !suggestedPersonOnPhoto(photo, p)
            && !peopleListHas(photo.people || [], leafOf(p.name), state.people));
}
