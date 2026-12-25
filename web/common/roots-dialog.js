// Roots, from the library's Settings page: each root of the library and where this computer keeps it, Change location,
// setting a root and removing one (docs/plans/set-roots-for-a-library.md; /api/roots, tagpup/web/roots_routes.py).
//
// The library remembers a photo as a root and the path under it; this computer's map says where the root is. Moving a
// root edits that map and nothing else: no photo file and no row changes. Setting a root, or removing one, rewrites the
// library's rows under its place, as ONE change undone from History. Each is checked first -- a sample of the new place,
// or what would be converted, by table, as the server counts it -- and only then confirmed, once: a second press while
// the first is on its way does nothing. A check is asked only by a press (Check, Check this place, Remove...), one at a
// time, and its answer is let go when the boxes were edited since it was asked (`checkOnce`). The root's rules are the server's: the page sends what was typed and shows the
// server's sentence. Requests go through api.js; paths are the server's, shown as they come. A reply that comes after
// the dialog closed, or after it opened again, is let go by its opening (`token`); a library change reloads the page.
import { api } from './api.js';
import { holdFocus, releaseFocus } from './dialog.js';
import { buildElement, replaceContent } from './dom.js';
import { samePath } from './paths.js';

const TIMES = String.fromCharCode(0xd7);

const dialog = { modal: null, body: null, status: null, open: false, token: 0, busy: false, checking: null,
    seesOnlyItsOwn: '', changed: null };

/** Put `nodes`, a list, in place of what `container` held. */
function show(container, nodes) {
    return replaceContent(container, ...nodes);
}

/** 12345 as "12,345". */
function count(value) {
    return Number(value || 0).toLocaleString('en-US');
}

function say(text) {
    if (dialog.status) dialog.status.textContent = text || '';
}

/** True when a reply of opening `token` has nothing left to show. */
function stale(token) {
    return token !== dialog.token || !dialog.open;
}

/**
 * One check at a time: `run(current)` asks the server's dry run, and paints its answer only while `current()` -- false
 * once the dialog closed or opened again, or `edits()` moved on (a box edited since: the answer is for what is no
 * longer typed, and must not enable a change of what is). A press while a check is on its way does nothing.
 */
function checkOnce(run, edits = () => 0) {
    if (dialog.checking) return Promise.resolve(null);
    const mine = {};
    const token = dialog.token;
    const asked = edits();
    dialog.checking = mine;
    return run(() => !stale(token) && edits() === asked).finally(() => {
        if (dialog.checking === mine) dialog.checking = null;
    });
}

function post(path, body) {
    return api.json(path, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
    });
}

function button(text, className, onClick, disabled = false) {
    const made = buildElement('button', { className: `btn btn-sm ${className}`, text, attrs: { type: 'button', disabled } });
    made.addEventListener('click', onClick);
    return made;
}

/** What the owner is told before a move: what the server cannot see of what runs (its own sentence, /api/roots'
 * `sees_only_its_own`), and what is kept. */
function beforeMoving() {
    return `${dialog.seesOnlyItsOwn} Only the current and the previous place are kept: moving again forgets the one before.`
        .trim();
}

/** What a sample of a place answered, as lines for a person: its summary, and what is wrong with it. */
export function verifyLines(verify) {
    const lines = [verify.summary];
    for (const why of verify.poor_why || []) {
        if (why !== verify.message) lines.push(why);
    }
    if (verify.outside_rows) {
        const groups = (verify.outside || []).slice(0, 3).map(g => `${g.group} (${count(g.count)})`).join(', ');
        lines.push(`${count(verify.outside_rows)} photo(s) are held under no root: ${groups}.`);
    }
    return lines;
}

/** What a set or removal would convert, as the server counted it: each column's rows, and the folders it ignores. */
export function convertedLines(answer) {
    const converted = Object.entries(answer.converted || {}).filter(([, rows]) => rows);
    const lines = [converted.length
        ? 'Rows it rewrites: ' + converted.map(([column, rows]) => `${column} ${count(rows)}`).join(', ') + '.'
        : 'No row of the library is under it.'];
    if (answer.ignored) lines.push(`Folders under it that hold photos and none of the library's are ignored until added: ${count(answer.ignored)}.`);
    return lines;
}

function lines(element, texts, className) {
    show(element, texts.filter(Boolean).map(text => buildElement('p', { className, text })));
}

/** Browse...,beside a folder typed: a folder dialog on this PC's desktop, offered at its own door alone (me.js `this-pc`). */
function browseButton(className, input, changed) {
    const made = button('Browse...', className, () => browseFolder(input, changed));
    made.dataset.needs = 'this-pc';
    return made;
}

/** Pick a folder into `input`, then `changed()`. */
function browseFolder(input, changed) {
    const token = dialog.token;
    return api.json('/api/browse-folder', { method: 'POST' }).then(data => {
        if (!stale(token) && data && data.path) {
            input.value = data.path;
            changed();
        }
        return data;
    }).catch(err => {
        console.error('Could not browse:', err);
        return null;
    });
}

/**
 * The second press of a change checked first: `ask(false)`, once. Its refusal is shown in `check` and it may be pressed
 * again; once made, the roots are read again and the server's message said.
 */
function confirmChange(ask, confirm, check, done) {
    if (dialog.busy) return Promise.resolve(null);
    const token = dialog.token;
    dialog.busy = true;
    confirm.disabled = true;
    lines(check, ['Changing it...'], 'roots-wait');
    return ask(false).then(answer => {
        dialog.busy = false;
        // The page is told whether or not the dialog is still open: the root was changed.
        if (answer && answer.success && dialog.changed) dialog.changed();
        if (stale(token)) return answer;
        if (!answer || !answer.success) {
            lines(check, [(answer && answer.error) || 'Could not change it.'], 'validation-error');
            confirm.disabled = false;
            return answer;
        }
        if (done) done();
        return loadRoots().then(() => {
            say(answer.message || 'Changed.');
            return answer;
        });
    }).catch(err => {
        dialog.busy = false;
        if (!stale(token)) {
            confirm.disabled = false;
            lines(check, ['Could not change it: ' + err.message], 'validation-error');
        }
        return null;
    });
}

/** A dry run's answer in `check`: its lines when it would be made (and `confirm` enabled), else its sentence. */
function checked(answer, check, confirm, shown) {
    if (!answer) {
        lines(check, ['The server did not answer.'], 'validation-error');
        return answer;
    }
    if (!answer.success) {
        lines(check, [answer.error], 'validation-error');
        return answer;
    }
    lines(check, shown(answer), '');
    confirm.disabled = false;
    return answer;
}

// ---- Change location ----------------------------------------------------------

/**
 * The panel under a root for moving it: a folder to name, then Check. Nothing is changed until Move is pressed.
 */
function openPanel(entry, element) {
    const panel = element.querySelector('.roots-panel');
    const check = buildElement('div', { className: 'roots-check', attrs: { role: 'status' } });
    const override = buildElement('input', { attrs: { type: 'checkbox' } });
    const overrideLabel = buildElement('label', { className: 'roots-override hidden' },
        [override, ' I mean it: change it anyway']);
    const location = buildElement('input', { className: 'roots-location', attrs: { type: 'text', size: 48,
        placeholder: 'The full path of a folder on this computer, or of a share',
        'aria-label': 'The folder to move the root to' } });
    let poor = null;   // what the last check answered, for the place now typed: null, or whether it was poor
    let edits = 0;
    const confirm = button('Move it here', 'btn-primary roots-confirm', () => confirmChange(ask, confirm, check,
        () => panel.classList.add('hidden')), true);
    function ready() {
        edits += 1;
        poor = null;
        confirm.disabled = true;
        overrideLabel.classList.add('hidden');
        override.checked = false;
        show(check, []);
    }
    function ask(dryRun) {
        const asked = { root: entry.name, dry_run: dryRun, from: entry.active || undefined, location: location.value.trim() };
        if (!dryRun && override.checked) asked.override = true;
        return post('/api/roots/change-location', asked);
    }
    function checkPlace() {
        if (!location.value.trim()) {
            lines(check, ['Name the folder first.'], 'validation-error');
            return Promise.resolve(null);
        }
        if (dialog.checking) return Promise.resolve(null);
        ready();
        lines(check, ['Looking at a sample of what is there...'], 'roots-wait');
        return checkOnce((current) => ask(true).then(answer => {
            if (!current()) return answer;
            if (!answer || answer.unchanged) {
                lines(check, [answer ? answer.message : 'The server did not answer.'], answer ? '' : 'validation-error');
                return answer;
            }
            const found = answer.verify ? verifyLines(answer.verify) : [];
            if (!answer.success) {
                lines(check, [answer.error, found[0]], 'validation-error');
                // A poor result may be accepted, by someone who says so; nothing else may.
                if (answer.would_refuse) overrideLabel.classList.remove('hidden');
                poor = answer.would_refuse ? true : null;
                return answer;
            }
            poor = false;
            return checked(answer, check, confirm, () => [...found, answer.writes_to
                ? `If you go on: ${answer.writes_to} Nothing else changes: no photo file, no row.` : '']);
        }).catch(err => {
            console.error('Could not check the place:', err);
            if (current()) lines(check, ['Could not check it.'], 'validation-error');
            return null;
        }), () => edits);
    }
    location.addEventListener('input', ready);
    location.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') {
            e.preventDefault();
            checkPlace();
        }
    });
    override.addEventListener('change', () => { confirm.disabled = !(poor === false || (poor && override.checked)); });
    show(panel, [
        buildElement('p', { className: 'roots-note', text: beforeMoving() }),
        buildElement('p', { text: 'Move it to this folder on this computer:' }),
        buildElement('div', { className: 'roots-row' }, [location,
            browseButton('btn-secondary roots-browse', location, ready),
            button('Check this place', 'btn-secondary roots-look', () => checkPlace())]),
        check, overrideLabel, buildElement('div', { className: 'roots-row' }, [confirm,
            button('Cancel', 'btn-secondary roots-cancel', () => { panel.classList.add('hidden'); show(panel, []); })])]);
    panel.classList.remove('hidden');
    return panel;
}

// ---- Remove a root --------------------------------------------------------------

/** The panel under a root for removing it: what the removal would convert back, then Remove it. */
function openRemoval(entry, element) {
    if (dialog.checking) return Promise.resolve(null);
    const panel = element.querySelector('.roots-panel');
    const check = buildElement('div', { className: 'roots-check', attrs: { role: 'status' } });
    const ask = (dryRun) => post('/api/roots/remove', { root: entry.name, dry_run: dryRun });
    const confirm = button('Remove it', 'btn-danger roots-remove-confirm', () => confirmChange(ask, confirm, check), true);
    show(panel, [
        buildElement('p', { className: 'roots-note', text: `Removing ${entry.name} makes each of its rows this computer's `
            + 'path again, as one change you can undo from History. The photo files stay; this computer still knows '
            + 'where the root is.' }),
        check, buildElement('div', { className: 'roots-row' }, [confirm,
            button('Cancel', 'btn-secondary roots-cancel', () => { panel.classList.add('hidden'); show(panel, []); })])]);
    panel.classList.remove('hidden');
    lines(check, ['Counting what it would change...'], 'roots-wait');
    return checkOnce((current) => ask(true).then(answer => (current() ? checked(answer, check, confirm, convertedLines) : answer))
        .catch(err => {
            if (current()) lines(check, ['Could not check it: ' + err.message], 'validation-error');
            return null;
        }));
}

// ---- Set a root -----------------------------------------------------------------

/** The form that sets a root: its name and its folder, checked (what it would convert), then set. */
function addForm() {
    const check = buildElement('div', { className: 'roots-check', attrs: { role: 'status' } });
    const input = (className, label, placeholder) => buildElement('input', { className, attrs: { type: 'text',
        placeholder, 'aria-label': label, spellcheck: 'false' } });
    const name = input('roots-add-name', "The root's name", 'pictures');
    const folder = input('roots-location roots-add-folder', "The root's folder", 'The full path of a folder on this computer, or of a share');
    const ask = (dryRun) => post('/api/roots/add', { root: name.value.trim(), location: folder.value.trim(), dry_run: dryRun });
    const confirm = button('Set the root', 'btn-primary roots-add-confirm', () => confirmChange(ask, confirm, check), true);
    let edits = 0;
    const ready = () => {
        edits += 1;
        confirm.disabled = true;
        show(check, []);
    };
    const look = () => {
        if (!name.value.trim() || !folder.value.trim()) {
            lines(check, ['Name the root and its folder first.'], 'validation-error');
            return Promise.resolve(null);
        }
        if (dialog.checking) return Promise.resolve(null);
        ready();
        lines(check, ['Counting what it would change...'], 'roots-wait');
        return checkOnce((current) => ask(true).then(answer => (current() ? checked(answer, check, confirm, convertedLines) : answer))
            .catch(err => {
                if (current()) lines(check, ['Could not check it: ' + err.message], 'validation-error');
                return null;
            }), () => edits);
    };
    for (const box of [name, folder]) {
        box.addEventListener('input', ready);
        box.addEventListener('keydown', (e) => {
            if (e.key === 'Enter') {
                e.preventDefault();
                look();
            }
        });
    }
    return buildElement('div', { className: 'roots-add' }, [
        buildElement('p', { className: 'roots-note', text: "A root names the folder its photos are under, so the library "
            + "holds each photo's path by the root's name. Setting one rewrites the library's rows under it, as one change "
            + 'you can undo from History.' }),
        buildElement('div', { className: 'roots-row' }, [name]),
        buildElement('div', { className: 'roots-row' }, [folder,
            browseButton('btn-secondary roots-add-browse', folder, ready),
            button('Check', 'btn-secondary roots-add-check', look)]),
        check, buildElement('div', { className: 'roots-row' }, [confirm])]);
}

// ---- The dialog -------------------------------------------------------------------------------

/** Are files written to the place the root is kept at? The server says where; the page compares paths. */
function writesToKeptPlace(entry) {
    return !entry.writes_to_place || samePath(entry.writes_to_place, entry.active);
}

/**
 * What is said of a root besides where it is kept. The earlier place is always in the open: it is
 * a separate copy that nothing written now reaches. Where files are written is folded away while it
 * is the place above (redundant), and open, with its sentence, when it is somewhere else.
 */
function moreAbout(entry) {
    const nodes = [];
    if (entry.writes_to) {
        const writes = buildElement('p', { className: 'roots-writes', text: entry.writes_to });
        nodes.push(writesToKeptPlace(entry)
            ? buildElement('details', { className: 'roots-more' },
                [buildElement('summary', { text: 'Where files are written' }), writes])
            : buildElement('details', { className: 'roots-more', attrs: { open: '' } },
                [buildElement('summary', { text: 'Files are written elsewhere' }), writes]));
    }
    if (entry.previous) {
        nodes.push(buildElement('p', { className: 'roots-previous',
            text: `Before that: ${entry.previous}. It is a separate copy: nothing written now goes there. `
                + 'Moving again forgets it.' }));
    }
    return nodes;
}

function rootRow(entry) {
    const facts = [];
    if (entry.mapped) {
        facts.push(buildElement('p', { className: 'roots-place', text: `Kept at ${entry.active}` }));
        facts.push(...moreAbout(entry));
        if (entry.shared_with && entry.shared_with.length) {
            facts.push(buildElement('p', { className: 'roots-shared',
                text: `${entry.shared_with.join(', ')} also uses this root: moving it moves it for them too.` }));
        }
    } else {
        facts.push(buildElement('p', { className: 'roots-place validation-error',
            text: 'This computer does not place this root yet. Change location says where it is.' }));
    }
    const row = buildElement('li', { className: 'roots-root', data: { root: entry.name } }, [
        buildElement('div', { className: 'roots-title' }, [
            buildElement('strong', { text: entry.name }),
            buildElement('span', { className: 'roots-address', text: entry.address ? `  ${entry.address}` : '' }),
            buildElement('span', { className: 'roots-rows',
                text: entry.rows === null || entry.rows === undefined ? '' : `${count(entry.rows)} photos` }),
        ]),
        ...facts,
        buildElement('div', { className: 'roots-row' }, [
            button('Change location...', 'btn-secondary roots-move', () => openPanel(entry, row)),
            button('Remove...', 'btn-secondary roots-remove', () => openRemoval(entry, row))]),
        buildElement('div', { className: 'roots-panel hidden' }),
    ]);
    return row;
}

function renderRoots(data) {
    dialog.seesOnlyItsOwn = data.sees_only_its_own || '';
    const problem = data.problem ? [buildElement('p', { className: 'validation-error', text: data.problem })] : [];
    if (!data.roots.length) {
        show(dialog.body, [...problem, buildElement('p', { className: 'roots-empty',
            text: 'This library has no root: it holds each photo by its path on this computer.' }), addForm()]);
    } else {
        show(dialog.body, [...problem, buildElement('ul', { className: 'roots-list' }, data.roots.map(rootRow)),
            buildElement('details', { className: 'roots-more roots-another' },
                [buildElement('summary', { text: 'Set another root' }), addForm()])]);
    }
    if (data.busy && data.busy.length) say(`Changing a root waits while ${data.busy.join(' and ')}.`);
}

/** Read the roots and show them. */
export function loadRoots() {
    const token = dialog.token;
    return api.json('/api/roots').then(data => {
        if (stale(token)) return data;
        if (!data || !Array.isArray(data.roots)) {
            show(dialog.body, [buildElement('p', { className: 'validation-error',
                text: (data && data.error) || 'Could not read the roots.' })]);
            return data;
        }
        renderRoots(data);
        return data;
    }).catch(err => {
        console.error('Could not read the roots:', err);
        if (!stale(token)) show(dialog.body, [buildElement('p', { className: 'validation-error', text: 'Could not read the roots.' })]);
        return null;
    });
}

function buildRootsDialog() {
    const close = buildElement('button', { className: 'close-btn', text: TIMES, title: 'Close',
        attrs: { type: 'button', 'aria-label': 'Close' } });
    const done = buildElement('button', { className: 'btn btn-secondary', text: 'Close', attrs: { type: 'button' } });
    dialog.body = buildElement('div', { className: 'modal-body roots-body' });
    dialog.status = buildElement('span', { className: 'roots-status', attrs: { role: 'status' } });
    dialog.modal = buildElement('div', {
        id: 'roots-modal',
        className: 'modal roots-modal hidden',
        attrs: { role: 'dialog', 'aria-modal': 'true', 'aria-labelledby': 'roots-title' },
    }, [
        buildElement('div', { className: 'modal-content roots-content' }, [
            buildElement('div', { className: 'modal-header' }, [
                buildElement('h3', { id: 'roots-title', text: 'Roots' }), close]),
            buildElement('p', { className: 'roots-about', text: 'The library remembers each photo as a root and '
                + 'the path under it; this computer says where each root is. Moving a root changes only that: '
                + 'no photo file and no row. Setting or removing one rewrites the rows under it, as one change.' }),
            dialog.body,
            buildElement('div', { className: 'modal-footer roots-footer' }, [dialog.status, done]),
        ]),
    ]);
    document.body.append(dialog.modal);
    close.addEventListener('click', closeRoots);
    done.addEventListener('click', closeRoots);
}

/** Open the dialog, the roots read now. `changed` is called each time a root was set, moved or removed. */
export function openRoots({ changed = null } = {}) {
    if (!dialog.modal) buildRootsDialog();
    dialog.changed = changed;
    dialog.open = true;
    dialog.token += 1;
    dialog.modal.classList.remove('hidden');
    show(dialog.body, [buildElement('p', { className: 'roots-loading', text: 'Reading the roots...' })]);
    say('');
    holdFocus(dialog.modal, { cancel: closeRoots });
    return loadRoots();
}

export function closeRoots() {
    if (!dialog.modal) return;
    dialog.modal.classList.add('hidden');
    dialog.open = false;
    dialog.token += 1;
    dialog.checking = null;   // a check on its way is let go: its answer paints nothing (`token`)
    releaseFocus(dialog.modal);
}
