/**
 * The phone's Edit sheet over the Photo screen (docs/plans/phone-viewer.md, Screens 5): the photo's people and keywords
 * as chips, an add box listing the library's tags that match what is typed, its title, its caption and its Date Taken,
 * one Save.
 *
 * It edits the photo as /api/library/photo reads it when the sheet opens (the file's stamp and what it holds), not the
 * Grid's card. A chip's x waits five seconds behind an Undo before anything is sent; leaving the photo (a swipe, Back,
 * another screen) or the page being hidden (another app, the tab going: Android may discard a hidden tab, its timers
 * frozen) puts it in its turn then, the sheet left open: after a Save still out, never beside it (the Save would be
 * refused as changed on the PC); each write is keepalive, but a removal behind a Save still out when the page really
 * unloads is not sent (accepted, #3172). A tag is added or taken off through the one entry point of photo writes
 * (POST /api/photos/write, op `tags`), the photo named by its id, against what the file holds, so no stamp; refused because
 * the photo is no longer at the path named (renamed on the PC: 409), it is read again by its id and sent once more, named
 * where it is now (photo-write.js readMoved, the PC's rule too). The title and Date Taken through the same entry point, op
 * `set` (web/common/photo-write.js postPhotoMetadata), with the stamp, which the server refuses when the file changed since
 * it was read: nothing is written, and the photo is read again and the Save sent once more, the server writing it when
 * the file's tags and title are as the sheet read them (indexing wrote its own fields: photo-write.js postOrSendAgain, the
 * PC's rule too; not a Save with a Date Taken, which that comparison does not hold). Refused still, the sheet says so and
 * reads the photo again, the text typed kept. Each write of the page waits for the one before it (state.writing).
 * The caption (docs/plans/photo-caption-field.md, cut 4) is under a toggle on the Title's line, closed unless the photo
 * holds one or a draft does, and not closed by it over a caption typed and not saved; a photo whose `writes` leave it out
 * (a clip) has no toggle. It is sent only when it says another than the photo's (sameCaption: a CRLF stored is the LF the
 * box gives), with the caption read as its base; whether a caption may be left without a title is the server's to say,
 * its sentence shown.
 * Only what was typed is kept: a field that says other than the record it was drawn from (edit.drawn). One left as it was
 * takes what the file holds when the photo is read again (a Save refused, Back and Edit, a Save answered after Back), so
 * the next Save never sends back over another program's title or caption the one read before it.
 * A title, caption or date typed and left by Back or another screen is kept (state.drafts) and put back when the photo's sheet
 * opens again; only Close lets it go, and asks first. The page going while one is kept asks first too. The sheet is a
 * step of the history (mobile-screens.js), its one record of being open: Back closes it, the text kept and a removal
 * still behind its Undo, and a second Back leaves the photo; Close is a Back that lets the text go.
 *
 * A chip taken off and a tag change waiting are the photo's, by its id, not the record read: the sheet read again (Edit
 * opened again, a Save refused and read again) still leaves the chip off, and the write lands on the record it shows.
 */
import { api } from './common/api.js';
import { askOwner } from './common/dialog.js';
import { buildElement, replaceContent } from './common/dom.js';
import {
    dateTakenChange, inTurn, postOrSendAgain, readMoved, sameCaption, takenAsTyped, takeWritten
} from './common/photo-write.js';
import { baseName, pathKey } from './common/paths.js';
import { leafOf, photoAlreadyHas, sortedTags } from './common/vocabulary.js';
import { state } from './mobile-state.js';
import { chipSaid, isPerson, photoShown, photoWritten, readVocabulary, recordLanded } from './mobile-photo.js';
import { closeSheetStep, openSheetStep, whenSheet } from './mobile-screens.js';
import { showGroup, wirePencil } from './edit-toggles.js';

const byId = (id) => document.getElementById(id);
const UNDO_MS = 5000;
const MATCHES = 8;
const TYPED = ['edit-title', 'edit-caption', 'edit-date', 'edit-time'];
// What the sheet says of a Save sent once more after its file was read again (postOrSendAgain).
const SAVED_AGAIN = 'Saved, after reading the photo again: indexing, or another program, had written to its file.';

function say(text) {
    byId('edit-problem').textContent = text;
    byId('edit-problem').classList.toggle('hidden', !text);
}

/** A failure as the owner reads it: the server's sentence, or a connection that dropped. */
function why(err) {
    return err instanceof TypeError ? 'no connection. Try again.' : (err && err.message) || 'try again.';
}

/** The record the sheet shows of photo `id`, read; null when the sheet is shut, on another photo, or still reading. */
const shownOf = (id) => (state.edit && state.edit.id === id && state.edit.record) || null;

/** A line at the foot of the page that outlives the sheet: `undo` gives it an Undo; it goes after `ms`, or by `close()`. */
export function toast(text, undo = null, ms = UNDO_MS) {
    const line = buildElement('div', { className: 'edit-toast' }, [buildElement('span', { text })]);
    const close = () => line.remove();
    if (undo) {
        line.append(buildElement('button', { className: 'edit-undo', text: 'Undo', attrs: { type: 'button' } }));
        line.lastChild.addEventListener('click', () => { close(); undo(); });
    }
    byId('edit-toasts').append(line);
    window.setTimeout(close, ms);
    return close;
}

/**
 * Add `add` or take off `remove` in the file of `job` (a photo's id and path); the sheet's record of it becomes the file's.
 * Refused because the photo is not at `job.path` (409 changed_on_disk: renamed on the PC since it was read), it is read
 * again by its id and sent once more where it is now (readMoved), every write waiting for it, `job` too, naming it there;
 * refused a second time, or gone, it fails.
 */
async function writeTags(job) {
    const res = await api.fetch('/api/photos/write', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, keepalive: true,
        body: JSON.stringify({ op: 'tags', changes: { [job.path]: { id: job.id, ...job.change } } }),
    });
    const data = await res.json().catch(() => null);
    const found = await readMoved(data, [job]);
    if (found) {
        if (found[0] === null) throw new Error('this photo is no longer in the library.');
        photoMoved(job.id, found[0].path);
        job.path = found[0].path;
        return writeTags(job);
    }
    // A write that ran is answered 200 even when the photo failed: its sentence is among the `errors`.
    if (!res.ok || !data || !data.success) {
        throw new Error((data && (data.error || (data.errors && data.errors.length && data.errors[0].why))) || 'The tags were not written.');
    }
    const written = Object.entries(data.written || {}).find(([each]) => pathKey(each) === pathKey(job.path));
    if (!written) throw new Error('this file is not where the library last saw it.');
    photoWritten(job.id, { tags: written[1].tags.slice() });
    const record = shownOf(job.id);    // read again since the change was asked, or not shown: the sheet's as it is now
    if (!record) return;
    record.tags = written[1].tags.slice();
    takeWritten(record, written[1], record.tags);
    drawChips();
}

/**
 * Photo `id`'s file is at `path` now (a Save renamed it, or a tag change found it renamed on the PC): its card, the photo
 * shown, the sheet's record and every tag change waiting for it name it there.
 */
function photoMoved(id, path) {
    const card = state.photos && state.photos.cards.get(id);
    for (const held of [card, state.photo && state.photo.id === id ? state.photo : null]) {
        if (!held) continue;
        held.path = path;
        held.name = held.filename = baseName(path);
    }
    const record = shownOf(id);
    if (record) record.path = path;
    for (const each of [...state.removals, ...state.queued]) if (each.id === id) each.path = path;
}

/** A tag change of photo `id` at `path` in its turn, after every write sent before it (a Save renaming the file moves `path`). */
function tagWrite(id, path, change) {
    const job = { id, path, change };
    state.queued.push(job);
    return inTurn(state, 'writing', () => {
        state.queued = state.queued.filter((each) => each !== job);
        return writeTags(job);
    });
}

/** Send a removal waiting behind its Undo, in its turn. */
function sendRemoval(removal) {
    window.clearTimeout(removal.timer);
    removal.close();
    state.removals = state.removals.filter((each) => each !== removal);
    tagWrite(removal.id, removal.path, { remove: [removal.tag] }).catch((err) => {
        if (shownOf(removal.id)) drawChips();    // the chip is back
        toast(`Not taken off ${leafOf(removal.tag)}: ${why(err)}`, null, UNDO_MS * 2);
    });
}

/** Take `tag` off the sheet's photo in five seconds, unless Undo is tapped first. */
function removeLater(tag) {
    const removal = { id: state.edit.id, path: state.edit.record.path, tag };
    removal.close = toast(`Took off ${leafOf(tag)}.`, () => {
        window.clearTimeout(removal.timer);
        state.removals = state.removals.filter((each) => each !== removal);
        if (shownOf(removal.id)) drawChips();
    });
    removal.timer = window.setTimeout(() => sendRemoval(removal), UNDO_MS);
    state.removals.push(removal);
    drawChips();
}

function drawChips() {
    const { id, record } = state.edit;
    const going = new Set(state.removals.filter((each) => each.id === id).map((each) => each.tag));
    for (const job of state.queued) if (job.id === id) (job.change.remove || []).forEach((tag) => going.add(tag));
    const tags = sortedTags((record.tags || []).filter((tag) => !going.has(tag)));
    const chip = (tag) => buildElement('span', { className: 'edit-chip', title: tag }, [
        chipSaid(tags, tag),
        buildElement('button', { className: 'edit-chip-x', text: '×', data: { tag }, attrs: { type: 'button', 'aria-label': `Take off ${tag}` } }),
    ]);
    replaceContent(byId('edit-people'), ...tags.filter(isPerson).map(chip));
    replaceContent(byId('edit-keywords'), ...tags.filter((tag) => !isPerson(tag)).map(chip));
}

/** The library's tags that match the text typed and the photo does not hold, as buttons. */
function drawMatches() {
    const text = byId('edit-add').value.trim().toLowerCase();
    const record = state.edit && state.edit.record;
    const found = !text || !record || !state.tags ? [] : state.tags.filter((tag) => tag.toLowerCase().includes(text)
        && !photoAlreadyHas(record, tag, isPerson, state.people)).slice(0, MATCHES);
    replaceContent(byId('edit-matches'), ...found.map((tag) => buildElement('button', {
        className: 'edit-match', data: { tag }, attrs: { type: 'button' } }, [leafOf(tag),
        tag === leafOf(tag) ? null : buildElement('span', { className: 'edit-match-path', text: ` ${tag}` })])));
}

function addTag(tag) {
    const { id, record } = state.edit;
    const typed = byId('edit-add').value;
    byId('edit-add').value = '';
    drawMatches();
    say(`Adding ${leafOf(tag)}...`);
    tagWrite(id, record.path, { add: [tag] }).then(() => {
        if (shownOf(id)) say('');
    }, (err) => {
        if (!shownOf(id)) return;
        say(`Not added: ${why(err)}`);
        if (!byId('edit-add').value) byId('edit-add').value = typed;    // the text typed, to try again
    });
}

/** The Date Taken as the file holds it, as the date and time inputs answer it ('' each for a photo with none). */
function whenOf(taken) {
    const [date, time = ''] = takenAsTyped(taken).split('T');
    return { date, time };
}

/** The date and time typed, as one ("YYYY-MM-DDTHH:MM:SS"), or '' while neither field holds anything. */
function typedWhen() {
    const date = byId('edit-date').value;
    const time = byId('edit-time').value;
    return date || time ? `${date}T${time}` : '';
}

/** The Date Taken the sheet's Save sends, or null when what is typed changes nothing (photo-write.js dateTakenChange). */
const dateTyped = (record) => dateTakenChange(record.taken, typedWhen());

/** Does the caption's box say another caption than `record`'s? */
const captionTyped = (record) => !sameCaption(byId('edit-caption').value, record.caption);

/** The caption's box open (`open`) or closed, its toggle saying which. */
const showCaption = (open) => showGroup(byId('edit-caption-toggle'), byId('edit-caption'), open);

/** Do the title, the caption or the date say anything the photo does not hold? */
export function editDirty() {
    const record = state.edit && state.edit.record;
    return Boolean(record) && (byId('edit-title').value !== (record.title || '') || captionTyped(record)
        || dateTyped(record) !== null);
}

/** The fields as `record` holds them, by their ids. */
function fieldsOf(record) {
    const when = whenOf(record.taken);
    return { 'edit-title': record.title || '', 'edit-caption': record.caption || '', 'edit-date': when.date, 'edit-time': when.time };
}

/** Do field `id`'s two texts say the same? Two captions as sameCaption says (a CRLF stored is the LF the box gives). */
const sameField = (id, a, b) => (id === 'edit-caption' ? sameCaption(a, b) : a === b);

/** The fields of `typed` (by id) that say other than `against`, the fields they were typed over: what the owner typed. */
const typedOver = (typed, against) => Object.fromEntries(Object.entries(typed).filter(([id, value]) => !sameField(id, value, against[id])));

/**
 * The fields as `record` holds them, those of `typed` (by id: the text typed, kept) over them, the sheet's record of what
 * it drew (edit.drawn) its; with no `typed` (the photo first read), every field the record's and the sentence cleared.
 */
function drawRecord(record, typed = null) {
    drawChips();
    drawMatches();
    // Read again with the text kept, the sentence saying why (changed on the PC) stays over the read that went well.
    if (record.missing) say('This file is not where the library last saw it: moved or deleted on the PC.');
    else if (!typed) say('');
    // The caption's toggle is the server's to offer: a clip's `writes` leave it out.
    const captions = (record.writes || []).includes('caption');
    byId('edit-caption-toggle').classList.toggle('hidden', !captions);
    if (!captions) showCaption(false);
    const fields = { ...fieldsOf(record), ...(typed || {}) };
    for (const id of TYPED) byId(id).value = fields[id];
    state.edit.drawn = fieldsOf(record);
    // Open over a caption, or one typed (emptied too); text kept never closes it.
    const open = Boolean(byId('edit-caption').value.trim()) || Boolean(typed && 'edit-caption' in typed);
    if (open || !typed) showCaption(open);
}

/** What the title, caption and date fields say now, by their ids. */
const fieldsNow = () => Object.fromEntries(TYPED.map((id) => [id, byId(id).value]));

/** What the sheet's fields say that its record does not: the text typed, by field id. */
const typedNow = () => typedOver(fieldsNow(), state.edit.drawn);

/** Read the sheet's photo as its file is now: the record the facts under the sheet hold too (recordLanded). */
function readRecord(keepTyped = false) {
    const edit = state.edit;
    api.fetch(`/api/library/photo?id=${edit.id}`)
        .then((res) => api.answered(res, 'Could not read this photo.'))
        .then((body) => {
            if (state.edit !== edit || !body || !body.photo) return;
            const typed = keepTyped ? typedNow() : null;
            edit.record = recordLanded(edit.id, body.photo);
            drawRecord(edit.record, typed);
            if (!keepTyped) putDraftBack(edit);
        })
        .catch((err) => {
            if (state.edit === edit && !keepTyped) say(`Could not read this photo: ${why(err)}`);
        });
}

/** The title, caption and date typed on this photo before and left unsaved, back in their fields, and said so. */
function putDraftBack(edit) {
    const draft = state.drafts.get(edit.id);
    if (!draft) return;
    for (const [id, value] of Object.entries(draft)) byId(id).value = value;
    if ('edit-caption' in draft) showCaption(true);
    if (editDirty()) say('Not saved yet: the title, caption and date typed before are back. Save them, or Close to let them go.');
    else state.drafts.delete(edit.id);    // the file holds them now
}

/** Edit tapped: the sheet, a step of the history, drawn by it (sheetStep). */
function openEdit() {
    if (photoShown() !== null) openSheetStep();
}

/** The sheet over the photo shown, read as its file is now; nothing when no photo is shown. */
function showEdit() {
    const id = photoShown();
    if (id === null) return;
    // `letGo`: Close tapped, its Back on the way: the sheet shuts as it lands, without keeping what was typed.
    // `drawn`: the fields as the record last drawn holds them, which text typed is told from (drawRecord).
    state.edit = { id, record: null, drawn: null, saving: false, letGo: false };
    byId('edit-sheet').classList.remove('hidden');
    for (const id of ['edit-people', 'edit-keywords', 'edit-matches']) replaceContent(byId(id));
    for (const id of ['edit-add', ...TYPED]) byId(id).value = '';
    showCaption(false);
    byId('edit-caption-toggle').classList.add('hidden');    // offered once the photo is read (drawRecord)
    say('Reading this photo...');
    readVocabulary().then(() => {
        if (state.edit && state.edit.record) drawRecord(state.edit.record, typedNow());
    }, () => {});    // asked again at the next open
    readRecord();
}

function closeEdit() {
    state.edit = null;
    byId('edit-sheet').classList.add('hidden');
}

/** The title, caption and date typed and not saved -- the fields typed only -- kept by the photo's id for its sheet's next opening. */
function keepDraft() {
    if (!state.edit || !state.edit.record) return;    // still reading: nothing typed or read, a draft kept stays
    if (editDirty()) state.drafts.set(state.edit.id, typedNow());
    else state.drafts.delete(state.edit.id);
}

/** Every removal waiting behind its Undo, sent now in its turn. */
function sendWaiting() {
    state.removals.slice().forEach(sendRemoval);
}

/** Another photo or screen is shown: every removal waiting is sent in its turn, the sheet closes. */
export function leaveEdit() {
    keepDraft();
    sendWaiting();
    closeEdit();
}

/** The step shown has the sheet (Edit, Back or Forward onto it) or not (Back or Close off it, the text kept unless Close let it go). */
function sheetStep(open) {
    if (open && !state.edit) showEdit();
    else if (!open && state.edit) {
        if (!state.edit.letGo) keepDraft();
        closeEdit();
    }
}

/** The one Save: the title, the caption and the Date Taken, named by the stamp of the file as it was read. */
function save() {
    const edit = state.edit;
    if (!edit || !edit.record || edit.saving || !editDirty()) return;
    const record = edit.record;
    const fields = { title: byId('edit-title').value };
    if (captionTyped(record)) fields.caption = byId('edit-caption').value.trim();    // its base the caption read (baseSent)
    const date = dateTyped(record);
    if (date !== null) fields.date_taken = date;
    if (fields.date_taken && !(byId('edit-date').value && byId('edit-time').value)) {
        say('Give the date and the time it was taken.');
        return;
    }
    edit.saving = true;
    say('Saving...');
    const sent = fieldsNow();
    inTurn(state, 'writing', () => postOrSendAgain(record, fields, { request: { keepalive: true } })).then((data) => {
        record.title = fields.title;
        if (data.taken) record.taken = data.taken;
        const card = state.photos && state.photos.cards.get(edit.id);
        for (const held of [card, state.photo && state.photo.id === edit.id ? state.photo : null]) {
            if (held) Object.assign(held, { mtime: record.mtime, taken: record.taken });   // stamped as its file is now
        }
        if (data.new_path) {    // a title can rename it: a tag change of the photo still waiting names the file by its new name
            record.path = data.new_path;
            photoMoved(edit.id, data.new_path);
        }
        // The sheet that sent it still open, what is typed is in it (Back keeps it again): its draft goes. A draft kept by
        // Back while the Save was out keeps only what was typed over what the Save wrote (#3754): a field it wrote is the
        // file's now, and put back later it would be sent over what another program has written since.
        const kept = state.drafts.get(edit.id);
        const left = kept ? typedOver(kept, sent) : {};
        if (state.edit === edit || !Object.keys(left).length) state.drafts.delete(edit.id);
        else state.drafts.set(edit.id, left);
        photoWritten(edit.id, { title: record.title, taken: record.taken, path: record.path });
        if (state.edit === edit) {
            // What was typed on after Save is kept (#3754); a field as sent, or never typed in, is the file's now.
            drawRecord(record, typedOver(fieldsNow(), sent));
            say(data.readAgain ? SAVED_AGAIN : 'Saved.');
        }
    }, (err) => {
        if (state.edit !== edit) return;
        say(err.changedOnDisk ? 'Not saved: this photo changed on the PC since it was read. It was read again; your text is'
            + ' kept. Look, then Save again.' : `Not saved: ${why(err)}`);
        if (err.changedOnDisk) readRecord(true);
    }).finally(() => {
        edit.saving = false;
    });
}

export function wireEdit() {
    byId('photo-edit').addEventListener('click', openEdit);
    byId('edit-save').addEventListener('click', save);
    byId('edit-close').addEventListener('click', async () => {
        const edit = state.edit;
        if (!edit || edit.letGo) return;    // a second tap before the first one's Back lands
        if (editDirty()) {
            const answer = await askOwner({
                text: 'Close without saving the title, caption and date?',
                choices: [['close', 'Close'], ['stay', 'Keep editing']], primary: 'stay', cancel: 'stay',
            });
            // No, or a second tap's answer (the same question, one dialog) came first.
            if (answer !== 'close' || state.edit !== edit || edit.letGo) return;
        }
        edit.letGo = true;
        state.drafts.delete(edit.id);
        closeSheetStep();
    });
    byId('edit-add').addEventListener('input', drawMatches);
    wirePencil(byId('edit-caption-toggle'), byId('edit-caption'), byId('edit-caption'),
        () => Boolean(state.edit && state.edit.record) && captionTyped(state.edit.record));
    byId('edit-matches').addEventListener('click', (event) => {
        const match = event.target.closest('.edit-match');
        if (match && state.edit && state.edit.record) addTag(match.dataset.tag);
    });
    for (const id of ['edit-people', 'edit-keywords']) {
        byId(id).addEventListener('click', (event) => {
            const x = event.target.closest('.edit-chip-x');
            if (x && state.edit && state.edit.record) removeLater(x.dataset.tag);
        });
    }
    whenSheet(sheetStep);
    // The page hidden: Chrome on Android says so when another app is shown, and may then discard the tab with no pagehide.
    // The sheet stays: kept in the back-forward cache, the page comes back on the sheet's step, the sheet open.
    window.addEventListener('pagehide', sendWaiting);
    document.addEventListener('visibilitychange', () => {
        if (document.visibilityState === 'hidden') sendWaiting();
    });
    // Another library or a reload with a title, caption or date typed and not saved: the browser asks first, as Close does.
    window.addEventListener('beforeunload', (event) => {
        if (!editDirty() && !state.drafts.size) return;
        event.preventDefault();
        event.returnValue = '';
    });
}
