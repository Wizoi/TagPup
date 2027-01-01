/**
 * The rows of Admin's Settings, and finding one among its three tabs (admin-settings.js; docs/plans/admin-redesign.md,
 * AR13; scenario D21).
 *
 * A row is what a setting is at the left, its value at the right (`settingRow`). Each tab says the rows it has
 * (`rows()`: { key, label, hint, group }, null while they are not read), so a word typed in Find a setting is counted in
 * the tabs not shown too: each tab's button says how many it holds, and the tab shown keeps the rows that hold every
 * word typed. Rows are hidden, never taken away; a row holding a change not saved, and a locked group opened, are never hidden,
 * so what the save bar counts is in sight.
 * count. The word is kept from tab to tab. A view that draws its rows again asks for the search again (`showFound`).
 *
 * This library's rows are the server's: with another tab shown they are read once a word is typed (`read()`), and one
 * that fails is said, with Try again, never counted as none.
 */
import { failureSaid } from './common/api.js';
import { buildElement, replaceContent } from './common/dom.js';
import { state } from './state.js';

/** A row: `data` names it (`key`), `label` and `hint` are words or an element, `control` its value's side. */
export function settingRow(data, label, hint, ...control) {
    return buildElement('div', { className: 'settings-row', data }, [
        buildElement('div', {}, [buildElement('div', { className: 'settings-label' }, label),
            typeof hint === 'string' ? buildElement('p', { className: 'settings-info', text: hint }) : hint]),
        buildElement('div', { className: 'settings-control' }, control)]);
}

/** A row of a value shown only, never changed where it is shown: its label says it is Locked. */
export function lockedRow(data, label, hint, ...control) {
    return settingRow(data, [label, ' ', buildElement('span', { className: 'settings-lock', text: 'Locked' })], hint, ...control);
}

/** The words typed, each to be held by a row. */
const typed = () => state.adminSettings.find.toLowerCase().split(/\s+/).filter(Boolean);

/** The keys of the tab's rows that hold every word, or null while its rows are not read. */
function keysFound(tab, words) {
    const rows = tab.rows();
    return rows && new Set(rows.filter(({ group = '', label, hint }) => {
        const said = `${group} ${label} ${hint}`.toLowerCase();
        return words.every(word => said.includes(word));
    }).map(({ key }) => key));
}

/** Keep the rows of `panel` in `keys` (all of them for null), and each group with a row left. */
function keepRows(panel, keys) {
    for (const row of panel.querySelectorAll('.settings-row')) row.classList.toggle('hidden', Boolean(keys) && !keys.has(row.dataset.key) && !row.classList.contains('settings-row-changed'));
    for (const group of panel.querySelectorAll('.settings-group, .settings-advanced')) {
        const rows = [...group.querySelectorAll('.settings-row')];
        group.classList.toggle('hidden', rows.length > 0 && !group.classList.contains('settings-group-open') && rows.every(row => row.classList.contains('hidden')));
    }
}

/** The rows of a tab not shown, read for the search. */
function readRows(tab) {
    const at = state.adminSettings;
    if (at.reading) return;
    Object.assign(at, { reading: true, failed: '' });
    tab.read().catch(err => { at.failed = failureSaid(err, 'the server did not answer.'); }).finally(() => {
        at.reading = false;
        showFound();
    });
}

/** What the tab holds, in words; one not read is said so. */
function countWords(tab, keys, shownId) {
    if (keys) return `${tab.text} ${keys.size}`;
    if (tab.id === shownId) return `${tab.text} not read`;
    return state.adminSettings.failed ? `${tab.text} could not be searched: ${state.adminSettings.failed}` : `${tab.text} being read`;
}

/** Show what is found of the words typed, in the tab shown and on every tab's button; no word shows every row. */
export function showFound() {
    const at = state.adminSettings;
    if (!at.shown) return;
    const { tabs, id, panel, count, said } = at.shown;
    const words = typed();
    const found = tabs.map(tab => ({ tab, keys: words.length ? keysFound(tab, words) : null }));
    const unread = words.length ? found.find(({ tab, keys }) => !keys && tab.id !== id) : null;
    if (unread && !at.failed) readRows(unread.tab);
    found.forEach(({ tab, keys }) => count(tab.id, keys ? String(keys.size) : ''));
    keepRows(panel, found.find(({ tab }) => tab.id === id).keys);
    const again = unread && at.failed ? buildElement('button', { className: 'btn btn-secondary btn-sm', text: 'Try again', attrs: { type: 'button' } }) : null;
    if (again) again.addEventListener('click', () => readRows(unread.tab));
    replaceContent(said, ...(words.length ? [`“${at.find.trim()}”: ${found.map(({ tab, keys }) => countWords(tab, keys, id)).join(', ')}. `] : []),
        ...(again ? [again] : []));
}

/** The page's tabs (`tabs`: { id, text, view, rows, read }), each view drawn below Find a setting. */
export function searched(tabs) {
    return tabs.map(({ id, text, view }) => ({ id, text, view: { ...view, show: (panel, { count }) => {
        const box = buildElement('input', { className: 'settings-input', attrs: { type: 'search', placeholder: 'Find a setting',
            'aria-label': 'Find a setting', autocomplete: 'off', spellcheck: 'false' } });
        box.value = state.adminSettings.find;
        box.addEventListener('input', () => {
            Object.assign(state.adminSettings, { find: box.value });
            showFound();
        });
        const said = buildElement('p', { className: 'settings-info settings-found', attrs: { role: 'status' } });
        panel.append(buildElement('div', { className: 'settings-find' }, [box, said]));
        state.adminSettings.shown = { tabs, id, panel, count, said };
        view.show(panel);
        showFound();
    } } }));
}
