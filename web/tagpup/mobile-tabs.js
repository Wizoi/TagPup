/**
 * The phone page's bar of tabs (docs/plans/phone-redesign.md, "The three screens"): Albums first (mobile-albums.js,
 * docs/plans/albums.md cut 4, the owner 2026-12-13; the person's account is its picture at the top of Albums), Today
 * (mobile-today.js, docs/plans/on-this-day.md cut 6; the page still opens on it), Recent (mobile-recent.js, docs/plans/recent-redesign.md cut B; beside Today, the owner
 * 2026-12-12, so new photos are a tap away), Library (Browse) and Collections (mobile-collections.js, docs/plans/collections.md
 * cut 3), at the bottom where a thumb reaches them. The Grid has no tab of its own (the owner, 2026-12-12: Photos was the
 * library with nothing chosen, Filter the chip already above every grid): Library's All photos opens it, and Library is
 * lit over it. A tab is a screen of mobile-screens.js and a press is
 * `openScreen`, a step of history: Back goes to the screen the tab was pressed on, and leaves the page only from the
 * first step, as before. A press on the tab of the screen shown, at the place the press would open, opens nothing
 * (openScreen's own check), so rapid presses add a step for each change of tab and none for the same tab again.
 *
 * Albums opens its shelves; Today its tiles; Recent the newest folders; Library the top of Browse; Collections the person's list of them;
 * Review, an admin's alone (data-needs, web/common/me.js), the library's gatherings (mobile-review.js). The list of
 * libraries is the bar's library pill's (mobile-library.js; docs/plans/workbench-first-slice.md, S6), not a tab: on it
 * no tab is lit.
 *
 * The bar is drawn from the screen shown after every step (a press, Back, Forward, a reload), the tab of that screen
 * lit. It is hidden over the Photo screen, a Today story and a gathering open in Review, each over the whole screen with
 * its own Back, and on a page on no library, where the list of libraries is all there is.
 */
import { state } from './mobile-state.js';
import { openScreen } from './mobile-screens.js';

/** What a press on each tab opens, by its name: a screen at its place. */
const OPENS = {
    albums: () => openScreen('albums', null),
    today: () => openScreen('today', null),
    recent: () => openScreen('recent', null),
    browse: () => openScreen('browse', null),
    collections: () => openScreen('collections', null),
    review: () => openScreen('review', null),
};

/** The tab lit over each screen that has none of its own: the Grid is the library's photos. */
const LIT_OVER = { grid: 'browse' };

/** The bar for the screen shown: that screen's tab lit, or no bar. */
export function drawTabs() {
    const bar = document.getElementById('tabs');
    const overAll = state.screen === 'photo' || (['today', 'review'].includes(state.screen) && state.place !== null);
    bar.classList.toggle('hidden', !state.library || overAll);
    const lit = LIT_OVER[state.screen] || state.screen;
    for (const tab of bar.querySelectorAll('[data-tab]')) {
        if (tab.dataset.tab === lit) tab.setAttribute('aria-current', 'page');
        else tab.removeAttribute('aria-current');
    }
}

/** A press on a tab opens its screen. */
export function wireTabs() {
    document.getElementById('tabs').addEventListener('click', (event) => {
        const tab = event.target.closest('[data-tab]');
        const opens = tab && OPENS[tab.dataset.tab];
        if (opens) opens();
    });
}
