/**
 * The tag editor: the tag tree, its search, and adding, renaming, flagging and deleting its nodes, over the tree's
 * routes, which both apps serve (tagpup/web/taxonomy_routes.py). It is the Tags page of the library
 * (/<library>/workbench/#tags, web/workbench/tags.js; docs/plans/workbench-cut-3-the-rail.md, cut 3e), mounted there by
 * mountTagEditor. It was a dialog over each app's page, over a tree the page lent it, telling the
 * page after each edit; now it reads the tree itself, when it is shown and after each edit, says what it does in its
 * own status line, and stamps each edit it sends, so a page that shows tags reads them again when it is shown again
 * after one (web/common/changed-elsewhere.js). Its look is web/common/tag-editor.css.
 *
 * The edits go to the server one at a time, in the order asked (enqueue), from this page's memory: leaving the page
 * while one is queued or under way asks first (beforeunload), and another view of the page shown meanwhile leaves them
 * going, the rows as they were when the Tags view is shown again.
 */
import { icon } from './icons.js';
import { api } from './api.js';
import { askName, askOwner, holdFocus, holdWhileAsked, releaseFocus, tellOwner } from './dialog.js';
import { joinTag, nameProblem, tagProblem } from './vocabulary.js';
import { createTagTree } from './tag-tree.js';
import { whileChanging } from './changed-elsewhere.js';

/** What makes a name more than one level, as the server reads it (tagpup.core.vocabulary.segments). */
const PATH_SEPARATORS = /[/|\\]/;
const NOTICE_MS = 6000;

/**
 * The editor, built on its first mount and kept: its elements, and the tree (web/common/tag-tree.js), which holds the
 * nodes as shown, the open branches and the patches, so what was open is open still when it is shown again. `nodes` is
 * the tree as last read, `reads` counts the reads asked (a reply to one asked before another is dropped), `unread` the
 * words of the last read's failure ('' when it was read), `loaded` whether a read ever answered.
 */
const tagEditor = {
    nodes: [],
    reads: 0,
    unread: '',
    loaded: false,
    view: null,
    scrolled: 0,
    notice: null,
    noticeTimer: null,
    tail: Promise.resolve(),
    inflight: 0,
    failed: false,
    made: 0,
    root: null,
    search: null,
    tree: null,
    status: null,
    problem: null,
};

/** Read the tree from the server; a failure keeps the tree last read and is said with Try again (paintProblem). */
function reloadTree() {
    const asked = ++tagEditor.reads;
    return api.json('/api/taxonomy/tree')
        .then((data) => {
            if (!Array.isArray(data)) throw new Error((data && data.error) || 'the server did not answer');
            if (asked !== tagEditor.reads) return;
            tagEditor.nodes = data;
            tagEditor.unread = '';
            tagEditor.loaded = true;
        })
        .catch((err) => {
            console.error('Could not read the tag tree:', err);
            if (asked === tagEditor.reads) tagEditor.unread = (err && err.message) || String(err);
        })
        .then(paintProblem);
}

/** Whether the tree could be read, said above it, with Try again; the tree shown stays as it is. */
function paintProblem() {
    const { unread, loaded, problem } = tagEditor;
    problem.hidden = !unread;
    problem.firstChild.textContent = !unread ? ''
        : loaded ? `The tags could not be read again (${unread}): what is shown may be out of date. `
            : `The tags could not be read (${unread}). `;
}

function editorSay(text) {
    tagEditor.status.textContent = text === 'Ready' ? '' : text;
}

/**
 * Bring the tree shown in step with the tree read: by what differs, so what is open, scrolled to and focused stays.
 * Nothing read yet (the first read failed) shows nothing.
 */
function syncTree() {
    if (!tagEditor.loaded) return;
    const view = tagEditor.view;
    if (view.size() === 0) {
        view.load(tagEditor.nodes);
        view.applyFilter(tagEditor.search.value);
        return;
    }
    view.reconcile(tagEditor.nodes);
}

/** Read the tree again and show what differs: after an edit, a refusal. */
export function readTagTree() {
    return reloadTree().then(syncTree);
}

function editorElement(tag, className, text) {
    const el = document.createElement(tag);
    if (className) el.className = className;
    if (text !== undefined) el.textContent = text;
    return el;
}

/** The editor's markup, built once, on its first mount. */
function buildTagEditor() {
    const root = editorElement('section', 'tag-editor tag-editor-page');
    root.id = 'tag-editor';
    root.setAttribute('aria-label', 'Tag tree');

    const controls = editorElement('div', 'taxonomy-controls');
    const search = editorElement('input', 'taxonomy-search-input');
    search.id = 'taxonomy-search-input';
    search.type = 'text';
    search.placeholder = 'Search taxonomy tags...';
    const btnAddRoot = editorElement('button', 'btn btn-primary', 'Add Root Category');
    btnAddRoot.prepend(icon('plus'), ' ');
    btnAddRoot.id = 'btn-taxonomy-add-root';
    controls.append(search, btnAddRoot);
    const problem = editorElement('p', 'tag-editor-problem');
    problem.setAttribute('role', 'alert');
    problem.hidden = true;
    const retry = editorElement('button', 'btn btn-secondary', 'Try again');
    retry.type = 'button';
    problem.append(document.createTextNode(''), retry);
    const note = editorElement('div', 'tag-editor-notice');
    note.setAttribute('role', 'status');
    const tree = editorElement('div', 'tag-editor-tree');
    tree.id = 'taxonomy-tree-container';
    const status = editorElement('p', 'tag-editor-status');
    status.setAttribute('role', 'status');
    root.append(controls, problem, note, tree, status);

    btnAddRoot.addEventListener('click', () => holdWhileAsked(btnAddRoot, async () => {
        const name = await askName('Name of the new root category');
        if (!name) return;
        const faces = await askOwner({
            title: `Enable Face Matching for "${name}"?`, text: 'For people or pets: their faces are matched to the tags under it.',
            choices: [['cancel', 'Cancel'], ['plain', 'Without'], ['faces', 'With face matching']], primary: 'faces', cancel: 'cancel',
        });
        if (faces !== 'cancel') await createTaxonomyNode(name, null, faces === 'faces' ? 1 : 0);
    }));
    search.addEventListener('input', () => {
        tagEditor.view.applyFilter(search.value);
    });
    retry.addEventListener('click', readTagTree);
    // Where the tree was scrolled to, for when the view is shown again (it is taken out of the page meanwhile).
    tree.addEventListener('scroll', () => { tagEditor.scrolled = tree.scrollTop; });
    // The changes queued here are in this page's memory only: closing it loses the ones not yet sent.
    window.addEventListener('beforeunload', (e) => {
        if (tagEditor.inflight === 0) return;
        e.preventDefault();
        e.returnValue = 'Tag changes are still being sent to the server';
    });

    Object.assign(tagEditor, { root, search, tree, status, problem, notice: note });
    tagEditor.view = createTagTree(tree, {
        add: askNewChild,
        rename: askNewName,
        remove: id => deleteTaxonomyNode(id, tagEditor.view.node(id).tag),
        flag: updateTaxonomyNode,
    });
}

/**
 * The Add button of a node: ask for the name, then make it. The tree is read again while the question is open:
 * createTaxonomyNode looks the parent up again, and a parent gone meanwhile makes nothing.
 */
function askNewChild(id) {
    const node = tagEditor.view.node(id);
    return askName(`Name of the new tag under "${node.tag}"`).then((name) => (name ? createTaxonomyNode(name, id) : null));
}

/** The Rename button of a node: ask for the name, then change it (renameTaxonomyNode looks the node up again). */
function askNewName(id) {
    const node = tagEditor.view.node(id);
    return askName(`New name for the tag "${node.name}"`, node.name).then((name) => (name ? renameTaxonomyNode(id, name) : null));
}

/**
 * Put the editor in `parent` (the Tags view, emptied before), as it was when last shown -- the rows, what is open, the
 * search typed, the scroll -- with the focus in its search, and read the tree: someone may have changed it meanwhile.
 */
export function mountTagEditor(parent) {
    if (!tagEditor.root) buildTagEditor();
    parent.append(tagEditor.root);
    tagEditor.tree.scrollTop = tagEditor.scrolled;
    tagEditor.search.focus();
    return readTagTree();
}

/** Say something to the person, in the editor, where they are looking. Cleared after a while. */
function notice(text) {
    if (!tagEditor.notice) return;
    tagEditor.notice.textContent = text;
    clearTimeout(tagEditor.noticeTimer);
    if (text) tagEditor.noticeTimer = setTimeout(() => { tagEditor.notice.textContent = ''; }, NOTICE_MS);
}

/** Back to Ready when nothing is in flight. */
function settled() {
    if (tagEditor.inflight === 0 && !tagEditor.failed) editorSay('Ready');
}

/**
 * Run `job` after the ones asked before it. The server rewrites photo files for a rename
 * or a delete, and two of those running at once -- a branch and a node in it -- would
 * write the same file twice at the same time; so they go one at a time, in the order
 * they were asked. What is shown does not wait: each action shows its result at once.
 *
 * Closing the page while any is queued or under way asks first (beforeunload, below): they are in
 * memory only. A job that waits long is no business of this editor: the shared strip
 * (web/common/batch-strip.js) shows a batch of photo files the server is writing, with Cancel.
 */
function enqueue(job) {
    if (tagEditor.inflight === 0) tagEditor.failed = false;
    tagEditor.inflight += 1;
    const run = tagEditor.tail.then(job).catch((err) => {
        console.error(err);
        tagEditor.failed = true;
        editorSay('Error');
    }).then(() => {
        tagEditor.inflight -= 1;
        settled();
    });
    tagEditor.tail = run;
    return run;
}

/**
 * Send an edit of the tree (`route`, `body`) and its answer; then the pages that show tags are told (changed-elsewhere.js), as
 * soon as it has answered or failed: what a refusal or a failure part-way left is known only by reading again, which
 * costs a page shown afterwards one quiet read of its lists.
 */
async function sendEdit(route, body) {
    return whileChanging('tags', () => api.json(route, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
    }));
}

/** A second action on a node still being changed is refused, in words, and its row repainted. */
function refuseIfBusy(id) {
    if (!tagEditor.view.isBusy(id)) return false;
    notice('That tag is still being changed; try again when it has finished.');
    tagEditor.view.repaint(id);
    return true;
}

/** Flags of a node: set at once, written by the server, put back if it refuses. */
export function updateTaxonomyNode(id, fields) {
    const view = tagEditor.view;
    const node = view.node(id);
    if (!node || refuseIfBusy(id)) return Promise.resolve();
    notice('');
    const saved = view.flagsOf(id);
    view.setFlags(id, fields);
    view.setBusy(id, 'saving…');
    editorSay('Updating taxonomy...');

    return enqueue(async () => {
        let data;
        try {
            data = await sendEdit('/api/taxonomy/update', { id: node.id, ...fields });
        } catch (err) {
            console.error(err);
            view.setBusy(id, null);
            view.restoreFlags(saved);
            editorSay('Error');
            tagEditor.failed = true;
            return readTagTree();
        }
        view.setBusy(id, null);
        if (data.success) return readTagTree();
        view.restoreFlags(saved);
        tellOwner("Error updating tag: " + data.error);
        return readTagTree();
    });
}

/**
 * A new tag: shown at once, under its parent, in its order, with a marker until the
 * server answers; taken out again if it refuses. A name that is a path ("A/B") makes
 * several nodes the server alone names, so it is shown when the server has answered.
 */
export function createTaxonomyNode(name, parentId = null, hasFace = 0) {
    const problem = tagProblem(name);
    if (problem) {
        return tellOwner(problem);
    }
    const view = tagEditor.view;
    const parent = parentId === null ? null : view.node(parentId);
    if (parentId !== null && !parent) return Promise.resolve();
    notice('');

    let temp = null;
    if (!PATH_SEPARATORS.test(name)) {
        const already = view.siblingNamed(parentId, name);
        if (already) {
            view.reveal(already.id);
            notice(`"${already.tag}" is already there.`);
            return Promise.resolve();
        }
        tagEditor.made += 1;
        temp = view.add({
            id: `new-${tagEditor.made}`, temp: true, name, parent_id: parentId,
            tag: parent ? joinTag(parent.tag, name) : name,
            has_face: parent ? parent.has_face : hasFace,
            // The server stores a new node unhidden (taxonomy.add_path); a hidden parent hides it by lineage.
            hidden_from_autocomplete: 0,
            usage_count: 0,
        }, { show: true });
        view.setBusy(temp.id, 'adding…');
    }
    editorSay('Creating tag...');

    const undo = () => {
        if (temp && view.node(temp.id) === temp) view.remove(temp.id);
    };
    return enqueue(async () => {
        if (parent && view.node(parent.id) !== parent) {
            undo();
            notice('Not added: the tag it was to go under is gone.');
            return;
        }
        let data;
        try {
            data = await sendEdit('/api/taxonomy/create', { name, parent_id: parent ? parent.id : null, has_face: hasFace });
        } catch (err) {
            console.error(err);
            undo();
            editorSay('Error');
            tagEditor.failed = true;
            return readTagTree();
        }
        if (!data.success) {
            undo();
            tellOwner("Error creating tag: " + data.error);
            return;
        }
        if (temp && view.node(temp.id) === temp) {
            view.setBusy(temp.id, null);
            if (view.has(data.id)) {
                // The tag was there already, or is the parent's own name: nothing was made.
                view.remove(temp.id);
                view.reveal(data.id);
            } else {
                view.rekey(temp.id, data.id, { tag: data.tag });
            }
        }
        await readTagTree();
        if (!temp) view.reveal(data.id);
    });
}

/**
 * Take a tag out. Asked first, as it was, and the node stays, marked, until the server
 * has done it: unlike a rename it can fail part-way (a photo that cannot be rewritten
 * keeps the tag, and the tree keeps the node), and a node removed at once would have to
 * come back. Its place, what is open and the scroll are kept either way.
 */
export function deleteTaxonomyNode(id, tagPath) {
    const view = tagEditor.view;
    const node = view.node(id);
    if (!node || refuseIfBusy(id)) return Promise.resolve();
    notice('');
    view.setBusy(id, 'checking…');
    editorSay('Checking usage...');

    return (async () => {
        try {
            const data = await api.json('/api/taxonomy/delete-check', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ tag_id: node.id }),
            });
            if (!data.success) {
                // Said, not waited for: the node is released and the editor settled while it is read.
                tellOwner("Error checking tag usage: " + data.error);
                return;
            }

            let confirmResult = { action: 'remove' };
            if (data.used) {
                // Only tags whose names the server has: one in a branch with a rename, a
                // delete or a create in flight is under a name that may not be, and a
                // move to a path that is not there makes it (docs/findings.md, #538).
                const possibleTargets = view.ordered()
                    .filter(n => !n.temp && n.id !== id && !view.isUnderBusy(n.id) && !n.tag.startsWith(tagPath + "/"))
                    .map(n => n.tag);
                confirmResult = await showDeleteConflictModal(tagPath, data.count, possibleTargets);
                if (!confirmResult) return;
            } else if (await askOwner({
                title: `Remove the tag "${tagPath}"?`, text: 'No photo carries it.',
                choices: [['cancel', 'Cancel'], ['remove', 'Remove']], primary: 'remove', cancel: 'cancel',
            }) !== 'remove') {
                return;
            }

            view.setBusy(id, 'deleting…');
            editorSay('Deleting tag...');
            await enqueue(async () => {
                let resData;
                // The question was answered before the actions ahead of it ran: a target one of them
                // renamed or removed is no tag the server has, and the move would make it (#538).
                if (confirmResult.action === 'move'
                    && !view.ordered().some(n => !n.temp && n.tag === confirmResult.target_tag)) {
                    notice('Not deleted: the tag the photos were to move to has changed. Ask again.');
                    return;
                }
                try {
                    resData = await sendEdit('/api/taxonomy/delete-confirm', {
                        tag_id: node.id,
                        action: confirmResult.action,
                        target_tag: confirmResult.target_tag,
                    });
                } catch (err) {
                    console.error(err);
                    editorSay('Error');
                    tagEditor.failed = true;
                    return readTagTree();
                }
                if (resData.success) {
                    // The question had taken the focus; it goes to the row beside, never a button.
                    view.remove(id, { rescue: true });
                    return readTagTree();
                }
                tellOwner("Error deleting tag: " + resData.error);
                // A partial delete may have changed the tree: it is shown as the server holds it.
                return readTagTree();
            });
        } catch (err) {
            console.error(err);
            editorSay('Error');
            tagEditor.failed = true;
        } finally {
            if (view.node(id) === node) view.setBusy(id, null);
            settled();
        }
    })();
}

/**
 * A new name: shown at once, in its alphabetical place, the node marked while the server
 * rewrites the photos. Answered, the marker goes and nothing else moves; refused, the node
 * goes back to its old name and place and the reason is shown. Warned ("some photos not
 * rewritten") the new name stays: the tree has it, and the warning says what does not.
 */
export function renameTaxonomyNode(tagId, newName) {
    // A node's own name is one level: no "/" either.
    const problem = nameProblem(newName);
    if (problem) {
        return tellOwner(problem);
    }
    const view = tagEditor.view;
    const node = view.node(tagId);
    if (!node || refuseIfBusy(tagId) || node.name === newName) return Promise.resolve();
    const already = view.siblingNamed(node.parent_id, newName);
    if (already && already.id !== tagId) {
        view.reveal(already.id);
        notice(`"${already.tag}" is already there.`);
        return Promise.resolve();
    }
    notice('');
    const oldName = node.name;
    view.rename(tagId, newName);
    view.setBusy(tagId, 'renaming…');
    editorSay('Renaming tag...');

    const back = () => {
        view.setBusy(tagId, null);
        if (view.node(tagId) === node) view.rename(tagId, oldName);
    };
    return enqueue(async () => {
        let data;
        try {
            data = await sendEdit('/api/taxonomy/rename', { tag_id: node.id, new_name: newName });
        } catch (err) {
            // Nothing says whether the server did it: show the old name, then read what it holds.
            console.error(err);
            back();
            editorSay('Error');
            tagEditor.failed = true;
            return readTagTree();
        }
        if (!data.success) {
            back();
            tellOwner((data.renamed === false ? "Not renamed: " : "Error renaming tag: ") + data.error);
            return readTagTree();
        }
        view.setBusy(tagId, null);
        // Some photos may not have been rewritten; they still carry the old tag.
        if (data.warning) tellOwner("Renamed, but " + data.warning);
        return readTagTree();
    });
}

export function showDeleteConflictModal(tagName, count, targetTagsOptions) {
    return new Promise((resolve) => {
        const overlay = document.createElement('div');
        overlay.className = 'tag-editor active tag-editor-conflict';

        // Built from text: a tag is the person's to name, and one holding a quote once
        // ended its option's value early, so "move to" sent a tag other than the one shown.
        const dialog = editorElement('div', 'tag-editor-dialog');
        dialog.style.maxWidth = '500px';

        const header = editorElement('div', 'tag-editor-header');
        header.appendChild(editorElement('h2', null, 'Tag Removal Check'));
        const btnClose = editorElement('button', 'tag-editor-close', '×');
        btnClose.title = 'Close';
        btnClose.setAttribute('aria-label', 'Close');
        header.appendChild(btnClose);

        const body = editorElement('div', 'tag-editor-body');
        const said = editorElement('p');
        said.style.marginBottom = '16px';
        said.style.lineHeight = '1.5';
        said.style.fontSize = '14px';
        const tagShown = editorElement('strong', null, tagName);
        tagShown.style.color = 'var(--accent-text)';
        said.append('The tag ', tagShown, ' is used by ', editorElement('strong', null, String(count)),
            ' photos. Removing it requires clean up. Please choose how you want to handle these photos:');

        const choices = editorElement('div', 'placement-options');
        [['remove', 'Remove this tag from all affected photos'],
         ['move', 'Move affected photos to another tag']].forEach(([value, text]) => {
            const label = editorElement('label', 'placement-option-label');
            const radio = editorElement('input');
            radio.type = 'radio';
            radio.name = 'delete-opt';
            radio.value = value;
            radio.checked = value === 'remove';
            label.append(radio, editorElement('span', null, text));
            choices.appendChild(label);
        });

        const dropdownContainer = editorElement('div');
        dropdownContainer.id = 'move-tag-dropdown-container';
        dropdownContainer.style.display = 'none';
        dropdownContainer.style.paddingLeft = '24px';
        dropdownContainer.style.marginTop = '8px';
        const select = editorElement('select', 'taxonomy-search-input');
        select.id = 'move-target-select';
        select.style.width = '100%';
        const none = editorElement('option', null, '-- Select Target Tag --');
        none.value = '';
        select.appendChild(none);
        targetTagsOptions.forEach(tag => {
            const option = editorElement('option', null, tag);
            option.value = tag;
            select.appendChild(option);
        });
        dropdownContainer.appendChild(select);
        body.append(said, choices, dropdownContainer);

        const footer = editorElement('div', 'tag-editor-footer');
        footer.append(editorElement('button', 'btn btn-secondary btn-cancel', 'Cancel'),
                      editorElement('button', 'btn btn-primary btn-confirm', 'Confirm'));

        dialog.append(header, body, footer);
        overlay.appendChild(dialog);
        document.body.appendChild(overlay);

        overlay.querySelectorAll('input[name="delete-opt"]').forEach(rad => {
            rad.addEventListener('change', (e) => {
                dropdownContainer.style.display = e.target.value === 'move' ? 'block' : 'none';
            });
        });

        const close = (value) => {
            overlay.className = 'tag-editor tag-editor-conflict';
            releaseFocus(overlay);
            setTimeout(() => overlay.remove(), 300);
            resolve(value);
        };

        overlay.querySelector('.tag-editor-close').onclick = () => close(null);
        overlay.querySelector('.btn-cancel').onclick = () => close(null);
        // Escape closes the question alone, the editor staying open; the focus starts on Cancel, since Confirm deletes.
        holdFocus(overlay, { cancel: () => close(null), focus: overlay.querySelector('.btn-cancel') });

        overlay.querySelector('.btn-confirm').onclick = () => {
            const selected = overlay.querySelector('input[name="delete-opt"]:checked').value;
            if (selected === 'move') {
                const target = select.value;
                if (!target) {
                    tellOwner("Please select a target tag.");
                    return;
                }
                close({ action: 'move', target_tag: target });
            } else {
                close({ action: 'remove' });
            }
        };
    });
}
