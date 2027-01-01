/**
 * My account (/account; tagpup/web/account_routes.py): the signed-in person's own name and email, their password, and
 * the devices they are signed in on, each signed out alone or all at once, reached from the rail's Account and the
 * phone's account button. Everything here is the session's own account; anyone else's is in Admin, People.
 *
 * A new email asks for the password, shown only once the email typed differs from the one saved, and is no Google way
 * in until the admin sets it, which the saved line says; one with no password (Google alone, a passkey alone) has the
 * email to read, not to change: it is the admin's (owner, 2026-12-30). Each form says what happened under its own
 * button; a press while its form is sent does nothing.
 * Sign out ends this browser's session and goes to /signin, as the rail's does.
 *
 * Where you're signed in lists the session of this browser first, with no button of its own (Sign out below is its way),
 * then the others, each with Sign out (GET /api/account/sessions, POST /api/account/sessions/end; docs/plans/admin-redesign.md,
 * AR14): one is ended at a time, and the list drawn from the answer. A list that cannot be read says so in its place, and
 * everything else on the page goes on working. Signing out another device, one or all, longer after signing in than
 * the server's window (accounts.RECENT_SIGN_IN) asks to confirm it's you first, in place (web/common/confirm.js), and is then sent once more; a press
 * while the box is open does nothing.
 *
 * The admin signed in at the private address, with a public address set, is offered "Add a phone for the public
 * address" (docs/plans/add-a-phone-passkey.md): pressed, POST /api/account/phone-link makes a one-time link, shown with
 * its QR code (web/common/qr.js, drawn here), Copy and when it ends (the reply's `expires_at`); the phone that opens it
 * makes a passkey at the public address. Past that window, the box that confirms it's you comes first (web/common/confirm.js).
 *
 * A passkey added lately (`new_passkeys`: the server's window, accounts.NEW_PASSKEY_SHOWN) is shown in the Passkeys card,
 * each by its name, where it signs in and when it was added: whoever holds the password may have added it, and neither
 * Sign out everywhere else nor a new password ends it, so their answers name it again.
 */
import { api, failureSaid } from '../common/api.js';
import { confirmedIfAsked, posted } from '../common/confirm.js';
import { deviceOf, utc } from '../common/devices.js';
import { buildElement, isPlainClick, replaceContent } from '../common/dom.js';
import { doorName } from '../common/doors.js';
import { endSaid } from '../common/durations.js';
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

/** A passkey as the Passkeys card names it: its name, the public address's said, and when it was added. */
function passkeyNamed(passkey) {
    const where = passkey.door === 'public' ? ` (for the ${doorName('public')})` : '';
    return `${passkey.name}${where}, added ${utc(passkey.created)}`;
}

/** The passkeys added lately, shown in the Passkeys card; none, the notice hidden. */
function drawNewPasskeys(passkeys) {
    const shown = passkeys || [];
    byId('account-new-passkeys').hidden = !shown.length;
    byId('account-new-passkeys-title').textContent = shown.length === 1
        ? 'A passkey was added to your account recently:' : 'Passkeys were added to your account recently:';
    replaceContent(byId('account-new-passkeys-list'), ...shown.map(passkey => buildElement('li', { text: passkeyNamed(passkey) })));
}

/** What an answer that ends no passkey adds to its sentence: the ones added lately, which still sign in. */
function stillSignsIn(passkeys) {
    drawNewPasskeys(passkeys);
    if (!passkeys || !passkeys.length) return '';
    return passkeys.length === 1
        ? ` A passkey added recently still signs you in: ${passkeyNamed(passkeys[0])}.`
        : ` Passkeys added recently still sign you in: ${passkeys.map(passkeyNamed).join('; ')}.`;
}

/** What is saved, as the server last said. */
const saved = { name: '', email: '' };

/** The reply of `route`, or one saying the server did not answer. */
async function answerOf(route, options) {
    try {
        return await api.site.json(route, options);
    } catch (err) {
        return { success: false, error: 'TagPup did not answer. Try again in a moment.' };
    }
}

/** POST `body` to `route`; its reply, as answerOf gives it. */
export function post(route, body = {}) {
    return answerOf(route, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
}


let listsAsked = 0;
let ending = false;

function deviceRow(session) {
    const device = deviceOf(session.user_agent);
    const out = session.yours ? null : buildElement('button', {
        className: 'door-other', text: 'Sign out', attrs: { type: 'button', 'aria-label': `Sign out ${device}` } });
    if (out) out.addEventListener('click', () => endDevice(session, device));
    return buildElement('li', { className: 'account-device' }, [
        buildElement('div', {}, [
            buildElement('strong', { text: device }),
            session.yours ? buildElement('span', { className: 'account-this-device', text: 'This device' }) : null,
            buildElement('p', { className: 'account-hint', text: `Signed in ${utc(session.created_at)}, at the ${doorName(session.door)}` }),
            buildElement('p', { className: 'account-hint', text: `Last seen ${utc(session.last_seen_at)}` })]),
        out]);
}

function drawDevices(sessions) {
    listsAsked += 1;   // a list asked for before this one is of before it
    replaceContent(byId('account-devices'), ...sessions.map(deviceRow));
    byId('account-sign-out-elsewhere').hidden = sessions.every(session => session.yours);
}

async function readDevices() {
    listsAsked += 1;
    const asked = listsAsked;
    const reply = await answerOf('/api/account/sessions');
    if (asked !== listsAsked) return;
    if (reply.success) {
        drawDevices(reply.sessions);
        return;
    }
    replaceContent(byId('account-devices'), buildElement('li', {
        className: 'account-unread', text: `Your signed-in devices could not be read. ${reply.error || ''}` }));
    byId('account-sign-out-elsewhere').hidden = false;   // it needs no list
}

/** One of their other devices signed out; a press while one is sent does nothing. */
async function endDevice(session, device) {
    if (ending) return;
    ending = true;
    const said = byId('account-devices-said');
    const held = [...byId('account-devices').querySelectorAll('button'), byId('account-sign-out-elsewhere')];
    held.forEach(button => { button.disabled = true; });
    said.textContent = '';
    const reply = await confirmedIfAsked(() => posted('/api/account/sessions/end', { id: session.id, created_at: session.created_at }))
        .catch(err => ({ success: false, error: failureSaid(err, 'That did not work.') }));
    ending = false;
    held.forEach(button => { button.disabled = false; });
    if (!reply.success) {
        say(said, reply.error || 'That did not work.', 'error');
        return;
    }
    drawDevices(reply.sessions);
    say(said, reply.changed ? `${device} is signed out.` : 'Already signed out.');
    said.focus();   // the button pressed is gone with its row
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
    const reply = await answerOf('/api/account');
    if (!reply.success) {
        byId('account-said').textContent = reply.error || 'Your account could not be read.';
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
    if (!reply.has_password) {
        byId('account-email').readOnly = true;
        byId('account-email-hint').textContent = 'Only the admin can change your email: ask them to.';
    }
    askForPasswordIfEmailChanged();
    drawNewPasskeys(reply.new_passkeys);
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
        const newEmail = emailChanged() && email !== '';
        saved.name = name;
        saved.email = email.toLowerCase();
        byId('account-email').value = saved.email;
        byId('account-email-password').value = '';
        askForPasswordIfEmailChanged();
        if (reply.elsewhere_ended) readDevices();
        const google = reply.changed && newEmail ? ' Google signs you in by it once the admin sets it.' : '';
        say(said, (!reply.changed ? 'Nothing to change.'
            : reply.elsewhere_ended ? 'Saved, and your other devices are signed out.' : 'Saved.') + google);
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
        say(said, (reply.elsewhere_ended
            ? 'Your password is changed, and your other devices are signed out.' : 'Your password is changed.')
            + stillSignsIn(reply.new_passkeys));
        readDevices();
    });

    const elsewhere = byId('account-sign-out-elsewhere');
    wireOnce(null, elsewhere, async () => {
        const said = byId('account-devices-said');
        said.textContent = '';
        const reply = await confirmedIfAsked(() => posted('/api/account/sign-out-elsewhere'))
            .catch(err => ({ success: false, error: failureSaid(err, 'That did not work.') }));
        if (!reply.success) {
            say(said, reply.error || 'That did not work.', 'error');
            return;
        }
        readDevices();
        say(said, 'Signed out everywhere else.' + stillSignsIn(reply.new_passkeys));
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
        byId('account-phone-ends').textContent = `Good once, ${endSaid(reply.expires_at)}.`;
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
    readDevices();
}
