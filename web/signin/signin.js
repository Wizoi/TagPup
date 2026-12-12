/**
 * The remote door's sign-in page (tagpup/web/auth.py): a login, a password and "keep me signed in", sent to
 * POST /api/signin; signed in, the page goes back to where it was sent from (`next`, an address of this site only).
 * The welcome page (welcome.js) shares `send` and `goOn`.
 */
import { api } from '../common/api.js';

/**
 * Where to go once signed in: `next` when it is a path of this site, else the site's root. Judged as the browser will
 * read it, resolved against this site (a browser drops a tab or a newline, so `/<tab>/elsewhere` is another site),
 * and never a path that starts `//`, which `location.assign` reads as another site (`/..//elsewhere` resolves to one).
 */
export function nextAddress(search, origin = location.origin) {
    const next = new URLSearchParams(search).get('next') || '';
    if (!next.startsWith('/')) return '/';
    let url;
    try {
        url = new URL(next, origin);
    } catch (err) {
        return '/';
    }
    const path = url.pathname + url.search + url.hash;
    return url.origin === origin && !path.startsWith('//') ? path : '/';
}

/** POST `body` to `route` under no library; the server's sentence shown in `said` when it refuses. */
export async function send(route, body, said) {
    said.textContent = '';
    // The form's button holds still while the server answers, so a second press sends nothing twice.
    const form = said.closest('form');
    const button = form && form.querySelector('button[type="submit"]');
    if (button) button.disabled = true;
    // A password shown with Show is hidden again as it is sent: a refusal leaves it unreadable on the screen, and a
    // password manager offers to save a new one only from a password field.
    if (form) for (const reveal of form.querySelectorAll('[data-reveal]')) {
        showPassword(reveal, form.ownerDocument.getElementById(reveal.dataset.reveal), false);
    }
    let reply;
    try {
        reply = await api.site.json(route, {
            method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
        });
    } catch (err) {
        reply = { success: false, error: 'TagPup did not answer. Try again in a moment.' };
    }
    if (button) button.disabled = false;
    if (!reply || !reply.success) said.textContent = (reply && reply.error) || 'That did not work.';
    return Boolean(reply && reply.success);
}

export function goOn() {
    location.assign(nextAddress(location.search));
}

/**
 * A password's Show button (`data-reveal` names its field): shows what was typed and hides it again. A mistyped
 * password is the commonest failed sign-in on a phone, where each letter shows for a moment only.
 */
export function wireReveal(root) {
    for (const button of root.querySelectorAll('[data-reveal]')) {
        const field = root.getElementById(button.dataset.reveal);
        button.addEventListener('click', () => {
            showPassword(button, field, field.type === 'password');
            field.focus();
        });
    }
}

function showPassword(button, field, shown) {
    field.type = shown ? 'text' : 'password';
    button.textContent = shown ? 'Hide' : 'Show';
    button.setAttribute('aria-pressed', String(shown));
}

const form = typeof document !== 'undefined' ? document.getElementById('signin-form') : null;
if (form) wireReveal(document);
if (form && document.getElementById('signin-login')) {
    // A desktop starts in the login box; a phone does not, or its keyboard would cover the page before it is seen.
    if (matchMedia('(hover: hover) and (min-width: 52rem)').matches) document.getElementById('signin-login').focus();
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
