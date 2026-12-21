/**
 * The welcome page: an invite's link (/welcome#<token>, the token in the fragment so no server log or Referer holds
 * it) sets the person's password through POST /api/welcome, which signs them in; or, where the browser has passkeys,
 * "Use a passkey" accepts it with one (POST /api/welcome/passkey/options, then /api/welcome/passkey), and the person
 * has no password; or, when the server offers it, Continue with Google with the invite's token, which binds that Google
 * account to the person (a form posted to /api/signin/oidc/<provider>/start, the token in its body).
 */
import { deviceName, makePasskey, passkeysWork, readyCeremony } from '../common/passkey.js';
import { ask, send, showProviders, wirePasskeyButton } from './signin.js';

const token = () => location.hash.replace(/^#/, '');
const said = document.getElementById('signin-said');
showProviders('', document.getElementById('welcome-google'), said, null, token());
if (passkeysWork()) {
    document.getElementById('welcome-passkey-choice').hidden = false;
    wirePasskeyButton(document.getElementById('signin-passkey'),
        readyCeremony(() => ask('/api/welcome/passkey/options', { token: token() })), makePasskey,
        async (ceremony, credential) => {
            const welcomed = await send('/api/welcome/passkey', { token: token(), ceremony, credential, name: deviceName() },
                said);
            if (welcomed) location.assign('/');
        }, said);
}

const form = document.getElementById('signin-form');
form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const welcomed = await send('/api/welcome', {
        token: location.hash.replace(/^#/, ''),
        password: document.getElementById('signin-password').value,
    }, said);
    if (welcomed) location.assign('/');
});
