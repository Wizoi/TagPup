/**
 * Sign-in and addresses, a tab of Admin's People & access (`#admin/people/signin`; admin-people.js; docs/plans/
 * admin-redesign.md, AR9): how anyone gets in, for the whole home.
 *
 * Ways to sign in: passwords, passkeys (how many people hold one), and Continue with Google, its client's id and secret
 * set here (the secret write-only: the server says only whether one is set), with the redirect addresses. Saved or
 * removed at the remote door longer after the admin signed in than accounts.RECENT_SIGN_IN, it asks them to confirm it's them first
 * (web/common/confirm.js). Then the apps photos are gathered from (connected.js), the
 * doors as the installer set them, read only, and the sign-in events: narrowed by person, kind, door and time, the older
 * ones asked for a page at a time, and how long each is kept said as the events' reply gives it (`kept_days`). A door chosen lists only the events that hold it, and says since when they do.
 *
 * Each part is read on its own and fails in its own place, with Try again; a reply to a read before its last is dropped.
 * A filter draws the events alone, so a secret half typed stays.
 */
import { api } from './common/api.js';
import { confirmedIfAsked } from './common/confirm.js';
import { askYes } from './common/dialog.js';
import { buildElement } from './common/dom.js';
import { utc } from './common/devices.js';
import { doorName, signedInWords } from './common/doors.js';
import { SECONDS_A_DAY, lengthSaid } from './common/durations.js';
import { adminAddress } from './common/rail.js';
import { filterSelect } from './activity-parts.js';
import { connectedSection, readClients } from './connected.js';
import { state } from './state.js';
import { ask, button, eventWords, field, readPart, sendFor, table } from './users.js';

const muted = (...said) => buildElement('p', { className: 'users-muted' }, said);

function section(title, id, ...children) {
    return buildElement('section', { data: { part: id } }, [buildElement('h3', { text: title }), ...children]);
}

/** The accounts, asked once for the ways in and the events' names; a failed read is asked again by the next. */
function accounts(at) {
    at.accounts ||= ask('/api/accounts').catch(err => {
        at.accounts = null;
        throw err;
    });
    return at.accounts;
}

// --- Ways to sign in ---

/** A write of Google's client: what it answered is said and the ways read again; a refusal is said, what was typed kept. */
function writeGoogle(at, send, said) {
    const sent = sendFor('google', () => confirmedIfAsked(send));
    if (!sent) return null;
    return sent.then(answer => {
        at.parts.status.textContent = said(answer);
        readWays(at, 'google');
        readClients();   // the apps' Google client is this one
    }, err => { at.parts.status.textContent = err.message; });
}

function googleForm(at, answer) {
    const set = answer.providers.google;
    const clientId = field('Client ID', 'client_id');
    clientId.input.value = set ? set.client_id : '';
    const secret = field(set && set.secret_set ? 'Client secret (set: leave empty to keep it)' : 'Client secret',
        'client_secret', 'password');
    const save = button('Save', 'Keep the client ID and secret on this PC', () =>
        writeGoogle(at, () => ask('/api/accounts/sign-in-providers', { provider: 'google', client_id: clientId.input.value,
            client_secret: secret.input.value }), reply => (reply.changed ? 'Google sign-in is set.' : 'Nothing to change.')),
    'btn-primary', 'google');
    const remove = button('Remove', 'Google sign-in is no longer offered', () =>
        askYes('Remove Google sign-in? The sign-in page no longer offers it.', { yes: 'Remove' }).then(yes => yes
            && writeGoogle(at, () => ask('/api/accounts/sign-in-providers/remove', { provider: 'google' }),
                () => 'Google sign-in is removed.')),
    'btn-secondary', 'google');
    return buildElement('div', { className: 'users-form users-google' }, [
        muted(`Redirect addresses for the Google client: ${answer.redirect_uris.join(', ') || 'none (no remote name is set)'}`),
        clientId.row, secret.row, buildElement('div', { className: 'users-actions' }, set ? [save, remove] : [save])]);
}

function way(name, chip, hint, more = null) {
    return buildElement('div', { className: 'signin-way' }, [buildElement('p', {}, [buildElement('strong', { text: name }), ' ',
        buildElement('span', { className: `users-chip users-chip-${chip === 'Not set' ? 'wait' : 'ok'}`, text: chip })]), muted(hint), more]);
}

/** The ways in, or, while nobody has an account, where the first is made. */
function readWays(at, pressed = '') {
    return readPart(at, 'ways', 'The ways to sign in', () => accounts(at).then(data => (data.first_admin ? [data]
        : ask('/api/accounts/sign-in-providers').then(providers => [data, providers]))), ([data, providers]) => {
        if (!providers) {
            return [muted('Nobody can sign in from away from this PC yet. The first account is made in ',
                buildElement('a', { text: 'People', attrs: { href: adminAddress('people') } }), '.')];
        }
        const holders = data.people.filter(person => person.passkeys);
        const keys = holders.reduce((all, person) => all + person.passkeys, 0);
        const google = Boolean(providers.providers.google);
        return [
            way('Password', 'On', 'Set by each person from their invite.'),
            way('Passkeys', 'On', `${keys} ${keys === 1 ? 'passkey' : 'passkeys'}, ${holders.length} `
                + `${holders.length === 1 ? 'person' : 'people'}. The only way in for an admin at the public address.`),
            way('Continue with Google', google ? 'Set' : 'Not set', google ? 'A person whose email is set signs in when it matches.'
                : 'The sign-in page offers passwords and passkeys only.', googleForm(at, providers))];
    }, pressed);
}

// --- The doors ---

function readDoors(at) {
    return readPart(at, 'doors', 'The addresses', () => api.site.fetch('/api/activity/home')
        .then(res => api.answered(res, 'The server did not answer.')).then(({ doors }) => {
        if (doors.error) throw new Error(doors.error);
        return doors;
    }), doors => [table(['Address', 'Answers at', 'Who may come in', 'State', 'Signed in now'], doors.map(door => [
        [buildElement('strong', { text: door.name }), [door.address || '-', ...door.names].join(', '), door.who,
            door.listening ? 'Listening' : 'Not listening', signedInWords(door.sessions)], { door: door.door }]), 'signin-doors'),
    muted('Set by the installer: changed by installing again.')]);
}

// --- The events ---

const WHEN = [['', 'Any time'], ['1', 'The last day'], ['7', 'The last 7 days'], ['30', 'The last 30 days'], ['90', 'The last 90 days']];
const DOORS = [['', 'Any address'], ...['remote', 'public'].map(door => [door, `The ${doorName(door)}`])];

function eventFilters(at, { people }, kinds) {
    const { events: filters } = state.adminPeople;
    const select = (name, label, options) => filterSelect(name, label, filters[name], options, value => {
        filters[name] = value;
        readEvents(at);
    });
    return buildElement('div', { className: 'people-filters' }, [
        select('person', 'Who', [['', 'Everyone'], ...people.map(person => [String(person.id), person.display_name])]),
        select('kind', 'What', [['', 'Everything'], ...kinds.map(kind => [kind, kind])]),
        select('door', 'Address', DOORS), select('days', 'When', WHEN)]);
}

//: The kind of the event of a day's mark passed (tagpup.services.accounts.MARK_PASSED, mark_event): a link's names the
//: link and its maker in its detail ("through link 7, made by person 2"), its person none.
const MARK_PASSED = "passed a day's mark";

/** Who did `event`, by `names` (display names by id): its person; a link's mark, the link and the name of who made it
 * (none when they were removed since); else someone unknown (a failed sign-in). */
function whoOf(event, names) {
    if (names.has(event.person_id)) return names.get(event.person_id);
    const link = event.kind === MARK_PASSED && /through link (\d+)(?:, made by person (\d+))?/.exec(event.detail || '');
    if (!link) return 'Someone unknown';
    const maker = link[2] && names.get(Number(link[2]));
    return maker ? `Link ${link[1]}, made by ${maker}` : `Link ${link[1]}`;
}

/** The events the filters ask for, or, `older`, those before the last one shown, beneath it. */
function readEvents(at, older = false) {
    const chosen = Object.entries(state.adminPeople.events).filter(([, value]) => value);
    const asked = new URLSearchParams(older ? [...chosen, ['before', at.events.at(-1).id]] : chosen);
    return readPart(at, 'events', 'The events', () => Promise.all([accounts(at), ask(`/api/accounts/events?${asked}`)]), ([data, said]) => {
        at.events = older ? [...at.events, ...said.events] : said.events;
        const logins = new Map(data.people.map(person => [person.id, person.login]));
        const names = new Map(data.people.map(person => [person.id, person.display_name]));
        const since = said.doors_since ? `Only sign-ins, failures and locks hold an address, since ${utc(said.doors_since)}: earlier ones, and invitations, grants and turning off, are under Any address.`
            : 'No event holds its address yet.';
        return [muted(`Each is kept ${lengthSaid(said.kept_days * SECONDS_A_DAY)}.`), eventFilters(at, data, said.kinds),
            state.adminPeople.events.door ? muted(since) : null,
            at.events.length ? table(['Time', 'Who', 'Kind', 'What'], at.events.map(event => [[utc(event.at),
                whoOf(event, names), event.kind,
                Object.values(eventWords(event, logins)).filter(Boolean).join(', ')], { event: event.id }]), 'signin-events')
                : muted('No event matches.'),
            said.more ? button('Show older', 'The events before these', () => readEvents(at, true), 'btn-secondary', 'older') : null];
    });
}

function showSignin(main) {
    const reading = () => buildElement('div', {}, [muted('Reading...')]);
    const parts = { status: buildElement('p', { className: 'users-status', attrs: { role: 'status', tabindex: '-1' } }),
        ways: reading(), doors: reading(), events: reading() };
    const at = { parts, partReads: {}, accounts: null, events: [] };
    main.append(buildElement('div', { className: 'users-page person-page' }, [
        buildElement('h2', { text: 'Sign-in and addresses' }),
        section('Ways to sign in', 'ways', parts.ways),
        connectedSection(),
        section('Addresses', 'doors', parts.doors),
        section('Sign-in events', 'events', muted('Sign-ins, invites, roles and passkeys. Changes to a library are in ',
            buildElement('a', { text: 'Activity', attrs: { href: adminAddress('activity', 'changes') } }), '.'), parts.events),
        parts.status]));
    readWays(at);
    readDoors(at);
    readEvents(at);
}

export const signinView = Object.freeze({ title: 'Sign-in and addresses', show: showSignin });
