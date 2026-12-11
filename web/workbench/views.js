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
 */
import { buildElement } from './common/dom.js';
import { showHash } from './common/rail.js';
import { historyView } from './history.js';
import { settingsView } from './settings.js';
import { state } from './state.js';
import { tagsView } from './tags.js';

/** The views by the hash that names them, in the order the page offers them. */
export const VIEWS = {
    settings: settingsView,
    tags: tagsView,
    history: historyView,
};

/** The tab's title of the page and of each view: 'TagPup - Settings'. */
const TITLE = 'TagPup - ';

/** Show the view the address names, in place of the one shown. */
export function showView() {
    const asked = window.location.hash.replace(/^#/, '');
    if (!asked && Object.keys(VIEWS).length) {
        showHash('#' + Object.keys(VIEWS)[0]);   // whose hashchange shows it
        return;
    }
    const name = asked;
    const view = Object.hasOwn(VIEWS, name) ? VIEWS[name] : null;
    const main = document.getElementById('view');
    main.replaceChildren();
    state.view = view ? name : '';
    document.title = TITLE + (view ? view.title : 'Library');
    if (view) {
        view.show(main);
        return;
    }
    main.append(buildElement('p', {
        className: 'view-missing',
        text: asked ? `This page has nothing called “${asked}”.` : 'Nothing to show here yet.',
    }));
}

/** Ask the view shown before it is left (`why`: the rail's `{ page }`); a view with nothing to lose goes at once. */
export function beforeLeaving(go, stay, why) {
    const view = Object.hasOwn(VIEWS, state.view) ? VIEWS[state.view] : null;
    const shown = state.view;
    const stayed = () => {
        if (shown) showHash('#' + shown);   // Back or a link changed it already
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
        if (state.view && window.location.hash === '#' + state.view) return;   // shown already, or put back
        leave(() => showView());
    });
}
