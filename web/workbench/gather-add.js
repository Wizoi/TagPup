/**
 * Add source, on a gathering open and not finished in the Gather view (gather.js; docs/plans/event-gathering.md, N1, with
 * G3's buttons and O2's panel): Google Photos, OneDrive, Google Takeout (this PC only: its parts are this PC's paths) and
 * the guest drop link (gather-drop.js), over the routes of docs/SPEC_TAGPUP_GUI.md (`/api/gather/...`, `/api/connected`).
 *
 * Google Photos: one of the connected Google accounts, then POST /api/gather/google/session; its `picker_uri` opens in a
 * tab of its own (opened at the press, so the browser lets it open; a link to press when it is held back), and the fetch
 * starts (POST /api/gather/fetch): the sources say "has not finished picking" until the owner presses Done there. Google's
 * picker is searched by date: the gathering's days are given to type there, with Copy.
 * OneDrive: one of the connected Microsoft accounts, then Photos from these dates (the gathering's window across its
 * Camera Roll: `folder` ''), or Choose a folder... a level at a time (GET /api/gather/onedrive/folders) and Use this
 * folder; POST /api/gather/sources/add, whose fetch the server begins.
 * Takeout: the parts' paths (or the folders they were unpacked into), one a line, and whose export it is.
 * A service with no connected account says so, with the way to Settings, Connected accounts; an account that needs
 * signing in again is offered no button, the same way pointed to. A connection the service turned away meanwhile is
 * answered 409 with `sign_in_again` (never 401: that is TagPup's own sign-out, api.js): its sentence is said with the
 * same way to Settings, and the accounts are read again. The picker opens at its address's `/autoclose`, so Google's tab
 * closes once the picks are done. Google's picks come in only once the person presses Done there, so the page asks
 * Fetch again every `poll_after` seconds while that source waits (its state `waiting`: the fetch said Google has not
 * finished the picks), and stops once it is fetched, done or stopped, the gathering is left or finished, or
 * PICKING_MOST_MS has passed (Google's session lasts no longer). A gathering left before the session is answered closes
 * the tab opened for it.
 *
 * The line said of a source started here ("Fetching the photos of ... from OneDrive", "Reading the Takeout", Google's
 * "Pick your photos") goes once a read of the gathering shows that source done or stopped (its own line under Sources
 * then says how it ended), unless something else was said since.
 *
 * Drawn once a gathering is opened, not at each read of it (it is read every few seconds while fetched), so a folder
 * browsed or a link made stays. One request at a time; a press while one is out is told to wait. A reply for another
 * gathering (one opened meanwhile) or a browse read asked before the last is dropped: each read keeps its panel.
 */
import { api, failureSaid } from './common/api.js';
import { buildElement, replaceContent } from './common/dom.js';
import { can } from './common/me.js';
import { copyRow } from './common/share-sheet.js';
import { drawDrop } from './gather-drop.js';
import { state } from './state.js';

const CHOICES = Object.freeze([['google', 'Google Photos'], ['onedrive', 'OneDrive'], ['takeout', 'Google Takeout'], ['drop', 'Guest drop link']]);
const SERVICE_OF = Object.freeze({ google: 'google', onedrive: 'microsoft' });
const SETTINGS = '#settings';
/** How long the page keeps asking for Google's picks: a picking session lasts about this long. */
export const PICKING_MOST_MS = 30 * 60 * 1000;

/** api.answered, and a connection to sign in again (409 `sign_in_again`) marked `signIn` on the rejection. */
function answered(res) {
    const plain = () => api.answered(res, 'The server did not answer.');
    if (res.status !== 409) return plain();
    return res.clone().json().then(body => {
        if (!body || !body.sign_in_again) return plain();
        const failure = new Error(body.error || 'This account needs signing in again.');
        failure.said = true;
        failure.signIn = true;
        throw failure;
    }, plain);
}

function send(path, body) {
    return api.fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
        .then(answered);
}

function button(text, onClick, className = 'btn btn-secondary') {
    const made = buildElement('button', { className, text, attrs: { type: 'button' } });
    made.addEventListener('click', onClick);
    return made;
}

/** The panel still shown for its gathering: a reply for another is dropped. */
const current = panel => state.gather.adding === panel && state.gather.parts && state.gather.id === panel.gathering;

/** Say `text` on the panel's own line. */
function sayAdding(panel, text, problem = false) {
    if (!current(panel)) return;
    panel.parts.said.textContent = text;
    panel.parts.said.classList.toggle('gather-problem', problem);
}

/**
 * Say `text` of the source the panel just started: `source`, `account` its account id, `folder` OneDrive's place ('' its
 * dates), `since` the instant its start was written (the reply's `source.updated_at`; '' when the reply has none), so a
 * read of the source as it ended before this start does not end the line.
 */
function sayStarted(panel, text, source, account, folder = null, since = '') {
    sayAdding(panel, text);
    panel.started = { text, source, account, folder, since: since || '' };
}

/** The started source's line goes once `gathering` shows it done or stopped, unless the line says something else now. */
function settleStarted(panel, gathering) {
    const started = panel.started;
    if (!started || !current(panel) || !gathering) return;
    const now = (gathering.added || []).find(each => each.source === started.source && each.account_id === started.account
        && (started.folder === null || (each.folder || '') === started.folder));
    if (!now || (now.state !== 'done' && now.state !== 'stopped') || (now.updated_at || '') < started.since) return;
    panel.started = null;
    if (panel.parts.said.textContent === started.text) sayAdding(panel, '');
}

/** Run `work` (a promise maker) as the panel's one request: a press while one is out is told to wait. */
function oneAtATime(panel, work) {
    if (panel.busy) {
        sayAdding(panel, 'Wait for the last request to be answered.', true);
        return;
    }
    panel.busy = true;
    Promise.resolve().then(work).finally(() => { panel.busy = false; });
}

/** The gathering's days as Google's picker is searched: "Jul 12 2026", or "Jul 12 2026 to Jul 14 2026". */
export function daysSaid(gathering) {
    const day = at => new Date(at).toLocaleDateString('en-US', { timeZone: gathering.zone, month: 'short', day: 'numeric', year: 'numeric' })
        .replace(',', '');
    const first = day(Date.parse(gathering.window_start));
    const last = day(Math.max(Date.parse(gathering.window_start), Date.parse(gathering.window_end) - 1000));
    return first === last ? first : `${first} to ${last}`;
}

const toSettings = () => buildElement('a', { text: 'Settings, Connected accounts', attrs: { href: SETTINGS } });

/** A request of the panel refused: the server's sentence; one to sign in again also points to Settings and reads the accounts again. */
function refused(panel, err, fallback) {
    sayAdding(panel, failureSaid(err, fallback), true);
    if (!err || !err.signIn || !current(panel)) return null;
    replaceContent(panel.parts.after, buildElement('p', {}, ['Sign the account in again in ', toSettings(), '.']));
    return readAccounts(panel).then(() => {
        if (current(panel)) replaceContent(panel.parts.after, buildElement('p', {}, ['Sign the account in again in ', toSettings(), '.']));
    });
}

/** A connected account as the owner reads it. */
const accountSaid = each => `${each.account_name}${each.for_name ? ` (${each.for_name})` : ''}`
    + `${each.status === 'needs_sign_in' ? ': needs signing in again' : ''}`;

/** The accounts of the choice's service, a select of them, or why there is none; `then(account)` draws what follows. */
function accountPart(panel, choice, then) {
    const listed = panel.accounts;
    if (!listed) return buildElement('p', { className: 'gather-muted', text: 'Reading the connected accounts...' });
    if (listed.problem) return buildElement('p', { className: 'gather-problem', text: listed.problem });
    const service = SERVICE_OF[choice];
    const mine = listed.filter(each => each.service === service);
    const name = choice === 'google' ? 'Google' : 'Microsoft';
    if (!mine.length) {
        return buildElement('p', {}, [`No ${name} account is connected. Connect one in `, toSettings(), ', then come back here.']);
    }
    const picked = mine.find(each => each.id === panel.account[choice]) || mine[0];
    panel.account[choice] = picked.id;
    const select = buildElement('select', { className: 'gather-select', attrs: { 'aria-label': `${name} account` } },
        mine.map(each => buildElement('option', { text: accountSaid(each), attrs: { value: each.id } })));
    select.value = String(picked.id);
    select.addEventListener('change', () => {
        panel.account[choice] = Number(select.value);
        panel.browse = null;
        drawChoice(panel);
    });
    const follows = picked.status === 'needs_sign_in'
        ? buildElement('p', { className: 'gather-problem' }, ['This account needs signing in again: sign in again in ', toSettings(), '.'])
        : then(picked);
    return buildElement('div', {}, [buildElement('label', { className: 'gather-field' }, [buildElement('span', { text: 'Account' }), select]), follows]);
}

/** Google: a picking session for the account, its picker in a tab of its own, then the fetch. */
function pickFromGoogle(panel, account) {
    if (panel.busy) {
        sayAdding(panel, 'Wait for the last request to be answered.', true);
        return;
    }
    const tab = window.open('', '_blank');
    if (tab) tab.opener = null;
    oneAtATime(panel, () => send('/api/gather/google/session', { gathering: panel.gathering, account: account.id })
        .then(({ picker_uri: picker, poll_after: every, source }) => {
            if (!current(panel)) {
                if (tab) tab.close();
                return null;
            }
            const uri = `${picker.replace(/\/$/, '')}/autoclose`;
            if (tab) tab.location.href = uri;
            replaceContent(panel.parts.after, tab ? null : buildElement('p', {}, ['The browser held the tab back: ',
                buildElement('a', { text: "open Google's picker", attrs: { href: uri, target: '_blank', rel: 'noopener' } }), '.']));
            sayStarted(panel, "Pick your photos in Google's tab and press Done. They come in here by themselves.", 'google_picker', account.id,
                null, source && source.updated_at);
            return askForPicks(panel, Date.now() + PICKING_MOST_MS, Math.max(1, every || 5) * 1000);
        }, err => {
            if (tab) tab.close();
            return refused(panel, err, "The server did not answer: Google's picker was not opened.");
        }));
}

/**
 * The gathering's one poller for Google's picks, shared by every press: it asks `/api/gather/fetch` (one fetch serves every
 * source), reads the gathering, and asks again after `wait` ms while any google_picker source is `waiting` (Google has not
 * finished the picks) or `fetching` (the job marks it so before it asks Google, and puts it back to waiting), the panel is
 * shown, the gathering not finished and the latest press's `until` not passed. A press while it asks only moves `until`.
 */
function askForPicks(panel, until, wait) {
    panel.pickUntil = Math.max(panel.pickUntil, until);
    panel.pickWait = wait;
    if (panel.asking) {
        panel.again = true;   // a press while it asks: its source may not be in the read under way
        return Promise.resolve();
    }
    clearTimeout(panel.picking);
    panel.asking = true;
    return send('/api/gather/fetch', { id: panel.gathering }).then(() => panel.hooks.reread()).then(() => {
        panel.asking = false;
        if (panel.again && current(panel)) {
            panel.again = false;
            return askForPicks(panel, 0, panel.pickWait);
        }
        const shown = state.gather.gathering;
        if (!current(panel) || !shown || shown.finished_at) return;
        const going = (shown.added || []).some(each => each.source === 'google_picker' && (each.state === 'waiting' || each.state === 'fetching'));
        if (!going) return;
        if (Date.now() + panel.pickWait > panel.pickUntil) {
            sayAdding(panel, "Google's picking time ran out: press Pick in Google Photos to pick again.", true);
            return;
        }
        panel.picking = setTimeout(() => {
            if (current(panel)) askForPicks(panel, 0, panel.pickWait);
        }, panel.pickWait);
    }, err => {
        panel.asking = false;
        sayAdding(panel, failureSaid(err, 'The fetch did not start: press Fetch again once you have picked.'), true);
    });
}

function googlePart(panel, account) {
    const days = daysSaid(state.gather.gathering);
    return buildElement('div', {}, [
        buildElement('p', {}, ["In Google's picker, search for: ", buildElement('strong', { text: days })]),
        copyRow(days, { label: "What to search for in Google's picker", noun: 'search', tell: text => sayAdding(panel, text) }),
        buildElement('div', { className: 'gather-toolbar' }, [button('Pick in Google Photos', () => pickFromGoogle(panel, account), 'btn btn-primary')]),
    ]);
}

/** Switch OneDrive on for the account: the window's photos (`folder` '') or a folder's, by its item id. */
function addOneDrive(panel, account, folder, said, folderName = '') {
    oneAtATime(panel, () => send('/api/gather/sources/add', { id: panel.gathering, source: 'onedrive', account: account.id, folder,
        folder_name: folderName.slice(0, 255) })
        .then(reply => {
            sayStarted(panel, `Fetching ${said} from OneDrive (${account.account_name}).`, 'onedrive', account.id, folder,
                reply && reply.source && reply.source.updated_at);
            panel.hooks.reread();
        }, err => refused(panel, err, 'The server did not answer: OneDrive was not added.')));
}

/** Read the OneDrive folder `folder` ('' the top) of the account, drawn when it is still the last asked. */
function browseTo(panel, account, folder) {
    const read = ++panel.browseReads;
    sayAdding(panel, 'Reading the folder...');
    return api.fetch(`/api/gather/onedrive/folders?account=${account.id}&folder=${encodeURIComponent(folder)}`)
        .then(answered)
        .then(reply => {
            if (!current(panel) || read !== panel.browseReads) return;
            panel.browse = reply;
            sayAdding(panel, '');
            drawChoice(panel);
        }, err => {
            if (current(panel) && read === panel.browseReads) refused(panel, err, 'The folder could not be read.');
        });
}

/** An event's gathering (it has a folder) takes a chosen OneDrive folder's photos near its dates only; a backfill's takes the whole folder. */
const onEvent = () => Boolean(state.gather.gathering.folder);

function browsePart(panel, account) {
    const shown = panel.browse;
    if (!shown) return buildElement('p', { className: 'gather-muted', text: 'Reading the folder...' });
    const here = shown.folder;
    return buildElement('div', { className: 'gather-browse' }, [
        buildElement('p', {}, [buildElement('strong', { text: here.path || here.name || 'OneDrive' }),
            onEvent() ? ` holds ${shown.photos.toLocaleString()} photos and videos; only the photos near ${daysSaid(state.gather.gathering)} will come.`
                : ` holds ${shown.photos.toLocaleString()} photos and videos.`]),
        buildElement('div', { className: 'gather-toolbar' }, [
            shown.parent !== null ? button('Up', () => browseTo(panel, account, shown.parent)) : null,
            button('Use this folder', () => addOneDrive(panel, account, here.id,
                `the photos of ${here.name || 'the folder'}${onEvent() ? ` near ${daysSaid(state.gather.gathering)}` : ''}`, here.name || ''), 'btn btn-primary'),
        ]),
        shown.more ? buildElement('p', { className: 'gather-muted', text: `Showing the first ${shown.folders.length.toLocaleString()} folders.` }) : null,
        shown.folders.length ? buildElement('ul', { className: 'gather-browse-folders' }, shown.folders.map(each =>
            buildElement('li', {}, [button(`${each.name} (${each.child_count.toLocaleString()})`, () => browseTo(panel, account, each.id), 'btn btn-link')])))
            : buildElement('p', { className: 'gather-muted', text: 'No folder in it.' }),
    ]);
}

function oneDrivePart(panel, account) {
    const days = daysSaid(state.gather.gathering);
    if (panel.browsing) {
        return buildElement('div', {}, [button('Back to the dates', () => {
            panel.browsing = false;
            panel.browseReads += 1;
            drawChoice(panel);
        }), browsePart(panel, account)]);
    }
    return buildElement('div', {}, [
        buildElement('div', { className: 'gather-toolbar' }, [
            button(`Photos from these dates (${days})`, () => addOneDrive(panel, account, '', `the photos of ${days}`), 'btn btn-primary'),
            button('Choose a folder...', () => {
                panel.browsing = true;
                panel.browse = null;
                drawChoice(panel);
                browseTo(panel, account, '');
            }),
        ]),
        buildElement('p', { className: 'gather-muted', text: "From these dates reads the account's Camera Roll; choose a folder for one shared with you." }),
    ]);
}

function takeoutPart(panel) {
    if (!can('this-pc')) return buildElement('p', { className: 'gather-muted', text: "A Takeout is added at this PC: its parts are this PC's files." });
    const parts = buildElement('textarea', { className: 'gather-takeout-parts', attrs: { rows: 3, 'aria-label': 'Takeout parts',
        placeholder: 'D:\\Photos\\takeout-001.zip' } });
    const name = buildElement('input', { attrs: { type: 'text', 'aria-label': 'Whose export', placeholder: 'Whose export it is' } });
    const browse = button('Browse...', () => api.json('/api/browse-folder', { method: 'POST' }).then(data => {
        if (data && data.path) parts.value = `${parts.value.trim()}\n${data.path}`.trim();
    }, err => sayAdding(panel, failureSaid(err, 'The folder picker did not open.'), true)));
    const add = button('Add Takeout', () => {
        const paths = parts.value.split('\n').map(each => each.trim()).filter(Boolean);
        if (!paths.length) {
            sayAdding(panel, "Give the Takeout's parts, one a line.", true);
            return;
        }
        oneAtATime(panel, () => send('/api/gather/sources/takeout', { id: panel.gathering, parts: paths, name: name.value.trim() })
            .then(reply => {
                sayStarted(panel, `Reading the Takeout: ${paths.length.toLocaleString()} parts.`, 'takeout', 0, null,
                    reply && reply.source && reply.source.updated_at);
                panel.hooks.reread();
            }, err => sayAdding(panel, failureSaid(err, 'The server did not answer: the Takeout was not added.'), true)));
    }, 'btn btn-primary');
    return buildElement('div', {}, [
        buildElement('p', { className: 'gather-muted', text: "The Takeout's .zip or .tgz parts, or the folders they were unpacked into, one a line." }),
        parts, buildElement('div', { className: 'gather-toolbar' }, [browse, name, add]),
    ]);
}

/** Draw the choice shown. */
function drawChoice(panel) {
    if (!current(panel)) return;
    const choice = panel.choice;
    for (const tab of panel.parts.tabs) tab.setAttribute('aria-pressed', String(tab.dataset.choice === choice));
    replaceContent(panel.parts.after);
    let body;
    if (choice === 'google') body = accountPart(panel, 'google', account => googlePart(panel, account));
    else if (choice === 'onedrive') body = accountPart(panel, 'onedrive', account => oneDrivePart(panel, account));
    else if (choice === 'takeout') body = takeoutPart(panel);
    else body = drawDrop(panel, { say: sayAdding, once: oneAtATime });
    replaceContent(panel.parts.body, body);
}

/** Read the connected accounts, drawn when the panel is still shown. */
function readAccounts(panel) {
    return api.fetch('/api/connected').then(res => api.answered(res, 'The server did not answer.')).then(({ accounts }) => {
        panel.accounts = accounts;
    }, err => {
        panel.accounts = { problem: failureSaid(err, 'The connected accounts could not be read.') };
    }).then(() => drawChoice(panel));
}

/**
 * Draw Add source into `container` for the gathering shown, once a gathering is opened; nothing on one finished.
 * `hooks`: gather.js's (`reread`).
 */
export function drawAdding(container, hooks) {
    const g = state.gather;
    if (!container || !g.gathering) return;
    if (g.gathering.finished_at) {
        g.adding = null;
        replaceContent(container);
        return;
    }
    if (g.adding && g.adding.gathering === g.id && container.firstChild) {
        settleStarted(g.adding, g.gathering);
        return;
    }
    const panel = { gathering: g.id, hooks, choice: 'google', accounts: null, account: {}, busy: false, picking: null, pickUntil: 0, pickWait: 5000, asking: false, again: false, browsing: false,
        browse: null, browseReads: 0, started: null, drop: { asked: false, read: false, link: null, made: null, problem: '', body: null }, parts: null };
    g.adding = panel;
    const tabs = CHOICES.map(([choice, text]) => {
        const tab = button(text, () => {
            panel.choice = choice;
            drawChoice(panel);
        });
        tab.dataset.choice = choice;
        return tab;
    });
    panel.parts = { tabs, body: buildElement('div', { className: 'gather-add-body' }), after: buildElement('div'),
        said: buildElement('p', { className: 'gather-add-said', attrs: { role: 'status' } }) };
    replaceContent(container, buildElement('section', { className: 'gather-add', attrs: { 'aria-label': 'Add source' } }, [
        buildElement('h3', { text: 'Add source' }),
        buildElement('div', { className: 'gather-toolbar gather-add-choices' }, tabs),
        panel.parts.body, panel.parts.after, panel.parts.said,
    ]));
    drawChoice(panel);
    readAccounts(panel);
}
