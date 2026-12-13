// The page's mutable state, in one object: a module that imports a binding cannot
// reassign it.
import { PeopleDirectory } from './common/vocabulary.js';

export const state = {
    // A write of the selection's faces on its way: its button stays held until it ends, so a face selected meanwhile
    // cannot send the faces in flight again (assign.js sets each, selection.js reads them).
    // The decision view's (decide.js) is the kind of the decision on its way ('yes', 'someone', 'not'), else false.
    writing: { exclude: false, restore: false, unmatch: false, decision: false },
    //: Suggestions one decision at a time (decide.js): the person whose decisions show (`person` their key, people.js
    //: personKeyOf, with `name`, `id`, `label`; `isPerson` false for a bucket), whether their grid has answered (`loaded`,
    //: `failed`); the faces skipped, by person key ({key: Set of face ids}); the faces an Undo put back, shown first; the
    //: error of the decision that failed ({ids, text}); `finished` while the person has nothing left; the people finished
    //: on this visit (`done`, keys); the decision on screen (`shown`), the next one's crops asked for (`ahead`); the faces
    //: written by a decision, by id, for an Undo to put back (`written`); and whether the people's faces were asked for
    //: (`referencesRead`, into personFaces).
    deciding: {
        person: null, name: null, id: null, label: '', isPerson: false, loaded: false, failed: false,
        skipped: new Map(), front: new Set(), error: null, finished: false, done: new Set(), shown: null, ahead: [],
        written: new Map(),
        referencesRead: false,
    },
    //: The view: 'unmatched-faces', 'face-matching' or 'folder-match', as the address names it (`?mode=`), Suggestions when
    //: it names none (tabs.js MODES); tabs.js says which of the four tabs it and the person chosen are, sidebar.js changes it.
    mode: 'unmatched-faces',
    //: Whether Suggestions has chosen its first person for someone who chose nobody: once a page (people.js).
    firstPersonOffered: false,
    //: Each tab's count as the list it opens last said ({count, says}), null until one is read (tabs.js).
    tabCounts: { suggestions: null, unknown: null, people: null, folders: null },
    //: Whether the other tabs' counts have been asked for (once, after the first list answered), and each people list's read
    //: on its way, by mode, so a tab clicked meanwhile takes it rather than asking again (tabs.js readPeopleList).
    tabCountsRead: false,
    peopleListsReading: {},
    //: How many times a write was announced (api.js `tagpup:writes`, at its start and its end): a people list read before the
    //: last is spent (tabs.js readPeopleList).
    writesSeen: 0,
    allPhotos: [],
    activePhotoPath: null,
    currentPhotoDetails: null,

    // Face Matching Mode State
    allPeopleWithCounts: [],
    // The same people in the order the sidebar shows them (people.js sets it when it draws them).
    shownPeople: [],
    // "name" or "face": how the people list is drawn (people.js remembers it per browser).
    peopleView: 'name',
    // {`id:<id>`: face id}: the face most like each person, as /api/people-faces answers; read while the list is shown
    // by face, and for the face beside a decision (decide.js).
    personFaces: {},
    activePersonName: null,
    //: The id of the person chosen, when the list gave one: two people called alike are two (identity by id). Null for a
    //: bucket, a name no tag has, or a person chosen by name alone (an address that names only a name).
    activePersonId: null,
    //: Everyone with a person tag, as /api/people?include_hidden=1 answers (a PeopleDirectory): who a typed text is, and
    //: each person's label. Filled by shared.js; empty until it answers.
    people: new PeopleDirectory([]),
    //: The same people without those hidden from autocomplete (/api/people): what the name lists offer while typing.
    offeredPeople: new PeopleDirectory([]),
    lastLoadedPersonName: null,
    //: The person whose grid is being fetched right now. Redrawing the sidebar asks
    //: for the active person's grid unless it is already loaded; one still on its way
    //: was asked for again, cancelling the first request and starting the server's
    //: build over -- fifty seconds, on the largest grids.
    loadingPersonName: null,
    //: How many unclustered faces exist when the response only carries the first
    //: 500 of them. Null when the list is complete.
    activeFacesTotal: null,
    //: Which band the grid is currently showing -- 'likely', 'possible', 'ungrouped',
    //: 'matched', 'outlier'. Kept so the heading can be recounted after faces leave
    //: without re-deriving every face's band.
    activeFacesLabel: '',
    selectedFaceIds: [],
    //: Each rendered face's own best match, by face id. A selection of faces
    //: that each resemble a different person cannot be assigned to one name
    //: typed in a box, and the badge on each card already says who it is.
    suggestionByFaceId: new Map(),
    //: The faces as rendered, in order, so Shift can mean "everything between".
    renderedFaceOrder: [],
    //: Each rendered face's record, by id, and the cards taken out of this grid by an
    //: assign or an ignore -- with where they sat -- so Undo can put them back in
    //: place. Undo rebuilt the grid from a list that no longer held them: ten seconds
    //: on Unknown Faces, and the faces it had just restored were not in it.
    renderedFacesById: new Map(),
    removedFromGrid: new Map(),
    //: The grid drawn a screenful at a time (grid.js): what draws its next screenful, and what watches for the
    //: owner scrolling near its end. A grid drawn since replaces both.
    gridDrawing: null,
    //: The faces of the grid whose group is still to be drawn (grid.js): a face an Undo puts back is the grid's again
    //: (renderedFaceOrder, selectable) only while its group is to come, so it is drawn with it; one whose group was drawn
    //: without it waits for the grid's next drawing, never selectable unseen (grid-parts.js putFacesBack).
    undrawnFaceIds: new Set(),
    gridObserver: null,
    //: Where a Shift range measures from: the last face clicked on its own.
    selectionAnchorId: null,
    //: The faces a badge-filled name was meant for. A name typed by hand is the
    //: user's and is left alone; one put there by clicking a badge belongs to
    //: that face, and must not quietly follow a later, different selection.
    nameFilledForFaceIds: null,
    activePersonFaces: [],
    //: The face the Face Crop Details pane shows (selection.js): the zoom draws its box.
    detailFace: null,
    /** [width, height] of the file the details face's box is in, once the details say; else null. */
    detailPhotoSize: null,
    activeTab: 'matches', // 'matches' or 'outliers'
    modalSelectedFaceIds: [],
    //: The places a new person can be made (New Person's Group box): the tree's face roots and the groups under them,
    //: [{id, tag}], read when the dialog opens.
    newPersonGroups: [],

    // Abort controllers for ongoing fetch requests
    sidebarAbortController: null,
    detailsAbortController: null,
    sidebarDetailAbortController: null,

    // Folders to review (review.js): those /api/sync/review lists, whether an Include or
    // Ignore is on its way, and the dialog's parts, built the first time it opens.
    review: { folders: [], busy: false, modal: null, body: null, status: null },

    // The library's index queue as this page follows it (indexing.js indexesHeard, from the header's job line's answers):
    // `ended`, what endsHeard (web/common/job-line.js) kept of the last answer heard ({from, count, retry}), null before
    // one was; `ends`, the ends being said, one answer's after another's; `running`, the queue indexes something as last
    // heard.
    indexFollow: { ended: null, ends: Promise.resolve(), running: false },
    // The closing sentence of the index that ended last, `{ message, folder }`, kept on the bar while nothing else is
    // indexed when it offers Re-examine (indexing.js), or null.
    indexEnding: null,

    gridBuildTimer: null,

    pendingIgnore: null,

    // The folder Re-examine is asking about or naming faces in (reexamine.js), or null:
    // one at a time, so a second press cannot ask again while the first is answered.
    reexamining: null,

    assignUndoTimer: null,
    // The change of the journal behind the last assign / ignore the Undo bar offers ({ change, kind }): History's undo of it puts
    // back the faces AND the photo files it wrote (/api/history/<change>/undo). None when no photo was written (nameless faces).
    lastAssignChange: null,
    // The change the Undo bar was offered for (offerAssignUndo), kept apart from any later assign.
    assignUndoChange: null,
};
