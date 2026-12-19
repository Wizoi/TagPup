// TagPup's page: Image Details' unsaved edits, saving them, and the queue every write to
// a photo goes through.
import { api } from './common/api.js';
import { askOwner, dialogOpen, tellOwner } from './common/dialog.js';
import { replaceContent } from './common/dom.js';
import { baseName, pathKey, rekeyed, renamedBy, samePath } from './common/paths.js';
import {
    UNREADABLE_SAVE, captionWithoutTitle, dateTakenChange, inTurn, postOrSendAgain, readMoved, sameCaption, takenAsTyped,
    takeWritten
} from './common/photo-write.js';
import { captionProblem, photoAlreadyHas, tagProblem, titleProblem } from './common/vocabulary.js';
import { upper } from './hooks.js';
import { state } from './state.js';
import { selectionRenamed } from './selected.js';
import {
    btnSaveDetails, inputAddPerson, inputAddTag, inputDateTaken, inputPhotoCaption, inputPhotoTitle, peopleDatalist,
    tagsDatalist
} from './elements.js';
import {
    captionChanged, captionWritten, panelCaptionWithoutTitle, resetCaption, sayCaption,
    typedCaption
} from './caption-box.js';
import { setStatus } from './status.js';
import { MOVE_WAIT_SHOWN_AFTER_MS, hideMoveWaiting, showMoveWaiting } from './move-waits.js';
import { describeTyped } from './gather-describe-row.js';
import { photosGone, photosWritten, recordsWritten } from './cache.js';
import { forgetPhoto } from './library-source.js';
import {
    dismissEntry, markBackInPage, markEntry, photosOut, photosWord, pictureCheckSaid, queueEntry, waitingInPage, whereWritten
} from './write-queue.js';
import {
    fetchKnownTagsAndPeople, namesAPerson, resolveTagOrPerson, updatePeopleDatalist, updateTagsDatalist
} from './tags.js';

// ---- Unsaved edits in Image Details -------------------------------------
//
// Enter, Add and a click on a pill still write at once, as they always have.
// What this covers is the text sitting in a field that nothing has written yet.
//
// It used to be committed when the field lost focus, and that lost it anyway:
// the commit resolved the tag first -- a round trip to the server for a pathed
// tag or a new person -- and clicking the next photo blurs the field on mousedown
// and navigates on click, long before that returns. selectPhoto had cleared the
// field by then, so the save found nothing to save. A title was never committed
// on leaving at all, and a brand-new keyword only said "press Enter".
//
// So nothing is written on blur. The panel knows when it holds something the
// photo does not; the header's Save button and Ctrl+S write it; and every way off
// the photo asks first. That is one question in one place, where the blur commit
// was a race against every route away.

/** Does the panel show anything the photo does not hold yet? */
export function hasUnsavedEdits() {
    if (!state.activePhotoPath) return false;
    const photo = state.folderPhotos.find(p => samePath(p.path, state.activePhotoPath));
    if (!photo) return false;
    if (inputAddTag.value.trim() || inputAddPerson.value.trim()) return true;
    return inputPhotoTitle.value.trim() !== String(photo.title || '').trim() || captionChanged(photo)
        || dateTakenChange(photo.taken, inputDateTaken.value) !== null || dateHalfTyped();
}

/**
 * Is a date typed in part in the Date Taken's field (a day with no time)? The field answers '' for it, as for none, and
 * says so only by its validity: a save refuses it, rather than write the rest and lose it quietly.
 */
function dateHalfTyped() {
    return Boolean(inputDateTaken.validity && inputDateTaken.validity.badInput);
}

export function updateSaveButton() {
    sayCaption();
    if (!btnSaveDetails) return;
    btnSaveDetails.disabled = Boolean(openPhotoWrite()) || !hasUnsavedEdits()
        || Boolean(panelCaptionWithoutTitle());
}

/** Put the panel back to what the photo holds. */
export function discardDetailEdits() {
    inputAddTag.value = '';
    inputAddPerson.value = '';
    const photo = state.activePhotoPath && state.folderPhotos.find(p => samePath(p.path, state.activePhotoPath));
    inputPhotoTitle.value = photo ? (photo.title || '') : '';
    inputDateTaken.value = takenAsTyped(photo && photo.taken);
    resetCaption(photo);
    updateSaveButton();
}

export function wireUnsavedEdits() {
    [inputPhotoTitle, inputPhotoCaption, inputAddTag, inputAddPerson, inputDateTaken].forEach(input => {
        input.addEventListener('input', updateSaveButton);
    });
    // A date picked from the field's calendar may say so only by its change.
    inputDateTaken.addEventListener('change', updateSaveButton);

    // Escape is the way out of text you have decided against: the tag and person
    // fields empty, the title, the caption and the date go back to what the photo has.
    [inputAddTag, inputAddPerson, inputPhotoTitle, inputPhotoCaption, inputDateTaken].forEach(input => {
        input.addEventListener('keydown', (e) => {
            if (e.key !== 'Escape') return;
            const photo = state.folderPhotos.find(p => samePath(p.path, state.activePhotoPath));
            if (input === inputPhotoTitle) {
                input.value = photo ? (photo.title || '') : '';
            } else if (input === inputDateTaken) {
                input.value = takenAsTyped(photo && photo.taken);
            } else if (input === inputPhotoCaption) {
                resetCaption(photo);
            } else {
                input.value = '';
            }
            updateSaveButton();
            input.blur();
        });
    });

    if (btnSaveDetails) btnSaveDetails.addEventListener('click', () => saveDetailEdits());

    // A tag or person picked from the box's list is saved by the pick: the Enter that picked it was a second Enter short (#2834).
    [[inputAddTag, tagsDatalist, { tags: true }], [inputAddPerson, peopleDatalist, { people: true }]].forEach(([box, list, fields]) => {
        box.addEventListener('input', (e) => {
            if (pickedFromList(e, box, list)) saveDetailEdits(fields);
        });
    });

    // Ctrl+S / Cmd+S. Captured, so it works from inside the field being typed in --
    // which is where you are when you reach for it -- and always kept from the
    // browser, whose Save Page dialog is never what was meant here.
    document.addEventListener('keydown', (e) => {
        if (!(e.ctrlKey || e.metaKey) || e.altKey) return;
        if (e.key !== 's' && e.key !== 'S') return;
        e.preventDefault();
        // Not while a dialog is open: what it asks is not settled yet.
        if (state.leavePrompt || dialogOpen()) return;
        if (hasUnsavedEdits()) saveDetailEdits();
    }, true);

    // Closing the tab asks while something is still in this page: text typed and not saved (the panel's, or a gathering's
    // title and caption row: gather-describe-row.js), a write queued behind the one out (write-queue.js waitingInPage);
    // they are lost. A write already
    // sent is not asked about: the server finishes it whatever the page does (its line says so, write-queue.js leaveSaid).
    window.addEventListener('beforeunload', (e) => {
        if (!hasUnsavedEdits() && !describeTyped() && !waitingInPage()) return;
        e.preventDefault();
        e.returnValue = '';
    });
    // A page going with a write under way (reloaded, another library chosen, closed) abandons its fetch, written or not:
    // every scan this browser keeps holding its photos is forgotten, so opened again it is scanned (cache.js photosGone).
    window.addEventListener('pagehide', () => photosGone(photosOut()));
}

/**
 * Was this `input` event a pick from the box's list? A key typed or a paste says how it came (`insertText`,
 * `insertFromPaste`); a pick is the browser's own replacement of the text -- Chrome's event carries no inputType, Firefox's
 * says `insertReplacementText` -- and leaves the box holding one of the list's entries exactly.
 */
export function pickedFromList(e, box, list) {
    const how = e.inputType || '';
    if (how && how !== 'insertReplacementText') return false;
    const value = box.value;
    return Boolean(value) && Array.from(list.options).some(option => option.value === value);
}

/**
 * Write what the panel holds and the photo does not, as one request.
 *
 * `fields` narrows it to what Enter, a pick from a list or an Add button is about; the header's Save
 * and Ctrl+S write everything. Resolves true once the photo holds what the panel
 * showed -- including when that needed no write -- and false when it does not, in
 * which case the typed text is given back to its box.
 *
 * The text is taken when the save is asked for, for the photo open then, and the tag and person boxes are emptied
 * at once: a key typed while the save waits its turn or is out is the start of the next tag, where it used to be
 * added to the end of the one being saved and stay there (#2836). A second Enter finds the box empty and asks for nothing.
 */
export function saveDetailEdits(fields = { title: true, caption: true, tags: true, people: true, date: true }, intent = null) {
    // A retry names the photo and the text the failed save held (its entry's `intent`), not the panel as it is now.
    const path = intent ? intent.path : state.activePhotoPath;
    if (!path) return Promise.resolve(true);
    if (!intent && fields.date && dateHalfTyped()) {
        setStatus('error', 'Not saved: give the Date Taken whole, its day and its time (Escape puts it back).', { transient: false });
        return Promise.resolve(false);
    }
    const taken = intent ? null : takeTyped(path, fields);
    if (taken && !fields.title && !fields.caption && !fields.date && !taken.tagText.trim() && !taken.personText.trim()) {
        return Promise.resolve(true);
    }
    return queueWriteOf(path, async (entry) => {
        let written = false;
        try {
            written = await writeDetailEdits(fields, { intent, taken, path, entry });
            return written;
        } finally {
            if (taken && written === false) giveBack(taken, fields);
        }
    }, `Save photo ${baseName(path)}`, (entry) => saveDetailEdits(fields, entry.intent || null));
}

/** The text a save is asked with, as the panel holds it now; the tag and person boxes it takes are emptied. */
function takeTyped(path, fields) {
    const taken = {
        path,
        title: inputPhotoTitle.value.trim(),
        date: inputDateTaken.value,
        caption: fields.caption ? typedCaption() : null,
        tagText: fields.tags ? inputAddTag.value : '',
        personText: fields.people ? inputAddPerson.value : '',
    };
    if (fields.tags) inputAddTag.value = '';
    if (fields.people) inputAddPerson.value = '';
    updateSaveButton();
    return taken;
}

/**
 * A save that failed gives its text back to the box it came from, to be tried again -- while its photo is open and the
 * box is empty. Text typed since is not overwritten; the failed save's Retry (the queue's status) still holds its own.
 */
function giveBack(taken, fields) {
    if (!samePath(state.activePhotoPath, taken.path)) return;
    if (fields.tags && !inputAddTag.value) inputAddTag.value = taken.tagText;
    if (fields.people && !inputAddPerson.value) inputAddPerson.value = taken.personText;
    updateSaveButton();
}

/**
 * queuePhotoWrite, for a write of one photo, `path`: the one leaving that photo waits
 * for (openPhotoWrite). A bulk write is queued without one, and leaving waits for none:
 * an arrow key waited for a slow bulk write on a network share to finish.
 */
export function queueWriteOf(path, job, label = `Save photo ${baseName(path)}`, again = () => queueWriteOf(path, job, label)) {
    const key = pathKey(path);
    // A failed save's Retry is a write of this photo too: the one leaving the photo waits for.
    const run = queuePhotoWrite(() => [path], job, label, again).finally(() => {
        if (state.photoWrites[key] === run) delete state.photoWrites[key];
        updateSaveButton();
    });
    state.photoWrites[key] = run;
    updateSaveButton();
    return run;
}

/**
 * Take `tags` (as the photo spells them) off a photo of the page, `path`: its pill's x, a face's person taken off (face-boxes.js,
 * through `upper`). At once and asking nothing (plan workbench-cut-4, Decided 4): one write of that photo in the queue
 * (queueWriteOf, with Retry and Dismiss), POST /api/photos/write op `tags`, the photo named by its id when its record has one, else
 * by its path. The pill stays until the reply: the record, and every scan kept of the photo (cache.js photosWritten), takes the
 * tags its file holds then. Resolves true once taken off (or nothing was there to take), false when not: the file still holds them.
 */
export function removePhotoTags(path, tags) {
    const photo = path && state.folderPhotos.find(p => samePath(p.path, path));
    return photo ? takeTagsOff({ id: photo.id, path: photo.path }, tags) : Promise.resolve(false);
}

/**
 * removePhotoTags for `photo`, the click's target {id, path}: the one place the removal is named. The write, its Retry and its
 * refusal as moved all use this target, never a lookup in the page's list, which holds another photo or folder once the owner
 * has moved on (Decided 6): the reply patches whichever records the page holds of it (cache.js photosWritten), none when it is
 * no longer shown. The target is held in `state.removalTargets` while a removal or its Retry waits, and photosRenamed (every
 * rename passes there, a folder Smart Rename's too) gives it the new path: a name another photo takes over is never written.
 */
function takeTagsOff(photo, tags) {
    // A tag whose removal is already out is not asked again: one write of it, not two (a pill clicked twice, Enter as focus moves).
    tags = tags.filter(tag => !removalOut(photo.path, tag));
    if (!tags.length) return Promise.resolve(false);
    state.removalTargets.add(photo);
    const key = pathKey(photo.path);
    state.removalsOut[key] = [...(state.removalsOut[key] || []), ...tags];
    const settled = () => {
        const key = pathKey(photo.path);   // where the photo is now: a rename moved it (photosRenamed)
        const left = (state.removalsOut[key] || []).filter(tag => !tags.includes(tag));
        if (left.length) state.removalsOut[key] = left; else delete state.removalsOut[key];
        if (samePath(state.activePhotoPath, photo.path)) upper.renderTags();   // a failed one's pill is clickable again
    };
    if (samePath(state.activePhotoPath, photo.path)) upper.renderTags();   // its pill is inert from now
    const named = tags.join(', ');
    // A failure's words stay on the status line until its row is dismissed or retried: this write's progress and its success
    // do not say over them (#3221); a failure of its own does.
    const quiet = (entry) => state.writeQueue.entries.some(each => each.status === 'failed' && each !== entry);
    // Queued with queuePhotoWrite alone, not queueWriteOf: moving on to another photo waits for nothing (owner's V20, 2026-11-15; plan
    // workbench-cut-4-one-bulk-edit-path.md, Decided 6); a Delete of this photo waits for it through state.removalsOut (deleteWaits).
    return queuePhotoWrite(() => [photo.path], async (entry) => {
        if (!quiet(entry)) setStatus('busy', `Taking off ${named}...`);
        const id = Number.isInteger(photo.id) ? photo.id : null;
        let sentAt = photo.path;
        const send = async () => {
            sentAt = photo.path;
            try {
                const res = await api.fetch('/api/photos/write', {
                    method: 'POST', headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ op: 'tags', changes: { [photo.path]: { id, add: [], remove: tags } } }),
                });
                return await res.json().catch(() => ({ success: false, error: `TagPup answered ${res.status}` }));
            } catch (err) {
                return { success: false, error: err.message };
            }
        };
        let data = await send();
        let now = null;
        // Refused because a library photo is not at its path any more (renamed since the page read it): read again by its id and
        // sent once more where it is now (photo-write.js readMoved, the phone's rule too), the row waiting in this page meanwhile.
        if (data.changed_on_disk && id !== null) {
            markBackInPage(entry, true);
            try {
                now = await whereNow(photo, sentAt, data);
                if (now === MOVED) data = await send();
            } finally {
                markBackInPage(entry, false);
            }
        }
        if (now === GONE) {
            // Deleted in another tab or from the phone: settled as gone, as a file gone in Explorer is (#3289), not a failure
            // whose Retry could only be refused again (#4099). Its card leaves the view, as a read of it answered 404 drops it.
            entry.label = `${entry.label}: the photo is no longer in the library`;
            forgetPhoto(photo.id);
            if (!quiet(entry)) setStatus('ready', `Not taken off ${named}: ${baseName(photo.path)} is no longer in the library.`);
            return GONE;
        }
        const gone = (data.skipped || []).some(each => samePath(each.path, photo.path));
        if (!data.success || gone) {
            if (data.changed_on_disk) photoChangedOnDisk(photo);
            entry.error = gone ? 'its file is not on disk' : data.error || (data.errors && data.errors.length && data.errors[0].why) || 'not written';
            setStatus('error', `Not taken off ${named}: ${entry.error}`, { transient: false });
            return false;
        }
        const found = Object.entries(data.written || {}).find(([where]) => samePath(where, photo.path));
        const held = found && found[1];
        const tookPeopleOff = tags.some(namesAPerson);
        photosWritten([photo.path], (record) => {
            // Its stamp and everyone in it as the server read the file after writing it (photo-write.js takeStamp): a person
            // whose pill went is still in it while a face of it is named for them.
            if (held) takeWritten(record, held, held.tags);
            record.tags = held && Array.isArray(held.tags) ? held.tags.slice() : (record.tags || []).filter(tag => !tags.includes(tag));
        });
        redrawIfShowing(photo, data);
        upper.renderFileList();
        upper.renderThumbnails();
        updateTagsDatalist();
        if (tookPeopleOff) updatePeopleDatalist();
        if (!quiet(entry)) setStatus('ready', `Took off ${named}.${whereWritten(data)}`);
        return true;
    }, `Take ${named} off ${baseName(photo.path)}`,
        () => takeTagsOff(photo, tags),
    ).then((result) => {
        if (result !== false) state.removalTargets.delete(photo);   // a failed one's Retry still holds it
        return result === GONE ? false : result;   // its row is settled, but nothing was taken off
    }).finally(settled);
}

/** whereNow's answers: the photo is at another path now; the library no longer has it. */
const MOVED = 'moved';
const GONE = 'gone';

/**
 * A removal refused as changed on disk (`reply`): where is the library's photo `photo.id` now? At another path: its records,
 * the open photo and everything kept by its path take the new one (as clip-convert.js converted does) and this answers MOVED:
 * send the removal again. The library no longer has it (its read answered 404): GONE.
 * Null when the library holds it at the same path, or it could not be read (the refusal stands: its row says so and its Retry
 * reads it again).
 */
async function whereNow(photo, sentAt, reply) {
    const [found] = await readMoved(reply, [{ id: photo.id }]).catch((why) => {
        console.error('Could not read the photo again:', why);
        return null;
    }) || [undefined];
    if (found === null) return GONE;
    if (!found || samePath(found.path, sentAt)) return null;
    photosMoved({ [photo.path]: found.path });   // the target, the selection, the suggestions, removalsOut, the records
    return MOVED;
}

/**
 * Photos now at other paths, `renames` {old path: new path}, with no record of them in hand (a removal refused as moved,
 * whereNow; a view's Smart Rename, whose reply names paths alone): what the page keeps by their paths moves
 * (photosRenamed), every record of them the page holds or this browser keeps takes its new path and name (cache.js
 * photosWritten), and the open photo is the one at its new path.
 */
export function photosMoved(renames) {
    const now = renamedBy(renames);
    photosRenamed(renames);
    photosWritten(Object.keys(renames), (record) => {
        record.path = now(record.path);
        record.filename = baseName(record.path);
    }, renames);
    if (state.activePhotoPath) state.activePhotoPath = now(state.activePhotoPath);
}

/** Whether the removal of `tag` from the photo at `path` is queued or out: its pill is inert until the write answers. */
export function removalOut(path, tag) {
    return (state.removalsOut[pathKey(path)] || []).includes(tag);
}

/**
 * A Delete of `paths` waits for their saves (a folder's selection, bulk-edit.js, and the open photo's, photo.js deleteActivePhoto):
 * a single write of one of them queued or out (a save, a card's title, a rotate: queueWriteOf, state.photoWrites; a pill taken off: state.removalsOut)
 * would land on a file about to go, or fail "file gone" after it. A library view's selection is ids, which the page cannot match to
 * the writes without their cards: it is asked with no `paths`, and waits for every write. Refused with a sentence naming what waits,
 * never waited for: answers true while any is not written; false when the delete may go on. A bulk edit out is bulkBusy's.
 */
export function deleteWaits(paths = null) {
    const keys = new Set([...Object.keys(state.photoWrites), ...Object.keys(state.removalsOut)]);
    const saving = paths ? paths.filter(path => keys.has(pathKey(path))).length : keys.size;
    if (!saving) return false;
    const which = !paths ? photosWord(saving) : paths.length === 1 ? 'this photo' : `${saving.toLocaleString()} of these photos`;
    const one = saving === 1;
    tellOwner(`${one ? 'A save' : 'Saves'} of ${which} ${one ? 'is' : 'are'} not written yet: wait for ${one ? 'it' : 'them'}`
        + ' (the list of writes, bottom right), then delete.');
    return true;
}

/** The write of the open photo queued or under way, if any: what leaving it waits for. */
export function openPhotoWrite() {
    const path = state.activePhotoPath;
    if (!path) return null;
    // The faces named on it write after their tags, and are the photo's writes too.
    const faces = state.faceBoxes.writes && state.faceBoxes.path && samePath(state.faceBoxes.path, path) ? state.faceBoxes.writes : null;
    return state.photoWrites[pathKey(path)] || faces;
}

/**
 * Every write to a photo's metadata from this page, one at a time, in order: Apply
 * All (suggestions.js) too, which posted at once and met on the server, each planned
 * from the files as they were before the others wrote. A selection's edit, and a
 * folder's Time Shift, are the library bulk edit's (bulk-run.js), not this queue's.
 *
 * Each writer used to post its own snapshot of the whole tag list, taken when it
 * was clicked, and redraw whichever photo was open when the server answered. Two
 * quick writes raced and the later one dropped the other's change; a reply that
 * landed after moving on drew the old photo's tags and chips on the new one.
 *
 * So a job runs only after every write queued before it, and computes what it
 * writes from the photo's tags as they are then. It redraws only when its photo
 * is still the one shown (redrawIfShowing). detailSaveInFlight is the tail of the
 * whole queue (photo-write.js inTurn, the phone's line too); leaving a photo waits only for that photo's writes
 * (queueWriteOf). Resolves to the job's result, or false if it threw; the queue carries on either way.
 */
/**
 * Queue `job`, a write to photo files, behind every write queued before it. `photos()` gives the paths it sends, asked
 * while it is out: the page going then forgets every scan kept of them (write-queue.js photosOut). A photo of a
 * folder the library does not hold is written to its file only, which the server decides per
 * photo (tagpup.services.file_only); the queue does not ask.
 */
export function queuePhotoWrite(photos, job, label = 'Save a photo', again = () => queuePhotoWrite(photos, job, label)) {
    // `again` is given the entry that failed: a save's entry holds what it tried to write (`intent`).
    // An entry of the queue's status (write-queue.js): `label` says what it does, and
    // the job is given it, to put a failure's reason in `error`. A job that resolves
    // false failed; Retry queues it again, as `again` says (a write of one photo is queued again as that photo's).
    const entry = queueEntry(label, photos);
    entry.retry = () => again(entry);
    const run = inTurn(state, 'detailSaveInFlight', () => {
        markEntry(entry, 'writing');
        upper.holdForWrite();   // a clip playing lets go of its file for the write, and plays on after the last one
        return job(entry);
    }, () => upper.resumeAfterWrite()).then(result => {
        markEntry(entry, result === false ? 'failed' : 'done');
        return result;
    }, err => {
        // Resolving a name can fail too (the taxonomy write); that is a failed
        // save like any other, and the text stays where it is.
        console.error(err);
        setStatus('error', `Not saved: ${err.message}`, { transient: false });
        entry.error = entry.error || err.message;
        markEntry(entry, 'failed');
        return false;
    }).finally(updateSaveButton);
    updateSaveButton();
    return run;
}

/**
 * The server refused a write because the file changed since the page read it: nothing was written. The photo
 * is read again -- the panel shows what the file holds now -- and the owner is told, in the status line that stays
 * and by the caller's own message; nothing is merged and nothing is overwritten. A save is sent once more first
 * (photo-write.js postOrSendAgain, given this by `onThisPage`); this is what is left when it was not, or was refused again.
 */
export function photoChangedOnDisk(photo) {
    return upper.reloadChangedPhoto(photo, () => setStatus('error',
        'This photo changed on disk since you opened it. It was read again: look at it, then save again.',
        { transient: false }));
}

/** What the status line says after a save sent once more after its file was read again (postOrSendAgain). */
const SENT_AGAIN = ' after reading its file again (indexing, or another program, had written to it)';

/**
 * What this page hands photo-write.js postOrSendAgain of its own, for the save of the queue's `entry`: its way of showing
 * a refusal (photoChangedOnDisk), whether its list still holds the photo -- the open folder's, or the view's one open
 * photo -- which a save goes to only then (the queue's own rule, writeDetailEdits), and the entry marked waiting in the
 * page while it is read again (write-queue.js markBackInPage).
 */
export function onThisPage(entry) {
    return {
        changed: photoChangedOnDisk,
        stillListed: photo => state.folderPhotos.some(p => samePath(p.path, photo.path)),
        backInPage: on => markBackInPage(entry, on),
    };
}

/** The status line's words of a save, `said`; `sentAgain` and so, when it was sent once more after its file was read again. */
export function saidOfSave(reply, said, sentAgain = said) {
    return reply.readAgain ? sentAgain + SENT_AGAIN : said;
}

/**
 * A save renamed the photo's file (its title is part of the name): everything the page keeps by the photo's path moves
 * to the new one -- the record, the selection and its suggestions (the server keeps those by the photo's id, so they
 * were never lost, only filed under a name the page no longer asks for; finding #2415). The one place a rename is taken.
 */
export function photoRenamed(photo, newPath) {
    const oldPath = photo.path;
    photo.path = newPath;
    photo.filename = baseName(newPath);
    photosRenamed({ [oldPath]: newPath });
}

/**
 * Photos were renamed, `renames` {old path: new path} (a save, a Convert, or Smart Rename's `updated_paths`): the page's
 * selection and suggestions move to the new names, each photo's its own however the renames chain or swap (renamedBy,
 * #3336). The records are the write's to move (cache.js recordsWritten, photosWritten: the kept scans' suggestions too).
 * The title, caption and date fields' photo moves too (state.titleShown, captionShown, dateShown): the photo shown at its new
 * name is the same photo shown again, so a title, caption or date typed while the write was out is kept, not taken for
 * another photo's and wiped.
 */
export function photosRenamed(renames) {
    const now = renamedBy(renames);
    // A pill's removal out when its photo is renamed is still out, at the new name (removePhotoTags): every rename passes here.
    for (const target of state.removalTargets) target.path = now(target.path);   // a write held for a photo follows it
    const out = {};
    for (const [key, tags] of Object.entries(state.removalsOut)) {
        const to = pathKey(now(key));
        out[to] = [...(out[to] || []), ...tags];
    }
    state.removalsOut = out;
    state.folderSuggestions = rekeyed(state.folderSuggestions, now);
    selectionRenamed(now);
    if (state.titleShown.path) state.titleShown = { ...state.titleShown, path: now(state.titleShown.path) };
    if (state.captionShown.path) state.captionShown = { ...state.captionShown, path: now(state.captionShown.path) };
    if (state.dateShown.path) state.dateShown = { ...state.dateShown, path: now(state.dateShown.path) };
}

/** After a write: redraw the panel for this photo, but only if it is still the one open; its faces follow the write's `reply`. */
export function redrawIfShowing(photo, reply) {
    if (!samePath(state.activePhotoPath, photo.path)) return;
    upper.renderTags();
    upper.renderSuggestionsPanel(photo.path);
    upper.updateCarryForwardState();
    upper.facesFollowReply(photo.path, reply);
}

/**
 * Write what a save holds. `intent` is the text of a save that failed ({ path, title, date, caption, tagText, personText }),
 * written as it was and not as the fields are now; `taken` is the text the save was asked with, in the same shape (takeTyped); without
 * either it is read from the fields. It is kept on `entry` so a Retry can write it (findings #877). Once it is written, an
 * earlier failed save of the photo is settled (findings #881).
 */
export async function writeDetailEdits(fields, { intent = null, taken = null, path = state.activePhotoPath, entry = null } = {}) {
    const photo = path && state.folderPhotos.find(p => samePath(p.path, path));
    if (!photo) {
        if (!intent) return true;
        if (entry) entry.error = 'The photo is not in the open folder any more, so the text it held was not written';
        return false;
    }
    if (photo.unreadable) {
        setStatus('error', UNREADABLE_SAVE, { transient: false });
        tellOwner(UNREADABLE_SAVE);
        return false;
    }

    const asked = intent || taken;
    const typedTitle = asked ? asked.title : inputPhotoTitle.value.trim();
    const tagText = asked ? asked.tagText : (fields.tags ? inputAddTag.value : '');
    const personText = asked ? asked.personText : (fields.people ? inputAddPerson.value : '');
    const caption = asked ? asked.caption : (fields.caption ? typedCaption() : null);
    const typedDate = asked ? (asked.date || '') : inputDateTaken.value;
    if (entry) entry.intent = { path, title: typedTitle, date: typedDate, caption, tagText, personText };
    const newTitle = fields.title && typedTitle !== String(photo.title || '').trim()
        ? typedTitle
        : null;
    // The date typed, sent only when it says another than the photo's; an empty field is none (photo-write.js dateTakenChange).
    const newDate = fields.date ? dateTakenChange(photo.taken, typedDate) : null;
    // The caption as typed, sent only when it says another thing than the photo's (a CRLF stored is the LF typed: #3720).
    const newCaption = fields.caption && typeof caption === 'string' && !sameCaption(caption, photo.caption) ? caption : null;

    // Resolve everything before writing anything. A name whose placement was
    // not settled stops the whole save, so that nothing is half-written and the
    // text stays in the field to be tried again.
    const typed = [
        ...splitTyped(tagText).map(text => ({ text, isPerson: false })),
        ...splitTyped(personText).map(text => ({ text, isPerson: true })),
    ];
    // A tag that cannot be set stops the save the same way, and says why; so does a
    // title or a caption, when it is one being changed, a caption the photo would hold with no title (#3732), and its
    // caption kept with its title cleared.
    const refused = (newTitle === null ? null : titleProblem(newTitle))
        || (newCaption === null ? null : captionProblem(newCaption))
        || (newTitle === null && newCaption === null ? null : captionWithoutTitle(
            newTitle === null ? photo.title : newTitle, newCaption === null ? photo.caption : newCaption, photo.caption))
        || typed.map(item => tagProblem(item.text)).find(Boolean);
    if (refused) {
        setStatus('error', `Not saved: ${refused}`, { transient: false });
        tellOwner(refused);
        return false;
    }
    const resolved = [];
    const unresolved = [];
    for (const item of typed) {
        const tag = await resolveTagOrPerson(item.text, item.isPerson);
        if (tag) resolved.push({ tag, isPerson: item.isPerson });
        else unresolved.push(item.text);
    }
    if (unresolved.length) {
        setStatus('error', `Not saved: ${unresolved.join(', ')} still needs a place`,
            { transient: false });
        return false;
    }

    const tags = (photo.tags || []).slice();
    const added = [];
    for (const item of resolved) {
        if (photoAlreadyHas({ tags }, item.tag, namesAPerson, state.people)) continue;
        tags.push(item.tag);
        added.push(item);
    }

    const clearTyped = () => {
        if (!samePath(state.activePhotoPath, photo.path)) return;
        // Only what was written (a failed save's text given back, then retried): text typed while the request was out stays.
        if (fields.tags && inputAddTag.value === tagText) inputAddTag.value = '';
        if (fields.people && inputAddPerson.value === personText) inputAddPerson.value = '';
    };

    if (!added.length && newTitle === null && newCaption === null && newDate === null) {
        clearTyped();
        settleFailedSaves(path, entry);
        return true;
    }

    setStatus('busy', 'Saving...');
    const changes = { title: newTitle === null ? photo.title : newTitle, tags, ...(newCaption === null ? {} : { caption: newCaption }),
        ...(newDate === null ? {} : { date_taken: newDate }) };
    let data;
    try {
        data = await postOrSendAgain(photo, changes, onThisPage(entry));
    } catch (err) {
        console.error(err);
        setStatus('error', `Not saved: ${err.message}`, { transient: false });
        tellOwner(`Error saving ${photo.filename || baseName(path)}: ${err.message}`);
        return false;
    }

    photo.tags = tags;
    if (newTitle !== null) photo.title = newTitle;
    // What the title and caption boxes hold is the photo's now, not text being typed: the photo shown again (an undo
    // from History reads the folder again) shows what it holds then. The caption the record took from the reply
    // (photo-write.js takeStamp).
    if (samePath(state.activePhotoPath, photo.path) && inputPhotoTitle.value.trim() === String(photo.title || '').trim()) {
        state.titleShown = { path: state.titleShown.path, title: inputPhotoTitle.value };
    }
    captionWritten(photo);
    // The field still saying the date sent shows the photo's now, as the server spells it; one typed on since is kept.
    if (newDate !== null && samePath(state.activePhotoPath, photo.path) && dateTakenChange(null, inputDateTaken.value) === newDate) {
        inputDateTaken.value = takenAsTyped(data.taken);
        state.dateShown = { path: state.dateShown.path, taken: data.taken || '' };
    }
    // Everyone in it the record took from the reply (photo-write.js takeStamp), the server's rule.
    clearTyped();
    if (data.new_path && data.new_path !== path) {
        photoRenamed(photo, data.new_path);
    }

    // The file is written. Whatever goes wrong redrawing the page from here on
    // is logged, not reported as a failed save: saying "Not saved" about a
    // photo that was saved would keep you on it, offering to save it again.
    try {
        refreshAfterDetailSave(photo, path, newTitle !== null || newDate !== null, added, data, newDate !== null);
    } catch (err) {
        console.error('Saved, but redrawing the page failed:', err);
    }
    if (data.rename_failed) {
        // The title is saved, the file keeps its name: said, and kept on the line until the next thing happens.
        setStatus('error', `Saved the title, but could not rename the photo: ${data.rename_failed}${pictureCheckSaid(data)}`,
            { transient: false });
    } else {
        const said = pictureCheckSaid(data);
        const saved = `${saidOfSave(data, `Saved ${photo.filename || baseName(photo.path)}`)}.${whereWritten(data)}`;
        setStatus('ready', said ? saved + said : saved.replace(/\.$/, ''));
    }
    settleFailedSaves(path, entry);
    return true;
}

/** A save of the photo worked: an earlier save of it that failed is settled, and stops offering a Retry that would write it again. */
function settleFailedSaves(path, entry) {
    for (const each of state.writeQueue.entries.slice()) {
        if (each !== entry && each.status === 'failed' && each.intent && samePath(each.intent.path, path)) dismissEntry(each);
    }
}

/**
 * The page after a save of `photo` (at `path` before it): `listed` when the save changed what the list shows (a name, a
 * date), `dated` when it sent a Date Taken.
 */
export function refreshAfterDetailSave(photo, path, listed, added, reply, dated = false) {
    // A Date Taken saved: the date as the server spells it, and the photo's place in its folder as the server keys it: it
    // moves there at once, as after a Time shift (owner, 2026-11-22). Every save's reply names a `taken` (the fixtures made
    // by the real entry point, save_replies.json); only a dated one is this save's to take.
    if (dated) {
        photo.taken = reply.taken;
        if ('order' in reply) photo.order = reply.order;
    }
    // Every record of the photo the page holds or keeps takes the save, re-keyed when its title renamed it.
    recordsWritten([photo], { [path]: photo.path });
    // `path !== photo.path` asks whether the file's spelling changed (a rename, even of case only): exact on purpose.
    if (path !== photo.path && samePath(state.activePhotoPath, path)) {
        state.activePhotoPath = photo.path;
        upper.selectPhoto(photo.path);
    }
    if (samePath(state.activePhotoPath, photo.path)) {
        upper.renderTags();
        upper.facesFollowReply(photo.path, reply);
    }
    if (listed) {
        upper.renderFileList();
        upper.renderThumbnails();
    }
    if (added.length) {
        updateTagsDatalist();
        fetchKnownTagsAndPeople();
    }
}

/** "Beach, Rowan" typed into one field is two entries. */
export function splitTyped(text) {
    return String(text || '').split(',').map(t => t.trim()).filter(Boolean);
}

/**
 * May the panel move off this photo? Asks when it holds unsaved edits.
 *
 * Resolves true to go ahead: nothing was pending, it was saved, or it was
 * discarded. False means stay -- Cancel, a save that failed, or the waiting move
 * let go (letHeldMoveGo). A save already under way is waited for rather than
 * asked about, and a wait longer than a moment says so over the photo (move-waits.js).
 */
async function confirmLeavingPhoto(held) {
    // Every write of this photo, not just the one running when this began: one
    // queued behind it may be about to write the very text the question below
    // would offer to discard. Not the bulk writes: they write no typed text.
    if (openPhotoWrite()) {
        await whileWaiting(held, async () => {
            while (openPhotoWrite() && !held.gone) await openPhotoWrite();
        });
    }
    if (held.gone) return false;
    if (!hasUnsavedEdits()) return true;

    const photo = state.folderPhotos.find(p => samePath(p.path, state.activePhotoPath));
    const name = (photo && photo.filename) || baseName(state.activePhotoPath);
    const choice = await askedAboutLeaving(askToSaveEdits(name));
    if (choice === 'save') return whileWaiting(held, saveDetailEdits);
    if (choice === 'discard') {
        discardDetailEdits();
        setStatus('ready', `Discarded changes to ${name}`);
        return true;
    }
    return false;
}

/** Wait for `work` (a write of the open photo) as the held move: a wait longer than a moment says so, and may be let go. */
async function whileWaiting(held, work) {
    const name = baseName(state.activePhotoPath);
    held.waiting = true;
    const shown = window.setTimeout(() => {
        if (!held.gone) held.note = showMoveWaiting(name, letHeldMoveGo);
    }, MOVE_WAIT_SHOWN_AFTER_MS);
    try {
        return await work();
    } finally {
        held.waiting = false;
        window.clearTimeout(shown);
        hideMoveWaiting(held.note);
        held.note = null;
    }
}

/**
 * Run a move off the photo, asking first if that would drop unsaved edits.
 *
 * Returns true when the move ran now; otherwise it runs once the photo's writes are
 * done and the question is answered, if the answer allows it.
 *
 * One move waits at a time (state.heldMove), the last one asked: arrow presses made
 * while a save was out each moved on once it was written, skipping photos (owner,
 * 2026-11-19). A move asked while one waits for the writes takes its place, and the one
 * replaced is told it stayed (its onStay, as Cancel tells it); one asked while the
 * question about the photo is open stays, as it always has.
 */
export function leavePhotoThen(move, { onStay } = {}) {
    const waiting = state.heldMove;
    if (waiting && state.leavePrompt) {
        if (onStay) onStay();
        return false;
    }
    if (waiting) {
        const replaced = waiting.onStay;
        Object.assign(waiting, { move, onStay });
        if (replaced) replaced();
        return false;
    }
    if (!hasUnsavedEdits() && !openPhotoWrite()) {
        move();
        return true;
    }
    const held = { move, onStay, gone: false, waiting: false, note: null };
    state.heldMove = held;
    moveWhenLeft(held);
    return false;
}

/** The held move, once the photo may be left: run, or told it stayed. Let go (letHeldMoveGo), it is neither. */
async function moveWhenLeft(held) {
    let ok = false;
    try {
        ok = await confirmLeavingPhoto(held);
    } finally {
        // A move asked after this one was let go holds the slot now, with its own wait.
        if (state.heldMove === held) state.heldMove = null;
    }
    if (held.gone) return;
    if (ok) held.move();
    else if (held.onStay) held.onStay();
}

/**
 * Let the move waiting for the photo's writes go (Escape, or the note's Stay here): the
 * writes go on, the photo stays, and the move is told it stayed. False when no move waits
 * for the writes (the question about the photo, when open, keeps its own Escape).
 */
export function letHeldMoveGo() {
    const held = state.heldMove;
    if (!held || !held.waiting) return false;
    state.heldMove = null;
    held.gone = true;
    hideMoveWaiting(held.note);
    held.note = null;
    if (held.onStay) held.onStay();
    return true;
}

/**
 * `asked`, a question about leaving, holds the page's one slot for it (state.leavePrompt: another way out waits its turn) until it
 * is answered. Another question asked over it answers it Cancel (web/common/dialog.js, one at a time) and may take the slot
 * first -- "Save changes?" over "A bulk edit is being written" (Back, from the browser's own buttons): the slot is let go only
 * while it is still this question's (#4139). Resolves what `asked` resolves.
 */
function askedAboutLeaving(asked) {
    state.leavePrompt = asked;
    return asked.finally(() => {
        if (state.leavePrompt === asked) state.leavePrompt = null;
    });
}

/**
 * "Save changes to IMG_0001.jpg?" -- Save, Discard or Cancel, the page's own question (web/common/dialog.js askOwner). Save is
 * focused, so Enter saves; Escape cancels. Resolves 'save', 'discard' or 'cancel'.
 */
export function askToSaveEdits(fileName) {
    return askOwner({
        className: 'unsaved-edits-modal',
        title: `Save changes to ${fileName}?`,
        text: 'This photo has edits that have not been written to the file.',
        choices: [['cancel', 'Cancel'], ['discard', 'Discard'], ['save', 'Save']],
        primary: 'save',
        cancel: 'cancel',
    });
}

/**
 * Leaving for another library (`to` null; the pill's and the rail's way out, `why.page` the rail's page) or another folder (`to` its
 * path; from a library view too): the one place that asks it. While a bulk edit's request is out (bulk-run.js, `state.bulk.running`)
 * another page asks first -- the edit goes on to its end in TagPup whatever the page does, and History lists it, but this page would
 * not say how it ended: Stay (first) or Leave. Another folder asks nothing of it: the strip and its end stay on this page. Then the
 * open photo's edits (leavePhotoThen: Save, Discard or Cancel); `go` runs only when both are yes, else `stay`. While a question about
 * leaving is open another way out stays (state.leavePrompt).
 */
export function leaveThen(go, stay = () => {}, to = null, why = null) {
    if (state.leavePrompt) return stay();   // a question about leaving is open: this route waits its turn
    if (to || !state.bulk.running) return leavePhotoThen(go, { onStay: stay });
    askedAboutLeaving(askOwner({
        className: 'waiting-changes-modal', title: 'A bulk edit is being written',
        text: `${why && why.page ? why.page : 'Another library'} opens in a new page. The edit goes on to its end in TagPup whether `
            + 'this page stays or not, and History lists it; this page would not say how it ended.',
        choices: [['leave', 'Leave'], ['stay', 'Stay']], primary: 'stay', cancel: 'stay',
    })).then((choice) => {
        if (choice !== 'leave') return stay();
        leavePhotoThen(go, { onStay: stay });
    });
    return false;
}
