/**
 * The running job in the header (docs/plans/workbench-first-slice.md, S5): one line saying what runs now, in the words
 * the owner reads, how far it got, and a link to Status, where it is all said at length. It asks what Status's Now asks
 * (GET /api/activity/now: every library's work -- this server's index queue, any program's running jobs, Suggest runs,
 * batches of photo files -- and the server moving onto a new version), by Status's rule of asking (poll.js): while the
 * page is in view and not while it is hidden, one ask at a time, waiting longer while the server does not answer; an
 * update is waited through by api.js. A page of a library says its own work first and another library's with that
 * library's name; Status, every library's page, names the library of each.
 *
 * A read that fails leaves the last line as it was, marked old with the time it was true: never blank, never an error,
 * since the work it said is likely still running. Work that ended is gone at the next answer; work that starts and ends
 * between two asks is never on the line (Status's Jobs tab, Recent runs, has it). Cancel queue is on the line while the page's
 * library has folders waiting in this server's index queue: it forgets them, and the one being indexed carries on.
 *
 * It is the page's one reader of what runs (#3960): each answer it draws is told to the page's listeners (onJobsHeard), and
 * a page that follows its library's index queue to its ends -- TagPup's web/tagpup/suggestions.js, the Faces page's
 * web/faces/indexing.js -- follows it from these answers, asking nothing of its own while it runs, and learns from each the
 * runs that ended since the last it heard (endsHeard).
 *
 * Asked by the admin only, at this PC's own door or signed in at the private door, once the page has heard so
 * (web/common/me.js `admin`, its `tagpup:me`): Now names every library's work and is the admin's (tagpup/web/auth.py
 * NEEDS), so a family member's page asks nothing it would be refused, shows no line, and follows no index from it.
 */
import { api } from './api.js';
import { askOwner } from './dialog.js';
import { buildElement } from './dom.js';
import { icon } from './icons.js';
import { baseName } from './paths.js';
import { answerOf, poller } from './poll.js';
import { STATUS_ADDRESS } from './rail.js';

/** How often the line asks while the page is in view: Status's Now's pace. */
const EVERY = 3000;
const NOW = '/api/activity/now';
const CANCEL_QUESTION = {
    title: 'Forget the folders that have not started yet?',
    text: 'A folder still waiting for the graphics card stops too, having indexed nothing. The folder being indexed now carries on.',
    choices: [['keep', 'Keep them'], ['forget', 'Forget them']], primary: 'forget', cancel: 'keep',
};

let asking = null;   // the line's poller, once built (none on Status, whose Now asks for it)
let shown = null;    // the line's { heard, said }, once built
const listeners = [];   // told each answer the line draws (onJobsHeard)

/** Tell `listener(data)` each answer of what runs the line draws, Now's whole answer: the page wires it (its main.js). */
export function onJobsHeard(listener) {
    listeners.push(listener);
}

const sameLibrary = (one, other) => Boolean(one) && Boolean(other) && one.toLowerCase() === other.toLowerCase();

/** Library `name`'s entry in an answer of Now, or null: its index queue, its jobs, its Suggest runs and batches. */
export function libraryHeard(data, name) {
    return (Array.isArray(data.libraries) ? data.libraries : []).find(each => sameLibrary(each.name, name)) || null;
}

/**
 * The runs of a library's index queue that ended since a follower last heard it, from one answer's `indexing`
 * (tagpup/jobs/indexing.py IndexQueue.now) and what the follower kept of the last (`before`, this function's `heard`; null
 * when it heard none): `ends`, those the answer names, each {run, paths, seq}, with any whose status the follower could
 * not read (added to `heard.retry`, by run) while still named; `missed`, how many more ended than it names (#4247: more
 * than ten ending inside one ask, or while the page was hidden or the server not answering), with any whose status was
 * to be read again and is no longer named; and `heard`, what to keep for the next. The queue numbers its ends (`seq`)
 * from its first run (`ended_from`): one made again -- the server started again, the library let go -- counts from a run
 * of its own, so its ends are all new and none of the old queue's is said twice. The first answer heard names the ends
 * from before the page followed the queue: none is said.
 */
export function endsHeard(before, indexing) {
    const ended = indexing.ended || [];
    const heard = { from: indexing.ended_from || null, count: indexing.ended_count || 0, retry: new Set() };
    if (!before) return { ends: [], missed: 0, heard };
    const since = before.from === heard.from ? before.count : 0;
    const unheard = ended.filter(run => run.seq > since);
    const named = new Set(ended.map(run => run.run));
    const dropped = [...before.retry].filter(run => !named.has(run)).length;
    return { ends: ended.filter(run => run.seq > since || before.retry.has(run.run)),
             missed: Math.max(0, heard.count - since - unheard.length) + dropped, heard };
}

/** Something was just started here (folders queued): the line asks at once rather than at its next turn. */
export function jobsChanged() {
    if (asking && !asking.stopped) asking.soon();
}

/** Status's Now answered (web/activity/now.js): the line says it, as its own ask would have. */
export function jobsHeard(data) {
    if (shown) shown.heard(data);
}

/** Status's Now did not answer: the line keeps its last words, marked old, until `nextAt`. */
export function jobsUnheard(nextAt) {
    if (shown) shown.said(nextAt);
}

const capital = (text) => String(text || '').charAt(0).toUpperCase() + String(text || '').slice(1);
const count = (n, one) => `${n} ${one}${n === 1 ? '' : 's'}`;

/** The work of one library in Now's answer, each { words, said, percent }, in the order Status lists it. */
function workOf(library) {
    const work = [];
    const indexing = library.indexing || {};
    const running = indexing.running;
    if (running) {
        const more = running.folders > 1 ? ` and ${count(running.folders - 1, 'more folder')}` : '';
        work.push({ words: `Indexing ${running.name}${more}`, said: running.said || running.message, percent: running.percent });
    }
    for (const row of library.jobs || []) {
        const progress = row.progress || {};
        work.push({ words: capital(row.job), said: progress.said, percent: (progress.counts || {}).percent });
    }
    const waiting = (indexing.queued || []).length;
    if (waiting) work.push({ words: `${count(waiting, 'folder')} waiting to be indexed` });
    for (const run of library.suggesting || []) {
        work.push({ words: `Suggest ${baseName(run.folder)}`, said: `${run.completed} of ${run.total}` });
    }
    for (const batch of library.batches || []) {
        work.push({ words: capital(batch.operation),
                    said: batch.state === 'queued' ? 'waiting' : `${batch.done} of ${count(batch.photos, 'photo')}` });
    }
    return work;
}

/** Everything the line could say, the page's own library first: [{ words, said, percent }]. */
function workIn(data, here) {
    const mine = (name) => sameLibrary(name, here);
    const libraries = Array.isArray(data.libraries) ? data.libraries : [];
    const work = data.server && data.server.taking_work === false ? [{ words: 'Moving onto a new version' }] : [];
    for (const library of [...libraries.filter(each => mine(each.name)), ...libraries.filter(each => !mine(each.name))]) {
        work.push(...workOf(library).map(each => (mine(library.name) ? each : { ...each, words: `${each.words} in ${library.name}` })));
    }
    return work;
}

const sentence = (each) => (each.said ? `${each.words}: ${each.said}` : each.words);

/** The line of the page of library `here` ('' on Status, which is every library's and feeds it: jobsHeard). */
export function jobLine(here) {
    const root = buildElement('div', { className: 'chrome-job hidden' });
    const link = here
        ? buildElement('a', { className: 'chrome-job-link', attrs: { href: STATUS_ADDRESS, target: '_blank', rel: 'noopener' } })
        : buildElement('span', { className: 'chrome-job-link' });
    const words = buildElement('span', { className: 'chrome-job-words' });
    const fill = buildElement('i');
    const bar = buildElement('span', { className: 'chrome-job-bar' }, [fill]);
    const figure = buildElement('span', { className: 'chrome-job-figure' });
    link.append(icon('status'), words, bar, figure);
    const cancel = buildElement('button', { className: 'chrome-job-cancel hidden', text: 'Cancel queue', attrs: { type: 'button' },
        title: 'Forget the folders that have not started yet. The one being indexed now is left alone.' });
    root.append(link, cancel);

    let heard = null;   // the last answer drawn
    let trouble = '';   // why the last Cancel queue failed, said until the queue empties or Cancel is pressed again

    function draw() {
        const work = workIn(heard, here);
        root.classList.toggle('hidden', !work.length);
        const first = work[0] || { words: '' };
        const more = work.length > 1 ? ` (+${work.length - 1} more)` : '';
        words.textContent = trouble || sentence(first) + more;
        const percent = Number.isFinite(first.percent) ? Math.max(0, Math.min(100, Math.round(first.percent))) : null;
        bar.classList.toggle('hidden', percent === null);
        figure.textContent = percent === null ? '' : `${percent}%`;
        fill.style.width = `${percent || 0}%`;
        link.title = [...work.map(sentence), here ? 'Status says it all.' : ''].filter(Boolean).join('\n');
        const own = libraryHeard(heard, here);
        const waiting = Boolean(own && ((own.indexing || {}).queued || []).length);
        cancel.classList.toggle('hidden', !waiting);
        if (!waiting) trouble = '';
    }

    function heardNow(data) {
        heard = data;
        root.classList.remove('old');
        draw();
        for (const listener of listeners) listener(data);
    }

    function load() {
        // An error the server said is { success: false }, and one it did not (a page of HTML) is no JSON: both fail.
        return answerOf(api.site.json(NOW)).then(data => {
            if (data && data.success !== false) heardNow(data);
            return data;
        });
    }

    function said(nextAt) {
        if (!nextAt || !heard) return;
        root.classList.add('old');
        words.textContent = `${sentence(workIn(heard, here)[0] || { words: '' })}, as of ${String(heard.at || '').slice(11)}`;
        link.title = `The server did not answer; this was true at ${heard.at}. Asking again at ${new Date(nextAt).toTimeString().slice(0, 8)}.`;
    }

    // Held while asked (Decided 5): disabled before the question, so a press meanwhile asks nothing. The line is drawn again
    // while it is open; folders that all started meanwhile (Cancel queue gone) are not forgotten on the answer.
    cancel.addEventListener('click', () => {
        if (cancel.disabled) return;
        cancel.disabled = true;
        askOwner(CANCEL_QUESTION).then((choice) => {
            if (choice !== 'forget' || cancel.classList.contains('hidden')) {
                cancel.disabled = false;
                return;
            }
            forgetQueued();
        });
    });

    function forgetQueued() {
        trouble = '';
        api.json('/api/folder/index-cancel', {
            method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ all: true }),
        }).then(reply => {
            if (reply && reply.success === false) throw new Error(reply.error || 'the server refused');
        }).catch(err => {
            trouble = `Could not cancel the queue: ${err.message}`;
        }).finally(() => {
            cancel.disabled = false;
            jobsChanged();
        });
    }

    shown = { heard: heardNow, said };
    if (here) {
        const line = asking = poller('job-line', load, EVERY, said);
        document.addEventListener('tagpup:me', (event) => {
            const admin = ((event.detail || {}).can || []).includes('admin');
            if (admin && line.stopped) line.start();
            else if (!admin) line.stop();
        });
    }
    return root;
}
