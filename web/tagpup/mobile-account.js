/**
 * The phone's way to the person's own account (web/signin/account.html, where Sign out is too): their picture, the
 * initial of their name in a circle, at the top right of the Albums screen (docs/plans/albums.md: the owner moved it off
 * the bar of tabs, 2026-12-13). Shown at the remote door only, once /api/me has said who is signed in (web/common/me.js,
 * `tagpup:me`); this PC's own door has no account. It is a link to a page of its own, never a screen; on an album open
 * it is not shown (mobile.css), the album's header having the top. While Albums are hidden (web/common/features.js) it is
 * at the top right of Today, the screen the page opens on.
 */
import { ACCOUNT_ADDRESS, openingAccountFrom, whoIsSignedIn } from './common/me.js';
import { albumsShown } from './common/features.js';

/** The picture shown while someone is signed in, its title naming them, its letter the first of their name. */
export function wireAccountButton() {
    const picture = document.getElementById('albums-account');
    if (!albumsShown()) document.querySelector('#today-screen .today-top').append(picture);
    picture.href = ACCOUNT_ADDRESS;
    const show = () => {
        const who = whoIsSignedIn();
        picture.classList.toggle('hidden', !who);
        picture.title = who ? `My account: signed in as ${who.name}` : '';
        picture.textContent = who ? ([...who.name.trim()][0] || '?').toUpperCase() : '';
    };
    document.addEventListener('tagpup:me', show);
    show();
    picture.addEventListener('click', () => openingAccountFrom());   // Back returns to this screen, in one step
}
