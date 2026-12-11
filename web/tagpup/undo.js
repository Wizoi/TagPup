// TagPup's page: Ctrl+Z -- the last Ctrl+D copy or Apply All taken back by the journal's undo of the
// change its reply named (POST /api/history/<id>/undo, one ask to apply it, which the server rehearses first and refuses
// with nothing written: the History page's route and refusals, tagpup.services.journal), never by a diff of the page's own (docs/plans/workbench-cut-4-one-bulk-edit-path.md, cut 4b).
// A bulk edit is undone from History only. The header has no Undo button: one click away, it was too easy to hit, and
// History holds every change (owner, 2026-12-11).
//
// `state.lastUndoable` is one step deep: {label, changes: [change id], why, asked}. `changes` holds one id, or an Apply
// All's and those of the attempts it is a Retry of (#879), undone newest first. A write that wrote its files only (a
// folder the library does not hold: no journal change) leaves `why` instead, and Ctrl+Z says why it cannot;
// one that wrote nothing leaves the record before it. The undo takes its turn in the photo write queue (edits.js), after
// every write clicked before it: Ctrl+Z pressed while Ctrl+D's write is out takes back that write. An undo that changed
// something, or whose answer did not come, is stamped for the pages open elsewhere (web/common/changed-elsewhere.js)
// and the stamp reads again what this page shows, through the follower that reads the History page's undo (follow.js).
import { api } from './common/api.js';
import { stampChanged } from './common/changed-elsewhere.js';
import { undoRefusal } from './common/undo-answer.js';
import { state } from './state.js';
import { setStatus } from './status.js';
import { queuePhotoWrite } from './edits.js';
import { libraryName } from './looking.js';

/**
 * A write Undo may take back, as its reply named it: `change`, the journal's change of the photos it wrote (null: none),
 * `wrote`, how many photos it wrote, `earlier`, the changes of the attempts it is a Retry of. Returns the changes the
 * record holds now, [] when it holds none of this write's.
 */
export function recordUndo(label, { change = null, wrote = 0, earlier = [] } = {}) {
    const changes = Number.isInteger(change) ? [...earlier, change] : earlier.slice();
    if (changes.length) {
        state.lastUndoable = { label, changes };
    } else if (wrote) {
        state.lastUndoable = { label, changes: [], why: `No Undo: ${label} was written to the files only (${libraryName()} `
            + 'does not hold the folder), and History cannot take it back.' };
    }
    return changes;
}

/** What a write's status line says of its Undo: `fileOnly`, how many photos it wrote to their files only. */
export function undoSaid(change, fileOnly = 0) {
    if (!Number.isInteger(change)) return fileOnly ? ': written to the files only, so there is no Undo' : '';
    return fileOnly ? `: Ctrl+Z takes it back, but for the ${fileOnly} written to their files only` : ': Ctrl+Z to undo';
}

/**
 * Ctrl+Z. A press while an undo is asked asks nothing more: two presses are one undo. With nothing
 * recorded and no write out, it says so at once; else the undo waits its turn behind the writes clicked before it.
 */
export function undoLastOperation() {
    const record = state.lastUndoable;
    if (record && record.why) {
        setStatus('ready', record.why);
        return Promise.resolve(false);
    }
    if (record && record.asked) return Promise.resolve(false);
    if (!record && !state.detailSaveInFlight) {
        setStatus('ready', 'Nothing to undo');
        return Promise.resolve(false);
    }
    if (record) record.asked = true;
    return queuePhotoWrite(() => [], undoInTurn, record ? `Undo: ${record.label}` : 'Undo');
}

/** The undo of `change`, applied: the server rehearses it first and refuses it, nothing written (file_changes._undo). */
function askUndo(change) {
    return api.json(`/api/history/${change}/undo`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ apply: true }),
    });
}

/** The record as the undo leaves it: offered again (refused, nothing more written) or gone. */
function settle(record, offered) {
    if (state.lastUndoable === record) state.lastUndoable = offered ? { ...record, asked: false } : null;
}

/**
 * An undo changed what the library holds: it is stamped, so the other pages follow when next looked at and this one
 * reads again what it shows at once (follow.js, the History page's undo's follower), then says `sentence` (a folder's
 * scan says Ready as it lands, so it is said again then, as a Delete's end is: folder.js afterScan). The write queue's
 * entry keeps it (`entry.label`), where the status line's later sentences do not reach.
 */
function followUndo(entry, kind, sentence) {
    const say = () => setStatus(kind, sentence, { transient: kind === 'ready' });
    entry.label = sentence;
    say();
    if (!state.library && state.scannedFolder) state.afterScan = say;
    stampChanged('undone');
}

/**
 * The undo at its turn, of the record standing then: each change newest first, one ask each. A refusal of the first
 * stops it, saying why, and Undo is offered again (Ctrl+Z is the Retry), but for one of a change not applied any more
 * (`not_applied`), which History holds; one of an earlier attempt, after a newer one was
 * undone, says what was put back, and what is left is History's (#4060), as an undo begun and stopped part-way does. An
 * answer that did not come may have been made,
 * so the page reads again and says it could not tell. Resolves true: what it did is said on the status line.
 */
async function undoInTurn(entry) {
    const record = state.lastUndoable;
    if (!record || record.why) {
        setStatus('ready', record ? record.why : 'Nothing to undo');
        return true;
    }
    record.asked = true;
    setStatus('busy', `Undoing: ${record.label}...`);
    let put = 0;
    let applied = false;
    const notPut = [];
    const said = () => `Undone: ${record.label}, ${put} put back${notPut.length ? `; not undone: ${notPut.join('; ')}` : ''}`;
    for (const change of record.changes.slice().reverse()) {
        let answer;
        try {
            answer = await askUndo(change);
        } catch (err) {
            console.error('Could not undo:', err);
            settle(record, false);
            const unknown = 'was undone: History shows what the library holds now.';
            followUndo(entry, 'error', applied ? `${said()}; could not tell whether its earlier attempt ${unknown}`
                : `Could not tell whether ${record.label} ${unknown}`);
            return true;
        }
        const why = undoRefusal(answer);
        if (why && !applied) {
            // Refused for good (`not_applied`: undone already, or not finished): no Undo that every press refuses.
            const lasting = Boolean(answer && answer.not_applied);
            settle(record, !lasting);
            entry.label = `Cannot undo ${record.label}: ${lasting ? `${why.replace(/\.$/, '')}. History holds it.` : why}`;
            setStatus('error', entry.label, { transient: false });
            return true;
        }
        if (why) {
            settle(record, false);
            followUndo(entry, 'error', `${said()}; its earlier attempt was not undone: ${why.replace(/\.$/, '')}. History shows what is left.`);
            return true;
        }
        applied = true;
        record.changes = record.changes.filter(id => id !== change);
        put += answer.changed || 0;
        notPut.push(...(answer.errors || []).map(e => `${e.what}: ${e.why}`));
        if (answer.refused) {
            // Begun and stopped part-way: the library's next settle puts the rest back, and History shows it.
            settle(record, false);
            followUndo(entry, 'error', `${said()}; then it stopped: ${answer.refused.replace(/\.$/, '')}. History shows what is left.`);
            return true;
        }
    }
    settle(record, false);
    followUndo(entry, notPut.length ? 'error' : 'ready', said());
    return true;
}
