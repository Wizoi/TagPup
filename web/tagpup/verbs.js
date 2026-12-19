// TagPup's page: what the thing open offers, verb by verb -- ONE table, the single owner of "this verb in this view"
// (docs/plans/workbench-cut-2-every-verb.md). Where the page stands, each verb is on; off, with why; off with Add to the
// library beside it (it needs a row of the library's, and the folder open is not the library's); or not offered there.
//
// Where the page stands is read from state.library and state.scannedFolder -- never from the head's text (#4051) -- and
// from what the server said of the folder open (the membership reply, membership.js; looking.js isJustLooking). paintVerbs()
// paints every verb's control from the table and is called whenever one of those changes: library-view.js libraryChanged,
// the head's one painter, which every change of the folder, the view and the membership reaches. A click on a control of
// a verb that is not on is held (heldBack: membership.js's guard), and the face boxes ask offered('faces') (face-boxes.js).
// Suggest works on a folder (looking.js workFolder): a held folder's view offers it, a keyword, person or date view
// holds it off with why (cut 2c, Decided 1).
import { state } from './state.js';
import { isJustLooking, libraryName, suggestOnlyLooks, workFolder } from './looking.js';
import { isIdSelected, selectionCount } from './selected.js';
import { gatheringMade, isCandidate } from './gathering-view.js';
import { albumsShown } from './common/features.js';
import {
    btnAddOpenFolder, btnCollectFolder, btnGatherFolder, btnMovesDismiss, gatherDecideRow, gatherHead, gatherStrip, btnPublishFolder, btnShowInLibrary, btnToggleRename, btnToggleTimeshift, facesStrip,
    renamePanel, selectAllLabel, selectionDateGroup, timeshiftPanel
} from './elements.js';

/** A verb where the page stands: on; off, with why; off with Add beside it; not offered. */
export const ON = 'on';
export const OFF = 'off';
export const ADD = 'add';
export const ABSENT = 'absent';

/**
 * Where the page stands: a view of the library ('view'), a gathering's ('gathering': its candidates are not the library's,
 * so it offers only the verbs whose row names it), a folder from the disk the library does not hold ('looked'), or one
 * it does ('folder'), or nothing open ('nothing'). A folder being read while another is open stands at the one open.
 */
export function standing() {
    if (state.library) return state.library.kind === 'gathering' ? 'gathering' : 'view';
    if (!state.scannedFolder) return 'nothing';
    return isJustLooking() ? 'looked' : 'folder';
}

const needsTheLibrary = () => `Needs the folder in ${libraryName()}: add it first`;
/** Why the selection's Delete does nothing in a folder looked at: it deletes by the library's rows, and the folder has none. */
export const deleteNeedsRows = () => `${libraryName()} does not hold this folder: delete one photo at a time with the panel's Delete`;
const nothingOpen = () => 'Open a folder first';
/** A verb of a folder in a view: on in a folder's view (kind `folder`), off with `why` in a keyword, person or date view. */
const inAFolderView = (why) => () => (workFolder() ? ON : [OFF, why]);
const suggestNeedsAFolder = () => "Suggest analyses a folder's photos: open a folder from the Folders tab";
const addOffered = () => (addOffer() ? ON : ABSENT);
/** A folder's view offers what is done to its folder; a keyword, person or date view does not (there is none). */
const aFolderView = () => (workFolder() ? ON : ABSENT);
/** A cell of an album's verb: as written where Albums are shown, ABSENT where they are hidden. */
const whereAlbums = (cell) => () => {
    if (!albumsShown()) return ABSENT;
    return typeof cell === 'function' ? cell() : cell;
};
/**
 * Smart Rename in a view: one folder's photos at a time, off with the server's sentence when the tally says the selection
 * is in more than one (its `one_folder`, photos.one_folder; Decided 4); on while it is not counted (the server refuses then).
 */
const oneFolder = () => {
    const refused = state.tally.data ? state.tally.data.one_folder : null;
    return refused ? [OFF, () => refused] : ON;
};
/** Keep, Reject and Undo in a gathering: while a candidate (its id negated) is selected (docs/plans/gather-redesign.md, V2). */
const candidatesSelected = () => (state.library.ids.some(id => isCandidate(id) && isIdSelected(id)) ? ON : ABSENT);
/** A gathering's filter and select-all box: none on its Name step, which holds nothing to show or select yet. */
const aGatheringMade = () => (gatheringMade(state.library) ? ON : ABSENT);
const photosToShift = () => (state.folderPhotos.length ? ON : [OFF, () => 'This folder holds no photos to shift']);
/**
 * Time shift in a view: the selection's photos, by the cameras the tally lists (Decided 8: the server narrows to the camera
 * chosen), its photos and clips alike (owner, 2026-12-16); off while nothing is selected.
 */
const selectionToShift = () => {
    if (!selectionCount()) return [OFF, () => 'Select the photos to shift first'];
    return ON;
};

/**
 * The table. A row's cells, by where the page stands: ON, ABSENT, [OFF or ADD, why], or a function of the page's state giving
 * one of those. `control` is the element painted: a `button` is hidden, disabled and titled; a `part` only hidden; a `held`
 * one is marked and its clicks held while the verb is not on. `panel` closes while it is not on.
 */
const ROWS = {
    // Smart Rename in every view (#669 reversed, DECISIONS 2026-12-08): one folder's photos at a time.
    rename: {
        control: btnToggleRename, kind: 'button', panel: renamePanel,
        view: oneFolder, folder: ON, looked: ON, nothing: [OFF, nothingOpen],
    },
    timeshift: {
        control: btnToggleTimeshift, kind: 'button', panel: timeshiftPanel,
        view: selectionToShift, folder: photosToShift, looked: photosToShift, nothing: [OFF, nothingOpen],
    },
    // Suggest on the folder open, from the disk or a held folder's view: it only looks where the server says (suggest_looks).
    // suggestions.js paints its button, which a run under way, or a folder with nothing left to suggest, also holds.
    suggest: {
        control: null,
        view: inAFolderView(suggestNeedsAFolder), folder: ON, looked: ON, nothing: ABSENT,
    },
    // Auto-Apply of the selection's suggestions sends a folder's photos by path (/api/folder/auto-apply): a view's selection is by
    // id and its page holds only the cards near the window, so a view holds it off; a photo's own suggestions are its panel's.
    // suggestions.js updateFolderAutoApplyState paints its button.
    autoApply: {
        control: null,
        view: [OFF, () => "Auto-Apply works on a folder opened from the disk: in a view, take a photo's suggestions from its panel"],
        folder: ON, looked: ON, nothing: ABSENT,
    },
    // The selection's Delete deletes by the library's rows: a folder looked at has none (bulk-run.js paints its button, which
    // a busy write also holds; bulk-edit.js refuses its click with the same sentence).
    deleteSelected: {
        control: null,
        view: ON, folder: ON, looked: [OFF, deleteNeedsRows], nothing: ABSENT,
    },
    // A folder kept in a collection (collections-add.js): one the library holds a row of, as the server keeps it.
    collectFolder: {
        control: btnCollectFolder, kind: 'button',
        view: aFolderView, folder: ON, looked: [ADD, needsTheLibrary], nothing: ABSENT,
    },
    // A folder published as an album (collections-add.js): a collection of it first, so where a collection may be had;
    // offered nowhere while Albums are hidden (web/common/features.js).
    publishFolder: {
        control: btnPublishFolder, kind: 'button',
        view: whereAlbums(aFolderView), folder: whereAlbums(ON), looked: whereAlbums([ADD, needsTheLibrary]), nothing: ABSENT,
    },
    // A folder's photos gathered from Google, OneDrive and guests (gather-folder.js): a gathering is of a folder the
    // library holds (POST /api/gather/create refuses another), so where a collection of it may be had.
    gatherFolder: {
        control: btnGatherFolder, kind: 'button',
        view: aFolderView, folder: ON, looked: [ADD, needsTheLibrary], nothing: ABSENT,
    },
    // The select all-or-none box of row two (grid.js paints it): nothing to select on a gathering's Name step.
    selectAll: {
        control: selectAllLabel, kind: 'part',
        view: ON, gathering: aGatheringMade, folder: ON, looked: ON, nothing: ABSENT,
    },
    // A gathering's filter strip above its photos (Showing, its count, a fetch's line), and the selection's Keep, Reject and
    // Undo (gathering-decide.js).
    gatherStrip: {
        control: gatherStrip, kind: 'part',
        view: ABSENT, gathering: aGatheringMade, folder: ABSENT, looked: ABSENT, nothing: ABSENT,
    },
    // A gathering's head: its name, counts, dates, Save and menu (gathering-head.js).
    gatherHead: {
        control: gatherHead, kind: 'part',
        view: ABSENT, gathering: ON, folder: ABSENT, looked: ABSENT, nothing: ABSENT,
    },
    decide: {
        control: gatherDecideRow, kind: 'part',
        view: ABSENT, gathering: candidatesSelected, folder: ABSENT, looked: ABSENT, nothing: ABSENT,
    },
    showInLibrary: {
        control: btnShowInLibrary, kind: 'button',
        view: ABSENT, folder: ON, looked: ON, nothing: ABSENT,
    },
    // Naming a face in the open photo's faces strip and its boxes: it makes a person record in the faces table.
    faces: {
        control: facesStrip, kind: 'held',
        view: ON, gathering: ON, folder: ON, looked: [ADD, needsTheLibrary], nothing: ON,
    },
    // The selection's Date Taken range in every view (#675 reversed, plan cut 2b-4): a view's is the server's tally.
    range: {
        control: selectionDateGroup, kind: 'part',
        view: ON, folder: ON, looked: ON, nothing: ON,
    },
    // The head's one Add to the library (addOffer), and Dismiss of a view's offer (library-banner.js).
    add: {
        control: btnAddOpenFolder, kind: 'button',
        view: addOffered, folder: addOffered, looked: ON, nothing: ABSENT,
    },
    dismiss: {
        control: btnMovesDismiss, kind: 'button',
        view: addOffered, folder: ABSENT, looked: ABSENT, nothing: ABSENT,
    },
};

/** Each button's own title, as the page gives it: what it says while its verb is on (made here, never saved and put back). */
const TITLES = new Map(Object.entries(ROWS).map(([verb, row]) => [verb, row.control ? row.control.title : '']));

/** Is `verb` on where the page stands, or off and why, or off with Add beside it, or not offered: {offer, why}. */
export function offered(verb) {
    const row = ROWS[verb];
    let cell = row[standing()] ?? ABSENT;     // a gathering offers only the verbs whose row names it
    if (typeof cell === 'function') cell = cell();
    const [offer, why] = Array.isArray(cell) ? cell : [cell, null];
    return { offer, why: typeof why === 'function' ? why() : '' };
}

/**
 * What the head says of a folder looked at without being added: what goes to the files, and what the table's `looked` cells
 * hold back with Add (naming faces: the faces strip).
 */
export function lookedAtSaid() {
    // Suggest's clause is the server's answer (`suggest_looks`, #4126), never where the page stands.
    return `Not in ${libraryName()}: tags, captions, renames, rotating, deleting and date changes go to the photo files only; `
        + (suggestOnlyLooks() ? 'Suggest analyses the photos without adding them; ' : '')
        + 'face naming is off until you add the folder.';
}

/**
 * The head's one Add to the library, when there is one: the folder looked at; a folder from the disk holding photos in folders
 * the library holds none of (Add asks to add the rest); a view's folder the disk holds such photos of (library-banner.js,
 * until dismissed). {folder, found, inView}, `found` the membership reply the question is asked with; null for none, and for
 * an answer that could not check.
 */
export function addOffer() {
    if (state.library) {
        const banner = state.moves.banner;
        return banner ? { folder: banner.folder, found: banner.found, inView: true } : null;
    }
    const found = state.folderMembership;
    if (!state.scannedFolder || !found || found.could_not_check) return null;
    if (standing() !== 'looked' && !(found.photos_not_held > 0)) return null;
    return { folder: found.folder || state.scannedFolder, found, inView: false };
}

/**
 * The head's one line of what the library holds of the thing open: that the folder is looked at, why the server could not
 * check (a share away, a walk too long: never "Not in"), or how many of its photos the library does not hold beside the Add;
 * '' when there is nothing to say.
 */
export function heldSaid() {
    if (standing() === 'looked') return lookedAtSaid();
    const found = state.folderMembership;
    if (standing() === 'folder' && found && found.could_not_check) {
        return `Could not check what ${libraryName()} holds of this folder: ${found.why}.`;
    }
    const offer = addOffer();
    if (!offer) return '';
    const count = offer.found.photos_not_held;
    // The other verbs are the library's here (Decided 7); Suggest says what the server says it does (`suggest_looks`).
    return `${count.toLocaleString()} ${count === 1 ? 'photo' : 'photos'} in this folder ${count === 1 ? 'is' : 'are'} `
        + `not in ${libraryName() || 'the library'}.`
        + (suggestOnlyLooks() ? ' Suggest analyses the photos without adding them.' : '');
}

/** The control of a verb that is not on where the page stands, holding `target`, or null: its click is held. */
export function heldBack(target) {
    if (!target || !target.closest) return null;
    for (const [verb, row] of Object.entries(ROWS)) {
        if (row.kind !== 'held' || !row.control || !row.control.contains(target)) continue;
        if (offered(verb).offer !== ON) return row.control;
    }
    return null;
}

/** Paint every verb's control from the table, where the page stands now. */
export function paintVerbs() {
    for (const [verb, row] of Object.entries(ROWS)) {
        const control = row.control;
        const { offer, why } = offered(verb);
        if (row.panel && offer !== ON) {
            row.panel.classList.add('hidden');
            if (control) control.classList.remove('active');
        }
        if (!control) continue;
        if (row.kind === 'held') {
            control.classList.toggle('verb-held-back', offer !== ON);
            continue;
        }
        control.classList.toggle('hidden', offer === ABSENT);
        if (row.kind !== 'button') continue;
        control.disabled = offer !== ON;     // a control not offered is not pressed by a key either
        control.title = offer === OFF || offer === ADD ? why : TITLES.get(verb);
    }
    // Named for the library when it is offered; a hidden one says nothing a reading of the head would take for its words.
    if (btnAddOpenFolder && offered('add').offer === ON) btnAddOpenFolder.textContent = `Add to ${libraryName()}`;
    document.body.classList.toggle('just-looking', isJustLooking());
}
