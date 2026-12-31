// The Activity page's mutable state, in one object: a module that imports a binding cannot
// reassign it.
export const state = {
    //: How often Now is asked again while the page is in view, and the rest of the page
    //: (jobs, runs, syncs, snapshots, the server), in milliseconds.
    //: `?every=<ms>` sets the first, for a test or a measurement; the rest follow it.
    every: 3000,
    slowEvery: 30000,
    //: When each section's poll was last answered (its name -> this browser's clock, ms).
    read: {},
    //: Why the server said it could not read a section, by name; none when it did not answer.
    refused: {},
    //: What each section last read, as the server answered it.
    now: null,
    jobs: null,
    sync: null,
    snapshots: null,
    server: null,
    libraries: null,
    //: What runs in each library, by its name, as Now last said it (now.js): a few words each, [] when idle, null when
    //: it cannot say.
    running: {},
    //: The libraries whose rows are open: name -> true; and what their table last drew (its markup): drawn again only
    //: when it changes.
    opened: {},
    librariesDrawn: '',
    //: What was pressed on each folder to review, by library and folder: { library, folder, what, refused }, `what`
    //: 'include' or 'ignore', `refused` why it was not done, or ''.
    pressed: new Map(),
    //: The library whose folders to review the address asks for (`?review=`), until they are shown; null none.
    reviewAsked: null,
    //: That library, from its row opened until all its row shows has been read, or the admin scrolls, clicks or types:
    //: its folders to review are kept in view meanwhile (libraries.js keepInView); null none.
    landing: null,
    //: Unload models now under way (its button disabled), and what it last answered: { text, ok } or null.
    unloading: false,
    unloaded: null,
    //: What Updates last read (/api/activity/updates) or null; the press whose POST is on its way ('check' or 'hold',
    //: its buttons disabled meanwhile, so a second click sends nothing) or ''; what the last press answered:
    //: { text, ok } or null.
    updates: null,
    updatesAsking: '',
    updatesSaid: null,
    //: A press of the public address's button under way, from its question to the home read again (home.js): a second
    //: click sends nothing.
    addressAsking: false,
    //: What ran, as far back as asked, and the libraries whose runs could not be read: [{ library, error }].
    runs: { limit: 50, entries: [], more: false, unreadable: [] },
    //: The Run now asked and waiting for its confirmation: { job, library, where } or null; `where` is the section
    //: whose button was clicked ('jobs' or 'libraries'), the only one that shows it.
    confirming: null,
    //: The last Run now's answer, shown beside the button clicked: { job, library, where, text, ok }.
    ranNow: null,
    //: The Run now whose POST is on its way: "job|library" -> true. Its button is
    //: disabled, and a second click -- a double click on Run -- sends nothing.
    asking: {},
    //: Which jobs have their last runs unfolded: "job|library" -> true.
    unfolded: {},
    //: What gives Run now to a library's row (jobs.js controlsFor), so the table can draw itself again.
    runControls: null,
    //: What Resources last read (/api/activity/resources) or null; the layer it shows ('all', 'dev', 'test' or
    //: 'prod'); how far up its graphs reach ('ceiling' or 'readings'); and what it last drew (both choices and the reply
    //: less its `now`, as JSON): drawn again only when one of them changes, so a mark's title under the pointer stays
    //: through a poll that brought nothing new.
    resources: null,
    resourcesLayer: 'all',
    resourcesReach: 'ceiling',
    resourcesDrawn: '',
    //: What Storage last read (/api/activity/storage, storage.js) or null; its request on its way (Look again disabled,
    //: a second ask sends nothing); why the last ask has no answer ('' none; else asked again with the next poll of the
    //: tab, as is a reply given while a look was under way);
    //: the server is older than the page (a 404: not asked again by itself); the holding row opened to its gatherings.
    storage: null,
    storageAsking: false,
    storageSaid: '',
    storageOlder: false,
    storageOpen: false,
    logs: {
        files: [],
        //: The list has been read since the tab was opened.
        listed: false,
        //: How many errors each log holds in its current file (name -> count, none for one not counted), or null: not
        //: asked, or not answered.
        errors: null,
        //: The web server's own log, as the server names it: the one shown first.
        server: null,
        //: How many runs' logs of each library and kind the server keeps.
        keepRuns: null,
        //: The sections the list is in, as the server sends them: [{ section, words, aside }] (tagpup.logs.SECTIONS).
        sections: [],
        //: Each section the owner opened or folded (section -> open), and each whose older logs are shown: kept as the
        //: list is drawn again.
        opened: {},
        older: {},
        name: null,
        //: The chosen log's size as the last read of it found it (the listing's is from the page's opening), or null.
        bytes: null,
        //: The log chosen is shown in place of the list (Back to the list hides it).
        viewing: false,
        //: The run's title and how it ended, as the button that asked for its lines said them: { title, outcome } or null.
        about: null,
        //: Why the chosen log could not be read (the server's sentence: removed, or not written yet), or ''.
        why: '',
        //: INFO and worse, as the files are written: a long run's progress lines are INFO.
        level: 'INFO',
        text: '',
        //: A run's tag: only its lines ("Logs for this run").
        run: null,
        follow: false,
        records: [],
        //: Where the oldest record read begins, and where the file ended when read.
        start: null,
        end: null,
        complete: false,
        //: The request under way, so a newer one is not answered by an older.
        asked: 0,
    },
};
