// TagPup's page: Smart Rename and Shift Date Taken. Smart Rename of the selection, a folder's by its paths or a view's as
// selected.js sends it (one folder's photos at a time: verbs.js, the server); where each is offered is verbs.js's table. A
// shift is a bulk edit (bulk-edit.js shiftDateTaken; docs/plans/workbench-cut-2-every-verb.md): a folder's photos by path, a
// view's selection with the camera chosen from the tally's `cameras`.
import { api } from './common/api.js';
import { askYes, holdWhileAsked, tellOwner } from './common/dialog.js';
import { ruleProblem } from './common/validate.js';
import { isUnder, renamedBy, samePath } from './common/paths.js';
import { state } from './state.js';
import {
    btnApplyRename, btnToggleRename, btnToggleTimeshift, renameGroupingInput, renamePanel,
    statusDot, statusText, thumbnailsGrid, timeshiftCameraSelect, timeshiftMinutesInput,
    timeshiftPanel
} from './elements.js';
import { flagField, setStatus } from './status.js';
import { photosGone, recordsWritten } from './cache.js';
import { updatePeopleDatalist, updateTagsDatalist } from './tags.js';
import { countSaid, renderFileList, scanFolder } from './folder.js';
import { renderThumbnails } from './grid.js';
import { updateSelectedThumbnailsCount } from './selection.js';
import { clearIdSelection, clearSelection, overBulkLimit, selectedRecords, selectionCount, selectionKinds, selectionRequest } from './selected.js';
import { itemsOf, renameQuestion } from './bulk-words.js';
import { upper } from './hooks.js';
import { whereWritten } from './write-queue.js';
import { photosMoved, photosRenamed } from './edits.js';
import { showPhotoPath } from './photo-path.js';
import { openPhotoReadAgain, openViewReadAgain } from './bulk-run.js';
import { isVideo } from './media.js';
import { isJustLooking } from './looking.js';
import { shiftDateTaken } from './bulk-edit.js';
import { ON, offered } from './verbs.js';

/**
 * Why a Smart Rename grouping cannot be used, or null if it can: the server's rule
 * (the "grouping" kind of tagpup/core/validation.py), which Smart Rename refuses by.
 * " - " separates the parts of a photo's name, and editing a title later finds
 * the photo's number by splitting the name there.
 */
export function groupingProblem(grouping) {
    return ruleProblem('grouping', grouping);
}

export function wireRenameAndTimeShift() {
    btnToggleTimeshift.addEventListener('click', () => {
        timeshiftPanel.classList.toggle('hidden');
        btnToggleTimeshift.classList.toggle('active');
        updateCameraHighlights();
    });
    timeshiftCameraSelect.addEventListener('change', updateCameraHighlights);
    
    btnToggleRename.addEventListener('click', () => {
        renamePanel.classList.toggle('hidden');
        btnToggleRename.classList.toggle('active');
        if (!renamePanel.classList.contains('hidden')) {
            renameGroupingInput.focus();
        }
    });

    // Held from the click to the reply (web/common/dialog.js holdWhileAsked): a second click, or Enter, on Apply while its question
    // is open or while the rename is out asks nothing and sends nothing.
    btnApplyRename.addEventListener('click', () => holdWhileAsked(btnApplyRename, applyRename));
}

/**
 * Smart Rename of the selection, from Apply: the grouping and the selection read at the click (renameAsked: what is asked is what
 * is sent, whatever folder or view is open by the answer), TagPup's own question, and only on its yes the request, whose reply is
 * taken in the arm of where it was asked (renameTaken). A refusal after the answer (busy, a clip, two folders, a share away) is
 * said; the selection and the view stay. Resolves once the reply is taken, or nothing was sent.
 */
async function applyRename() {
    const grouping = renameGroupingInput.value.trim();
    const groupingRefused = groupingProblem(grouping);
    if (groupingRefused) {
        flagField(renameGroupingInput, groupingRefused);
        return;
    }
    const asked = renameAsked();
    if (!asked) return;
    if (!(await askYes(renameQuestion(asked.said), { yes: 'Rename' }))) return;

    statusDot.className = 'status-indicator-dot busy';
    statusText.textContent = 'Smart renaming...';
    btnApplyRename.disabled = true;
    try {
        const res = await api.fetch('/api/folder/rename-photos', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ selection: asked.selection, grouping })
        });
        const data = await res.json();
        // What the reply names as renamed is taken however it ended: all of it, or the photos renamed before it stopped (a
        // 500 part-way). A refusal (400: two folders, too many; 409: busy) names none: the selection and the view stay.
        renameTaken(data.updated_paths || {}, data.updated_photos, asked);
        if (!res.ok) throw new Error(data.error || 'Rename failed');
        // What moved, by the server's account -- not the selection, which is cleared by then, so this said 0.
        const took = Object.entries(data.updated_paths || {});
        const renamedCount = took.filter(([from, to]) => !samePath(from, to)).length;
        renameGroupingInput.value = '';
        renamePanel.classList.add('hidden');
        btnToggleRename.classList.remove('active');
        // `updated_paths` names every photo the server took, those already so named too: a Select all resolved at the request
        // took more than the question named when photos came into the view meanwhile (as the bulk edit says it, bulk-run.js).
        const wider = asked.selection.source && took.length > asked.count
            ? `. TagPup took ${took.length.toLocaleString()} but ${asked.said} ${asked.count === 1 ? 'was' : 'were'} selected: `
                + `${(took.length - asked.count).toLocaleString()} more came into this view since it was read.` : '';
        setStatus('ready', `Renamed ${renamedCount} photo(s)` + wider + whereWritten(data));
    } catch (err) {
        console.error(err);
        setStatus('error', 'Smart rename failed', { transient: false });
        btnApplyRename.disabled = false;
        tellOwner('Error during smart rename: ' + err.message);
    }
}

/**
 * What a Smart Rename is asked of, read before the question (what is asked is what is sent): {selection, said, view, folder},
 * or null, the owner told why. A view's selection as selected.js sends it (a limit said, nothing asked; the server refuses
 * more than it takes); a folder's by its paths. `view` (the library view open, or null) and `folder` are where it was asked:
 * its reply redraws them only while they are still the ones open (renameTaken).
 */
function renameAsked() {
    const view = state.library;
    const folder = state.scannedFolder;
    const count = selectionCount();
    if (count === 0) {
        setStatus('error', 'Select some photos first \u2014 nothing is selected', { transient: false });
        return null;
    }
    if (view) {
        const request = selectionRequest();
        if (!request.ok) {
            tellOwner(request.sentence);
            return null;
        }
        return { selection: request.body, said: itemsOf(count, selectionKinds()), count, view, folder };
    }
    const over = overBulkLimit(count);
    if (over) {
        tellOwner(over);
        return null;
    }
    return { selection: { paths: state.selectedThumbnails.slice() }, said: countSaid(selectedRecords()), view, folder };
}

/**
 * What a Smart Rename's reply names as renamed, `renames` (its `updated_paths`, {path sent: path now}: all of it, or the
 * photos renamed before it stopped) with a folder's `records` (`updated_photos`), taken by the page in the arm of where it
 * was asked (`asked`, renameAsked's); a reply naming none (a refusal) changes nothing. The one place the reply is taken.
 */
function renameTaken(renames, records, asked) {
    if (!Object.keys(renames).length) return;
    if (asked.view) viewRenamed(renames, asked.view);
    else if (Array.isArray(records)) folderRenamed(records, renames, asked.folder);
}

/**
 * A view's photos renamed. Its reply holds no records: the scans this browser keeps of their folders, with the names and the
 * stamps of before (the first rename writes each file its old name: photos.preserve_names), are forgotten, and scanned afresh
 * when opened (cache.js photosGone); what the page keeps by their paths, its records and the open photo follow them to their
 * new names (edits.js photosMoved), whatever is open now: moved first, forgotten after, as photosMoved keeps the open folder's
 * scan again. The view, while it is still the one open, has its selection cleared, its order read again (library-view.js
 * photosDeleted) and its open photo read again (bulk-run.js openPhotoReadAgain). Answered after the owner went to a folder
 * holding a photo renamed, the folder is read again (its records carry the stamps of before); in another view, its open
 * photo is read again by its id.
 */
function viewRenamed(renames, view) {
    const paths = Object.keys(renames);
    photosMoved(renames);
    photosGone(paths);
    if (view !== state.library) {
        const folder = state.library ? null : state.scannedFolder;
        if (folder && paths.some(path => isUnder(path, folder))) scanFolder(true, { keepTyped: true, path: folder });
        else if (state.library) openViewReadAgain();
        else openPhotoReadAgain();
        return;
    }
    clearIdSelection();
    upper.photosDeleted();
    openPhotoReadAgain();
}

/**
 * A folder's photos renamed: its records as the server gave them (`records`, its clips with its photos) are the folder's
 * list while it is still the one open, and every scan kept holding them takes them (cache.js recordsWritten). The photo open
 * in the panel follows its file to its new name, whatever is open now (as photosMoved does): its Delete asks for the path it has.
 */
function folderRenamed(records, renames, folder) {
    photosRenamed(renames);
    if (state.activePhotoPath) state.activePhotoPath = renamedBy(renames)(state.activePhotoPath);
    if (!state.library && samePath(state.scannedFolder, folder)) {
        state.folderPhotos = records;
        clearSelection();
        state.lastSelectedPath = null;
        renderFileList();
        renderThumbnails();
        updateSelectedThumbnailsCount();
    } else if (state.library) openViewReadAgain();   // Back to a view while the question was open (#4183)
    recordsWritten(records, renames);
    const open = state.activePhotoPath && state.folderPhotos.find(photo => samePath(photo.path, state.activePhotoPath));
    if (open) showPhotoPath(open);   // the panel's name and folder line
}

// The camera a photo came from is named by the server (tagpup.core.photo_meta.camera_name, the photo record's `camera`),
// as it chooses the photos of a time shift by it (tagpup.core.fields.camera_of): the page keeps no copy of the rule.
// UNKNOWN_CAMERA is the name of a photo that has none; ALL_CAMERAS asks for every one.
export const UNKNOWN_CAMERA = 'Unknown Camera';
export const ALL_CAMERAS = 'All Cameras';

/**
 * Does a time shift here move `photo`? A photo always; a clip too (owner, 2026-12-16), but in a folder looked at without
 * being added: a clip there is never written (the server refuses its path, bulk_edit.SHIFT_CLIP_PATH).
 */
function shiftsHere(photo) {
    return !isVideo(photo) || !isJustLooking();
}

/**
 * [[camera, photos]] a time shift chooses from: a view's, the tally's `cameras` of the selection (the server counts them, its
 * photos and clips); a folder's, its photos' and clips' by their records (shiftsHere).
 */
function cameraCounts() {
    if (state.library) return ((state.tally.data && state.tally.data.cameras) || []).map(each => [each.name, each.count]);
    const counts = {};
    state.folderPhotos.filter(shiftsHere).forEach(photo => {
        const model = cameraModelOf(photo);
        counts[model] = (counts[model] || 0) + 1;
    });
    return Object.keys(counts).sort().map(model => [model, counts[model]]);
}

/** How many photos a shift of `camera` moves, by cameraCounts. */
function photosOfCamera(camera) {
    return cameraCounts().reduce((sum, [name, count]) => sum + (camera === ALL_CAMERAS || name === camera ? count : 0), 0);
}

function addCameraOption(camera, count) {
    const option = document.createElement('option');
    option.value = camera;
    option.textContent = `${camera} (${count} photos)`;
    timeshiftCameraSelect.appendChild(option);
}

export function populateCameraModelsDropdown() {
    // Whether Time shift is offered here is verbs.js's table (an empty folder, a view with nothing selected: not).
    if (offered('timeshift').offer !== ON) return;
    // The camera chosen is this view's, from its last tally; a folder's choice, or another view's, is not (#4166).
    const chosen = state.library && state.timeshiftListOf === state.library ? timeshiftCameraSelect.value : '';
    state.timeshiftListOf = state.library;
    timeshiftCameraSelect.innerHTML = '';
    addCameraOption(ALL_CAMERAS, photosOfCamera(ALL_CAMERAS));
    cameraCounts().forEach(([camera, count]) => addCameraOption(camera, count));
    if (state.library) {
        // A view's list follows its selection, counted again: the camera chosen stays chosen, at 0 when the selection no longer
        // holds it, and Apply says so rather than shift every camera; the minutes typed stay.
        if (chosen && chosen !== ALL_CAMERAS) {
            if (!photosOfCamera(chosen)) addCameraOption(chosen, 0);
            timeshiftCameraSelect.value = chosen;
        }
        return;
    }
    timeshiftMinutesInput.value = 0; // reset
    updateCameraHighlights();
}

/** The camera a photo came from, as the time-shift dropdown labels it. */
export function cameraModelOf(photo) {
    return (photo && photo.camera) || UNKNOWN_CAMERA;
}

/** Is `photo` one a time shift for `camera` is about? One the shift moves here (shiftsHere), of that camera. */
export function onCamera(photo, camera) {
    return shiftsHere(photo) && (camera === ALL_CAMERAS || cameraModelOf(photo) === camera);
}

/**
 * Shift Date Taken of the folder's photos and clips from the chosen camera (onCamera) by whole minutes: a bulk edit of
 * them by path (bulk-edit.js shiftDateTaken), asked as every bulk edit is and written as one change History can undo, the
 * photos of folders the library does not hold to their files only. The folder is read again when it is done (bulk-run.js).
 * The minutes are put back to 0 once it is written. A press while a bulk edit is asked or written does nothing (bulk-edit.js
 * heldBulk). Resolves true when it was written.
 */
export async function applyTimeShift() {
    // Where Time shift is offered is verbs.js's table: a folder's camera's photos, or a view's selection by camera.
    if (offered('timeshift').offer !== ON) return false;
    const cameraModel = timeshiftCameraSelect.value;
    const minutes = parseInt(timeshiftMinutesInput.value, 10);
    if (isNaN(minutes) || minutes === 0) {
        // Beside the field, where it can be read and fixed in one motion.
        flagField(timeshiftMinutesInput, 'Enter a shift in minutes (not zero)');
        return false;
    }
    const camera = cameraModel === ALL_CAMERAS ? null : cameraModel;
    let written;
    if (state.library) {
        // A view's: the photos the tally counted for the camera, the question's count; the server narrows the same way.
        if (state.tally.status !== 'ready') {
            setStatus('error', 'The selection is still being counted: shift once its cameras are listed', { transient: false });
            return false;
        }
        const count = photosOfCamera(cameraModel);
        if (!count) {
            setStatus('error', camera ? `No selected photo was taken with ${camera}: choose a camera of the list`
                : 'No photos to shift', { transient: false });
            return false;
        }
        written = await shiftDateTaken({ count, minutes, camera });
    } else {
        const shifted = state.folderPhotos.filter(p => onCamera(p, cameraModel));
        if (!shifted.length) {
            // A folder looked at holding clips only (shiftsHere): there is nothing to send.
            setStatus('error', isJustLooking()
                ? "No photos to shift: a video's Date Taken is changed only in a folder the library holds"
                : 'No photos to shift', { transient: false });
            return false;
        }
        written = await shiftDateTaken({ paths: shifted.map(p => p.path), minutes, camera });
    }
    if (written) {
        timeshiftMinutesInput.value = 0;
        updateCameraHighlights();
    }
    return written;
}

export function updateCameraHighlights() {
    // A view's cards carry no camera: its photos are the tally's, counted by the server, and none is marked.
    if (timeshiftPanel.classList.contains('hidden') || state.library) {
        thumbnailsGrid.querySelectorAll('.thumbnail-card').forEach(card => {
            card.classList.remove('timeshift-highlighted');
        });
        return;
    }

    const cameraModel = timeshiftCameraSelect.value;
    
    thumbnailsGrid.querySelectorAll('.thumbnail-card').forEach(card => {
        const path = card.getAttribute('data-path');
        const photo = state.folderPhotos.find(p => p.path === path);
        if (photo) {
            if (onCamera(photo, cameraModel)) {
                card.classList.add('timeshift-highlighted');
            } else {
                card.classList.remove('timeshift-highlighted');
            }
        } else {
            card.classList.remove('timeshift-highlighted');
        }
    });
}
