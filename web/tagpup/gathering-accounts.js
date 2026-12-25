/**
 * Your accounts, on a gathering's Select step (docs/plans/connections-per-admin.md, C2; owner 2026-12-20, Q2: the Select
 * step only): the one place the page reads the admin's connected accounts (GET /api/connected, the asker's alone: #5402)
 * and changes them, over tagpup/web/connected_routes.py. The list is read at the step's first draw, when the page has the
 * focus back while the step is shown (a change in another tab), after each change and at each opening of the dialog: one
 * read at a time, one asked meanwhile made once it is answered. A read that fails keeps its sentence (`problem`), said by
 * the cards and the dialog, never taken as "no account". The cards draw the admin's own accounts from it (accountsOf).
 *
 * The gear beside the source cards (an admin's) opens the dialog: per service, the admin's connections (name, whose,
 * connected and last used, a OneDrive connection's folder, status) with Sign in again and Remove, and Add account (the
 * admin's own or a family member's typed name). Add account and Sign in again send this tab to the service (POST
 * /api/connected/start, /sign-in-again), its `next` this gathering's address naming the dialog (`begun=accounts`,
 * common/connected-back.js): back, the step opens on Select with the dialog open saying the callback's sentence once.
 * The dialog put away before that read answers, the sentence is said on the step's line instead. Remove asks first; one
 * removed already in another tab is said so, the list read again. To an admin (this PC's, or the admin signed in at
 * the private door: DECISIONS 2026-12-20) a service whose client is not set says where to set it (owner 2026-12-20, Q4;
 * GET /api/connected/clients, read at each opening and once /api/me says 'admin', `tagpup:me`) and offers no Add
 * account; elsewhere the start's refusal says it. A door no service returns to says
 * its `no_address` and offers no sign-in. A redraw (a read again on the page's focus) keeps the field typed in.
 *
 * One request at a time, the dialog's and a OneDrive card's (its Connect, Sign in again and Remove this connection are
 * sent here, said on the step: changeAccount, beginSignIn): a press while one is out, or once a sign-in sends the tab
 * away, sends nothing and says why; the
 * page shown again as it was left (the browser's Back from the service, `pageshow` persisted) takes presses again. A
 * tab closed mid sign-in leaves nothing (the ceremony runs out, CEREMONY_SECONDS); the next opening reads the list as the
 * server holds it. Another library is another page: no reply of this one reaches it. api.js waits out an update's 503.
 */
import { failureSaid } from './common/api.js';
import { askYes, holdFocus, releaseFocus } from './common/dialog.js';
import { CLIENTS_SET_IN, SERVICES, connectedRead, signInNext, takeCallbackWords } from './common/connected-back.js';
import { buildElement, replaceContent } from './common/dom.js';
import { withIcon } from './common/icons.js';
import { can, whoIsSignedIn } from './common/me.js';
import { pageAddress } from './common/rail.js';
import { state } from './state.js';
import { upper } from './hooks.js';
import { sayStep, sourcesAsk } from './gathering-sources.js';
import { gatherSelect, gatherSelectCards } from './elements.js';

/** Where on the page the dialog's sign-ins begin, in their way back (common/connected-back.js `begun`). */
const BEGUN = 'accounts';
const NO_ANSWER = 'The server did not answer.';
const STATUS = { connected: 'Connected', needs_sign_in: 'Needs signing in again: press Sign in again' };
const HOW = 'Add account opens the service\'s sign-in in this tab: pick the account, allow TagPup to read its photos, '
    + 'and you come back to this gathering. Choose first whose account it is: yours, or a family member\'s, whose name '
    + 'then goes with the photos gathered from it. Sign in again does the same for an account already here, as that same '
    + 'account. Remove makes TagPup forget the account and end its access at the service where the service allows it. '
    + 'TagPup only reads photos there; it never changes anything at the service.';

// ---- the list ------------------------------------------------------------------------------------------------------

/** The service's accounts as last read, or why they are not known: [the accounts (perhaps none) or null, the parts a card
 * shows while they are not known]. */
export function accountsOf(service) {
    const listed = state.gatherAccounts.listed;
    if (!listed) return [null, [buildElement('p', { className: 'gather-muted', text: 'Reading the connected accounts...' })]];
    if (listed.problem) return [null, [buildElement('p', { className: 'gather-problem', text: listed.problem })]];
    return [listed.accounts.filter(each => each.service === service), []];
}

/** The account `id` as last read; undefined when it is not among them. */
export function accountOf(id) {
    const listed = state.gatherAccounts.listed;
    return listed && listed.accounts ? listed.accounts.find(each => each.id === id) : undefined;
}

/** The accounts as last read changed by `change` (a OneDrive card's folder chosen, or its connection removed), so every card
 * shows it before the next read. */
export function keepAccounts(change) {
    const listed = state.gatherAccounts.listed;
    if (listed && listed.accounts) listed.accounts = change(listed.accounts);
}

/** An account as a card names it: the name or address the connection shows, and whose it is when that is said. */
export const accountSaid = account => `${account.account_name}${account.for_name ? ` (${account.for_name})` : ''}`;

/** The list read again (the callback's sentence asked of the first read after coming back), the step and the dialog drawn
 * after. A read that fails keeps the callback's words for the next, while the gathering is still the one shown. */
export function readAccounts() {
    const a = state.gatherAccounts;
    if (a.reading) {
        a.again = true;
        return a.reading;
    }
    const { back, backFor: id } = a;
    a.back = null;
    a.reading = sourcesAsk(connectedRead(back)).then((list) => {
        if (!Array.isArray(list.accounts)) throw new Error('The connected accounts could not be read.');
        a.listed = { accounts: list.accounts, can_return: list.can_return === true, no_address: list.no_address };
        if (back && list.said && back.begun === BEGUN && a.parts) say(list.said);
        else if (back && list.said) sayStep(id, list.said);   // begun on a card, or the dialog put away meanwhile
    }).catch((err) => {
        a.listed = { problem: failureSaid(err, 'The connected accounts could not be read.') };
        if (back && state.gatherSelect.for === id) a.back = a.back || back;
    }).then(() => {
        a.reading = null;
        upper.drawSelect();
        drawAccounts();
        if (!a.again) return null;
        a.again = false;
        return readAccounts();
    });
    return a.reading;
}

/** The list read when the step wants it: never read yet, or (`failedToo`: the strip's Select pressed) its last read failed. */
export function accountsWanted(failedToo = false) {
    const a = state.gatherAccounts;
    if (a.reading || (a.listed && !(failedToo && a.listed.problem))) return;
    readAccounts();
}

/** The callback's words taken from the address on the gathering `id`'s first draw (gathering-select.js), kept for the read
 * that says their sentence; a sign-in begun in the dialog opens it again. Whether there were any. */
export function takeBack(id) {
    const a = state.gatherAccounts;
    a.back = takeCallbackWords();
    a.backFor = id;
    if (a.back && a.back.begun === BEGUN) openAccounts();
    return Boolean(a.back);
}

/** Is `err` a refusal of a connection to sign in again (409 `sign_in_again`)? */
const toSignInAgain = err => Boolean(err && err.extra && err.extra.sign_in_again);

/** A request of gathering `id` refused: its sentence said on the step (a connection to sign in again is the server's
 * REFUSED_SIGN_IN, which names Your accounts); one to sign in again also reads the accounts again, so its card says so. */
export function refusedOn(id, err, fallback) {
    sayStep(id, failureSaid(err, fallback), true);
    if (toSignInAgain(err)) readAccounts();
}

/** This PC's clients of each service ({service: {client_id}}), read at each opening of the dialog by an admin (me.js
 * 'admin': a client is no work of this PC's desktop); to anyone else, or when the read fails, not known (null), and the
 * start's refusal says a client not set. */
function readClients() {
    const a = state.gatherAccounts;
    if (!can('admin')) return Promise.resolve();
    const read = ++a.clientReads;
    return sourcesAsk('/api/connected/clients').then(known => known.clients || {}, () => null).then((clients) => {
        if (read !== a.clientReads) return;
        a.clients = clients;
        drawAccounts();
    });
}

// ---- the dialog's changes, one at a time ---------------------------------------------------------------------------

/** Say `text` in the dialog's status line, kept for it while it is open. */
function say(text, alert = false) {
    const a = state.gatherAccounts;
    a.said = { text: text || '', alert };
    if (!a.parts) return;
    a.parts.status.textContent = a.said.text;
    a.parts.status.setAttribute('role', alert ? 'alert' : 'status');
    a.parts.status.classList.toggle('gather-problem', alert);
}

/** `text` said where the change was pressed: the dialog's status line, or (`step`, a card's) the gathering's step. */
const tell = (step, text) => (step ? sayStep(step.id, text) : say(text));

/** `work()` alone on the page, the dialog's or a card's (`step`: { id, fallback }, the gathering whose step says its
 * words, and its refusal's words when the server gave none): refused while another change is sent or the tab is going to
 * a service; the list read after. */
export function changeAccount(work, step = null) {
    const a = state.gatherAccounts;
    if (a.busy || a.going) {
        tell(step, a.going ? 'This tab is going to the sign-in.' : 'Wait for the last change to be answered.');
        return Promise.resolve(null);
    }
    a.busy = true;
    return Promise.resolve().then(work)
        .catch(err => (step ? refusedOn(step.id, err, step.fallback) : say(failureSaid(err, NO_ANSWER), true)))
        .finally(() => {
            a.busy = false;
            if (!a.going) readAccounts();
        });
}

/** Ask for the service's address, and send this tab there: its way back this gathering, with the dialog open when begun
 * there, on the step when begun on a card (`step`, changeAccount's). */
export function beginSignIn(path, body, at, step = null) {
    return changeAccount(() => sourcesAsk(path, { ...body, next: signInNext(step ? '' : BEGUN) }).then((answer) => {
        state.gatherAccounts.going = true;
        tell(step, `Opening ${at}'s sign-in...`);
        window.location.assign(answer.url);
    }), step);
}

function remove(account, service) {
    const named = account.account_name || `this ${service.title} account`;
    return askYes(`Remove ${named}? TagPup stops reading its photos, forgets its sign-in, and asks ${service.at} to end `
        + 'its access where it can.', { title: 'Remove connected account', yes: 'Remove' })
        .then((yes) => {
            if (!yes) return null;
            return changeAccount(() => sourcesAsk('/api/connected/remove', { id: account.id }).then((answer) => {
                say(answer.said || (answer.changed ? `${named} is removed.` : `${named} was removed already.`));
            }));
        });
}

// ---- the dialog ----------------------------------------------------------------------------------------------------

function button(text, title, act, primary = false, disabled = false) {
    const made = buildElement('button', { className: `btn btn-sm ${primary ? 'btn-primary' : 'btn-secondary'}`, text, title,
        attrs: { type: 'button', disabled } });
    made.addEventListener('click', () => act());
    return made;
}

const day = instant => (instant ? String(instant).slice(0, 10) : '');

/** Whose account a connection is, as its row says it: a family member's by the name typed at Add account, else the
 * admin's own (no page names a person otherwise). */
const whoseOf = account => (account.for_name ? `${account.for_name}'s account` : 'Your own');

/** The one folder a OneDrive connection scans for every gathering (DECISIONS 2026-12-19, "A ONEDRIVE SOURCE IS AN
 * ACCOUNT AND A FOLDER"): null until chosen on its card, "" its Camera Roll, else the folder by the name the chooser
 * showed. Another folder is the account connected again. */
function folderLine(account) {
    const said = account.folder === null || account.folder === undefined
        ? 'Folder not chosen yet: choose it on its card here'
        : `Scans ${account.folder ? account.folder_name : 'Camera Roll'}`;
    return buildElement('div', { className: 'connected-folder', text: said,
        title: 'Chosen once for this connection; for another folder, add the account again' });
}

function accountRow(account, service, canReturn) {
    const named = account.account_name || 'An account with no name given';
    return buildElement('li', { className: 'connected-account', data: { account: account.id } }, [
        buildElement('div', { className: 'connected-who' }, [buildElement('strong', { text: named }),
            buildElement('span', { className: 'connected-whose', text: ` ${whoseOf(account)}` })]),
        buildElement('div', { className: 'connected-when', text: [`Connected ${day(account.created_at)}`,
            account.last_used_at ? `last used ${day(account.last_used_at)}` : 'not used yet'].join(', ') }),
        service.scansFolder ? folderLine(account) : null,
        buildElement('div', { className: `connected-state connected-${account.status}`, text: STATUS[account.status] || account.status }),
        buildElement('div', { className: 'connected-buttons' }, [
            button('Sign in again', `Opens ${service.at}'s sign-in in this tab for ${named}: sign in as that same account, `
                + 'and you come back here', () => beginSignIn('/api/connected/sign-in-again', { id: account.id }, service.at),
            false, !canReturn),
            button('Remove', `TagPup forgets ${named} and ends its access at ${service.at} where it can`, () => remove(account, service)),
        ]),
    ]);
}

/** Where to set the service's client, when this PC's clients were read and it is not among them. */
function clientMissing(service) {
    const clients = state.gatherAccounts.clients;
    if (!clients || clients[service.id]) return null;
    return buildElement('p', { className: 'gather-problem connected-client', data: { client: service.id } }, [
        `Set the ${service.at} client in `,
        buildElement('a', { text: CLIENTS_SET_IN.where, attrs: { href: pageAddress('workbench', CLIENTS_SET_IN.hash) } }), ' first.']);
}

/** Add account: whose it is (mine, or a family member's typed name), then the service's sign-in. */
function addBox(service, canReturn, missing) {
    const a = state.gatherAccounts;
    const adding = a.adding[service.id] || (a.adding[service.id] = { whose: 'mine', name: '' });
    const choice = (value, text) => {
        const radio = buildElement('input', { attrs: { type: 'radio', name: `connected-whose-${service.id}`, value,
            checked: adding.whose === value } });
        radio.addEventListener('change', () => {
            adding.whose = value;
            drawAccounts();
        });
        return buildElement('label', { className: 'connected-check' }, [radio, text]);
    };
    const family = adding.whose === 'family';
    let name = null;
    if (family) {
        name = buildElement('input', { className: 'connected-whose-name', attrs: { type: 'text', autocomplete: 'off',
            'aria-label': 'The family member\'s name', placeholder: 'Their name' } });
        name.value = adding.name;
        name.addEventListener('input', () => { adding.name = name.value; });
    }
    const go = () => beginSignIn('/api/connected/start', family ? { service: service.id, for_name: adding.name }
        : { service: service.id }, service.at);
    return buildElement('div', { className: 'connected-add' }, [choice('mine', 'Mine'), choice('family', 'A family member\'s'), name,
        button('Add account', `Opens ${service.at}'s sign-in in this tab to add another ${service.title} account; you come `
            + 'back to this gathering', go, true, !canReturn || Boolean(missing))]);
}

function serviceBox(service, listed) {
    const accounts = listed.accounts.filter(account => account.service === service.id);
    const missing = clientMissing(service);
    return buildElement('div', { className: 'connected-service', data: { service: service.id } }, [
        buildElement('h3', { text: service.title }),
        accounts.length ? buildElement('ul', { className: 'connected-list' }, accounts.map(each => accountRow(each, service, listed.can_return)))
            : buildElement('p', { className: 'gather-muted', text: `No ${service.title} account yet.` }),
        addBox(service, listed.can_return, missing),
        missing,
    ]);
}

/** The dialog's field that has the focus (a whose choice, a family member's name), as a selector that finds it again in a
 * redraw, with the typed text's selection; null for none. */
function focusedField(services) {
    const at = document.activeElement;
    if (!at || at.tagName !== 'INPUT' || !services.contains(at)) return null;
    const service = at.closest('.connected-service').dataset.service;
    const which = at.type === 'radio' ? `input[value="${at.value}"]` : '.connected-whose-name';
    return { selector: `.connected-service[data-service="${service}"] ${which}`,
        range: at.type === 'text' ? [at.selectionStart, at.selectionEnd] : null };
}

/** The field `kept` (focusedField) given the focus again, its selection as it was. */
function refocus(services, kept) {
    const again = kept && services.querySelector(kept.selector);
    if (!again) return;
    again.focus();
    if (kept.range) again.setSelectionRange(...kept.range);
}

/** The dialog drawn from the last list read: what it says while unread, or the read's failure, said; the field typed in
 * keeps the focus. */
function drawAccounts() {
    const a = state.gatherAccounts;
    if (!a.parts) return;
    const kept = focusedField(a.parts.services);
    const listed = a.listed;
    if (!listed) {
        replaceContent(a.parts.services, buildElement('p', { className: 'gather-muted', text: 'Reading the connected accounts...' }));
    } else if (listed.problem) {
        replaceContent(a.parts.services, buildElement('p', { className: 'gather-problem', attrs: { role: 'alert' }, text: listed.problem }));
    } else {
        replaceContent(a.parts.services,
            listed.can_return ? null : buildElement('p', { className: 'gather-problem connected-no-address', text: listed.no_address }),
            ...SERVICES.map(service => serviceBox(service, listed)));
    }
    refocus(a.parts.services, kept);
}

/** Whose accounts these are (Q3: at this PC, this PC's first admin's; at the private door, the admin signed in). */
function whoseLine() {
    const who = whoIsSignedIn();
    return `${who ? `The accounts ${who.name} connected` : 'The accounts this PC\'s admin connected'}: each admin sees and uses only `
        + 'the accounts they connected.';
}

/** Open Your accounts over the page (the gear's press, Connect another Google account's, a card's Your accounts); open
 * already, a press changes nothing. The list and this PC's clients read again. */
export function openAccounts() {
    const a = state.gatherAccounts;
    if (a.parts) return;
    const status = buildElement('p', { className: 'connected-status', attrs: { role: 'status' } });
    const whose = buildElement('p', { className: 'connected-whose-line', text: whoseLine() });
    const services = buildElement('div', { className: 'connected-services' });
    const close = buildElement('button', { className: 'btn btn-secondary', text: 'Close', attrs: { type: 'button' } });
    const overlay = buildElement('div', { className: 'modal-overlay active accounts-dialog',
        attrs: { role: 'dialog', 'aria-modal': 'true', 'aria-label': 'Your accounts' } }, [
        buildElement('div', { className: 'modal-container' }, [
            buildElement('div', { className: 'modal-header' }, [buildElement('h2', { text: 'Your accounts' })]),
            buildElement('div', { className: 'modal-body' }, [whose, buildElement('p', { className: 'gather-card-text', text: HOW }),
                status, services]),
            buildElement('div', { className: 'modal-footer' }, [close]),
        ]),
    ]);
    close.addEventListener('click', closeAccounts);
    overlay.addEventListener('click', (event) => { if (event.target === overlay) closeAccounts(); });
    overlay.addEventListener('keydown', event => event.stopPropagation());   // no key reaches the page behind
    a.parts = { overlay, whose, status, services };
    a.said = null;
    document.body.append(overlay);
    drawAccounts();
    holdFocus(overlay, { cancel: closeAccounts, focus: close });
    readAccounts();
    readClients();
}

/** Put Your accounts away (Close, Escape, a press beside it, the Select step left): a change still out is answered and the
 * list read after it, with nothing to say it in. */
export function closeAccounts() {
    const a = state.gatherAccounts;
    if (!a.parts) return;
    const { overlay } = a.parts;
    a.parts = null;
    a.said = null;
    overlay.remove();
    releaseFocus(overlay);
}

/** /api/me answered while the dialog is open (opened on the first draw, back from a sign-in): whose accounts, and this
 * PC's clients when it says an admin asks. */
function meAnswered() {
    const a = state.gatherAccounts;
    if (!a.parts) return;
    a.parts.whose.textContent = whoseLine();
    if (a.clients === null) readClients();
}

/** The page shown again as it was left, by the browser's Back from the service's sign-in: the tab is not going any more,
 * and "Opening ...'s sign-in..." is no longer so. */
function shownAgain(event) {
    const a = state.gatherAccounts;
    if (!event.persisted || !a.going) return;
    a.going = false;
    say('');
    if (state.gatherSelect.for) sayStep(state.gatherSelect.for, '');
}

/** The gear, beside the source cards of the Select step: an admin's. */
export function wireGatheringAccounts() {
    document.addEventListener('tagpup:me', meAnswered);
    window.addEventListener('pageshow', shownAgain);
    const gear = buildElement('button', { className: 'btn btn-sm btn-secondary gather-accounts-gear',
        title: 'Your connected accounts: add one, sign one in again, or remove one', attrs: { type: 'button', 'data-needs': 'admin' } });
    withIcon(gear, 'settings', 'Your accounts');
    gear.addEventListener('click', openAccounts);
    gatherSelect.insertBefore(buildElement('div', { className: 'gather-select-bar' }, [gear]), gatherSelectCards);
}
