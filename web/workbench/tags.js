/**
 * The Tags view of the workbench page (/<library>/workbench/#tags; docs/plans/workbench-cut-3-the-rail.md, cut 3e): the
 * library's tag tree, edited in place (web/common/tag-editor.js). It was the Tag editor, a dialog over each app's page.
 * Name faces from tags is on no page (owner, 2026-12-11: filter by the tag and name the person by hand).
 *
 * The edits queued in the editor go on while another view is shown, and the tree is as it was when this one is shown
 * again, read afresh.
 */
import { buildElement } from './common/dom.js';
import { mountTagEditor } from './common/tag-editor.js';

function showTags(main) {
    main.append(buildElement('div', { className: 'view-header' }, [buildElement('h2', { text: 'Tags' })]));
    mountTagEditor(main);
}

export const tagsView = Object.freeze({ title: 'Tags', show: showTags });
