// What is done to a selection of faces: assign, unmatch, exclude, restore, ignore,
// undo, rename.
import { api } from './common/api.js';
import { askName, askYes, holdFocus, holdWhileAsked, releaseFocus, tellOwner } from './common/dialog.js';
import { buildElement } from './common/dom.js';
import { choicesOf, loadRules } from './common/validate.js';
import { nameProblem, personFields } from './common/vocabulary.js';
import { state } from './state.js';
import {
    btnExcludeSelected, btnReassignSelected, btnRenamePerson, btnRestoreSelected,
    btnUnmatchSelected, emptyState, faceMatchingContent, inputReassignName,
    panelContent,
} from './elements.js';
import { upper } from './hooks.js';
import { fetchKnownPeople, personGone, resolveTyped, updateURLParams } from './shared.js';
import { clearFaceDetails, updateMatchingSelectionUI } from './selection.js';
import { putFacesBack, removeFacesFromGrid, updateTabLabels } from './grid-parts.js';

const ignoreConfirmModal = document.getElementById('ignore-confirm-modal');
const ignoreConfirmText = document.getElementById('ignore-confirm-text');
const ignoreConfirmDontAsk = document.getElementById('ignore-confirm-dont-ask');
const btnIgnoreConfirmOk = document.getElementById('btn-ignore-confirm-ok');
const btnIgnoreConfirmCancel = document.getElementById('btn-ignore-confirm-cancel');
const btnIgnoreConfirmClose = document.getElementById('btn-ignore-confirm-close');
const assignUndoBar = document.getElementById('assign-undo-bar');
const assignUndoText = document.getElementById('assign-undo-text');
const btnAssignUndo = document.getElementById('btn-assign-undo');
const btnAssignUndoDismiss = document.getElementById('btn-assign-undo-dismiss');

/**
 * The person beside the one chosen in the sidebar, as it is drawn: the one before, or after for the first, as {name, id}. The
 * chosen one is found by their id when they have one (two people may be called alike).
 * It followed the server's order, which is not the order shown once the list is sorted by name.
 */
function besidePerson(name, personId = null) {
    const people = state.shownPeople.length > 0 ? state.shownPeople : (state.allPeopleWithCounts || []);
    const idx = people.findIndex(p => (personId !== null ? p.person_id === personId : p.name === name));
    if (idx === -1) return null;
    const beside = idx > 0 ? people[idx - 1] : (people.length > 1 ? people[idx + 1] : null);
    return beside ? { name: beside.name, id: beside.person_id !== undefined ? beside.person_id : null } : null;
}

// ---- Excluding faces ---------------------------------------------------
// A race photograph is mostly strangers, and detection occasionally returns
// something that is not a face. Left in the database they cluster, vote, and drag
// a person's centroid around. Excluding keeps the row and the crop but takes the
// face out of identity work entirely; it is reversible from the Excluded bucket.
//
// The reasons are the server's: /api/rules publishes them as the "exclusion reason" kind's
// choices (web/common/validate.js), the first of them the default, which the server gives a
// reason left empty. The page offers every one but the reason it gives when a cluster is
// ignored, which it names (tests/test_rules_have_one_owner.py holds it to the service's).
export const EXCLUDE_IGNORED_CLUSTER = 'ignored cluster';

/** The reasons to ask the person about: the published choices, less the one an ignored cluster is given. */
function offeredReasons() {
    return (choicesOf('exclusion reason') || []).filter(reason => reason !== EXCLUDE_IGNORED_CLUSTER);
}

/**
 * Ask why, with buttons rather than a text box.
 *
 * The reason takes no part in matching -- it is only ever read back as a label --
 * and these four answers cover every exclusion in this library. Typing one of them
 * hundreds of times is a tax on the fastest action in the app, and free text
 * produced "fuzzy" and "wrong person" beside "bad crop": three ways of recording
 * two things.
 *
 * Resolves to a reason, or null if the question was declined.
 */
function askExcludeReason(count) {
    const modal = document.getElementById('exclude-reason-modal');
    const choices = document.getElementById('exclude-reason-choices');
    if (!modal || !choices) {
        // Nothing to ask with; fall back rather than block the exclusion: the server gives its default.
        return Promise.resolve('');
    }
    // The choices are the server's: wait for them if they have not arrived. With none, nothing is decided here.
    return loadRules().then(() => {
        const reasons = offeredReasons();
        if (!reasons.length) {
            tellOwner('The reasons to exclude a face could not be loaded from the server: try again in a moment.');
            return null;
        }
        return askWith(reasons, count, modal, choices);
    });
}

function askWith(reasons, count, modal, choices) {
    const title = document.getElementById('exclude-reason-title');
    if (title) {
        title.textContent = count === 1
            ? 'Why exclude this face?'
            : `Why exclude these ${count} faces?`;
    }

    return new Promise(resolve => {
        let settled = false;
        const finish = (value) => {
            if (settled) return;
            settled = true;
            modal.classList.add('hidden');
            releaseFocus(modal);
            resolve(value);
        };

        choices.innerHTML = '';
        reasons.forEach(reason => {
            const button = document.createElement('button');
            button.className = 'exclude-reason-choice';
            button.dataset.reason = reason;
            button.textContent = reason;
            button.addEventListener('click', () => finish(reason));
            choices.appendChild(button);
        });

        const cancel = document.getElementById('btn-exclude-reason-cancel');
        const close = document.getElementById('btn-exclude-reason-close');
        if (cancel) cancel.onclick = () => finish(null);
        if (close) close.onclick = () => finish(null);
        modal.onclick = (e) => { if (e.target === modal) finish(null); };

        modal.classList.remove('hidden');
        // Escape declines: no face is excluded. The first reason has the focus.
        holdFocus(modal, { cancel: () => finish(null), focus: choices.querySelector('button') });
    });
}

/** The server's own words for a refused exclusion, else a plain sentence. */
async function exclusionWhy(res) {
    try {
        const body = await res.json();
        return (body && (body.error || body.message)) || 'Exclude failed';
    } catch (error) {
        return 'Exclude failed';
    }
}

/** Resolves to the ids the server excluded (some may be left: a photo that could not be written), false when it did not. */
export function postExcludeBulk(faceIds, presetReason) {
    if (!faceIds.length) return Promise.resolve(false);
    // A caller that has already asked the question passes the reason in, rather
    // than putting a second modal in front of the same decision.
    if (presetReason === undefined) {
        return askExcludeReason(faceIds.length).then(chosen => {
            if (chosen === null) return false;   // declined
            return postExcludeBulk(faceIds, chosen);
        });
    }
    const reason = presetReason;

    state.writing.exclude = true;
    if (btnExcludeSelected) {
        btnExcludeSelected.disabled = true;
        btnExcludeSelected.textContent = 'Excluding...';
    }
    return api.fetch('/api/faces/exclude', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        // A selection is ruled out as one batch on the server: the faces, and the people they were named taken off their
        // photos unless another face of the photo is them; this request waits for the end (the strip shows how far it is).
        body: JSON.stringify({ face_ids: faceIds, reason: (reason || '').trim(), bulk: true })
    })
    .then(async res => {
        if (!res.ok) throw new Error(await exclusionWhy(res));
        return res.json();
    })
    .then(data => {
        state.lastAssignChange = data && data.change ? { change: data.change, kind: 'ignore', plain: data.plain || [] } : null;
        // The faces the server left (their photo could not be written, the batch was stopped) stay where they are.
        const left = new Set((data && data.left) || []);
        const done = faceIds.filter(id => !left.has(id));
        const excluded = new Set(done);
        state.activePersonFaces = state.activePersonFaces.filter(f => !excluded.has(f.id));
        // In place. Rebuilding the grid to account for a handful of cards leaving
        // meant recreating every card on screen -- ten seconds for Unknown Faces.
        removeFacesFromGrid(done);
        updateTabLabels();
        clearFaceDetails();
        // Go through the mode dispatcher so the sidebar always matches Tune target.
        upper.refreshSidebarQuietly();
        // Said, not thrown: the faces are ruled out all the same. Said over the grid they left; what the caller does next
        // (Undo offered, its time running) waits for its OK, as it waited for the browser's alert.
        return data && data.warning ? tellOwner(data.warning).then(() => done) : done;
    })
    .catch(err => {
        console.error(err);
        tellOwner('Error excluding faces: ' + err.message);
        return false;
    })
    .finally(() => {
        state.writing.exclude = false;
        updateMatchingSelectionUI();
    });
}

function postRestoreBulk(faceIds, { undo = false } = {}) {
    if (!faceIds.length) return;
    state.writing.restore = true;
    if (btnRestoreSelected) {
        btnRestoreSelected.disabled = true;
        btnRestoreSelected.textContent = 'Restoring...';
    }
    api.fetch('/api/faces/restore', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ face_ids: faceIds })
    })
    .then(res => {
        if (!res.ok) throw new Error('Restore failed');
        return res.json();
    })
    .then(() => {
        if (undo) {
            // Undoing an ignore: the faces come back to the grid they left.
            putFacesBack(faceIds);
        } else {
            // Restoring from Excluded: they leave this grid, in place. This rebuilt
            // every card on screen to account for the few that went.
            const leaving = new Set(faceIds);
            state.activePersonFaces = state.activePersonFaces.filter(f => !leaving.has(f.id));
            removeFacesFromGrid(faceIds);
        }
        updateMatchingSelectionUI();
        clearFaceDetails();
        // Go through the mode dispatcher so the sidebar always matches Tune target.
        upper.refreshSidebarQuietly();
    })
    .catch(err => {
        console.error(err);
        tellOwner('Error restoring faces: ' + err.message);
    })
    .finally(() => {
        state.writing.restore = false;
        updateMatchingSelectionUI();
    });
}

// POST bulk unmatch to backend API
function postUnmatchBulk(faceIds) {
    state.writing.unmatch = true;
    btnUnmatchSelected.disabled = true;
    const originalText = btnUnmatchSelected.textContent;
    btnUnmatchSelected.textContent = 'Unmatching...';

    return api.fetch('/api/faces/unmatch-bulk', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json'
        },
        // An unmatch records "nobody".
        body: JSON.stringify({ face_ids: faceIds })
    })
    .then(res => {
        if (!res.ok) throw new Error('Bulk unmatch operation failed');
        return res.json();
    })
    .then(data => {
        if (data.warning) tellOwner(data.warning);
        if (data.success) {
            // In place: only the cards that left (not the faces the server left as they were). This removed them and then
            // rebuilt every card on screen as well.
            const left = new Set(data.left || []);
            const leaving = new Set(faceIds.filter(id => !left.has(id)));
            state.activePersonFaces = state.activePersonFaces.filter(f => !leaving.has(f.id));
            removeFacesFromGrid([...leaving]);

            // Update tab counts
            updateTabLabels();

            updateMatchingSelectionUI();
            clearFaceDetails();

            // Check if the person is going to be removed after unmatching
            const willBeRemoved = (state.activePersonFaces.length === 0);
            if (willBeRemoved) {
                const prior = besidePerson(state.activePersonName, state.activePersonId);

                if (prior) {
                    upper.selectPerson(prior.name, null, false, false, prior.id);
                } else {
                    state.activePersonName = null;
                    state.activePersonId = null;
                    updateURLParams();
                    emptyState.classList.remove('hidden');
                    panelContent.classList.add('hidden');
                    faceMatchingContent.classList.add('hidden');
                }
            }

            // Fetch updated sidebar counts in background silently
            upper.fetchPeopleWithCounts(true, true);
        } else {
            tellOwner('Failed to unmatch faces');
            updateMatchingSelectionUI();
        }
    })
    .catch(err => {
        console.error('Error during bulk unmatch:', err);
        tellOwner('Error during bulk unmatch: ' + err.message);
    })
    .finally(() => {
        state.writing.unmatch = false;
        updateMatchingSelectionUI();
    });
}

// POST bulk match to backend API
/**
 * Report an assignment made without asking first, and offer it back.
 *
 * This is what makes a one-click assign reasonable: the way back is also one
 * click, and it is put in front of you rather than left to be found. It hides
 * itself after a while, because an undo offered forever starts to read as an
 * unfinished job rather than a safety net.
 */
//: Remembered across sessions: this is clicked constantly, and being asked every
//: time is the friction the undo exists to make unnecessary.
const IGNORE_CONFIRM_KEY = 'tagtuner.confirmIgnoreCluster';

function shouldConfirmIgnore() {
    try {
        return localStorage.getItem(IGNORE_CONFIRM_KEY) !== 'never';
    } catch (e) {
        return true;   // no storage: keep asking, which is the safe direction
    }
}

export function askBeforeIgnoring(faceCount, photoCount, proceed) {
    if (!shouldConfirmIgnore() || !ignoreConfirmModal) {
        proceed();
        return;
    }
    state.pendingIgnore = proceed;
    ignoreConfirmText.textContent =
        `${faceCount} face${faceCount !== 1 ? 's' : ''} from `
        + `${photoCount} photo${photoCount !== 1 ? 's' : ''} will stop being offered `
        + `as a match for anyone. A face that is named also loses its name, and its person is taken off the photo`
        + `'s tags (written into the file) unless another face of the photo is them. Undo, offered for 20 seconds, `
        + `puts the faces back with their names and the tags back in the files.`;
    if (ignoreConfirmDontAsk) ignoreConfirmDontAsk.checked = false;
    ignoreConfirmModal.classList.remove('hidden');
    holdFocus(ignoreConfirmModal, { cancel: closeIgnoreConfirm });
}

function closeIgnoreConfirm() {
    if (ignoreConfirmModal) ignoreConfirmModal.classList.add('hidden');
    releaseFocus(ignoreConfirmModal);
    state.pendingIgnore = null;
}

/** Undo the last assign or ignore: the journal's undo of its change (POST /api/history/<change>/undo, as History's), then put its faces back in the grid they left. */
function undoAssignment(faceIds, change, kind, plain = []) {
    // Synchronous on the server (the files a few at a time): the bar says so, stays until it ends, and cannot be pressed twice.
    if (state.assignUndoTimer) {
        clearTimeout(state.assignUndoTimer);
        state.assignUndoTimer = null;
    }
    const was = assignUndoText ? assignUndoText.textContent : '';
    if (assignUndoText) assignUndoText.textContent = 'Undoing...';
    if (btnAssignUndo) btnAssignUndo.disabled = true;
    api.fetch(`/api/history/${change}/undo`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ apply: true })
    })
    .then(async res => {
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data.error || data.description || 'Undo failed');
        return data;
    })
    .then(data => {
        hideAssignUndo();
        if (btnAssignUndo) btnAssignUndo.disabled = false;
        const refused = (data.errors || []).length;
        const facesLeft = data.faces_left || 0;
        if (refused || facesLeft) {
            // A file changed since is never overwritten, and a face somebody changed since is not put back: they stay as they are.
            tellOwner(`${refused} photo(s) and ${facesLeft} face(s) could not be put back (changed since); they were left as they are.`);
        }
        if (kind === 'ignore' && plain.length) {
            // The faces that carried no name had no photo to write: the faces' own call restores them (and puts them back in the grid).
            postRestoreBulk(plain, { undo: true });
        }
        // Which cards are back, after a refusal, is the server's to say: the person is read again, which redraws what
        // putFacesBack puts back (and tells the decision view, which shows them first).
        if ((refused || facesLeft) && state.activePersonName) {
            upper.selectPerson(state.activePersonName, null, false, false, state.activePersonId);
        }
        const apart = new Set(plain);
        putFacesBack(faceIds.filter(id => !apart.has(id)));
        clearFaceDetails();
        upper.fetchPeopleWithCounts(true, true);
        updateMatchingSelectionUI();
    })
    .catch(err => {
        console.error(err);
        tellOwner('Could not undo: ' + err.message);
        state.assignUndoChange = { change, kind };
        if (assignUndoText) assignUndoText.textContent = was;
        if (btnAssignUndo) btnAssignUndo.disabled = false;
    });
}

export function offerAssignUndo(faceIds, name, kind) {
    if (!assignUndoBar) return;
    if (state.assignUndoTimer) clearTimeout(state.assignUndoTimer);

    const n = faceIds.length;
    assignUndoText.textContent = kind === 'ignore'
        ? `Ignored ${n} face${n !== 1 ? 's' : ''} (Undo puts back their names and tags)`
        : `Assigned ${n} face${n !== 1 ? 's' : ''} to ${name}`;
    assignUndoBar.classList.remove('hidden');
    assignUndoBar.dataset.faceIds = JSON.stringify(faceIds);
    assignUndoBar.dataset.undoKind = kind || 'assign';
    // The bar undoes the change it was offered for: a later Assign Selected moves lastAssignChange, not this.
    state.assignUndoChange = state.lastAssignChange;

    state.assignUndoTimer = setTimeout(() => {
        assignUndoBar.classList.add('hidden');
        state.assignUndoTimer = null;
    }, 20000);
}

/** Z on a decision (decide.js): the Undo bar's undo, when it offers one now. False when it offers none. */
export function undoTheLastChange() {
    if (!assignUndoBar || assignUndoBar.classList.contains('hidden') || btnAssignUndo.disabled) return false;
    btnAssignUndo.click();
    return true;
}

function hideAssignUndo() {
    if (state.assignUndoTimer) {
        clearTimeout(state.assignUndoTimer);
        state.assignUndoTimer = null;
    }
    if (assignUndoBar) assignUndoBar.classList.add('hidden');
}

/**
 * Faces named as a name typed: who it is (resolveTyped asks which of two people called alike), then the question for a person
 * (`sure(name)`; none without `sure`) or, for a name no tag has, the new-person question (`create(name)`), then postMatchBulk;
 * `undo` offers the Undo bar for the faces named. `faceIds` may be a function, read once the questions are answered (faces may
 * have left meanwhile). Resolves to the ids named, null when nothing was written, `declined` when a question was declined. The
 * one way the selection bar, Assign Cluster and a decision's Someone else (decide.js) name faces as a name typed.
 */
export function nameAsTyped(typed, faceIds, { sure = null, create, yes = 'Assign', stay = false, undo = false, declined = null }) {
    return resolveTyped(typed).then(found => {
        if (!found) return declined;
        const name = found.person ? found.person.name : found.name;
        const question = found.person ? (sure ? sure(name) : null) : create(name);
        return (question ? askYes(question, { yes }) : Promise.resolve(true)).then(agreed => {
            if (!agreed) return declined;
            const ids = typeof faceIds === 'function' ? faceIds() : faceIds;
            if (!ids.length) return declined;
            return postMatchBulk(ids, found.person || found.name, { stay }).then(named => {
                if (undo && named && named.length) offerAssignUndo(named, name, 'assign');
                return named;
            });
        });
    });
}

// `who` is a person ({id, name, ...}: named by the id of their node, the only way to name one of two people called alike) or a
// name no tag has (a new person). `stay`: the person is kept chosen when their last face is named (a decision, decide.js,
// offers the next person itself), else the one beside them is opened.
export function postMatchBulk(faceIds, who, { stay = false } = {}) {
    const problem = nameProblem(typeof who === 'string' ? who : who.name);
    if (problem) {
        tellOwner(problem);
        return Promise.resolve(null);
    }
    btnReassignSelected.disabled = true;
    const originalText = btnReassignSelected.textContent;
    btnReassignSelected.textContent = 'Assigning...';

    // Returned so a caller assigning several people can wait for one before
    // starting the next; each success rebuilds the grid underneath them.
    return api.fetch('/api/faces/match-bulk', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json'
        },
        body: JSON.stringify({ face_ids: faceIds, ...personFields(who) })
    })
    .then(async res => {
        if (!res.ok) {
            let errMsg = 'Bulk matching failed';
            try {
                const errData = await res.json();
                if (errData && errData.error) errMsg = errData.error;
            } catch(e) {}
            const failure = new Error(errMsg);
            failure.status = res.status;
            throw failure;
        }
        return res.json();
    })
    .then(data => {
        if (data.success) {
            // What the server says it named. It leaves an excluded face alone --
            // naming one is how a face ends up both ruled out and claimed -- so
            // this can be fewer than were sent. A face already under this name
            // is not in it either: it leaves the grid, but Undo must not unname it.
            const assignedIds = Array.isArray(data.matched_ids)
                ? data.matched_ids.map(Number)
                : faceIds;
            const skippedIds = new Set(Array.isArray(data.skipped_excluded)
                ? data.skipped_excluded.map(Number) : []);
            // A face the server could not name (its photo's file could not be written, or the job stopped) stays where it is.
            const notNamed = new Set(Array.isArray(data.not_named) ? data.not_named.map(Number) : []);
            const leavingIds = faceIds.filter(id => !skippedIds.has(id) && !notNamed.has(id));
            state.lastAssignChange = data.change ? { change: data.change, kind: 'assign' } : null;
            const skipped = skippedIds.size;
            // The server's warning and the faces it left excluded, said as one: a second sentence would close the first.
            const said = [data.warning, skipped ? `${skipped} of these faces ${skipped !== 1 ? 'were' : 'was'} `
                + `excluded, so ${skipped !== 1 ? 'they were' : 'it was'} not `
                + `assigned. Restore from the Excluded bucket first to name `
                + `${skipped !== 1 ? 'them' : 'it'}.` : ''].filter(Boolean).join(' ');
            const leaving = new Set(leavingIds);
            state.activePersonFaces = state.activePersonFaces.filter(f => !leaving.has(f.id));

            // Update tab counts
            updateTabLabels();

            // In place: the cards that left are the only ones that changed, and
            // rebuilding the rest cost ten seconds on a grid this size.
            removeFacesFromGrid(leavingIds);

            // Clear the reassign name field
            if (inputReassignName) {
                if (state.mode !== 'unmatched-faces') {
                    inputReassignName.value = '';
                }
            }
            updateMatchingSelectionUI();
            clearFaceDetails();

            // Check if the person is going to be removed after matching
            const willBeRemoved = (state.activePersonFaces.length === 0);
            if (willBeRemoved && !stay) {
                const prior = besidePerson(state.activePersonName, state.activePersonId);

                if (prior) {
                    upper.selectPerson(prior.name, null, false, false, prior.id);
                } else {
                    state.activePersonName = null;
                    state.activePersonId = null;
                    updateURLParams();
                    emptyState.classList.remove('hidden');
                    panelContent.classList.add('hidden');
                    faceMatchingContent.classList.add('hidden');
                }
            }

            // Fetch updated sidebar counts and known people in background silently
            upper.fetchPeopleWithCounts(true, true);
            fetchKnownPeople();
            // The ids actually named, so a caller offers Undo for exactly those: said over the grid they left, and the
            // caller's next step (Undo offered, the next person of a selection assigned by badge) waits for its OK.
            return said ? tellOwner(said).then(() => assignedIds) : assignedIds;
        } else {
            return tellOwner('Failed to reassign faces.').then(() => null);
        }
    })
    .catch(err => {
        console.error('Error in bulk reassign:', err);
        personGone(err.status);
        return tellOwner('Error reassigning faces: ' + err.message).then(() => null);
    })
    .finally(() => {
        btnReassignSelected.disabled = false;
        btnReassignSelected.textContent = originalText;
        updateMatchingSelectionUI();
    });
}

// POST rename person to backend API
function postRenamePerson(oldName, newName, personId = null) {
    const problem = nameProblem(newName);
    if (problem) {
        tellOwner(problem);
        return;
    }
    if (btnRenamePerson) btnRenamePerson.disabled = true;      // how far a long rename has got is the shared strip's (batch-strip.js)

    return api.fetch('/api/person/rename', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json'
        },
        body: JSON.stringify(personId !== null ? { person_id: personId, old_name: oldName, new_name: newName } : { old_name: oldName, new_name: newName })
    })
    .then(async res => {
        if (!res.ok) {
            // The server's own words: "merge them instead", a stale person.
            let said = 'Rename operation failed';
            try {
                const body = await res.json();
                if (body && (body.error || body.description)) said = body.error || body.description;
            } catch (e) { /* the generic sentence */ }
            const failure = new Error(said);
            failure.status = res.status;
            throw failure;
        }
        return res.json();
    })
    .then(data => {
        if (data.success) {
            // Some photo files may not have been rewritten; they still name the old spelling.
            if (data.warning) tellOwner('Renamed, but ' + data.warning);
            // Update selection state to new name
            state.activePersonName = newName;
            state.lastLoadedPersonName = null;
            updateURLParams();
            
            // Refresh sidebar and known people lists
            upper.fetchPeopleWithCounts();
            fetchKnownPeople();
        } else {
            tellOwner(data.renamed === false ? 'Not renamed: ' + data.error : 'Failed to rename person');
        }
    })
    .catch(err => {
        console.error('Error renaming person:', err);
        tellOwner('Error renaming person: ' + err.message);
        personGone(err.status);
    })
    .finally(() => {
        if (btnRenamePerson) btnRenamePerson.disabled = false;
    });
}

// Its listeners, which main.js adds once the page has loaded.
export function wireAssign() {
    if (btnUnmatchSelected) {
        btnUnmatchSelected.addEventListener('click', () => {
            if (state.selectedFaceIds.length === 0) return;
            // The faces the question names; the button held while it is open (Decided 5).
            const ids = state.selectedFaceIds.slice();
            holdWhileAsked(btnUnmatchSelected, () => askYes(`Are you sure you want to unmatch the ${ids.length} selected face(s)?`,
                { yes: 'Unmatch' }).then((yes) => (yes ? postUnmatchBulk(ids) : null)));
        });
    }
    if (inputReassignName) {
        inputReassignName.addEventListener('input', () => {
            // Typed over: the name is the user's now, and stops being tied to
            // whichever face's badge put it there.
            state.nameFilledForFaceIds = null;
            updateMatchingSelectionUI();
        });
    }
    if (btnReassignSelected) {
        btnReassignSelected.addEventListener('click', () => {
            const name = inputReassignName.value.trim();
            if (state.selectedFaceIds.length === 0) return;

            // Nothing typed, and the selection disagrees about who it is: send each
            // face to the person its own badge names.
            if (!name && btnReassignSelected.dataset.byBadge) {
                const byName = new Map();
                state.selectedFaceIds.forEach(id => {
                    const person = state.suggestionByFaceId.get(id);
                    if (!person) return;
                    if (!byName.has(person)) byName.set(person, []);
                    byName.get(person).push(id);
                });
                if (byName.size === 0) return;

                const summary = [...byName.entries()]
                    .map(([person, ids]) => `${ids.length} to ${person}`).join(', ');
                const unmatched = state.selectedFaceIds.length
                    - [...byName.values()].reduce((n, ids) => n + ids.length, 0);
                const note = unmatched
                    ? `

${unmatched} selected face(s) resemble nobody yet and are left alone.`
                    : '';
                // One at a time. Each assignment rebuilds the grid and clears the
                // selection on success, so sending them together had them racing --
                // the first to return wiped the state the others were working from.
                const runs = [...byName.entries()];
                const next = (i) => {
                    if (i >= runs.length) return null;
                    const [person, ids] = runs[i];
                    // The badge's label finds its person again (two people called alike have different labels).
                    return resolveTyped(person).then(found => (found ? postMatchBulk(ids, found.person || found.name) : null))
                        .then(() => next(i + 1));
                };
                holdWhileAsked(btnReassignSelected, () => askYes(`${summary}${note}`,
                    { title: 'Assign each face to the person it matches?', yes: 'Assign' }).then((yes) => (yes ? next(0) : null)));
                return;
            }

            if (!name) return;
            // Who the text is: a person (the id travels), after asking which when two have the name; or a new one.
            const ids = state.selectedFaceIds.slice();
            holdWhileAsked(btnReassignSelected, () => nameAsTyped(name, ids, {
                sure: who => `Are you sure you want to assign the ${ids.length} selected face(s) to "${who}"?`,
                create: who => `"${who}" is not currently in the database. Do you want to create a new person tag and assign it to the selected face(s)?`,
            }));
        });
    }

    if (btnRenamePerson) {
        btnRenamePerson.addEventListener('click', () => {
            if (!state.activePersonName) return;
            const row = (state.allPeopleWithCounts || []).find(each => state.activePersonId !== null
                ? each.person_id === state.activePersonId : each.name === state.activePersonName);
            const shownAs = row && row.person ? row.person.name : state.activePersonName;
            // The person the questions name, renamed on their answers (askName trims, and an empty name is no answer).
            const oldName = state.activePersonName;
            const personId = state.activePersonId;
            holdWhileAsked(btnRenamePerson, async () => {
                const newName = await askName(`Rename person "${shownAs}" to:`, oldName);
                if (!newName || newName === oldName) return;
                if (!(await askYes(`Are you sure you want to rename "${shownAs}" to "${newName}"? This will update all of their matched face tags and photo metadata.`, { yes: 'Rename' }))) return;
                return postRenamePerson(oldName, newName, personId);
            });
        });
    }

    if (btnExcludeSelected) {
        btnExcludeSelected.addEventListener('click', () => {
            if (state.selectedFaceIds.length) postExcludeBulk(state.selectedFaceIds);
        });
    }
    if (btnRestoreSelected) {
        btnRestoreSelected.addEventListener('click', () => {
            if (state.selectedFaceIds.length) postRestoreBulk(state.selectedFaceIds);
        });
    }

    if (btnIgnoreConfirmOk) {
        btnIgnoreConfirmOk.addEventListener('click', () => {
            if (ignoreConfirmDontAsk && ignoreConfirmDontAsk.checked) {
                try {
                    localStorage.setItem(IGNORE_CONFIRM_KEY, 'never');
                } catch (e) { /* the preference just will not stick */ }
            }
            const proceed = state.pendingIgnore;
            closeIgnoreConfirm();
            if (proceed) proceed();
        });
    }
    if (btnIgnoreConfirmCancel) btnIgnoreConfirmCancel.addEventListener('click', closeIgnoreConfirm);
    if (btnIgnoreConfirmClose) btnIgnoreConfirmClose.addEventListener('click', closeIgnoreConfirm);

    if (btnAssignUndo) {
        btnAssignUndo.addEventListener('click', () => {
            let ids = [];
            try {
                ids = JSON.parse(assignUndoBar.dataset.faceIds || '[]');
            } catch (e) { /* nothing to undo */ }
            const kind = assignUndoBar.dataset.undoKind || 'assign';
            if (!ids.length) return hideAssignUndo();
            // The journal's change is undone: the faces as they were AND the photo files it wrote.
            const last = state.assignUndoChange;
            if (last && last.kind === kind) {
                state.assignUndoChange = null;
                undoAssignment(ids, last.change, kind, last.plain || []);
                return;
            }
            hideAssignUndo();
            // Faces that carried no name wrote no photo, so there is no change: an exclusion is restored (an assignment always has one).
            if (kind === 'ignore') postRestoreBulk(ids, { undo: true });
        });
    }
    if (btnAssignUndoDismiss) {
        btnAssignUndoDismiss.addEventListener('click', hideAssignUndo);
    }
}
