/**
 * Security, a page of Admin (`#admin/security`; admin.js; docs/plans/security-page.md, SP2 and SP4c): every security
 * value, grouped by what it protects, each with its label, its value, its default and where it is set; the few the admin
 * may tighten (the reply's `editable`) each a field within its bounds, with Back to default.
 *
 * Every value and every group is the server's (GET /api/activity/security, tagpup/services/security_values.py), read
 * when the page is shown and by Try again, and kept by no browser. No number is typed here: a value's length or `Limit`
 * is said in the reply's own words (`said`, tagpup/core/durations.py), an editable length's default and bounds by
 * web/common/durations.js (the reply's `said` is the value's alone), a number of bytes by web/common/sizes.js, a count as
 * the number it is. Not read, it says so and why, with Try again; a reply to a read asked before the last is dropped.
 *
 * A field is drawn only where the reply says `may_edit` (this PC's own browser, or the admin at the private address;
 * activity_routes `_may_switch`), the same row Locked elsewhere. Save sends the one value to POST
 * /api/activity/security/set (accounts.change_security_value); at the private address the admin is asked to confirm
 * it's them first when the server asks (web/common/confirm.js). The page is drawn again from that reply, and the row
 * says what the server wrote and whether the phone was told, or the refusal in the server's words, the value typed kept.
 * What another row holds that was not sent (a value typed, a refusal) and the control that has the keyboard are carried
 * over that drawing.
 * One change at a time: while one is sent every Save and Back to default wait, so two presses send one and two rows
 * never answer out of order; a read asked before it is dropped. What the security file holds but does not set, and why
 * it cannot be read now, are said above the groups. `facts` are its card's on the overview, of the reply's `security`
 * (home_status).
 */
import { api, failureSaid } from './common/api.js';
import { confirmedIfAsked, posted } from './common/confirm.js';
import { buildElement, replaceContent } from './common/dom.js';
import { SECONDS_A_DAY, lengthSaid, unitOf } from './common/durations.js';
import { icon } from './common/icons.js';
import { sizeSaid } from './common/sizes.js';
import { lockedRow, settingRow } from './settings-rows.js';
import { WHERE } from './settings-here.js';

const SET = '/api/activity/security/set';
const NO_ANSWER = 'TagPup did not answer. Try again in a moment.';
/** An editable value the security file does not set: where it is set, said as Security says it. */
const NOT_SET = 'Not set in the security file: its default holds.';
/** An editable value shown where it may not be changed (a proxy on this PC: `may_edit` false). */
const ELSEWHERE = "Changed only in this PC's own browser or at the private address.";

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

/** The seconds one of a length's numbers in the reply is, by its unit; a count has none. */
const SECONDS_OF = { seconds: 1, days: SECONDS_A_DAY };

/** An editable value's number `n` of the reply (its default, a bound, one of its few) in words. */
const amountSaid = (unit, n) => (unit in SECONDS_OF ? lengthSaid(n * SECONDS_OF[unit]) : number(n));

/** How a field counts an editable value: a length in the unit of its step (hours, days), a count as it is; `size`
 *  is how many of the reply's numbers one typed is, `words` the unit's name. */
function fieldUnit(unit, step) {
    if (!(unit in SECONDS_OF)) return { size: 1, words: '' };
    const { size, more } = unitOf(step * SECONDS_OF[unit]);
    return { size: size / SECONDS_OF[unit], words: more };
}

function boundsSaid(unit, { min, max, among }) {
    if (among) return `One of ${among.map(n => amountSaid(unit, n)).join(', ')}.`;
    return `From ${amountSaid(unit, min)} to ${amountSaid(unit, max)}.`;
}

/** A row's controls, in the order they are drawn: its field, Save, Back to default. */
const CONTROLS = '.security-field input, .security-field select, .security-field button';

const rowOf = (groups, key) => groups.querySelector(`.settings-row[data-key="${key}"]`);

/** Which control of which row holds the keyboard, or null. */
function focusedIn(groups) {
    const held = document.activeElement;
    if (!held || !groups.contains(held) || !held.matches(CONTROLS)) return null;
    const row = held.closest('.settings-row');
    return { key: row.dataset.key, index: [...row.querySelectorAll(CONTROLS)].indexOf(held) };
}

/** Give the keyboard back to `at`, the control drawn in its place; to the row's field where that one is hidden. */
function focusAgain(groups, at) {
    const controls = at && rowOf(groups, at.key)?.querySelectorAll(CONTROLS);
    if (!controls?.length) return;
    (controls[at.index].hidden ? controls[0] : controls[at.index]).focus();
}

/** What the rows but `saved` hold that the server does not: a value typed and not sent, or refused, and the refusal. */
function unsentIn(groups, saved) {
    return [...groups.querySelectorAll('.settings-row')].flatMap((row) => {
        const field = row.querySelector('.security-field input, .security-field select');
        const { key } = row.dataset;
        if (!field || key === saved) return [];
        const refusal = row.querySelector('.security-said.validation-error')?.textContent;
        const typed = field.value !== field.dataset.drawn ? field.value : null;
        return [{ key, typed, refusal }];
    });
}

function putBack(groups, unsent) {
    for (const { key, typed, refusal } of unsent) {
        const row = rowOf(groups, key);
        const field = row?.querySelector('.security-field input, .security-field select');
        if (!field) continue;
        if (typed !== null) field.value = typed;
        if (refusal) say(row.querySelector('.security-said'), refusal, true);
    }
}

/** Put `text` in a row's line, a refusal marked as one. */
function say(line, text, refused = false) {
    line.textContent = text;
    line.classList.toggle('validation-error', refused);
}

/** What a reply to a change says of `key`: what the server wrote, and whether the phone was told. */
function changedSaid(reply, key, toDefault) {
    const value = reply.groups.flatMap(group => group.values).find(each => each.key === key);
    const now = WORDS[value.unit](value.value, value.said);
    if (!reply.changed) return `It was ${now} already: nothing changed.`;
    return `${toDefault ? 'Back to its default,' : 'Changed to'} ${now}. ${reply.told ? 'The phone was told.' : 'The phone was not told.'}`;
}

const button = (text, kind) => buildElement('button', { className: `btn btn-sm ${kind}`, text, attrs: { type: 'button' } });

/** An editable value's row where it may be changed: its field, Save, Back to default when it is not at its default,
 *  what it is now, and the line a change's answer is said in (`note`, the last change's, when it was this value's). */
function fieldRow(value, hint, at) {
    const { key, label, unit, value: now, default: byDefault, said, set_in: setIn, editable } = value;
    const { size, words } = fieldUnit(unit, editable.step);
    const id = `security-${key}`;
    const field = editable.among
        ? buildElement('select', { id, className: 'settings-input' }, editable.among.map(n => buildElement('option',
            { text: amountSaid(unit, n), attrs: { value: String(n / size), selected: n === now } })))
        : buildElement('input', { id, className: 'settings-input', attrs: { type: 'number', inputmode: 'numeric',
            min: editable.min / size, max: editable.max / size, step: editable.step / size, value: String(now / size) } });
    field.dataset.drawn = String(now / size);
    const save = button('Save', 'btn-primary');
    const back = button('Back to default', 'btn-secondary');
    back.hidden = now === byDefault;
    const line = buildElement('p', { className: 'settings-info security-said', attrs: { role: 'status' } });
    if (at.note && at.note.key === key) say(line, at.note.text);
    save.addEventListener('click', () => {
        const typed = Number(field.value);
        if (field.value.trim() === '' || !Number.isInteger(typed)) {
            say(line, `Type a whole number${words ? ` of ${words}` : ''}.`, true);
            return;
        }
        at.change(key, typed * size, line, false);
    });
    field.addEventListener('keydown', (event) => {
        if (event.key === 'Enter') save.click();
    });
    back.addEventListener('click', () => at.change(key, byDefault, line, true));
    return settingRow({ key }, buildElement('label', { text: label, attrs: { for: id } }), hint,
        buildElement('div', { className: 'security-field' }, [field, words ? buildElement('span', { text: words }) : null, save, back]),
        buildElement('p', { className: `settings-standing${setIn === 'code' ? '' : ' is-set'}`, text: `Now: ${WORDS[unit](now, said)}.` }),
        line);
}

function valueRow(value, at) {
    const { key, label, unit, value: now, default: byDefault, said, set_in: setIn, editable } = value;
    const words = WORDS[unit];
    const shown = () => buildElement('div', { className: 'settings-fixed', text: words(now, said) });
    if (!editable) return lockedRow({ key }, label, `Default: ${words(byDefault, said)}. ${WHERE[setIn](at.file)}`, shown());
    const hint = `Default: ${amountSaid(unit, byDefault)}. ${boundsSaid(unit, editable)} ${setIn === 'code' ? NOT_SET : WHERE[setIn](at.file)}`;
    if (!at.mayEdit) return lockedRow({ key }, label, `${hint} ${ELSEWHERE}`, shown());
    return fieldRow(value, hint, at);
}

function groupOf({ id, title, values }, at) {
    return buildElement('section', { className: 'settings-group', data: { group: id } }, [
        buildElement('h3', { text: title }), ...values.map(value => valueRow(value, at))]);
}

/** What is said above the groups: why the security file cannot be read now, each entry it holds but does not set, and
 *  where a change is kept. */
function notesOf({ ignored, unreadable, file, may_edit: mayEdit }) {
    return [
        unreadable ? buildElement('p', { className: 'validation-error', attrs: { role: 'alert' }, text: unreadable }) : null,
        ignored.length ? buildElement('div', { className: 'security-ignored' }, [
            buildElement('p', { className: 'validation-error', text: ignored.length === 1
                ? 'The security file holds an entry that sets nothing; its default holds:'
                : `The security file holds ${number(ignored.length)} entries that set nothing; each one's default holds:` }),
            buildElement('ul', {}, ignored.map(({ key, why }) => buildElement('li', { text: `${key}: ${why}` })))]) : null,
        mayEdit ? buildElement('p', { className: 'settings-info', text: `A value changed here is kept in ${file}.` }) : null,
    ].filter(Boolean);
}

function show(main) {
    const notes = buildElement('div', { className: 'security-notes' });
    const groups = buildElement('div', { className: 'security-groups' }, [buildElement('p', { className: 'settings-info', text: 'Reading...' })]);
    const problem = buildElement('p', { className: 'validation-error', attrs: { role: 'alert' } });
    const page = { reads: 0, busy: false };
    const waiting = (on) => {
        for (const pressed of groups.querySelectorAll('.security-field button')) pressed.disabled = on;
    };
    const change = (key, wanted, line, toDefault) => {
        if (page.busy) return;
        page.busy = true;
        // Asked before the buttons wait: a disabled button loses the keyboard.
        const pressedFrom = focusedIn(groups);
        const keyboard = () => focusedIn(groups) || (document.activeElement === document.body ? pressedFrom : null);
        waiting(true);
        say(line, 'Saving...');
        confirmedIfAsked(() => posted(SET, { key, value: wanted })).then((reply) => {
            page.busy = false;
            ++page.reads;
            const held = keyboard();
            const unsent = unsentIn(groups, key);
            draw(reply, { key, text: changedSaid(reply, key, toDefault) });
            putBack(groups, unsent);
            focusAgain(groups, held);
        }, (err) => {
            page.busy = false;
            waiting(false);
            say(line, failureSaid(err, NO_ANSWER), true);
            focusAgain(groups, keyboard());
        });
    };
    const draw = (said, note = null) => {
        replaceContent(notes, ...notesOf(said));
        const at = { file: said.file, mayEdit: said.may_edit, note, change };
        replaceContent(groups, ...said.groups.map(group => groupOf(group, at)));
    };
    const read = () => {
        const asked = ++page.reads;
        replaceContent(problem);
        return api.site.fetch('/api/activity/security').then(res => api.answered(res, 'The server did not answer.')).then((said) => {
            if (asked !== page.reads) return;
            draw(said);
        }).catch((err) => {
            if (asked !== page.reads) return;
            replaceContent(notes);
            replaceContent(groups);
            const again = buildElement('button', { className: 'btn btn-secondary btn-sm', text: 'Try again', attrs: { type: 'button' } });
            again.addEventListener('click', read);
            replaceContent(problem, `The security values could not be read: ${failureSaid(err, 'the server did not answer.')} `, again);
        });
    };
    main.append(buildElement('div', { className: 'settings-page security-page' }, [
        buildElement('h2', { text: 'Security' }),
        buildElement('p', { className: 'settings-info', text: 'Every value that protects TagPup, grouped by what it protects, '
            + 'each with its default and where it is set. The few that may be tightened have a field, within their bounds.' }),
        problem, notes, groups]));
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
