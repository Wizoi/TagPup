/**
 * The phone's way to the person's own account (web/signin/account.html, where Sign out is too): the last tab of the bar
 * at the foot, Account. Shown at the remote door only, once /api/me has said who is signed in (web/common/me.js,
 * `tagpup:me`); this PC's own door has no account. It is a link to a page of its own, never lit as a screen; the bar
 * it is on is hidden over a photo and a Today story, as the other tabs are.
 */
import { ACCOUNT_ADDRESS, openingAccountFrom, whoIsSignedIn } from './common/me.js';

/** The Account tab shown while someone is signed in, its title naming them. */
export function wireAccountButton() {
    const tab = document.getElementById('bar-account');
    tab.href = ACCOUNT_ADDRESS;
    const show = () => {
        const who = whoIsSignedIn();
        tab.classList.toggle('hidden', !who);
        tab.title = who ? `My account: signed in as ${who.name}` : '';
    };
    document.addEventListener('tagpup:me', show);
    show();
    tab.addEventListener('click', () => openingAccountFrom());   // Back returns to this screen, in one step
}
