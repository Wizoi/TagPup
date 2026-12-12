// The page's four jobs, as tabs in the header: Suggestions, Unknown faces, People, Folders.
//
// Each tab is a link to its view over the modes the address reads (`?mode=`; Unknown faces is the Unknown Faces bucket of
// Name faces, `&person=`), so a saved link, the rail and a tab opened in a new window show what the tab does. Which tab
// is chosen follows the state -- the mode and the person chosen in it -- and is painted wherever the address is written
// (shared.js updateURLParams); a click asks sidebar.js, which owns the mode, to open the tab's view.
import { api } from './common/api.js';
import { state } from './state.js';
import { BUCKET, isBucket } from './rules.js';

const tabList = document.getElementById('task-tabs');

/** The modes the address may name (`?mode=`); the first is the page's when it names none. */
export const MODES = Object.freeze(['folder-match', 'unmatched-faces', 'face-matching']);

/** The tabs, in their order: each one's mode, and the person it opens (Unknown faces' bucket), else null. */
export const TABS = Object.freeze([
    { key: 'suggestions', mode: 'unmatched-faces', person: null },
    { key: 'unknown', mode: 'unmatched-faces', person: BUCKET.UNKNOWN },
    { key: 'people', mode: 'face-matching', person: null },
    { key: 'folders', mode: 'folder-match', person: null },
]);

/** The tab a mode, and the person chosen in it, are: Name faces' Unknown Faces bucket is Unknown faces, the rest of it Suggestions. */
export function tabOf(mode, person) {
    if (mode === 'unmatched-faces') return person === BUCKET.UNKNOWN ? 'unknown' : 'suggestions';
    return mode === 'face-matching' ? 'people' : 'folders';
}

/** The address of a tab's view, relative to the page, so the library in the path is kept. */
function hrefOf(tab) {
    const params = new URLSearchParams({ mode: tab.mode });
    if (tab.person) params.set('person', tab.person);
    return `?${params.toString()}`;
}

const tabEls = () => (tabList ? [...tabList.querySelectorAll('[role="tab"]')] : []);

/** The chosen tab marked, and each tab's count as the list it opens last said; a list not read yet shows none. */
export function paintTabs() {
    const chosen = tabOf(state.mode, state.activePersonName);
    tabEls().forEach(el => {
        const on = el.dataset.tab === chosen;
        el.classList.toggle('active', on);
        el.setAttribute('aria-selected', String(on));
        // Roving: Tab reaches the chosen one, the arrows the others.
        el.tabIndex = on ? 0 : -1;
        const counted = state.tabCounts[el.dataset.tab];
        const count = el.querySelector('.task-count');
        count.textContent = counted ? counted.count.toLocaleString() : '';
        count.classList.toggle('hidden', !counted);
        el.title = counted ? counted.says : '';
    });
}

const plural = (n, one, many) => `${n.toLocaleString()} ${n === 1 ? one : many}`;

/** The counts in the Name faces list (/api/unmatched-faces/people): who has faces that may be them, and the Unknown Faces bucket. */
export function countQueue(rows) {
    const people = rows.filter(row => !isBucket(row.name)).length;
    const unknown = rows.find(row => row.name === BUCKET.UNKNOWN);
    state.tabCounts.suggestions = { count: people, says: `${plural(people, 'person', 'people')} with unnamed faces that may be them` };
    const faces = unknown ? unknown.count : 0;
    state.tabCounts.unknown = {
        count: faces,
        says: unknown && unknown.photos
            ? `${plural(faces, 'face', 'faces')} like nobody named, in ${plural(unknown.photos, 'photo', 'photos')}`
            : `${plural(faces, 'face', 'faces')} like nobody named`,
    };
    paintTabs();
}

/** The count in the Check people list (/api/people-with-counts): the people with named faces. */
export function countPeople(rows) {
    state.tabCounts.people = { count: rows.length, says: `${plural(rows.length, 'person', 'people')} with named faces` };
    paintTabs();
}

/** The count in the Folders list (/api/photos): the photos with a face left to name (Show matched lists the rest too). */
export function countPhotos(photos) {
    const left = photos.filter(photo => photo.unmatched_count > 0).length;
    state.tabCounts.folders = { count: left, says: `${plural(left, 'photo', 'photos')} with a face left to name` };
    paintTabs();
}

/**
 * The counts of the people lists the open view does not read, read once at the start. Folders' list is every photo with a
 * face to name, megabytes on a large library: its count shows once it has been opened. A list that fails leaves its tab
 * without a count, as before it was read.
 */
export function readTabCounts() {
    const read = (path, count) => api.fetch(path)
        .then(res => (res.ok ? res.json() : null))
        .then(rows => { if (Array.isArray(rows)) count(rows); })
        .catch(() => {});
    if (state.mode !== 'unmatched-faces') read('/api/unmatched-faces/people', countQueue);
    if (state.mode !== 'face-matching') read('/api/people-with-counts', countPeople);
}

/**
 * The tabs' links and keys, `open(tab)` called with the tab chosen: a click, or Enter or Space on the focused one. The arrows,
 * Home and End move the focus along them (a tablist); a click with Ctrl, Shift or the middle button is the link's own.
 */
export function wireTabs(open) {
    if (!tabList) return;
    tabEls().forEach(el => {
        el.href = hrefOf(TABS.find(tab => tab.key === el.dataset.tab));
    });
    tabList.addEventListener('click', e => {
        const el = e.target.closest('[role="tab"]');
        if (!el || e.ctrlKey || e.metaKey || e.shiftKey || e.button !== 0) return;
        e.preventDefault();
        open(TABS.find(tab => tab.key === el.dataset.tab));
    });
    tabList.addEventListener('keydown', e => {
        const els = tabEls();
        const at = els.indexOf(document.activeElement);
        if (at === -1) return;
        if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            els[at].click();
            return;
        }
        const to = { ArrowRight: at + 1, ArrowLeft: at - 1, Home: 0, End: els.length - 1 }[e.key];
        if (to === undefined) return;
        e.preventDefault();
        els[(to + els.length) % els.length].focus();
    });
    paintTabs();
}
