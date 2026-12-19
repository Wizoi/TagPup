/**
 * The Select step's Google Photos card on the TagPup page (docs/plans/gather-redesign.md, V3; ported from
 * the workbench's Add source, whose page is gone: V4). Look in Google Photos asks POST /api/gather/google/session for the chosen account and opens
 * its `picker_uri` at `/autoclose` in ONE window of its own, named, so a second press reuses it and no blank tab or popup
 * is left behind: opened at the press (a browser lets a window open only then), closed again when the session is refused
 * or the gathering is left before it is answered. Google's search does not take a range of dates (#5062): the card says
 * to browse to the gathering's days instead.
 *
 * The picks come in only once the owner presses Done there, so the step's one poller asks POST /api/gather/fetch for each
 * Google account pressed every `poll_after` seconds while its source waits or is fetched, reading the gathering after each,
 * and stops once none waits, the gathering is left or ended, PICKING_MOST_MS has passed (Google's session lasts no longer),
 * or the window was closed with nothing picked (CLOSED_ASKS asks after it closed, the source still waiting); stopped, it
 * draws the step, so a OneDrive source still fetched is read again by the step's own 4 s read. The poller
 * never sends `again`: only the owner's own press does (DECISIONS 2026-12-18); a Google source starts over by a new pick.
 */
import { buildElement } from './common/dom.js';
import { failureSaid } from './common/api.js';
import { state } from './state.js';
import { upper } from './hooks.js';
import { reread } from './gathering-decide.js';
import { accountChoice, cardButton, pressOnce, refusedOn, sayStep, sourceCard, sourcesAsk, stillShown } from './gathering-sources.js';

/** How long the page asks for Google's picks: a picking session lasts about this long. */
export const PICKING_MOST_MS = 30 * 60 * 1000;
/** The window's name: one window for Google's picker, whichever press opened it. */
export const PICKER_WINDOW = 'tagpup-google-picker';
/** Asks made after the window was seen closed before a source still waiting is said closed with nothing picked. */
const CLOSED_ASKS = 2;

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
    return Promise.all([...p.accounts].map(account => sourcesAsk('/api/gather/fetch', { id, source: 'google_picker', account, folder: '' })))
        .then(() => reread()).then(() => {
            p.asking = false;
            if (sel.picks !== p || !stillShown(id)) return null;
            if (p.again) {
                p.again = false;
                return pickRound(id);
            }
            const g = state.gatherHead.shown;
            const mine = ((g && g.open && g.id === id && g.added) || []).filter(each => each.source === 'google_picker' && p.accounts.has(each.account_id));
            const waiting = mine.some(each => each.state === 'waiting');
            if (!waiting && !mine.some(each => each.state === 'fetching')) stopPicks(p);
            else if (waiting && sel.window && sel.window.closed && ++p.closed > CLOSED_ASKS) {
                sayStep(id, "Google's window was closed with nothing picked: press Look in Google Photos to pick.", true);
                stopPicks(p);
            } else if (Date.now() + p.wait > p.until) {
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

/** Look in Google Photos: a session for the account, its picker in the one window, then the poller. */
function lookInGoogle(g, account) {
    const sel = state.gatherSelect;
    if (sel.out.has('google')) return Promise.resolve();
    const opened = window.open('', PICKER_WINDOW, 'popup,width=1000,height=760');
    try {
        if (opened) opened.opener = null;
    } catch (_) { /* the window shows Google's page already: it is not ours to reach */ }
    sel.held = '';
    return pressOnce(g.id, 'google', () => sourcesAsk('/api/gather/google/session', { gathering: g.id, account: account.id })
        .then(({ picker_uri: picker, poll_after: every }) => {
            if (!stillShown(g.id)) {
                if (opened) opened.close();
                return;
            }
            const uri = `${picker.replace(/\/$/, '')}/autoclose`;
            if (opened) opened.location.href = uri;
            else sel.held = uri;
            sel.window = opened;
            sayStep(g.id, "Pick your photos in Google's window and press Done there: it closes, and they come in here.");
            const p = sel.picks || { accounts: new Set(), until: 0, wait: 5000, timer: null, asking: false, again: false, closed: 0 };
            sel.picks = p;
            p.accounts.add(account.id);
            p.until = Math.max(p.until, Date.now() + PICKING_MOST_MS);
            p.wait = Math.max(1, every || 5) * 1000;
            p.closed = 0;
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
    return `Brought in ${source.fetched.toLocaleString()}${source.seen ? `, ${source.seen.toLocaleString()} sent before` : ''}`;
}

/** The Google Photos card of the gathering `g`. */
export function googleCard(g) {
    const sel = state.gatherSelect;
    const [account, parts] = accountChoice('google');
    const source = account && (g.added || []).find(each => each.source === 'google_picker' && each.account_id === account.id);
    const body = [...parts];
    if (account) {
        body.push(buildElement('p', { className: 'gather-card-text', text: "Opens Google's own window. Google's search does not take a range of "
            + `dates: browse to ${pickerDays(g)} there and pick the photos, then press Done. The window closes and they come in here.` }),
        buildElement('div', { className: 'gather-card-buttons' }, [cardButton(source ? 'Pick more in Google Photos' : 'Look in Google Photos',
            () => lookInGoogle(g, account), { primary: true, disabled: sel.out.has('google') })]));
        if (sel.held) {
            body.push(buildElement('p', {}, ['The browser held the window back: ',
                buildElement('a', { text: "open Google's picker", attrs: { href: sel.held, target: PICKER_WINDOW, rel: 'noopener' } }), '.']));
        }
    }
    return sourceCard('google', 'google-photos.svg', 'Google Photos', googleLine(source), body, Boolean(source && source.state === 'done'));
}
