// The top of an admin page: the trail of where it is (Admin / Status), and its row of tabs. The row is one tab stop:
// the arrow keys, Home and End go along it, the tab they reach is shown, and each tab names the panel it shows
// (role=tabpanel), the others hidden. Where the tab is kept is the page's: Status keeps it in its hash (hashTabs
// below), the workbench in its own address. The look is page-tabs.css's.
import { buildElement, replaceContent } from './dom.js';

/** The trail: `steps` ([{ text, href }]) from the first page to this one, the last the page itself; a step without an
 *  address is words alone. */
export function pageTrail(steps) {
    const last = steps.length - 1;
    return buildElement('nav', { className: 'page-trail', attrs: { 'aria-label': 'Breadcrumb' } }, steps.flatMap((step, at) => [
        at ? buildElement('span', { text: '/', attrs: { 'aria-hidden': 'true' } }) : null,
        step.href && at < last ? buildElement('a', { text: step.text, attrs: { href: step.href } })
            : buildElement('span', { text: step.text, attrs: { 'aria-current': at === last ? 'page' : null } }),
    ]));
}

/**
 * The row of `tabs` ([{ id, text, panel }], `panel` the element it shows), named `label` for a screen reader:
 * { element, select(id, { focus }), count(id, words) }. A click or a key calls `onChoose(id)`; the page answers with
 * select(), which alone changes what is shown. `count` puts a number after a tab's name, '' none.
 */
export function tabRow({ label, tabs, onChoose }) {
    const buttons = tabs.map(({ id, text, panel }) => {
        const button = buildElement('button', { className: 'page-tab', id: `tab-${id}`, text, data: { tab: id },
                                                attrs: { type: 'button', role: 'tab', 'aria-controls': panel.id } });
        panel.setAttribute('role', 'tabpanel');
        panel.setAttribute('aria-labelledby', button.id);
        panel.tabIndex = 0;
        button.addEventListener('click', () => onChoose(id));
        return button;
    });
    const element = buildElement('div', { className: 'page-tabs', attrs: { role: 'tablist', 'aria-label': label } }, buttons);
    element.addEventListener('keydown', event => {
        const from = buttons.indexOf(event.target);
        const to = { ArrowRight: from + 1, ArrowLeft: from - 1, Home: 0, End: buttons.length - 1 }[event.key];
        if (from < 0 || to === undefined || event.ctrlKey || event.altKey || event.metaKey) return;
        event.preventDefault();
        const reached = (to + buttons.length) % buttons.length;
        buttons[reached].focus();
        onChoose(tabs[reached].id);
    });
    const select = (chosen, { focus = false } = {}) => tabs.forEach(({ id, panel }, at) => {
        const shown = id === chosen;
        buttons[at].setAttribute('aria-selected', String(shown));
        buttons[at].tabIndex = shown ? 0 : -1;
        panel.hidden = !shown;
        if (shown && focus) buttons[at].focus();
    });
    const count = (id, words) => {
        const at = tabs.findIndex(tab => tab.id === id);
        replaceContent(buttons[at], tabs[at].text, words ? buildElement('span', { className: 'page-tab-count', text: words }) : '');
    };
    return { element, select, count };
}

/**
 * A row of tabs kept in the page's hash: { element, show(id, { focus }) }. A tab chosen replaces the address, so Back leaves
 * the page rather than walking its tabs. `moved` sends an old hash to the tab holding its thing now. A page without a
 * hash shows the first tab, its address left alone; so does a hash it does not know, the address replaced. `onShow(id)` is told each tab as it is shown.
 */
export function hashTabs({ label, tabs, moved = {}, onShow }) {
    let shown = null;
    const row = tabRow({ label, tabs, onChoose: id => show(id) });
    const known = id => tabs.some(tab => tab.id === id);

    function show(id, { focus = false } = {}) {
        if (window.location.hash !== `#${id}`) window.history.replaceState(window.history.state, '', `#${id}`);
        turnTo(id, focus);
    }

    function turnTo(id, focus = false) {
        const changed = id !== shown;
        shown = id;
        row.select(id, { focus });
        if (changed) onShow(id);
    }

    function follow() {
        const hash = window.location.hash.slice(1);
        const id = Object.hasOwn(moved, hash) ? moved[hash] : hash;
        if (known(id)) show(id);
        else if (!hash) turnTo(tabs[0].id);
        else show(tabs[0].id);
    }

    window.addEventListener('hashchange', follow);
    follow();
    return { element: row.element, show };
}
