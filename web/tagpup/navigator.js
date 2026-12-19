// TagPup's page: the navigator beside the grid (docs/ARCHITECTURE.md, phase 9c): the sidebar's one pane. It is four sections as
// tabs -- Folders, Keywords, People, Dates -- each a tree or a list of what the library holds with the photos
// counted, a filter box, and nothing drawn that is not on screen. A click opens the library view of the item
// (library-view.js openLibraryView) -- a folder the library holds no photo in yet opens from the disk in the same head
// (openFromDisk) -- so the address names the source and Back, Forward and a bookmark work, and the
// item that is open is the one highlighted, in the tab it belongs to.
//
// Each section is read from GET /api/library/navigator?section= when its tab is first opened, and again -- the counts
// are read at each call -- after an edit that changes counts (debounced), on Refresh view, and at an index's end. The
// Folders tab also names the folders the library's index queue holds, a folder just added among them before it holds a
// photo, each marked queued or indexing (the server's: services/library_view.py _folders; DECISIONS 2026-11-26). The tab
// keeps no clock of its own: the page's one follower of the queue (suggestions.js indexesHeard) marks it out of date as
// the queue moves, so its count fills and its mark goes with the queue -- a cancel too -- and it is read again on screen,
// or when its tab is opened.
// An answer that is not the newest asked for its section is dropped, and a section is painted into its own panel only: a
// tab opened while another loads, or a source followed before its section is here, paints nowhere else. A section that cannot be read
// says why in a sentence (the server's: a library at an older schema, an unplaced root); never a trace.
//
// What is drawn is navigator-model.js's rows through navigator-tree.js: at most 1,500 for a tree's open branches, 5,000 for a flat list.
//
// SEVERAL ROWS AT ONCE (the owner's review, #672), in every tab: a click selects a row (and every row under it) and opens
// its view; Ctrl-click adds a row or takes it away; Shift-click selects every row drawn from the last one picked to this one
// (Ctrl+Shift adds them); Ctrl+A every row drawn; the keys are Space and Enter, Ctrl+Space and Shift+Space. The view is the
// union of the rows selected: one source when it is one row, else `any_of` their sources (navigator-model.js compress), so the
// address holds the selection and Back, Forward and a bookmark restore it. A row selected stays selected when the filter
// hides it, and when another tab is shown; Ctrl-click in another tab adds its rows to the same union; a plain click anywhere
// starts again. A click that would leave nothing selected leaves the selection as it is.
//
// FILTER MODE (docs/plans/advanced-filtering.md; filter-bar.js): the toggle above the tabs. On, a click on a row with a source
// changes its mark -- off, + any of, & must, - not, off -- Ctrl-click makes it +, and a row that only groups opens or closes; the
// marks drawn are the open filter's. Off, every click above is as it was.
//
// THE DISK (docs/plans/workbench-cut-1-tree-lists-the-disk.md, cut 1-3): in a library with roots the Folders tab starts from
// them, read with the library's tree (GET /api/library/folder-children, no path), and a branch drawn open is read from the
// disk (?path=), each folder with its mark, merged under the same rows by the key of its path (navigator-model.js mergeDisk).
// One read a branch at a time: a branch opened, closed and opened again while it is read asks once. A branch the disk refused
// (a share not answering) keeps the rows it had, says the server's sentence in the tab, and is asked again when it is opened
// again; the roots refused (the share waking as the page opens) are asked again when the tab or the pane is shown again, or a
// branch is opened (tryAgain). As the counts change (an edit, Refresh view, an index's end) every listing is out of date and
// the roots and the branches drawn open are read again, the others when they are drawn; as the index queue moves, only
// the listings naming a folder it moved (navigator-model.js listingsTheQueueMoved), and a listing in flight then is read
// again as it lands only if it is one of them (#3999). A plain click on a folder the library holds nothing in or under opens it from
// the disk (openFromDisk); any other, one with new files too, opens its view.
// The disk is a contributor's (GET /api/library/folder-children is CONTRIBUTE, tagpup/web/auth.py): a person who may not
// contribute (web/common/me.js) is asked no listing, and their tab is the library's tree alone. The tab is read before
// /api/me answers, so the roots are asked when the tree lands or the answer comes, whichever is second, if the person
// may; an answer that no longer may drops what the disk said.
//
// ALL PHOTOS (docs/plans/workbench-cut-3-the-rail.md, 3f): the Folders tab's first row, above its tree, opens the whole
// library (library-view.js browseWholeLibrary), and is highlighted while that view is open. It counts nothing: the
// navigator reads no count of the whole library.
//
// The sort is the view's header's Sort by (sort-menu.js, #714; it was one control above the tabs, #671): the order a view was
// opened in is the one the next view is opened in (state.nav.order), whichever tab it is opened from.
import { api } from './common/api.js';
import { buildElement } from './common/dom.js';
import { can } from './common/me.js';
import { upper } from './hooks.js';
import { state } from './state.js';
import { sidebarPaneLibrary } from './elements.js';
import { openFolder } from './folder.js';
import { gatheringOpen } from './gathering-view.js';
import { closeViewOntoFolder, openLibraryView } from './library-view.js';
import { DEFAULT_ORDER, MAX_MEMBERS, addressTooLong } from './library-source.js';
import {
    ROOTS, compress, diskRefusal, filterKey, filterMember, indexSection, listingsTheQueueMoved, markOf, membersOf, mergeDisk,
    peopleGroupIds, rowTree,
    sectionOf, sectionRows, selectedRows, specOfMembers, withRowsUnder
} from './navigator-model.js';
import { pathKey } from './common/paths.js';
import { filterFollows, markRow, setFilterMode, shownMarks } from './filter-bar.js';
import { paintRows, rowElement, tabKeyTarget, treeKeyAction } from './navigator-tree.js';

const NAV_ORDER = ['folders', 'keywords', 'people', 'dates'];

const NAV_SECTIONS = {
    folders: {
        label: 'Folders', tree: true, noun: 'folders', loading: 'Loading the folders...',
        empty: 'The library holds no photos in any folder yet.',
    },
    keywords: {
        label: 'Keywords', tree: true, noun: 'keywords', loading: 'Loading the keywords...',
        empty: 'The library has no keywords yet.',
    },
    people: {
        label: 'People', tree: true, noun: 'people', loading: 'Loading the people...',
        empty: 'No photo names a person yet.',
    },
    dates: {
        label: 'Dates', tree: true, noun: 'dates', loading: 'Loading the dates...',
        empty: 'No photo has a date yet.',
    },
};

/** How long a filter waits for the next key before it filters. */
export const NAV_FILTER_MS = 120;
/** How long after an edit the counts are read again: edits come in runs, and one read answers them all. */
export const NAV_COUNTS_MS = 1200;

function panelOf(name) {
    return document.getElementById(`nav-panel-${name}`);
}

function partsOf(name) {
    const panel = panelOf(name);
    return {
        panel,
        filter: panel.querySelector('.nav-filter'),
        status: panel.querySelector('.nav-status'),
        tree: panel.querySelector('.nav-tree'),
        note: panel.querySelector('.nav-note'),
    };
}

// ---- Drawing a section ----------------------------------------------------------------------

/** Is this section on screen: is it the tab shown? Only that is drawn. */
function onScreen(name) {
    return state.nav.tab === name;
}

function paintSection(name) {
    const sec = state.nav.sections[name];
    const cfg = NAV_SECTIONS[name];
    const { status, tree, note } = partsOf(name);
    const chosen = sec.index && state.nav.followed ? selectedRows(name, sec.index, state.nav.followed) : { rows: new Set(), open: [] };
    let reveal = false;
    if (chosen.rows.size && sec.reveal) {
        for (const id of chosen.open) sec.expanded.add(id);
        sec.reveal = false;
        reveal = true;
    }
    const { rows, hidden } = sectionRows(name, sec.index, sec.expanded, sec.filter);
    sec.rows = rows;
    const shown = shownMarks();
    const marks = new Map();
    if (shown) {
        for (const row of rows) {
            const sign = row.spec ? shown.get(filterKey(row.spec)) : null;
            if (sign) marks.set(row.id, markOf(sign));
        }
    }
    paintRows(tree, rows, { selected: chosen.rows, currentId: sec.currentId, tree: cfg.tree, marks });
    const wanted = sec.filter.trim();
    const refused = state.nav.filter.on ? state.nav.filter.notice : '';
    const diskSaid = name === 'folders' ? diskRefusal(sec.disk, rows) : '';
    let said = '';
    if (sec.status === 'loading' && !sec.index) said = cfg.loading;
    else if (sec.message) said = sec.message;
    else if (diskSaid) said = diskSaid;
    else if (refused) said = refused;
    else if (sec.notice) said = sec.notice;
    else if (sec.index && rows.length === 0) said = wanted ? `Nothing matches “${wanted}”.` : cfg.empty;
    setSaid(status, said, Boolean(sec.message || diskSaid || refused || sec.notice));
    let more = '';
    if (hidden > 0) more = `${hidden.toLocaleString()} more are not shown. Type in the filter to narrow the list.`;
    else if (name === 'dates' && sec.index && sec.index.undated > 0 && !wanted) {
        more = `${sec.index.undated.toLocaleString()} ${sec.index.undated === 1 ? 'photo has' : 'photos have'} no date.`;
    }
    if (wanted && chosen.rows.size) {
        // The filter hides rows; what is selected stays selected, and says so.
        const drawnIds = new Set(rows.map(row => row.id));
        const unseen = [...chosen.rows].filter(id => !drawnIds.has(id)).length;
        if (unseen) more = `${more ? `${more} ` : ''}${unseen.toLocaleString()} selected ${unseen === 1 ? 'row is' : 'rows are'} hidden by the filter and still selected.`;
    }
    note.textContent = more;
    note.classList.toggle('hidden', !more);
    tree.setAttribute('aria-busy', sec.status === 'loading' ? 'true' : 'false');
    if (reveal) {
        // The row just clicked if it is selected, else the first selected row drawn.
        const target = chosen.rows.has(sec.currentId) ? sec.currentId : (rows.find(row => chosen.rows.has(row.id)) || {}).id;
        const el = target ? rowElement(tree, target) : null;
        if (el) el.scrollIntoView({ block: 'nearest' });
    }
    if (name === 'folders') readOpenBranches(rows);
}

function setSaid(el, text, problem) {
    if (el.textContent !== text) el.textContent = text;
    el.classList.toggle('hidden', !text);
    el.classList.toggle('nav-problem', problem);
}

function paintIfShown(name) {
    if (onScreen(name)) paintSection(name);
}

// ---- Reading a section ----------------------------------------------------------------------

/**
 * Ask the library for a section's counts. `quiet`: the rows that are there stay while it is read (counts after an
 * edit, Refresh view), so nothing flickers and what is open stays open. Resolves when this ask is answered or dropped.
 */
function loadSection(name, quiet) {
    const sec = state.nav.sections[name];
    const cfg = NAV_SECTIONS[name];
    sec.asked += 1;
    const token = sec.asked;
    sec.stale = false;
    if (!quiet || !sec.index) {
        sec.status = 'loading';
        sec.message = '';
    }
    paintIfShown(name);
    // The roots are read with the counts when they never were or are out of date (navigatorCountsChanged, tryAgain).
    const rootsHeld = name === 'folders' ? sec.disk.get(ROOTS) : null;
    const roots = name === 'folders' && (!rootsHeld || rootsHeld.stale) ? readListing(ROOTS, null) : null;
    const asking = Promise.all([api.fetch(`/api/library/navigator?section=${name}`).then(replyOf), roots])
        .then(([{ ok, status, body }]) => {
            if (token !== sec.asked) return;             // a newer ask is out: this answer is not the section's
            if (!ok) {
                const failure = new Error((body && body.error) || `The library answered ${status}.`);
                failure.fromServer = true;
                throw failure;
            }
            const index = indexSection(name, body || {});
            if (name === 'folders') {
                for (const key of listingsTheQueueMoved(sec.disk, sec.indexed, index)) sec.disk.get(key).stale = true;
                sec.indexed = index;
                sec.index = mergeDisk(index, sec.disk);
                if (!sec.disk.has(ROOTS)) readListing(ROOTS, null);   // /api/me answered after the tab was first asked
            } else sec.index = index;
            sec.status = 'ready';
            sec.message = '';
            if (!sec.opened) {
                // People's branches start open: the people show under their headers (#673).
                for (const id of peopleGroupIds(name === 'people' ? sec.index : null)) sec.expanded.add(id);
                sec.opened = true;
            }
            paintIfShown(name);
            if (name === 'keywords' || name === 'people') filterFollows();   // a chip's tag or person, still there or not
        })
        .catch(err => {
            if (token !== sec.asked) return;
            // The library saying why it will not (an older schema, a root this computer does not place) is an answer, not a fault.
            (err.fromServer ? console.warn : console.error)(`Could not read the navigator's ${name}:`, err);
            sec.status = sec.index ? 'ready' : 'error';
            sec.message = err.fromServer ? err.message : `Could not read the ${cfg.noun} (${err.message}).`;
            paintIfShown(name);
        })
        .finally(() => {
            if (sec.pending === asking) sec.pending = null;
        });
    sec.pending = asking;
    return asking;
}

function replyOf(res) {
    return res.json().catch(() => ({})).then(body => ({ ok: res.ok, status: res.status, body }));
}

/**
 * Read the folders `path` holds on disk (null: the library's roots) into the Folders section's `disk` under `key`, and draw
 * the tab again with them. A listing being read is not asked again (its promise is answered); one out of date (`stale`)
 * or never read is. What it held stays while it is read, and when it is refused: the reply's sentence is kept beside it.
 * Resolves when it is answered; never rejects. Asks nothing of a person who may not contribute (the route would refuse).
 */
function readListing(key, path) {
    if (!can('contribute')) return Promise.resolve();
    const sec = state.nav.sections.folders;
    const before = sec.disk.get(key);
    if (before && before.pending) return before.pending;
    const entry = { status: 'loading', folders: before ? before.folders : null, message: '', stale: false, pending: null };
    sec.disk.set(key, entry);
    const url = path === null ? '/api/library/folder-children' : `/api/library/folder-children?path=${encodeURIComponent(path)}`;
    entry.pending = api.fetch(url).then(replyOf)
        .then(({ ok, status, body }) => {
            if (ok) {
                entry.status = 'ready';
                entry.folders = body && Array.isArray(body.folders) ? body.folders : [];
            } else {
                entry.status = 'refused';
                entry.message = (body && body.error) || `The library answered ${status}.`;
            }
        })
        .catch(err => {
            console.error('Could not read the folders on disk:', err);
            entry.status = 'refused';
            entry.message = `Could not read the folders on disk (${err.message}).`;
        })
        .finally(() => {
            entry.pending = null;
            if (sec.disk.get(key) !== entry || !sec.indexed) return;   // another read since, or the tab's first is not here
            sec.index = mergeDisk(sec.indexed, sec.disk);
            paintIfShown('folders');
        });
    return entry.pending;
}

/** The roots, and the branches drawn open, whose folders on disk are not read, or are out of date: read, each once. */
function readOpenBranches(rows) {
    const sec = state.nav.sections.folders;
    const roots = sec.disk.get(ROOTS);
    if (roots && roots.stale) readListing(ROOTS, null);
    for (const row of rows) {
        if (!row.expanded && !row.list) continue;
        const key = pathKey(row.spec.value);
        const entry = sec.disk.get(key);
        if (row.list ? !entry || entry.stale : row.listed && entry && entry.stale) readListing(key, row.spec.value);
    }
}

/**
 * A section's index for another feature -- the search's picker reads the keywords and the people from here, the names the
 * navigator's rows are (search.js): resolves the index, read first when it has not been or its counts are out of date (an
 * ask already under way is waited for, not repeated), or null when it cannot be read (`state.nav.sections[name].message` says
 * why). Paints the section only if it is on screen.
 */
export function readSectionIndex(name) {
    const sec = state.nav.sections[name];
    if (sec.pending) return sec.pending.then(() => sec.index);
    if (sec.index && !sec.stale) return Promise.resolve(sec.index);
    return loadSection(name, true).then(() => sec.index);
}

/** Read a section if it has not been, or its counts are out of date; draw it either way. A listing the disk refused is
 * asked again as it is drawn (tryAgain). */
function ensureLoaded(name) {
    const sec = state.nav.sections[name];
    tryAgain(name, null);
    if (sec.status === 'idle' || sec.status === 'error') return loadSection(name, false);
    if (sec.stale) return loadSection(name, true);
    paintSection(name);
    return Promise.resolve();
}

/**
 * Counts changed -- a write finished, or the view was refreshed: every section read is out of date, and the one
 * on screen is read again after a moment (or `now`), the others when their tab is opened. `section`: that one alone (the
 * Folders tab as the index queue moves: suggestions.js foldersHeard); a read already due reads it too, and the search's
 * picker, which offers no folder, is not read again for it. Every folder listed from the disk is out of date too, but
 * for the queue moving: its read marks out of date only the listings the folders it moved are in (loadSection).
 */
export function navigatorCountsChanged({ now = false, section = null } = {}) {
    const nav = state.nav;
    let any = false;
    if (!section) for (const entry of nav.sections.folders.disk.values()) entry.stale = true;
    for (const name of section ? [section] : NAV_ORDER) {
        if (nav.sections[name].index) {
            nav.sections[name].stale = true;
            any = true;
        }
    }
    if (!any || (section && nav.timer)) return;
    window.clearTimeout(nav.timer);
    nav.timer = window.setTimeout(() => {
        nav.timer = null;
        ensureLoaded(nav.tab);
        // The names the search's picker offers are read again if it is open: on the same pause, once for a run of writes (#768),
        // and after the tab's own read, whose answer it then shares.
        if (!section) upper.searchVocabularyChanged();
    }, now ? 0 : NAV_COUNTS_MS);
}

// ---- The tabs -----------------------------------------------------------------------------------

function selectTab(name, { focus = false, load = true } = {}) {
    state.nav.tab = name;
    for (const each of NAV_ORDER) {
        const tab = document.getElementById(`nav-tab-${each}`);
        tab.setAttribute('aria-selected', each === name ? 'true' : 'false');
        tab.tabIndex = each === name ? 0 : -1;
        tab.classList.toggle('active', each === name);
        panelOf(each).classList.toggle('hidden', each !== name);
    }
    if (focus) document.getElementById(`nav-tab-${name}`).focus();
    if (load) ensureLoaded(name);
}

/**
 * The view that is open (or none) is the source highlighted, in the tab it belongs to, with the branches to it
 * open, and the tab shown read if it is not. Called as a view opens, as one closes, and as the page starts with none.
 * A gathering's view, its Name step too, has no navigator and no Selection details panel (DECISIONS 2026-12-19, two rows):
 * the body's `gathering-open`, under which the stylesheet hides the sidebar, its resizer, the panel and its Details
 * button; leaving the gathering brings them back as they were.
 */
export function navigatorFollows() {
    const nav = state.nav;
    const lib = state.library;
    document.body.classList.toggle('gathering-open', gatheringOpen(lib));
    nav.filter.leaving = false;   // the search left is gone: the next click acts on what is open now
    nav.followed = lib && !lib.invalid ? { kind: lib.kind, value: lib.value, recursive: lib.recursive } : null;
    if (lib && !lib.invalid) {
        nav.order = lib.order || DEFAULT_ORDER;
        nav.media = lib.media;   // Show's choice (filter-menu.js), as the order
    }
    const target = sectionOf(nav.followed);
    const touched = new Set(membersOf(nav.followed).map(sectionOf));
    for (const name of NAV_ORDER) nav.sections[name].reveal = touched.has(name);
    // A Ctrl-click in one tab keeps the tab: the union may start in another.
    if (target && !touched.has(nav.tab)) selectTab(target, { load: false });
    const folders = panelOf('folders');
    const all = folders ? folders.querySelector('.nav-all') : null;   // built with the panels (allPhotosRow)
    if (all) {
        const shown = Boolean(nav.followed) && nav.followed.kind === 'all';
        all.classList.toggle('current', shown);
        if (shown) all.setAttribute('aria-current', 'true');
        else all.removeAttribute('aria-current');
    }
    ensureLoaded(nav.tab);
    readForMarks();
}

/** The keywords or the people read, once, when a chip of the filter shown names one: the chip says whether it is still there. */
function readForMarks() {
    const marks = shownMarks();
    if (!marks) return;
    const named = new Set([...marks.keys()].map(key => sectionOf(filterMember(key))));
    for (const name of ['keywords', 'people']) {
        const sec = state.nav.sections[name];
        if (named.has(name) && !sec.index && !sec.pending && sec.status !== 'error') readSectionIndex(name);
    }
}

/** The toggle, the hint beside it and the rows say whether Filter mode is on. */
function paintFilterMode() {
    const on = state.nav.filter.on;
    const toggle = document.getElementById('nav-filter-toggle');
    toggle.setAttribute('aria-pressed', on ? 'true' : 'false');
    toggle.classList.toggle('active', on);
    document.getElementById('nav-filter-help').classList.toggle('hidden', !on);
    sidebarPaneLibrary.classList.toggle('filter-mode', on);
}

function toggleFilterMode() {
    setFilterMode(!state.nav.filter.on);
    paintFilterMode();
    readForMarks();
    paintIfShown(state.nav.tab);
}

// ---- Rows: opening, expanding, the keys ---------------------------------------------------------

function setExpanded(name, id, open) {
    const sec = state.nav.sections[name];
    if (open) sec.expanded.add(id);
    else sec.expanded.delete(id);
    if (open) tryAgain(name, id);
    paintSection(name);
}

/**
 * The Folders tab shown again (no `id`), or a branch of it opened (`id`): the roots' listing the disk refused, and the
 * branch's, are asked again as the tab is drawn (readOpenBranches) -- a share that was waking may answer now (#4001).
 */
function tryAgain(name, id) {
    if (name !== 'folders') return;
    const sec = state.nav.sections.folders;
    const row = id === null ? null : sec.rows.find(each => each.id === id);
    for (const key of [ROOTS, row && row.spec ? pathKey(row.spec.value) : null]) {
        const entry = key === null ? null : sec.disk.get(key);
        if (entry && entry.status === 'refused') entry.stale = true;
    }
}

/**
 * A row picked: alone (a click, Enter, Space), added or taken away (`ctrl`), or the rows drawn from the last one picked to
 * it (`shift`; with `ctrl` they are added). Selecting a row selects every row under it; the view opened is the union of
 * what is selected, in the fewest sources (navigator-model.js compress). A plain click also opens a closed branch.
 */
function chooseRow(name, id, { ctrl = false, shift = false } = {}) {
    if (state.nav.filter.on) {
        markThisRow(name, id, ctrl);
        return;
    }
    const sec = state.nav.sections[name];
    const tree = rowTree(name, sec.index);
    const row = sec.rows.find(each => each.id === id);
    if (!tree || !row || !tree.children.has(id)) return;
    sec.currentId = id;
    if (!ctrl && !shift && row.fromDisk) {
        if (row.expandable && !row.expanded) sec.expanded.add(id);
        tryAgain(name, id);
        paintSection(name);
        openFromDisk(row.spec.value);
        return;
    }
    const followed = state.nav.followed;
    const current = selectedRows(name, sec.index, followed).rows;
    let next;
    if (shift) {
        const drawnIds = sec.rows.map(each => each.id);
        const firstSelected = drawnIds.find(each => current.has(each));
        const from = drawnIds.indexOf(drawnIds.includes(sec.anchor) ? sec.anchor : (firstSelected || id));
        const to = drawnIds.indexOf(id);
        const range = drawnIds.slice(Math.min(from, to), Math.max(from, to) + 1);
        const picked = withRowsUnder(tree, range);
        next = ctrl ? new Set([...current, ...picked]) : picked;
    } else if (ctrl) {
        sec.anchor = id;
        const under = withRowsUnder(tree, [id]);
        next = new Set(current);
        for (const each of under) {
            if (current.has(id)) next.delete(each);
            else next.add(each);
        }
    } else {
        sec.anchor = id;
        next = withRowsUnder(tree, [id]);
        if (row.expandable && !row.expanded) sec.expanded.add(id);
    }
    // Ctrl keeps what other tabs selected; a plain click or Shift-click starts again.
    const kept = ctrl ? membersOf(followed).filter(member => sectionOf(member) !== name) : [];
    const members = [...kept, ...compress(tree, next)];
    if (!members.length) {
        sec.notice = 'One row at least stays selected: click another row to show it instead.';
        paintSection(name);
        return;
    }
    if (members.length > MAX_MEMBERS) {
        sec.notice = `That selects ${members.length.toLocaleString()} rows; a view shows at most ${MAX_MEMBERS.toLocaleString()} at once. `
            + 'Select fewer, or a row above them.';
        paintSection(name);
        return;
    }
    const spec = specOfMembers(members);
    if (addressTooLong({ ...spec, order: state.nav.order })) {
        // The address holds the selection, and one this long could not be reloaded or bookmarked (#696).
        sec.notice = `Those ${members.length.toLocaleString()} rows are too many to name in the page's address. Select fewer, or a row above them.`;
        paintSection(name);
        return;
    }
    sec.notice = '';
    paintSection(name);
    openLibraryView(spec);
}

/**
 * A folder the library holds no photo in or under yet (one the index queue holds, one on disk only), clicked: its view would
 * hold nothing, so it is opened from the disk in the same head (owner, 2026-11-26; docs/plans/workbench-cut-1-tree-lists-the-disk.md:
 * opening never adds; the head offers Add to the library) -- a view open closed onto it as a new place in the history
 * (library-view.js closeViewOntoFolder), else opened in the folder's place (folder.js openFolder). A folder the disk refuses says
 * why in the head.
 */
function openFromDisk(folder) {
    if (state.library) closeViewOntoFolder(folder);
    else openFolder(folder);
}

/**
 * Filter mode: a row with a source changes its mark (Ctrl: any of, filter-bar.js markRow); a row that only groups (a branch of
 * people, the junk years) opens or closes.
 */
function markThisRow(name, id, ctrl) {
    const sec = state.nav.sections[name];
    const row = sec.rows.find(each => each.id === id);
    if (!row) return;
    sec.currentId = id;
    if (!row.spec) {
        if (row.expandable) setExpanded(name, id, !row.expanded);
        return;
    }
    markRow(row.spec, { ctrl });
    paintSection(name);
}

/** Ctrl+A: every row drawn, and the rows under them. Not in Filter mode, where a row is marked one at a time. */
function chooseAllRows(name) {
    const sec = state.nav.sections[name];
    if (!sec.rows.length || state.nav.filter.on) return;
    const first = sec.rows[0].id;
    const last = sec.rows.at(-1).id;
    sec.anchor = first;
    chooseRow(name, last, { shift: true });
}

/** The arrow keys are on this row: it is the section's one tab stop. */
function makeCurrent(name, id) {
    const sec = state.nav.sections[name];
    const { tree } = partsOf(name);
    const before = sec.currentId ? rowElement(tree, sec.currentId) : null;
    if (before) before.tabIndex = -1;
    sec.currentId = id;
    const el = rowElement(tree, id);
    if (el) el.tabIndex = 0;
    return el;
}

function rowIdOf(target) {
    const row = target && target.closest ? target.closest('.nav-row') : null;
    return row ? row.dataset.row : null;
}

function wireSection(name) {
    const cfg = NAV_SECTIONS[name];
    const sec = state.nav.sections[name];
    const { filter, tree } = partsOf(name);
    filter.addEventListener('input', () => {
        window.clearTimeout(sec.filterTimer);
        sec.filterTimer = window.setTimeout(() => {
            sec.filterTimer = null;
            sec.filter = filter.value;
            paintSection(name);
        }, NAV_FILTER_MS);
    });
    filter.addEventListener('keydown', (e) => {
        if (e.key === 'ArrowDown' && sec.rows.length) {
            e.preventDefault();
            const el = makeCurrent(name, sec.currentId && sec.rows.some(r => r.id === sec.currentId) ? sec.currentId : sec.rows[0].id);
            if (el) el.focus();
        } else if (e.key === 'Escape' && filter.value) {
            e.preventDefault();
            filter.value = '';
            filter.dispatchEvent(new Event('input'));
        }
    });
    tree.addEventListener('mousedown', (e) => {
        if (e.shiftKey && rowIdOf(e.target)) e.preventDefault();   // a Shift-click selects rows, not the text between them
    });
    tree.addEventListener('click', (e) => {
        const id = rowIdOf(e.target);
        if (!id) return;
        makeCurrent(name, id);
        const twisty = e.target.closest('.nav-twisty');
        const row = sec.rows.find(each => each.id === id);
        if (twisty && row && row.expandable && !e.shiftKey && !e.ctrlKey && !e.metaKey) setExpanded(name, id, !row.expanded);
        else chooseRow(name, id, { ctrl: e.ctrlKey || e.metaKey, shift: e.shiftKey });
    });
    tree.addEventListener('focusin', (e) => {
        const id = rowIdOf(e.target);
        if (id && id !== sec.currentId) makeCurrent(name, id);
    });
    tree.addEventListener('keydown', (e) => {
        const ctrl = e.ctrlKey || e.metaKey;
        if (ctrl && !e.altKey && (e.key === 'a' || e.key === 'A')) {
            e.preventDefault();
            e.stopPropagation();
            chooseAllRows(name);
            return;
        }
        if (e.key === ' ' && !e.altKey && (ctrl || e.shiftKey)) {
            e.preventDefault();
            e.stopPropagation();
            const at = rowIdOf(e.target) || sec.currentId;
            if (at) chooseRow(name, at, { ctrl, shift: e.shiftKey });
            return;
        }
        if (ctrl || e.altKey) return;
        const id = rowIdOf(e.target) || sec.currentId;
        const action = treeKeyAction(e.key, sec.rows, id, cfg.tree);
        if (!action) return;
        e.preventDefault();
        e.stopPropagation();
        if (action.focus) {
            const el = makeCurrent(name, action.focus);
            if (el) {
                el.focus();
                el.scrollIntoView({ block: 'nearest' });
            }
        } else if (action.open) setExpanded(name, action.open, true);
        else if (action.close) setExpanded(name, action.close, false);
        else if (action.activate) chooseRow(name, action.activate);
    });
}

function buildPanels() {
    const toggle = buildElement('button', {
        className: 'nav-filter-toggle', id: 'nav-filter-toggle', text: 'Tree filter',
        attrs: { type: 'button', 'aria-pressed': 'false' },
        title: 'Tree filter: a click on a row marks it + any of, & must, - not, or off, to combine folders, tags, people and dates. Off, a click shows the row',
    });
    toggle.addEventListener('click', toggleFilterMode);
    sidebarPaneLibrary.appendChild(buildElement('div', { className: 'nav-head' }, [
        toggle,
        buildElement('span', {
            className: 'nav-filter-help hidden', id: 'nav-filter-help',
            text: 'Click: + any of, & must, - not, off. Ctrl-click: +',
        }),
    ]));
    const tabs = buildElement('div', {
        className: 'nav-tabs', id: 'nav-tabs',
        attrs: { role: 'tablist', 'aria-label': 'Browse the library by', 'data-own-keys': true },
    });
    for (const name of NAV_ORDER) {
        const tab = buildElement('button', {
            className: 'nav-tab', id: `nav-tab-${name}`, text: NAV_SECTIONS[name].label,
            attrs: { type: 'button', role: 'tab', 'aria-controls': `nav-panel-${name}`, 'aria-selected': 'false', tabindex: '-1' },
            data: { section: name },
        });
        tab.addEventListener('click', () => selectTab(name, { focus: false }));
        tabs.appendChild(tab);
    }
    tabs.addEventListener('keydown', (e) => {
        if (e.ctrlKey || e.metaKey || e.altKey) return;
        const at = NAV_ORDER.indexOf(state.nav.tab);
        const to = tabKeyTarget(e.key, at, NAV_ORDER.length);
        if (to < 0) return;
        e.preventDefault();
        e.stopPropagation();
        selectTab(NAV_ORDER[to], { focus: true });
    });
    sidebarPaneLibrary.appendChild(tabs);
    for (const name of NAV_ORDER) {
        const cfg = NAV_SECTIONS[name];
        sidebarPaneLibrary.appendChild(buildElement('div', {
            className: 'nav-panel hidden', id: `nav-panel-${name}`,
            attrs: { role: 'tabpanel', 'aria-labelledby': `nav-tab-${name}` }, data: { section: name },
        }, [
            buildElement('input', {
                className: 'nav-filter',
                attrs: { type: 'search', placeholder: `Filter ${cfg.noun}...`, 'aria-label': `Filter ${cfg.noun}`, autocomplete: 'off' },
            }),
            ...(name === 'folders' ? [allPhotosRow()] : []),
            buildElement('div', { className: 'nav-status hidden', attrs: { role: 'status' } }),
            buildElement('div', {
                className: 'nav-tree',
                attrs: { role: cfg.tree ? 'tree' : 'listbox', 'aria-label': cfg.label, 'data-own-keys': true },
            }),
            buildElement('div', { className: 'nav-note hidden' }),
        ]));
        wireSection(name);
    }
    selectTab(state.nav.tab, { load: false });
    paintFilterMode();
}

const WHOLE_LIBRARY = { kind: 'all', value: null, recursive: false };

/** The Folders tab's All photos: the whole library's view. */
function allPhotosRow() {
    const row = buildElement('button', {
        className: 'nav-row nav-all', id: 'nav-all-photos',
        attrs: { type: 'button' }, title: 'Every photo the library holds',
    }, [buildElement('span', { className: 'nav-label', text: 'All photos' })]);
    // upper: Today closes over a view already open, which browseWholeLibrary would leave be (#4004)
    row.addEventListener('click', () => upper.leaveTodayFor(WHOLE_LIBRARY));
    return row;
}

/**
 * What the person may do, heard (web/common/me.js): the roots asked if they may contribute and the tree is here (else
 * its landing asks them), or every listing dropped if they no longer may.
 */
function roleHeard() {
    const sec = state.nav.sections.folders;
    if (can('contribute')) {
        if (sec.indexed && !sec.disk.has(ROOTS)) readListing(ROOTS, null);
        return;
    }
    if (!sec.disk.size) return;
    sec.disk.clear();
    if (!sec.indexed) return;
    sec.index = mergeDisk(sec.indexed, sec.disk);
    paintIfShown('folders');
}

/** Build the navigator's panels. Starts nothing: a section is read when it is shown (navigatorFollows, as the page starts). */
export function wireNavigator() {
    buildPanels();
    document.addEventListener('tagpup:me', roleHeard);
}
