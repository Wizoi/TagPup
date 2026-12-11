// TagPup's page: which library the page works in, whether it holds the folder open, and
// asking before a folder it does not hold is added to it.
//
// With ridge-track selected, the owner opened a folder another library held, on a network
// share outside ridge-track's root folders; Suggest made rows for its photos in ridge-track
// without asking, and the folder was ridge-track's from then on (2026-09-28). Now opening a
// folder adds nothing (docs/plans/workbench-cut-1-tree-lists-the-disk.md): one the library
// holds photos in none or only some of the folders of is looked at ("just looking"), and the
// head says so with Add to ridge-track, which asks first: "Add this folder to ridge-track?", with
// how many photos it holds and whether it is outside the library's root folders. It names
// only this library: no other library is opened or mentioned. Add adds it (POST /api/folder/add);
// Not now leaves it looked at, its files edited (below) without adding it.
//
// Just look is not read-only (2026-10-02): "that should still let me change captions on
// photos, do smart renames, and add/update tags if it does not go into an index". Captions,
// tags, Smart Rename, rotating, deleting and the date changes write the photo FILES and
// nothing of the library's (tagpup.services.file_only); the server decides, photo by photo,
// by whether the library holds the photo's folder -- never by this page.
//
// Suggest works there too (2026-10-03: "do the photo analysis and get the suggestions from the
// index -- but we just do not want to add it to the index"). The server analyses the photos
// against what the library holds, keeps what it finds in memory, and adds nothing to the
// library; applying what it offered (Apply All, a suggestion's chip, carry-forward) writes the
// files only. What stays held back here is what needs a row of the library's: naming faces.
import { api, libraryIn } from './common/api.js';
import { can } from './common/me.js';
import { samePath } from './common/paths.js';
import { holdFocus, releaseFocus, tellOwner } from './common/dialog.js';
import { jobsChanged } from './common/job-line.js';
import { upper } from './hooks.js';
import { redrawFaceBoxes } from './face-boxes.js';
import { state } from './state.js';
import { libraryName } from './looking.js';
import { addOffer, heldBack } from './verbs.js';
import {
    addFolderFacts, addFolderLibrary, addFolderModal, addFolderPath, addFolderTitle,
    btnAddFolder, btnAddOpenFolder, btnJustLook, libraryStripStatus
} from './elements.js';
import { setStatus } from './status.js';
import { updateSuggestButtonState } from './suggestions.js';
import { paintDeleteSelection } from './bulk-run.js';

/**
 * Ask what the library holds of the folder just opened. Whether it is the library's is the reply's `mark`, the Folders tab's
 * word for it (tagpup.services.folder_marks): one not the library's (disk_only) that holds none of the library's photos under
 * it either is looked at, and the head offers Add. A folder the library holds most of -- held with a new subfolder copied in
 * (new_files), or a year folder holding no photo itself above held ones (disk_only, photos_held) -- is the library's to work
 * in, never "Not in" it (#4049); so is one being indexed (queued, indexing). An answer that could not check (a share away, a
 * walk too long) is kept for the head to say why. `path` null forgets the folder.
 */
export function checkFolderMembership(path) {
    // The same folder asked again (a Refresh) keeps its reply until a new one replaces it (#4127).
    const known = state.folderMembership;
    if (!path || !known || !known.folder || !samePath(known.folder, path)) state.folderMembership = null;
    if (!path) {
        state.justLooking = null;
        applyJustLooking();
        return Promise.resolve(null);
    }
    if (state.justLooking && !samePath(state.justLooking, path)) state.justLooking = null;
    applyJustLooking();
    return api.fetch(`/api/folder/membership?path=${encodeURIComponent(path)}`)
        .then(res => (res && res.ok ? res.json() : null))
        .then(found => {
            if (!state.scannedFolder || !samePath(path, state.scannedFolder)) return null;   // another folder since
            if (!found || typeof found !== 'object' || Array.isArray(found)) return null;
            state.folderMembership = found;
            state.justLooking = found.mark === 'disk_only' && !(found.photos_held > 0) ? path : null;
            applyJustLooking();
            return found;
        })
        .catch(err => {
            console.error('Error asking what the library holds of the folder:', err);
            return null;
        });
}

function fact(text, className) {
    const item = document.createElement('li');
    item.textContent = text;
    if (className) item.className = className;
    addFolderFacts.appendChild(item);
}

function plural(count, one, many) {
    return `${count} ${count === 1 ? one : many}`;
}

/** "Add this folder to ridge-track?", with what it holds. */
export function askToAdd(found) {
    if (!can('admin')) return;   // adding a folder is the admin's: nobody else is asked (web/common/me.js)
    const name = libraryName();
    const held = found.photos_held || 0;
    addFolderTitle.textContent = '';
    addFolderTitle.appendChild(document.createTextNode(held ? 'Add the rest of this folder to ' : 'Add this folder to '));
    addFolderLibrary.textContent = name;
    addFolderTitle.appendChild(addFolderLibrary);
    addFolderTitle.appendChild(document.createTextNode('?'));
    addFolderPath.textContent = found.folder || state.scannedFolder || state.moves.addFor || '';
    addFolderPath.title = addFolderPath.textContent;

    addFolderFacts.textContent = '';
    if (held) {
        fact(`${name} holds ${held} of its ${plural(found.photos || 0, 'photo', 'photos')}; `
            + `${plural(found.photos_not_held, 'photo', 'photos')} in `
            + `${plural(found.folders_not_held || 1, 'folder', 'folders')} it does not hold would be added.`);
    } else {
        fact(`${plural(found.photos || 0, 'photo', 'photos')}, none of them in ${name}.`);
    }
    // Which of the library's roots holds it, and whether that is a warning, as the server says
    // (tagpup.services.roots.placer: under none, or over another root's place).
    if (found.root_said) fact(`This folder is ${found.root_said}.`, found.root_warns ? 'add-folder-warning' : 'add-folder-note');
    if (found.photos_ignored > 0) {
        fact(`${plural(found.photos_ignored, 'photo', 'photos')} in folders ${name} ignores stay out.`,
            'add-folder-note');
    }
    if (found.ignored) {
        fact(`${name}'s settings ignore this folder; adding it keeps it in step all the same.`, 'add-folder-warning');
    }
    fact('Adding it gives each photo a place in the library, indexes it, and keeps it in step from then on. '
        + 'Not now leaves it as it is.', 'add-folder-note');

    btnAddFolder.textContent = `Add to ${name}`;
    addFolderModal.classList.add('active');
    // Escape is Not now, never Add.
    holdFocus(addFolderModal, { cancel: closeDialog, focus: btnJustLook });
}

/**
 * The head's one Add to <library> (verbs.js addOffer): the question, with what the library holds of the folder -- the folder
 * open, or a view's folder the disk holds photos of the library does not.
 */
export function addOpenFolder() {
    const offer = addOffer();
    if (!offer) return;
    state.moves.addFor = offer.inView ? offer.folder : null;
    askToAdd({ ...offer.found, folder: offer.folder });
}

function closeDialog() {
    addFolderModal.classList.remove('active');
    releaseFocus(addFolderModal);
}

/** Show, or stop showing, that the folder is only being looked at: in the head (library-view.js), and what it holds back. */
export function applyJustLooking() {
    upper.libraryChanged();     // the head, and what each verb offers (verbs.js paintVerbs)
    updateSuggestButtonState();
    paintDeleteSelection();   // the selection's Delete is inert while just looking: no row to delete by
    redrawFaceBoxes();      // faces are not boxed in a folder the library does not hold
}

/** Add the open folder to the library, as the person asked: POST /api/folder/add. */
export function addFolderToLibrary() {
    // From a library view the folder is the one its offer named; from a folder, the folder that is open.
    const inView = Boolean(state.library);
    const folder = inView ? state.moves.addFor : state.scannedFolder;
    if (!folder) return Promise.resolve(null);
    const name = libraryName();
    closeDialog();
    setStatus('busy', `Adding the folder to ${name}...`);
    return api.fetch('/api/folder/add', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ folder_path: folder }),
    })
        .then(res => res.json().then(data => ({ ok: res.ok, data })))
        .then(({ ok, data }) => {
            if (!ok || !data || !data.success) throw new Error((data && data.error) || 'Adding the folder failed');
            state.justLooking = null;
            if (inView) {
                state.moves.addFor = null;
                upper.addedFromView(folder);
                return data;
            }
            if (state.folderMembership) {
                state.folderMembership = {
                    ...state.folderMembership,
                    photos_not_held: 0, folders_not_held: 0, first_not_held: null, suggest_looks: false,
                };
            }
            applyJustLooking();
            // A folder on the library's ignored list was taken off it to be added (libraries.add): say so.
            setStatus('ready', data.note ? `Added to ${name}: ${data.note} Indexing it now.`
                : `Added to ${name}; indexing it now.`);
            jobsChanged();   // the header's line asks what runs at once: its answer is followed (suggestions.js)
            return data;
        })
        .catch(async err => {
            console.error(err);
            setStatus('error', 'Error', { transient: false });
            await tellOwner(`Could not add the folder to ${name}: ${err.message}`);
            return null;
        });
}

function stop(event) {
    event.preventDefault();
    event.stopImmediatePropagation();
    // The head's sentence says why.
    libraryStripStatus.classList.remove('just-looking-flash');
    void libraryStripStatus.offsetWidth;
    libraryStripStatus.classList.add('just-looking-flash');
}

/**
 * The dialog's buttons, the header's name, and the guard that holds a click on a control whose verb is not on where the page
 * stands (verbs.js heldBack: naming a face in a folder the library does not hold): on the window, capturing, so it hears a
 * click before any feature's own listener on the document does.
 */
export function wireMembership() {
    btnAddFolder.addEventListener('click', addFolderToLibrary);
    btnAddOpenFolder.addEventListener('click', addOpenFolder);
    btnJustLook.addEventListener('click', closeDialog);
    window.addEventListener('click', (e) => {
        if (heldBack(e.target)) stop(e);
    }, true);
}
