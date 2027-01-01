/**
 * Confirm it's you, in place (docs/plans/confirm-in-place.md): a way in -- a passkey added, a phone link made, an email
 * set, the Google client set or removed -- asked longer after the session was proven than accounts.RECENT_SIGN_IN is
 * refused 409 with
 * `confirm: true` and the `ways` the person may confirm by (tagpup/services/accounts.py `unconfirmed`). Instead of
 * signing out, the page shows "Confirm it's you" over itself: the password typed (POST /api/account/confirm), or a
 * passkey of theirs used (POST /api/account/confirm/passkey/options, then /api/account/confirm/passkey), and the action
 * is sent once more. The box is keyed on the reply's flag (api.js's refusal `extra`), never on its words.
 *
 * `confirmedIfAsked(send)` wraps one action at its caller (Add a passkey, Add a phone, the Users page's email and Google
 * client), never inside api.js: `send()` resolves the reply or rejects with api.answered's refusal (`posted` makes such
 * a request under no library). A wrong password is said in the box, which stays open; a 401 (the session ended: the
 * wrong password that locks the login, Sign out everywhere elsewhere) is api.js's, which takes the page to sign in. With no way to
 * confirm by (a person who signs in by Google alone), the box offers Sign out. Cancelled, the refusal is the caller's to
 * say. One box at a time: a second refusal while it is open waits on it and is sent again on its answer. After a
 * confirm the action is sent once: a refusal then, of any kind, is the caller's to say, and no second box opens.
 */
import { api, failureSaid } from './api.js';
import { askOwner, wireDialogKeys } from './dialog.js';
import { buildElement } from './dom.js';
import { signOut } from './me.js';
import { passkeysWork, readyCeremony, usePasskey } from './passkey.js';

const CONFIRM_TITLE = "Confirm it's you";
const NO_ANSWER = 'TagPup did not answer. Try again in a moment.';
const TYPE_YOUR_PASSWORD = 'Type your password first.';
const NOTHING_TO_CONFIRM_BY = "You have no password or passkey to confirm it's you with. Sign out and sign in "
    + 'again, then try this again.';
const PASSKEY_NOT_USED = 'The passkey was not used. Try again';

/**
 * POST `body` to `route` under no library: the reply's JSON when the server answered 2xx; else a rejection, the
 * server's refusal as api.answered makes it (its sentence, `extra` its body), or NO_ANSWER when nothing answered.
 */
export function posted(route, body = {}) {
    const options = { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
    return api.site.fetch(route, options).then(res => api.answered(res, 'That did not work.'), () => {
        const none = new Error(NO_ANSWER);
        none.said = true;
        throw none;
    });
}

/** Is `err` the refusal that asks the person to confirm it's them? */
const asksToConfirm = (err) => Boolean(err && err.extra && err.extra.confirm === true);

/**
 * The box for `refusal`: resolves true once this session is confirmed, false when it was cancelled. Sign out (no way to
 * confirm by) never resolves: the page is going.
 */
function askedToConfirm(refusal) {
    wireDialogKeys();
    const offered = Array.isArray(refusal.extra.ways) ? refusal.extra.ways : [];
    const ways = offered.filter(way => way === 'password' || (way === 'passkey' && passkeysWork()));
    if (!ways.length) {
        return askOwner({
            title: CONFIRM_TITLE, text: NOTHING_TO_CONFIRM_BY, className: 'confirm-box', key: 'confirm-box',
            choices: [['cancel', 'Cancel'], ['out', 'Sign out']], primary: 'out', cancel: 'cancel',
        }).then(choice => {
            if (choice !== 'out') return false;
            signOut();
            return new Promise(() => {});
        });
    }
    const byPassword = ways.includes('password');
    const password = byPassword ? buildElement('input', {
        className: 'page-question-field confirm-box-password',
        attrs: { type: 'password', autocomplete: 'current-password', 'aria-label': 'Your password', placeholder: 'Your password' },
    }) : null;
    const said = buildElement('p', { className: 'confirm-box-said', attrs: { role: 'alert' } });
    const field = buildElement('div', { className: 'confirm-box-field' }, [password, said]);
    // A passkey's options asked for as the box opens and after each attempt, so one is in hand at the tap: Safari lets
    // only a tap start a passkey, and a request answered between the two may spend it (passkey.js readyCeremony).
    const ready = ways.includes('passkey')
        ? readyCeremony(() => posted('/api/account/confirm/passkey/options').catch(err => err)) : null;
    if (ready) ready.ahead();
    const notUsed = PASSKEY_NOT_USED + (byPassword ? ', or type your password.' : '.');

    const failed = (err, words = failureSaid(err, NO_ANSWER)) => {
        said.textContent = words;
        return false;
    };
    const byPasskey = async () => {
        const reply = await ready.take();
        if (reply instanceof Error) return failed(reply);
        const credential = await usePasskey(reply.options);
        if (!credential) return failed(null, notUsed);
        await posted('/api/account/confirm/passkey', { ceremony: reply.ceremony, credential });
        return true;
    };
    const check = async (way) => {
        said.textContent = '';
        let passed = false;
        try {
            if (way === 'passkey') passed = await byPasskey();
            else if (!password.value) failed(null, TYPE_YOUR_PASSWORD);   // an Enter by mistake is no wrong try
            else passed = Boolean(await posted('/api/account/confirm', { password: password.value }));
        } catch (err) {
            if (password) password.value = '';
            failed(err);
        }
        if (!passed) {
            if (ready) ready.ahead();   // asks only when the one held was used or went stale
            if (password) password.focus();
        }
        return passed;
    };
    const choices = [['cancel', 'Cancel'], ...(ready ? [['passkey', 'Use a passkey']] : []),
        ...(byPassword ? [['password', 'Confirm']] : [])];
    return askOwner({
        title: CONFIRM_TITLE, text: refusal.message, className: 'confirm-box', key: 'confirm-box', field, check, choices,
        primary: byPassword ? 'password' : 'passkey', cancel: 'cancel',
    }).then(choice => choice !== 'cancel');
}

// The box open now, every confirmedIfAsked() that meets a refusal meanwhile waiting on its answer.
let asking = null;

/**
 * `send()`'s reply; refused with `confirm`, the box first, then `send()` once more and its reply. Cancelled, or any
 * other refusal, rejects as `send()` did.
 */
export async function confirmedIfAsked(send) {
    try {
        return await send();
    } catch (err) {
        if (!asksToConfirm(err)) throw err;
        if (!asking) asking = askedToConfirm(err).finally(() => { asking = null; });
        if (!(await asking)) throw err;
    }
    return send();
}
