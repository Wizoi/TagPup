/**
 * The welcome page: an invite's link (/welcome#<token>, the token in the fragment so no server log or Referer holds
 * it) sets the person's password through POST /api/welcome, which signs them in.
 */
import { send } from './signin.js';

const form = document.getElementById('signin-form');
form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const welcomed = await send('/api/welcome', {
        token: location.hash.replace(/^#/, ''),
        password: document.getElementById('signin-password').value,
    }, document.getElementById('signin-said'));
    if (welcomed) location.assign('/');
});
