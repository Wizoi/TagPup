/**
 * Admin, the admin's view of the workbench page (`#admin`; docs/plans/admin-redesign.md): the overview, and four of its
 * five pages. The overview is what needs attention, whatever library or part of the home it is of, each with what to do
 * and the button that does it, then a card a page: its question answered in a few facts, and its tabs. Status is a page
 * of its own (/activity/); People & access, Activity, Settings and Security are here, a module each (admin-people.js,
 * admin-activity.js, admin-settings.js, admin-security.js: `{ id, title, question, mark, tabs, facts }`), shown as the
 * trail, the row of tabs (common/page-tabs.js) and the tab's own view, mounted as it is.
 *
 * A place in it is its address (common/rail.js adminAddress): a tab chosen replaces it, so Back leaves the page, not the
 * tab; a card is a step. An address naming no page or tab there is is replaced by the nearest one. Whatever changes the
 * address, the view is shown again by it (views.js), the view mounted asked first (`leaving`).
 *
 * The overview is one reply (GET /api/activity/overview), asked when it is shown, when the page is looked at again and
 * after an action; each part of it that could not be read says so in its own place, the others drawn. Every word of an
 * item is the server's, put in as text.
 */
import { api } from './common/api.js';
import { buildElement, replaceContent } from './common/dom.js';
import { icon } from './common/icons.js';
import { pageTrail, tabRow } from './common/page-tabs.js';
import { answerOf, askAgain, poller, pollers, SHOWN } from './common/poll.js';
import { STATUS_ADDRESS, STATUS_TABS, adminAddress, adminPlace, showHash } from './common/rail.js';
import { unreadLines } from './activity-parts.js';
import { activityPage } from './admin-activity.js';
import { peoplePage } from './admin-people.js';
import { securityPage } from './admin-security.js';
import { settingsPage } from './admin-settings.js';
import { state } from './state.js';

/** The pages shown here, in the order of their cards, after Status's. */
const PAGES = [peoplePage, activityPage, settingsPage, securityPage];

/** `said` in `words`, or why that part could not be read. */
function read(said, words) {
    return said && said.error ? `Not read: ${said.error}` : words(said);
}

const amount = value => (value === null ? 'not read' : Math.round(value).toLocaleString());

function usedOf({ card, limits }) {
    const near = limits.filter(limit => limit.stands)
        .map(limit => `${limit.words}: ${amount(limit.now)} of ${amount(limit.ceiling)} ${limit.unit || ''}`.trim());
    const gb = mb => (mb / 1024).toFixed(1);
    return [...(card && card.used_mb !== null ? [`${gb(card.used_mb)}${card.total_mb ? ` of ${gb(card.total_mb)}` : ''} GB of the graphics card`] : []),
        ...(near.length ? near : ['nothing near its ceiling'])].join('; ');
}

/** Status's card: its page is /activity/, its tabs that page's (web/activity/tabs.js). */
const statusCard = {
    id: 'status', title: 'Status', question: 'Is it running?', mark: () => icon('status'),
    tabs: STATUS_TABS,
    facts: ({ doors, running, version, resources, next_sync: next }) => [
        ['Addresses', read(doors, ({ listening, set }) => `${listening} of ${set} listening`)],
        ['Running now', read(running, runs => runs.map(run => `${run.job} in ${run.library}`).join(', ') || 'Nothing')],
        ['Version', read(version, ({ running: now, installed }) => `${now || 'run from its code folder'}`
            + `${installed && installed !== now ? `; ${installed} is installed` : ''}`)],
        ['Used', read(resources, usedOf)],
        ['Next sync', read(next, at => at || 'None: this server runs no jobs')],
    ],
};

/** The address of the page `page`, or of its tab `tab`. */
function addressOf(page, tab) {
    if (page === statusCard) return STATUS_ADDRESS + (tab ? `#${tab.id}` : '');
    return adminAddress(page.id, tab ? tab.id : '');
}

// ---- Needs attention -------------------------------------------------------------------------------------------------

/** An action's name in the state: one press of one button of one item. */
const pressOf = (item, action) => `${item.key}|${action.label}`;

/** Send the action, and ask again what waits: the overview, and the count on the rail. One at a time. */
function send(press, action) {
    const a = state.admin;
    Object.assign(a, { confirming: '', sending: press, answer: null });
    drawOverview();
    return api.site.json(action.post, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(action.body),
    }).then((said) => {
        if (!said || said.success === false) return (said && (said.error || said.why)) || 'It was not done.';
        return said.started ? 'Started.' : said.why ? `Asked: ${said.why}.` : 'Done.';
    }, err => `It was not done: ${err.message || err}`).then((text) => {
        Object.assign(a, { sending: '', answer: { press, text } });
        drawOverview();
        return askAgain('overview', 'attention');
    });
}

function button(text, press, does, { primary = false, disabled = false } = {}) {
    const made = buildElement('button', { className: `btn btn-sm ${primary ? 'btn-primary' : 'btn-secondary'}`, text,
                                          attrs: { type: 'button', disabled }, data: { press } });
    made.addEventListener('click', does);
    return made;
}

/** An action: a link to where it is done, or a button that does it, asked first in its place when the server says so. */
function actionOf(item, action) {
    const a = state.admin;
    if (action.address) {
        // One of this page's own places is a step within it: the library the page is of stays.
        const here = action.address.startsWith('/workbench/#') ? action.address.slice('/workbench/'.length) : action.address;
        return [buildElement('a', { className: 'btn btn-sm btn-secondary', text: action.label, attrs: { href: here } })];
    }
    const press = pressOf(item, action);
    const answered = a.answer && a.answer.press === press ? buildElement('span', { className: 'admin-said', text: a.answer.text }) : null;
    const ask = (confirming, focus) => {
        a.confirming = confirming;
        drawOverview(focus);
    };
    if (a.confirming === press) {
        return [buildElement('span', { text: `${action.label}?` }),
            button('Confirm', `${press}|yes`, () => { if (!a.sending) send(press, action); }, { primary: true }),
            button('Cancel', `${press}|no`, () => ask('', press))];
    }
    return [button(action.label, press, () => {
        if (a.sending) return;
        if (action.confirm) ask(press, `${press}|yes`);
        else send(press, action);
    }, { disabled: Boolean(a.sending) }), answered];
}

const SEVERITIES = { urgent: 'Urgent', warning: 'Waiting', info: 'To know' };

function itemRow(item) {
    return buildElement('li', { className: `admin-item admin-${item.severity}`, data: { key: item.key } }, [
        buildElement('div', { className: 'admin-item-text' }, [
            buildElement('h4', {}, [buildElement('span', { className: 'admin-severity', text: SEVERITIES[item.severity] }),
                ' ', buildElement('span', { text: item.title })]),
            buildElement('p', { className: 'admin-why', text: item.why }),
            item.next ? buildElement('p', { text: item.next }) : null,
        ]),
        buildElement('div', { className: 'admin-item-actions' }, item.actions.flatMap(action => actionOf(item, action))),
    ]);
}


function attentionBlocks(attention) {
    if (attention.error) return unreadLines([{ name: 'What needs attention', error: attention.error }]);
    const { items, stale } = attention;
    return [
        items.length ? buildElement('ul', { className: 'admin-items' }, items.map(itemRow))
            : buildElement('p', { className: 'admin-none', text: stale.length ? 'Nothing needs you in what could be read.' : 'Nothing needs you.' }),
        ...unreadLines(stale.map(({ source, error }) => ({ name: source, error }))),
    ];
}

// ---- The overview ----------------------------------------------------------------------------------------------------

function card(page, said) {
    const facts = said.error ? [['Not read', said.error]] : page.facts(said);
    return buildElement('section', { className: 'admin-card', data: { page: page.id } }, [
        buildElement('h3', {}, [page.mark(), ' ', buildElement('a', { text: page.title, attrs: { href: addressOf(page) } })]),
        buildElement('p', { className: 'admin-question', text: page.question }),
        buildElement('dl', { className: 'admin-facts' }, facts.flatMap(([name, words]) => [
            buildElement('dt', { text: name }), buildElement('dd', { text: words })])),
        buildElement('nav', { className: 'admin-tabs', attrs: { 'aria-label': `${page.title}'s tabs` } }, page.tabs.map(tab =>
            buildElement('a', { text: tab.text, attrs: { href: addressOf(page, tab) } }))),
    ]);
}

/** Draw what was last read, when it is not what is drawn; the focus on the button `focus`, or the one it was on. */
function drawOverview(focus = '') {
    const { parts, said, confirming, sending, answer } = state.admin;
    if (!parts || !said) return;
    const drawn = JSON.stringify([said, confirming, sending, answer]);
    if (drawn === state.admin.drawn) return;
    state.admin.drawn = drawn;
    const held = focus || (parts.attention.contains(document.activeElement) && document.activeElement.dataset.press);
    replaceContent(parts.attention, ...attentionBlocks(said.attention));
    replaceContent(parts.cards, ...[statusCard, ...PAGES].map(page => card(page, said[page.part || page.id])),
        ...unreadLines(said.unread));
    const again = held && [...parts.attention.querySelectorAll('[data-press]')].find(each => each.dataset.press === held);
    if (again) again.focus();
}

const shown = () => Boolean(state.admin.parts && state.admin.parts.box.isConnected);
const overviewPoll = () => pollers.find(each => each.name === 'overview');

function readOverview() {
    if (!shown()) {
        overviewPoll().stop();   // left: asked again when it is shown again
        return Promise.resolve(null);
    }
    return answerOf(api.site.json('/api/activity/overview')).then((said) => {
        if (!said || said.success === false) return said;
        state.admin.said = said;
        drawOverview();
        return said;
    });
}

/** What the overview's line says after each ask: nothing, or that what is shown is from before, and Try again. */
function overviewSaid(nextAt) {
    if (!shown()) return;
    const { status } = state.admin.parts;
    if (!nextAt) {
        replaceContent(status);
        return;
    }
    const again = buildElement('button', { className: 'btn btn-sm btn-secondary', text: 'Try again', attrs: { type: 'button' } });
    again.addEventListener('click', () => askAgain('overview'));
    replaceContent(status, `The server did not answer${state.admin.said ? ': what is shown was read before' : ''}. `, again);
}

function showOverview(main) {
    const status = buildElement('p', { className: 'admin-status', attrs: { role: 'status' } });
    const asking = buildElement('p', { className: 'admin-none', text: 'Asking...' });
    const attention = buildElement('div', { className: 'admin-attention', attrs: { 'aria-live': 'polite' } }, [asking]);
    const cards = buildElement('div', { className: 'admin-cards' });
    const box = buildElement('div', { className: 'admin-page' }, [
        buildElement('h2', { text: 'Admin' }), status,
        buildElement('section', { attrs: { 'aria-labelledby': 'attention-title' } }, [
            buildElement('h3', { id: 'attention-title', text: 'Needs attention' }), attention]),
        cards,
    ]);
    main.append(box);
    Object.assign(state.admin, { parts: { box, status, attention, cards }, drawn: '', confirming: '', answer: null });
    drawOverview();   // what was read last, until the answer asked now
    const poll = overviewPoll();
    if (poll.stopped) poll.start();
    else poll.soon();
}

// ---- A page: its trail, its tabs and the view mounted ------------------------------------------------------------------

function showPage(main, page, tab) {
    const panels = page.tabs.map(({ id, text }) => ({ id, text, panel: buildElement('div', { id: `pane-${id}` }) }));
    const row = tabRow({ label: page.title, tabs: panels, onChoose: (id) => {
        state.admin.tabChosen = true;
        showHash(adminAddress(page.id, id));   // whose hashchange asks the view shown, and shows the tab
    } });
    main.append(pageTrail([{ text: 'Admin', href: adminAddress() }, { text: page.title }]), row.element,
        ...panels.map(({ panel }) => panel));
    row.select(tab.id, { focus: state.admin.tabChosen });   // the keyboard stays on the tab it chose
    state.admin.tabChosen = false;
    state.admin.mounted = tab.view;
    tab.view.show(panels.find(({ id }) => id === tab.id).panel, { count: row.count });
}

/** A place inside a page, no tab of it (a person's page): the trail leads back to the page, and the view names its last
 * step (`named`) once it knows what `query` asks for. */
function showInside(main, page, { view }, query) {
    const trail = buildElement('div');
    const named = text => replaceContent(trail, pageTrail([{ text: 'Admin', href: adminAddress() },
        { text: page.title, href: adminAddress(page.id) }, { text }]));
    const panel = buildElement('div');
    named('');
    main.append(trail, panel);
    state.admin.mounted = view;
    view.show(panel, { query, named });
}

/** The page and tab the address names: null for one there is not. */
function placeNamed() {
    const { page: id, tab, query } = adminPlace(window.location.hash);
    const page = PAGES.find(each => each.id === id) || null;
    const at = places => (places || []).find(each => each.id === tab);
    return { id, page, query, tab: page && at(page.tabs), inside: page && at(page.inside) };
}

function show(main) {
    state.admin.mounted = null;
    const { id, page, tab, inside, query } = placeNamed();
    if (page && tab) showPage(main, page, tab);
    else if (inside) showInside(main, page, inside, query);
    else if (page) showHash(adminAddress(page.id, page.tabs[0].id, query));
    else if (id) showHash(adminAddress());
    else showOverview(main);
}

/** The view mounted is asked before a tab, a page, another view or another library takes its place. */
function leaving(go, stay, why) {
    const { mounted } = state.admin;
    if (!mounted || !mounted.leaving) {
        go();
        return;
    }
    mounted.leaving(go, () => {
        state.admin.tabChosen = false;
        stay();
    }, why);
}

/** The overview's poll, asleep until it is shown. */
export function wireAdmin() {
    poller('overview', readOverview, SHOWN, overviewSaid);
}

export const adminView = {
    title: 'Admin',
    /** The browser tab's words for the place the address names. */
    titleNow: () => (placeNamed().page || adminView).title,
    show,
    leaving,
};
