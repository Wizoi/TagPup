/**
 * The phone's page of the admin's link (/add-phone#<token>; docs/plans/add-a-phone-passkey.md), opened at the public
 * address from the QR code or the link My account made at the private one: "Add a passkey" makes one for this address
 * (POST /api/add-phone/passkey/options, then /api/add-phone/passkey), which signs the phone in, a contributor here, and
 * goes to the photos. The token is in the fragment, so no server log or Referer holds it, and read from it at each ask
 * as the welcome page reads its invite's (welcome.js), so a reload of the tab (a phone that put it away while the owner
 * looked elsewhere) still holds it; only each POST's body carries it. A device that offers no passkeys is told so, and
 * the link works still within its minutes, on another device. A phone that holds this address's passkey of the admin's
 * already makes no second (the server names it to be left out): ALREADY says so, as it says what a cancel means.
 */
import { deviceName, makePasskey, passkeysWork, readyCeremony } from '../common/passkey.js';
import { ask, send, wirePasskeyButton } from './signin.js';

/** What the page says when no passkey was made: cancelled, or this phone was added already. */
const ALREADY = 'No passkey was made. If this phone was added before, it signs in here with the passkey it has: '
    + 'open the photos. Otherwise try again.';

const token = () => location.hash.replace(/^#/, '');
const said = document.getElementById('signin-said');
if (passkeysWork()) {
    wirePasskeyButton(document.getElementById('signin-passkey'),
        readyCeremony(() => ask('/api/add-phone/passkey/options', { token: token() })), makePasskey,
        async (ceremony, credential) => {
            const added = await send('/api/add-phone/passkey', { token: token(), ceremony, credential, name: deviceName() },
                said);
            if (added) location.assign('/');
        }, said, ALREADY);
} else {
    document.getElementById('add-phone-none').hidden = false;
}
