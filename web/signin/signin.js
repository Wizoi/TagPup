/**
 * The remote door's sign-in page (tagpup/web/auth.py): a login, a password and "keep me signed in", sent to
 * POST /api/signin, or "Sign in with a passkey" (web/common/passkey.js: POST /api/signin/passkey/options, then the passkey's
 * answer to /api/signin/passkey), or "Continue with Google" when the server says a provider is set (GET
 * /api/signin/providers; the button goes to /api/signin/oidc/<provider>/start, and the server sends the browser back
 * here with `said`, a code whose sentence it gives: one who asked to join is told to wait); signed in, the page goes back to where it was sent from (`next`,
 * an address of this site only). The welcome and passkeys pages share `ask`, `send` and `goOn`.
 *
 * Opened as `/signin#setup` (the address a container's first start prints with its setup code), the page asks for the
 * code, the admin's login, name and password instead, sent to POST /api/accounts/first-admin; made, it is the sign-in
 * page with the login filled in. A 404 there is the admin made already (the route answers one once anyone has an
 * account, the printed line staying in the container's log): the sign-in page, saying so. The sign-in form is wired only then: while nobody has an account the door answers
 * nothing else (tagpup/web/auth.py, SETTING_UP), so its providers and passkey would only fail.
 */
import { api } from '../common/api.js';
import { NOT_USED, passkeysWork, readyCeremony, usePasskey } from '../common/passkey.js';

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

/** POST `body` to `route` under no library: the server's reply, or one with `success` false and a sentence. */
export async function ask(route, body) {
    let reply;
    let status = 0;
    try {
        const res = await api.site.fetch(route, {
            method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
        });
        status = res.status;
        reply = await res.json();
    } catch (err) {
        reply = { success: false, error: 'TagPup did not answer. Try again in a moment.' };
    }
    return reply && reply.success ? reply
        : { success: false, error: (reply && reply.error) || 'That did not work.', status };
}

/**
 * POST `body` to `route` under no library; the server's sentence shown in `said` when it refuses, or a 404 (the route
 * not there) handed to `notThere` instead when it is given.
 */
export async function send(route, body, said, notThere = null) {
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
    const reply = await ask(route, body);
    if (button) button.disabled = false;
    if (!reply.success && reply.status === 404 && notThere) notThere();
    else if (!reply.success) said.textContent = reply.error;
    return reply.success;
}

/**
 * A passkey's button: its ceremony asked for ahead (`ready`, web/common/passkey.js readyCeremony) as the page loads and again after
 * each attempt, so one is in hand before the tap: iOS Safari focuses no tapped button and its pointer down comes only
 * moments before the click, and a fetch still in flight at the click may spend the tap Safari allows a passkey. A
 * pointer down or focus asks again only when what is held is stale. Each ceremony is a row the server writes and counts
 * against the address (BEGUN_LIMIT), so a page asks at most once a load and once a tap. On the tap itself, which alone may start a passkey in Safari, that ceremony is handed to `use`,
 * which answers the passkey's JSON or null (said as `notUsed`, NOT_USED unless the page has words of its own, or a
 * function of the press that gives them: the passkeys page's after a confirm), and that
 * answer sent by `finish(ceremony, credential)`; the button is off while it runs, so a second tap starts nothing and
 * asks for nothing.
 */
export function wirePasskeyButton(button, ready, use, finish, said, notUsed = NOT_USED) {
    button.hidden = false;
    const ahead = () => {
        if (!button.disabled) ready.ahead();
    };
    ready.ahead();
    button.addEventListener('pointerdown', ahead);
    button.addEventListener('focus', ahead);
    button.addEventListener('click', async () => {
        if (button.disabled) return;
        button.disabled = true;
        said.textContent = '';
        try {
            const reply = await ready.take();
            if (!reply.success) {
                said.textContent = reply.error;
                return;
            }
            const credential = await use(reply.options);
            if (!credential) {
                said.textContent = typeof notUsed === 'function' ? notUsed() : notUsed;
                return;
            }
            await finish(reply.ceremony, credential);
        } finally {
            button.disabled = false;
            ready.ahead();
        }
    });
}

/**
 * The providers the server says are set, each a button that goes to its start with `next` and `keep`; and the
 * sentence of the `said` code the server sent the browser back with, shown in `said`. With `invite` (the welcome
 * page's), the start is a form posted with the invite's token in its body, never the address: the server begins an
 * invite's sign-in only from a form of this site. One press: a second does nothing while the browser leaves. Nothing
 * shown when the server does not answer: passwords and passkeys work still.
 */
export async function showProviders(search, place, said, keep, invite = '') {
    const asked = new URLSearchParams(search);
    const query = new URLSearchParams();
    if (asked.get('said')) {
        query.set('said', asked.get('said'));
        query.set('by', asked.get('by') || '');
    }
    let reply;
    try {
        reply = await api.site.json('/api/signin/providers' + (query.size ? `?${query}` : ''));
    } catch (err) {
        return;
    }
    if (!reply || !reply.success) return;
    if (reply.said) said.textContent = reply.said;
    for (const provider of reply.providers || []) {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'signin-provider';
        if (provider.name === 'google') {
            // Google's own "G", decorative, on a white chip so its colours read in the dark theme too.
            const mark = document.createElement('img');
            mark.className = 'signin-provider-mark';
            mark.src = new URL('../common/icons/google-g.svg', import.meta.url).href;   // a page file, not an /api/ path
            mark.alt = '';
            mark.setAttribute('aria-hidden', 'true');
            mark.width = 18;
            mark.height = 18;
            button.append(mark, provider.label);
        } else {
            button.textContent = provider.label;
        }
        button.addEventListener('click', () => {
            if (button.disabled) return;
            button.disabled = true;
            const start = api.site.url(`/api/signin/oidc/${encodeURIComponent(provider.name)}/start`);
            if (invite) {
                const form = document.createElement('form');
                form.method = 'post';
                form.action = start;
                form.hidden = true;
                const token = document.createElement('input');
                token.type = 'hidden';
                token.name = 'invite';
                token.value = invite;
                form.append(token);
                document.body.append(form);
                form.submit();
                return;
            }
            const go = new URLSearchParams({ next: nextAddress(search) });
            if (keep && keep.checked) go.set('keep', '1');
            location.assign(`${start}?${go}`);
        });
        place.append(button);
        place.hidden = false;
    }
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

/** The sign-in form wired: its password, its passkey and the providers the server says are set. */
function wireSignIn(form) {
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
    const button = document.getElementById('signin-passkey');
    if (button && passkeysWork()) {
        wirePasskeyButton(button, readyCeremony(() => ask('/api/signin/passkey/options', {})), usePasskey,
            async (ceremony, credential) => {
                const signedIn = await send('/api/signin/passkey', {
                    ceremony, credential, keep: document.getElementById('signin-keep').checked,
                }, document.getElementById('signin-said'));
                if (signedIn) goOn();
            }, document.getElementById('signin-said'));
    }
    showProviders(location.search, document.getElementById('signin-ways'), document.getElementById('signin-said'),
        document.getElementById('signin-keep'));
}

/**
 * The first admin made by the setup code (`#setup`): sent once, the button held while the server answers; made, the
 * hash is dropped and the sign-in form shown with the login filled in, then wired. Answered 404, the admin was made
 * already: the sign-in form, empty, saying so.
 */
function wireSetup(setup, signIn, form) {
    setup.hidden = false;
    signIn.hidden = true;
    const field = (id) => document.getElementById(id);
    const toSignIn = (sentence, login) => {
        history.replaceState(null, '', location.pathname + location.search);
        setup.hidden = true;
        signIn.hidden = false;
        if (login) field('signin-login').value = login;
        const said = field('signin-said');
        said.textContent = sentence;
        said.classList.add('signin-told');
        form.addEventListener('submit', () => said.classList.remove('signin-told'), { once: true });
        wireSignIn(form);
        field(login ? 'signin-password' : 'signin-login').focus();
    };
    field('setup-form').addEventListener('submit', async (event) => {
        event.preventDefault();
        const login = field('setup-login').value.trim();
        const made = await send('/api/accounts/first-admin', {
            code: field('setup-code').value.trim(), login, display_name: field('setup-name').value,
            password: field('setup-password').value,
        }, field('setup-said'), () => toSignIn('The admin account is made already. Sign in with it.'));
        if (made) toSignIn('The admin account is made. Sign in with it.', login);
    });
    if (matchMedia('(hover: hover) and (min-width: 52rem)').matches) field('setup-code').focus();
}

const form = typeof document !== 'undefined' ? document.getElementById('signin-form') : null;
if (form) wireReveal(document);
const setup = form ? document.getElementById('setup') : null;
if (setup && location.hash === '#setup') wireSetup(setup, document.getElementById('signin'), form);
else if (form && document.getElementById('signin-login')) wireSignIn(form);
