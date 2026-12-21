/**
 * The phone's page of the admin's link (/add-phone#<token>; docs/plans/add-a-phone-passkey.md), opened at the public
 * address from the QR code or the link My account made at the private one: "Add a passkey" makes one for this address
 * (POST /api/add-phone/passkey/options, then /api/add-phone/passkey), which signs the phone in, a contributor here, and
 * goes to the photos. The token is in the fragment, so no server log or Referer holds it; the page drops it from the
 * address bar as it opens and sends it only in each POST's body. A device that offers no passkeys is told so, and the
 * link works still within its minutes, on another device.
 */
import { deviceName, makePasskey, passkeysWork, readyCeremony } from './passkey.js';
import { ask, send, wirePasskeyButton } from './signin.js';

const token = location.hash.replace(/^#/, '');
history.replaceState(null, '', location.pathname + location.search);
const said = document.getElementById('signin-said');
if (passkeysWork()) {
    wirePasskeyButton(document.getElementById('signin-passkey'),
        readyCeremony(() => ask('/api/add-phone/passkey/options', { token })), makePasskey,
        async (ceremony, credential) => {
            const added = await send('/api/add-phone/passkey', { token, ceremony, credential, name: deviceName() }, said);
            if (added) location.assign('/');
        }, said);
} else {
    document.getElementById('add-phone-none').hidden = false;
}
