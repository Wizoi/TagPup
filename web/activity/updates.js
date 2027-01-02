// Updates, on Now (/api/activity/updates; docs/plans/server-install-and-updates.md, U5c): what the server's update check
// last found -- when it checked, the newest release, the one it takes first (a required stop), the one staged and what it
// waits for, whether updates are held, its last failure -- with Check now and Hold updates. A server the host did not
// start checks for nothing: it says its updates are installed by hand, and offers no button. Asked as the tab is shown,
// every half minute while it is (a check started shows its end), and after each press. Every word of a release's name or
// of a failure is the server's, put in as text (web/common/dom.js).
import { api } from './common/api.js';
import { buildElement } from './common/dom.js';
import { answerOf, askAgain } from './common/poll.js';
import { ago } from './format.js';
import { state } from './state.js';
import { fill, readAt } from './view.js';

/** Read the update check's state, and show it. */
export function loadUpdates() {
    return answerOf(api.site.json('/api/activity/updates')).then(data => {
        if (!data || data.success === false) return data;
        state.updates = data;
        renderUpdates();
        readAt('updates');
        return data;
    });
}

function fact(label, text, className = '') {
    return [buildElement('dt', { text: label }), buildElement('dd', {}, [buildElement('span', { className, text })])];
}

/** The facts of a server that checks, in lines a person reads. */
function facts(data) {
    if (!data.checked) return [...fact('Last check', 'No check yet'), ...held(data)];
    return [
        ...fact('Last check', `${data.checked} (${ago(data.checked)})`),
        ...fact('Newest release', data.found || (data.failure ? 'Not known: the last check failed' : 'None published yet')),
        ...(data.taking && data.found && data.taking !== data.found && data.passed_over
            ? fact('Taken first', `${data.taking}, before ${data.found}: ${data.passed_over}`, 'warn') : []),
        ...fact('Staged', data.staged || 'Nothing'),
        ...(data.waits_for ? fact('Waits for', data.waits_for) : []),
        ...held(data),
        ...(data.failure ? fact('Last failure', data.said
            ? `${data.failure} (${data.failures} checks in a row failed)`
            : `${data.failure} (tried again ${data.held ? 'once updates go on' : 'at the next check'})`, data.said ? 'error' : 'warn') : []),
    ];
}

function held(data) {
    return fact('Updates', data.held ? 'Held: no check looks for a release until they go on' : 'On: the server checks by itself',
                data.held ? 'warn' : '');
}

function button(id, text, press) {
    const made = buildElement('button', { className: 'btn', id, text, attrs: { type: 'button' } });
    made.addEventListener('click', press);
    return made;
}

/** Show what state.updates holds; the keyboard's focus stays on the button it was on. */
export function renderUpdates() {
    const data = state.updates;
    if (!data) return;
    const body = document.getElementById('updates-body');
    if (!data.updates) {
        fill(body, buildElement('p', { className: 'detail', text: data.message }));
        return;
    }
    const focused = document.activeElement && document.activeElement.id;
    const check = button('updates-check', 'Check now', checkNow);
    check.disabled = data.held || !!state.updatesAsking;   // held, a check asks nothing; asking, a second click sends nothing
    const hold = button('updates-hold', data.held ? 'Resume updates' : 'Hold updates', () => holdUpdates(!data.held));
    hold.disabled = !!state.updatesAsking;
    const said = state.updatesSaid;
    fill(body, buildElement('div', { className: 'card' }, [
        buildElement('dl', { className: 'need-facts' }, facts(data)),
        buildElement('p', { className: 'updates-actions' }, [check, ' ', hold]),
        said ? buildElement('p', { className: said.ok ? 'detail' : 'error', id: 'updates-said', attrs: { role: 'status' },
                                   text: said.text }) : null,
    ]));
    if (focused === check.id || focused === hold.id) document.getElementById(focused).focus();
}

/** Send one press, saying `asking` meanwhile; `said(answer)` is what the line says after. */
function press(what, asking, request, said) {
    if (state.updatesAsking) return Promise.resolve(null);
    state.updatesAsking = what;
    state.updatesSaid = { text: asking, ok: true };
    renderUpdates();
    return request().then(answer => {
        state.updatesSaid = said(answer);
    }).catch(err => {
        state.updatesSaid = { text: `The server did not answer: ${err.message || err}`, ok: false };
    }).then(() => {
        state.updatesAsking = '';
        return askAgain('updates');
    }).then(() => { renderUpdates(); });
}

/** Check now: the check started, or why not (one is under way already). */
export function checkNow() {
    return press('check', 'Starting a check...', () => api.site.json('/api/activity/updates/check', { method: 'POST' }),
                 answer => ({
                     text: answer && answer.started ? 'A check has started: what it finds shows here when it ends.'
                         : (answer && (answer.error || answer.why)) || 'Could not start a check.',
                     ok: !!(answer && answer.success),
                 }));
}

/** Hold updates (`on`), or let them go on. */
export function holdUpdates(on) {
    return press('hold', on ? 'Holding updates...' : 'Resuming updates...', () => api.site.json('/api/activity/updates/hold', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ held: on }),
    }), answer => ({
        text: answer && answer.success ? (answer.held ? 'Updates are held.' : 'Updates go on: the next check looks for a release.')
            : (answer && answer.error) || 'Could not change it.',
        ok: !!(answer && answer.success),
    }));
}
