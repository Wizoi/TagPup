/**
 * This PC and this browser, a tab of Admin's Settings (`#admin/settings/pc`; admin-settings.js; docs/plans/
 * admin-redesign.md, AR13; scenario D21).
 *
 * This PC: every value no page changes, as the installer or the code sets it (GET /api/activity/home, its `fixed`:
 * services/home_status.py `_fixed`), each locked, with where it is set, and no control. Not read, each says so and none
 * is guessed; Try again.
 *
 * This browser: the look (web/common/theme-early.js), the desktop pages on a phone (web/common/phone-early.js) and
 * whether Albums are shown (web/common/features.js), each kept by the browser and applied at once, nothing to save. A
 * browser that keeps nothing is told so when a choice is made; the tab is drawn all the same.
 */
import { api, failureSaid } from './common/api.js';
import { buildElement, replaceContent } from './common/dom.js';
import { albumsShown, showAlbums } from './common/features.js';
import { settingRow } from './settings-rows.js';
import { state } from './state.js';

const names = value => value.join(', ') || 'None';
const days = value => `${value} days`;
const KINDS = { 'before-restore': 'from before a restore' };

/** The values of `fixed`, by its keys (tests/test_finding_a_setting_in_a_browser.py holds the two alike): `say` its words. */
const FIXED = [
    { key: 'libraries_folder', label: 'Where the libraries are', hint: 'The data folder of this PC\'s TagPup.', say: value => value },
    { key: 'local_names', label: 'Names of this PC', hint: 'Also answered here, beside localhost and 127.0.0.1.', say: names },
    { key: 'private_names', label: 'Private address names', hint: 'The names the private address answers at.', say: names },
    { key: 'public_name', label: 'Public address name', hint: 'The name the public address answers at.', say: value => value || 'None' },
    { key: 'snapshots_kept', label: 'Snapshots kept', hint: 'Of each library; the oldest of its kind goes when another is taken.',
      say: value => Object.entries(value).map(([kind, count]) => `${count} ${KINDS[kind] || kind}`).join(', ') },
    { key: 'sign_in_events_days', label: 'Sign-in events kept', hint: 'Sign-ins, invites, roles and passkeys, in Sign-in and addresses.', say: days },
    { key: 'looked_at_days', label: 'Looked at, kept day by day', hint: 'What people look at; then monthly totals.', say: days },
    { key: 'resource_records_days', label: 'Resource records kept', hint: 'What Status, Resources is drawn from.', say: days },
    { key: 'job_runs_kept', label: 'Job runs kept', hint: 'Of each job, for each library.', say: value => `The last ${value}` },
    { key: 'run_logs_kept', label: 'Run logs kept', hint: 'Of each kind of run, for each library.', say: value => `The last ${value}` },
    { key: 'ceilings', label: 'Resource ceilings', hint: 'The limits Status, Resources warns at.',
      say: ({ limits, changed, ignored }) => [`${limits} limits, ${changed} changed in the file.`, ...ignored].join(' ') },
];

/** Where a value is set, by its `set_in` (home_status.INSTALLER, CODE, CEILINGS; Security's too, admin-security.js). */
export const WHERE = {
    installer: by => `Set by the installer (${by}): changed by installing again.`,
    code: () => 'Fixed in the code.',
    'ceilings file': by => `Changed in the ceilings file, ${by}.`,
};

const BROWSER = {
    theme: { label: 'Light theme', hint: 'Every TagPup page in this browser, in every library. It applies now; nothing to save.' },
    layout: { label: 'Layout', hint: 'A phone opens the phone\'s pages, unless this phone was asked for the desktop pages.' },
    albums: { label: 'Show albums', hint: 'Albums are hidden from every page until shown here. It applies to the next page opened.' },
};

/** The tab's rows, for the search. */
export const hereRows = () => [...FIXED.map(({ key, label, hint }) => ({ key, label, hint, group: 'This PC' })),
    ...Object.entries(BROWSER).map(([key, { label, hint }]) => ({ key, label, hint, group: 'This browser' }))];

/** Read what is fixed and put each value in its place; a reply to a read asked before the last is dropped. */
function readFixed({ places, problem }) {
    const at = state.adminSettings;
    const read = ++at.reads;
    replaceContent(problem);
    for (const { key } of FIXED) replaceContent(places[key], 'Reading...');
    return api.site.fetch('/api/activity/home').then(res => api.answered(res, 'The server did not answer.')).then(({ fixed }) => {
        if (fixed.error) throw new Error(fixed.error);
        if (read !== at.reads) return;
        for (const { key, say } of FIXED) {
            const { value, set_in: setIn, by } = fixed[key];
            replaceContent(places[key], buildElement('div', { className: 'settings-fixed', text: say(value) }),
                buildElement('p', { className: 'settings-info', text: WHERE[setIn](by) }));
        }
    }).catch((err) => {
        if (read !== at.reads) return;
        for (const { key } of FIXED) replaceContent(places[key], 'Not read.');
        const again = buildElement('button', { className: 'btn btn-secondary btn-sm', text: 'Try again', attrs: { type: 'button' } });
        again.addEventListener('click', () => readFixed({ places, problem }));
        replaceContent(problem, `What is set on this PC could not be read: ${failureSaid(err, 'the server did not answer.')} `, again);
    });
}

/** A row of This browser with a box to tick: `chosen()` is the choice this browser keeps, `choose(on)` makes one; one it
 * did not keep is said in `said`, the box as it is kept. */
function choiceRow(said, key, id, words, chosen, choose) {
    const box = buildElement('input', { id, attrs: { type: 'checkbox', checked: chosen() } });
    box.addEventListener('change', () => {
        choose(box.checked);
        said.textContent = chosen() === box.checked ? '' : 'This browser did not keep it: it keeps nothing for this page.';
        box.checked = chosen();
    });
    const { label, hint } = BROWSER[key];
    return settingRow({ key }, buildElement('label', { text: label, attrs: { for: id } }), hint,
        buildElement('label', { className: 'settings-check' }, [box, words]));
}

function browserRows(said) {
    const { tagpupPhone: phone, tagpupTheme: theme } = window;
    return [
        choiceRow(said, 'theme', 'setting-theme-light', 'Light', () => theme.current() === 'light', on => theme.choose(on ? 'light' : 'dark')),
        phone.aPhone() ? choiceRow(said, 'layout', 'setting-layout-desktop', 'Desktop pages on this phone', phone.desktopChosen, phone.keep)
            : settingRow({ key: 'layout' }, BROWSER.layout.label, BROWSER.layout.hint, 'The desktop pages, as on every computer.'),
        choiceRow(said, 'albums', 'setting-albums', 'Shown', albumsShown, showAlbums),
    ];
}

function show(main) {
    const places = {};
    const fixed = FIXED.map(({ key, label, hint }) => {
        places[key] = buildElement('div', { className: 'settings-held' });
        return settingRow({ key }, [label, ' ', buildElement('span', { className: 'settings-lock', text: 'Locked' })], hint, places[key]);
    });
    const problem = buildElement('p', { className: 'validation-error', attrs: { role: 'alert' } });
    const said = buildElement('p', { className: 'settings-info', attrs: { role: 'status' } });
    main.append(buildElement('div', { className: 'settings-page' }, [
        buildElement('h2', { text: 'This PC and this browser' }),
        buildElement('section', { className: 'settings-group', data: { group: 'pc' } }, [buildElement('h3', { text: 'This PC' }),
            buildElement('p', { className: 'settings-info', text: 'Set by the installer or fixed in the code: shown, never changed here.' }), problem, ...fixed]),
        buildElement('section', { className: 'settings-group', data: { group: 'browser' } }, [buildElement('h3', { text: 'This browser' }),
            ...browserRows(said), said]),
    ]));
    readFixed({ places, problem });
}

export const hereView = Object.freeze({ show });
