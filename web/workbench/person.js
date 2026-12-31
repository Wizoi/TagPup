/**
 * A person's own page, inside Admin's People & access (`#admin/people/person?id=<account id>`; admin-people.js): what
 * they may see, whether they are an admin, their ways in, where they are signed in, what they share, what happened, and
 * Turn off; over /api/accounts/* and GET /api/shares. The controls and words it shares with the list are users.js's.
 *
 * A write holds its own control only (sendFor), and its answer is the person, sessions and passkeys as they now are: the
 * page is drawn from it. Two writes out at once may be answered in either order, so then the page is read again once
 * the last has landed, as it is after a refusal. A reply to a read asked before a write, or before the last read, is
 * dropped. The events and the links are read again after every write: where the admin ended their own session, that read's 401 takes
 * them to sign-in (common/api.js). The events and the links each fail in their own place.
 *
 * An invite's link is kept only while this page is shown, and goes when the person is turned off. An id nobody has says
 * so and offers People.
 *
 * Their public links each have Revoke (POST /api/shares/revoke), the links read again after it. A new invite or Sign out
 * everywhere ends their sessions and leaves their links open (the owner's decision of 2026-12-30: no automatic revoke),
 * so its answer names the links still open, read for it, and where to revoke them.
 */
import { confirmedIfAsked } from './common/confirm.js';
import { deviceOf, utc } from './common/devices.js';
import { askName, askYes } from './common/dialog.js';
import { buildElement, replaceContent } from './common/dom.js';
import { doorName } from './common/doors.js';
import { adminAddress } from './common/rail.js';
import { state } from './state.js';
import { ADMIN_WORDS, ROLES, ask, button, checkbox, chipsOf, eventLine, linkBox, linksOf, oldNotice, readPart, redrawn, sendFor, table, turnOnButton } from './users.js';

const LAST_ADMIN_WHY = 'The last admin who can sign in stays one: make another admin first.';

const muted = text => buildElement('p', { className: 'users-muted', text });
const shown = () => state.adminPeople.person;

function say(text) {
    if (shown()) shown().parts.status.textContent = text;
}

/** A write about the person: `send()` for the control `key` (`press`, when that is one of several), said as
 * `said(answer)`. */
function write(key, send, said, press = key) {
    const at = shown();
    const sent = at && sendFor(key, send);
    if (!sent) return;
    at.reads += 1;   // a read asked before this is of before it
    at.out += 1;
    at.crossed = at.crossed || at.out > 1;
    sent.then(answer => {
        if (shown() !== at) return true;
        say(said(answer));
        if (answer.link) at.link = answer;
        if (at.crossed) return true;
        Object.assign(at.said, { person: answer.person, sessions: answer.sessions, passkeys: answer.passkeys });
        draw(press);
        return false;
    }, err => {
        if (shown() === at) say(err.message || 'The server did not answer.');
        return true;
    }).then(again => {
        at.out -= 1;
        if (shown() !== at || at.out) return;
        at.crossed = false;
        if (again) {
            draw(press);   // a switch refused goes back
            read();
        } else readBeside(at);
    });
}

/** `write`, once the admin said `yes` to `question`; a No draws the switch back. */
function asked(question, yes, ...written) {
    return askYes(question, { yes }).then((agreed) => {
        if (!shown()) return;
        if (agreed) write(...written);
        else draw();
    });
}

const changed = (answer, words, none = 'Nothing to change.') => (answer.changed ? words : none);

/** Says `words` with the person's public links still open, which a session ended leaves open: read for this answer, so
 * a press made before Their links was drawn, or after it failed, still names them or says they could not be read.
 * Answers what to say until then; the answer replaces it, unless something else was said meanwhile. */
function stillOpen(words) {
    const at = shown();
    const waiting = `${words} Reading their public links...`;
    linksOf(at.said.person.login).then((links) => {
        const named = links.filter(link => link.live).map(link => `"${link.collection || 'A deleted collection'}"`).join(', ');
        return named ? ` Their public links still open: ${named}. Revoke them under Sharing.` : '';
    }, () => ' Their public links could not be read: any they made stay open.').then((rest) => {
        if (shown() === at && at.parts.status.textContent === waiting) say(words + rest);
    });
    return waiting;
}

// --- The sections ---

function section(title, id, ...children) {
    return buildElement('section', { data: { part: id } }, [buildElement('h3', { text: title }), ...children]);
}

function setRole(person, library, role, press) {
    write(`grant|${library}`, () => ask('/api/accounts/grant', { person_id: person.id, library, role: role || null }),
        answer => changed(answer, `${person.display_name}'s role is changed.`), press);
}

/** A library's roles, a button each, the one held pressed. */
function roleRow(person, { name, file }) {
    const held = (person.grants.find(grant => grant.name === name) || { role: '' }).role;
    const roles = ROLES.map(([role, words]) => {
        const press = `grant|${file}|${role}`;
        const made = button(words, '', () => { if (role !== held) setRole(person, file, role, press); },
            role === held ? 'btn-primary' : 'btn-secondary', `grant|${file}`);
        made.setAttribute('aria-pressed', String(role === held));
        made.dataset.press = press;
        return made;
    });
    return buildElement('div', { className: 'users-grant', data: { library: file } }, [buildElement('span', { text: name }),
        buildElement('div', { className: 'person-roles', attrs: { role: 'group', 'aria-label': `Role in ${name}` } }, roles)]);
}

function libraries(person, offered) {
    if (person.admin) return [muted('Admin, every library')];
    const gone = person.grants.filter(grant => grant.name === null);
    return [...offered.map(library => roleRow(person, library)),
        ...gone.map(({ library, role }) => buildElement('div', { className: 'users-grant' }, [
            buildElement('span', { className: 'users-muted', text: `${library}: ${role}, a library not listed (renamed or gone)` }),
            button('Remove', 'Take this grant away', () => setRole(person, library, null), 'btn-secondary', `grant|${library}`)]))];
}

/** The Admin switch. Raised or lowered, they are signed out everywhere, so it is asked first; the last admin who can
 * sign in has it on and disabled, with why. */
function adminSwitch(person, you) {
    const key = `admin|${person.id}`;
    const box = checkbox(ADMIN_WORDS, person.admin, 'admin', key);
    box.input.disabled = box.input.disabled || Boolean(person.last_admin);
    const back = person.grants.length ? 'They go back to the roles they held before.'
        : 'They hold no library: give them a role after, or they cannot sign in.';
    box.input.addEventListener('change', () => {
        const admin = box.input.checked;
        const question = admin
            ? `Make ${person.display_name} an admin? They may change every library, its settings and who signs in. They are signed out everywhere and sign in again.`
            : person.id === you ? 'Stop being an admin? You are signed out everywhere at once; another admin can make you one again.'
                : `Take admin away from ${person.display_name}? ${back} They are signed out everywhere.`;
        asked(question, admin ? 'Make admin' : 'Take admin away', key, () => ask('/api/accounts/admin', { person_id: person.id, admin }),
            answer => changed(answer, admin ? `${person.display_name} is an admin, signed out everywhere to sign in again.`
                : `${person.display_name} is no longer an admin, and is signed out everywhere.`));
    });
    return [box.row, muted(person.last_admin ? LAST_ADMIN_WHY
        : 'An admin manages everything here from the private address; at the public address they sign in with a passkey.')];
}

function emailRow(person) {
    const key = `email|${person.id}`;
    const set = (email, words) => write(key, () => confirmedIfAsked(() => ask('/api/accounts/email', { person_id: person.id, email })),
        answer => changed(answer, `${person.display_name}'s email is ${words}.`));
    // One they set themselves (email_theirs) is no Google way in until the admin makes it one, asked naming it: whoever
    // holds their password may have typed it. The admin's is the way in: a new invite keeps it (and removes theirs),
    // so taking Google away is clearing it.
    const adopt = () => askYes(`Make ${person.email} ${person.display_name}'s Google way in? They set it themselves: whoever holds that Google account then signs in as ${person.display_name}.`,
        { yes: 'Make it their Google way in' }).then(yes => yes && set(person.email, 'their Google way in'));
    const change = () => askName(`${person.display_name}'s email, the one their Google account is matched by`, person.email || '')
        .then(email => {
            if (!email) return;
            if (person.email_theirs && email.trim().toLowerCase() === person.email) adopt();
            else set(email, 'set');
        });
    const clear = () => askYes(`Clear ${person.display_name}'s email? Continue with Google no longer signs them in.`, { yes: 'Clear email' })
        .then(yes => yes && set('', 'cleared'));
    return buildElement('div', { className: 'users-actions' }, [
        buildElement('span', { className: 'users-email', text: !person.email ? 'No email: Google does not sign them in.'
            : person.email_theirs ? `They set ${person.email} themselves: Google does not sign them in by it until you make it their Google way in.`
                : `Google, by ${person.email}` }),
        ...(person.disabled ? [] : [
            person.email_theirs ? button('Make it their Google way in', `Continue with Google by ${person.email} signs them in`, adopt, 'btn-secondary', key) : null,
            button(person.email ? 'Change email' : 'Set email', 'The email their Google account is matched by', change, 'btn-secondary', key),
            person.email ? button('Clear email', 'Continue with Google no longer signs them in', clear, 'btn-secondary', key) : null])]);
}

function passkeyRow(person, { id, name, door, created, last_used: used }) {
    const key = `passkey|${id}`;
    const remove = () => asked(`Remove ${person.display_name}'s passkey "${name}"? It no longer signs them in.`, 'Remove', key,
        () => confirmedIfAsked(() => ask('/api/accounts/passkeys/remove', { person_id: person.id, id })),
        answer => changed(answer, `The passkey "${name}" is removed.`, 'Already removed.'));
    return [[name, doorName(door), utc(created), used ? utc(used) : 'Never',
        button('Remove', `Remove the passkey ${name}`, remove, 'btn-secondary', key)], { passkey: id }];
}

/** Password, email and passkeys; no invite for the admin's own row: it would sign them out before they read the link. */
function waysIn(person, passkeys, link, you) {
    const key = `invite|${person.id}`;
    const invite = person.disabled || person.id === you ? null : button('New invite link',
        person.email_theirs ? 'A new one-time link; the email they set themselves is removed'
            : 'A new one-time link; Continue with Google by their email still works until the email is cleared',
        () => write(key, () => confirmedIfAsked(() => ask('/api/accounts/invite', { person_id: person.id })),
            () => stillOpen(`A new invite for ${person.display_name}: their old link, password and sessions no longer work.`)),
        'btn-secondary', key);
    return [
        buildElement('div', { className: 'users-actions' }, [
            buildElement('span', { text: person.has_password ? `A password, for ${person.login}` : 'No password' }), invite]),
        invite ? muted('A new invite link ends their password, passkeys and sessions.') : null,
        link ? linkBox(link, person.display_name, say) : null,
        emailRow(person),
        buildElement('h4', { text: 'Passkeys' }),
        ...(passkeys.length ? [table(['Passkey', 'For', 'Added', 'Last used', ''], passkeys.map(each => passkeyRow(person, each)), 'person-passkeys'),
            muted('Devices already signed in stay signed in; sign them out below.')] : [muted('None.')])];
}

function sessionRow(person, { id, created_at: created, user_agent: agent, door, address, last_seen_at: seen, yours }) {
    const key = `session|${id}|${created}`;
    const device = deviceOf(agent);
    const end = () => write(key, () => confirmedIfAsked(() => ask('/api/accounts/sessions/end', { person_id: person.id, id, created_at: created })),
        answer => changed(answer, `${device} is signed out.`, 'Already signed out.'));
    return [[buildElement('span', { text: yours ? `${device} (this one)` : device, title: agent || '' }), doorName(door), address || '', utc(seen),
        button(yours ? 'Sign out here' : 'Sign out', `Sign out ${device}`, end, 'btn-secondary', key)], { session: id }];
}

function signedIn(person, sessions) {
    if (!sessions.length) return [muted('Not signed in anywhere.')];
    const key = `everywhere|${person.id}`;
    const everywhere = () => asked(`Sign ${person.display_name} out on every device?`, 'Sign out everywhere', key,
        () => confirmedIfAsked(() => ask('/api/accounts/sign-out-everywhere', { person_id: person.id })),
        answer => stillOpen(changed(answer, `${person.display_name}: ${answer.changed} session(s) ended.`, 'Already signed out.')));
    return [table(['Device', 'Signed in at', 'From', 'Last active', ''], sessions.map(each => sessionRow(person, each)), 'person-sessions'),
        muted('Sign out ends that one session; the device asks for a sign-in next time.'),
        button('Sign out everywhere', 'End every session of theirs', everywhere, 'btn-secondary', key)];
}

function shareSwitch(person) {
    if (person.admin) return muted('An admin may always share publicly.');
    const key = `may-share|${person.id}`;
    const box = checkbox('May share publicly', person.may_share, 'may_share', key);
    box.input.addEventListener('change', () => {
        const may = box.input.checked;
        write(key, () => ask('/api/accounts/may-share', { person_id: person.id, may_share: may }),
            answer => changed(answer, `${person.display_name} can ${may ? '' : 'no longer '}share publicly.`));
    });
    return buildElement('div', {}, [box.row, muted('They may make public links to photos they can see.')]);
}

function turnOff(person) {
    const key = `disable|${person.id}`;
    const off = () => asked(`Turn ${person.display_name} off? They can no longer sign in, and are signed out everywhere.`, 'Turn off', key,
        () => ask('/api/accounts/disable', { person_id: person.id }), (answer) => {
            shown().link = null;   // the server ended it too
            return changed(answer, `${person.display_name} is turned off.`);
        });
    return [button('Turn off', 'They can no longer sign in', off, 'btn-secondary', key),
        muted('Turned off: signed out everywhere; what they changed stays, and can be undone.')];
}

// --- Drawing and reading ---

function draw(pressed) {
    const at = shown();
    if (at.said) redrawn(at.parts.body, drawPerson, pressed, at.parts.status);
}

function drawPerson() {
    const at = shown();
    const { person, sessions, passkeys, libraries: offered, you } = at.said;
    const { body, events, shares } = at.parts;
    const instead = (words, link) => replaceContent(body, buildElement('p', {}, [words,
        buildElement('a', { text: link, attrs: { href: adminAddress('people') } })]));
    at.named(person ? person.display_name : 'No such person');
    if (!person) {
        instead('There is no such person here: they were removed, or the address is wrong. ', 'Go to People');
        return;
    }
    if (person.asked) {
        instead(`${person.email} asked to join and is not let in. `, 'Answer them in People');
        return;
    }
    const facts = [person.login, person.email, person.last_seen ? `last seen ${utc(person.last_seen)}` : 'never signed in'];
    replaceContent(body,
        buildElement('header', {}, [buildElement('h2', { text: person.display_name + (person.id === you ? ' (you)' : '') }),
            muted(facts.filter(Boolean).join(', ')), chipsOf(person)]),
        person.disabled ? section('Turned off', 'off', turnOnButton(person, write)) : null,
        section('Libraries and role', 'libraries', ...libraries(person, offered)),
        person.disabled ? null : section('Admin', 'admin', ...adminSwitch(person, you)),
        section('Ways in', 'ways', ...waysIn(person, passkeys, at.link, you)),
        section('Signed in', 'sessions', ...signedIn(person, sessions)),
        section('Sharing', 'sharing', shareSwitch(person), shares,
            buildElement('a', { text: 'Open in Sharing', attrs: { href: adminAddress('people', 'sharing') } })),
        section('Sign-ins and account events', 'events', events),
        person.disabled ? null : section('Turn off', 'turn-off', ...turnOff(person)));
}

/** Revoke the link `id` to `what`, asked first; the links read again after, whatever the answer. */
function revoke(id, what) {
    const at = shown();
    return askYes(`Revoke the public link to ${what}? Anyone holding it sees "This link has ended" from now on. The collection stays as it is.`,
        { yes: 'Revoke' }).then((agreed) => {
        const sent = agreed && shown() === at && sendFor(`link|${id}`, () => ask('/api/shares/revoke', { id }));
        if (!sent) return;
        sent.then(answer => {
            if (shown() === at) say(answer.changed ? `The link to ${what} is revoked.` : `The link to ${what} had ended already.`);
        }, err => {
            if (shown() === at) say(err.message || 'The server did not answer.');
        }).then(() => { if (shown() === at) readBeside(at); });
    });
}

function shareLine({ id, collection, title, count, expires_at: ends, paused }) {
    const what = collection || 'A deleted collection';
    return buildElement('li', { data: { link: id } }, [
        buildElement('span', { text: `${what}${title ? ` "${title}"` : ''}: `
            + (paused ? 'paused, it opens for no one while they may not share' : `${count.toLocaleString()} photos`)
            + (ends ? `, until ${ends.slice(0, 10)}` : ', no end') }), ' ',
        button('Revoke', 'End this link for everyone who holds it', () => revoke(id, what), 'btn-secondary', `link|${id}`)]);
}

/** Their events and their public links, each read on its own. */
function readBeside(at) {
    readPart(at, 'events', 'The events', () => ask(`/api/accounts/events?person=${at.id}`), ({ events }) => [
        muted('The latest, newest first.'),
        events.length ? buildElement('ul', { className: 'users-events person-events', attrs: { tabindex: '0', 'aria-label': 'Their events' } },
            events.map(event => eventLine(event, at.names))) : muted('Nothing yet.')]);
    readPart(at, 'shares', 'Their links', () => linksOf(at.said.person.login), (links) => {
        return [links.length ? buildElement('ul', { className: 'users-events person-links' }, links.map(shareLine)) : muted('No public link.')];
    });
}

function read() {
    const at = shown();
    const asking = ++at.reads;
    const current = () => shown() === at && asking === at.reads;
    return Promise.all([ask('/api/accounts'), ask(`/api/accounts/sessions?person=${at.id}`)]).then(([all, { sessions, passkeys }]) => {
        if (!current()) return;
        const person = all.people.find(each => each.id === at.id);
        at.names = new Map(all.people.map(each => [each.id, each.login]));
        at.said = { person, sessions, passkeys, libraries: all.libraries, you: all.you };
        replaceContent(at.parts.notice);
        draw();
        if (person) readBeside(at);
    }).catch((err) => {
        if (!current()) return;
        if (!at.said) replaceContent(at.parts.body);
        replaceContent(at.parts.notice, oldNotice(at.said ? 'What is shown was read before: this person' : 'This person', err.message, read));
    });
}

function showPerson(main, { query, named }) {
    const part = () => buildElement('div', {}, [muted('Reading...')]);
    const parts = { status: buildElement('p', { className: 'users-status', attrs: { role: 'status', tabindex: '-1' } }),
        notice: buildElement('div'), body: part(), events: part(), shares: part() };
    const id = Number(new URLSearchParams(query).get('id'));
    state.adminPeople.person = { id, parts, named, said: null, link: null, reads: 0, partReads: {}, out: 0, crossed: false };
    main.append(buildElement('div', { className: 'users-page person-page' }, [parts.notice, parts.body, parts.status]));
    if (Number.isSafeInteger(id) && id > 0) read();
    else {
        shown().said = {};
        draw();
    }
}

/** Leaving forgets the person, and with them an invite's link: a link is shown once. */
function personLeaving(go) {
    state.adminPeople.person = null;
    go();
}

export const personView = Object.freeze({ title: 'Person', show: showPerson, leaving: personLeaving });
