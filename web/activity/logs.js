// Logs: a list, then one log. The list: the logs in data/logs in the sections the server puts them in (`section`,
// `sections`: the programs' own, the indexer's runs, one-off scripts, test runs; tagpup.logs.SECTIONS), each a fold
// with its count, the ones the server sets aside (one-off scripts, test runs) folded until opened; each section its
// newest LOG_LATEST logs, the rest behind "Show N older"; each log said in a few words by the server ("Indexer,
// photo_index, 11-25 15:23") and its size, its file's name only its title, and how many errors its file holds
// (/api/activity/logs/errors, asked once the list is drawn, which never waits for it). A log chosen -- clicked, or
// "Logs for this run" -- is shown in place of the list: its title (the run's, as the button that asked said it, or the log's words),
// how its run stands (running or stuck while Now has its row, then ended, or how the run that asked said it ended), its
// file, size and last write, and Back to the list; its newest records first as time, level, logger and message, filtered
// by level (INFO and worse unless asked), by text and by run; Follow asks for what was written since, every few seconds;
// Older reads further back; Raw and Download are the file itself. Nothing is read while the list is shown. The server
// reads each log from its end and never whole (/api/activity/logs/<name>): the page says where it read from and to, by
// offset. The list is read as the tab is opened (tabs.js), by the logs' poll. A log that is not there (removed with the older runs', or not written yet), found so by a read, Older or
// Follow, is said in the server's sentence where its lines would be, nothing more read of it and Raw and Download not
// offered.
import { api } from './common/api.js';
import { buildElement, replaceContent } from './common/dom.js';
import { state } from './state.js';
import { answerOf, askAgain } from './common/poll.js';
import { sizeSaid } from './common/sizes.js';
import { clock } from './format.js';
import { showTab } from './tabs.js';
import { badge, outcomeKind } from './view.js';

/** How many records a read asks for. */
const LOG_PAGE = 200;

/** The most records the page keeps shown: following a busy log keeps the newest. */
const LOG_KEEP = 2000;

/** How many logs of a section are listed before "Show N older". */
const LOG_LATEST = 5;

const LOG_LEVELS = ['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL'];

const RUN = 'run';

function logAddress(name, what = '') {
    return `/api/activity/logs/${encodeURIComponent(name)}${what}`;
}

/** The query a read of the chosen log sends. */
function logQuery(extra = {}) {
    const params = new URLSearchParams();
    params.set('limit', String(LOG_PAGE));
    if (state.logs.level) params.set('level', state.logs.level);
    if (state.logs.text) params.set('text', state.logs.text);
    if (state.logs.run) params.set('run', state.logs.run);
    for (const [key, value] of Object.entries(extra)) params.set(key, String(value));
    return `?${params.toString()}`;
}

/** The logs' poll: the list, once each time the tab is opened, then what the log followed was written since. */
export function loadLogs() {
    return state.logs.listed ? followLog() : loadLogFiles();
}

/** Read the list of logs, and draw it (and the chosen log's head: its size and last write are the listing's). */
function loadLogFiles() {
    return answerOf(api.site.json('/api/activity/logs')).then(data => {
        if (!data || data.success === false) return data;
        state.logs.files = data.logs || [];
        state.logs.server = data.server || null;
        state.logs.keepRuns = data.keep_runs || null;
        state.logs.sections = data.sections || [];
        state.logs.listed = true;
        renderLogFiles();
        renderLogHead();
        countErrors();
        return data;
    });
}

/** Ask how many errors each log holds, and say it on the buttons as they are. */
function countErrors() {
    return api.site.json('/api/activity/logs/errors').then(data => {
        state.logs.errors = data && data.success !== false ? data : null;
    }).catch(() => { state.logs.errors = null; }).then(() => {
        for (const button of document.querySelectorAll('button.log-file')) {
            button.querySelector('.log-errors').replaceWith(errorsIn(button.dataset.log));
        }
        document.getElementById('log-errors-said').textContent = state.logs.errors
            ? '' : 'The errors in the logs could not be counted.';
    });
}

/** How many errors log `name` holds, in words; nothing for one not counted, which is not none. */
function errorsIn(name) {
    const count = (state.logs.errors || {})[name];
    const said = count === undefined ? '' : `${count || 'no'} ${count === 1 ? 'error' : 'errors'} in this file`;
    return buildElement('small', { className: count ? 'log-errors badge badge-bad' : 'log-errors', text: said });
}

const fileOf = name => state.logs.files.find(file => file.name === name) || null;

function logButton(file) {
    const chosen = file.name === state.logs.name;
    const size = file.group === RUN ? sizeSaid(file.bytes) : `${sizeSaid(file.bytes)}, ${clock(file.modified)}`;
    const button = buildElement('button', {
        className: chosen ? 'log-file chosen' : 'log-file', title: `${file.name}, last written ${clock(file.modified)}`,
        attrs: { type: 'button', 'aria-pressed': chosen ? 'true' : 'false' },
        data: { log: file.name },
    }, [buildElement('span', { text: file.source }), buildElement('small', { text: size }), errorsIn(file.name)]);
    // A click's `detail` is 0 when the keyboard made it (Enter, Space): only then does the focus follow to Back.
    button.addEventListener('click', event => chooseLog(file.name, { focus: event.detail === 0 }));
    return button;
}

/** A section of the list: a fold with its count, open unless the server sets it aside or the owner folded it; its
 *  newest LOG_LATEST logs, then "Show N older". */
function sectionBlock(section, files) {
    const key = section.section;
    const open = key in state.logs.opened ? state.logs.opened[key] : !section.aside;
    const older = !!state.logs.older[key];
    const shown = older ? files : files.slice(0, LOG_LATEST);
    const more = files.length > LOG_LATEST ? buildElement('button', {
        className: 'link log-older-toggle',
        text: older ? `Show only the newest ${LOG_LATEST}` : `Show ${files.length - LOG_LATEST} older`,
        attrs: { type: 'button', 'aria-expanded': older ? 'true' : 'false' }, data: { section: key },
    }) : null;
    if (more) more.addEventListener('click', () => {
        state.logs.older[key] = !older;
        renderLogFiles();
        const again = document.querySelector(`button.log-older-toggle[data-section="${key}"]`);
        if (again) again.focus();
    });
    const block = buildElement('details', { className: 'log-shelf', attrs: { open }, data: { section: key } }, [
        buildElement('summary', {}, [buildElement('h3', { text: section.words }),
                                     buildElement('span', { className: 'about', text: `(${files.length})` })]),
        buildElement('div', { className: 'log-files', attrs: { role: 'group', 'aria-label': section.words } },
                     shown.map(logButton)),
        more,
    ]);
    block.addEventListener('toggle', () => { state.logs.opened[key] = block.open; });
    return block;
}

/** The log whose button has the keyboard's focus, or null: drawn again, its new button gets it back. */
function focusedLog() {
    const active = document.activeElement;
    return active && active.classList && active.classList.contains('log-file') ? active.dataset.log : null;
}

function logButtonOf(name) {
    return [...document.querySelectorAll('button.log-file')].find(each => each.dataset.log === name) || null;
}

function renderLogFiles() {
    const focused = focusedLog();
    const files = state.logs.files;
    const list = document.getElementById('log-sections');
    if (list) {
        const blocks = state.logs.sections
            .map(section => [section, files.filter(file => file.section === section.section)])
            .filter(([, held]) => held.length)
            .map(([section, held]) => sectionBlock(section, held));
        replaceContent(list, ...(blocks.length ? blocks
            : [buildElement('p', { className: 'none', text: 'No program or run has written a log yet.' })]));
    }
    const kept = document.getElementById('log-kept');
    if (kept) kept.textContent = state.logs.keepRuns
        ? `The last ${state.logs.keepRuns} runs' logs of each library and kind are kept.` : '';
    renderFileLinks();
    const button = focused && logButtonOf(focused);
    if (button) button.focus();
}

/** The list, or the log chosen in its place. */
function renderView() {
    const viewing = !!state.logs.viewing;
    const list = document.getElementById('log-list');
    const view = document.getElementById('log-view');
    if (list) list.classList.toggle('hidden', viewing);
    if (view) view.classList.toggle('hidden', !viewing);
}

/** Raw and Download: the chosen log's file, or not offered while there is none (no log chosen, or it is not there). */
function renderFileLinks() {
    for (const [id, what] of [['log-raw', '/raw'], ['log-download', '/download']]) {
        const link = document.getElementById(id);
        if (!link) continue;
        if (state.logs.name && !state.logs.why) {
            link.href = api.site.url(logAddress(state.logs.name, what));
            link.removeAttribute('aria-disabled');
        } else {
            link.removeAttribute('href');
            link.setAttribute('aria-disabled', 'true');
        }
    }
}

/** Now's row of the run these lines are: the run asked for (Logs for this run), or the run whose own log is shown (not
 *  the server's, which every run writes in); null when Now holds none. */
function liveRow() {
    const now = state.now;
    if (!now || !state.logs.name) return null;
    const rows = (now.libraries || []).flatMap(library => [
        ...(library.jobs || []), ...((library.indexing || {}).running ? [library.indexing.running] : [])]);
    return rows.find(row => (state.logs.run ? row.run === state.logs.run
        : state.logs.name !== state.logs.server && (row.logs || [])[0] === state.logs.name)) || null;
}

const UNDER_WAY = ['running', 'stuck', 'queued', 'preparing'];

/** How the run of the lines shown stands: Now's row's state (running, stuck, queued) while it has one; else, for a run
 *  asked for, how the button that asked said it ended, or ended once Now has been read without it; null for a log
 *  that is no run's, or a run's no one said (a one-off script's, a test run's: its last write is shown instead). */
function runState() {
    const row = liveRow();
    if (row) return row.state;
    if (!state.logs.run) return null;
    const outcome = state.logs.about && state.logs.about.outcome;
    if (outcome && !UNDER_WAY.includes(outcome)) return outcome;
    return state.now ? 'ended' : (outcome || null);
}

/** The chosen log's head: its title, how its run stands, and its file. */
function renderLogHead() {
    const file = fileOf(state.logs.name);
    const title = document.getElementById('log-title');
    if (title) title.textContent = (state.logs.about && state.logs.about.title) || (file ? file.source : state.logs.name) || '';
    const stands = document.getElementById('log-state');
    if (stands) {
        const said = runState();
        replaceContent(stands, said ? badge(said, said === 'stuck' ? 'bad' : said === 'ended' ? 'quiet' : outcomeKind(said)) : null);
    }
    const about = document.getElementById('log-about');
    if (about) {
        const where = state.logs.about && state.logs.about.title && file ? `in ${file.source}: ` : '';
        // The size is the file's as the last read found it; the listing's last write is older once it has grown.
        const grown = file && state.logs.bytes !== null && state.logs.bytes !== file.bytes;
        about.textContent = file
            ? `${where}${file.name}, ${sizeSaid(grown ? state.logs.bytes : file.bytes)}, last written ${grown ? 'after ' : ''}${clock(file.modified)}`
            : state.logs.name || '';
    }
}

/** Show the log `name` from its end, with the filters as they are, in place of the list. Chosen from the list, it is
 *  the whole log (no run's lines alone, no title but its own) and the keyboard's focus goes to Back (`focus`). */
export function chooseLog(name, { focus = false, run = null, about = null } = {}) {
    Object.assign(state.logs, { name, run, about, viewing: true, why: '' });
    state.logs.bytes = null;
    state.logs.end = null;   // the previous log's end is no place in this one: not followed until it is read
    renderView();
    renderLogFiles();
    renderLogHead();
    if (focus) {
        const back = document.getElementById('log-back');
        if (back) back.focus();
    }
    return readLog();
}

/** Back to the list: nothing more read or followed; the keyboard's focus on the button of the log that was shown. */
export function backToList() {
    state.logs.viewing = false;
    state.logs.asked += 1;   // a read on its way is answered into nothing
    renderView();
    // Its button may be behind "Show older" in a section folded or set aside: opened, so the bold log is there to focus.
    const file = fileOf(state.logs.name);
    if (file) {
        const held = state.logs.files.filter(each => each.section === file.section);
        if (held.indexOf(file) >= LOG_LATEST) state.logs.older[file.section] = true;
        state.logs.opened[file.section] = true;
    }
    renderLogFiles();
    const button = logButtonOf(state.logs.name) || document.querySelector('button.log-file');
    if (button) button.focus();
}

/** The chosen log is not there (removed with the older runs', or not written yet), or was refused: said where its
 *  lines would be, nothing followed or read further back, Raw and Download not offered. */
function notThere(data) {
    Object.assign(state.logs, { records: [], start: null, end: null, complete: true,
                                why: (data && data.error) || 'Could not read the log.' });
    renderLogRecords();
}

/** Say, or no longer, that the log followed was rolled over: the lines shown are its new file's. */
function sayRolled(rolled) {
    document.getElementById('log-rolled').textContent = rolled
        ? 'This log was rolled over while it was followed: these are the lines of its new file, the ones before are in its '
            + 'rotated copy.' : '';
}

/** Read the chosen log from its end again: the filters changed, or another log was chosen. */
export function readLog() {
    sayRolled(false);
    if (!state.logs.name || !state.logs.viewing) {
        renderLogRecords();
        return Promise.resolve(null);
    }
    const read = ++state.logs.asked;
    return api.site.json(logAddress(state.logs.name) + logQuery()).then(data => {
        if (read !== state.logs.asked) return null;   // a newer read was asked meanwhile
        if (!data || data.success === false) {
            notThere(data);
            return data;
        }
        state.logs.records = data.records || [];
        state.logs.start = data.start;
        state.logs.end = data.end;
        state.logs.complete = !!data.complete;
        state.logs.bytes = data.bytes;
        state.logs.why = '';
        renderLogRecords();
        renderLogHead();
        return data;
    });
}

/** Older: the records before the oldest shown. */
export function readOlder() {
    if (!state.logs.name || state.logs.complete || state.logs.start === null) return Promise.resolve(null);
    const read = ++state.logs.asked;
    return api.site.json(logAddress(state.logs.name) + logQuery({ before: state.logs.start })).then(data => {
        if (read !== state.logs.asked) return null;
        if (!data || data.success === false) {
            notThere(data);
            return null;
        }
        state.logs.records = state.logs.records.concat(data.records || []);
        state.logs.start = data.start;
        state.logs.complete = !!data.complete;
        renderLogRecords();
        return data;
    });
}

/** Follow: what was written since the last read, newest first above what is shown; nothing read while
 *  the list is shown. The head is drawn again at each tick: how the run stands is Now's, read meanwhile. */
function followLog() {
    if (!state.logs.viewing || !state.logs.name) return Promise.resolve(null);
    renderLogHead();
    if (!state.logs.follow || state.logs.end === null) return Promise.resolve(null);
    const reading = state.logs.asked;
    return answerOf(api.site.json(logAddress(state.logs.name) + logQuery({ after: state.logs.end }))).then(data => {
        if (reading !== state.logs.asked) return null;
        if (!data || data.success === false) {
            // Removed meanwhile (a server's start keeps the last runs' logs): said, and not followed on; the server
            // answered, so the poll has not failed.
            notThere(data);
            return null;
        }
        if (data.rotated) {
            // The file was rotated: what it holds now is all new.
            sayRolled(true);
            state.logs.records = data.records || [];
            state.logs.start = data.start;
        } else if ((data.records || []).length) {
            state.logs.records = (data.records || []).concat(state.logs.records).slice(0, LOG_KEEP);
        }
        state.logs.end = data.end;
        state.logs.bytes = data.bytes;
        if ((data.records || []).length || data.rotated) renderLogRecords();
        renderLogHead();
        return data;
    });
}

/** "Logs for this run": the log `name` (as the server named it), only the lines of the run `run`, INFO and worse,
 *  under the run's title and how it ended as the button that asked said them (`about`: { title, outcome }), on
 *  the Logs tab. */
export function showRunLogs(run, name, about = null) {
    state.logs.level = 'INFO';
    const level = document.getElementById('log-level');
    if (level) level.value = 'INFO';
    // The listing again first: a run newer than the page has a log the first listing did not hold. A click (or any
    // read) asked meanwhile is newer than this one, and is the one shown.
    const asking = ++state.logs.asked;
    showTab('logs');
    return askAgain('logs').then(() => (asking === state.logs.asked
        ? chooseLog(name || state.logs.server, { run, about }) : null));
}

/**
 * "Logs for this run": a button for each log the server says the run `run` logged in
 * (`logs`, its own first), showing its lines there under `about` ({ title, outcome }: what the run is and how it
 * ended, as the line holding the button says them). The page never spells a log's name.
 */
export function runLinks(run, logs, about = null) {
    if (!run || !logs || !logs.length) return [];
    return logs.map((name, index) => {
        const button = buildElement('button', {
            className: 'link run-logs', text: index ? `...in ${name}` : 'Logs for this run', title: `${run} in ${name}`,
            attrs: { type: 'button' }, data: { run, log: name },
        });
        button.addEventListener('click', () => showRunLogs(run, name, about));
        return button;
    });
}

function renderRecord(record) {
    const level = record.level || '';
    return buildElement('tr', { className: `record level-${level.toLowerCase() || 'none'}` }, [
        buildElement('td', { className: 'when', text: record.time || '' }),
        buildElement('td', { className: 'level', text: level }),
        buildElement('td', { className: 'logger', text: record.logger || '', title: record.thread || '' }),
        buildElement('td', { className: 'message' }, [buildElement('pre', { text: record.message })]),
    ]);
}

/** Show the records read, and what filters them. */
export function renderLogRecords() {
    const table = document.getElementById('log-records');
    if (table) {
        const rows = state.logs.records.map(renderRecord);
        const none = state.logs.why || (!state.logs.name ? 'Choose a log.'
            : state.logs.run ? "No line of this run's matches." : 'No lines match.');
        replaceContent(table, ...(rows.length ? rows : [buildElement('tr', {}, [
            buildElement('td', { className: state.logs.why ? 'none why' : 'none', attrs: { colspan: 4 }, text: none })])]));
    }
    const older = document.getElementById('log-older');
    if (older) older.disabled = !state.logs.name || state.logs.complete;
    renderFileLinks();
    const chip = document.getElementById('log-run');
    if (chip) {
        chip.classList.toggle('hidden', !state.logs.run);
        const label = document.getElementById('log-run-tag');
        if (label) label.textContent = state.logs.run || '';
    }
}

/** The filters' and buttons' listeners, and the levels offered. */
export function wireLogs() {
    const level = document.getElementById('log-level');
    if (level) {
        replaceContent(level, ...LOG_LEVELS.map(name => buildElement('option', {
            text: name === 'WARNING' ? 'WARNING and worse' : `${name}${name === 'CRITICAL' ? '' : ' and worse'}`,
            attrs: { value: name } })));
        level.value = state.logs.level;
        level.addEventListener('change', () => {
            state.logs.level = level.value;
            readLog();
        });
    }
    const text = document.getElementById('log-text');
    if (text) {
        let waiting = null;
        text.addEventListener('input', () => {
            clearTimeout(waiting);
            waiting = setTimeout(() => {
                state.logs.text = text.value.trim();
                readLog();
            }, 300);
        });
    }
    const back = document.getElementById('log-back');
    if (back) back.addEventListener('click', () => backToList());
    const follow = document.getElementById('log-follow');
    if (follow) follow.addEventListener('change', () => { state.logs.follow = follow.checked; });
    const older = document.getElementById('log-older');
    if (older) older.addEventListener('click', () => readOlder());
    const clear = document.getElementById('log-run-clear');
    if (clear) clear.addEventListener('click', () => {
        state.logs.run = null;
        state.logs.about = null;   // the run's title went with its lines: the log's own words again
        renderLogHead();
        readLog();
    });
    renderLogRecords();
}
