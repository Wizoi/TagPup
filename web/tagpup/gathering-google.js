/**
 * The Select step's Google Photos cards on the TagPup page (docs/plans/gather-redesign.md, V3 and W3b; DECISIONS 2026-12-19,
 * "GOOGLE PHOTOS SOURCES ARE PER ACCOUNT"): one card per connected Google account (GET /api/connected), each naming its
 * account, with its own Look in / Pick more and the line of its own source, the source row of (gathering, account). A
 * source whose account is no longer connected keeps its card with what it brought in and no verb; one that needs signing in
 * again says so. Connect another Google account opens Settings, Connected accounts in a window of its own (the connect flow
 * as it is, whose account it is chosen there); the step reads the accounts again when the page has the focus back, so the
 * new account's card shows with no reload.
 *
 * Look in Google Photos asks POST /api/gather/google/session for the card's account and opens its `picker_uri` at
 * `/autoclose` in the account's own window, named (pickerWindow), so a second press on that card reuses it, a picker of
 * another account still open stays as it is, and no blank tab or popup is left behind: opened at the press (a browser
 * lets a window open only then), closed again when the session is refused or the gathering is left before it is
 * answered. A press out is one per account (`google|<id>`), so rapid presses start each account's session once. Google's
 * search does not take a range of dates (#5062): the card says to browse to the gathering's days instead.
 *
 * The picks come in only once the owner presses Done there, so the step's one poller asks POST /api/gather/fetch for each
 * Google account pressed every `poll_after` seconds while its source waits or is fetched, reading the gathering after each.
 * An account leaves the poller once its source is neither waiting nor fetched, its window was closed with nothing picked
 * (CLOSED_ASKS asks after it closed, the source still waiting, said), or its ask was refused: said on its own card, naming
 * the account and the press that picks again (an account to sign in again: its status line alone says so), until that card
 * is pressed again (`refused`); the poller stops once no account is left, the
 * gathering is left or ended, or PICKING_MOST_MS has passed (Google's session lasts no longer); stopped, it draws the step,
 * so a OneDrive source still fetched is read again by the step's own 4 s read. The poller never sends `again`: only the
 * owner's own press does (DECISIONS 2026-12-18); a Google source starts over by a new pick.
 */
import { buildElement } from './common/dom.js';
import { failureSaid } from './common/api.js';
import { state } from './state.js';
import { upper } from './hooks.js';
import { reread } from './gathering-decide.js';
import { accountSaid, broughtLine, cardButton, connectedOf, goneNote, goneSources, pressOnce, refusedOn, sayStep, sourceCard, sourcesAsk, stillShown,
    toSettings } from './gathering-sources.js';

/** How long the page asks for Google's picks: a picking session lasts about this long. */
export const PICKING_MOST_MS = 30 * 60 * 1000;
/** The window of the account `id`'s picker: one an account, whichever press on its card opened it. */
export const pickerWindow = id => `tagpup-google-picker-${id}`;
/** The window Connect another Google account opens Settings, Connected accounts in. */
export const CONNECT_WINDOW = 'tagpup-connect';
/** Asks made after the window was seen closed before a source still waiting is said closed with nothing picked. */
const CLOSED_ASKS = 2;

/** The one press out of the account `id`'s card. */
const pressKey = id => `google|${id}`;

/** The connected account `id`, as the step read it last; undefined when it is not among them. */
function accountOf(id) {
    const listed = state.gatherSelect.accounts;
    return Array.isArray(listed) ? listed.find(each => each.id === id) : undefined;
}

/** The gathering's days as the owner browses to them in Google's picker: "Jun 14 2026" or "Jun 14 2026 to Jun 15 2026". */
export function pickerDays(g) {
    const day = at => new Date(at).toLocaleDateString('en-US', { timeZone: g.zone, month: 'short', day: 'numeric', year: 'numeric' }).replace(',', '');
    const first = day(Date.parse(g.window_start));
    const last = day(Math.max(Date.parse(g.window_start), Date.parse(g.window_end) - 1000));
    return first === last ? first : `${first} to ${last}`;
}

/** The poller `p` stopped, if it is still the step's: the step drawn, which sets its 4 s read of a source still fetched. */
function stopPicks(p) {
    const sel = state.gatherSelect;
    if (sel.picks !== p) return;
    sel.picks = null;
    upper.drawSelect();
}

/** The accounts of the poller `p` whose source is done, stopped or gone, or whose window was closed with nothing picked,
 * let go of, the last said. */
function letGo(id, p, added) {
    const sel = state.gatherSelect;
    for (const account of [...p.accounts]) {
        const source = added.find(each => each.source === 'google_picker' && each.account_id === account);
        const shut = sel.windows.get(account);
        if (!source || (source.state !== 'waiting' && source.state !== 'fetching')) p.accounts.delete(account);
        else if (source.state === 'waiting' && shut && shut.closed) {
            p.closed.set(account, (p.closed.get(account) || 0) + 1);
            if (p.closed.get(account) <= CLOSED_ASKS) continue;
            const named = accountOf(account);
            sayStep(id, `Google's window was closed with nothing picked${named ? ` for ${accountSaid(named)}` : ''}: press Look in Google Photos to pick.`, true);
            p.accounts.delete(account);
        }
    }
}

/** The account `account`'s ask for its picks refused, while the gathering `id` is shown: kept for its card to say (the
 * server's sentence, or the fallback's). The ask (POST /api/gather/fetch) never answers sign_in_again: an account Google
 * turns away is marked so by its fetch or session, and its card's status line says it. */
function refusedFor(id, account, err) {
    if (!stillShown(id)) return;
    state.gatherSelect.refused.set(account, { said: failureSaid(err, 'The server did not answer.') });
}

/** One round of the poller for the gathering `id`: each account pressed asked, the gathering read, the next round set. */
function pickRound(id) {
    const sel = state.gatherSelect;
    const p = sel.picks;
    if (!p || !stillShown(id)) return Promise.resolve();
    if (p.asking) {
        p.again = true;   // a press while it asks: its source may not be in the read under way
        return Promise.resolve();
    }
    clearTimeout(p.timer);
    p.asking = true;
    return Promise.all([...p.accounts].map(account => sourcesAsk('/api/gather/fetch', { id, source: 'google_picker', account, folder: '' })
        .catch((err) => {   // one account's refused ask lets that account go, said on its own card: the others are polled on
            p.accounts.delete(account);
            refusedFor(id, account, err);
        })))
        .then(() => reread()).then(() => {
            p.asking = false;
            if (sel.picks !== p || !stillShown(id)) return null;
            if (p.again) {
                p.again = false;
                return pickRound(id);
            }
            const g = state.gatherHead.shown;
            letGo(id, p, (g && g.open && g.id === id && g.added) || []);
            if (!p.accounts.size) stopPicks(p);
            else if (Date.now() + p.wait > p.until) {
                sayStep(id, "Google's picking time ran out: press Look in Google Photos to pick again.", true);
                stopPicks(p);
            } else p.timer = setTimeout(() => pickRound(id), p.wait);
            return null;
        }, (err) => {
            p.asking = false;
            sayStep(id, failureSaid(err, 'The picks were not asked for: press Look in Google Photos once you have picked.'), true);
            stopPicks(p);
        });
}

/** Look in Google Photos: a session for the card's account, its picker in that account's window, then the poller. */
function lookInGoogle(g, account) {
    const sel = state.gatherSelect;
    const key = pressKey(account.id);
    if (sel.out.has(key)) return Promise.resolve();
    const opened = window.open('', pickerWindow(account.id), 'popup,width=1000,height=760');
    try {
        if (opened) opened.opener = null;
    } catch (_) { /* the window shows Google's page already: it is not ours to reach */ }
    sel.held.delete(account.id);
    sel.refused.delete(account.id);
    return pressOnce(g.id, key, () => sourcesAsk('/api/gather/google/session', { gathering: g.id, account: account.id })
        .then(({ picker_uri: picker, poll_after: every }) => {
            if (!stillShown(g.id)) {
                if (opened) opened.close();
                return;
            }
            const uri = `${picker.replace(/\/$/, '')}/autoclose`;
            if (opened) opened.location.href = uri;
            else sel.held.set(account.id, uri);
            sel.windows.set(account.id, opened);
            sayStep(g.id, "Pick your photos in Google's window and press Done there: it closes, and they come in here.");
            const p = sel.picks || { accounts: new Set(), closed: new Map(), until: 0, wait: 5000, timer: null, asking: false, again: false };
            sel.picks = p;
            p.accounts.add(account.id);
            p.closed.set(account.id, 0);
            p.until = Math.max(p.until, Date.now() + PICKING_MOST_MS);
            p.wait = Math.max(1, every || 5) * 1000;
            pickRound(g.id);
        }, (err) => {
            if (opened) opened.close();
            refusedOn(g.id, err, "The server did not answer: Google's picker was not opened.");
        }));
}

/** What the account's Google source holds, said for the card's line. */
function googleLine(source) {
    if (!source) return 'Not looked in yet';
    if (source.state === 'waiting') return 'Waiting for your picks';
    if (source.state === 'fetching') return `Bringing in: ${source.fetched.toLocaleString()} so far`;
    if (source.state === 'stopped') return `Stopped${source.said ? `: ${source.said}` : ''}`;
    return broughtLine(source, 'Pick more in Google Photos');
}

/** Connect another Google account: Settings, Connected accounts in a window of its own (an admin's alone). */
function connectLink(g, any) {
    const link = toSettings();
    link.textContent = any ? 'Connect another Google account' : 'Connect a Google account';
    link.className = 'btn btn-sm btn-secondary';
    Object.assign(link, { target: CONNECT_WINDOW, rel: 'noopener', title: 'Opens Settings, Connected accounts in a window of its own: '
        + 'press Add account under Google Photos there. Its card shows here when you come back.' });
    link.dataset.needs = 'admin';
    link.addEventListener('click', () => sayStep(g.id, 'Add the account under Google Photos in the window just opened: its card shows here '
        + 'when you come back to this page.'));
    return buildElement('div', { className: 'gather-card-buttons' }, [link]);
}

/** The card of the account (a connection listed, or null: one no longer connected, or the accounts not read) and its
 * source; `parts` said under its name, `more` at its foot. */
function accountCard(g, account, source, parts, more) {
    const sel = state.gatherSelect;
    const body = [account ? buildElement('p', { className: 'gather-card-account', text: accountSaid(account) }) : null, ...parts];
    const verb = source ? 'Pick more in Google Photos' : 'Look in Google Photos';
    const refused = account && sel.refused.get(account.id);
    const signIn = Boolean(account && account.status === 'needs_sign_in');
    if (refused) {   // an account to sign in again has no verb: the line under it says why, once
        body.push(buildElement('p', { className: 'gather-problem', text: signIn ? `The picks of ${accountSaid(account)} were not asked for.`
            : `${refused.said} The picks of ${accountSaid(account)} were not asked for: press ${verb} to pick again.` }));
    }
    if (signIn) {
        body.push(buildElement('p', { className: 'gather-problem' }, ['This account needs signing in again in ', toSettings(), '.']));
    } else if (account) {
        body.push(buildElement('p', { className: 'gather-card-text', text: "Opens Google's own window. Google's search does not take a range of "
            + `dates: browse to ${pickerDays(g)} there and pick the photos, then press Done. The window closes and they come in here.` }),
        buildElement('div', { className: 'gather-card-buttons' }, [cardButton(verb, () => lookInGoogle(g, account), { primary: true, disabled: sel.out.has(pressKey(account.id)) })]));
        const held = sel.held.get(account.id);
        if (held) {
            body.push(buildElement('p', {}, ['The browser held the window back: ',
                buildElement('a', { text: "open Google's picker", attrs: { href: held, target: pickerWindow(account.id), rel: 'noopener' } }), '.']));
        }
    }
    body.push(...more);
    const card = sourceCard('google', 'google-photos.svg', 'Google Photos', googleLine(source), body, Boolean(source && source.state === 'done'));
    const id = account ? account.id : source && source.account_id;
    if (id) card.dataset.account = String(id);
    if (account) card.setAttribute('aria-label', `Google Photos, ${accountSaid(account)}`);
    return card;
}

/** The Google Photos cards of the gathering `g`: one a connected Google account, one a source whose account is no longer
 * connected, the last with Connect another Google account. */
export function googleCards(g) {
    const [listed, parts] = connectedOf('google');
    const sources = (g.added || []).filter(each => each.source === 'google_picker');
    const accounts = listed || [];
    const gone = goneSources(g, 'google_picker', accounts);
    const cards = [...accounts.map(account => [account, sources.find(each => each.account_id === account.id), []]),
        ...gone.map(source => [null, source, listed ? [goneNote('Google')] : parts.map(part => part.cloneNode(true))])];
    if (!cards.length) cards.push([null, null, listed ? [buildElement('p', { text: 'No Google account is connected.' })] : parts]);
    const last = cards.length - 1;
    return cards.map(([account, source, said], at) => accountCard(g, account, source, said, listed && at === last ? [connectLink(g, accounts.length > 0)] : []));
}
