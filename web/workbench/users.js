/**
 * People, the first tab of Admin's People & access (`#admin/people`; admin-people.js; docs/plans/admin-redesign.md): who
 * may get in, over /api/accounts/* (tagpup/web/accounts_routes.py), the admin's at the remote door and this PC's here.
 *
 * With nobody yet, on this PC, it offers only "Make the admin account". Then three sections, in order:
 *
 * Asking to join, only while someone asks or was turned away (their own Continue with Google,
 * docs/plans/ask-to-join-with-google.md): each headed by their email (the name Google gives beneath it: a name can
 * imitate a relative), when they asked, a role per library (none chosen) and Let in (POST /api/accounts/let-in), Turn
 * away (Disable, asked first) or Remove (POST /api/accounts/remove-request, asked first). Those turned away are listed
 * next, with Let in (it undoes the turn away) and Remove.
 *
 * People: a row each -- what they may see, how they sign in, last seen, their state -- narrowed by the filters above it;
 * a row opens the person's own page (person.js), where everything about them is changed; Turn on is on the row of one
 * turned off. New person, above the list, is a short step flow: their name, how they sign in (their Google address, an
 * invite link, or both), which libraries and role (none chosen) or Admin, then done: the link ready to copy, or that
 * they can Continue with Google. It is one POST /api/accounts/add (the person, their email, whether they are an admin
 * and their invite in one reply).
 *
 * Sign-in settings, at the bottom and collapsed: the Google client's id and secret (the secret write-only:
 * the server says only whether one is set), Save and Remove, with the redirect addresses; and every recent event.
 * The Google client saved or removed at the remote door more than 10 minutes after the admin signed in asks them to
 * confirm it's them first, in the box over the page (web/common/confirm.js), then goes on.
 *
 * A write holds its own control only (sendFor): a second press of it sends nothing. Each write's answer is said, the
 * person drawn as it gives them, and the list read again; a reply to a read asked before the last write or read is
 * dropped. A read that fails leaves the last list, marked old. The new-person flow, the filters, the roles chosen for
 * those asking and the open sections survive the read. A refusal is the server's sentence. Leaving forgets an invite's
 * link. What a person's page shares with this one (the controls, the words for a role, a way in, an event) is here.
 */
import { api } from './common/api.js';
import { confirmedIfAsked } from './common/confirm.js';
import { askYes } from './common/dialog.js';
import { buildElement, replaceContent } from './common/dom.js';
import { doorName } from './common/doors.js';
import { askAgainIfAsked } from './common/poll.js';
import { adminAddress } from './common/rail.js';
import { state } from './state.js';

export const ROLES = [['', 'No access'], ['viewer', 'Viewer'], ['contributor', 'Contributor']];
export const ADMIN_WORDS = 'Admin: every library, and who signs in';

function say(text) {
    const parts = state.users.parts;
    if (parts) parts.status.textContent = text || '';
}

export function utc(at) {
    return at.replace('T', ' ').replace(/(:\d\d)(:\d\d)?Z$/, '$1 UTC');
}

/** A request's JSON, or a rejection whose message is the server's sentence. */
export function ask(path, body) {
    const options = body === undefined ? undefined
        : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
    return api.fetch(path, options).then(res => api.answered(res, 'The server did not answer.'));
}

/** `send()` for the control named `key`, which alone waits for it: null, nothing sent, while that key's last is out. */
export function sendFor(key, send) {
    const { sending } = state.adminPeople;
    if (sending.has(key)) return null;
    const hold = held => document.querySelectorAll('[data-write]').forEach(each => {
        if (each.dataset.write === key) each.disabled = held;
    });
    sending.add(key);
    hold(true);
    return send().finally(() => {
        sending.delete(key);
        hold(false);
    });
}

/** The box drawn again by `draw()`, the keyboard left where it was: on the same control, or, once a write of `pressed`
 * was answered and the page let its held button go, on that button, else on `otherwise`. */
export function redrawn(box, draw, pressed = '', otherwise = null) {
    const held = box.contains(document.activeElement) ? document.activeElement : null;
    const key = held ? held.dataset.press : document.activeElement === document.body && pressed;
    draw();
    const again = held && held.isConnected ? held
        : key && ([...box.querySelectorAll('[data-press]')].find(each => each.dataset.press === key) || otherwise);
    if (again) again.focus({ preventScroll: true });
}

/** A write of this tab's: `send()`'s answer said as `said(answer)` says it, the person drawn as it gives them and the
 * list read again, whatever it answered. A refusal is told by `tell` (the status line unless given). */
function write(key, send, said, tell = say) {
    const u = state.users;
    const sent = sendFor(key, send);
    if (!sent) return Promise.resolve(null);
    u.reads += 1;   // a read asked before this is of before it
    return sent.then(answer => {
        say(said(answer));
        if (u.all && answer.person !== undefined) {
            const { data } = u.all;
            data.people = data.people.map(person => (person.id === answer.person?.id ? answer.person : person));
        }
        render(key);
    }, err => tell(err.message || 'The server did not answer.')).then(() => {
        readUsers();
        askAgainIfAsked('attention');   // who asks to join is counted on the rail
    });
}

function field(label, name, type = 'text') {
    const input = buildElement('input', { attrs: { type, name, autocomplete: 'off', spellcheck: 'false' } });
    return { input, row: buildElement('label', { className: 'users-field' }, [buildElement('span', { text: label }), input]) };
}

export function checkbox(label, checked, name, key) {
    const input = buildElement('input', { attrs: { type: 'checkbox', name, checked, disabled: state.adminPeople.sending.has(key) },
                                          data: key ? { write: key, press: key } : {} });
    return { input, row: buildElement('label', { className: 'users-check' }, [input, buildElement('span', { text: label })]) };
}

/** A button; with `key`, one that sends a write: held while that write is out, through a redraw too. */
export function button(text, title, onClick, kind = 'btn-secondary', key = '') {
    const made = buildElement('button', { className: `btn ${kind}`, text, title,
                                          attrs: { type: 'button', disabled: state.adminPeople.sending.has(key) },
                                          data: key ? { write: key, press: key } : {} });
    made.addEventListener('click', onClick);
    return made;
}

/** The one-time link, with Copy: what the person opens to choose their password or passkey. */
export function linkBox(answer, who, tell = say) {
    const input = buildElement('input', { className: 'users-link-text',
        attrs: { type: 'text', readonly: true, value: answer.link, 'aria-label': `The invite link for ${who}` } });
    const copy = button('Copy link', 'Copy the link', () => {
        input.select();
        const copied = navigator.clipboard && navigator.clipboard.writeText
            ? navigator.clipboard.writeText(answer.link) : Promise.reject(new Error('no clipboard'));
        copied.then(() => {
            copy.textContent = 'Copied';
            tell('The link is copied.');
        }, () => tell('Press Ctrl+C to copy the selected link.'));
    }, 'btn-primary');
    return buildElement('div', { className: 'users-link' }, [
        buildElement('p', { text: `The invite link for ${who}: send it to them. It works once, is valid 7 days, and is shown only now.` }),
        buildElement('div', { className: 'users-link-row' }, [input, copy]),
        answer.note ? buildElement('p', { className: 'users-note', text: answer.note }) : null]);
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

/** "Contributor in 2, viewer in 1": what they may see; a library the picker lists no more counted apart. */
function accessOf(person) {
    if (person.admin) return 'Admin, every library';
    const held = person.grants.filter(grant => grant.name !== null);
    const gone = person.grants.length - held.length;
    const said = ['contributor', 'viewer'].map(role => [role, held.filter(grant => grant.role === role).length])
        .filter(([, count]) => count).map(([role, count]) => `${role} in ${count}`);
    if (gone) said.push(`${gone} not listed`);
    const words = said.join(', ') || 'no library';
    return words[0].toUpperCase() + words.slice(1);
}

function waysIn(person) {
    return [person.has_password && 'password', person.passkeys && (person.passkeys === 1 ? '1 passkey' : `${person.passkeys} passkeys`),
        person.email && 'Google'].filter(Boolean).join(', ') || 'None yet';
}

/** Their state, a filter's word: 'invited' only with no password, no passkey (one who accepted with a passkey has no
 * password) and never signed in (Google needs neither). */
function stateOf(person) {
    if (person.disabled) return 'off';
    return person.has_password || person.passkeys || person.last_seen ? 'active' : 'invited';
}

export function chipsOf(person) {
    const chip = (text, kind) => buildElement('span', { className: `users-chip users-chip-${kind}`, text });
    const chips = { off: () => chip(`Turned off ${(person.disabled || '').slice(0, 10)}`, 'off'), invited: () => chip('Invited', 'wait'),
        active: () => chip('Active', 'ok') };
    return buildElement('span', { className: 'users-chips' }, [chips[stateOf(person)](),
        person.locked ? chip('Locked for a while', 'warn') : null,
        person.may_share && !person.admin ? chip('may share', 'wait') : null]);
}

/** The public links the person of `login` made that have not ended: /api/shares names the maker so. One is live, or
 * `paused` while its maker may not share. */
export function linksOf(login) {
    return ask('/api/shares').then(({ shares }) => shares.filter(share => share.made_by === login && (share.live || share.paused)));
}

/** What a turned-off person's public links do once they are on, for the question. */
function linksBack(links) {
    const paused = links.filter(link => link.paused).map(link => `"${link.collection}"`);
    return paused.length ? ` Their public links, paused now, open again for anyone who holds them, if they may still share: ${paused.join(', ')}.` : '';
}

/** Turn on: asked first, since what they had works again at once: the question says their role, their ways in and the
 * public links that open again, read as it is pressed. `write_` is the page's own. */
export function turnOnButton(person, write_) {
    const key = `enable|${person.id}`;
    const made = button('Turn on', 'They may sign in again', () => {
        const at = window.location.hash;
        const read = sendFor(key, () => linksOf(person.login).then(linksBack,
            () => ' Their public links could not be read: any they made may open again.'));
        if (!read) return;
        read.then(links => {
            if (window.location.hash !== at) return false;   // the page was left meanwhile
            made.focus();   // held while the links were read: where a Cancel goes back to
            return askYes(`Turn ${person.display_name} on? They come back with what they had: ${accessOf(person)}. `
                + `The password, passkeys and email they had sign them in again.${links}`, { yes: 'Turn on' });
        }).then(yes => yes && write_(key, () => ask('/api/accounts/enable', { person_id: person.id }),
            answer => (answer.changed ? `${person.display_name} is turned on.` : 'Already on.')));
    }, 'btn-secondary', key);
    return made;
}

function turnAway(person) {
    return askYes(`Turn ${person.email} away? They are told the admin hasn't let them in.`, { yes: 'Turn away' })
        .then(yes => {
            if (!yes) return null;
            return write(`away|${person.id}`, () => ask('/api/accounts/disable', { person_id: person.id }),
                () => `${person.email} is turned away.`);
        });
}

function removeRequest(person) {
    return askYes(`Remove ${person.email}'s request? Their name and email are deleted; asking again is a new request.`,
        { yes: 'Remove' }).then(yes => {
        if (!yes) return null;
        return write(`remove|${person.id}`, () => ask('/api/accounts/remove-request', { person_id: person.id }),
            answer => (answer.changed ? `${person.email}'s request is removed.` : 'Nothing to change.'));
    });
}

/** One who asked to join: their email the heading, the name Google gives beneath it, a role per library (none chosen),
 * Let in, and Turn away while they ask, Remove either way. */
function asker(person, libraries) {
    const chosen = state.users.choices[person.id] ||= {};
    const roles = libraries.map(({ name, file }) => ({ name, select: roleSelect(chosen[file], role => { chosen[file] = role; }) }));
    const letIn = button('Let in', 'Let them in to the libraries chosen', () => {
        const grants = Object.fromEntries(Object.entries(chosen).filter(([, role]) => role));
        write(`let-in|${person.id}`, () => ask('/api/accounts/let-in', { person_id: person.id, grants }),
            answer => (answer.changed ? `${person.email} is let in.` : 'Nothing to change.'));
    }, 'btn-primary', `let-in|${person.id}`);
    const when = utc(person.asked);
    return buildElement('div', { className: 'users-asker', data: { person: person.id } }, [
        buildElement('p', {}, [buildElement('strong', { text: person.email || person.login }), buildElement('br'),
            buildElement('span', { className: 'users-muted', text: `Google's name for them: ${person.display_name}; `
                + (person.disabled ? `turned away, asked ${when}` : `asked ${when}`) })]),
        ...roles.map(({ name, select }) => grantRow(name, select)),
        buildElement('div', { className: 'users-actions' }, [letIn,
            ...(person.disabled ? [] : [button('Turn away', "They are told the admin hasn't let them in", () => turnAway(person),
                'btn-secondary', `away|${person.id}`)]),
            button('Remove', 'Delete their request: their name and email are kept no longer', () => removeRequest(person),
                'btn-secondary', `remove|${person.id}`)]),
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

/** One event as a line, who did it by `names` (logins by id); `everyone`: it says whose it is too. An event from before the door was kept apart
 * holds the door's word in its detail. */
export function eventLine(event, names, everyone = false) {
    const detail = (event.detail || '').replace(/door (remote|public)/, (_said, door) => doorName(door))
        .replace(/by person (\d+)/, (said, id) => (names.has(Number(id)) ? `by ${names.get(Number(id))}` : said));
    return buildElement('li', {}, [
        buildElement('span', { className: 'users-muted', text: utc(event.at) }),
        everyone ? ` ${names.get(event.person_id) || 'someone unknown'}: ${event.kind}` : ` ${event.kind}`,
        detail ? ` (${detail})` : '', event.door && !detail.includes(doorName(event.door)) ? `, at the ${doorName(event.door)}` : '',
        event.address ? `, from ${event.address}` : '']);
}

// --- The people: the filters and the rows ---

/** A table of `rows` ([[cell, ...], data]), each cell naming its column for a narrow window, where a row is a card. */
export function table(columns, rows, className) {
    return buildElement('table', { className: `people-table ${className}` }, [
        buildElement('thead', {}, [buildElement('tr', {}, columns.map(text => buildElement('th', { text, attrs: { scope: 'col' } })))]),
        buildElement('tbody', {}, rows.map(([cells, data]) => buildElement('tr', { data }, cells.map((cell, at) =>
            buildElement('td', { data: { column: columns[at] } }, [cell])))))]);
}

/** The filters, made once for the tab: a choice draws the rows again, never the box typed in. */
function filterRow(libraries) {
    const { filters } = state.adminPeople;
    const chosen = (name, label, options) => {
        const select = buildElement('select', { attrs: { 'aria-label': label, name } }, options.map(([value, text]) =>
            buildElement('option', { text, attrs: { value, selected: value === filters[name] } })));
        select.addEventListener('change', () => { filters[name] = select.value; drawRows(); });
        return select;
    };
    const find = buildElement('input', { attrs: { type: 'search', name: 'find', placeholder: 'Find a person', 'aria-label': 'Find a person',
                                                  value: filters.find } });
    find.addEventListener('input', () => { filters.find = find.value; drawRows(); });
    return buildElement('div', { className: 'people-filters' }, [find,
        chosen('library', 'Library', [['', 'Any library'], ...libraries.map(({ name }) => [name, name])]),
        chosen('role', 'Role', [['', 'Any role'], ['admin', 'Admin'], ['contributor', 'Contributor'], ['viewer', 'Viewer']]),
        chosen('state', 'State', [['', 'Any state'], ['active', 'Active'], ['invited', 'Invited'], ['off', 'Turned off']])]);
}

function passes(person) {
    const { find, library, role, state: wanted } = state.adminPeople.filters;
    const words = `${person.display_name} ${person.login} ${person.email || ''}`.toLowerCase();
    const held = person.grants.filter(grant => !library || grant.name === library);
    return words.includes(find.trim().toLowerCase()) && (!wanted || stateOf(person) === wanted)
        && (person.admin ? !role || role === 'admin' : (!library && !role) || held.some(grant => !role || grant.role === role));
}

function personRow(person) {
    const you = person.id === state.users.all.data.you ? ' (you)' : '';
    return [[buildElement('span', {}, [
        buildElement('a', { className: 'people-open', text: person.display_name + you,
                            attrs: { href: adminAddress('people', 'person', `id=${person.id}`) }, data: { press: `open|${person.id}` } }),
        buildElement('span', { className: 'users-muted', text: ` ${person.login}` })]),
    accessOf(person), waysIn(person), person.last_seen ? utc(person.last_seen) : 'Never', chipsOf(person),
    person.disabled ? turnOnButton(person, write) : ''], { person: person.id }];
}

function drawRows() {
    const { parts, all } = state.users;
    const people = all.data.people.filter(person => !person.asked);
    const shown = people.filter(passes);
    replaceContent(parts.rows, shown.length ? table(['Person', 'Access', 'Ways in', 'Last seen', 'State', ''], shown.map(personRow), 'people-list')
        : buildElement('p', { className: 'users-muted', text: 'No one matches these filters.' }),
    shown.length < people.length ? buildElement('p', { className: 'users-muted', text: `${shown.length} of ${people.length} shown.` }) : null);
}

// --- New person: name, ways in, libraries, done ---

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
    const roles = state.users.all.data.libraries.map(library => ({ library, select: roleSelect(f.grants[library.file], null) }));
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
    return write('add', () => ask('/api/accounts/add', body), answer => {
        f.result = answer;
        f.step = 4;
        return `${f.name} is added.`;
    }, message => { f.problem = `${message} Anything already done is listed under People.`; })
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
            button('Add another', '', startAdding),
            buildElement('a', { text: 'Open their page', attrs: { href: adminAddress('people', 'person', `id=${f.result.person_id}`) } })]),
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
        buildElement('h3', { text: f.step < 4 ? `New person: step ${f.step} of 3` : `${f.name} is added` }),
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
        write('google', () => confirmedIfAsked(() => ask('/api/accounts/sign-in-providers', { provider: 'google',
            client_id: clientId.input.value, client_secret: secret.input.value })), reply => {
            secret.input.value = '';
            return reply.changed ? 'Google sign-in is set.' : 'Nothing to change.';
        }), 'btn-primary', 'google');
    const remove = button('Remove', 'Google sign-in is no longer offered', () =>
        askYes('Remove Google sign-in? The sign-in page no longer offers it.', { yes: 'Remove' }).then(yes => {
            if (!yes) return null;
            return write('google', () => confirmedIfAsked(() => ask('/api/accounts/sign-in-providers/remove', { provider: 'google' })),
                () => 'Google sign-in is removed.');
        }), 'btn-secondary', 'google');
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
        write('first', () => ask('/api/accounts/first-admin', { login: login.input.value, display_name: name.input.value,
            password: password.input.value }), () => 'The admin account is made.'), 'btn-primary', 'first');
    return buildElement('section', { className: 'users-form' }, [
        buildElement('h3', { text: 'Make the admin account' }),
        buildElement('p', { text: 'Nobody can sign in from away from this PC yet. The first account is its admin.' }),
        login.row, name.row, password.row, make]);
}

/** The sections from the last read; the flow's box and the filters are moved in, not made again. */
function render(pressed) {
    const u = state.users;
    if (u.parts && u.all) redrawn(u.parts.body, drawSections, pressed, u.parts.status);
}

function drawSections() {
    const u = state.users;
    const { data, events, providers } = u.all;
    if (data.first_admin) {
        replaceContent(u.parts.body, firstAdminForm());
        return;
    }
    const people = data.people.filter(person => !person.asked);
    const asked = askingList(data.people.filter(person => person.asked), data.libraries);
    u.parts.filters ||= filterRow(data.libraries);
    drawRows();
    const names = new Map(data.people.map(person => [person.id, person.login]));
    replaceContent(u.parts.body,
        asked || buildElement('p', { className: 'users-muted', text: 'No one is asking to join.' }),
        buildElement('section', { className: 'users-people-section' }, [
            buildElement('div', { className: 'users-section-head' }, [buildElement('h3', { text: `People (${people.length})` }),
                u.flow ? null : button('New person', 'Add a person, step by step', startAdding, 'btn-primary')]),
            u.parts.flow, u.parts.filters, u.parts.rows]),
        folded('settings', 'users-settings', 'Sign-in settings', [
            providers ? googleForm(providers) : null,
            buildElement('h4', { text: 'Everything that happened lately' }),
            events.length ? buildElement('ul', { className: 'users-events' }, events.map(event => eventLine(event, names, true)))
                : buildElement('p', { className: 'users-muted', text: 'Nothing has happened yet.' })]));
}

/** What a read that failed says where the last one is still shown: that it is old, and Try again. */
export function oldNotice(what, error, again) {
    return buildElement('p', { className: 'users-problem', attrs: { role: 'alert' } },
        [`${what} could not be read: ${error} `, button('Try again', 'Ask the server again', again)]);
}

/** The people and the events read again; a reply to a read asked before the last is dropped. */
function readUsers() {
    const u = state.users;
    if (!u.parts) return Promise.resolve();
    const read = ++u.reads;
    return Promise.all([ask('/api/accounts'), ask('/api/accounts/events')]).then(([data, answer]) =>
        (!data.first_admin ? ask('/api/accounts/sign-in-providers') : Promise.resolve(null))
            .then(providers => [data, answer, providers])).then(([data, answer, providers]) => {
        if (read !== u.reads || !u.parts) return;
        u.all = { data, events: answer.events, providers };
        replaceContent(u.parts.notice);
        render();
    }).catch(err => {
        if (read !== u.reads || !u.parts) return;
        if (!u.all) replaceContent(u.parts.body);
        replaceContent(u.parts.notice, oldNotice(u.all ? 'What is shown was read before: the accounts' : 'The accounts', err.message, readUsers));
    });
}

function showUsers(main) {
    const status = buildElement('p', { className: 'users-status', attrs: { role: 'status', tabindex: '-1' } });
    const notice = buildElement('div');
    const flow = buildElement('div', { className: 'users-flow hidden' });
    const body = buildElement('div', { className: 'users-body' }, [buildElement('p', { text: 'Reading the accounts...' })]);
    Object.assign(state.users, { parts: { status, notice, flow, body, filters: null, rows: buildElement('div') }, all: null,
        choices: {}, flow: null, open: {} });
    main.append(buildElement('div', { className: 'users-page' }, [buildElement('h2', { text: 'People' }), notice, body, status]));
    readUsers();
}

/** Leaving forgets the flow and its link: a link is shown once. */
function usersLeaving(go) {
    Object.assign(state.users, { parts: null, flow: null, all: null });
    go();
}

export const usersView = Object.freeze({ title: 'People', show: showUsers, leaving: usersLeaving });
