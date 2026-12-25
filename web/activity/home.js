// The home, on Now: its doors (each door's address, who may come in, whether it is listening, how many are signed in)
// and its version (what runs and what is installed, the hand-over, the migrations), from /api/activity/home. Asked when
// the tab is shown and by Try again, never on a timer (view.js SHOWN). A part the server could not read says so in its
// place and the other is drawn; a number not read is said so, never a 0.
import { api } from './common/api.js';
import { buildElement } from './common/dom.js';
import { answerOf } from './common/poll.js';
import { ago, duration } from './format.js';
import { state } from './state.js';
import { badge, cell, fill, readAt, rowsTable } from './view.js';

/** Read the doors and the version, and show them. */
export function loadHome() {
    return answerOf(api.site.json('/api/activity/home')).then(data => {
        if (!data || data.success === false) return data;
        renderHome(data);
        readAt('doors', 'version');
        return data;
    });
}

function unread(what, error) {
    return buildElement('p', { className: 'error', text: `Could not read ${what}: ${error}` });
}

function signedIn(sessions) {
    if (sessions === null) return '-';   // nobody signs in at this PC
    return typeof sessions === 'number' ? String(sessions)
        : buildElement('span', { className: 'error', text: `not read: ${sessions.error}` });
}

function doorRow(door) {
    return buildElement('tr', { data: { door: door.door } }, [
        cell('Door', buildElement('strong', { text: door.name })),
        cell('Address', buildElement('span', { className: 'path', text: door.address || '-' }),
             ...door.names.map(name => buildElement('div', { className: 'detail', text: `also ${name}` }))),
        cell('Who may come in', door.who),
        cell('State', badge(door.listening ? 'Listening' : 'Not listening', door.listening ? 'ok' : 'bad')),
        cell('Signed in now', signedIn(door.sessions)),
    ]);
}

function fact(label, ...values) {
    return [buildElement('dt', { text: label }), buildElement('dd', {}, values)];
}

function line(text, className = '') {
    return buildElement('div', { className, text });
}

/** The hand-over under way, in lines: what it goes to, what it waits for and the servers alive beside this one. */
function handOver(version) {
    const moving = version.hand_over;
    if (!moving) return [line('none in progress')];
    return [
        moving.to !== version.running ? line(`to ${moving.to || 'no installed version'}, not done yet`, 'warn') : null,
        moving.busy.length ? line(`waits for: ${moving.busy.join(', ')}`) : null,
        ...moving.others.map(other => line(`also alive: ${other.version || 'no version'}, process ${other.pid}`
            + (other.port ? `, port ${other.port}` : ''), 'warn')),
    ];
}

function lastHandOver(last) {
    return line(last ? `The last install's, ${last.at}, took ${duration(last.seconds)}` : 'None recorded yet', 'detail');
}

function migrations({ latest, waiting, refused, unread: others }) {
    const lines = [
        ...waiting.map(each => line(`${each.name}: ${each.pending} waiting, at schema ${each.version}`, 'warn')),
        ...refused.map(each => line(`${each.name}: ${each.error}`, 'error')),
        ...others.map(each => line(`${each.name}: not read: ${each.error}`, 'error')),
    ];
    return lines.length ? lines : [line(`none waiting in any library (schema ${latest})`)];
}

function versionCards(version) {
    return [
        buildElement('div', { className: 'card' }, [buildElement('dl', { className: 'need-facts' }, [
            ...fact('Running', buildElement('span', { className: 'path', text: version.running || 'its code folder' })),
            ...fact('Installed', buildElement('span', { className: 'path', text: version.installed || 'none' })),
            ...fact('Started', `${version.started} (${ago(version.started)}), process ${version.pid}`),
        ])]),
        buildElement('div', { className: 'card' }, [buildElement('dl', { className: 'need-facts' }, [
            ...fact('Hand-over', ...handOver(version), lastHandOver(version.last_hand_over)),
            ...fact('Migrations', ...migrations(version.migrations)),
        ])]),
    ];
}

function renderHome({ doors, version }) {
    fill(document.getElementById('doors-body'), doors.error ? unread('the doors', doors.error)
        : rowsTable(['Door', 'Address', 'Who may come in', 'State', 'Signed in now'], doors.map(doorRow)));
    fill(document.getElementById('version-body'),
         ...(version.error ? [unread('the version', version.error)] : versionCards(version)));
}
