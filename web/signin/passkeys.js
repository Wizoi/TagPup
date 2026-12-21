/**
 * The signed-in person's passkeys (/passkeys, from the rail's foot beside Sign out): each listed with when it was added
 * and last used, and Remove (POST /api/passkeys/remove); "Add a passkey on this device" makes one (POST
 * /api/passkeys/options, then /api/passkeys/add), named as the person types or after the device.
 */
import { api } from '../common/api.js';
import { deviceName, makePasskey, passkeysWork, readyCeremony } from '../common/passkey.js';
import { ask, send, wirePasskeyButton } from './signin.js';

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
        if (await send('/api/passkeys/remove', { id: passkey.id }, said)) await show();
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

show();
if (passkeysWork()) {
    document.getElementById('passkeys-form').hidden = false;
    name.value = deviceName();
    wirePasskeyButton(document.getElementById('signin-passkey'), readyCeremony(() => ask('/api/passkeys/options', {})),
        makePasskey, async (ceremony, credential) => {
            if (await send('/api/passkeys/add', { ceremony, credential, name: name.value }, said)) await show();
        }, said);
}
