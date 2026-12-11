/**
 * The remote door's sign-in page (tagpup/web/auth.py): a login, a password and "keep me signed in", sent to
 * POST /api/signin; signed in, the page goes back to where it was sent from (`next`, an address of this site only).
 * The welcome page (welcome.js) shares `send` and `goOn`.
 */
import { api } from '../common/api.js';

/** Where to go once signed in: `next` when it is a path of this site, else the site's root. */
export function nextAddress(search) {
    const next = new URLSearchParams(search).get('next') || '';
    return next.startsWith('/') && !next.startsWith('//') && !next.startsWith('/\\') ? next : '/';
}

/** POST `body` to `route` under no library; the server's sentence shown in `said` when it refuses. */
export async function send(route, body, said) {
    said.textContent = '';
    let reply;
    try {
        reply = await api.site.json(route, {
            method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
        });
    } catch (err) {
        reply = { success: false, error: 'TagPup did not answer. Try again in a moment.' };
    }
    if (!reply || !reply.success) said.textContent = (reply && reply.error) || 'That did not work.';
    return Boolean(reply && reply.success);
}

export function goOn() {
    location.assign(nextAddress(location.search));
}

const form = typeof document !== 'undefined' ? document.getElementById('signin-form') : null;
if (form && document.getElementById('signin-login')) {
    form.addEventListener('submit', async (event) => {
        event.preventDefault();
        const signedIn = await send('/api/signin', {
            login: document.getElementById('signin-login').value,
            password: document.getElementById('signin-password').value,
            keep: document.getElementById('signin-keep').checked,
        }, document.getElementById('signin-said'));
        if (signedIn) goOn();
    });
}
