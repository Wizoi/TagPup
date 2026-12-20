/**
 * New library, the dialog the header pill's New library... opens on both pages (web/common/chrome.js, library.js;
 * docs/plans/set-roots-for-a-library.md).
 * It asks for the library's name and, if the owner gives one, its root: a name and a folder of this PC, typed, or chosen
 * with Browse... at this PC's own door (a folder dialog on its desktop: me.js `this-pc`). The server makes the library holding the root, or refuses, and its sentence is shown here as it is
 * (/api/databases/create, tagpup.services.libraries.create): it says what was made. The root's rules are the server's
 * alone: the page sends what was typed, and offers no name for the root (half of the rule here offered names the server
 * then refused).
 *
 * A second press of Create while one is on its way does nothing, and the dialog stays until the reply: the library may
 * be made by then. `made(reply)` is called once one is, and takes the page to it.
 */
import { api } from './api.js';
import { holdFocus, releaseFocus } from './dialog.js';
import { buildElement } from './dom.js';
import { ruleProblem } from './validate.js';

const dialog = { modal: null, name: null, rootName: null, folder: null, browse: null, create: null, status: null,
    busy: false, made: null };

function say(text) {
    dialog.status.textContent = text || '';
}

function field(label, input) {
    return buildElement('label', { className: 'new-library-field' }, [buildElement('span', { text: label }), input]);
}

function browse() {
    return api.json('/api/browse-folder', { method: 'POST' }).then(data => {
        if (!data || !data.path || !dialog.modal || dialog.modal.classList.contains('hidden')) return;
        dialog.folder.value = data.path;
    }).catch(err => say('Could not browse: ' + err.message));
}

/** What Create sends: the library's name, and the root when either of its boxes holds something. */
function asked() {
    let name = dialog.name.value.trim();
    if (name.endsWith('.db')) name = name.substring(0, name.length - 3);
    const rootName = dialog.rootName.value.trim();
    const folder = dialog.folder.value.trim();
    return { db_name: name, ...(rootName || folder ? { root: { name: rootName, folder } } : {}) };
}

function create() {
    if (dialog.busy) return Promise.resolve(null);
    const body = asked();
    // The server's rule, reserved names and all (tagpup/core/validation.py).
    const refused = body.db_name ? ruleProblem('library name', body.db_name) : 'Give the library a name.';
    if (refused) {
        say(refused);
        return Promise.resolve(null);
    }
    dialog.busy = true;
    dialog.create.disabled = true;
    say(body.root ? 'Making the library and setting its root...' : 'Making the library...');
    return api.json('/api/databases/create', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
    }).then(data => {
        if (data && data.success) {
            if (dialog.made) dialog.made(data);
            return data;
        }
        say((data && data.error) || 'Unknown error');
        return null;
    }).catch(err => {
        // No reply: the library may be made. The same Create again is answered as made (the server's).
        say('No answer from TagPup (' + err.message + '): press Create again.');
        return null;
    }).finally(() => {
        dialog.busy = false;
        dialog.create.disabled = false;
    });
}

function buildDialog() {
    const input = (label, placeholder) => {
        const made = buildElement('input', { attrs: { type: 'text', placeholder, 'aria-label': label, spellcheck: 'false' } });
        made.addEventListener('keydown', (event) => {
            if (event.key === 'Enter') {
                event.preventDefault();
                create();
            }
        });
        return made;
    };
    const button = (text, className, onClick) => {
        const made = buildElement('button', { className, text, attrs: { type: 'button' } });
        made.addEventListener('click', onClick);
        return made;
    };
    dialog.name = input('Library name', 'vacation_2026');
    dialog.rootName = input("Root's name", 'pictures');
    dialog.folder = input("Root's folder", 'D:\\Photos');
    dialog.browse = button('Browse...', 'btn btn-secondary btn-sm', browse);
    dialog.browse.dataset.needs = 'this-pc';   // a folder dialog on this PC's desktop (web/common/me.js)
    dialog.create = button('Create', 'btn btn-primary', create);
    dialog.status = buildElement('span', { className: 'new-library-status', attrs: { role: 'status' } });
    const close = button(String.fromCharCode(0xd7), 'close-btn', closeNewLibrary);
    close.setAttribute('aria-label', 'Close');
    dialog.modal = buildElement('div', {
        id: 'new-library-modal',
        className: 'modal new-library-modal hidden',
        attrs: { role: 'dialog', 'aria-modal': 'true', 'aria-labelledby': 'new-library-title' },
    }, [
        buildElement('div', { className: 'modal-content new-library-content' }, [
            buildElement('div', { className: 'modal-header' }, [
                buildElement('h3', { id: 'new-library-title', text: 'New library' }), close]),
            buildElement('div', { className: 'modal-body new-library-body' }, [
                field('Name (letters, numbers, _ and -)', dialog.name),
                buildElement('h4', { text: 'Root folder' }),
                buildElement('p', { className: 'new-library-about', text: 'The folder its photos are under, named, so '
                    + "the library holds each photo's path by the root's name: leave both empty for none." }),
                field("Root's name", dialog.rootName),
                buildElement('div', { className: 'new-library-folder' }, [field('Folder', dialog.folder), dialog.browse]),
            ]),
            buildElement('div', { className: 'modal-footer new-library-footer' }, [
                dialog.status, button('Cancel', 'btn btn-secondary', closeNewLibrary), dialog.create]),
        ]),
    ]);
    document.body.append(dialog.modal);
}

/** Open the dialog, empty; `made(reply)` once the server has made a library. */
export function openNewLibrary({ made } = {}) {
    if (!dialog.modal) buildDialog();
    dialog.made = made || null;
    for (const box of [dialog.name, dialog.rootName, dialog.folder]) box.value = '';
    say('');
    dialog.modal.classList.remove('hidden');
    holdFocus(dialog.modal, { cancel: closeNewLibrary, focus: dialog.name });
}

/** Close it; not while a Create is on its way (the library may be made: its reply takes the page there). */
export function closeNewLibrary() {
    if (!dialog.modal || dialog.busy) return;
    dialog.modal.classList.add('hidden');
    releaseFocus(dialog.modal);
}
