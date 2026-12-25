/**
 * Everyone, a tab of Admin's Settings (`#admin/settings/home`; admin-settings.js; docs/plans/admin-redesign.md, AR13):
 * recording what people look at, the home's own switch; Clear recorded viewing for one person (any the usage file names,
 * in any library) or everyone, asked first, which says how many rows it removed; and who can see it (/api/usage/recording
 * and /clear: the home's, whichever library they are asked under). One write at a time, one still unanswered when the tab
 * is shown again waited for; a reply to a read asked before the last is dropped.
 */
import { api } from './common/api.js';
import { askYes } from './common/dialog.js';
import { buildElement, replaceContent } from './common/dom.js';
import { filterSelect, personWords } from './activity-parts.js';
import { settingRow, showFound } from './settings-rows.js';
import { state } from './state.js';

const RECORDING = { key: 'recording', label: 'Record what people look at', hint: 'Recording feeds Activity, Looked at. This PC\'s own browsing is never counted.' };
const CLEAR = { key: 'recording-clear', label: 'Clear recorded viewing', hint: 'Of one person or of everyone, in every library. It cannot be undone.' };
const WHO_SEES = { key: 'recording-seen', label: 'Who can see it',
    hint: 'Only the admin sees what is recorded, in Looked at. Viewers and contributors see no one\'s viewing, their own included.' };

/** The tab's rows, for the search (settings-rows.js). */
export const everyoneRows = () => [RECORDING, CLEAR, WHO_SEES].map(row => ({ ...row, group: 'What people look at' }));

function ask(path, body) {
    const options = body === undefined ? undefined
        : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
    return api.fetch(path, options).then(res => api.answered(res, 'The server did not answer.'));
}

function say(text) {
    if (state.recording.parts) state.recording.parts.status.textContent = text;
}

function oneWrite(work) {
    const r = state.recording;
    if (r.busy) {
        say('Wait for the last change to be answered.');
        return Promise.resolve(null);
    }
    r.busy = true;
    return work().catch(err => say(err.message || 'The server did not answer.')).finally(() => {
        r.busy = false;
        read();
    });
}

function draw(found) {
    const on = buildElement('input', { id: 'setting-recording', attrs: { type: 'checkbox', checked: found.recording } });
    on.addEventListener('change', () => oneWrite(() => ask('/api/usage/recording', { on: on.checked })
        .then(reply => say(reply.recording ? 'Recording is on.' : 'Recording is off: nothing new is recorded.'))));
    const who = filterSelect('clear', 'Whose viewing', '', [['', 'Everyone'], ...found.people.map(p => [p.login, personWords(p)])], () => {});
    const clear = buildElement('button', { className: 'btn btn-secondary', text: 'Clear recorded viewing', attrs: { type: 'button' } });
    clear.addEventListener('click', () => {
        const login = who.value;
        const whom = login ? login : 'everyone';
        askYes(`Clear what was recorded of ${whom}, in every library? This cannot be undone.`, { yes: 'Clear' }).then(yes => {
            if (!yes) return null;
            return oneWrite(() => ask('/api/usage/clear', login ? { who: login } : { everyone: true })
                .then(reply => say(reply.cleared ? `${reply.cleared} recorded row(s) of ${whom} cleared.` : `Nothing was recorded of ${whom}: nothing cleared.`)));
        });
    });
    replaceContent(state.recording.parts.body, buildElement('h3', { text: 'What people look at' }),
        settingRow({ key: RECORDING.key }, buildElement('label', { text: RECORDING.label, attrs: { for: on.id } }), RECORDING.hint,
            buildElement('label', { className: 'settings-check' }, [on, 'Recorded']),
            buildElement('p', { className: 'settings-info', text: `Each day's detail is kept ${found.detail_days} days, then monthly totals.` })),
        settingRow({ key: CLEAR.key }, CLEAR.label, CLEAR.hint, buildElement('div', { className: 'activity-filters' }, [who, clear])),
        settingRow({ key: WHO_SEES.key }, WHO_SEES.label, WHO_SEES.hint));
    showFound();
}

function read() {
    const r = state.recording;
    const asked = ++r.reads;
    const current = () => asked === r.reads && r.parts;
    return ask('/api/usage/recording').then(found => {
        if (current()) draw(found);
    }, err => {
        if (!current()) return;
        const again = buildElement('button', { className: 'btn btn-secondary', text: 'Try again', attrs: { type: 'button' } });
        again.addEventListener('click', read);
        replaceContent(r.parts.body, buildElement('p', { className: 'usage-problem', text: err.message }), again);
    });
}

function show(main) {
    const parts = { status: buildElement('p', { className: 'usage-status', attrs: { role: 'status' } }),
        body: buildElement('section', { className: 'settings-group', data: { group: 'recording' } }, [buildElement('p', { className: 'settings-info', text: 'Reading...' })]) };
    state.recording.parts = parts;
    main.append(buildElement('div', { className: 'settings-page' }, [buildElement('h2', { text: 'Everyone, in every library' }),
        buildElement('p', { className: 'settings-info', text: 'Kept on this PC, not in a library. It applies now; nothing to save.' }), parts.status, parts.body]));
    read();
}

function leaving(go) {
    state.recording.parts = null;
    go();
}

export const everyoneView = Object.freeze({ show, leaving });
