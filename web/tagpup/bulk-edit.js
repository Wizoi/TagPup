// TagPup's page: the edits of a selection -- Add tag, Add person, the pills' Remove and Apply, a suggestion chip's apply, Delete --
// each asked of the owner by name and count, every time, and written in one request (bulk-run.js): a library view's selection BY ID
// (selected.js), a folder's BY PATH (the server finds the rows, selection.resolve; the paths no row is at are written with them,
// to their files only in a folder the library does not hold). One path for both views (docs/plans/workbench-cut-4-one-bulk-edit-path.md).
//
// What is asked is what is sent: the selection is read BEFORE the question (TagPup's own, web/common/dialog.js askOwner) and the
// request carries that, whatever is clicked, chosen or opened while a question or a placement dialog is open. A limit of the request (more than 5,000 photos, or a selection too scattered to name) is said
// in a sentence before anything is asked of the server. Shift Date Taken is a bulk edit, op `shift` (shiftDateTaken): a folder's
// by its camera's paths, a view's by its selection and the camera, which the server narrows it to.
import { api } from './common/api.js';
import { askYes, holdWhileAsked, tellOwner } from './common/dialog.js';
import { pathKey, samePath } from './common/paths.js';
import { tagProblem } from './common/vocabulary.js';
import { state } from './state.js';
import { bulkAddPeopleInput, bulkAddTagsInput } from './elements.js';
import { setStatus } from './status.js';
import { resolveTagOrPerson, updatePeopleDatalist, updateTagsDatalist } from './tags.js';
import { isPhotoSelected, overBulkLimit, selectedRecords, selectionCount, selectionKinds, selectionRequest } from './selected.js';
import { bulkBusy, busySentence, runBulk } from './bulk-run.js';
import { confirmSentence, deleteQuestion, describeDelete, describeShift, describeTags, forGoodQuestion, itemsOf } from './bulk-words.js';
import { isVideo, showMedia, stopVideo } from './media.js';
import { deleteWaits, leavePhotoThen } from './edits.js';
import { isJustLooking } from './looking.js';
import { ON, offered } from './verbs.js';

const NOTHING_SELECTED = 'Select some photos first — nothing is selected';

// The one hold of the page's bulk edits (web/common/dialog.js holdWhileAsked): from the selection read to the write's answer, a
// second press of any of them -- Add, a pill, a chip, Time shift's Apply, Delete; a click or Enter -- asks nothing and writes
// nothing. A question that waits on a Promise does not hold the page as the browser's confirm did.
const BULK_EDIT = {};

/** `work`, a bulk edit from its selection read to its write's answer, unless one is in it already. Resolves true when it wrote. */
function heldBulk(work) {
    return holdWhileAsked(BULK_EDIT, work).then(written => written === true);
}

/**
 * The selection, as a request, how many photos and clips it is and of which kind (`kinds`, what its sentences say); or null, the
 * owner told why not (nothing is asked of the server). A folder's (no library view) is `{paths}` -- the paths as the folder's
 * records spell them, `paths` when given (a suggestion chip's photos), else the selected -- with the folder it is of (`folder`).
 */
async function readSelection(paths = null) {
    if (bulkBusy()) {
        await tellOwner(busySentence());
        return null;
    }
    if (!state.library) return await readFolderSelection(paths || state.selectedThumbnails);
    const asked = selectionRequest();
    if (!asked.ok) {
        if (asked.sentence === 'Nothing is selected.') setStatus('error', NOTHING_SELECTED, { transient: false });
        else await tellOwner(asked.sentence);
        return null;
    }
    return { selection: asked.body, count: selectionCount(), kinds: selectionKinds() };
}

/**
 * readSelection's folder arm: `paths`, at most BULK_LIMIT, their kinds from the folder's records. `fileOnly`: the folder is one
 * the library does not hold all of (Just look), whose photos of folders it does not hold go to their files only (the question).
 */
async function readFolderSelection(paths) {
    const count = paths.length;
    if (!count) {
        setStatus('error', NOTHING_SELECTED, { transient: false });
        return null;
    }
    const over = overBulkLimit(count);
    if (over) {
        await tellOwner(over);
        return null;
    }
    const asked = new Set(paths.map(pathKey));
    const videos = (paths === state.selectedThumbnails ? selectedRecords() : state.folderPhotos.filter(photo => asked.has(pathKey(photo.path))))
        .filter(isVideo).length;
    return { selection: { paths: paths.slice() }, count, kinds: { photos: Math.max(0, count - videos), videos },
        folder: state.scannedFolder, fileOnly: isJustLooking() };
}

/** The question before a write: it names the edit, the count and how long it takes (and, in a folder, what goes to files only). */
function confirmed(desc, picked) {
    return askYes(confirmSentence(desc, picked.count, picked.fileOnly));
}

/** Ask `desc` of `picked` and, only on OK, write it (runBulk), as it was read before the question. Resolves true when it was written. */
async function askThenRun(picked, desc, params) {
    if (!(await confirmed(desc, picked))) return false;
    const started = await runBulk({ op: desc.op, selection: picked.selection, params, desc, picked: picked.count, folder: picked.folder });
    return started.ok;
}

/**
 * Add the tags (or people) typed in the panel to the selection. The names are checked first, all or nothing, the text stays to be
 * corrected; then the question; and only then is a name resolved -- resolving may make a node of the tag tree, and a question
 * refused makes none. Resolves true when the edit was written.
 */
export async function addTypedToSelection(isPeople) {
    const input = isPeople ? bulkAddPeopleInput : bulkAddTagsInput;
    const typed = input.value.trim();
    if (!typed) return false;
    const names = typed.split(',').map(each => each.trim()).filter(Boolean);
    if (!names.length) return false;
    const refused = names.map(tagProblem).find(Boolean);
    if (refused) {
        await tellOwner(refused);
        return false;
    }
    const op = isPeople ? 'people' : 'tags';
    // A second click while the first one's question or placement dialog is open asks nothing more.
    return heldBulk(async () => {
        const picked = await readSelection();
        if (!picked) return false;
        if (!(await confirmed(describeTags({ op, add: names, kinds: picked.kinds }), picked))) return false;
        const resolved = [];
        for (const name of names) {
            const found = await resolveTagOrPerson(name, isPeople);
            if (found) resolved.push(found);
        }
        if (!resolved.length) return false;
        const started = await runBulk({ op, selection: picked.selection, params: { add: resolved, remove: [] },
            desc: describeTags({ op, add: resolved, kinds: picked.kinds }), picked: picked.count, folder: picked.folder });
        // Only the text that was written: what was typed since stays.
        if (started.ok && input.value.trim() === typed) input.value = '';
        if (started.ok) (isPeople ? updatePeopleDatalist : updateTagsDatalist)();
        return started.ok;
    });
}

/**
 * A pill of the selection's tally: take the tag (or person) off every photo of the selection, or -- the arrow -- put it on every one.
 * `kind` is 'tag' or 'person'; `name` is the tag as the tally gives it, or the person's name; `person` the person as the tally
 * tells them ({id, name, tag, group, shared}): their id is what the edit names. `tags`, a folder's chip: the tags as its photos
 * spell them (every spelling of a person, taken off together), sent in place of `name`.
 */
export async function editByPill({ kind, name, remove, person = null, tags = null }) {
    const op = kind === 'person' ? 'people' : 'tags';
    return heldBulk(async () => {
        const picked = await readSelection();
        if (!picked) return false;
        // A person the server told by id is edited by that id: the name may be another person's too.
        const byId = kind === 'person' && person && person.id !== null && person.id !== undefined;
        const shown = byId ? person.name : name;
        const desc = describeTags({ op, add: remove ? [] : [shown], remove: remove ? [shown] : [], kinds: picked.kinds });
        const params = byId
            ? { add: [], remove: [], ...(remove ? { remove_ids: [person.id] } : { add_ids: [person.id] }) }
            : (remove ? { add: [], remove: tags || [name] } : { add: tags || [name], remove: [] });
        return askThenRun(picked, desc, params);
    });
}

/**
 * A suggestion chip of a folder's selection: put `name` (a tag, or a person's tag or name) on the photos that asked for it,
 * `paths`, not on the whole selection. Asked as every selection edit is. Resolves true when the edit was written.
 */
export async function editPhotos({ name, isPerson, paths }) {
    if (!paths.length) return false;
    return heldBulk(async () => {
        const picked = await readSelection(paths);
        if (!picked) return false;
        const op = isPerson ? 'people' : 'tags';
        return askThenRun(picked, describeTags({ op, add: [name], kinds: picked.kinds }), { add: [name], remove: [] });
    });
}

/**
 * Shift the Date Taken by `minutes` of `paths`, a folder's photos and clips (rename.js applyTimeShift chose them: a camera's),
 * or, in a view (`paths` null), of the selection's `count` photos and clips of `camera` the tally counted: the selection is sent
 * with the camera and the server narrows it to them (Decided 8; clips too, owner 2026-12-16). Asked as every selection edit is (the count, how long,
 * files only in a folder the library does not hold all of), and written as the bulk edit op `shift` (one change History can
 * undo, a chunk at a time, the strip). `camera` is named in the question, or null for every camera. Resolves true when it was
 * written.
 */
export async function shiftDateTaken({ paths = null, count = 0, minutes, camera = null }) {
    return heldBulk(async () => {
        const read = await readSelection(paths);
        if (!read) return false;
        const inView = Boolean(state.library);
        // A view's count is the camera's, said in the selection's kinds (itemsOf: "photos and videos" when it holds both).
        const picked = inView ? { ...read, count } : read;
        return askThenRun(picked, describeShift({ minutes, camera, kinds: picked.kinds }), inView && camera ? { minutes, camera } : { minutes });
    });
}

/** The record the panel shows, a folder's or a library view's; else null. */
function openRecord() {
    const path = state.activePhotoPath;
    return path ? state.folderPhotos.find(photo => samePath(photo.path, path)) || null : null;
}

/** The clip the panel shows, when the selection about to be deleted holds it; else null. */
function panelClipDeleted() {
    const open = openRecord();
    return isVideo(open) && isPhotoSelected(open) ? open : null;
}

/**
 * The clip stopped for a delete is the panel's still once the photos are read again (a view's order, a folder's scan): it was
 * not deleted, and plays again. Deleted, the read has closed the panel or opened another photo.
 */
function playAgainIfKept(clip) {
    const open = openRecord();
    if (open && samePath(open.path, clip.path)) showMedia(open, '');
}

/**
 * A folder's Delete, before anything is asked of the server: refused with a sentence while a save of a selected photo is not
 * written (edits.js deleteWaits), and the open photo's typed edits, when it is selected, asked about first (Save or Discard goes on,
 * Cancel stops the delete). Resolves whether the delete goes on.
 */
function folderMayDelete(picked) {
    if (deleteWaits(picked.selection.paths)) return Promise.resolve(false);
    const open = openRecord();
    if (!open || !isPhotoSelected(open)) return Promise.resolve(true);
    return new Promise(resolve => leavePhotoThen(() => resolve(true), { onStay: () => resolve(false) }));
}

/**
 * Delete the selection of a library view (#674): the photos' files go to the Recycle Bin -- on a share or a drive with none, through
 * this PC's (#694) -- or, a clip over 2 GiB on any drive and a file its drive's Bin would not keep, are deleted for good once
 * confirmed; their rows leave the library, each as the folder view's Delete does it (the server's photos.delete), in one request
 * (bulk-run.js), one edit at a time (bulkBusy, lockBulkControls). The selection is read first (a limit is said, nothing asked); then
 * the server is asked where the files would go (POST /api/library/selection/delete-check, one answer a folder); then the question
 * names the server's count of the photos, how long it takes and whether any are deleted for good. What is sent is what was asked: the
 * selection as read, the answer's `token` -- the server refuses the request, nothing deleted, when the selection no longer resolves to
 * exactly those photos (#691) -- and `for_good` only when a second question named the files that are deleted for good (a clip over 2 GiB, a file
 * its drive's Recycle Bin would not keep) and the owner pressed OK (DECISIONS 2026-11-08; the token is of that answer). Files from folders with no Recycle Bin go through
 * this PC's (#694), and the question says so and where they restore to. A clip the panel plays that is being deleted is stopped first
 * (the server reads it a range at a time, and a range read as its file is deleted leaves the file there), and plays again if it
 * stayed; a clip opened while the delete is out is asked of the server, which refuses the one whose file it is deleting
 * (/api/video-file, 409: media.js says its sentence). Rapid clicks ask once (heldBulk); while a delete or an edit of
 * this page is out, the panel's one-photo Delete too (bulkBusy), it is refused with a sentence. In a folder (Organize) the same, by
 * path, after folderMayDelete; the question says the selected files the library holds no row of (the server's `missing`), left
 * where they are; the folder is read again afterwards (bulk-run.js). A folder looked at without adding it (Just look) has no row to
 * delete by: refused with its sentence, nothing sent. Resolves true when the edit was written.
 */
export function deleteSelection() {
    return heldBulk(deleteAsked);
}

/** deleteSelection, in its hold: the selection read, the server asked where its files go, the owner asked, then the delete. */
async function deleteAsked() {
    const inFolder = !state.library;
    const deleting = offered('deleteSelected');
    if (deleting.offer !== ON) {
        await tellOwner(deleting.why);
        return false;
    }
    const picked = await readSelection();
    if (!picked) return false;
    if (inFolder ? !(await folderMayDelete(picked)) : deleteWaits()) return false;
    setStatus('busy', `Looking where the files of ${itemsOf(picked.count, picked.kinds)} are...`);
    let where;
    try {
        const res = await api.fetch('/api/library/selection/delete-check', {
            method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ selection: picked.selection }),
        });
        const body = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error((body && body.error) || `TagPup answered ${res.status}`);
        where = body;
    } catch (err) {
        setStatus('error', `Could not tell where the files are, so nothing was deleted: ${err.message}`, { transient: false });
        return false;
    }
    setStatus('ready', 'Ready');
    // Copies from places with no Recycle Bin that this PC has not room for: said, and nothing asked (#694).
    if (where.no_room) {
        setStatus('error', where.no_room, { transient: false });
        await tellOwner(where.no_room);
        return false;
    }
    // The server's count of the photos, which the token is of: the question names exactly what would be deleted.
    const count = Number.isFinite(where.total) ? where.total : picked.count;
    if (count === 0) {
        setStatus('ready', inFolder ? 'Nothing to delete: none of these photos is in the library (not indexed yet); they are left where they are.'
            : 'Nothing to delete: none of these photos is in the library any more.', { transient: false });
        return false;
    }
    if (!(await askYes(deleteQuestion(where, count, picked.kinds, inFolder ? picked.count : null)))) return false;
    // Files whose drive's Recycle Bin would not keep them are named, and deleted for good only on OK; the token is of that
    // answer, so a start that did not ask is refused by the server.
    const forGood = (where.for_good && where.for_good.count) || 0;
    if (forGood && !(await askYes(forGoodQuestion(where.for_good.names, forGood, where.bin_full)))) return false;
    const desc = describeDelete(where, count, picked.kinds);
    const params = forGood ? { token: where.token, for_good: true } : { token: where.token };
    const clip = panelClipDeleted();
    if (clip) stopVideo();
    const started = await runBulk({ op: 'delete', selection: picked.selection, params, desc, picked: count, folder: picked.folder });
    // Not deleted (refused, or an error of its own): it plays again; deleted, the re-read (a view's order, the folder's scan)
    // has closed the panel or opened the next photo.
    if (clip) Promise.resolve(started.reread).then(() => playAgainIfKept(clip), () => playAgainIfKept(clip));
    return started.ok;
}
