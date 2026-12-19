/**
 * The sources and the end of the gathering shown in the Gather view (gather.js; docs/plans/event-gathering.md, F6), over
 * GET /api/gather/one's `added`, POST /api/gather/fetch and POST /api/gather/finish (docs/SPEC_TAGPUP_GUI.md).
 *
 * Each source says its state as the server keeps it: waiting, fetching, done, or stopped with the server's sentence
 * (a stop or an update, a connection that needs signing in, Google's links run out), and how many came in. Each source
 * not done and not fetching offers its own Fetch again, which fetches it alone from where it stopped (POST
 * /api/gather/fetch naming it: no other source is begun by it). While the
 * gathering is fetched the view reads it again every few seconds (gather.js), so what comes in is seen.
 *
 * Finish this gathering asks first, then lets go of the held files of its rejected, duplicate and pending photos: the
 * server refuses while it is fetched or holds approved ones, said as it says it; what it let go is said in files and
 * bytes. One request at a time; the gathering is read again after, whatever the answer.
 */
import { api, failureSaid } from './common/api.js';
import { askYes } from './common/dialog.js';
import { buildElement, replaceContent } from './common/dom.js';
import { SOURCE_NAMES } from './gather-card.js';
import { state } from './state.js';

const STATE_WORDS = Object.freeze({ waiting: 'Waiting to be fetched', fetching: 'Fetching', done: 'Done', stopped: 'Stopped' });

/** Bytes as the owner reads them: "3.4 MB". */
export function sizeSaid(bytes) {
    const units = ['bytes', 'KB', 'MB', 'GB'];
    let size = bytes || 0;
    let unit = 0;
    while (size >= 1024 && unit < units.length - 1) {
        size /= 1024;
        unit += 1;
    }
    return unit ? `${size.toFixed(1)} ${units[unit]}` : `${size} bytes`;
}

/** What a source reads: OneDrive's by the gathering's dates (`folder` '') or a folder, said by its `folder_name`; else its name. */
function sourceName(source) {
    const name = SOURCE_NAMES[source.source] || source.source;
    if (source.source !== 'onedrive') return name;
    return `${name} · ${source.folder ? `folder ${source.folder_name}` : 'photos from these dates'}`;
}

/** A source of `gathering` in a line: "Google Photos, from Wren Ashby: Stopped. 12 taken in, 3 sent before. <why>", and its
 * own Fetch again while it is neither done nor fetching. */
function sourceLine(source, gathering, hooks) {
    const sender = (gathering.contributors || []).find(each => each.source === source.source && (each.account_id || 0) === source.account_id);
    const counts = [`${source.fetched.toLocaleString()} taken in`, source.seen ? `${source.seen.toLocaleString()} sent before` : '',
        source.failed ? `${source.failed.toLocaleString()} could not be read` : ''].filter(Boolean).join(', ');
    return buildElement('li', { className: `gather-source gather-source-${source.state}` }, [
        `${sourceName(source)}${sender ? `, from ${sender.display_name}` : ''}: `,
        buildElement('strong', { text: STATE_WORDS[source.state] || source.state }), `. ${counts}.`,
        source.said ? buildElement('span', { className: 'gather-source-said', text: ` ${source.said}` }) : null,
        source.state !== 'done' && source.state !== 'fetching' ? button('Fetch again', () => fetchAgain(hooks, source)) : null,
    ]);
}

function send(path, body) {
    return api.fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
        .then(res => api.answered(res, 'The server did not answer.'));
}

function fetchAgain(hooks, source) {
    const g = state.gather;
    if (g.asking) {
        hooks.said('Wait for the last request to be answered.', { problem: true });
        return;
    }
    const act = hooks.act();
    g.asking = true;
    send('/api/gather/fetch', { id: g.gathering.id, source: source.source, account: source.account_id, folder: source.folder || '' })
        .then(() => hooks.said('Fetching again: the source goes on from where it stopped.', { act }),
            err => hooks.said(failureSaid(err, 'The server did not answer: nothing was fetched.'), { problem: true }))
        .finally(() => {
            g.asking = false;
            hooks.reread();
        });
}

function finish(hooks) {
    const g = state.gather;
    if (g.asking) {
        hooks.said('Wait for the last request to be answered.', { problem: true });
        return;
    }
    const gathering = g.gathering;
    askYes('Finish this gathering? The held files of its rejected, duplicate and pending photos are let go, and nothing '
        + 'more is fetched into it or decided in it. Its imported photos stay in the folder.', { title: 'Finish this gathering', yes: 'Finish' })
        .then(yes => {
            if (!yes || g.asking) return null;
            const act = hooks.act();
            g.asking = true;
            return send('/api/gather/finish', { id: gathering.id })
                .then(answer => hooks.said(`Finished. ${answer.files.toLocaleString()} held files let go, ${sizeSaid(answer.bytes)}.`
                    + `${answer.link_closed ? ' Its drop link is closed.' : ''}`, { act }),
                    err => hooks.said(failureSaid(err, 'The server did not answer: the gathering may not be finished. It is read again.'), { problem: true }))
                .finally(() => {
                    g.asking = false;
                    hooks.reread();
                });
        });
}

function button(text, onClick, className = 'btn btn-secondary') {
    const made = buildElement('button', { className, text, attrs: { type: 'button' } });
    made.addEventListener('click', onClick);
    return made;
}

/** Draw the sources of the gathering shown, each one's Fetch again and Finish, into `container`. `hooks`: `said`, `reread`. */
export function drawSources(container, _fetching, hooks) {
    const g = state.gather;
    const gathering = g.gathering;
    if (!container || !gathering) return;
    if (!gathering.open) {
        replaceContent(container, buildElement('p', { className: 'gather-finished',
            text: `${gathering.cancelled_at ? 'Cancelled' : 'Finished'} ${new Date(gathering.finished_at).toLocaleString()}: its held files were let go, and nothing more is `
                + 'fetched into it or decided in it.' }));
        return;
    }
    const added = gathering.added || [];
    replaceContent(container,
        added.length ? buildElement('ul', { className: 'gather-sources' }, added.map(each => sourceLine(each, gathering, hooks)))
            : buildElement('p', { className: 'gather-muted', text: 'No source is fetched into this gathering.' }),
        buildElement('div', { className: 'gather-toolbar' }, [
            button('Finish this gathering', () => finish(hooks)),
        ]));
}
