/**
 * The Folders section of Settings, This library (settings.js; docs/plans/admin-redesign.md, AR12): the folders the
 * library's photos live under and those it ignores, shown, each changed by its dialog alone -- Change folders...
 * (common/roots-dialog.js) and Manage folders... (common/folder-manager.js), which check a change before it is made.
 *
 * They are no field of the page: nothing here is in `state.settings.fields`, so Save never sends them and nothing puts
 * them back to their default, which is empty and would take every folder out of the library. The section stands whether
 * or not the settings could be read: a library whose root this computer does not place is put right by its dialog.
 */
import { api } from './common/api.js';
import { buildElement, replaceContent } from './common/dom.js';
import { state } from './state.js';

const ROWS = [
    { key: 'library.roots', label: 'Library folders', button: 'Change folders...', dialog: 'change', needs: 'admin',
      hint: 'Where its photos are, which a sync walks. Changed through Change folders..., which shows what a change '
          + 'does before it is made.',
      none: 'None set: a sync keeps the folders the library already holds in step.' },
    { key: 'library.ignored', label: 'Ignored folders', button: 'Manage folders...', dialog: 'manage',
      hint: 'Never indexed, never offered by a sync. Changed through Manage folders..., which adds folders to the '
          + 'library or removes them from it.',
      none: 'None' },
];

/** Is `setting` one of folders, which this section shows and no field ever holds? */
export const ofFolders = setting => setting.type === 'folders';

/** Put what `nodesOf` makes of each row in its place. */
function fill(nodesOf) {
    const { folders } = state.settings.parts;
    for (const row of ROWS) replaceContent(folders[row.key], ...nodesOf(row));
}

/** Show the folders of `data`, /api/settings' answer. */
export function showFolders(data) {
    const held = new Map(data.groups.flatMap(group => group.settings).filter(ofFolders).map(each => [each.key, each.value]));
    fill(({ key, none }) => {
        const folders = (held.get(key) || '').split('\n').filter(line => line.trim());
        if (!folders.length) return [none];
        const list = buildElement('ul', { className: 'settings-paths' }, folders.map(text => buildElement('li', { text })));
        if (key === 'library.roots') return [list];
        return [buildElement('details', {}, [
            buildElement('summary', { text: `${folders.length} folder${folders.length === 1 ? '' : 's'}` }), list])];
    });
}

/** Say `text` in the place of the folders: they are being read, or could not be. */
export const sayOfFolders = text => fill(() => [text]);

/**
 * A dialog changed the folders: read them again and show them, whatever is typed on the page kept. With no setting shown
 * yet (being read, or not read) the whole page is read again, `readAll`.
 */
export function readFoldersAgain(readAll) {
    const s = state.settings;
    if (!s.fields.size) return readAll();
    const read = ++s.reads;
    const failed = (why) => {
        const again = buildElement('button', { className: 'btn btn-secondary btn-sm', text: 'Try again', attrs: { type: 'button' } });
        again.addEventListener('click', () => readFoldersAgain(readAll));
        sayOfFolders('Changed, and not read again yet.');
        s.parts.folders['library.roots'].append(` ${why} `, again);
    };
    return api.json('/api/settings').then((data) => {
        if (read !== s.reads) return;
        if (data && Array.isArray(data.groups)) showFolders(data);
        else failed((data && data.error) || 'Could not read the settings.');
    }).catch((err) => {
        if (read !== s.reads) return;
        console.error('Could not read the folders again:', err);
        failed('Could not read the settings.');
    });
}

/** The section, and the places its folders go (`parts.folders`); `dialogs` opens each row's: { change, manage }. */
export function foldersSection(dialogs) {
    const places = {};
    const rows = ROWS.map((row) => {
        const button = buildElement('button', { className: 'btn btn-secondary btn-sm', text: row.button, attrs: { type: 'button' } });
        if (row.needs) button.dataset.needs = row.needs;   // web/common/me.js
        button.addEventListener('click', () => dialogs[row.dialog]());
        places[row.key] = buildElement('div', { className: 'settings-held' });
        return buildElement('div', { className: 'settings-row', data: { folders: row.key } }, [
            buildElement('div', {}, [
                buildElement('div', { className: 'settings-label', text: row.label }),
                buildElement('p', { className: 'settings-info', text: row.hint }),
            ]),
            buildElement('div', { className: 'settings-control' }, [places[row.key], button]),
        ]);
    });
    return { places, section: buildElement('section', { className: 'settings-folders' }, [
        buildElement('h3', { text: 'Folders' }), ...rows]) };
}
