/**
 * What the person may do in the page's library, as the server says (GET /api/me's `can`, tagpup/web/auth.py
 * CAPABILITIES: 'view', 'contribute', 'admin', and 'this-pc' at this PC's own door, which may do everything). The page
 * never states the role table: a control names the capability it needs and is hidden while the person lacks it
 * (docs/plans/logins-roles-and-public-access.md, "The pages"). Two of them mean one thing each (DECISIONS 2026-12-20):
 * 'admin' is the home admin's powers, this PC's and the admin's signed in at the private door (Status, roots, a library
 * made, the sign-in providers, a service's client); 'this-pc' is this PC's desktop alone (a folder dialog, a photo
 * opened in its program, File Explorer, this PC's path copied), which the remote door refuses whoever asks
 * (tests/test_the_remote_door.py, ThisPcIsTheDesktops).
 *
 *     <button data-needs="admin">Delete</button>                   hidden unless the role is admin
 *     if (can('contribute')) ...                                    a feature asking before it acts
 *
 * A field shown read only was a box with a placeholder to a viewer: what may not be changed is shown as words by its
 * page instead (web/tagpup/details-as-text.js).
 *
 * Asked once per page (a library chosen is another page). Until it answers, and when it cannot be read (the network,
 * a 503), the person may do nothing: nothing editable is shown rather than everything. One that could not be read is
 * asked again after ASK_AGAIN_MS. The server refuses by the role at once; the page learns of a changed role at its
 * next 403 (web/common/api.js announces it as `tagpup:refused`), which asks again, once however many arrive while it
 * is asked. Each answer is announced as `tagpup:me` (`can`, `who` at the remote door, and `asking`: how many ask to
 * join, the admin's count on the rail's Users) for what paints from it (TagPup's
 * verbs.js, the rail's foot).
 */
import { api } from './api.js';

/** How long a page whose /api/me could not be read waits before asking again. */
const ASK_AGAIN_MS = 15000;

/** The capabilities a control may name (tagpup/web/auth.py CAPABILITIES). */
const CAPABILITIES = ['view', 'contribute', 'admin', 'this-pc'];

/** A control naming a capability the root's data-may lacks is not shown, whatever its own code says of it. */
const HIDING = CAPABILITIES.map(capability => `:root:not([data-may~="${capability}"]) [data-needs~="${capability}"]`)
    .join(',\n') + ' { display: none !important; }';

/** What the server said, the ask under way, and the timer of the next ask after a failure. */
const known = { can: [], who: null, waiting: 0, asking: null, again: null };

/** The address of the person's own account (web/signin/account.html; the rail's Account, the phone's account button). */
export const ACCOUNT_ADDRESS = '/account';

/**
 * Sign out: this browser's session ended (POST /api/signout), then the page goes to /signin whatever was answered. The
 * rail's Sign out, My account's and the confirm box's (web/common/confirm.js), for a person with nothing to confirm by.
 */
export function signOut() {
    return api.site.json('/api/signout', { method: 'POST' }).catch(() => null).finally(() => { location.assign('/signin'); });
}

/** Where My account was opened from, this tab's (sessionStorage): what its Back goes to, in one step. */
const ACCOUNT_FROM = 'tagpup.account.from';

/** Say My account is being opened from `place` (the page's own address), for its Back. */
export function openingAccountFrom(place = window.location) {
    try {
        sessionStorage.setItem(ACCOUNT_FROM, place.pathname + place.search + place.hash);
    } catch (e) { /* storage refused: Back goes to the library opened last instead */ }
}

/**
 * The address My account was opened from in this tab, a path of this site; null when none was said. Read as the page
 * reads a `next` (web/signin/signin.js): a path that starts `//` or names My account itself is none.
 */
export function accountOpenedFrom() {
    let from = null;
    try { from = sessionStorage.getItem(ACCOUNT_FROM); } catch (e) { from = null; }
    if (!from || !from.startsWith('/') || from.startsWith('//') || from.startsWith('/\\')) return null;
    return from.split(/[?#]/)[0] === ACCOUNT_ADDRESS ? null : from;
}

/** Who is signed in at the remote door, `{ name }`; null at this PC's own door and until the server has said. */
export function whoIsSignedIn() {
    return known.who;
}

/** May the person do what `capability` names, in the page's library? False until the server has said. */
export function can(capability) {
    return known.can.includes(capability);
}

function paint(doc) {
    doc.documentElement.dataset.may = known.can.join(' ');
    doc.dispatchEvent(new CustomEvent('tagpup:me', { detail: { can: [...known.can], who: known.who, asking: known.waiting } }));
}

/** Ask the server what the person may do; one ask at a time. */
export function askMe(doc = document) {
    if (known.asking) return known.asking;
    clearTimeout(known.again);
    known.asking = api.fetch('/api/me').then(res => api.answered(res, ''))
        .then(said => ({
            can: Array.isArray(said.can) ? said.can.filter(c => CAPABILITIES.includes(c)) : [], read: true,
            who: said.this_pc === false && said.display_name ? { name: String(said.display_name) } : null,
            waiting: Number.isInteger(said.asking) ? said.asking : 0,
        }), () => ({ can: [], read: false, who: null, waiting: 0 }))
        .then(({ can: may, read, who, waiting }) => {
            known.asking = null;
            known.waiting = waiting;
            known.can = may;
            known.who = who;
            paint(doc);
            if (!read) known.again = setTimeout(() => askMe(doc), ASK_AGAIN_MS);
        });
    return known.asking;
}

/** Hide what the person may not do on `doc`, ask the server, and ask again at a refusal. */
export function wireMe(doc = document) {
    if (!doc.getElementById('me-hides')) {
        const style = doc.createElement('style');
        style.id = 'me-hides';
        style.textContent = HIDING;
        doc.head.append(style);
    }
    paint(doc);
    doc.addEventListener('tagpup:refused', (event) => {
        if (!/\/api\/me(?:\?|$)/.test(String(event.detail && event.detail.url))) askMe(doc);
    });
    return askMe(doc);
}
