/**
 * Users, a view of the workbench page (/<library>/workbench/#users; docs/plans/logins-roles-and-public-access.md, cut
 * 4): who may sign in at the remote door and their role in each library, over /api/accounts/* (tagpup/web/
 * accounts_routes.py), the admin's there and this PC's at the local door.
 *
 * With nobody yet, on this PC, it offers only "Make the admin account". Then: the people, each with a role per library
 * the picker lists (none, viewer, contributor; the admin is admin everywhere), a grant naming a library the picker
 * lists no more shown as such with Remove; New invite, Sign out everywhere and Disable, the last two asked first. Add
 * a person makes them and their invite; the one-time link is shown once, in a box with Copy, valid 7 days. Then the
 * newest events.
 *
 * People asking to join (their own Continue with Google, docs/plans/ask-to-join-with-google.md) are listed first, each
 * headed by their email (the name Google gives beneath it: a name can imitate a relative), when they asked, a role per
 * library (none chosen: Let in is refused until one is) and Let in (POST /api/accounts/let-in, one write), Turn away
 * (Disable, asked first) or Remove (POST /api/accounts/remove-request, asked first). Those turned away are listed next,
 * with Let in (it undoes the turn away) and Remove. The table below holds everyone else.
 *
 * On this PC, "Google sign-in": the Google client's id and secret (the secret write-only: the server says only whether
 * one is set), Save and Remove, with the addresses to give the client as its redirect addresses. Each person's Email,
 * the one their Google account is matched by, is set with Email.
 *
 * One write at a time: a press while one is sent is told to wait, so rapid clicks post once. Each write's answer is
 * said, and the list read again, so what is shown is what the file holds; a reply to a read asked before the last is
 * dropped. A refusal is the server's sentence (a login someone has, the last admin, the file unreadable).
 */
import { api } from './common/api.js';
import { askName, askYes } from './common/dialog.js';
import { buildElement, replaceContent } from './common/dom.js';
import { state } from './state.js';

const ROLES = [['', 'No access'], ['viewer', 'Viewer'], ['contributor', 'Contributor']];

function say(text) {
    const parts = state.users.parts;
    if (parts) parts.status.textContent = text || '';
}

/** A request's JSON, or a rejection whose message is the server's sentence. */
function ask(path, body) {
    const options = body === undefined ? undefined
        : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
    return api.fetch(path, options).then(res => api.answered(res, 'The server did not answer.'));
}

/** `work()` alone: refused while another write is being sent; the list read again after, whatever it answered. */
function oneWrite(work) {
    const u = state.users;
    if (u.busy) {
        say('Wait for the last change to be answered.');
        return Promise.resolve(null);
    }
    u.busy = true;
    return work()
        .catch(err => {
            say(err.message || 'The server did not answer.');
            return null;
        })
        .finally(() => {
            u.busy = false;
            readUsers();
        });
}

function field(label, name, type = 'text') {
    const input = buildElement('input', { attrs: { type, name, autocomplete: 'off', spellcheck: 'false' } });
    return { input, row: buildElement('label', { className: 'users-field' }, [buildElement('span', { text: label }), input]) };
}

function button(text, title, onClick, kind = 'btn-secondary') {
    const made = buildElement('button', { className: `btn ${kind}`, text, title, attrs: { type: 'button' } });
    made.addEventListener('click', onClick);
    return made;
}

/** The one-time link, shown once with Copy: what the person opens to choose their password. */
function showLink(answer, who) {
    const box = state.users.parts.link;
    const input = buildElement('input', { className: 'users-link-text', attrs: { type: 'text', readonly: true, value: answer.link } });
    const copy = button('Copy', 'Copy the link', () => {
        input.select();
        const copied = navigator.clipboard && navigator.clipboard.writeText
            ? navigator.clipboard.writeText(answer.link) : Promise.reject(new Error('no clipboard'));
        copied.then(() => say('The link is copied.'), () => say('Press Ctrl+C to copy the selected link.'));
    });
    replaceContent(box,
        buildElement('p', { text: `The link for ${who}: it works once, and is valid 7 days. It is shown only now.` }),
        buildElement('div', { className: 'users-link-row' }, [input, copy]),
        answer.note ? buildElement('p', { className: 'users-note', text: answer.note }) : null);
    box.classList.remove('hidden');
}

function invite(person) {
    return oneWrite(() => ask('/api/accounts/invite', { person_id: person.id }).then(answer => {
        showLink(answer, person.display_name);
        say(`A new invite for ${person.display_name}: their old link, password and sessions no longer work.`);
    }));
}

function signOutEverywhere(person) {
    return askYes(`Sign ${person.display_name} out on every device?`, { yes: 'Sign out everywhere' }).then(yes => {
        if (!yes) return null;
        return oneWrite(() => ask('/api/accounts/sign-out-everywhere', { person_id: person.id })
            .then(answer => say(`${person.display_name}: ${answer.changed} session(s) ended.`)));
    });
}

function disable(person) {
    return askYes(`Disable ${person.display_name}? They can no longer sign in, and are signed out everywhere.`,
        { yes: 'Disable' }).then(yes => {
        if (!yes) return null;
        return oneWrite(() => ask('/api/accounts/disable', { person_id: person.id })
            .then(() => say(`${person.display_name} is disabled.`)));
    });
}

function setRole(person, library, role) {
    return oneWrite(() => ask('/api/accounts/grant', { person_id: person.id, library, role: role || null })
        .then(answer => say(answer.changed ? `${person.display_name}'s role is changed.` : 'Nothing to change.')));
}

/** A select of the roles, `role` chosen; `onChange(role)` when another is. */
function roleSelect(role, onChange) {
    const select = buildElement('select', { className: 'users-role' },
        ROLES.map(([value, words]) => buildElement('option', { text: words, attrs: { value, selected: value === (role || '') } })));
    if (onChange) select.addEventListener('change', () => onChange(select.value));
    return select;
}

function rolesOf(person, libraries) {
    if (person.admin) return [buildElement('span', { text: 'Admin, every library' })];
    const held = new Map(person.grants.filter(grant => grant.name !== null).map(grant => [grant.name, grant]));
    const rows = libraries.map(library => {
        const grant = held.get(library.name);
        const role = grant ? grant.role : '';
        return buildElement('label', { className: 'users-grant' }, [buildElement('span', { text: library.name }),
            roleSelect(role, value => setRole(person, library.file, value))]);
    });
    for (const grant of person.grants.filter(g => g.name === null)) {
        rows.push(buildElement('div', { className: 'users-grant users-gone' }, [
            buildElement('span', { text: `${grant.library}: ${grant.role}, a library not listed (renamed or gone)` }),
            button('Remove', 'Take this grant away', () => setRole(person, grant.library, null))]));
    }
    return rows;
}

function stateOf(person) {
    if (person.disabled) return `Disabled ${person.disabled.slice(0, 10)}`;
    const words = [];
    if (person.locked) words.push('Locked for a while after failed sign-ins');
    // A person who accepted their invite with a passkey has no password: invited and waiting only with neither.
    if (!person.has_password && !person.passkeys) words.push('Invited, no password yet');
    if (person.passkeys) words.push(person.passkeys === 1 ? '1 passkey' : `${person.passkeys} passkeys`);
    words.push(person.last_seen ? `Last seen ${person.last_seen.replace('T', ' ').replace('Z', ' UTC')}` : 'Never signed in');
    return words.join('. ');
}

function setEmail(person) {
    return askName(`${person.display_name}'s email, the one their Google account is matched by`, person.email || '')
        .then(email => {
            if (!email) return null;
            return oneWrite(() => ask('/api/accounts/email', { person_id: person.id, email })
                .then(answer => say(answer.changed ? `${person.display_name}'s email is set.` : 'Nothing to change.')));
        });
}

// The Google way in is the email: a new invite leaves it, so taking Google away is clearing it.
function clearEmail(person) {
    return askYes(`Clear ${person.display_name}'s email? Continue with Google no longer signs them in.`,
        { yes: 'Clear email' }).then(yes => {
        if (!yes) return null;
        return oneWrite(() => ask('/api/accounts/email', { person_id: person.id, email: '' })
            .then(answer => say(answer.changed ? `${person.display_name}'s email is cleared.` : 'Nothing to change.')));
    });
}

function turnAway(person) {
    return askYes(`Turn ${person.email} away? They are told the admin hasn't let them in.`, { yes: 'Turn away' })
        .then(yes => {
            if (!yes) return null;
            return oneWrite(() => ask('/api/accounts/disable', { person_id: person.id })
                .then(() => say(`${person.email} is turned away.`)));
        });
}

function removeRequest(person) {
    return askYes(`Remove ${person.email}'s request? Their name and email are deleted; asking again is a new request.`,
        { yes: 'Remove' }).then(yes => {
        if (!yes) return null;
        return oneWrite(() => ask('/api/accounts/remove-request', { person_id: person.id })
            .then(answer => say(answer.changed ? `${person.email}'s request is removed.` : 'Nothing to change.')));
    });
}

/** One who asked to join: their email the heading, the name Google gives beneath it, a role per library (none chosen),
 * Let in, and Turn away while they ask, Remove either way. */
function asker(person, libraries) {
    const roles = libraries.map(library => ({ library, select: roleSelect('', null) }));
    const letIn = button('Let in', 'Let them in to the libraries chosen', () => {
        const grants = {};
        for (const { library, select } of roles) if (select.value) grants[library.file] = select.value;
        oneWrite(() => ask('/api/accounts/let-in', { person_id: person.id, grants })
            .then(answer => say(answer.changed ? `${person.email} is let in.` : 'Nothing to change.')));
    }, 'btn-primary');
    const when = person.asked.replace('T', ' ').replace('Z', ' UTC');
    return buildElement('div', { className: 'users-asker', data: { person: person.id } }, [
        buildElement('p', {}, [buildElement('strong', { text: person.email || person.login }), buildElement('br'),
            buildElement('span', { className: 'users-muted', text: `Google's name for them: ${person.display_name}; `
                + (person.disabled ? `turned away, asked ${when}` : `asked ${when}`) })]),
        ...roles.map(({ library, select }) => buildElement('label', { className: 'users-grant' },
            [buildElement('span', { text: library.name }), select])),
        buildElement('div', { className: 'users-actions' }, [letIn,
            ...(person.disabled ? [] : [button('Turn away', "They are told the admin hasn't let them in", () => turnAway(person))]),
            button('Remove', 'Delete their request: their name and email are kept no longer', () => removeRequest(person))]),
    ]);
}

/** The people who asked to join, first: those asking, then those turned away. */
function askingList(asked, libraries) {
    const asking = asked.filter(person => !person.disabled);
    const away = asked.filter(person => person.disabled);
    if (!asked.length) return null;
    return buildElement('section', { className: 'users-asking' }, [
        ...(asking.length ? [buildElement('h3', { text: `Asking to join (${asking.length})` }),
            ...asking.map(person => asker(person, libraries))] : []),
        ...(away.length ? [buildElement('h3', { text: `Turned away (${away.length})` }),
            ...away.map(person => asker(person, libraries))] : []),
    ]);
}

function personRow(person, data) {
    const you = person.id === data.you ? ' (you)' : '';
    const actions = person.disabled ? [] : [
        button('Email', 'The email their Google account is matched by', () => setEmail(person)),
        ...(person.email ? [button('Clear email', 'Continue with Google no longer signs them in', () => clearEmail(person))] : []),
        button('New invite', 'A new one-time link: their password, passkeys and sessions end; Continue with Google by '
            + 'their email still works until the email is cleared', () => invite(person)),
        button('Sign out everywhere', 'End every session of theirs', () => signOutEverywhere(person)),
        button('Disable', 'They can no longer sign in', () => disable(person)),
    ];
    return buildElement('tr', { data: { person: person.id } }, [
        buildElement('td', {}, [buildElement('strong', { text: person.display_name + you }), buildElement('br'),
            buildElement('span', { className: 'users-muted', text: person.login })]),
        buildElement('td', { text: person.email || '' }),
        buildElement('td', {}, rolesOf(person, data.libraries)),
        buildElement('td', { text: stateOf(person) }),
        buildElement('td', {}, [buildElement('div', { className: 'users-actions' }, actions)]),
    ]);
}

function peopleTable(data) {
    return buildElement('table', { className: 'users-table' }, [
        buildElement('thead', {}, [buildElement('tr', {},
            ['Name', 'Email', 'Role per library', 'State', ''].map(text => buildElement('th', { text })))]),
        buildElement('tbody', {}, data.people.filter(person => !person.asked)
            .map(person => personRow(person, data))),
    ]);
}

/** Add a person: login, name, email, a role per library; their link shown once. */
function addForm(libraries) {
    const login = field('Login', 'login');
    const name = field('Display name', 'display_name');
    const email = field('Email (optional)', 'email', 'email');
    const roles = libraries.map(library => ({ library, select: roleSelect('', null) }));
    const add = button('Add and invite', 'Add the person and make their one-time link', () => {
        const grants = {};
        for (const { library, select } of roles) if (select.value) grants[library.file] = select.value;
        const who = name.input.value.trim();
        oneWrite(() => ask('/api/accounts/add', { login: login.input.value, display_name: who, email: email.input.value, grants })
            .then(answer => {
                showLink(answer, who);
                say(`${who} is added.`);
                for (const input of [login.input, name.input, email.input]) input.value = '';
            }));
    }, 'btn-primary');
    return buildElement('section', { className: 'users-add' }, [
        buildElement('h3', { text: 'Add a person' }), login.row, name.row, email.row,
        ...roles.map(({ library, select }) => buildElement('label', { className: 'users-grant' },
            [buildElement('span', { text: library.name }), select])),
        add,
    ]);
}

/** "Google sign-in", on this PC: the client's id and secret saved (the secret never shown back), or removed. */
function googleForm(answer) {
    const set = answer.providers.google;
    const clientId = field('Client ID', 'client_id');
    clientId.input.value = set ? set.client_id : '';
    const secret = field(set && set.secret_set ? 'Client secret (set: leave empty to keep it)' : 'Client secret',
        'client_secret', 'password');
    const save = button('Save', 'Keep the client ID and secret on this PC', () =>
        oneWrite(() => ask('/api/accounts/sign-in-providers', { provider: 'google', client_id: clientId.input.value,
            client_secret: secret.input.value }).then(reply => {
            secret.input.value = '';
            say(reply.changed ? 'Google sign-in is set.' : 'Nothing to change.');
        })), 'btn-primary');
    const remove = button('Remove', 'Google sign-in is no longer offered', () =>
        askYes('Remove Google sign-in? The sign-in page no longer offers it.', { yes: 'Remove' }).then(yes => {
            if (!yes) return null;
            return oneWrite(() => ask('/api/accounts/sign-in-providers/remove', { provider: 'google' })
                .then(() => say('Google sign-in is removed.')));
        }));
    return buildElement('section', { className: 'users-add users-google' }, [
        buildElement('h3', { text: 'Google sign-in' }),
        buildElement('p', { text: set ? 'Family whose email is set can Continue with Google.'
            : 'Not set: the sign-in page offers passwords and passkeys only.' }),
        buildElement('p', { className: 'users-muted', text: `Redirect addresses for the Google client: ${answer.redirect_uris.join(', ') || 'none (no remote name is set)'}` }),
        clientId.row, secret.row, buildElement('div', { className: 'users-actions' }, set ? [save, remove] : [save])]);
}

/** The first account, an admin, on this PC: offered only while nobody has one. */
function firstAdminForm() {
    const login = field('Login', 'login');
    const name = field('Display name', 'display_name');
    const password = field('Password (10 characters or more)', 'password', 'password');
    const make = button('Make the admin account', 'The first account, an admin of every library', () =>
        oneWrite(() => ask('/api/accounts/first-admin', { login: login.input.value, display_name: name.input.value,
            password: password.input.value }).then(() => say('The admin account is made.'))), 'btn-primary');
    return buildElement('section', { className: 'users-add' }, [
        buildElement('h3', { text: 'Make the admin account' }),
        buildElement('p', { text: 'Nobody can sign in from away from this PC yet. The first account is its admin.' }),
        login.row, name.row, password.row, make]);
}

function eventList(events, people) {
    const names = new Map(people.map(person => [person.id, person.login]));
    if (!events.length) return buildElement('p', { className: 'users-muted', text: 'Nothing has happened yet.' });
    return buildElement('ul', { className: 'users-events' }, events.map(event => buildElement('li', {}, [
        buildElement('span', { className: 'users-muted', text: event.at.replace('T', ' ').replace('Z', '') }),
        ` ${names.get(event.person_id) || 'someone unknown'}: ${event.kind}`,
        event.detail ? ` (${event.detail})` : '', event.address ? `, from ${event.address}` : ''])));
}

/** The people and the events read again; a reply to a read asked before the last is dropped. */
export function readUsers() {
    const u = state.users;
    if (!u.parts) return Promise.resolve();
    const read = ++u.reads;
    return Promise.all([ask('/api/accounts'), ask('/api/accounts/events')]).then(([data, answer]) =>
        (data.this_pc && !data.first_admin ? ask('/api/accounts/sign-in-providers') : Promise.resolve(null))
            .then(providers => [data, answer, providers])).then(([data, answer, providers]) => {
        if (read !== u.reads || !u.parts) return;
        const body = data.first_admin ? [firstAdminForm()]
            : [askingList(data.people.filter(person => person.asked), data.libraries),
                peopleTable(data), addForm(data.libraries), providers ? googleForm(providers) : null,
                buildElement('h3', { text: 'What happened' }), eventList(answer.events, data.people)];
        replaceContent(u.parts.body, ...body);
    }).catch(err => {
        if (read !== u.reads || !u.parts) return;
        replaceContent(u.parts.body, buildElement('p', { className: 'users-problem', text: err.message || 'Could not read the accounts.' }));
    });
}

function showUsers(main) {
    const status = buildElement('p', { className: 'users-status', attrs: { role: 'status' } });
    const link = buildElement('div', { className: 'users-link hidden' });
    const body = buildElement('div', { className: 'users-body' }, [buildElement('p', { text: 'Reading the accounts...' })]);
    Object.assign(state.users, { parts: { status, link, body }, busy: false });
    main.append(buildElement('div', { className: 'users-page' }, [buildElement('h2', { text: 'Users' }), status, link, body]));
    readUsers();
}

/** Leaving forgets the link box: it is shown once. */
function usersLeaving(go) {
    state.users.parts = null;
    go();
}

export const usersView = Object.freeze({ title: 'Users', show: showUsers, leaving: usersLeaving });
