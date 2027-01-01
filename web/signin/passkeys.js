/**
 * The signed-in person's passkeys (/passkeys, from the rail's foot beside Sign out): each listed with when it was added
 * and last used, and Remove (POST /api/passkeys/remove); "Add a passkey on this device" makes one (POST
 * /api/passkeys/options, then /api/passkeys/add), named as the person types or after the device.
 *
 * Adding or removing one asks the person to confirm it's them first unless they did within the server's window
 * (accounts.RECENT_SIGN_IN), however lately they signed in (409 `confirm`; accounts._passkeys_proven): the box over the page (web/common/confirm.js), then
 * the request sent again: for an add, the options asked again and the passkey prompt with no other step.
 * A prompt the browser refuses right after the box (Safari's tap spent on the two requests) says "Confirmed. Press Add
 * a passkey again.": the next press, within that window, asks nothing.
 */
import { api, failureSaid } from '../common/api.js';
import { confirmedIfAsked, posted } from '../common/confirm.js';
import { deviceName, makePasskey, NOT_USED, passkeysWork, readyCeremony } from '../common/passkey.js';
import { wirePasskeyButton } from './signin.js';

const CONFIRMED_PRESS_AGAIN = 'Confirmed. Press Add a passkey again.';
const DID_NOT_WORK = 'That did not work.';

const list = document.getElementById('passkeys-list');
const said = document.getElementById('signin-said');
const name = document.getElementById('passkeys-name');

const day = (instant) => (instant ? instant.slice(0, 10) : 'never');

function row(passkey) {
    const item = document.createElement('li');
    const text = document.createElement('span');
    const where = passkey.door === 'public' ? ' (for the public address)' : '';
    text.textContent = `${passkey.name}${where}: added ${day(passkey.created)}, last used ${day(passkey.last_used)}`;
    const remove = document.createElement('button');
    remove.type = 'button';
    remove.textContent = 'Remove';
    // Asked on the button itself: a first press asks, a second removes.
    remove.addEventListener('click', async () => {
        if (remove.disabled) return;
        if (!remove.dataset.asked) {
            remove.dataset.asked = '1';
            remove.textContent = 'Remove: it will no longer sign you in';
            return;
        }
        remove.disabled = true;
        said.textContent = '';
        try {
            await confirmedIfAsked(() => posted('/api/passkeys/remove', { id: passkey.id }));
            await show();
        } catch (err) {
            said.textContent = failureSaid(err, DID_NOT_WORK);
        }
        remove.disabled = false;
    });
    item.append(text, ' ', remove);
    return item;
}

async function show() {
    let reply;
    try {
        reply = await api.site.json('/api/passkeys');
    } catch (err) {
        reply = { success: false, error: 'TagPup did not answer. Try again in a moment.' };
    }
    if (!reply || !reply.success) {
        said.textContent = (reply && reply.error) || 'That did not work.';
        return;
    }
    list.replaceChildren(...reply.passkeys.map(row));
    if (!reply.passkeys.length) {
        const none = document.createElement('li');
        none.textContent = 'No passkeys yet.';
        list.append(none);
    }
}

// Was the passkey's prompt of this press reached through the box? Its options were then asked a second time.
let afterConfirm = false;

/** The add's options, asked ahead of the tap (readyCeremony): the reply, or the refusal, held as it settled. */
const optionsAsked = () => posted('/api/passkeys/options').catch(err => err);

/**
 * The options for this press: the ones held, or, refused with `confirm`, the box and then options asked again. As
 * wirePasskeyButton reads a reply: {success, ceremony, options} or {success: false, error}.
 */
function confirmedOptions(ready) {
    return {
        ahead: () => ready.ahead(),
        async take() {
            let held = ready.take();
            afterConfirm = false;
            try {
                return await confirmedIfAsked(async () => {
                    let reply = await (held || optionsAsked());
                    // A refusal held from the load may be stale (confirmed meanwhile in another tab): asked once more.
                    if (held && reply instanceof Error) reply = await optionsAsked();
                    afterConfirm = !held;
                    held = null;
                    if (reply instanceof Error) throw reply;
                    return reply;
                });
            } catch (err) {
                return { success: false, error: failureSaid(err, DID_NOT_WORK) };
            }
        },
    };
}

show();
if (passkeysWork()) {
    document.getElementById('passkeys-form').hidden = false;
    name.value = deviceName();
    wirePasskeyButton(document.getElementById('signin-passkey'), confirmedOptions(readyCeremony(optionsAsked)),
        makePasskey, async (ceremony, credential) => {
            try {
                await confirmedIfAsked(() => posted('/api/passkeys/add', { ceremony, credential, name: name.value }));
            } catch (err) {
                said.textContent = failureSaid(err, DID_NOT_WORK);
                return;
            }
            await show();
        }, said, () => (afterConfirm ? CONFIRMED_PRESS_AGAIN : NOT_USED));
}
