// The home, on Now: its doors (each door's address, who may come in, whether it is listening, how many are signed in),
// under them the public address's switch (closed or open, with the button that changes it, or where to press it when this
// request may not) and whether phone alerts are set, and its version (what runs and what is installed, the hand-over, the migrations), from /api/activity/home. Asked when
// the tab is shown and by Try again, never on a timer (poll.js SHOWN). A part the server could not read says so in its
// place and the other is drawn; a number not read is said so, never a 0.
import { api, failureSaid } from './common/api.js';
import { confirmedIfAsked, posted } from './common/confirm.js';
import { askOwner } from './common/dialog.js';
import { buildElement } from './common/dom.js';
import { signedInWords } from './common/doors.js';
import { answerOf, askAgain } from './common/poll.js';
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
    return buildElement('span', { className: sessions && sessions.error ? 'error' : '', text: signedInWords(sessions) });
}

function doorRow(door) {
    return buildElement('tr', { data: { door: door.door } }, [
        cell('Address', buildElement('strong', { text: door.name })),
        cell('Answers at', buildElement('span', { className: 'path', text: door.address || '-' }),
             ...door.names.map(name => buildElement('div', { className: 'detail', text: `also ${name}` }))),
        cell('Who may come in', door.who),
        cell('State', badge(door.listening ? 'Listening' : 'Not listening', door.listening ? 'ok' : 'bad')),
        cell('Signed in now', signedIn(door.sessions)),
    ]);
}

const PRESSES = {
    close: {
        route: '/api/activity/public-address/close',
        words: 'Close the public address',
        asks: 'Visitors are told a short sentence, and anyone signed in there is signed out. This PC and the private '
            + 'address keep working. It stays closed until you open it again.',
    },
    open: {
        route: '/api/activity/public-address/open',
        words: 'Open the public address',
        asks: 'Anyone on the internet can reach the sign-in there again.',
    },
};

/** Ask first, then close or open (the server asks the admin to confirm it's them before opening), then read the home
 *  again: the line shows what the server holds. One press at a time; a failure is said until the next read. */
function pressAddress(which) {
    if (state.addressAsking) return;
    state.addressAsking = true;
    const { route, words, asks } = PRESSES[which];
    let failed = '';
    askOwner({ title: `${words}?`, text: asks, choices: [['cancel', 'Cancel'], ['yes', words]], primary: 'cancel',
               cancel: 'cancel', key: `public-address-${which}` })
        .then(choice => (choice === 'yes' ? confirmedIfAsked(() => posted(route)).then(() => askAgain('home')) : null))
        .catch(err => {
            failed = failureSaid(err, 'TagPup did not answer. Try again in a moment.');
            return askAgain('home');
        })
        .then(() => {
            state.addressAsking = false;
            const button = document.getElementById('public-address-button');
            if (button) button.disabled = false;
            const said = document.getElementById('public-address-said');
            if (said) said.textContent = failed;
        });
}

/** The public address's line (none on a server that has no public address) and the phone alerts' beside it. */
function addressLines(address, alerts) {
    const lines = [];
    if (address && address.error) lines.push(line(`Public address: not read: ${address.error}`, 'error'));
    else if (address) {
        const which = address.closed ? 'open' : 'close';
        const parts = ['Public address: ',
                       badge(address.closed ? 'Closed' : 'Open', address.closed ? 'bad' : 'ok'), ' '];
        if (address.may_switch) {
            const button = buildElement('button', { className: 'btn', text: PRESSES[which].words,
                                                    attrs: { type: 'button' } });
            button.id = 'public-address-button';
            button.disabled = !!state.addressAsking;
            button.addEventListener('click', () => pressAddress(which));
            parts.push(button);
        } else {
            parts.push(`To ${which} it, open this page on this PC at 127.0.0.1, or signed in as the admin at the `
                + 'private address.');
        }
        lines.push(buildElement('p', { id: 'public-address-line' }, parts));
    }
    lines.push(alerts.error ? line(`Phone alerts: not read: ${alerts.error}`, 'error') : line(`Phone alerts: ${alerts}`));
    const said = buildElement('p', { className: 'error', attrs: { role: 'status' } });
    said.id = 'public-address-said';
    lines.push(said);
    return lines;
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

function renderHome({ doors, version, public_address: address, phone_alerts: alerts }) {
    fill(document.getElementById('doors-body'), doors.error ? unread('the addresses', doors.error)
        : rowsTable(['Address', 'Answers at', 'Who may come in', 'State', 'Signed in now'], doors.map(doorRow)));
    const focused = document.activeElement && document.activeElement.id;
    fill(document.getElementById('address-body'), ...addressLines(address, alerts));
    if (focused === 'public-address-button') document.getElementById(focused)?.focus();
    fill(document.getElementById('version-body'),
         ...(version.error ? [unread('the version', version.error)] : versionCards(version)));
}
