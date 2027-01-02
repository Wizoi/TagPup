// The workbench page's state (docs/plans/workbench-cut-3-the-rail.md): one object, as every page's (page-state.test.mjs).
export const state = {
    /** The name of the view shown (views.js): '' while the address names none the page has. */
    view: '',
    /** The address's hash the view shown was shown for, its words included (#history?by=wren): a change of the words
     * alone shows it again (views.js). */
    viewHash: '',
    /** A view was shown, once the server said what the person may do (main.js): a changed role shows again (views.js). */
    started: false,
    /** Admin (admin.js), while its view is shown. */
    admin: {
        /** The view a tab of a page mounts, or null (the overview): asked before it is left. */
        mounted: null,
        /** A tab was just chosen: the focus goes back to it once its view is shown. */
        tabChosen: false,
        /** What /api/activity/overview answered last, kept while the overview is shown again, or null. */
        said: null,
        /** What the overview drew last, as JSON: drawn again only when it changes. */
        drawn: '',
        /** The action (an item's key and the button's words) waiting for Confirm, and the one being sent: '' for none. */
        confirming: '',
        sending: '',
        /** What the last action answered, `{ press, text }`, or null. */
        answer: null,
        /** The overview's parts: { box, status, attention, cards }. */
        parts: null,
    },
    /** What each page of Admin keeps of its own, beside the views its tabs mount (admin-people.js, admin-activity.js,
     * admin-settings.js). */
    adminPeople: {
        /** The writes being sent, by their control's key (users.js, sendFor): each holds its own control only. */
        sending: new Set(),
        /** The list's filters, kept while a person's page is looked at. */
        filters: { find: '', library: '', role: '', state: '' },
        /** The person's page shown (person.js): { id, parts, named, said, old, link, reads }, or null. */
        person: null,
        /** The filters of Sign-in and doors' events (signin.js), as the server is asked, each '' for any. */
        events: { person: '', kind: '', door: '', days: '' },
        /** Sharing (sharing.js): its filters; and while it is shown its parts { status, body }, each source's last answer or
         * why it has none, the read last asked of it, and whether the ended links are shown. */
        sharing: { filters: { kind: '', by: '', ends: '' }, parts: null, said: {}, failed: {}, reads: {}, ended: false },
    },
    adminActivity: {},
    /** Admin's Settings: Find a setting (settings-rows.js), and what is fixed on this PC (settings-here.js). */
    adminSettings: {
        /** The words typed, kept from tab to tab. */
        find: '',
        /** The tab shown: { tabs, id, panel, count, said }, or null before the first. */
        shown: null,
        /** This library's rows being read for the search, and why the last such read failed, '' when it did not. */
        reading: false,
        failed: '',
        /** The read of what is fixed last asked: a reply to an earlier one is dropped. */
        reads: 0,
    },
    /** Settings (settings.js), while its view is shown. */
    settings: {
        /** What /api/settings answered, last shown. */
        data: null,
        /** key -> { setting, input, problem, standing, back } */
        fields: new Map(),
        /** The locked groups opened through Change..., by name -> their consequence boxes. */
        opened: new Map(),
        /** The read last asked: a reply to an earlier one is dropped. */
        reads: 0,
        saving: false,
        /** Settles once every Empty of the bin asked has answered, else null (settings-deleted.js). Kept when the view
         * is shown again: the Empty is still removing. */
        emptying: null,
        /** Saved, and the page going: nothing here is lost by leaving. */
        left: false,
        /** The view's controls: { save, discard, status, unsaved, groups, folders }. */
        parts: null,
    },
    /** The libraries' names, last read: what Activity's Library filter offers (activity-parts.js). */
    libraries: [],
    /** History and Admin's Changes (history.js), while its view is shown. */
    history: {
        /** Whether it is the admin's list, of every library or one chosen, or a contributor's own. */
        admins: false,
        /** The lines asked: Show more asks more. */
        limit: 20,
        /** The read last asked: a reply to an earlier one is dropped. */
        reads: 0,
        /** The undo asked, `{ making }`, one at a time, or null: while one is made the page is not left. */
        asking: null,
        /** The line whose undo was rehearsed and waits for Confirm undo, `{ key, drop }`, or null. */
        confirming: null,
        /** The view's parts: { status, body, more, end, by, filters }. */
        parts: null,
        /** Each line's note, by its library and id (history.js keyOf). */
        notes: new Map(),
        /** The filters the hash names (`?by=wren&when=7`): library (the admin's), by, what, when, from, to, folder, each
         *  '' when not. */
        filters: {},
        /** What the last reply offered the filter bar, { kinds, people }, kept while the view is shown again, or null. */
        offered: null,
    },
    /** Admin's Looked at (looked.js), while its view is shown. */
    looked: {
        /** The filters the hash names: library, who, days, show ('people'), rank, each '' when not. */
        filters: {},
        /** The people the last reply over every library named, whom Who offers. */
        people: [],
        /** The read last asked: a reply to an earlier one is dropped. */
        reads: 0,
        /** The view's parts: { filters, status, body, detail }, or null. */
        parts: null,
    },
    /** Settings' Everyone (recording.js), while its tab is shown. */
    recording: {
        /** The read last asked: a reply to an earlier one is dropped. */
        reads: 0,
        /** A write being sent: one at a time. */
        busy: false,
        /** The view's parts: { status, body }, or null. */
        parts: null,
    },
    /** The People tab (users.js), while it is shown. */
    users: {
        /** The read last asked: a reply to an earlier one is dropped. */
        reads: 0,
        /** The view's parts: { status, notice, flow, filters, rows, body }. */
        parts: null,
        /** The last read: { data, providers }; the sections are drawn from it. */
        all: null,
        /** The roles chosen for those asking to join, not yet sent: { person id: { library file: role } }. */
        choices: {},
        /** New person, while it is open: { step, name, login, google, email, invite, grants, sending, problem }. */
        flow: null,
    },
    /** Connected accounts (connected.js), a section of Sign-in and doors while it is shown: this PC's clients of the services. */
    connected: {
        /** A save being sent: one at a time. */
        busy: false,
        /** The section's parts: { section, status, clients }. */
        parts: null,
        /** The clients' read last asked: a reply to an earlier one is dropped. */
        clientReads: 0,
        /** The last clients read at this PC, or `{ problem }` when it failed; null elsewhere and until read. */
        clients: null,
        /** A client typed and not yet saved, by service: `{ client_id, client_secret }`, kept over a redraw. */
        drafts: {},
    },
};
