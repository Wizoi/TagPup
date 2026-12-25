/**
 * Settings, a view of the workbench page (/<library>/workbench/#settings; docs/plans/workbench-cut-3-the-rail.md, cut 3c;
 * DECISIONS 2026-12-08, SETTINGS ARE ONE PAGE OF THE LIBRARY): every group of the library's settings, the same on
 * either door, with "This browser" (the Light theme) at its top, the library's Roots and Manage folders, the home's
 * Connected accounts (connected.js: this PC's clients of the services; the accounts themselves are a gathering's, its
 * gear), and which version of TagPup answers; Elsewhere, the library's other pages (History).
 *
 * The groups are made from what the server says of each setting (/api/settings: its label, type, value, default, info
 * text, whether it is locked and what changing it does -- tagpup.core.validation.SETTINGS), so a setting declared there
 * appears here without a line of this file changing. Each value is checked as it is typed against the rules /api/rules
 * publishes (validate.js), and the server checks it again before it writes; until both are read, nothing can be saved.
 * A read that fails says so, with Try again; a reply to a read asked before the last is dropped.
 *
 * A setting whose change has consequences is locked: shown, not editable. Its group opens only through Change...,
 * which lists each consequence with a box to tick; Save is enabled only once every box of every group opened is
 * ticked. A change is saved as one change of the library's journal, which History can undo, and after a locked one is
 * saved the page loads again. "This browser" is the screen's, not the library's: it applies at once, outside Save, is
 * never journaled, and is kept for every page of this PC by web/common/theme-early.js.
 *
 * Leaving with a change not saved -- another library from the pill, another page or view from the rail, Back -- asks
 * once: Save, Discard or Stay (`leaving`); closing the tab or loading it again is the browser's own question. A
 * library made a moment ago opens here, and Manage folders opens over it once, at its root (library.js).
 */
import { api } from './common/api.js';
import { holdFocus, releaseFocus, tellOwner } from './common/dialog.js';
import { buildElement, replaceContent } from './common/dom.js';
import { connectedSection } from './connected.js';
import { openFolderManager } from './common/folder-manager.js';
import { NEW_LIBRARY_LINE, takeNewLibraryWelcome } from './common/library.js';
import { adminAddress, pageAddress } from './common/rail.js';
import { openRoots } from './common/roots-dialog.js';
import { choicesOf, loadRules, ruleProblem } from './common/validate.js';
import { state } from './state.js';

const TRUE_WORDS = ['true', 'yes', 'on', '1'];

/** A setting's value as the input shows it, and back: a boolean as a checkbox. */
function inputValue(setting, input) {
    if (setting.type === 'boolean') return input.checked ? 'true' : 'false';
    return input.value;
}

function shownValue(setting) {
    if (setting.type === 'boolean') {
        return TRUE_WORDS.includes(String(setting.value).trim().toLowerCase()) ? 'true' : 'false';
    }
    return setting.value;
}

function say(text) {
    const parts = state.settings.parts;
    if (parts) parts.status.textContent = text || '';
}

/** The settings whose value the page now holds differently from the library: key -> value. */
function changedValues() {
    const changed = {};
    for (const [key, field] of state.settings.fields) {
        const now = inputValue(field.setting, field.input);
        if (now.trim() !== String(shownValue(field.setting)).trim()) changed[key] = now;
    }
    return changed;
}

/** Does the page hold a change of the library's settings not saved, which leaving it would lose? */
export function unsaved() {
    const { parts, left } = state.settings;
    return Boolean(parts) && parts.groups.isConnected && !left && Object.keys(changedValues()).length > 0;
}

/** Why Save cannot be pressed now, '' when nothing changed, or null when it can. */
function whyNotSave() {
    let problems = 0;
    for (const [, field] of state.settings.fields) {
        const problem = ruleProblem(field.setting.kind, inputValue(field.setting, field.input));
        field.problem.textContent = problem || '';
        field.problem.classList.toggle('hidden', !problem);
        if (problem) problems += 1;
    }
    if (problems) return 'Correct the values marked above.';
    for (const [, boxes] of state.settings.opened) {
        if (boxes.some(box => !box.checked)) return 'Tick each consequence to change a locked setting.';
    }
    if (!Object.keys(changedValues()).length) return '';
    return null;
}

/** Enable Save and Discard when something changed, every value may be set, and every consequence is ticked. */
function refreshSave() {
    const { parts, saving } = state.settings;
    if (!parts) return;
    const why = whyNotSave();
    parts.save.disabled = why !== null || saving;
    parts.save.title = why || 'Save the changed settings to this library';
    parts.discard.disabled = saving || !Object.keys(changedValues()).length;
}

function lockGroup(group, locked) {
    for (const setting of group.settings) {
        const field = state.settings.fields.get(setting.key);
        if (!field) continue;
        // A checkbox and a list of choices cannot be read-only: they are disabled.
        if (setting.type === 'boolean' || field.input.tagName === 'SELECT') field.input.disabled = locked;
        else field.input.readOnly = locked;
        field.input.setAttribute('aria-readonly', locked ? 'true' : 'false');
    }
}

/** Change...: the group's fields become editable, and its consequences are listed to tick. */
function openLockedGroup(group, section, button) {
    if (state.settings.opened.has(group.name)) return;
    const boxes = [];
    const list = buildElement('ul', { className: 'settings-consequences' });
    group.consequences.forEach((text, i) => {
        const box = buildElement('input', {
            attrs: { type: 'checkbox', id: `settings-${group.name}-consequence-${i}` },
            data: { consequence: String(i) },
        });
        box.addEventListener('change', refreshSave);
        boxes.push(box);
        list.append(buildElement('li', {}, [
            buildElement('label', { attrs: { for: box.id } }, [box, buildElement('span', { text })]),
        ]));
    });
    button.after(buildElement('div', { className: 'settings-change-notice', attrs: { role: 'group' } }, [
        buildElement('p', { text: `Changing ${group.title.toLowerCase()} means:` }),
        list,
    ]));
    button.disabled = true;
    state.settings.opened.set(group.name, boxes);
    lockGroup(group, false);
    const first = group.settings.map(s => state.settings.fields.get(s.key)).find(Boolean);
    if (first) first.input.focus();
    section.classList.add('settings-group-open');
    refreshSave();
}

function settingRow(setting) {
    const id = `setting-${setting.key.replace(/[^A-Za-z0-9_-]/g, '-')}`;
    // A setting whose rule names its choices (`one_of`: the face model) is chosen from them, the rules' own list.
    const choices = choicesOf(setting.kind);
    let input;
    if (choices) {
        input = buildElement('select', { id, className: 'settings-input' },
            choices.map(choice => buildElement('option', { text: choice, attrs: { value: choice } })));
        input.value = setting.value;
    } else if (setting.type === 'boolean') {
        input = buildElement('input', { id, attrs: { type: 'checkbox' } });
        input.checked = shownValue(setting) === 'true';
    } else if (setting.key === 'candidates.tags' || setting.type === 'folders') {
        // Folders are one a line (the validator's `folders`), and a name may hold a comma.
        input = buildElement('textarea', { id, className: 'settings-input', attrs: { rows: 3, spellcheck: 'false' } });
        input.value = setting.value;
    } else {
        input = buildElement('input', { id, className: 'settings-input', attrs: { type: 'text', spellcheck: 'false' } });
        input.value = setting.value;
    }
    input.dataset.setting = setting.key;
    const infoId = `${id}-info`;
    const info = buildElement('p', { id: infoId, className: 'settings-info hidden', text: setting.info });
    const infoButton = buildElement('button', {
        className: 'settings-info-button',
        text: 'i',
        title: `About ${setting.label}`,
        attrs: { type: 'button', 'aria-label': `About ${setting.label}`, 'aria-expanded': 'false', 'aria-controls': infoId },
        data: { info: setting.key },
    });
    infoButton.addEventListener('click', () => {
        const showing = info.classList.toggle('hidden') === false;
        infoButton.setAttribute('aria-expanded', showing ? 'true' : 'false');
    });
    const problem = buildElement('div', { className: 'validation-error hidden', attrs: { role: 'alert' } });
    input.addEventListener('input', refreshSave);
    input.addEventListener('change', refreshSave);
    state.settings.fields.set(setting.key, { setting, input, problem });
    return buildElement('div', { className: 'settings-row', data: { key: setting.key } }, [
        buildElement('div', { className: 'settings-label' }, [
            buildElement('label', { text: setting.label, attrs: { for: id } }),
            infoButton,
        ]),
        input,
        problem,
        info,
    ]);
}

function groupSection(group) {
    const section = buildElement('section', { className: 'settings-group', data: { group: group.name } }, [
        buildElement('h3', { text: group.title }),
    ]);
    for (const setting of group.settings) section.append(settingRow(setting));
    if (group.locked) {
        section.classList.add('settings-group-locked');
        lockGroup(group, true);
        const button = buildElement('button', {
            className: 'btn btn-secondary btn-sm settings-change',
            text: 'Change...',
            title: `Change ${group.title.toLowerCase()}: see what it means first`,
            attrs: { type: 'button' },
            data: { group: group.name },
        });
        button.addEventListener('click', () => openLockedGroup(group, section, button));
        section.append(button);
    }
    return section;
}

/** Show `data` (/api/settings' answer) as the library holds it: what was typed and ticked here is let go. */
function renderSettings(data) {
    state.settings.data = data;
    state.settings.fields = new Map();
    state.settings.opened = new Map();
    replaceContent(state.settings.parts.groups, ...data.groups.map(groupSection));
    refreshSave();
}

/** What could not be read, and Try again. */
function failed(text) {
    const again = buildElement('button', { className: 'btn btn-secondary btn-sm', text: 'Try again', attrs: { type: 'button' } });
    again.addEventListener('click', readSettings);
    replaceContent(state.settings.parts.groups, buildElement('p', { className: 'validation-error', text }), again);
}

/**
 * Read the library's settings and the rules to check them by, and show them. One read at a time is shown: a reply to
 * a read asked before the last (Try again pressed twice, a save's read again) is dropped.
 */
function readSettings() {
    const read = ++state.settings.reads;
    const current = () => read === state.settings.reads && state.settings.parts;
    state.settings.fields = new Map();
    replaceContent(state.settings.parts.groups, buildElement('p', { className: 'settings-loading', text: 'Reading the settings...' }));
    refreshSave();
    return Promise.all([api.json('/api/settings'), loadRules()])
        .then(([data, rules]) => {
            if (!current()) return;
            if (!data || !Array.isArray(data.groups)) {
                failed((data && data.error) || 'Could not read the settings.');
            } else if (!rules) {
                failed('Could not read the rules the settings are checked by.');
            } else {
                renderSettings(data);
            }
        })
        .catch(err => {
            if (!current()) return;
            console.error('Could not read the settings:', err);
            failed('Could not read the settings.');
        });
}

/**
 * The locked groups whose every consequence the owner ticked: what the save names as acknowledged. The server refuses
 * a change to a locked setting without it (tagpup.services.settings.change), so the lock holds for every caller.
 */
function acknowledgedGroups() {
    return [...state.settings.opened]
        .filter(([, boxes]) => boxes.every(box => box.checked))
        .map(([name]) => name);
}

/**
 * Save what changed, as one change of the library's journal: then the page loads again after a locked one, or reads
 * the settings again. `leaving`: the page is about to go, so it does neither. Resolves the server's reply when it
 * saved, else null.
 */
export function saveSettings({ leaving = false } = {}) {
    const values = changedValues();
    if (state.settings.saving || whyNotSave() !== null) return Promise.resolve(null);
    state.settings.saving = true;
    refreshSave();
    say('Saving...');
    return api.json('/api/settings', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ values, acknowledged: acknowledgedGroups() }),
    }).then(async result => {
        state.settings.saving = false;
        if (!result || !result.success) {
            say((result && result.error) || 'The settings were not saved.');
            refreshSave();
            return null;
        }
        // A switch of the photo model says what the photos hold under the new one: read before the page goes.
        if (result.photo_vectors && result.photo_vectors.said) await tellOwner(result.photo_vectors.said);
        const done = result.changed ? `Saved ${result.changed} setting(s).` : 'Nothing needed saving.';
        if (leaving || result.locked) {
            state.settings.left = true;   // saved: nothing here is lost by going
            say(leaving ? done : 'Saved. Loading the page again...');
            if (!leaving) window.location.reload();
            return result;
        }
        return readSettings().then(() => {
            say(done);
            return result;
        });
    }).catch(err => {
        state.settings.saving = false;
        console.error('Could not save the settings:', err);
        say('The settings were not saved.');
        refreshSave();
        return null;
    });
}

/** "Save the changed settings?": Save, Discard or Stay. Save is focused, Escape stays. Resolves the choice. */
function askToLeave(where) {
    return new Promise((resolve) => {
        const count = Object.keys(changedValues()).length;
        const choice = (value, words, primary) => buildElement('button', {
            className: `btn ${primary ? 'btn-primary' : 'btn-secondary'}`, text: words,
            attrs: { type: 'button' }, data: { choice: value },
        });
        const buttons = [choice('stay', 'Stay'), choice('discard', 'Discard'), choice('save', 'Save', true)];
        const modal = buildElement('div', {
            className: 'modal settings-leave-modal',
            attrs: { role: 'dialog', 'aria-modal': 'true', 'aria-labelledby': 'settings-leave-title' },
        }, [buildElement('div', { className: 'settings-leave-content' }, [
            buildElement('h3', { id: 'settings-leave-title', text: 'Save the changed settings?' }),
            buildElement('p', { text: `${count} setting(s) changed here ${count === 1 ? 'is' : 'are'} not saved, and `
                + `${where} would leave ${count === 1 ? 'it' : 'them'} behind.` }),
            buildElement('div', { className: 'modal-footer' }, buttons),
        ])]);
        document.body.append(modal);
        const close = (value) => {
            modal.remove();
            releaseFocus(modal);
            resolve(value);
        };
        buttons.forEach(button => button.addEventListener('click', () => close(button.dataset.choice)));
        holdFocus(modal, { cancel: () => close('stay'), focus: buttons[2] });
    });
}

/**
 * The page's question before it is left, or the view changed (views.js `beforeLeaving`; `why.page` the rail's
 * destination): nothing changed goes at once; a save still being sent stays, saying so; else Save, Discard or Stay.
 * Asked once by the page's way out (chrome.js `leaving`), which keeps the last way out chosen while it is asked. Save
 * goes only once it is saved.
 */
export function leaving(go, stay, why) {
    const s = state.settings;
    if (s.saving) {
        say('The settings are being saved: wait for them before leaving.');
        stay();
        return;
    }
    if (!unsaved()) {
        go();
        return;
    }
    askToLeave(why && why.page ? `going to ${why.page}` : 'leaving this page').then((choice) => {
        if (choice === 'discard') {
            renderSettings(s.data);   // what the library holds again: nothing left to lose
            go();
        } else if (choice === 'save') {
            saveSettings({ leaving: true }).then(result => (result ? go() : stay()));
        } else {
            stay();
        }
    });
}

/**
 * A folder typed or browsed to in Manage folders' Open: shown on TagPup's Browse of this library (its `?path=` address,
 * folder.js openFolder), to look at, never added; asked first with a change not saved, as the rail's moves are.
 */
function openOnBrowse(path, close) {
    const address = new URL(pageAddress('tagpup'), window.location.href);
    address.searchParams.set('path', path);
    leaving(() => {
        close();
        window.location.href = address.href;
    }, () => {}, { page: 'Browse' });
}

/** Manage folders over the page; a library just made opens it at its root (`welcome`). */
function manageFolders(welcome, parent) {
    openFolderManager({ welcome, parent, open: openOnBrowse });
}

function browserSection() {
    const light = buildElement('input', { id: 'setting-theme-light', attrs: { type: 'checkbox' } });
    light.checked = window.tagpupTheme.current() === 'light';
    light.addEventListener('change', () => window.tagpupTheme.choose(light.checked ? 'light' : 'dark'));
    return buildElement('section', { className: 'settings-browser' }, [
        buildElement('h3', { text: 'This browser' }),
        buildElement('label', { className: 'settings-check', attrs: { for: light.id } }, [light, 'Light theme']),
        buildElement('p', { className: 'settings-info',
            text: 'Every TagPup page in this browser, in every library. It applies now; nothing to save.' }),
    ]);
}

function foldersSection() {
    const button = (text, title, open, needs) => {
        const made = buildElement('button', { className: 'btn btn-secondary', text, title, attrs: { type: 'button' } });
        if (needs) made.dataset.needs = needs;   // web/common/me.js
        made.addEventListener('click', () => open());
        return made;
    };
    return buildElement('section', { className: 'settings-folders' }, [
        buildElement('h3', { text: 'Folders' }),
        buildElement('div', { className: 'settings-buttons' }, [
            button('Roots...', 'The folders this library holds its photos under, by name, and where this computer keeps each',
                openRoots, 'admin'),
            button('Manage folders...', 'Add folders to this library and index them, or remove one from it (its photo '
                + 'files stay)', () => manageFolders()),
        ]),
    ]);
}

/** The library's other places in Admin: a link each, left as the rail's are (asked first with a change not saved). */
function elsewhereSection() {
    const row = (hash, text, info) => buildElement('li', {}, [
        buildElement('a', { className: 'settings-elsewhere-link', text, attrs: { href: hash } }),
        buildElement('span', { className: 'settings-info', text: ` ${info}` }),
    ]);
    return buildElement('section', { className: 'settings-elsewhere' }, [
        buildElement('h3', { text: 'Elsewhere' }),
        buildElement('ul', { className: 'settings-elsewhere-list' }, [
            row(adminAddress('activity', 'changes'), 'History', "The library's last changes, each settings change among them, and Undo beside each."),
        ]),
    ]);
}

/** Which version of TagPup answers, from /api/server's `version`: the installed one's name, or none run from its code. */
function versionText(status) {
    if (!status || typeof status !== 'object' || !('version' in status)) return '';
    return status.version ? `TagPup ${status.version}` : 'TagPup, run from its code folder';
}

function aboutSection() {
    const line = buildElement('p', { className: 'settings-version', text: '' });
    api.json('/api/server')
        .then(status => { line.textContent = versionText(status); })
        .catch(() => { line.textContent = 'Could not ask which version of TagPup answers.'; });
    return buildElement('section', { className: 'settings-about' }, [buildElement('h3', { text: 'About' }), line]);
}

/** The view: This browser, the library's settings and Save, its folders, Connected accounts, About. */
function show(main) {
    const save = buildElement('button', { id: 'btn-settings-save', className: 'btn btn-primary', text: 'Save',
        attrs: { type: 'button', disabled: true } });
    const discard = buildElement('button', { className: 'btn btn-secondary', text: 'Discard',
        title: 'Show the settings as the library holds them', attrs: { type: 'button', disabled: true } });
    const status = buildElement('span', { className: 'settings-status', attrs: { role: 'status' } });
    const groups = buildElement('div', { className: 'settings-groups' });
    Object.assign(state.settings, { parts: { save, discard, status, groups }, saving: false, left: false });
    save.addEventListener('click', () => saveSettings());
    discard.addEventListener('click', () => {
        renderSettings(state.settings.data);
        say('');
    });
    main.append(buildElement('div', { className: 'settings-page' }, [
        buildElement('h2', { text: 'Settings' }),
        browserSection(),
        buildElement('section', { className: 'settings-library' }, [
            groups,
            buildElement('div', { className: 'settings-footer' }, [status, discard, save]),
        ]),
        foldersSection(),
        connectedSection(),
        elsewhereSection(),
        aboutSection(),
    ]));
    readSettings();
    const welcome = takeNewLibraryWelcome();
    if (welcome) manageFolders(NEW_LIBRARY_LINE, welcome.folder);
}

/** The browser's own question when the tab is closed or loaded again with a change not saved. */
export function wireSettings() {
    window.addEventListener('beforeunload', (event) => {
        if (!unsaved()) return;
        event.preventDefault();
        event.returnValue = '';
    });
}

export const settingsView = { title: 'Settings', show, leaving };
