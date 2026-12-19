/**
 * Which view the workbench page shows: the one its address's hash names (/<library>/workbench/#settings), so Back,
 * reload and a bookmark reach it, and another library chosen keeps it (docs/plans/workbench-cut-3-the-rail.md).
 *
 * A view is `{ title, show(main) }`: `show` fills the page's <main>, emptied before; `title` names it in the tab. VIEWS
 * holds each view by its hash, the first the one an address with no hash shows; each is added with its page (Settings
 * 3c, History 3d, Tags 3e). An address whose hash names no view says so, and the header still works. An address
 * with no hash is given the first view's, so the rail marks the view shown by the address alone.
 *
 * A view with edits not saved asks before it is left (`leaving(go, stay, why)`, Settings'): for another library or
 * page and for another view, each through the page's one way out (chrome.js `leave`), so one question is asked and the
 * last way out chosen wins. A change of the hash cannot be refused, so a view left by Back or a link is asked after the
 * address changed, and Stay puts back the address of the view shown.
 *
 * Gather moved to TagPup's page (docs/plans/gather-redesign.md, V4): an address of the Gather view this page had -- a
 * bookmark, a tab open across an update -- goes to the same place there, the address replaced: `#gather?id=N` the
 * gathering, `#gather?folder=<path>` its Name step for the folder, `#gather` the Name step; a sentence with the link says
 * so while it goes.
 *
 * A view is shown only to a person who may use it: what its rail entry `needs` (web/common/rail.js, the one place it is
 * said; web/common/me.js `can`), so the page waits for /api/me before its first view (main.js). An address with no hash
 * is given the first view the person may use (a contributor's is History); one naming a view their role may not use
 * says so, and asks nothing. A hash may carry the view's own words after a `?` (`#history?by=wren`, from Usage): the view
 * is the part before it. A role changed while the page is open (me.js asks again at a refusal) shows the view the
 * address names again when what the person may see of it changed.
 */
import { buildElement } from './common/dom.js';
import { can } from './common/me.js';
import { RAIL_ENTRIES, pageAddress, showHash } from './common/rail.js';
import { historyView } from './history.js';
import { linksView } from './links.js';
import { settingsView } from './settings.js';
import { state } from './state.js';
import { tagsView } from './tags.js';
import { usageView } from './usage.js';
import { usersView } from './users.js';

/** The views by the hash that names them, in the order the page offers them. */
export const VIEWS = {
    settings: settingsView,
    tags: tagsView,
    history: historyView,
    users: usersView,
    links: linksView,
    usage: usageView,
};

/** The tab's title of the page and of each view: 'TagPup - Settings'. */
const TITLE = 'TagPup - ';

/** May the person use view `name`? What its rail entry needs (rail.js), as the server said (me.js). */
function mayUse(name) {
    const entry = RAIL_ENTRIES.find(each => each.page === 'workbench' && each.hash === '#' + name);
    return Boolean(entry) && can(entry.needs);
}

/** The view the address names, shown to this person: its name, or '' (none, or one their role may not use). */
function shownOf(asked) {
    return Object.hasOwn(VIEWS, asked) && mayUse(asked) ? asked : '';
}

/** The view the address's hash names: the part before a `?`. */
function askedView() {
    return window.location.hash.replace(/^#/, '').split('?')[0];
}

/** Where an address of the Gather view this page had (`#gather?...`) is on TagPup's page: its gathering, or its Name step. */
export function gatherMovedTo(hash) {
    const words = new URLSearchParams(hash.split('?')[1] || '');
    const id = words.get('id');
    const folder = words.get('folder');
    const search = new URLSearchParams([['view', 'gathering']]);
    if (id) search.set('value', id);
    else if (folder) search.set('folder', folder);
    return pageAddress('tagpup', `?${search.toString()}`);
}

/** Show the view the address names, in place of the one shown. */
export function showView() {
    state.started = true;
    const asked = askedView();
    if (asked === 'gather') {
        const to = gatherMovedTo(window.location.hash);
        const link = buildElement('a', { text: 'Gather is on the TagPup page now: open it there.', attrs: { href: to } });
        document.getElementById('view').replaceChildren(buildElement('p', { className: 'view-missing' }, [link]));
        window.location.replace(to);
        return;
    }
    const first = Object.keys(VIEWS).find(mayUse);
    if (!asked && first) {
        showHash('#' + first);   // whose hashchange shows it
        return;
    }
    const view = Object.hasOwn(VIEWS, asked) ? VIEWS[asked] : null;
    const main = document.getElementById('view');
    main.replaceChildren();
    state.view = shownOf(asked);
    state.viewHash = window.location.hash;
    document.title = TITLE + (view ? view.title : 'Library');
    if (state.view) {
        view.show(main);
        return;
    }
    main.append(buildElement('p', {
        className: 'view-missing',
        text: view ? `${view.title} is not open to your role in this library.`
            : asked ? `This page has nothing called “${asked}”.` : 'Nothing to show here yet.',
    }));
}

/** Ask the view shown before it is left (`why`: the rail's `{ page }`); a view with nothing to lose goes at once. */
export function beforeLeaving(go, stay, why) {
    const view = Object.hasOwn(VIEWS, state.view) ? VIEWS[state.view] : null;
    const shown = state.view ? state.viewHash : '';
    const stayed = () => {
        if (shown) showHash(shown);   // Back or a link changed it already
        stay();
    };
    if (view && view.leaving) view.leaving(go, stayed, why);
    else go();
}

/**
 * Show another view when the address's hash changes (a link, Back or Forward), once the view shown lets it go: asked
 * through the page's way out, `leave` (chrome.js), which a rail click or the pill's choice may still replace.
 */
export function wireViews(leave) {
    window.addEventListener('hashchange', () => {
        if (state.view && window.location.hash === state.viewHash) return;   // shown already, or put back
        leave(() => showView());
    });
    // A role changed (me.js's answer after a refusal): the view the address names shown again, when what this person
    // may see of it changed. Not before the first view: the page shows it once the server has said (main.js).
    document.addEventListener('tagpup:me', () => {
        const asked = askedView();
        if (state.started && (!asked || shownOf(asked) !== state.view)) showView();
    });
}
