/**
 * The phone's way to the person's own account (web/signin/account.html, where Sign out is too): a round button at the
 * right of the top bar, its icon alone, so no name spills on a narrow screen. Shown at the remote door only, once
 * /api/me has said who is signed in (web/common/me.js, `tagpup:me`); this PC's own door has no account. The bar it is
 * on is hidden over a photo and a Today story, as the rest of the bar is.
 */
import { ACCOUNT_ADDRESS, openingAccountFrom, whoIsSignedIn } from './common/me.js';
import { icon } from './common/icons.js';

/** The account button shown while someone is signed in, its title naming them. */
export function wireAccountButton() {
    const button = document.getElementById('bar-account');
    button.href = ACCOUNT_ADDRESS;
    button.replaceChildren(icon('account'));
    const show = () => {
        const who = whoIsSignedIn();
        button.classList.toggle('hidden', !who);
        button.title = who ? `My account: signed in as ${who.name}` : '';
    };
    document.addEventListener('tagpup:me', show);
    show();
    button.addEventListener('click', () => openingAccountFrom());   // Back returns to this screen, in one step
}
