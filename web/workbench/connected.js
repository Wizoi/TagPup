/**
 * Connected accounts, a section of Settings (web/workbench/settings.js; docs/plans/event-gathering.md, G4): the Google
 * Photos and OneDrive accounts TagPup may read photos from, to gather an event's photos, over the connected accounts'
 * routes (tagpup/web/connected_routes.py, G1), through api.js like every request of the page.
 *
 * Each service lists its connections (GET /api/connected): the account's name, whose it is, when it was connected,
 * its status (connected, or needs signing in again), when it was last used; with Sign in again and Remove. Add account,
 * under each service, adds another of that service (several are allowed), the admin's own or a family member's, whose
 * name is typed (`for_name`): whose it is sets the credit of what is gathered from it. Add account and Sign in again
 * ask the server for the service's address (POST /api/connected/start, /api/connected/sign-in-again) and send this tab
 * there, a whole page's navigation: the service sends it back through the callback to this page (or, with no
 * ceremony to name a page, to the workbench's Settings) with `connected=<code>&service=<service>`, whose sentence the
 * list's read is asked for (`said`), shown once, and the two words taken out of the address so a reload says nothing.
 * Remove asks first, then POST /api/connected/remove: the server's sentence when the service could not revoke it.
 *
 * A door no service can send the browser back to is said up front (the list's `can_return` false: its `no_address`),
 * and Add account and Sign in again are not offered there; any other refusal is the server's sentence. At this PC's
 * own door each service's client is read, apart from the list (GET /api/connected/clients, this PC's only), so a
 * failed read of it leaves the accounts shown: Google's is Sign in with Google's, set in Users' Sign-in settings (one
 * form a client), said here with a link there; Microsoft's is set here (POST /api/connected/clients), one not set said
 * so, open, with the addresses to register. Elsewhere the section says the clients are set from this PC.
 *
 * One request at a time: a press while one is sent is told to wait, so rapid clicks send one, and once a sign-in sends
 * the tab away nothing more is sent; a write still unanswered when Settings is shown again is still waited for. After
 * each write the list is read again; a reply to a read asked before the last, or after the view was left, is dropped.
 * What is typed (a client, whose account) is kept in the state, so a refused save or a read again keeps it.
 */
import { api, failureSaid } from './common/api.js';
import { askYes } from './common/dialog.js';
import { connectedRead, takeCallbackWords, withoutCallbackWords } from './common/connected-back.js';
import { buildElement, replaceContent } from './common/dom.js';
import { can } from './common/me.js';
import { state } from './state.js';

/** The services, by their name in the routes (connected_accounts.SERVICES, held alike by tests/test_connecting_accounts.py). */
export const SERVICES = Object.freeze([
    { id: 'google', title: 'Google Photos', at: 'Google', setIn: { hash: '#users', where: 'Users, Sign-in settings' } },
    { id: 'microsoft', title: 'OneDrive', at: 'Microsoft', scansFolder: true },
]);

const STATUS = { connected: 'Connected', needs_sign_in: 'Needs signing in again: press Sign in again' };

const HOW = 'Add account opens the service\'s sign-in in this tab: pick the account, allow TagPup to read its photos, '
    + 'and you come back here. Choose first whose account it is: yours, or a family member\'s, whose name then goes '
    + 'with the photos gathered from it. Sign in again does the same for an account already here, as that same account. '
    + 'Remove makes TagPup forget the account and end its access at the service where the service allows it. TagPup '
    + 'only reads photos there; it never changes anything at the service.';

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

/** Is the section a read was asked for still the one shown? */
const shownFor = (parts) => Boolean(parts) && parts === state.connected.parts && parts.section.isConnected;

/** `work()` alone: refused while another request is sent or the tab is going to a service; the list read after. */
function oneWrite(work) {
    const c = state.connected;
    if (c.busy || c.going) {
        say(c.going ? 'This tab is going to the sign-in.' : 'Wait for the last change to be answered.');
        return Promise.resolve(null);
    }
    c.busy = true;
    return Promise.resolve().then(work).catch(err => say(failureSaid(err, 'The server did not answer.'), true))
        .finally(() => {
            c.busy = false;
            if (!c.going) readConnected();
        });
}

/** This page's path, which the service's way back returns to (its `next`), the callback's words left out. */
function here() {
    return window.location.pathname + withoutCallbackWords(window.location.search) + '#settings';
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

/**
 * A text field drawn from `drafts[id][key] ?? set`: what was typed if anything was, else what the server holds now.
 * The draft is made on the first `input` event only, so a field never typed in follows a later read.
 */
function keptField(drafts, id, key, set, attrs) {
    const input = buildElement('input', { attrs: { type: 'text', autocomplete: 'off', ...attrs } });
    const draft = drafts[id];
    input.value = (draft && draft[key]) ?? set ?? '';
    input.addEventListener('input', () => { (drafts[id] || (drafts[id] = {}))[key] = input.value; });
    return input;
}

const day = (instant) => (instant ? String(instant).slice(0, 10) : '');

/** Whose account a connection is, as the row says it. */
function whoseOf(account) {
    if (account.for_name) return `${account.for_name}'s account`;
    return account.for_person_id === account.owner_person_id ? 'The admin\'s own' : 'A family member\'s account';
}

/**
 * The one folder a OneDrive connection scans for every gathering (DECISIONS 2026-12-19, "A ONEDRIVE SOURCE IS AN
 * ACCOUNT AND A FOLDER"): `folder` null until chosen on a gathering's step 2, "" its Camera Roll, else the folder by
 * the name the chooser showed. Another folder is the account connected again.
 */
function folderLine(account) {
    const said = account.folder === null || account.folder === undefined
        ? 'Folder not chosen yet: choose it on a gathering\'s Select step'
        : `Scans ${account.folder ? account.folder_name : 'Camera Roll'}`;
    return buildElement('div', { className: 'connected-folder settings-info', text: said,
        title: 'Chosen once for this connection; for another folder, add the account again' });
}

function accountRow(account, service, canReturn) {
    const named = account.account_name || 'An account with no name given';
    return buildElement('li', { className: 'connected-account', data: { account: account.id } }, [
        buildElement('div', { className: 'connected-who' }, [buildElement('strong', { text: named }),
            buildElement('span', { className: 'connected-whose settings-info', text: ` ${whoseOf(account)}` })]),
        buildElement('div', { className: 'connected-when settings-info', text: [
            `Connected ${day(account.created_at)}`,
            account.last_used_at ? `last used ${day(account.last_used_at)}` : 'not used yet',
        ].join(', ') }),
        service.scansFolder ? folderLine(account) : null,
        buildElement('div', { className: `connected-state connected-${account.status}`,
            text: STATUS[account.status] || account.status }),
        buildElement('div', { className: 'settings-buttons' }, [
            button('Sign in again', `Opens ${service.at}'s sign-in in this tab for ${named}: sign in as that same account, `
                + 'and you come back here', () => signIn('/api/connected/sign-in-again', { id: account.id }, service.at),
                'btn-secondary', !canReturn),
            button('Remove', `TagPup forgets ${named} and ends its access at ${service.at} where it can`,
                () => remove(account, service)),
        ]),
    ]);
}

/** Add account: whose it is (mine, or a family member's typed name), then the service's sign-in. */
function addBox(service, canReturn) {
    const c = state.connected;
    const adding = c.adding[service.id] || (c.adding[service.id] = { whose: 'mine', name: '' });
    const choice = (value, text) => {
        const radio = buildElement('input', { attrs: { type: 'radio', name: `connected-whose-${service.id}`, value,
            checked: adding.whose === value } });
        radio.addEventListener('change', () => {
            adding.whose = value;
            render();
        });
        return buildElement('label', { className: 'settings-check' }, [radio, text]);
    };
    const family = adding.whose === 'family';
    const name = family ? keptField(c.adding, service.id, 'name', '', { 'aria-label': 'The family member\'s name',
        placeholder: 'Their name', class: 'connected-whose-name' }) : null;
    const go = () => signIn('/api/connected/start', family ? { service: service.id, for_name: adding.name }
        : { service: service.id }, service.at);
    return buildElement('div', { className: 'connected-add' }, [
        choice('mine', 'Mine'), choice('family', 'A family member\'s'), name,
        button('Add account', `Opens ${service.at}'s sign-in in this tab to add another ${service.title} account; you `
            + 'come back here', go, 'btn-primary', !canReturn),
    ]);
}

/** A client set in another view (Google's, Sign in with Google's): whether it is set, and a link there. */
function clientElsewhere(service, set) {
    return buildElement('p', { className: 'connected-client settings-info', data: { client: service.id } }, [
        set ? `The ${service.at} client is set on this PC, in ` : `No ${service.at} client is set on this PC: set it in `,
        buildElement('a', { className: 'settings-elsewhere-link', text: service.setIn.where, attrs: { href: service.setIn.hash } }),
        ' (Sign in with Google uses it too).',
    ]);
}

/** The service's client on this PC: set, or to be set, with the addresses to register; what is typed is kept. */
function clientBox(service, known) {
    const set = known.clients[service.id];
    if (service.setIn) return clientElsewhere(service, set);
    const c = state.connected;
    const id = keptField(c.drafts, service.id, 'client_id', set && set.client_id, { 'aria-label': `${service.at} client ID` });
    const secret = keptField(c.drafts, service.id, 'client_secret', '', { type: 'password', 'aria-label': `${service.at} client secret`,
        placeholder: set && set.secret_set ? 'Set: leave empty to keep it' : '' });
    const save = button('Save client', `Keep the ${service.at} client ID and secret on this PC`, () =>
        oneWrite(() => ask('/api/connected/clients', { service: service.id, client_id: id.value,
            client_secret: secret.value }).then(answer => {
            c.clients = answer;
            delete c.drafts[service.id];
            say(answer.changed ? `The ${service.at} client is set.` : 'Nothing to change.');
        })), 'btn-primary');
    const addresses = (known.redirect_uris && known.redirect_uris[service.id]) || [];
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

function clientPart(service) {
    const known = state.connected.clients;
    if (!known) return null;
    if (known.problem) return buildElement('p', { className: 'connected-problem', text: known.problem });
    return clientBox(service, known);
}

function serviceBox(service, list) {
    const canReturn = list.can_return === true;
    const accounts = list.accounts.filter(account => account.service === service.id);
    return buildElement('div', { className: 'connected-service', data: { service: service.id } }, [
        buildElement('h4', { text: service.title }),
        accounts.length ? buildElement('ul', { className: 'connected-list' }, accounts.map(a => accountRow(a, service, canReturn)))
            : buildElement('p', { className: 'settings-info', text: `No ${service.title} account yet.` }),
        addBox(service, canReturn),
        clientPart(service),
    ]);
}

/** The section drawn from the last list and clients read. */
function render() {
    const c = state.connected;
    if (!c.parts || !c.list) return;
    const list = c.list;
    replaceContent(c.parts.services,
        list.can_return === true ? null : buildElement('p', { className: 'connected-problem connected-no-address', text: list.no_address }),
        ...SERVICES.map(service => serviceBox(service, list)),
        can('this-pc') ? null : buildElement('p', { className: 'settings-info',
            text: 'Each service\'s client is set from this PC\'s own browser: Google\'s in Users, Sign-in settings; '
                + 'Microsoft\'s here in Settings.' }));
}

/** The clients on this PC, read apart from the list: a failed read says so where the clients are, and nothing else. */
function readClients(parts) {
    const c = state.connected;
    if (!can('this-pc')) return Promise.resolve();
    const read = ++c.clientReads;
    return ask('/api/connected/clients').then(known => known, err => ({ problem: err.message || 'Could not read the clients.' }))
        .then(known => {
            if (read !== c.clientReads || !shownFor(parts)) return;
            c.clients = known;
            render();
        });
}

/** The list read again (with the callback's sentence on the first read after coming back), then the clients. */
export function readConnected() {
    const c = state.connected;
    const parts = c.parts;
    if (!parts) return Promise.resolve();
    const read = ++c.reads;
    const back = c.back;
    c.back = null;
    return ask(connectedRead(back)).then(list => {
        if (read !== c.reads || !shownFor(parts)) return null;
        if (!Array.isArray(list.accounts)) throw new Error('Could not read the connected accounts.');
        if (back) say(list.said || '');
        c.list = list;
        render();
        return readClients(parts);
    }).catch(err => {
        if (read !== c.reads || !shownFor(parts)) return;
        c.list = null;
        c.clientReads++;
        replaceContent(parts.services, buildElement('p', { className: 'connected-problem', attrs: { role: 'alert' },
            text: err.message || 'Could not read the connected accounts.' }));
    });
}

/** The section, read as it is built. A write still unanswered from an earlier showing is still waited for. */
export function connectedSection() {
    const status = buildElement('p', { className: 'connected-status', attrs: { role: 'status' } });
    const services = buildElement('div', { className: 'connected-services' }, [buildElement('p', { text: 'Reading the connected accounts...' })]);
    const section = buildElement('section', { className: 'settings-connected' }, [
        buildElement('h3', { text: 'Connected accounts' }),
        buildElement('p', { className: 'settings-info', text: HOW }),
        status,
        services,
    ]);
    Object.assign(state.connected, { parts: { section, status, services }, going: false, back: takeCallbackWords('#settings'), list: null, clients: null });
    readConnected();
    return section;
}
