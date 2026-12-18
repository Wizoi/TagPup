// The workbench page's state (docs/plans/workbench-cut-3-the-rail.md): one object, as every page's (page-state.test.mjs).
export const state = {
    /** The name of the view shown (views.js): '' while the address names none the page has. */
    view: '',
    /** The address's hash the view shown was shown for, its words included (#history?by=wren): a change of the words
     * alone shows it again (views.js). */
    viewHash: '',
    /** A view was shown, once the server said what the person may do (main.js): a changed role shows again (views.js). */
    started: false,
    /** Settings (settings.js), while its view is shown. */
    settings: {
        /** What /api/settings answered, last shown. */
        data: null,
        /** key -> { setting, input, problem } */
        fields: new Map(),
        /** The locked groups opened through Change..., by name -> their consequence boxes. */
        opened: new Map(),
        /** The read last asked: a reply to an earlier one is dropped. */
        reads: 0,
        saving: false,
        /** Saved, and the page going: nothing here is lost by leaving. */
        left: false,
        /** The view's controls: { save, discard, status, groups }. */
        parts: null,
    },
    /** History (history.js), while its view is shown. */
    history: {
        /** The lines asked of /api/history: Show more asks more. */
        limit: 20,
        /** The read last asked: a reply to an earlier one is dropped. */
        reads: 0,
        /** An undo asked (rehearsed or made): one at a time. */
        busy: false,
        /** An undo being made (Confirm undo pressed): the page is not left until it is answered. */
        making: false,
        /** The change whose undo was rehearsed and waits for Confirm undo, `{ id, drop }`, or null. */
        confirming: null,
        /** The view's parts: { status, body, more, end, by, filters }. */
        parts: null,
        /** The filters the hash names (`#history?by=wren&when=7`): by, what, when, from, to, folder, each '' when not. */
        filters: {},
        /** What the last reply offered the filter bar, { kinds, people }, kept while the view is shown again, or null. */
        offered: null,
    },
    /** Usage (usage.js), while its view is shown. */
    usage: {
        /** The tab shown: 'popular', 'people' or 'recording'. */
        tab: 'popular',
        /** The period asked: '7', '30', '365' or 'all'. */
        period: '30',
        /** What Popular ranks by: 'opened', 'seen' or 'ms'. */
        rank: 'opened',
        /** The read last asked: a reply to an earlier one is dropped. */
        reads: 0,
        /** A write being sent: one at a time. */
        busy: false,
        /** The person whose detail was asked last. */
        person: '',
        /** The view's parts: { tabs, controls, status, body, detail }. */
        parts: null,
    },
    /** Users (users.js), while its view is shown. */
    users: {
        /** The read last asked: a reply to an earlier one is dropped. */
        reads: 0,
        /** A write being sent: one at a time. */
        busy: false,
        /** The view's parts: { status, flow, body }. */
        parts: null,
        /** The last read: { data, events, providers }; the sections are drawn from it. */
        all: null,
        /** The person whose details are open, by id, or null. */
        selected: null,
        /** The last invite's link, { person, answer }: shown in their details until the view is left. */
        link: null,
        /** Add someone, while it is open: { step, name, login, google, email, invite, grants, sending, problem }. */
        flow: null,
        /** The collapsed sections opened, by key. */
        open: {},
    },
    /** Gather (gather.js and its gather-*.js), while its view is shown. */
    gather: {
        /** The gathering shown, by id, or 0: the list of the library's gatherings. */
        id: 0,
        /** The read last asked: a reply to an earlier one, or of a gathering no longer shown, is dropped. */
        reads: 0,
        /** The owner's presses so far, and the first press after the problem shown in the status line (0: none shown): a
         * sentence of success of an earlier press is not said over it (gather.js sayGather). */
        acts: 0,
        problemBefore: 0,
        /** What /api/gather/one answered of the gathering shown, or null. */
        gathering: null,
        /** The queue's filters: `status` a name of gather.js SHOWN ('' everything), `contributor` an id or ''. */
        filter: { status: '', contributor: '' },
        /** The candidates read, in the queue's order, and how many match the filters. */
        candidates: [],
        total: 0,
        /** The last Show more asked (a number of its own: a read from the start does not drop it), and whether it is out. */
        moreReads: 0,
        moreOut: false,
        /** The last read of the gathering asked (GET /api/gather/one): a reply to an earlier one is dropped. */
        oneReads: 0,
        /** Whether the gathering was being fetched at its last read; the wait before the next read while it is; why the
         * last read failed, said until a read comes back ('' none). */
        fetching: false,
        readWait: 5000,
        readProblem: '',
        /** The candidates selected, by id, loaded or not (Select these of a suggested folder): each action sends them all. */
        selected: new Set(),
        /** The candidate whose details are open, by id, or 0; `dirty` while fields typed there are not saved. */
        open: 0,
        dirty: false,
        /** A save of its tags, title and caption being sent: one at a time (gather-details.js). */
        describing: false,
        /** Decisions pressed and not sent yet, in order, and the one being sent: { gathering, ids, status } (gather-decide.js). */
        decisions: [],
        sending: [],
        /** The status each candidate shown was pressed to and not answered yet, by id. */
        wanted: new Map(),
        /** Candidates a decision did not move, { gathering, id, status }, said once the queue is read again. */
        unmoved: [],
        /** The gatherings whose import is being sent, by id: one at a time in each (gather-import.js); what each
         * gathering's last import said, `{ summary, lines }` by its id. */
        importing: new Set(),
        results: new Map(),
        /** What waits for every decision pressed to be answered (an import; gather-decide.js decisionsSent). */
        waiting: [],
        /** A Fetch again or a Finish being sent: one at a time (gather-sources.js). */
        asking: false,
        /** The next read of a gathering being fetched (gather.js), a timer. */
        poll: 0,
        /** The suggested folders of the gathering shown, and why they could not be read (or ''). */
        suggestions: [],
        suggestionsProblem: '',
        /** The gatherings whose import found their event folder gone, by id, and Choose the folder's chooser while it is
         * shown, `{ gathering, input, row }`, and whether its choice is being sent (gather-import.js). */
        folderGone: new Set(),
        chooser: null,
        pointing: false,
        /** Create folder of each suggested new folder, by `gathering:first candidate`: its name and place typed, kept
         * across draws, `{ name, chooser }`; and the folder made (or found there) for it, which it imports into next. */
        newFolders: new Map(),
        made: new Map(),
        /** The folder a backfill imports into, picked from a suggestion, or ''. */
        folder: '',
        /** The months of the gathering shown (gather-months.js): the last read, `{ months, undated }`, or null; the read
         * last asked; why it failed (or ''); the month open, `{ key, from, before }` (key 'undated' for those with no
         * time), or null for every month; and the last Select the month's pending asked. */
        months: null,
        monthsReads: 0,
        monthsProblem: '',
        month: null,
        monthSelects: 0,
        /** The new gathering's form while it is shown (gather-new.js): { parts, busy, typed, spanReads }, or null. */
        creating: null,
        /** Add source of the gathering open (gather-add.js), drawn once it is opened: its choice, accounts, the OneDrive
         * folder browsed and the drop link; or null. */
        adding: null,
        /** The view's parts. */
        parts: null,
    },
    /** Connected accounts (connected.js), a section of Settings while its view is shown. */
    connected: {
        /** The read last asked: a reply to an earlier one is dropped. */
        reads: 0,
        /** A request being sent: one at a time. */
        busy: false,
        /** A sign-in sent this tab to the service: nothing more is sent. */
        going: false,
        /** What the callback said in the page's address, `{ code, service }`, until the read that asks its sentence. */
        back: null,
        /** The section's parts: { section, status, services }. */
        parts: null,
        /** The clients' read last asked: a reply to an earlier one is dropped. */
        clientReads: 0,
        /** The last list read (GET /api/connected), drawn from. */
        list: null,
        /** The last clients read at this PC, or `{ problem }` when it failed; null elsewhere and until read. */
        clients: null,
        /** A client typed and not yet saved, by service: `{ client_id, client_secret }`, kept over a redraw. */
        drafts: {},
        /** Add account's choice by service: `{ whose: 'mine' | 'family', name }`, kept over a redraw. */
        adding: {},
    },
    /** Public links (links.js), while its view is shown. */
    links: {
        /** The read last asked: a reply to an earlier one is dropped. */
        reads: 0,
        /** A revoke being sent: one at a time. */
        busy: false,
        /** The view's parts: { status, body }. */
        parts: null,
    },
};
