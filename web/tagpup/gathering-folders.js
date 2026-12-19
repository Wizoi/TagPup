/**
 * A folder of the library chosen on a gathering's steps on the TagPup page (docs/plans/gather-redesign.md, V3; ported from
 * the workbench's New gathering folder chooser, whose page is gone: V4): a path typed, one of the library's folders offered as it is typed (GET
 * /api/folder/indexed, read again each time the Name step or the suggested folders are drawn, so a folder made or added
 * since is offered; another library is another page), or Browse... at this PC. A new folder's place (the Name step's Inside,
 * Create folder's) offers the folders holding no photos of their own (a year folder, never a gallery), as photos.folder_to_make takes;
 * the gathering's own folder (A folder you have, Choose the folder) those holding photos of their own. A list that cannot be
 * read offers nothing and says why: the field still takes a path typed.
 */
import { api, failureSaid } from './common/api.js';
import { buildElement, replaceContent } from './common/dom.js';
import { can } from './common/me.js';
import { state } from './state.js';

/** The library's folders as /api/folder/indexed lists them ({ path, photos, own_photos }); a failed read is asked again by
 * the next field. */
function libraryFolders() {
    if (!state.gatherName.folders) {
        state.gatherName.folders = api.fetch('/api/folder/indexed').then(res => api.answered(res, 'The server did not answer.'))
            .then(reply => reply.folders);
        state.gatherName.folders.catch(() => { state.gatherName.folders = null; });
    }
    return state.gatherName.folders;
}

/** The next field reads the library's folders again: the Name step or the suggested folders drawn anew. */
export function forgetFolders() {
    state.gatherName.folders = null;
}

/**
 * A folder field: `{ input, row }`. `listId` names its list, `value` is typed in it, `place` offers a new folder's place
 * (the folders holding none of their own) rather than the gathering's folder, `shown()` says whether it is still on the page (a pick or a list
 * after it was left is dropped), `said(text)` says a picker that did not open or a list unread.
 */
export function folderField({ listId, value = '', label, place = false, shown, said }) {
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
    libraryFolders().then((listed) => {
        if (shown()) {
            replaceContent(folders, ...listed.filter(each => (place ? each.own_photos === 0 : each.own_photos > 0))
                .map(each => buildElement('option', { attrs: { value: each.path } })));
        }
    }, (err) => {
        if (shown()) said(`The library's folders could not be listed (${failureSaid(err, 'the server did not answer').replace(/\.$/, '')}): type the folder's path.`);
    });
    return { input, row: buildElement('span', { className: 'gather-field-row' }, [input, browse, folders]) };
}
