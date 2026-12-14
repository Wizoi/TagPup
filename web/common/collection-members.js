/**
 * Share with family, a collection's (docs/plans/shared-collections.md): the sheet a collection's Share opens for its
 * owner, on both pages. The family accounts that hold this library (GET /api/collections/members, the server's list),
 * each with Not shared, Can view or Can add; a change is one write (POST /api/collections/members), then the list is read
 * again and drawn from what the server holds, its sentence said. One write at a time: a change while one is sent waits
 * (the choices are held). A person who may make public links also has Public link..., the public link's sheet
 * (share-sheet.js). Favorites is each person's own: its Share goes to the public link's sheet alone (the page decides).
 *
 * The page's own list is told after each change (`changed`), so a count of members drawn there follows.
 */
import { failureSaid } from './api.js';
import { holdFocus, releaseFocus, tellOwner } from './dialog.js';
import { buildElement, replaceContent } from './dom.js';
import { readCollections, sendCollections } from './collections-calls.js';
import { ASK_THE_ADMIN, maySharePublicly, shareCollection } from './share-sheet.js';

/** The sheet's own state (this module alone writes it): `sheet` the one open, or null; its `busy` while a change of it
 * is sent, so a sheet opened meanwhile is not held by another's write. */
const membering = { sheet: null };
/** A member's choices, as the server takes them ('' takes them off). */
const MEMBER_ROLES = [['', 'Not shared'], ['view', 'Can view'], ['add', 'Can add']];
const membersPath = (id) => `/api/collections/members?id=${encodeURIComponent(id)}`;

/** What a change says, the server's count read: who may do what now. */
function memberSaid(person, role, changed) {
    if (!changed) return `${person.name} was so already.`;
    if (!role) return `No longer shared with ${person.name}.`;
    return `${person.name} ${role === 'add' ? 'can add' : 'can view'} now.`;
}

function closeMembers() {
    const sheet = membering.sheet;
    if (!sheet) return;
    membering.sheet = null;
    sheet.overlay.remove();
    releaseFocus(sheet.overlay);
}

function tellMembers(text) {
    if (membering.sheet) membering.sheet.said.textContent = text || '';
}

/** A person's row: their name and a choice of role, the server's role chosen. */
function memberRow(kept, person, role) {
    const choice = buildElement('select', { attrs: { 'aria-label': `What ${person.name} may do` } },
        MEMBER_ROLES.map(([value, words]) => buildElement('option', { text: words, attrs: { value, selected: value === (role || '') } })));
    choice.addEventListener('change', () => changeMember(kept, person, choice.value || null));
    return buildElement('label', { className: 'share-field members-row' }, [buildElement('span', { text: person.name }), choice]);
}

/** The rows from the server's reply: everyone it may be shared with, and a member who no longer is one of them (to take
 * off), each once. */
function drawMembers(kept, reply) {
    const sheet = membering.sheet;
    if (!sheet || sheet.kept.id !== kept.id) return;
    const roles = new Map(reply.members.map(member => [member.person, member.role]));
    // A member whose account is gone (person null) cannot be named to the server: not listed.
    const people = [...reply.family, ...reply.members.filter(member => member.person !== null
        && !reply.family.some(person => person.person === member.person))];
    replaceContent(sheet.body, ...(people.length ? [
        buildElement('p', { text: 'Who may look at this collection, and who may add to it. Each sees only the photos they may see.' }),
        ...people.map(person => memberRow(kept, person, roles.get(person.person)))]
        : [buildElement('p', { text: 'No one else has this library yet. The admin adds family on the Users page.' })]));
}

/** The members read again and drawn, `said` then said (the server's sentence when it fails). */
function readMembers(kept, said) {
    return readCollections(membersPath(kept.id)).then(reply => { drawMembers(kept, reply); tellMembers(said); },
        err => {
            if (membering.sheet) replaceContent(membering.sheet.body);
            tellMembers(failureSaid(err, 'Who it is shared with could not be read.'));
        });
}

/** One change, one write: the choices held while it is sent, the list read again after, the page told. */
function changeMember(kept, person, role) {
    const sheet = membering.sheet;
    if (!sheet || sheet.busy) return Promise.resolve(null);
    sheet.busy = true;
    sheet.body.querySelectorAll('select').forEach(choice => { choice.disabled = true; });
    return sendCollections('members', { id: kept.id, person: person.person, role })
        .then(reply => { sheet.changed(); return readMembers(kept, memberSaid(person, role, reply.changed)); },
            err => readMembers(kept, failureSaid(err, 'It could not be changed.')))
        .finally(() => { sheet.busy = false; });
}

/** Share the owner's collection `kept` ({id, name}) with family: the sheet. `changed()` after each change. */
export function shareWithFamily(kept, { changed = () => {} } = {}) {
    closeMembers();
    const said = buildElement('p', { className: 'share-said', attrs: { role: 'status' } });
    const body = buildElement('div', { className: 'share-body' }, [buildElement('p', { text: 'Reading who it is shared with...' })]);
    const close = buildElement('button', { className: 'btn btn-secondary', text: 'Close', attrs: { type: 'button' } });
    close.addEventListener('click', closeMembers);
    const publicly = buildElement('button', { className: 'btn btn-secondary', text: 'Public link...', attrs: { type: 'button' } });
    publicly.addEventListener('click', () => {
        closeMembers();
        return maySharePublicly() ? shareCollection(kept) : tellOwner(ASK_THE_ADMIN, { title: 'Share publicly' });
    });
    const overlay = buildElement('div', { className: 'modal-overlay active share-sheet members-sheet',
        attrs: { role: 'dialog', 'aria-modal': 'true', 'aria-label': `Share ${kept.name} with family` } }, [
        buildElement('div', { className: 'modal-container' }, [
            buildElement('div', { className: 'modal-header' }, [buildElement('h2', { text: `Share: ${kept.name}` })]),
            buildElement('div', { className: 'modal-body' }, [body, said]),
            buildElement('div', { className: 'modal-footer' }, [publicly, close])])]);
    membering.sheet = { kept, overlay, body, said, changed, busy: false };
    document.body.append(overlay);
    holdFocus(overlay, { cancel: closeMembers, focus: close });
    return readMembers(kept, '');
}
