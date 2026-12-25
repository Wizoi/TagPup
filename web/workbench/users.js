/**
 * Users, a view of the workbench page (/<library>/workbench/#users; docs/plans/logins-roles-and-public-access.md, cut
 * 4): who may sign in at the remote door and their role in each library, over /api/accounts/* (tagpup/web/
 * accounts_routes.py), the admin's there and this PC's at the local door.
 *
 * With nobody yet, on this PC, it offers only "Make the admin account". Then three sections, in order:
 *
 * Asking to join, only while someone asks or was turned away (their own Continue with Google,
 * docs/plans/ask-to-join-with-google.md): each headed by their email (the name Google gives beneath it: a name can
 * imitate a relative), when they asked, a role per library (none chosen) and Let in (POST /api/accounts/let-in), Turn
 * away (Disable, asked first) or Remove (POST /api/accounts/remove-request, asked first). Those turned away are listed
 * next, with Let in (it undoes the turn away) and Remove.
 *
 * People: one line each, their name, a short summary of their libraries and role, how they sign in (password, passkey,
 * Google) and a chip for turned off, locked or invite pending. Pressing a line opens their details: a role per
 * library the picker lists (a grant naming a library listed no more shown as such, with Remove), the Admin switch
 * (POST /api/accounts/admin, asked first: raised or lowered they are signed out everywhere; on and disabled, with why,
 * for the last admin who can sign in, as the reply's last_admin says), their email (the one Google matches) with Email
 * and Clear email, "Can share publicly" (only when the reply carries may_share; never for an admin), New invite (its
 * link shown there, once, with Copy), Sign out everywhere, Turn off, and their recent events. Add someone, above the
 * list, is a short step flow: their name, how they sign in (their Google address, an invite link, or both), which
 * libraries and role (none chosen) or Admin, then done: the link ready to copy, or that they can Continue with Google.
 * It is one POST /api/accounts/add (the person, their email, whether they are an admin and their invite in one reply).
 *
 * Sign-in settings, at the bottom and collapsed: the Google client's id and secret (the secret write-only:
 * the server says only whether one is set), Save and Remove, with the redirect addresses; and every recent event.
 *
 * At the remote door, an email set or cleared and the Google client saved or removed more than 10 minutes after the
 * admin signed in ask them to confirm it's them first, in the box over the page (web/common/confirm.js), then go on.
 *
 * One write at a time: a press while one is sent is told to wait, so rapid clicks post once. Each write's answer is
 * said, and the list read again, so what is shown is what the file holds; a reply to a read asked before the last is
 * dropped. The open person, the add flow and the open sections survive the read. A refusal is the server's sentence.
 */
import { api } from './common/api.js';
import { confirmedIfAsked } from './common/confirm.js';
import { askName, askYes } from './common/dialog.js';
import { buildElement, replaceContent } from './common/dom.js';
import { askAgainIfAsked } from './common/poll.js';
import { state } from './state.js';

const ROLES = [['', 'No access'], ['viewer', 'Viewer'], ['contributor', 'Contributor']];
const ADMIN_WORDS = 'Admin: every library, and who signs in';
const LAST_ADMIN_WHY = 'The last admin who can sign in stays one: make another admin first.';
const RECENT_EVENTS = 8;

function say(text) {
    const parts = state.users.parts;
    if (parts) parts.status.textContent = text || '';
}

function utc(at) {
    return at.replace('T', ' ').replace('Z', ' UTC');
}

/** A request's JSON, or a rejection whose message is the server's sentence. */
function ask(path, body) {
    const options = body === undefined ? undefined
        : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
    return api.fetch(path, options).then(res => api.answered(res, 'The server did not answer.'));
}

/** `work()` alone: refused while another write is being sent; the list read again after, whatever it answered. A
 * refusal, or the wait, is told by `tell` (the status line unless given). */
function oneWrite(work, tell = say) {
    const u = state.users;
    if (u.busy) {
        tell('Wait for the last change to be answered.');
        return Promise.resolve(null);
    }
    u.busy = true;
    return work()
        .catch(err => {
            tell(err.message || 'The server did not answer.');
            return null;
        })
        .finally(() => {
            u.busy = false;
            readUsers();
            askAgainIfAsked('attention');   // who asks to join is counted on the rail
        });
}

function field(label, name, type = 'text') {
    const input = buildElement('input', { attrs: { type, name, autocomplete: 'off', spellcheck: 'false' } });
    return { input, row: buildElement('label', { className: 'users-field' }, [buildElement('span', { text: label }), input]) };
}

function checkbox(label, checked, name) {
    const input = buildElement('input', { attrs: { type: 'checkbox', name, checked } });
    return { input, row: buildElement('label', { className: 'users-check' }, [input, buildElement('span', { text: label })]) };
}

function button(text, title, onClick, kind = 'btn-secondary') {
    const made = buildElement('button', { className: `btn ${kind}`, text, title, attrs: { type: 'button' } });
    made.addEventListener('click', onClick);
    return made;
}

/** The one-time link, with Copy: what the person opens to choose their password or passkey. */
function linkBox(answer, who) {
    const input = buildElement('input', { className: 'users-link-text',
        attrs: { type: 'text', readonly: true, value: answer.link, 'aria-label': `The invite link for ${who}` } });
    const copy = button('Copy link', 'Copy the link', () => {
        input.select();
        const copied = navigator.clipboard && navigator.clipboard.writeText
            ? navigator.clipboard.writeText(answer.link) : Promise.reject(new Error('no clipboard'));
        copied.then(() => {
            copy.textContent = 'Copied';
            say('The link is copied.');
        }, () => say('Press Ctrl+C to copy the selected link.'));
    }, 'btn-primary');
    return buildElement('div', { className: 'users-link' }, [
        buildElement('p', { text: `The invite link for ${who}: send it to them. It works once, is valid 7 days, and is shown only now.` }),
        buildElement('div', { className: 'users-link-row' }, [input, copy]),
        answer.note ? buildElement('p', { className: 'users-note', text: answer.note }) : null]);
}

function invite(person) {
    return oneWrite(() => ask('/api/accounts/invite', { person_id: person.id }).then(answer => {
        state.users.link = { person: person.id, answer };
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

function turnOff(person) {
    return askYes(`Turn ${person.display_name} off? They can no longer sign in, and are signed out everywhere.`,
        { yes: 'Turn off' }).then(yes => {
        if (!yes) return null;
        return oneWrite(() => ask('/api/accounts/disable', { person_id: person.id })
            .then(() => say(`${person.display_name} is turned off.`)));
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

function grantRow(name, select) {
    return buildElement('label', { className: 'users-grant' }, [buildElement('span', { text: name }), select]);
}

function rolesOf(person, libraries) {
    if (person.admin) return [buildElement('p', { text: 'Admin, every library' })];
    const held = new Map(person.grants.filter(grant => grant.name !== null).map(grant => [grant.name, grant]));
    const rows = libraries.map(library => {
        const grant = held.get(library.name);
        return grantRow(library.name, roleSelect(grant ? grant.role : '', value => setRole(person, library.file, value)));
    });
    for (const grant of person.grants.filter(g => g.name === null)) {
        rows.push(buildElement('div', { className: 'users-grant users-gone' }, [
            buildElement('span', { text: `${grant.library}: ${grant.role}, a library not listed (renamed or gone)` }),
            button('Remove', 'Take this grant away', () => setRole(person, grant.library, null))]));
    }
    return rows;
}

function librariesSummary(person) {
    if (person.admin) return 'Admin, every library';
    const listed = person.grants.filter(g => g.name !== null).map(g => `${g.name} (${g.role})`);
    const gone = person.grants.length - listed.length;
    if (gone) listed.push(gone === 1 ? '1 library not listed' : `${gone} libraries not listed`);
    return listed.join(', ') || 'No library yet';
}

function waysIn(person) {
    const ways = [];
    if (person.has_password) ways.push('password');
    if (person.passkeys) ways.push(person.passkeys === 1 ? '1 passkey' : `${person.passkeys} passkeys`);
    if (person.email) ways.push('Google');
    return ways.length ? `Signs in with ${ways.join(', ')}` : 'No way in yet';
}

/** [words, class] of the chip a person's line carries, or null. Invited and waiting only with no password, no passkey
 * (one who accepted with a passkey has no password) and never signed in (Google needs neither). */
function chipOf(person) {
    if (person.disabled) return [`Turned off ${person.disabled.slice(0, 10)}`, 'users-chip-off'];
    if (person.locked) return ['Locked for a while', 'users-chip-warn'];
    if (!person.has_password && !person.passkeys && !person.last_seen) return ['Invite pending', 'users-chip-wait'];
    return null;
}

function setEmail(person) {
    return askName(`${person.display_name}'s email, the one their Google account is matched by`, person.email || '')
        .then(email => {
            if (!email) return null;
            return oneWrite(() => confirmedIfAsked(() => ask('/api/accounts/email', { person_id: person.id, email }))
                .then(answer => say(answer.changed ? `${person.display_name}'s email is set.` : 'Nothing to change.')));
        });
}

// The Google way in is the email: a new invite leaves it, so taking Google away is clearing it.
function clearEmail(person) {
    return askYes(`Clear ${person.display_name}'s email? Continue with Google no longer signs them in.`,
        { yes: 'Clear email' }).then(yes => {
        if (!yes) return null;
        return oneWrite(() => confirmedIfAsked(() => ask('/api/accounts/email', { person_id: person.id, email: '' }))
            .then(answer => say(answer.changed ? `${person.display_name}'s email is cleared.` : 'Nothing to change.')));
    });
}

/** "Can share publicly": shown only when the reply carries may_share (a server without the route sends none), never
 * for an admin; a refusal is said and the switch put back. */
function shareSwitch(person) {
    if (person.admin || typeof person.may_share !== 'boolean') return null;
    const box = checkbox('Can share publicly', person.may_share, 'may_share');
    box.input.addEventListener('change', () => {
        const wanted = box.input.checked;
        oneWrite(() => ask('/api/accounts/may-share', { person_id: person.id, may_share: wanted }).then(answer => say(
            !answer.changed ? 'Nothing to change.'
                : wanted ? `${person.display_name} can share publicly.` : `${person.display_name} can no longer share publicly.`)),
        message => {
            box.input.checked = !wanted;
            say(message);
        });
    });
    return buildElement('div', { className: 'person-share-slot' }, [box.row,
        buildElement('p', { className: 'users-muted', text: 'They may make public links to photos they can see.' })]);
}

/** The Admin switch of one not turned off. Raised or lowered, they are signed out everywhere and sign in again as what
 * they now are, so it is asked first; the last admin who can sign in (the server's last_admin) has it on and disabled,
 * with why. A refusal the server sends anyway is said and the switch put back, as a No is. */
function adminSwitch(person, all) {
    const box = checkbox(ADMIN_WORDS, person.admin, 'admin');
    box.input.disabled = Boolean(person.last_admin);
    const you = person.id === all.data.you;
    const back = person.grants.length ? 'They go back to the roles they held before.'
        : 'They hold no library: give them a role after, or they cannot sign in.';
    box.input.addEventListener('change', () => {
        const wanted = box.input.checked;
        const question = wanted
            ? `Make ${person.display_name} an admin? They may change every library, its settings and who signs in. They are signed out everywhere and sign in again.`
            : you ? 'Stop being an admin? You are signed out everywhere at once; another admin can make you one again.'
                : `Take admin away from ${person.display_name}? ${back} They are signed out everywhere.`;
        askYes(question, { yes: wanted ? 'Make admin' : 'Take admin away' }).then(yes => {
            if (!yes) {
                box.input.checked = !wanted;
                return null;
            }
            return oneWrite(() => ask('/api/accounts/admin', { person_id: person.id, admin: wanted }).then(answer => say(
                !answer.changed ? 'Nothing to change.'
                    : wanted ? `${person.display_name} is an admin, signed out everywhere to sign in again.`
                        : `${person.display_name} is no longer an admin, and is signed out everywhere.`)),
            message => {
                box.input.checked = !wanted;
                say(message);
            });
        });
    });
    return buildElement('div', { className: 'person-admin-slot' }, [box.row,
        buildElement('p', { className: 'users-muted', text: person.last_admin ? LAST_ADMIN_WHY
            : 'An admin manages everything here from the private address; at the public address they sign in with a passkey.' })]);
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
    const when = utc(person.asked);
    return buildElement('div', { className: 'users-asker', data: { person: person.id } }, [
        buildElement('p', {}, [buildElement('strong', { text: person.email || person.login }), buildElement('br'),
            buildElement('span', { className: 'users-muted', text: `Google's name for them: ${person.display_name}; `
                + (person.disabled ? `turned away, asked ${when}` : `asked ${when}`) })]),
        ...roles.map(({ library, select }) => grantRow(library.name, select)),
        buildElement('div', { className: 'users-actions' }, [letIn,
            ...(person.disabled ? [] : [button('Turn away', "They are told the admin hasn't let them in", () => turnAway(person))]),
            button('Remove', 'Delete their request: their name and email are kept no longer', () => removeRequest(person))]),
    ]);
}

/** The people who asked to join, first: those asking, then those turned away; nothing while there are none. */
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

function eventLine(event, names) {
    return buildElement('li', {}, [
        buildElement('span', { className: 'users-muted', text: event.at.replace('T', ' ').replace('Z', '') }),
        names ? ` ${names.get(event.person_id) || 'someone unknown'}: ${event.kind}` : ` ${event.kind}`,
        event.detail ? ` (${event.detail})` : '',
        event.door && !(event.detail || '').includes(`door ${event.door}`) ? `, at the ${event.door} door` : '', event.address ? `, from ${event.address}` : '']);
}

/** A person's details: libraries and roles, email, the share switch, the invite and its link, their recent events. */
function details(person, all) {
    const u = state.users;
    const link = u.link && u.link.person === person.id ? linkBox(u.link.answer, person.display_name) : null;
    const actions = person.disabled ? [] : [
        button('New invite', 'A new one-time link: their password, passkeys and sessions end; Continue with Google by '
            + 'their email still works until the email is cleared', () => invite(person)),
        button('Sign out everywhere', 'End every session of theirs', () => signOutEverywhere(person)),
        button('Turn off', 'They can no longer sign in', () => turnOff(person)),
    ];
    const emailActions = person.disabled ? [] : [
        button(person.email ? 'Change email' : 'Email', 'The email their Google account is matched by', () => setEmail(person)),
        ...(person.email ? [button('Clear email', 'Continue with Google no longer signs them in', () => clearEmail(person))] : []),
    ];
    const theirs = all.events.filter(event => event.person_id === person.id).slice(0, RECENT_EVENTS);
    return buildElement('div', { className: 'users-details' }, [
        buildElement('h4', { text: 'Libraries and roles' }), ...rolesOf(person, all.data.libraries),
        person.disabled ? null : adminSwitch(person, all),
        buildElement('h4', { text: 'Email, for Continue with Google' }),
        buildElement('div', { className: 'users-actions' }, [
            buildElement('span', { className: 'users-email', text: person.email || 'None: Google does not sign them in.' }),
            ...emailActions]),
        shareSwitch(person),
        buildElement('h4', { text: 'Signing in' }),
        buildElement('p', { className: 'users-muted', text: `${person.login}. `
            + (person.last_seen ? `Last seen ${utc(person.last_seen)}` : 'Never signed in') }),
        actions.length ? buildElement('div', { className: 'users-actions' }, actions) : null,
        link,
        buildElement('h4', { text: 'Recent' }),
        theirs.length ? buildElement('ul', { className: 'users-events users-person-events' }, theirs.map(e => eventLine(e, null)))
            : buildElement('p', { className: 'users-muted', text: 'Nothing yet.' }),
    ]);
}

function personItem(person, all) {
    const u = state.users;
    const open = u.selected === person.id;
    const chip = chipOf(person);
    const you = person.id === all.data.you ? ' (you)' : '';
    const head = buildElement('button', { className: 'users-person-head', attrs: { type: 'button', 'aria-expanded': String(open) } }, [
        buildElement('span', { className: 'users-person-name' }, [buildElement('strong', { text: person.display_name + you }),
            chip ? buildElement('span', { className: `users-chip ${chip[1]}`, text: chip[0] }) : null]),
        buildElement('span', { className: 'users-muted', text: librariesSummary(person) }),
        buildElement('span', { className: 'users-muted', text: waysIn(person) }),
    ]);
    head.addEventListener('click', () => {
        u.selected = u.selected === person.id ? null : person.id;
        render();
    });
    return buildElement('li', { className: open ? 'users-person open' : 'users-person', data: { person: person.id } },
        [head, open ? details(person, all) : null]);
}

// --- Add someone: name, ways in, libraries, done ---

/** A login made of their name, one no one listed has. */
function loginFor(name) {
    const stem = name.normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase()
        .replace(/[^\p{L}\p{N}._-]+/gu, '.').replace(/^\.+|\.+$/g, '').slice(0, 60) || 'guest';
    const taken = new Set(state.users.all.data.people.map(person => person.login.toLowerCase()));
    let login = stem;
    for (let n = 2; taken.has(login); n += 1) login = `${stem}${n}`;
    return login;
}

function startAdding() {
    state.users.flow = { step: 1, name: '', login: '', loginEdited: false, google: false, email: '', invite: false,
        grants: {}, admin: false, sending: false, problem: '', result: null };
    render();
    renderFlow();
}

function closeFlow() {
    state.users.flow = null;
    renderFlow();
    render();
}

/** Back and Next of a step; each acts only for the step it was made for, so a rapid second press does nothing. */
function stepButtons(f, collect, onNext, nextText = 'Next') {
    const step = f.step;
    const guard = act => () => {
        if (state.users.flow !== f || f.step !== step || f.sending) return;
        collect();
        f.problem = '';
        act();
    };
    return buildElement('div', { className: 'users-actions' }, [
        button(step === 1 ? 'Cancel' : 'Back', '', guard(() => {
            if (step === 1) closeFlow();
            else {
                f.step -= 1;
                renderFlow();
            }
        })),
        button(nextText, '', guard(onNext), 'btn-primary')]);
}

function refuse(f, problem) {
    f.problem = problem;
    renderFlow();
}

function nameStep(f) {
    const name = field('Their name, as the family knows them', 'display_name');
    const login = field('Their login, for a password (made from the name)', 'login');
    name.input.value = f.name;
    login.input.value = f.login;
    name.input.addEventListener('input', () => {
        if (!f.loginEdited) login.input.value = loginFor(name.input.value);
    });
    login.input.addEventListener('input', () => { f.loginEdited = true; });
    const collect = () => {
        f.name = name.input.value.trim();
        f.login = f.loginEdited ? login.input.value.trim() : loginFor(f.name);
    };
    return [name.row, login.row, stepButtons(f, collect, () => {
        if (!f.name) return refuse(f, 'Their name, please.');
        f.step = 2;
        return renderFlow();
    })];
}

function waysStep(f) {
    const google = checkbox('With Google: they press Continue with Google', f.google, 'google');
    const email = field('Their Google address', 'email', 'email');
    email.input.value = f.email;
    const link = checkbox('With an invite link you send them: they choose a password or a passkey', f.invite, 'invite');
    const collect = () => {
        f.google = google.input.checked;
        f.email = email.input.value.trim();
        f.invite = link.input.checked;
    };
    return [buildElement('p', { text: `How will ${f.name} sign in? Either, or both.` }), google.row, email.row, link.row,
        stepButtons(f, collect, () => {
            if (!f.google && !f.invite) return refuse(f, 'Choose Google, an invite link, or both.');
            if (f.google && !f.email) return refuse(f, 'Their Google address, please.');
            f.step = 3;
            return renderFlow();
        })];
}

function librariesStep(f) {
    const roles = state.users.all.data.libraries.map(library => ({ library, select: roleSelect(f.grants[library.file] || '', null) }));
    const admin = checkbox(ADMIN_WORDS, f.admin, 'admin');
    const shown = () => {
        for (const { select } of roles) select.disabled = admin.input.checked;
    };
    admin.input.addEventListener('change', shown);
    shown();
    const collect = () => {
        f.grants = {};
        for (const { library, select } of roles) if (select.value) f.grants[library.file] = select.value;
        f.admin = admin.input.checked;
    };
    return [buildElement('p', { text: `Which libraries may ${f.name} see, and may they change them?` }),
        ...roles.map(({ library, select }) => grantRow(library.name, select)), admin.row,
        stepButtons(f, collect, () => send(f), f.sending ? 'Adding...' : `Add ${f.name}`)];
}

/** The one write: the person, their email and their invite. A refusal stays on this step with the server's sentence;
 * the list is read again whatever happened, so anything done is listed. */
function send(f) {
    f.sending = true;
    renderFlow();
    const body = { login: f.login, display_name: f.name, email: f.google ? f.email : '', grants: f.admin ? {} : { ...f.grants },
        admin: f.admin };
    return oneWrite(() => ask('/api/accounts/add', body).then(answer => {
        f.result = answer;
        f.step = 4;
        say(`${f.name} is added.`);
    }), message => { f.problem = `${message} Anything already done is listed under People.`; })
        .then(() => {
            f.sending = false;
            renderFlow();
        });
}

function doneStep(f) {
    const google = state.users.all.providers && state.users.all.providers.providers;
    return [
        f.invite ? linkBox(f.result, f.name) : null,
        f.admin ? buildElement('p', { className: 'users-note', text: `${f.name} is an admin: at the public address they sign in with a passkey, added at the private address.` }) : null,
        f.google ? buildElement('p', { className: 'users-done-google', text: `${f.name} can now Continue with Google at ${f.email}.` }) : null,
        f.google && google && !google.google
            ? buildElement('p', { className: 'users-note', text: 'Google sign-in is not set up yet: see Sign-in settings below.' }) : null,
        buildElement('div', { className: 'users-actions' }, [button('Done', '', closeFlow, 'btn-primary'),
            button('Add another', '', startAdding)]),
    ];
}

function renderFlow() {
    const u = state.users;
    const box = u.parts && u.parts.flow;
    if (!box) return;
    const f = u.flow;
    if (!f) {
        replaceContent(box);
        box.classList.add('hidden');
        return;
    }
    box.classList.remove('hidden');
    const steps = [null, nameStep, waysStep, librariesStep, doneStep];
    replaceContent(box,
        buildElement('h3', { text: f.step < 4 ? `Add someone: step ${f.step} of 3` : `${f.name} is added` }),
        ...steps[f.step](f),
        f.problem ? buildElement('p', { className: 'users-problem', attrs: { role: 'alert' }, text: f.problem }) : null);
}

// --- Sign-in settings ---

/** "Google sign-in", on this PC: the client's id and secret saved (the secret never shown back), or removed. */
function googleForm(answer) {
    const set = answer.providers.google;
    const clientId = field('Client ID', 'client_id');
    clientId.input.value = set ? set.client_id : '';
    const secret = field(set && set.secret_set ? 'Client secret (set: leave empty to keep it)' : 'Client secret',
        'client_secret', 'password');
    const save = button('Save', 'Keep the client ID and secret on this PC', () =>
        oneWrite(() => confirmedIfAsked(() => ask('/api/accounts/sign-in-providers', { provider: 'google',
            client_id: clientId.input.value, client_secret: secret.input.value })).then(reply => {
            secret.input.value = '';
            say(reply.changed ? 'Google sign-in is set.' : 'Nothing to change.');
        })), 'btn-primary');
    const remove = button('Remove', 'Google sign-in is no longer offered', () =>
        askYes('Remove Google sign-in? The sign-in page no longer offers it.', { yes: 'Remove' }).then(yes => {
            if (!yes) return null;
            return oneWrite(() => confirmedIfAsked(() => ask('/api/accounts/sign-in-providers/remove', { provider: 'google' }))
                .then(() => say('Google sign-in is removed.')));
        }));
    return buildElement('div', { className: 'users-form users-google' }, [
        buildElement('h4', { text: 'Google sign-in' }),
        buildElement('p', { text: set ? 'Family whose email is set can Continue with Google.'
            : 'Not set: the sign-in page offers passwords and passkeys only.' }),
        buildElement('p', { className: 'users-muted', text: `Redirect addresses for the Google client: ${answer.redirect_uris.join(', ') || 'none (no remote name is set)'}` }),
        clientId.row, secret.row, buildElement('div', { className: 'users-actions' }, set ? [save, remove] : [save])]);
}

/** A collapsed section, kept open or shut across the reads by `key` in state.users.open. */
function folded(key, className, summary, children) {
    const open = state.users.open;
    const box = buildElement('details', { className, attrs: { open: Boolean(open[key]) } },
        [buildElement('summary', { text: summary }), ...children]);
    box.addEventListener('toggle', () => { open[key] = box.open; });
    return box;
}

/** The first account, an admin, on this PC: offered only while nobody has one. */
function firstAdminForm() {
    const login = field('Login', 'login');
    const name = field('Display name', 'display_name');
    const password = field('Password (10 characters or more)', 'password', 'password');
    const make = button('Make the admin account', 'The first account, an admin of every library', () =>
        oneWrite(() => ask('/api/accounts/first-admin', { login: login.input.value, display_name: name.input.value,
            password: password.input.value }).then(() => say('The admin account is made.'))), 'btn-primary');
    return buildElement('section', { className: 'users-form' }, [
        buildElement('h3', { text: 'Make the admin account' }),
        buildElement('p', { text: 'Nobody can sign in from away from this PC yet. The first account is its admin.' }),
        login.row, name.row, password.row, make]);
}

/** The sections from the last read; the add flow's box is moved in, not made again. */
function render() {
    const u = state.users;
    if (!u.parts || !u.all) return;
    const { data, events, providers } = u.all;
    if (data.first_admin) {
        replaceContent(u.parts.body, firstAdminForm());
        return;
    }
    const people = data.people.filter(person => !person.asked);
    if (u.selected !== null && !people.some(person => person.id === u.selected)) u.selected = null;
    const names = new Map(data.people.map(person => [person.id, person.login]));
    replaceContent(u.parts.body,
        askingList(data.people.filter(person => person.asked), data.libraries),
        buildElement('section', { className: 'users-people-section' }, [
            buildElement('div', { className: 'users-section-head' }, [buildElement('h3', { text: `People (${people.length})` }),
                u.flow ? null : button('Add someone', 'Add a person, step by step', startAdding, 'btn-primary')]),
            u.parts.flow,
            buildElement('ul', { className: 'users-people' }, people.map(person => personItem(person, u.all)))]),
        folded('settings', 'users-settings', 'Sign-in settings', [
            providers ? googleForm(providers) : null,
            buildElement('h4', { text: 'Everything that happened lately' }),
            events.length ? buildElement('ul', { className: 'users-events' }, events.map(event => eventLine(event, names)))
                : buildElement('p', { className: 'users-muted', text: 'Nothing has happened yet.' })]));
}

/** The people and the events read again; a reply to a read asked before the last is dropped. */
export function readUsers() {
    const u = state.users;
    if (!u.parts) return Promise.resolve();
    const read = ++u.reads;
    return Promise.all([ask('/api/accounts'), ask('/api/accounts/events')]).then(([data, answer]) =>
        (!data.first_admin ? ask('/api/accounts/sign-in-providers') : Promise.resolve(null))
            .then(providers => [data, answer, providers])).then(([data, answer, providers]) => {
        if (read !== u.reads || !u.parts) return;
        u.all = { data, events: answer.events, providers };
        render();
    }).catch(err => {
        if (read !== u.reads || !u.parts) return;
        replaceContent(u.parts.body, buildElement('p', { className: 'users-problem', text: err.message || 'Could not read the accounts.' }));
    });
}

function showUsers(main) {
    const status = buildElement('p', { className: 'users-status', attrs: { role: 'status' } });
    const flow = buildElement('div', { className: 'users-flow hidden' });
    const body = buildElement('div', { className: 'users-body' }, [buildElement('p', { text: 'Reading the accounts...' })]);
    Object.assign(state.users, { parts: { status, flow, body }, busy: false, all: null, selected: null, link: null,
        flow: null, open: {} });
    main.append(buildElement('div', { className: 'users-page' }, [buildElement('h2', { text: 'Users' }), status, body]));
    readUsers();
}

/** Leaving forgets the links and the flow: a link is shown once. */
function usersLeaving(go) {
    Object.assign(state.users, { parts: null, link: null, flow: null, all: null });
    go();
}

export const usersView = Object.freeze({ title: 'Users', show: showUsers, leaving: usersLeaving });
