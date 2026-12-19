/**
 * A folder of the library chosen on a gathering's steps on the TagPup page (docs/plans/gather-redesign.md, V3; ported from
 * web/workbench/gather-new.js folderChooser): a path typed, one of the library's folders offered as it is typed (its folders
 * holding photos, GET /api/folder/indexed, read once a page: another library is another page), or Browse... at this PC. The
 * Name step's Inside and A folder you have, a backfill's Create folder, and Choose the folder after a Save found its folder
 * gone. A list that cannot be read offers nothing and says why: the field still takes a path typed.
 */
import { api, failureSaid } from './common/api.js';
import { buildElement, replaceContent } from './common/dom.js';
import { can } from './common/me.js';
import { state } from './state.js';

/** The library's folders holding photos, as their paths; a failed read is asked again by the next field. */
export function libraryFolders() {
    if (!state.gatherName.folders) {
        state.gatherName.folders = api.fetch('/api/folder/indexed').then(res => api.answered(res, 'The server did not answer.'))
            .then(reply => reply.folders.filter(each => each.own_photos > 0).map(each => each.path));
        state.gatherName.folders.catch(() => { state.gatherName.folders = null; });
    }
    return state.gatherName.folders;
}

/**
 * A folder field: `{ input, row }`. `listId` names its list, `value` is typed in it, `shown()` says whether it is still on
 * the page (a pick or a list after it was left is dropped), `said(text)` says a picker that did not open or a list unread.
 */
export function folderField({ listId, value = '', label, shown, said }) {
    const input = buildElement('input', { className: 'gather-name-input', attrs: { type: 'text', list: listId, value,
        placeholder: 'D:\\Photos\\2026', 'aria-label': label } });
    const folders = buildElement('datalist', { attrs: { id: listId } });
    const browse = can('this-pc') ? buildElement('button', { className: 'btn btn-secondary btn-sm', text: 'Browse...', attrs: { type: 'button' } }) : null;
    if (browse) {
        browse.addEventListener('click', () => api.json('/api/browse-folder', { method: 'POST' }).then((data) => {
            if (!shown() || !data || !data.path) return;
            input.value = data.path;
            input.dispatchEvent(new Event('change'));
        }, err => said(failureSaid(err, 'The folder picker did not open.'))));
    }
    libraryFolders().then((paths) => {
        if (shown()) replaceContent(folders, ...paths.map(path => buildElement('option', { attrs: { value: path } })));
    }, (err) => {
        if (shown()) said(`The library's folders could not be listed (${failureSaid(err, 'the server did not answer').replace(/\.$/, '')}): type the folder's path.`);
    });
    return { input, row: buildElement('span', { className: 'gather-field-row' }, [input, browse, folders]) };
}
