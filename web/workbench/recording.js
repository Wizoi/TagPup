/**
 * Recording what people look at: the home's switch, Clear recorded viewing for one person (any the usage file names, in
 * any library) or everyone (asked first), and who can see it (/api/usage/recording and /clear: the home's, whichever
 * library they are asked under). A view of its own (`show`, `leaving`), reached from Looked at (looked.js) until
 * Settings, Everyone holds it (docs/plans/admin-redesign.md, AR13). One write at a time; a reply to a read asked before
 * the last is dropped.
 */
import { api } from './common/api.js';
import { askYes } from './common/dialog.js';
import { buildElement, replaceContent } from './common/dom.js';
import { filterSelect, personWords } from './activity-parts.js';
import { state } from './state.js';

const WHO_SEES = 'Only the admin sees what is recorded, here. Viewers and contributors see no one\'s viewing, their own included. '
    + 'Each day\'s detail is kept 90 days, then kept as monthly totals. This PC\'s own browsing is never counted.';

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
    const on = buildElement('input', { attrs: { type: 'checkbox', checked: found.recording } });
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
                .then(reply => say(`${reply.cleared} recorded row(s) of ${whom} cleared.`)));
        });
    });
    replaceContent(state.recording.parts.body,
        buildElement('label', { className: 'usage-switch' }, [on, ' Record what people look at']),
        buildElement('p', { className: 'usage-muted', text: `Detail is kept ${found.detail_days} days, then monthly totals.` }),
        buildElement('h3', { text: 'Clear recorded viewing' }),
        buildElement('div', { className: 'usage-clear activity-filters' }, [who, clear]),
        buildElement('h3', { text: 'Who can see it' }),
        buildElement('p', { text: WHO_SEES }));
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
        body: buildElement('div', { className: 'usage-body' }, [buildElement('p', { className: 'usage-muted', text: 'Reading...' })]) };
    Object.assign(state.recording, { parts, busy: false });
    main.append(buildElement('div', { className: 'usage-page' }, [buildElement('h2', { text: 'Recording' }), parts.status, parts.body]));
    read();
}

function leaving(go) {
    state.recording.parts = null;
    go();
}

export const recordingView = Object.freeze({ show, leaving });
