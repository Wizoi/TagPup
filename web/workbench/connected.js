/**
 * Connected accounts, a section of Settings (web/workbench/settings.js; docs/plans/event-gathering.md, G4): the Google
 * Photos and OneDrive accounts TagPup may read photos from, to gather an event's photos, over the connected accounts'
 * routes (tagpup/web/connected_routes.py, G1), through api.js like every request of the page.
 *
 * Each service lists its connections (GET /api/connected): the account's name, whose it is when it is another's, when
 * it was connected, its status (connected, or needs signing in again), when it was last used; with Sign in again and
 * Remove. Add account, under each service, adds another of that service: several are allowed. Add account and Sign in
 * again ask the server for the service's address (POST /api/connected/start, /api/connected/sign-in-again) and send
 * this tab there, a whole page's navigation: the service sends the browser back through the callback to this page,
 * with `connected=<code>&service=<service>` in its address, whose sentence the list's read is asked for (`said`), shown
 * once, and the two words taken out of the address so a reload does not say it again. Remove asks first, then POST
 * /api/connected/remove: the server's sentence when the service could not revoke the access there.
 *
 * Where the routes are not (the public door, where they are not registered: tagpup.web.app), the read is 404 and the
 * section is taken off the page: nothing is shown. A door no service can send the browser back to is told by the
 * server's own sentence when Add account or Sign in again is pressed (connected_routes.NO_ADDRESS), as is any other
 * refusal (no client set, no admin yet); the list says it up front (`can_return` false: its `no_address`), and Add
 * account and Sign in again are not offered there. At this PC's own door each service's client is read (GET
 * /api/connected/clients, this PC's only): Google's is Sign in with Google's, set in Users' Sign-in settings (one form
 * a client), so it is said here with a link there; Microsoft's is set here (POST /api/connected/clients), one not set
 * said so, open, with the addresses to register at the service. Elsewhere the section says the clients are set from
 * this PC.
 *
 * One request at a time: a press while one is sent is told to wait, so rapid clicks send one, and once a sign-in sends
 * the tab away nothing more is sent. After each write the list is read again, so what is shown is what the gather file
 * holds; a reply to a read asked before the last, or after the view was left, is dropped. Another tab's change shows
 * at the next read: a connection removed there while this tab signs it in again comes back as the server's "removed
 * meanwhile" sentence; two tabs adding one account make one connection, signed in again (the server's `_keep`).
 */
import { api } from './common/api.js';
import { askYes } from './common/dialog.js';
import { buildElement, replaceContent } from './common/dom.js';
import { can } from './common/me.js';
import { state } from './state.js';

/** The services, by their name in the routes (connected_accounts.SERVICES): the section's title and the company's. */
const SERVICES = Object.freeze([
    { id: 'google', title: 'Google Photos', at: 'Google', setIn: { hash: '#users', where: 'Users, Sign-in settings' } },
    { id: 'microsoft', title: 'OneDrive', at: 'Microsoft' },
]);

const STATUS = { connected: 'Connected', needs_sign_in: 'Needs signing in again: press Sign in again' };

const HOW = 'Add account opens the service\'s sign-in in this tab: pick the account, allow TagPup to read its photos, '
    + 'and you come back here. Sign in again does the same for an account already here, as that same account. Remove '
    + 'makes TagPup forget the account and end its access at the service where the service allows it. TagPup only reads '
    + 'photos there; it never changes anything at the service.';

/** The words the callback puts in the page's address, taken out once shown. */
const BACK = ['connected', 'service'];

function say(text, alert = false) {
    const parts = state.connected.parts;
    if (!parts) return;
    parts.status.textContent = text || '';
    parts.status.setAttribute('role', alert ? 'alert' : 'status');
}

/** A request's JSON, or a rejection whose message is the server's sentence. */
function ask(path, body) {
    const options = body === undefined ? undefined
        : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
    return api.fetch(path, options).then(res => api.answered(res, 'The server did not answer.'));
}

/** Is the section of this read still the one shown? */
function shown(read) {
    const c = state.connected;
    return read === c.reads && c.parts && c.parts.section.isConnected;
}

/** `work()` alone: refused while another request is sent or the tab is going to a service; the list read after. */
function oneWrite(work) {
    const c = state.connected;
    if (c.busy || c.going) {
        say(c.going ? 'This tab is going to the sign-in.' : 'Wait for the last change to be answered.');
        return Promise.resolve(null);
    }
    c.busy = true;
    return Promise.resolve().then(work).catch(err => say(err.message || 'The server did not answer.', true))
        .finally(() => {
            c.busy = false;
            if (!c.going) readConnected();
        });
}

/** This page's path, which the service's way back returns to (its `next`), the callback's words left out. */
function here() {
    const query = new URLSearchParams(window.location.search);
    BACK.forEach(word => query.delete(word));
    const left = query.toString();
    return window.location.pathname + (left ? `?${left}` : '') + '#settings';
}

/** Ask for the service's address, and send this tab there. */
function signIn(path, body, at) {
    return oneWrite(() => ask(path, { ...body, next: here() }).then(answer => {
        state.connected.going = true;
        say(`Opening ${at}'s sign-in...`);
        window.location.assign(answer.url);
    }));
}

function remove(account, service) {
    const named = account.account_name || `this ${service.title} account`;
    return askYes(`Remove ${named}? TagPup stops reading its photos, forgets its sign-in, and asks ${service.at} to end `
        + 'its access where it can.', { title: 'Remove connected account', yes: 'Remove' })
        .then(yes => {
            if (!yes) return null;
            return oneWrite(() => ask('/api/connected/remove', { id: account.id }).then(answer => {
                say(answer.said || (answer.changed ? `${named} is removed.` : `${named} was removed already.`));
            }));
        });
}

function button(text, title, act, className = 'btn-secondary', disabled = false) {
    const made = buildElement('button', { className: `btn ${className}`, text, title, attrs: { type: 'button', disabled } });
    made.addEventListener('click', () => act());
    return made;
}

const day = (instant) => (instant ? String(instant).slice(0, 10) : '');

function accountRow(account, service, all) {
    const named = account.account_name || 'An account with no name given';
    const whose = account.for_name ? ` (${account.for_name}'s)` : '';
    return buildElement('li', { className: 'connected-account', data: { account: account.id } }, [
        buildElement('div', { className: 'connected-who' }, [buildElement('strong', { text: named }), whose]),
        buildElement('div', { className: 'connected-when settings-info', text: [
            `Connected ${day(account.created_at)}`,
            account.last_used_at ? `last used ${day(account.last_used_at)}` : 'not used yet',
        ].join(', ') }),
        buildElement('div', { className: `connected-state connected-${account.status}`,
            text: STATUS[account.status] || account.status }),
        buildElement('div', { className: 'settings-buttons' }, [
            button('Sign in again', `Opens ${service.at}'s sign-in in this tab for ${named}: sign in as that same account, `
                + 'and you come back here', () => signIn('/api/connected/sign-in-again', { id: account.id }, service.at),
                'btn-secondary', !all.canReturn),
            button('Remove', `TagPup forgets ${named} and ends its access at ${service.at} where it can`,
                () => remove(account, service)),
        ]),
    ]);
}

/** A client set in another view (Google's, Sign in with Google's): whether it is set, and a link there. */
function clientElsewhere(service, all) {
    const set = all.clients[service.id];
    return buildElement('p', { className: 'connected-client settings-info', data: { client: service.id } }, [
        set ? `The ${service.at} client is set on this PC, in ` : `No ${service.at} client is set on this PC: set it in `,
        buildElement('a', { className: 'settings-elsewhere-link', text: service.setIn.where, attrs: { href: service.setIn.hash } }),
        ' (Sign in with Google uses it too).',
    ]);
}

/** The service's client on this PC: set, or to be set, with the addresses to register at the service. */
function clientBox(service, all) {
    if (service.setIn) return clientElsewhere(service, all);
    const set = all.clients[service.id];
    const id = buildElement('input', { attrs: { type: 'text', autocomplete: 'off', 'aria-label': `${service.at} client ID` } });
    id.value = set ? set.client_id : '';
    const secret = buildElement('input', { attrs: { type: 'password', autocomplete: 'off',
        'aria-label': `${service.at} client secret`, placeholder: set && set.secret_set ? 'Set: leave empty to keep it' : '' } });
    const save = button('Save client', `Keep the ${service.at} client ID and secret on this PC`, () =>
        oneWrite(() => ask('/api/connected/clients', { service: service.id, client_id: id.value, client_secret: secret.value })
            .then(answer => say(answer.changed ? `The ${service.at} client is set.` : 'Nothing to change.'))), 'btn-primary');
    const addresses = (all.redirect_uris && all.redirect_uris[service.id]) || [];
    return buildElement('details', { className: 'connected-client', data: { client: service.id }, attrs: { open: !set } }, [
        buildElement('summary', { text: set ? `The ${service.at} client is set on this PC`
            : `No ${service.at} client is set on this PC: add its client ID and secret here first` }),
        buildElement('p', { className: 'settings-info', text: `Register these return addresses with the ${service.at} `
            + `client: ${addresses.join(', ')}.` }),
        buildElement('label', { className: 'connected-field' }, ['Client ID', id]),
        buildElement('label', { className: 'connected-field' }, ['Client secret', secret]),
        buildElement('div', { className: 'settings-buttons' }, [save]),
    ]);
}

function serviceBox(service, all) {
    const accounts = all.accounts.filter(account => account.service === service.id);
    return buildElement('div', { className: 'connected-service', data: { service: service.id } }, [
        buildElement('h4', { text: service.title }),
        accounts.length ? buildElement('ul', { className: 'connected-list' }, accounts.map(a => accountRow(a, service, all)))
            : buildElement('p', { className: 'settings-info', text: `No ${service.title} account yet.` }),
        buildElement('div', { className: 'settings-buttons' }, [
            button('Add account', `Opens ${service.at}'s sign-in in this tab to add another ${service.title} account; `
                + 'you come back here', () => signIn('/api/connected/start', { service: service.id }, service.at), 'btn-primary',
                !all.canReturn),
        ]),
        all.clients ? clientBox(service, all) : null,
    ]);
}

/** The list read again (with the callback's sentence on the first read after coming back), and the clients at this
 * PC; a 404 is a door without the routes, whose section goes. */
export function readConnected() {
    const c = state.connected;
    if (!c.parts) return Promise.resolve();
    const read = ++c.reads;
    const back = c.back;
    c.back = null;
    const query = back ? `?said=${encodeURIComponent(back.code)}&service=${encodeURIComponent(back.service)}` : '';
    // The clients are asked once the list was answered: where the routes are not, neither is.
    return api.fetch(`/api/connected${query}`).then(res => (res.status === 404 ? [null, null]
        : api.answered(res, 'Could not read the connected accounts.').then(list => Promise.all([list,
            can('this-pc') ? ask('/api/connected/clients') : null])))).then(([list, set]) => {
        if (!shown(read)) return;
        if (list === null) {
            c.parts.section.remove();
            c.parts = null;
            return;
        }
        if (!Array.isArray(list.accounts)) throw new Error('Could not read the connected accounts.');
        if (back) say(list.said || '');
        const all = { accounts: list.accounts, clients: set && set.clients, redirect_uris: set && set.redirect_uris,
            canReturn: list.can_return === true };
        replaceContent(c.parts.services,
            all.canReturn ? null : buildElement('p', { className: 'connected-problem connected-no-address', text: list.no_address }),
            ...SERVICES.map(service => serviceBox(service, all)),
            all.clients ? null : buildElement('p', { className: 'settings-info',
                text: 'Each service\'s client is set from this PC\'s own browser: Google\'s in Users, Sign-in settings; '
                    + 'Microsoft\'s here in Settings.' }));
    }).catch(err => {
        if (!shown(read)) return;
        replaceContent(c.parts.services, buildElement('p', { className: 'connected-problem', attrs: { role: 'alert' },
            text: err.message || 'Could not read the connected accounts.' }));
    });
}

/** The words the callback left in the page's address, once: taken out of it at once, so a reload says nothing. */
function cameBack() {
    const query = new URLSearchParams(window.location.search);
    const code = query.get('connected');
    if (code === null) return null;
    window.history.replaceState(window.history.state, '', here());
    return { code, service: query.get('service') || '' };
}

/** The section, read as it is built. */
export function connectedSection() {
    const status = buildElement('p', { className: 'connected-status', attrs: { role: 'status' } });
    const services = buildElement('div', { className: 'connected-services' }, [buildElement('p', { text: 'Reading the connected accounts...' })]);
    const section = buildElement('section', { className: 'settings-connected' }, [
        buildElement('h3', { text: 'Connected accounts' }),
        buildElement('p', { className: 'settings-info', text: HOW }),
        status,
        services,
    ]);
    Object.assign(state.connected, { parts: { section, status, services }, busy: false, going: false, back: cameBack() });
    readConnected();
    return section;
}
