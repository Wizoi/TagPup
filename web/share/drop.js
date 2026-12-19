/**
 * A drop link's page (/s/<token>/drop; tagpup/web/drop_routes.py, docs/plans/event-gathering.md D2): a guest of an
 * event gives the link's passcode, then their name, then picks or drops photos and videos, several at once. Each file is
 * sent in parts (D1's chunk, under the remote door's body limit), at most `at_once` files at a time, D1's most for one
 * guest (drop.OPEN_A_GUEST, told in /drop/data); each shows its bar and where it stands, and the page says by name what was taken and what
 * was not, and why. It shows nothing of the library and lists nothing back but the guest's own files' names.
 *
 * What each answer means (drop_routes' docstring), all in `exchange` and `send`:
 * - no answer (the connection dropped) or 503 (no room on the disk just now, a part not kept): the same request again
 *   after AGAIN_MS, twice as long each time up to MOST_WAIT_MS, and at once when the phone is back online. A part that
 *   did arrive is never written twice: the server answers 409 with the offset to go on from, and the page goes on there;
 * - 429: a begin waits TURN_MS for a place (SENDING: this guest has `at_once` open already, as after a reload; BUSY: the
 *   link has its most), a part for the rate's second, then asks again, the file saying the server's sentence meanwhile;
 * - 404 at a part: its upload was removed after 15 minutes idle (drop.PARTIAL_SECONDS): the file is begun again, at most
 *   MOST_BEGINS times; a begin answered 404 is a link that no longer opens (made again), said as closed;
 * - 400 refuses the file with the server's own sentence (not a photo or a video, too large, the link full, no room);
 * - 410 anywhere is the link closed: what is under way stops and each file not sent says so;
 * - 401 anywhere is the pass gone (a day old): the passcode card again, and what was under way goes on once given.
 * A reload keeps the guest's word and name and each upload begun (sessionStorage, this tab's alone), so a file picked again
 * goes on from where the server has it (GET /drop/chunk) instead of holding one of the guest's places until it is swept.
 * A phone handed on to the next guest: "Not <name>?", once nothing is under way, forgets all that and asks their name
 * (the passcode is the link's, and stays given).
 *
 * It asks nothing outside its link's own path (`addressesOf`) and loads nothing outside /s/ and the door's /common/
 * theme, never api.js: there is no library here and nobody signed in. Its one module and no inline script or handler,
 * under the public door's Content-Security-Policy (auth.HARDENING). Text goes in as text, never as markup.
 */
import { buildElement } from '../common/dom.js';

/** The first wait before a request that was not answered (or answered 503) is made again, and the longest. */
export const AGAIN_MS = 2000;
export const MOST_WAIT_MS = 30000;
/** How long a file waits for a place when its begin is answered 429. */
export const TURN_MS = 10000;
/** How many times a file whose upload was removed while idle is begun again. */
export const MOST_BEGINS = 3;

export const NO_CONNECTION = 'No connection: trying again in a moment.';
export const WAITING = 'Waiting to be sent.';
export const SENT = 'Sent.';
export const CLOSED = 'This link has closed: ask the person who shared it.';
export const GONE = 'This link no longer opens: ask the person who shared it for the new one.';
export const ENDED = 'This link has ended: ask the person who shared it for a new one.';
export const UNREACHABLE = 'This link cannot be reached right now: open the link again in a moment.';
export const NOT_SENT_CLOSED = 'Not sent: the link closed.';
export const COULD_NOT = 'This file could not be sent. Try it again.';
const PASS_AGAIN = 'Waiting for the passcode.';

/** Every address the page asks, each under the link's own path (/s/<token>/drop). */
export function addressesOf(pathname) {
    const base = pathname.replace(/\/+$/, '');
    return {
        data: `${base}/data`,
        passcode: `${base}/passcode`,
        guest: `${base}/guest`,
        upload: `${base}/upload`,
        chunk: (upload, offset) => `${base}/chunk?upload=${encodeURIComponent(upload)}`
            + (offset === undefined ? '' : `&offset=${offset}`),
    };
}

/** "820 KB", "3.4 MB", "1.2 GB": a file's size as a guest reads it. */
export function sizeSaid(bytes) {
    const units = [['GB', 1e9], ['MB', 1e6], ['KB', 1e3]];
    for (const [unit, size] of units) {
        if (bytes >= size) return `${(bytes / size).toFixed(bytes >= 10 * size ? 0 : 1)} ${unit}`;
    }
    return `${bytes} bytes`;
}

/** What the page says once nothing is under way: the names sent, and those not, by name. */
export function summaryOf(files) {
    const sent = files.filter(file => file.stands === 'done').map(file => file.name);
    const not = files.filter(file => file.stands === 'refused' || file.stands === 'stopped').map(file => file.name);
    const parts = [];
    if (sent.length) parts.push(`Sent: ${sent.join(', ')}.`);
    if (not.length) parts.push(`Not sent: ${not.join(', ')}.`);
    return parts.join(' ');
}

/** The key a file is remembered by across a reload: the same file picked again has the same. */
const fileKey = file => `${file.name}|${file.size}|${file.lastModified}`;

/** The page, once it is in a document. */
function start() {
    const $ = id => document.getElementById(id);
    const at = addressesOf(location.pathname);
    const kept = `tagpup.drop:${location.pathname}`;
    const files = [];
    const waiting = [];
    let running = 0;
    let guest = null;
    let named = '';
    let until = '';
    let late = false;   // past the link's date as /drop/data told it: still open, each file taken marked late
    let closed = false;
    let passWanted = null;

    function remembered() {
        try {
            return JSON.parse(sessionStorage.getItem(kept)) || {};
        } catch {
            return {};
        }
    }

    function remember(change) {
        try {
            const now = remembered();
            change(now);
            sessionStorage.setItem(kept, JSON.stringify(now));
        } catch {
            // a browser keeping nothing (private mode) only loses the reload's shortcut
        }
    }

    function show(step) {
        for (const id of ['drop-passcode', 'drop-name', 'drop-send', 'drop-ended']) $(id).hidden = id !== step;
        document.body.dataset.step = step;
        const field = { 'drop-passcode': 'drop-passcode-input', 'drop-name': 'drop-name-input' }[step];
        if (field) $(field).focus();
    }

    function ended(title, said) {
        $('drop-ended-title').textContent = title;
        $('drop-ended-said').textContent = said;
        show('drop-ended');
    }

    const post = (url, body) => fetch(url, {
        method: 'POST', credentials: 'same-origin', cache: 'no-store',
        headers: { 'Content-Type': 'application/json', 'X-TagPup': '1' }, body: JSON.stringify(body),
    });
    const sendPart = (url, part) => fetch(url, {
        method: 'POST', credentials: 'same-origin', cache: 'no-store',
        headers: { 'Content-Type': 'application/octet-stream', 'X-TagPup': '1' }, body: part,
    });
    const get = url => fetch(url, { credentials: 'same-origin', cache: 'no-store' });

    /** {status, told}: the reply and its JSON ({} when it holds none); a request not answered throws. */
    async function answer(request) {
        const reply = await request();
        let told = {};
        try {
            told = (await reply.json()) || {};
        } catch {
            told = {};
        }
        return { status: reply.status, told };
    }

    // ---- the files ----

    function drawn(file) {
        file.bar.max = file.size || 1;
        file.bar.value = file.offset;
        file.row.dataset.stands = file.stands;
        file.line.textContent = file.said;
    }

    function stands(file, where, said) {
        file.stands = where;
        file.said = said;
        drawn(file);
        settle();
    }

    function settle() {
        const busy = files.some(file => !['done', 'refused', 'stopped'].includes(file.stands));
        $('drop-summary').textContent = busy ? '' : summaryOf(files);
        $('drop-not-me').disabled = busy || closed;
    }

    function forget(file) {
        remember(now => { delete (now.uploads || {})[file.key]; });
    }

    function add(picked) {
        if (closed || !guest) return;
        for (const handed of picked) {
            const file = {
                handed, name: handed.name, size: handed.size, key: fileKey(handed), upload: null, offset: 0,
                chunk: 0, begins: 0, stands: 'waiting', said: WAITING,
            };
            file.bar = buildElement('progress', { attrs: { max: 1, value: 0 } });
            file.line = buildElement('p', { className: 'drop-file-said' });
            file.row = buildElement('li', { className: 'drop-file' }, [
                buildElement('span', { className: 'drop-file-name', text: file.name, title: file.name }),
                buildElement('span', { className: 'drop-file-size', text: sizeSaid(file.size) }),
                file.bar, file.line,
            ]);
            files.push(file);
            waiting.push(file);
            $('drop-files').append(file.row);
            drawn(file);
        }
        settle();
        pump();
    }

    function pump() {
        while (!closed && running < atOnce && waiting.length) {
            const file = waiting.shift();
            running += 1;
            send(file).catch(() => stands(file, 'refused', COULD_NOT)).finally(() => {
                running -= 1;
                pump();
            });
        }
    }

    /** Wait `ms`, or less when the phone comes back online. */
    function pause(ms) {
        return new Promise((resolve) => {
            const done = () => {
                clearTimeout(timer);
                window.removeEventListener('online', done);
                resolve();
            };
            const timer = setTimeout(done, ms);
            window.addEventListener('online', done);
        });
    }

    /**
     * One request of `file`'s made until it is answered with something to act on: no answer, 503 and 429 wait and ask
     * again (a 429 at a begin, `turn`, TURN_MS); 401 waits for the passcode; 410 closes the page. Null once closed.
     */
    async function exchange(file, request, turn = false) {
        let wait = AGAIN_MS;
        for (;;) {
            if (closed) return null;
            let reply = null;
            try {
                reply = await answer(request);
            } catch {
                reply = null;
            }
            if (reply && reply.status === 200) return reply;   // a file taken as the link closed is taken all the same
            if (closed) return null;
            if (reply && reply.status === 410) {
                close(CLOSED);
                return null;
            }
            if (reply && reply.status === 401) {
                stands(file, file.stands, PASS_AGAIN);
                await passGiven();
                continue;
            }
            if (reply && reply.status !== 503 && reply.status !== 429) return reply;
            stands(file, 'waiting', reply ? (reply.told.error || NO_CONNECTION) : NO_CONNECTION);
            await pause(reply && reply.status === 429 ? (turn ? TURN_MS : 1000) : wait);
            if (!reply || reply.status === 503) wait = Math.min(wait * 2, MOST_WAIT_MS);
        }
    }

    function taken(file) {
        file.offset = file.size;
        forget(file);
        stands(file, 'done', SENT);
    }

    function refused(file, said) {
        forget(file);
        stands(file, 'refused', said || COULD_NOT);
    }

    /** Where an upload begun before a reload stands: true when the file is to be sent from `offset`, or is done. */
    async function resumed(file) {
        const upload = (remembered().uploads || {})[file.key];
        if (!upload) return false;
        const reply = await exchange(file, () => get(at.chunk(upload)));
        if (!reply) return true;
        if (reply.status !== 200) {
            forget(file);
            return false;
        }
        file.upload = upload;
        file.offset = reply.told.offset;
        if (reply.told.done) taken(file);
        return true;
    }

    async function begin(file) {
        file.begins += 1;
        if (file.begins > MOST_BEGINS) {
            refused(file, COULD_NOT);
            return false;
        }
        const reply = await exchange(file, () => post(at.upload, { guest, name: file.name, size: file.size }), true);
        if (!reply) return false;
        if (reply.status === 404) {
            close(GONE);
            return false;
        }
        if (reply.status !== 200) {
            refused(file, reply.told.error);
            return false;
        }
        file.upload = reply.told.upload;
        file.offset = reply.told.offset || 0;
        file.chunk = reply.told.chunk;
        remember(now => { (now.uploads = now.uploads || {})[file.key] = file.upload; });
        return true;
    }

    /** One file sent: begun (or gone on with after a reload), then its parts in order until the server says done. */
    async function send(file) {
        stands(file, 'sending', '0%');
        if (!(await resumed(file)) && !(await begin(file))) return;
        while (!closed && file.stands !== 'done') {
            const chunk = file.chunk || chunkSize;
            const part = file.handed.slice(file.offset, Math.min(file.offset + chunk, file.size));
            const from = file.offset;
            const reply = await exchange(file, () => sendPart(at.chunk(file.upload, from), part));
            if (!reply) return;
            if (reply.status === 200 && reply.told.done) {
                taken(file);
            } else if (reply.status === 200 || (reply.status === 409 && Number.isInteger(reply.told.offset))) {
                file.offset = reply.told.offset;
                stands(file, 'sending', `${Math.floor((100 * file.offset) / (file.size || 1))}%`);
            } else if (reply.status === 404) {
                forget(file);
                file.upload = null;
                file.offset = 0;
                if (!(await begin(file))) return;
            } else {
                refused(file, reply.told.error);
                return;
            }
        }
    }

    /** The link closed (or no longer opens): nothing more is sent, and each file not sent says so. */
    function close(said) {
        if (closed) return;
        closed = true;
        waiting.length = 0;
        if (!files.length) {
            ended(said === GONE ? 'This link no longer opens' : 'This link has closed', said);
            return;
        }
        for (const file of files) {
            if (!['done', 'refused'].includes(file.stands)) stands(file, 'stopped', NOT_SENT_CLOSED);
        }
        $('drop-closed').textContent = said;
        $('drop-closed').hidden = false;
        $('drop-input').disabled = true;
        $('drop-pick').setAttribute('aria-disabled', 'true');
        show('drop-send');
    }

    // ---- the passcode, the name ----

    /** Resolves once the passcode is given again (a 401: the pass is a day old); the card asks it meanwhile. */
    function passGiven() {
        if (!passWanted) {
            let resolve;
            const promise = new Promise((done) => { resolve = done; });
            passWanted = { promise, resolve };
            show('drop-passcode');
        }
        return passWanted.promise;
    }

    function opened() {
        if (passWanted) {
            const { resolve } = passWanted;
            passWanted = null;
            show(guest ? 'drop-send' : 'drop-name');
            resolve();
        } else {
            show(guest ? 'drop-send' : 'drop-name');
        }
    }

    function welcomed(word, name) {
        guest = word;
        named = name;
        said();
        remember(now => { now.guest = word; now.name = name; });
    }

    /** Who is sending, and the link's date: past it the link stays open and what is sent arrives marked late (it
     * closes only when the person who shared it closes it); "Not <name>?" beside a name. */
    function said() {
        const date = until && (late ? `This link is still open after ${until}: what you send now arrives marked late.`
            : `Send by ${until}; what is sent after it still arrives, marked late.`);
        $('drop-who').textContent = [named && `Sending as ${named}.`, date].filter(Boolean).join(' ');
        $('drop-not-me').textContent = named ? `Not ${named}?` : '';
        $('drop-not-me').hidden = !named;
    }

    /** The next guest on this phone: the one before forgotten, their files' names too, and the name asked. */
    function notMe() {
        if (closed || running || waiting.length) return;
        guest = null;
        named = '';
        files.length = 0;
        $('drop-files').replaceChildren();
        $('drop-summary').textContent = '';
        try {
            sessionStorage.removeItem(kept);
        } catch {
            // a browser keeping nothing kept nothing to forget
        }
        said();
        $('drop-name-input').value = '';
        $('drop-name-said').textContent = '';
        show('drop-name');
    }

    /** A form's request: its button off while it is out, `said` its refusal, 410 the link closed. */
    function form(id, said, request, done) {
        $(id).addEventListener('submit', async (event) => {
            event.preventDefault();
            const button = event.target.querySelector('button');
            button.disabled = true;
            $(said).textContent = '';
            try {
                const reply = await answer(request);
                if (reply.status === 410) close(CLOSED);
                else if (reply.status === 404) close(GONE);
                else if (reply.status === 200) done(reply.told);
                else if (reply.status === 401 && id === 'drop-name-form') passGiven();
                else $(said).textContent = reply.told.error || COULD_NOT;
            } catch {
                $(said).textContent = 'This link cannot be reached. Check the connection and try again.';
            } finally {
                button.disabled = false;
            }
        });
    }

    form('drop-passcode-form', 'drop-passcode-said',
        () => post(at.passcode, { passcode: $('drop-passcode-input').value.trim() }),
        () => {
            $('drop-passcode-input').value = '';
            opened();
        });
    form('drop-name-form', 'drop-name-said', () => post(at.guest, { name: $('drop-name-input').value }),
        (told) => {
            welcomed(told.guest, $('drop-name-input').value.trim());
            show('drop-send');
        });

    $('drop-not-me').addEventListener('click', notMe);

    // ---- picking and dropping ----

    $('drop-input').addEventListener('change', (event) => {
        add([...(event.target.files || [])]);
        event.target.value = '';
    });
    const area = $('drop-pick');
    for (const kind of ['dragenter', 'dragover']) {
        area.addEventListener(kind, (event) => {
            event.preventDefault();
            if (!closed) area.classList.add('drop-over');
        });
    }
    area.addEventListener('dragleave', () => area.classList.remove('drop-over'));
    area.addEventListener('drop', (event) => {
        event.preventDefault();
        area.classList.remove('drop-over');
        add([...(event.dataTransfer?.files || [])]);
    });
    window.addEventListener('beforeunload', (event) => {
        if (!running && !waiting.length) return;
        event.preventDefault();
        event.returnValue = '';
    });

    // ---- opening ----

    let chunkSize = 0;
    let atOnce = 0;   // the most files sent at once: D1's most unfinished uploads for one guest, as /drop/data tells it
    (async () => {
        let reply;
        try {
            reply = await answer(() => get(at.data));
        } catch {
            ended('This link cannot be reached', 'Check the connection and open the link again.');
            return;
        }
        if (reply.status === 410) return ended('This link has ended', ENDED);   // the page itself answered 410
        if (reply.status === 503) return ended('This link cannot be reached right now', UNREACHABLE);
        if (reply.status !== 200) return close(GONE);
        chunkSize = reply.told.chunk;
        atOnce = reply.told.at_once;
        const closes = new Date(reply.told.closes_at);
        if (!Number.isNaN(closes.getTime())) until = closes.toLocaleDateString('en', { day: 'numeric', month: 'long' });
        late = reply.told.late === true;
        said();
        const before = remembered();
        if (before.guest) {
            welcomed(before.guest, before.name || '');
            show('drop-send');
        } else {
            show('drop-passcode');
        }
    })();
}

if (typeof document !== 'undefined' && document.body?.classList.contains('drop')) start();
