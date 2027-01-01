/**
 * Security, a page of Admin (`#admin/security`; admin.js; docs/plans/security-page.md, SP2): every security value,
 * grouped by what it protects, each with its label, its value, its default and where it is set. Shown only: none is
 * changed here.
 *
 * Every value and every group is the server's (GET /api/activity/security, tagpup/services/security_values.py), read
 * when the page is shown and by Try again, and kept by no browser. No number is typed here: a length and a `Limit` are
 * said in the reply's own words (`said`, tagpup/core/durations.py), a number of bytes by web/common/sizes.js, a count
 * as the number it is. Not read, it says so and why, with Try again; a reply to a read asked before the last is
 * dropped. `facts` are its card's on the overview, of the reply's `security` (home_status).
 */
import { api, failureSaid } from './common/api.js';
import { buildElement, replaceContent } from './common/dom.js';
import { icon } from './common/icons.js';
import { sizeSaid } from './common/sizes.js';
import { settingRow } from './settings-rows.js';
import { WHERE } from './settings-here.js';

const number = value => value.toLocaleString();

/** A count: one number, a list of them (a copy's sizes) or named parts (a password hash's cost). */
function countSaid(value) {
    if (Array.isArray(value)) return value.map(number).join(', ');
    if (typeof value === 'object') return Object.entries(value).map(([name, each]) => `${name} ${number(each)}`).join(', ');
    return number(value);
}

/** The words of `value` in its `unit`; a length or a `Limit` is the server's sentence, `said`. */
const WORDS = {
    seconds: (value, said) => said,
    days: (value, said) => said,
    limit: (value, said) => said,
    count: countSaid,
    bytes: sizeSaid,
    share: value => value.toLocaleString(undefined, { style: 'percent' }),
};

function valueRow({ key, label, unit, value, default: byDefault, said, set_in: setIn }) {
    const words = WORDS[unit];
    return settingRow({ key }, label, `Default: ${words(byDefault, said)}. ${WHERE[setIn]()}`,
        buildElement('div', { className: 'settings-fixed', text: words(value, said) }));
}

function groupOf({ id, title, values }) {
    return buildElement('section', { className: 'settings-group', data: { group: id } }, [
        buildElement('h3', { text: title }), ...values.map(valueRow)]);
}

function show(main) {
    const groups = buildElement('div', { className: 'security-groups' }, [buildElement('p', { className: 'settings-info', text: 'Reading...' })]);
    const problem = buildElement('p', { className: 'validation-error', attrs: { role: 'alert' } });
    let reads = 0;
    const read = () => {
        const asked = ++reads;
        replaceContent(problem);
        return api.site.fetch('/api/activity/security').then(res => api.answered(res, 'The server did not answer.')).then((said) => {
            if (asked !== reads) return;
            replaceContent(groups, ...said.groups.map(groupOf));
        }).catch((err) => {
            if (asked !== reads) return;
            replaceContent(groups);
            const again = buildElement('button', { className: 'btn btn-secondary btn-sm', text: 'Try again', attrs: { type: 'button' } });
            again.addEventListener('click', read);
            replaceContent(problem, `The security values could not be read: ${failureSaid(err, 'the server did not answer.')} `, again);
        });
    };
    main.append(buildElement('div', { className: 'settings-page security-page' }, [
        buildElement('h2', { text: 'Security' }),
        buildElement('p', { className: 'settings-info', text: 'Every value that protects TagPup, grouped by what it protects, '
            + 'each with its default and where it is set: shown, never changed here.' }),
        problem, groups]));
    read();
}

export const securityPage = {
    id: 'security', title: 'Security', question: 'What protects it?', mark: () => icon('admin'),
    tabs: [{ id: 'security', text: 'Every value', view: Object.freeze({ show }) }],
    facts: ({ groups, values }) => [
        ['Groups', String(groups)],
        ['Values', `${number(values)}, each with its default and where it is set`],
    ],
};
