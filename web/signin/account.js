/**
 * My account (/account; tagpup/web/account_routes.py): the signed-in person's own name and email, their password, and
 * their other devices signed out, reached from the rail's Account and the phone's account button. Everything here is
 * the session's own account; anyone else's is the admin's Users view.
 *
 * A new email asks for the password (it is how an identity add-on finds them), shown only once the email typed differs
 * from the one saved. Each form says what happened under its own button; a press while its form is sent does nothing.
 * Sign out ends this browser's session and goes to /signin, as the rail's does.
 *
 * The admin signed in at the private address, with a public address set, is offered "Add a phone for the public
 * address" (docs/plans/add-a-phone-passkey.md): pressed, POST /api/account/phone-link makes a one-time link, shown with
 * its QR code (web/common/qr.js, drawn here) and Copy; the phone that opens it makes a passkey at the public address.
 * More than 10 minutes after signing in, the box that confirms it's you comes first (web/common/confirm.js).
 */
import { api, failureSaid } from '../common/api.js';
import { confirmedIfAsked, posted } from '../common/confirm.js';
import { isPlainClick } from '../common/dom.js';
import { rememberedLibrary } from '../common/library.js';
import { accountOpenedFrom, signOut } from '../common/me.js';
import { qrSvg } from '../common/qr.js';
import { adminAddress, pageAddress } from '../common/rail.js';

const byId = (id) => document.getElementById(id);

/** `text` said under a form: a refusal in the danger colour, what was done in the calm one. */
function say(said, text, tone = 'ok') {
    said.dataset.tone = tone;
    said.textContent = text;
}

/** What is saved, as the server last said. */
const saved = { name: '', email: '' };

/** POST `body` to `route`; its reply, or one saying the server did not answer. */
export async function post(route, body = {}) {
    try {
        return await api.site.json(route, {
            method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
        });
    } catch (err) {
        return { success: false, error: 'TagPup did not answer. Try again in a moment.' };
    }
}

/** How many other devices, in words. */
export function elsewhereWords(count) {
    if (!count) return 'You are signed in only here.';
    return `You are also signed in on ${count} other ${count === 1 ? 'device or browser' : 'devices or browsers'}.`;
}

function showElsewhere(count) {
    byId('account-elsewhere').textContent = elsewhereWords(count);
    byId('account-sign-out-elsewhere').hidden = !count;
}

function emailChanged() {
    return byId('account-email').value.trim().toLowerCase() !== (saved.email || '');
}

function askForPasswordIfEmailChanged() {
    const changed = emailChanged();
    byId('account-email-check').hidden = !changed;
    byId('account-email-password').required = changed;
}

/** One form's press: `work()` run once at a time, its button held meanwhile. */
function wireOnce(form, button, work) {
    let busy = false;
    const run = async (event) => {
        if (event) event.preventDefault();
        if (busy) return;
        busy = true;
        button.disabled = true;
        try {
            await work();
        } finally {
            busy = false;
            button.disabled = false;
        }
    };
    if (form) form.addEventListener('submit', run);
    else button.addEventListener('click', () => run());
}

async function show() {
    let reply;
    try {
        reply = await api.site.json('/api/account');
    } catch (err) {
        reply = { success: false, error: 'TagPup did not answer. Try again in a moment.' };
    }
    if (!reply || !reply.success) {
        byId('account-said').textContent = (reply && reply.error) || 'Your account could not be read.';
        return;
    }
    saved.name = reply.display_name || '';
    saved.email = reply.email || '';
    byId('account-who').textContent = `You sign in as ${reply.login}.`;
    byId('account-capped').hidden = !reply.capped;
    byId('account-admin').hidden = !(reply.admin && !reply.capped);
    byId('account-admin').querySelector('a').href = pageAddress('workbench', adminAddress());
    byId('account-phone').hidden = !(reply.admin && !reply.capped && reply.public_address);
    byId('account-login').value = reply.login;
    byId('account-name').value = saved.name;
    byId('account-email').value = saved.email;
    askForPasswordIfEmailChanged();
    showElsewhere(reply.elsewhere);
}

/**
 * Back to the photos: straight to the page My account was opened from. The site's root would choose a library, then a
 * phone's page, a load each (the page flipping the owner saw); with history to go back through it is the browser's
 * Back, which shows that page as it was left. Opened from nowhere said (a bookmark), the library opened last.
 */
function wireBack() {
    const back = byId('account-back');
    const from = accountOpenedFrom();
    const library = rememberedLibrary();
    back.href = from || (library ? '/' + library + '/' : '/');   // the library's front page, not this page in it
    back.addEventListener('click', (event) => {
        if (!from || history.length < 2 || !isPlainClick(event)) return;
        event.preventDefault();
        history.back();
    });
}

function wire() {
    wireBack();
    byId('account-email').addEventListener('input', askForPasswordIfEmailChanged);

    const details = byId('account-details');
    wireOnce(details, details.querySelector('button[type=submit]'), async () => {
        const said = byId('account-details-said');
        said.textContent = '';
        const name = byId('account-name').value.trim();
        const email = byId('account-email').value.trim();
        const reply = await post('/api/account/details', {
            display_name: name, email, password: emailChanged() ? byId('account-email-password').value : '',
        });
        if (!reply.success) {
            say(said, reply.error || 'That did not work.', 'error');
            return;
        }
        saved.name = name;
        saved.email = email.toLowerCase();
        byId('account-email').value = saved.email;
        byId('account-email-password').value = '';
        askForPasswordIfEmailChanged();
        if (reply.elsewhere_ended) showElsewhere(0);
        say(said, !reply.changed ? 'Nothing to change.'
            : reply.elsewhere_ended ? 'Saved, and your other devices are signed out.' : 'Saved.');
    });

    const password = byId('account-password');
    wireOnce(password, password.querySelector('button[type=submit]'), async () => {
        const said = byId('account-password-said');
        said.textContent = '';
        if (byId('account-new').value !== byId('account-again').value) {
            say(said, 'The two new passwords are not the same.', 'error');
            return;
        }
        const reply = await post('/api/account/password', { current: byId('account-current').value, new: byId('account-new').value });
        if (!reply.success) {
            say(said, reply.error || 'That did not work.', 'error');
            return;
        }
        password.reset();
        say(said, reply.elsewhere_ended
            ? 'Your password is changed, and your other devices are signed out.' : 'Your password is changed.');
        showElsewhere(0);
    });

    const elsewhere = byId('account-sign-out-elsewhere');
    wireOnce(null, elsewhere, async () => {
        const said = byId('account-devices-said');
        said.textContent = '';
        const reply = await post('/api/account/sign-out-elsewhere');
        if (!reply.success) {
            say(said, reply.error || 'That did not work.', 'error');
            return;
        }
        showElsewhere(0);
        say(said, 'Signed out everywhere else.');
    });

    const phone = byId('account-phone-make');
    wireOnce(null, phone, async () => {
        const said = byId('account-phone-said');
        said.textContent = '';
        const reply = await confirmedIfAsked(() => posted('/api/account/phone-link'))
            .catch(err => ({ success: false, error: failureSaid(err, 'That did not work.') }));
        if (!reply.success) {
            byId('account-phone-made').hidden = true;
            say(said, reply.error || 'That did not work.', 'error');
            return;
        }
        byId('account-phone-link').value = reply.link;
        byId('account-phone-qr').replaceChildren(qrSvg(reply.link, 'QR code of the link for your phone'));
        byId('account-phone-made').hidden = false;
        phone.textContent = 'Make a new link';
    });
    const copy = byId('account-phone-copy');
    copy.addEventListener('click', async () => {
        const link = byId('account-phone-link');
        try {
            await navigator.clipboard.writeText(link.value);
            say(byId('account-phone-said'), 'The link is copied.');
        } catch (err) {
            link.select();   // the browser let no page write the clipboard: selected, for the person to copy
        }
    });

    const out = byId('account-sign-out');
    out.addEventListener('click', () => {
        if (out.disabled) return;
        out.disabled = true;
        signOut();
    });
}

if (typeof document !== 'undefined' && document.getElementById('account-details')) {
    wire();
    show();
}
