/**
 * The phone's way to the person's own account (web/signin/account.html, where Sign out is too): Account, the last tab of
 * the bar (docs/plans/phone-account-tab.md; the owner, 2026-12-20: "Tab in the bottom bar"). Shown once /api/me has said
 * who is signed in (web/common/me.js, `tagpup:me`), at either remote door, whatever the person may do; at this PC's own
 * door there is no account and no /account, so no tab, nor while /api/me is unanswered or failing. It is a link to a page
 * of its own, never a screen of mobile-screens.js: no tab is lit for it, and its icon is the person's initial in a circle (the owner, 2026-12-20), and Back (the browser's, or the account page's
 * own, web/common/me.js openingAccountFrom) returns to the screen it was pressed on, in one step.
 */
import { ACCOUNT_ADDRESS, openingAccountFrom, whoIsSignedIn } from './common/me.js';

/** The tab shown while someone is signed in, its title naming them. */
export function wireAccountTab() {
    const tab = document.getElementById('tab-account');
    tab.href = ACCOUNT_ADDRESS;
    const initial = document.getElementById('tab-account-initial');
    const show = () => {
        const who = whoIsSignedIn();
        tab.classList.toggle('hidden', !who);
        tab.title = who ? `My account: signed in as ${who.name}` : '';
        initial.textContent = who ? ([...who.name.trim()][0] || '?').toUpperCase() : '';
    };
    document.addEventListener('tagpup:me', show);
    show();
    tab.addEventListener('click', () => openingAccountFrom());   // the account page's Back comes straight here
}
