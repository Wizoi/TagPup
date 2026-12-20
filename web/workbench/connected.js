/**
 * Connected accounts, a section of Settings (web/workbench/settings.js; docs/plans/connections-per-admin.md, C2; owner
 * 2026-12-20, Q4: the services' clients stay in Settings). Each admin's own accounts are added, signed in again and
 * removed from the gear on a gathering's Select step (web/tagpup/gathering-accounts.js, Your accounts); here, one line
 * saying so, this PC's client of each service, and what a sign-in's callback with no page of its own said.
 *
 * At this PC's own door each service's client is read (GET /api/connected/clients, this PC's only): Google's is Sign in
 * with Google's, set in Users' Sign-in settings (one form a client), said here with a link there; Microsoft's is set here
 * (POST /api/connected/clients), one not set said so, open, with the addresses to register. A read that fails says so
 * where the clients are. Elsewhere the section says the clients are set from this PC.
 *
 * A callback with no ceremony to name a page (one expired, or the gather file unreadable) sends the browser here
 * (connected_accounts.SETTINGS_PAGE) with `connected=<code>&service=<service>`: their sentence is asked of GET
 * /api/connected (`said`) and said once, the words taken out of the address so a reload says nothing.
 *
 * One save at a time: a press while one is sent is told to wait, and a save still unanswered when Settings is shown again
 * is still waited for. A reply to a read asked before the last, or after the view was left, is dropped. What is typed
 * is kept in the state, so a refused save or a read again keeps it.
 */
import { api, failureSaid } from './common/api.js';
import { SERVICES, connectedRead, takeCallbackWords } from './common/connected-back.js';
import { buildElement, replaceContent } from './common/dom.js';
import { can } from './common/me.js';
import { state } from './state.js';

const NO_ANSWER = 'The server did not answer.';
const WHERE = 'Your connected accounts, the Google Photos and OneDrive accounts an event\'s photos are gathered from, are '
    + 'added, signed in again and removed with the gear, Your accounts, on a gathering\'s Select step. Each admin sees and '
    + 'uses only the accounts they connected. Here, each service\'s client on this PC.';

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
    return api.fetch(path, options).then(res => api.answered(res, NO_ANSWER));
}

/** Is the section a read was asked for still the one shown? */
const shownFor = parts => Boolean(parts) && parts === state.connected.parts && parts.section.isConnected;

/** `work()` alone: refused while another save is sent. */
function oneSave(work) {
    const c = state.connected;
    if (c.busy) {
        say('Wait for the last change to be answered.');
        return Promise.resolve(null);
    }
    c.busy = true;
    return Promise.resolve().then(work).catch(err => say(failureSaid(err, NO_ANSWER), true)).finally(() => { c.busy = false; });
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
    if (service.setIn.hash !== '#settings') return clientElsewhere(service, set);
    const c = state.connected;
    const id = keptField(c.drafts, service.id, 'client_id', set && set.client_id, { 'aria-label': `${service.at} client ID` });
    const secret = keptField(c.drafts, service.id, 'client_secret', '', { type: 'password', 'aria-label': `${service.at} client secret`,
        placeholder: set && set.secret_set ? 'Set: leave empty to keep it' : '' });
    const save = buildElement('button', { className: 'btn btn-primary', text: 'Save client',
        title: `Keep the ${service.at} client ID and secret on this PC`, attrs: { type: 'button' } });
    save.addEventListener('click', () => oneSave(() => ask('/api/connected/clients', { service: service.id, client_id: id.value,
        client_secret: secret.value }).then((answer) => {
        c.clients = answer;
        delete c.drafts[service.id];
        say(answer.changed ? `The ${service.at} client is set.` : 'Nothing to change.');
        render();
    })));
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

/** The clients drawn from the last read: at this PC each service's, elsewhere where they are set. */
function render() {
    const c = state.connected;
    if (!c.parts) return;
    let shown;
    if (!can('this-pc')) {
        shown = buildElement('p', { className: 'settings-info', text: 'Each service\'s client is set from this PC\'s own browser: '
            + 'Google\'s in Users, Sign-in settings; Microsoft\'s here in Settings.' });
    } else if (!c.clients) {
        shown = buildElement('p', { className: 'settings-info', text: 'Reading the services\' clients...' });
    } else if (c.clients.problem) {
        shown = buildElement('p', { className: 'connected-problem', attrs: { role: 'alert' }, text: c.clients.problem });
    }
    if (shown) replaceContent(c.parts.clients, shown);
    else replaceContent(c.parts.clients, ...SERVICES.map(service => clientBox(service, c.clients)));
}

/** This PC's clients read again: a failed read says so where the clients are. */
export function readClients() {
    const c = state.connected;
    const parts = c.parts;
    if (!parts || !can('this-pc')) return Promise.resolve();
    const read = ++c.clientReads;
    return ask('/api/connected/clients').then((known) => {
        if (!known.clients) throw new Error('Could not read the clients.');
        return known;
    }).catch(err => ({ problem: failureSaid(err, 'Could not read the clients.') }))
        .then((known) => {
            if (read !== c.clientReads || !shownFor(parts)) return;
            c.clients = known;
            render();
        });
}

/** What a callback with no page of its own said (`back`, its words), asked of the list's read and said once. */
function sayBack(parts, back) {
    return ask(connectedRead(back)).then((list) => {
        if (shownFor(parts)) say(list.said || '');
    }, (err) => {
        if (shownFor(parts)) say(failureSaid(err, 'What the sign-in did could not be read.'), true);
    });
}

/** The section, read as it is built. A save still unanswered from an earlier showing is still waited for. */
export function connectedSection() {
    const status = buildElement('p', { className: 'connected-status', attrs: { role: 'status' } });
    const clients = buildElement('div', { className: 'connected-clients' });
    const section = buildElement('section', { className: 'settings-connected' }, [
        buildElement('h3', { text: 'Connected accounts' }),
        buildElement('p', { className: 'settings-info connected-where', text: WHERE }),
        status,
        clients,
    ]);
    const parts = { section, status, clients };
    Object.assign(state.connected, { parts, clients: null });
    const back = takeCallbackWords('#settings');
    render();
    if (back) sayBack(parts, back);
    readClients();
    return section;
}
