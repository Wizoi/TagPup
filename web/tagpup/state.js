// TagPup's page: what it holds while it is open. One object, not a module's `let`s: a
// module cannot assign to a binding it imports, so every module reads and writes the
// page's state through `state`.

import { PeopleDirectory } from './common/vocabulary.js';

export const state = {
    //: The tab's title of the grid under Home, Recent or Collections while one is shown, put back when it closes (page-title.js).
    titleUnder: null,
    // App State
    scannedFolder: '',
    folderPhotos: [],
    activePhotoPath: null,
    // A delete of the panel's photo is out: its Delete is inert until the reply (stale.js holdDeletes).
    deleting: false,
    // The selection: paths, in the order they were picked, which the bulk edits read; and
    // the same photos by pathKey, for O(1) membership. selected.js is the one writer of both.
    selectedThumbnails: [],
    selectedKeys: new Set(),
    lastSelectedPath: null,
    // The library view that is open (library-source.js, library-view.js), or null while a folder is: the
    // source's kind and value, the order of its photos (`ids`), the cards held, what is being fetched.
    // While it is open a folder's own state below is idle: scannedFolder is null and folderPhotos holds
    // only the photo being edited in full. libraryTokens numbers the views opened.
    library: null,
    libraryTokens: 0,
    // The date strip on the grid's edge (date-strip.js), made once as the page is wired (library-view.js wireDateStrip).
    dateStrip: null,
    // The navigator beside the grid (navigator.js, navigator-model.js; docs/ARCHITECTURE.md, phase 9c). `shown` is the
    // sidebar's pane ('library' | 'folder'), `choice` the pane each kind of view shows, as the person last chose it
    // (until the page is left); `tab` the section shown; `followed` the source of the view that is open ({ kind,
    // value, recursive }) or null. A section holds what GET /api/library/navigator answered (`index`, built by
    // navigator-model.js), what is open in it (`expanded`, row ids), its filter text, the row the arrow keys are on
    // (`currentId`), the rows last drawn (`rows`, for the keys), and `asked`, the number of the request whose answer
    // counts: an older answer is dropped. `stale`: counts changed since it was read. `reveal`: the followed source
    // is to be shown in it once it is here. Several rows are selected at once (#672): the selection is the followed source
    // itself (a union of the rows' sources, held in the address), so a section keeps only `anchor`, the row a Shift-click
    // runs from, `notice`, a sentence about the last click (too many rows), and `opened`, whether its first index was opened
    // (People's branches start open). `order` is the order views are read in, as last chosen or opened (#671); `media` what they
    // show, the same way (filter-menu.js: 'both', 'photo' or 'video'; a page loaded opens on 'both'). `pending`: the
    // section's read under way, for another feature waiting on it (the search's picker, navigator.js readSectionIndex).
    // `filter` is Filter mode (filter-bar.js): `on` as this browser remembers it, `leaving` while a search is being left
    // (library-view.js leaveSearch; navigatorFollows clears it, so a second click cannot go back twice), and `notice`, the
    // sentence refusing the last mark (too many rows). The marks themselves are the view open's, never kept here.
    nav: {
        tab: 'folders',
        followed: null,
        order: 'taken-desc',   // library-source.js DEFAULT_ORDER
        media: 'both',
        timer: null,
        filter: { on: false, leaving: false, notice: '' },
        sections: {
            // The Folders tab's index is the library's tree (`indexed`) merged with the disk's listings (`disk`: the key of a
            // folder, or navigator-model.js ROOTS, to { status, folders, message, stale, pending }; navigator-model.js mergeDisk).
            folders: { indexed: null, disk: new Map(), status: 'idle', message: '', notice: '', index: null, expanded: new Set(), filter: '', filterTimer: null, currentId: null, anchor: null, rows: [], asked: 0, stale: false, reveal: false, opened: false, pending: null },
            keywords: { status: 'idle', message: '', notice: '', index: null, expanded: new Set(), filter: '', filterTimer: null, currentId: null, anchor: null, rows: [], asked: 0, stale: false, reveal: false, opened: false, pending: null },
            people: { status: 'idle', message: '', notice: '', index: null, expanded: new Set(), filter: '', filterTimer: null, currentId: null, anchor: null, rows: [], asked: 0, stale: false, reveal: false, opened: false, pending: null },
            dates: { status: 'idle', message: '', notice: '', index: null, expanded: new Set(), filter: '', filterTimer: null, currentId: null, anchor: null, rows: [], asked: 0, stale: false, reveal: false, opened: false, pending: null },
        },
    },
    // Moving between a folder on disk and its view of the library (library-moves.js): the photo to land on in the
    // view being opened ({ path, folder, toKind } -- the top of the grid when the move was made), `addFor` the folder
    // the add-folder question is asked of when it was asked from a library view, the folders whose
    // "not in the library" banner was dismissed (until the page is left), the banner shown, and the number of the
    // membership question whose answer counts; `cache` what the disk held of each folder (by pathKey), for the page's life
    // (library-banner.js).
    moves: { anchor: null, dismissed: new Set(), banner: null, asked: 0, controller: null, addFor: null, cache: new Map(), leaving: false },
    // Where the page is in this tab's history (library-view.js, #770): each place it made is tagged with this load's id and its
    // position, and `at` is the position of the place the page shows (null: not known -- a place another load made, or one a
    // folder's address replaced). A Back or Forward cancelled for unsaved edits goes back to `at`.
    entries: { load: Math.random().toString(36).slice(2), at: null, today: null },
    // The library view as it was left when a photo was opened over it (view-left.js, #780): { token, scrollTop, anchorId, anchorIndex },
    // or null while the grid is what is shown.
    viewLeft: null,
    // A Back out of the photo was asked of the browser and has not arrived (view-left.js backToView): a second asks nothing.
    backUnderway: false,
    // Whether the Selection Details panel is opened over the grid in a narrow window (details-panel.js, #720); a wide window
    // always shows it beside the grid.
    detailsPanel: { open: false },
    // The Sort by menu of a view's header (sort-menu.js, #714): whether it is open, and the token of the view it was drawn for.
    sortMenu: { open: false, token: 0 },
    // Show, beside it (filter-menu.js): the same.
    filterMenu: { open: false, token: 0 },
    // A gathering's Showing, in its filter strip (gathering-decide.js): the same.
    gatherShowing: { open: false, token: 0 },
    // The search box of the Library pane (search.js, phase 9e-2). `lists` the chips of All of, Any of and None of -- each a source
    // { kind, value, recursive }, as the open search holds them, or as just changed by the person before the search opens --;
    // `within` whether "Within the sidebar's selection" is ticked; `shownToken` the view the box last showed and `showing`
    // whether that was a search; `note` the sentence by the box (`problem`: it says something went wrong). The picker: the list
    // it adds to, what is offered (`options`, { member, label, hint, count, what }), the one the keys are on (`active`), how
    // many more matched than are shown, the names it offers (`names`, made once for the indexes `from`), `asked`, the number
    // of the read whose answer counts, `reading` while the names are being read, and `enterWaits` when Enter was pressed
    // meanwhile (#771: the first name offered is added once they are here).
    search: {
        lists: { all_of: [], any_of: [], none_of: [] }, within: false, shownToken: -1, showing: false,
        note: '', problem: false, filtersOpen: false,
        picker: { list: null, options: [], active: -1, more: 0, asked: 0, names: [], from: null, message: '', reading: false, enterWaits: false },
    },
    // The selection details of a library view (selection-panel.js, #781): whether the Tagging section is open (this browser remembers it),
    // and which jump lists were opened past their first few links ("and N more").
    selectionPanel: { taggingOpen: false, expanded: { people: false, keywords: false } },
    // When the library was last in step with its folders, for the view's strip (sync-state.js).
    // `lastRunInStep`: whether the newest sync, of the whole library or a folder, left it in step (null: none, or not known).
    syncInfo: { status: 'idle', lastInStep: null, lastRunInStep: null, syncing: false, known: false, asked: 0, controller: null },
    // The grid's keys (grid-keys.js): the index of the card the arrow keys are on (or -1), where a Shift run began
    // (-1: none), and whether the focus waits on the grid for a card that has not arrived.
    gridKeys: { index: -1, anchor: -1, waiting: false },
    // What to say once the folder just asked for again has been put on screen (folder.js
    // showScannedFolder): a refusal because the photo's file changed reads the folder, then tells the owner.
    afterScan: null,
    // The folder a Refresh is syncing now (library-view.js syncFolderThenScan), or null: one at a time.
    folderRefresh: null,
    // The grid (vgrid.js, built by wireThumbnailGrid), what it is showing -- the folder's photos
    // after the filter, and where each is by pathKey -- and which folder and filter that was,
    // to tell a new list (scroll to the top) from the same one drawn again (keep the place).
    grid: null,
    shownPhotos: [],
    shownIndex: new Map(),
    shownSource: null,
    folderSuggestions: {},
    // The open folder's Suggest run as its last poll said it ({status, message, completed, total}), or null before
    // one answered: what the photo's suggestions box says while a run waits or is under way (suggestions.js).
    suggestRun: null,
    // The Suggest press whose "Suggesting..." the status line says (an object made by each press), until its start answers.
    suggestPress: null,
    // Who the unnamed faces of each selected photo of the folder look like, {path: [{person, name, similarity}]}, [] for
    // none, and the ask still out for the rest ({key, controller}) (selection-faces.js).
    selectionFaces: {},
    selectionFacesAsking: null,
    progressTimer: null,
    knownTags: [],
    // The same people without those hidden from autocomplete: what the add-person field offers while typing.
    offeredPeople: new PeopleDirectory([]),
    // Everyone with a person tag, as /api/people?include_hidden=1 answers (a PeopleDirectory): who a tag or a typed name is, by id,
    // and each person's label where a name is shared. Filled by tags.js; empty until it answers.
    people: new PeopleDirectory([]),
    taxonomyNodes: [],

    // Declared here with the rest of the state rather than beside renderPhotoFaces,
    // which is where it is used. showFolderView() reads it to abandon an in-flight
    // face lookup, and restoring a cached folder on page load calls showFolderView
    // while the closure body is still running -- before a `let` further down has been
    // initialised. That threw "Cannot access 'facesRequestToken' before
    // initialization", inside scanFolder's promise chain, where it surfaced as
    // "Error scanning folder" and left the folder unopenable until the cache expired.
    facesRequestToken: 0,

    // The faces boxed on the open photo (face-boxes.js): `path` the photo, `faces` as /api/photo-faces gave them, `size`
    // the picture as shown that their `shown_box`es are in, `shown` the boxes are on
    // (kept from photo to photo), `open` the face whose panel is open, `matches` {face id: the people it looks like, or
    // 'loading' | {failed: the sentence why}}, `busy` a naming is under way, `note` the panel's last sentence, and `typed` the name being typed
    // in the panel of face `typedFor`.
    faceBoxes: {
        path: null, faces: [], size: null, shown: false, open: null, matches: {}, busy: false,
        // A save's reply listed a face while a naming was under way or while the photo's faces were still being read: they
        // are read again when the naming ends or the read answers (photo.js facesFollowReply).
        owed: false,
        // The namings under way: the faces' ids, and the one chain of their writes (face-boxes.js nameFaceAs).
        naming: [], waiting: [], writes: null,
        note: '', typed: '', typedFor: null,
    },

    // The Image Details write in progress, and the question about leaving being asked, if
    // any: "Save changes?" or a bulk edit out (edits.js leaveThen). Up here for the same reason: restoring a cached folder at startup
    // reaches selectPhoto and showFolderView, which read both.
    detailSaveInFlight: null,
    // A clip playing when a write began: its id (or its path, one no library holds) and where it was, so it plays on when the
    // writes are done (media.js holdForWrite).
    heldForWrite: null,
    leavePrompt: null,
    // The one move off the open photo waiting for its writes or the question, the last asked:
    // { move, onStay, gone, note } (edits.js leavePhotoThen).
    heldMove: null,
    // The last write queued for one photo, by pathKey: what leaving that photo waits
    // for, where detailSaveInFlight, the tail of the whole queue, has bulk writes too.
    photoWrites: {},
    // The tags whose removal from a photo is queued or out, by pathKey (edits.js removePhotoTags): not a write leaving the photo waits
    // for, but a Delete of it does (deleteWaits), and a pill of one is inert until its write answers.
    removalsOut: {},
    // The photos {id, path} whose removal is queued or out, or failed and waiting for its Retry (edits.js takeTagsOff): photosRenamed
    // gives each the new path of a rename, a folder Smart Rename's too, so no write names a path another photo took over.
    removalTargets: new Set(),
    // What the selected photos of a library view carry, as the server counted it (tally.js): `status` idle | counting | ready | error,
    // `key` the selection (the view's token and the selection's version) it was asked for, `asked` the number of the request whose
    // answer counts, `data` the answer.
    tally: { status: 'idle', key: '', asked: 0, timer: 0, controller: null, data: null, message: '' },
    // The bulk edit of a selection, a library view's or a folder's (bulk-run.js): `running` while its request is out (its question is
    // held by bulk-edit.js heldBulk). The strip that shows it is web/common/batch-strip.js.
    bulk: { running: false },
    // The library view Time shift's camera list was last built for (rename.js populateCameraModelsDropdown): the camera chosen is
    // kept across that view's tallies only, never carried into another view or out of a folder (#4166).
    timeshiftListOf: null,
    // The photo write queue's entries, for its status (write-queue.js): each
    // { id, label, status: waiting | writing | done | failed, error, at, retry }.
    // batchTotal and batchSettled count the writes since the queue was last empty.
    writeQueue: { entries: [], nextId: 1, batchTotal: 0, batchSettled: 0, open: false },

    // The title showPhoto last put in the field, and for which photo. A refresh shows
    // the same photo again; if the field no longer holds what was put there, somebody
    // is typing, and the refresh must not write over it. Up here for the same reason.
    titleShown: { path: null, title: '' },
    // The same of the caption's box (caption-box.js showCaption).
    captionShown: { path: null, caption: '' },
    // The same of the Date Taken's field (photo.js showPhoto): the photo, and the date it held when the field was filled.
    dateShown: { path: null, taken: '' },
    // The grouping box beside the open photo's name (rename-one.js): the photo it was filled for, what was put in it,
    // and the number of the request whose answer counts (a reply for a photo left since is dropped).
    smartRenameOne: { path: null, filled: '', asked: 0 },
    // The clip panel's Convert and Make smaller (clip-convert.js): `offer`, what the buttons offer for the clip shown
    // ({route, clip, mode, replaces}, replaces null until its plan is asked), and `live`, the clips (by clip-convert.js
    // clipKey: an id, or the pathKey of one no library holds) whose conversion the server has taken or is being asked:
    // {photo, from, ticket, library, note, cancelling}. An HEVC clip this browser does not decode is offered a playable
    // copy instead (`offer.mode` 'copy', or 'help' when none can be: its Help link alone): `copying`, the clips (by clipKey) whose copy is being made on the owner's click
    // ({id, play, started, note}: one ask in flight a clip), and `copies`, the clips (by id) this page has found a copy of,
    // the copy's `v`: the clip shown again plays from it (media.js showMedia).
    clipConvert: { offer: null, live: {}, copying: {}, copies: {} },

    // On This Day (today-page.js, today-stage.js, today-wall.js): whether it is open, the date shown ("YYYY-MM-DD", the
    // device's until another is picked) and its width (`scope`), `asked` the number of the request whose reply counts and
    // `library` the library it was sent from (a reply to an older request, or for a library left since, is dropped),
    // `reply` the one drawn, `failed` the sentence of a read that failed; the treatment of this device (`calm` under
    // reduced motion), the stage's years (`slides`), the one shown (`at`) and the timer to the next, and the timer that
    // offers "Today" at midnight. Its cloud (today-cloud.js): the reply drawn (`cloud`) or the sentence of a read that
    // failed (`cloudFailed`), `cloudRead.asked` the number of its last ask, `raw` whether "Counts" is pressed, `among` the item
    // Today is narrowed to ({source, named}: a tag alone or a person, as the cloud gives it) or null. The print shown
    // large (today-lightbox.js): {list: [{pick, card}], at}, else null. The Hidden sheet (today-hidden.js): whether it is
    // open, its reply or the sentence of its failure, and its last ask's number. The toast's timer (today-hiding.js).
    // What a return to a place Today was left from puts back once its reply is drawn (today-page.js cameBack):
    // {scrollTop, pick}, else null.
    today: {
        open: false, date: '', scope: 'day', asked: 0, library: '', reply: null, failed: '',
        treatment: null, calm: false, slides: [], at: 0, timer: null, midnight: null,
        cloud: null, cloudFailed: '', cloudRead: { asked: 0 }, raw: false, among: null, lightbox: null,
        hiddenOpen: false, hidden: null, hiddenFailed: '', hiddenRead: { asked: 0 }, toastTimer: null, restore: null,
    },

    // Recent (recent-page.js): whether it is open, `asked` the number of the request whose reply counts (a reply to an
    // older one, or for a library left since, is dropped), `slideshow.asked` the same for a folder's Slideshow ids (recent-wall.js), `reply` the one drawn (Show more's folders added to it; its `among` what it was asked for), `reading` a read from the top is out (Show more not offered), `failed`
    // the sentence of a read that failed; `limit` how many a page asks, `among` the cloud item it is narrowed to
    // ({source, named}) and `cloud` the first page's, kept while narrowed; `people` everyone on the picks drawn (the
    // export's names); `today` the device's day the chips were said against; the treatment and `calm`; the stage's
    // `slides` (folders), `at` and `timer`, and `opener` what opens a folder in Browse (recent-stage.js).
    recent: {
        open: false, asked: 0, slideshow: { asked: 0 }, reply: null, reading: false, failed: '', limit: 24, among: null, cloud: null, people: [], today: '',
        treatment: null, calm: false, slides: [], at: 0, timer: null, opener: null,
    },

    // Collections (collections-page.js): whether it is open, `asked` the number of the ask whose reply counts, `reply` the
    // collection open and `shown` how many of its photos' cards were asked, `order` the order it is asked in ('taken-desc',
    // newest first, or 'taken'; this browser's choice) and `among` the item of its cloud it is narrowed to ({source, named})
    // or null; the panel's (collections-add.js): `panel.asked`
    // the same for its read, `panelTimer` the wait for the clicks to settle, `listed` the person's collections last read and
    // `listedIn` the library they are of (null once a collection changes: read again); `adding` while the open photo's Add to
    // collection is out (open-photo-menu.js).
    collections: { open: false, asked: 0, reply: null, shown: 0, order: 'taken-desc', among: null, panel: { asked: 0 }, panelTimer: null, listed: [], listedIn: null, adding: false },

    // Albums (albums-page.js, album-page.js): whether it is open, `at` the address it shows, `view` which of its views
    // ('home', 'album', 'editor'), `asked` the number of the ask whose reply counts, `list` the Albums page's reply and
    // `shelving` its Shelves panel open; `album` the album open, `cards` its photos' cards read (by id) and `shown` how many
    // of its photos are.
    // The editor's (album-editor.js) `edit`: {id, album, draft (the settings as edited), changed (their names), problems
    // (by validation kind), shelves (the library's)}, else null.
    albums: { open: false, at: '', view: 'home', asked: 0, list: null, shelving: false, album: null, cards: new Map(), shown: 0, edit: null },

    // A gathering's decisions (common/gather-decide.js; gathering-decide.js): `id` the gathering the view open shows (0 for
    // none), the decisions pressed and not sent, the one being sent, the status each candidate was pressed to (`wanted`, by
    // its gather file id), those the server did not move, and what waits for them all.
    gatherDecide: {
        get id() { const lib = state.library; return lib && !lib.invalid && lib.kind === 'gathering' ? Number(lib.value) : 0; },
        acts: 0, decisions: [], sending: [], wanted: new Map(), unmoved: [], waiting: [],
    },
    // A gathering's head (gathering-head.js): `shown` the gathering as /api/gather/one last said it (null: none, or
    // `problem` why not), `fetching` that read's: a fetch or settle of it running or waiting, `asked` the number of the read whose reply counts, `out` the press whose request is out ('save',
    // 'keep', 'dates', 'finish', 'cancel'; '' for none) until the head is read again after it.
    gatherHead: { shown: null, fetching: false, problem: '', asked: 0, out: '' },
    // A gathering's Select step (gathering-select.js, gathering-sources.js, gathering-google.js, gathering-onedrive.js, gathering-drop.js), all of the
    // gathering `for` (another shown makes it new): `step` the owner's ('name', 'select', 'approve', 'finish'; '' until its
    // first draw, which takes Select for a gathering holding no candidate), `finishSaid` why step 4's last press did not
    // finish (gathering-finish.js; '' after one that did), `out` the presses out (a source's key: 'google|<account>', 'onedrive|<account>',
    // 'onedrive-choose|<account>', 'drop'), `said` the step's line, `poll` the read again while a source is fetched, `picks`
    // Google's poller ({accounts, closed: the asks since an account's window closed, until, wait, timer, asking, again}),
    // `windows` each Google account's picker window, `held` its address when the browser held it back and `refused` its ask
    // for picks refused ({said, signIn}, until its card is pressed again), by account, `drop` the guest link ({reading, link, problem, made: what /api/drop/make gave, while the link
    // listed is that make's}), else null, `browse` a OneDrive connection's Choose another folder ({account, reply: the folder read, null while read}) and `browseReads` its reads asked, `linkDays` the days a new link is open (the owner's, kept for the page) and `dropAsks` the reads of the link sent so far (a make counts as one: a read from before it is dropped).
    gatherSelect: { for: 0, step: '', finishSaid: '', out: new Set(), said: '', poll: null,
        picks: null, windows: new Map(), held: new Map(), refused: new Map(), drop: null, linkDays: 7, dropAsks: 0, browse: null, browseReads: 0 },
    // Your accounts (gathering-accounts.js), the admin's, of the page (not of a gathering): `listed` GET /api/connected's last
    // reply ({accounts, can_return, no_address}), {problem} when it failed, null until read; `reading` the read out, `again`
    // one asked meanwhile; `back` the words a connection's callback left in the address ({code, service, begun},
    // common/connected-back.js), taken on the gathering `backFor`'s first draw, until the read that says their sentence;
    // `clients` this PC's clients ({service: {client_id}}), null elsewhere, unread or unreadable, `clientReads` their reads
    // asked; `parts` the dialog while it is open ({overlay, whose, status, services}) and `said` its status line ({text,
    // alert}); `busy` a change sent, `going` the tab sent to a sign-in (nothing more is sent until Back shows the page
    // again); `adding` Add account's choice by service ({whose: 'mine' | 'family', name}), kept over a redraw.
    gatherAccounts: { listed: null, reading: null, again: false, back: null, backFor: 0, clients: null, clientReads: 0, parts: null,
        said: null, busy: false, going: false, adding: {} },
    // A gathering's Name step (gathering-name.js): `form` the step drawn on the view with no value ({ lib, parts, busy, typed,
    // spanReads }), null when none is shown; `folders` the library's folders read for the folder fields, read again
    // each time the step or the suggested folders are drawn (gathering-folders.js).
    gatherName: { form: null, folders: null },
    // Saving where the head's Save alone cannot (gathering-save.js), of the gathering `for`: `open` while a backfill's suggested
    // folders are shown, `suggestions` as read (null unread) or `problem`, `fields` each new folder's name and place by
    // suggestion, `made` the folder a suggestion's Create folder made (by its key, kept for the page), `gone` the gatherings
    // whose Save found the folder gone ('') or a folder at the planned name (its path), `chooser` Choose the folder's field.
    gatherSave: { for: 0, open: false, suggestions: null, problem: '', fields: new Map(), made: new Map(), gone: new Map(), chooser: null },
    // A candidate's title and caption row (gather-describe-row.js): `open` the candidate it shows ({ gathering, candidate,
    // name, title, caption } as its card said them, null when closed), `saving` while a save is out, `parts` its elements.
    gatherDescribe: { open: null, saving: false, parts: null },
    // The compare overlay of a gathering's near matches (gather-compare.js): `gathering` the one it is of, `pairs` its stacks
    // ({ stack, members: cards }, the larger first), `at` the pair shown, `focus` its frame chosen, `asked` the read whose
    // reply counts, `hooks` the sender's for its presses, `parts` its elements.
    gatherCompare: { open: false, gathering: 0, pairs: [], at: 0, focus: 0, asked: 0, hooks: null, parts: null },
    // A gathering's candidate shown large in the library's zoom (gathering-decide.js showLarge): `lib` the view it was
    // opened in, `id` its id in the view, `at` its place in the view's ids when shown; null while none is.
    candidateLarge: null,

    // Favorites (favorite.js): the photo ids `known` and those of them `hearted`, the ids asked about (`pending`) and
    // those with a write out (`writing`), `asked` the number of the forget whose reads count, `writes` the hearts sent and
    // `lastWrite` the number of each photo's last, and `photoId` the open photo's id (null: none, or one with no id).
    favorites: { hearted: new Set(), known: new Set(), pending: new Set(), writing: new Set(), asked: 0, writes: 0, lastWrite: new Map(), photoId: null },

    // Abort controller for scan fetches
    scanAbortController: null,
    // The scan out now (folder.js scanFolder), {path, stale}, else null: an index holding its photos that ends meanwhile marks
    // it `stale` (library-view.js indexEnded), and it reads the folder again as it lands rather than show what it read before.
    scanning: null,

    statusResetTimer: null,
    // The last write the header's Undo takes back (undo.js): Ctrl+D's copy or Apply All, `{label, change}`, the journal's
    // change its reply named; History's undo of that change is what Undo asks. One step deep; a bulk edit is History's.
    lastUndoable: null,

    searchTimeout: null,

    // The library's index queue as this page follows it (suggestions.js indexesHeard, from the header's job line's answers):
    // `library`, the library it is of; `ended`, what endsHeard (web/common/job-line.js) kept of the last answer heard
    // ({from, count, retry}), null before one was; `ends`, the ends being said, one answer's after another's; `running`,
    // the run under way as last heard ({paths, percent, ...} or null) and `waiting`, the folders waiting; `known`,
    // pathKey -> folder of each of those; `held`, what the last answer held, and `foldersMarked` when the Folders tab was
    // last marked out of date for it (foldersHeard).
    indexFollow: {
        library: '', ended: null, ends: Promise.resolve(), running: null, waiting: [],
        known: new Map(), held: '', foldersMarked: 0,
    },
    // Whether the Suggest run showing is waiting (for the index or the graphics card) and has no count of its own yet.
    suggestWaiting: false,

    // What the library holds of the open folder (GET /api/folder/membership), and the
    // folder being looked at without adding it, if any: edits go to the photo files only, and
    // Suggest and face naming are held back there until it is added (membership.js).
    folderMembership: null,
    justLooking: null,
    // The folder whose scan the disk refused, and the server's sentence ({path, message}), said in the head until the next scan.
    scanRefused: null,

    // The folder whose suggestions on this page were found by a Suggest that only looked (the status said
    // `in_memory`): kept in the server's memory, not the library's. Once the library holds the folder, or
    // the server has let them go, Suggest is run again (suggestions.js).
    suggestionsInMemory: null,
};
