// A guest drops photos and videos into an event's gathering from a phone (V56; web/share/drop.js, docs/plans/
// event-gathering.md D2): a wrong passcode is said and the right one opens the name card; three files picked at once are
// sent in parts, never more than three open at once, the first begin told to wait its turn (429) and asked again, a part
// whose answer the dropped connection lost gone on from the offset the server gives (409) so no byte is written twice, a
// file the server will not take said by name with the server's sentence; the page ends saying what was sent and what was
// not. A link closed mid-upload stops the file under way, said not sent; an upload removed after 15 idle minutes (404) is
// begun again; a pass a day old (401) asks the passcode again and the file goes on. A reload mid-file keeps the guest and
// the upload begun (never the passcode), so the file picked again goes on from the server's offset; on a phone handed to
// the next guest, "Not <name>?" forgets all of it and asks their name. The server is a fake that answers as
// tagpup/web/drop_routes.py does (tests/test_a_guest_drops_files_into_a_gathering.py holds the real one to those answers).
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { JSDOM } from 'jsdom';
import { REPO_ROOT, pageScript, loadApp, FakeServer, openFolder, click, flush, testClock, advance, closeAllApps }
    from './harness.mjs';

const SHARE = path.join(REPO_ROOT, 'web', 'share');
const ACTIVITY = JSON.parse(fs.readFileSync(new URL('./fixtures/activity.json', import.meta.url), 'utf8')).morning;
const PASSCODE = 'K7mPq2Rs9xTz';
const NOT_TAKEN = 'Only photos (JPEG, PNG, TIFF) and videos (MOV, MP4) can be sent here; this file is neither.';
const SENDING = '3 files are being sent from here already: wait for one to finish.';
const CHUNK = 4;

/** The drop routes as D1 answers them, for one link: its pass, its guests' uploads, and the turns a test asks for. */
class DropServer {
    constructor() {
        this.pass = false;
        this.closed = false;
        this.uploads = new Map();
        this.kept = new Map();   // what each file's name holds once taken
        this.mostOpen = 0;
        this.atOnce = 3;         // drop.OPEN_A_GUEST, told in /drop/data as at_once
        this.dataStatus = null;  // /drop/data answered with this status instead (503 an update, 404 a link made again)
        this.late = false;       // /drop/data's late: the link past its date, still taking files, each marked late
        this.busyBegins = 0;     // begins answered 429 before one is let in
        this.loseAnswer = null;  // (name, offset): that part is kept, its answer lost to the network
        this.closeAfter = null;  // (name, offset): the link closes once that part is kept
        this.forgetAt = null;    // (name, offset): the upload is removed (idle) before that part arrives
        this.passGoneAt = null;  // (name, offset): the pass is a day old when that part arrives
        this.holdAt = null;      // (name, offset): that part is never answered (the tab reloaded while it was out)
        this.held = false;
        this.asked = [];
        this.behind = 0;         // parts answered 409, the offset to go on from beside
        this.next = 1;
    }

    reply(status, body) {
        return { status, ok: status === 200, json: async () => body };
    }

    async fetch(url, options = {}) {
        const where = new URL(url, 'https://drop.example.org');
        const method = options.method || 'GET';
        const rest = where.pathname.replace(/^\/s\/Zx9_-token\/drop\/?/, '');
        this.asked.push(`${method} ${rest}${where.search}`);
        if (method === 'POST') assert.equal(options.headers['X-TagPup'], '1', 'a POST at the remote door says it is a page\'s');
        if (rest === 'data' && this.dataStatus) return this.reply(this.dataStatus, { success: false, error: 'Not now.' });
        if (rest === 'data') return this.closed ? this.reply(410, { error: 'This link has ended.' })
            : this.reply(200, { success: true, passcode: true, closes_at: '2026-12-31T23:59:59Z', late: this.late, chunk: CHUNK, most_bytes: 2 ** 31, at_once: this.atOnce });
        if (this.closed) return this.reply(410, { success: false, error: 'This link has ended.' });
        const body = typeof options.body === 'string' ? JSON.parse(options.body) : options.body;
        if (rest === 'passcode') {
            if (body.passcode !== PASSCODE) return this.reply(401, { success: false, error: 'That passcode is not right' });
            this.pass = true;
            return this.reply(200, { success: true });
        }
        if (!this.pass) return this.reply(401, { success: false, error: 'This link has a passcode.' });
        if (rest === 'guest') return this.reply(200, { success: true, guest: '7.abc' });
        if (rest === 'upload') {
            assert.equal(body.guest, '7.abc');
            if (this.busyBegins > 0) {
                this.busyBegins -= 1;
                return this.reply(429, { success: false, error: SENDING });
            }
            if (this.uploads.size >= this.atOnce) return this.reply(429, { success: false, error: SENDING });
            const id = `u${String(this.next++).padStart(23, '0')}`;
            this.uploads.set(id, { name: body.name, size: body.size, bytes: [] });
            this.mostOpen = Math.max(this.mostOpen, this.uploads.size);
            return this.reply(200, { success: true, upload: id, offset: 0, chunk: CHUNK });
        }
        const upload = this.uploads.get(where.searchParams.get('upload'));
        if (method === 'GET') {
            return upload ? this.reply(200, { success: true, offset: upload.bytes.length, size: upload.size, done: false })
                : this.reply(404, { success: false, error: 'There is no such upload: begin the file again.' });
        }
        const offset = Number(where.searchParams.get('offset'));
        const at = turn => turn && upload && turn[0] === upload.name && turn[1] === offset;
        if (at(this.holdAt)) {
            this.holdAt = null;
            this.held = true;
            return new Promise(() => {});
        }
        if (at(this.forgetAt)) {
            this.forgetAt = null;
            this.uploads.delete(where.searchParams.get('upload'));
        }
        if (at(this.passGoneAt)) {
            this.passGoneAt = null;
            this.pass = false;
            return this.reply(401, { success: false, error: 'This link has a passcode.' });
        }
        if (!this.uploads.has(where.searchParams.get('upload'))) {
            return this.reply(404, { success: false, error: 'There is no such upload: begin the file again.' });
        }
        if (offset !== upload.bytes.length) this.behind += 1;
        if (offset !== upload.bytes.length) return this.reply(409, { success: false, error: 'not the next one', offset: upload.bytes.length });
        const data = [...new Uint8Array(await this.read(body))];
        upload.bytes.push(...data);
        if (at(this.closeAfter)) this.closed = true;
        if (at(this.loseAnswer)) {
            this.loseAnswer = null;
            throw new TypeError('Failed to fetch');
        }
        if (upload.bytes.length < upload.size) return this.reply(200, { success: true, offset: upload.bytes.length, size: upload.size, done: false });
        this.uploads.delete(where.searchParams.get('upload'));
        if (upload.name.endsWith('.heic')) return this.reply(400, { success: false, error: NOT_TAKEN });
        this.kept.set(upload.name, upload.bytes);
        return this.reply(200, { success: true, offset: upload.size, size: upload.size, done: true, new: true });
    }
}

const bytesOf = (seed, count) => Array.from({ length: count }, (_, i) => (seed * 31 + i) % 256);

/** What the page keeps in its tab's sessionStorage, by the link's address. */
const KEPT = 'tagpup.drop:/s/Zx9_-token/drop';

/** The guest's page at the link's address, its requests answered by `server`; `kept` the tab's sessionStorage before. */
async function openedPage(t, server, kept = {}) {
    testClock(t);
    const dom = new JSDOM(fs.readFileSync(path.join(SHARE, 'drop.html'), 'utf8'), {
        url: 'https://drop.example.org/s/Zx9_-token/drop', runScripts: 'outside-only', pretendToBeVisual: true });
    const { window } = dom;
    t.after(() => window.close());
    for (const [key, value] of Object.entries(kept)) window.sessionStorage.setItem(key, value);
    window.fetch = (url, options) => server.fetch(url, options);
    server.read = blob => new Promise((resolve, reject) => {   // jsdom's Blob has no arrayBuffer(); its FileReader reads it
        const reader = new window.FileReader();
        reader.onload = () => resolve(reader.result);
        reader.onerror = () => reject(reader.error);
        reader.readAsArrayBuffer(blob);
    });
    window.eval(pageScript(SHARE, undefined, 'drop.html'));
    await flush(window, 6);
    return window;
}

async function submit(window, form, field, value) {
    const $ = id => window.document.getElementById(id);
    $(field).value = value;
    $(form).dispatchEvent(new window.Event('submit', { cancelable: true, bubbles: true }));
    await flush(window, 6);
}

/** The guest's name given past the passcode card. */
async function welcomed(window) {
    await submit(window, 'drop-passcode-form', 'drop-passcode-input', PASSCODE);
    await submit(window, 'drop-name-form', 'drop-name-input', 'Marta Quillfeather');
}

function pick(window, files) {
    const input = window.document.getElementById('drop-input');
    const picked = files.map(([name, bytes]) => new window.File([new Uint8Array(bytes)], name, { lastModified: 1 }));
    Object.defineProperty(input, 'files', { configurable: true, value: picked });
    input.dispatchEvent(new window.Event('change', { bubbles: true }));
}

/** Each file's row as the guest reads it: [name, where it stands, what it says]. */
const rows = window => [...window.document.querySelectorAll('.drop-file')].map(row => [
    row.querySelector('.drop-file-name').textContent, row.dataset.stands, row.querySelector('.drop-file-said').textContent]);

async function until(window, done, what, ms = 60000) {
    for (let waited = 0; waited < ms; waited += 50) {
        if (done()) return;
        await advance(window, 50);
    }
    assert.fail(`${what} after ${ms} ms: ${JSON.stringify(rows(window))}`);
}

test('a guest gives the passcode, then their name, and sends three files: one told to wait, one cut off, one refused', async (t) => {
    const server = new DropServer();
    const window = await openedPage(t, server);
    const $ = id => window.document.getElementById(id);
    assert.equal($('drop-passcode').hidden, false, 'the passcode is asked first');
    assert.equal($('drop-send').hidden, true);

    await submit(window, 'drop-passcode-form', 'drop-passcode-input', 'K7mPq2Rs9xTq');
    assert.equal($('drop-passcode').hidden, false, 'a wrong passcode keeps the card');
    assert.equal($('drop-passcode-said').textContent, 'That passcode is not right');
    await submit(window, 'drop-passcode-form', 'drop-passcode-input', PASSCODE);
    assert.equal($('drop-name').hidden, false, 'the right one asks the name');
    await submit(window, 'drop-name-form', 'drop-name-input', 'Marta Quillfeather');
    assert.equal($('drop-send').hidden, false);
    assert.match($('drop-who').textContent, /^Sending as Marta Quillfeather\. Send by .+; what is sent after it still arrives, marked late\.$/);

    const photo = bytesOf(1, 10);
    const clip = bytesOf(3, 13);
    server.busyBegins = 1;
    server.loseAnswer = ['VID_2003.mov', 4];
    pick(window, [['IMG_2001.jpg', photo], ['IMG_2002.heic', bytesOf(2, 6)], ['VID_2003.mov', clip]]);
    await flush(window, 4);
    assert.equal(rows(window).length, 3, 'each file shows at once');
    await until(window, () => $('drop-summary').textContent !== '', 'the page never said what was sent');

    assert.deepEqual(rows(window), [
        ['IMG_2001.jpg', 'done', 'Sent.'],
        ['IMG_2002.heic', 'refused', NOT_TAKEN],
        ['VID_2003.mov', 'done', 'Sent.'],
    ]);
    assert.equal($('drop-summary').textContent, 'Sent: IMG_2001.jpg, VID_2003.mov. Not sent: IMG_2002.heic.');
    assert.deepEqual(server.kept.get('IMG_2001.jpg'), photo, 'the photo arrived whole');
    assert.deepEqual(server.kept.get('VID_2003.mov'), clip, 'the clip arrived whole, its lost answer gone on from, no byte twice');
    assert.ok(server.mostOpen <= 3, `${server.mostOpen} uploads open at once`);
    assert.equal(server.asked.filter(asked => asked.startsWith('POST upload')).length, 4, 'the begin told to wait asked once more');
    assert.equal(server.behind, 1, 'the part whose answer was lost was sent again once, told to go on from the next');
    for (const bar of window.document.querySelectorAll('.drop-file progress')) assert.ok(bar.value <= bar.max);
});

test('the page sends no more files at once than the server says one guest may', async (t) => {
    const server = new DropServer();
    server.atOnce = 2;
    const window = await openedPage(t, server);
    await welcomed(window);
    pick(window, [['IMG_5001.jpg', bytesOf(7, 9)], ['IMG_5002.jpg', bytesOf(8, 9)], ['IMG_5003.jpg', bytesOf(9, 9)]]);
    await until(window, () => rows(window).every(row => row[1] === 'done'), 'the three were never sent');
    assert.equal(server.mostOpen, 2);
    assert.equal(server.asked.filter(asked => asked.startsWith('POST upload')).length, 3,
        'no begin asked for a place the server does not give');
});

test('a link opened past its date says it is still open and that what is sent arrives late, and sends', async (t) => {
    const server = new DropServer();
    server.late = true;
    const window = await openedPage(t, server);
    const $ = id => window.document.getElementById(id);
    await welcomed(window);
    assert.match($('drop-who').textContent,
        /^Sending as Marta Quillfeather\. This link is still open after .+: what you send now arrives marked late\.$/);
    assert.doesNotMatch($('drop-who').textContent, /closed|ended/);
    pick(window, [['IMG_5101.jpg', bytesOf(7, 9)]]);
    await until(window, () => rows(window)[0][1] === 'done', 'the photo was never sent');
    assert.equal($('drop-closed').hidden, true);
});

test('a link opened while the server cannot answer says to open it again in a moment, not that it is gone', async (t) => {
    for (const [status, title, said] of [
        [503, 'This link cannot be reached right now', 'This link cannot be reached right now: open the link again in a moment.'],
        [404, 'This link no longer opens', 'This link no longer opens: ask the person who shared it for the new one.']]) {
        const server = new DropServer();
        server.dataStatus = status;
        const window = await openedPage(t, server);
        const $ = id => window.document.getElementById(id);
        assert.deepEqual([$('drop-ended').hidden, $('drop-ended-title').textContent, $('drop-ended-said').textContent],
            [false, title, said], String(status));
        assert.deepEqual(server.asked, ['GET data']);
    }
});

test('the link closing mid-upload stops the file under way and says so; the files sent stay sent', async (t) => {
    const server = new DropServer();
    const window = await openedPage(t, server);
    const $ = id => window.document.getElementById(id);
    await welcomed(window);
    pick(window, [['IMG_3001.jpg', bytesOf(4, 6)]]);
    await until(window, () => rows(window)[0][1] === 'done', 'the first photo was never sent');
    server.closeAfter = ['VID_3002.mp4', 4];
    pick(window, [['VID_3002.mp4', bytesOf(5, 12)]]);
    await until(window, () => $('drop-closed').hidden === false, 'the closing was never said');
    assert.deepEqual(rows(window), [['IMG_3001.jpg', 'done', 'Sent.'], ['VID_3002.mp4', 'stopped', 'Not sent: the link closed.']]);
    assert.equal($('drop-closed').textContent, 'This link has closed: ask the person who shared it.');
    assert.equal($('drop-input').disabled, true, 'nothing more can be picked');
    assert.equal($('drop-summary').textContent, 'Sent: IMG_3001.jpg. Not sent: VID_3002.mp4.');
    const after = server.asked.length;
    await advance(window, 5000);
    assert.equal(server.asked.length, after, 'nothing is asked once the link closed');
});

test('an upload removed after an idle quarter hour is begun again, and a pass a day old asks the passcode again', async (t) => {
    const server = new DropServer();
    const window = await openedPage(t, server);
    const $ = id => window.document.getElementById(id);
    await welcomed(window);
    const photo = bytesOf(6, 11);
    server.forgetAt = ['IMG_4001.jpg', 8];
    server.passGoneAt = ['IMG_4001.jpg', 4];
    pick(window, [['IMG_4001.jpg', photo]]);
    await until(window, () => $('drop-passcode').hidden === false, 'the passcode was never asked again');
    assert.deepEqual(rows(window)[0], ['IMG_4001.jpg', 'sending', 'Waiting for the passcode.']);
    await submit(window, 'drop-passcode-form', 'drop-passcode-input', PASSCODE);
    assert.equal($('drop-send').hidden, false, 'back to the files, the name not asked again');
    await until(window, () => rows(window)[0][1] === 'done', 'the photo was never sent');
    assert.deepEqual(server.kept.get('IMG_4001.jpg'), photo, 'begun again from its start, whole');
    assert.equal(server.asked.filter(asked => asked.startsWith('POST upload')).length, 2, 'begun twice');
});

test('a reload mid-file goes on from where the server has it; the next guest on the phone gives their own name', async (t) => {
    const server = new DropServer();
    const first = await openedPage(t, server);
    const $1 = id => first.document.getElementById(id);
    await welcomed(first);
    assert.deepEqual([$1('drop-not-me').hidden, $1('drop-not-me').textContent], [false, 'Not Marta Quillfeather?']);
    const photo = bytesOf(10, 11);
    server.holdAt = ['IMG_6001.jpg', 8];
    pick(first, [['IMG_6001.jpg', photo]]);
    await until(first, () => server.held, 'the third part never went out');
    assert.equal($1('drop-not-me').disabled, true, 'not while a file is under way');
    $1('drop-not-me').click();
    await flush(first, 4);
    assert.equal($1('drop-send').hidden, false, 'a press mid-file changes nothing');

    const kept = JSON.parse(first.sessionStorage.getItem(KEPT));
    assert.deepEqual(Object.keys(kept).sort(), ['guest', 'name', 'uploads'], 'the guest and the uploads begun, nothing more');
    assert.deepEqual([kept.guest, kept.name, Object.keys(kept.uploads).length], ['7.abc', 'Marta Quillfeather', 1]);
    assert.ok(!first.sessionStorage.getItem(KEPT).includes(PASSCODE), 'the passcode is never kept');

    const second = await openedPage(t, server, { [KEPT]: first.sessionStorage.getItem(KEPT) });   // the tab reloaded
    const $2 = id => second.document.getElementById(id);
    assert.deepEqual([$2('drop-passcode').hidden, $2('drop-name').hidden, $2('drop-send').hidden], [true, true, false],
        'straight back to the files: the pass is the browser\'s, the name kept');
    assert.match($2('drop-who').textContent, /^Sending as Marta Quillfeather\./);
    pick(second, [['IMG_6001.jpg', photo]]);
    await until(second, () => rows(second)[0][1] === 'done', 'the photo picked again was never sent');
    assert.deepEqual(server.kept.get('IMG_6001.jpg'), photo, 'gone on from the server\'s offset, whole, no byte twice');
    assert.equal(server.behind, 0);
    assert.equal(server.asked.filter(asked => asked.startsWith('POST upload')).length, 1, 'gone on with, not begun again');
    assert.ok(server.asked.includes(`GET chunk?upload=${Object.values(kept.uploads)[0]}`), 'asked where it stood');
    assert.deepEqual(JSON.parse(second.sessionStorage.getItem(KEPT)).uploads, {}, 'a file sent is forgotten');

    assert.equal($2('drop-not-me').disabled, false);
    $2('drop-not-me').click();
    await flush(second, 4);
    assert.equal($2('drop-name').hidden, false, 'the next guest is asked their name');
    assert.equal(second.sessionStorage.getItem(KEPT), null, 'the guest before is forgotten');
    assert.deepEqual([rows(second), $2('drop-summary').textContent, $2('drop-not-me').hidden], [[], '', true],
        'nothing of the guest before is shown');
    await submit(second, 'drop-name-form', 'drop-name-input', 'Ines Calloway');
    assert.equal($2('drop-send').hidden, false, 'the passcode is not asked again');
    assert.match($2('drop-who').textContent, /^Sending as Ines Calloway\./);
    assert.equal($2('drop-not-me').textContent, 'Not Ines Calloway?');
    assert.equal(JSON.parse(second.sessionStorage.getItem(KEPT)).name, 'Ines Calloway');
});

test('a closed link opened says it ended and to ask for a new one, and nothing more is asked of it', async (t) => {
    const server = new DropServer();
    server.closed = true;
    const window = await openedPage(t, server);
    const $ = id => window.document.getElementById(id);
    assert.equal($('drop-ended').hidden, false);
    assert.equal($('drop-ended-title').textContent, 'This link has ended');
    assert.equal($('drop-ended-said').textContent, 'This link has ended: ask the person who shared it for a new one.');
    assert.equal($('drop-passcode').hidden, true);
    assert.deepEqual(server.asked, ['GET data']);
});

// One number, said by the four pages that say a size (#6562): the guest's drop, Status > Libraries (the activity page),
// a photo's Size line in the library, and the admin's Looked at. 12,345,678 bytes is "11.8 MB" in units of 1,024.
test('one number of bytes reads the same to the guest, in Libraries, on a photo\'s Size line and in Looked at', async (t) => {
    const size = 12345678;
    const drop = new DropServer();
    drop.holdAt = ['IMG_2001.jpg', 0];   // the row is drawn at once: none of the file need arrive
    const guest = await openedPage(t, drop);
    await welcomed(guest);
    const file = new guest.File(['x'], 'IMG_2001.jpg', { lastModified: 1 });
    Object.defineProperty(file, 'size', { value: size });
    const input = guest.document.getElementById('drop-input');
    Object.defineProperty(input, 'files', { configurable: true, value: [file] });
    input.dispatchEvent(new guest.window.Event('change', { bubbles: true }));
    await flush(guest, 4);

    const libraries = { libraries: ACTIVITY.libraries.libraries.map(each => (each.name !== 'harbour' ? each
        : { ...each, database: { bytes: size, wal_bytes: 0 } })) };
    const activity = await loadApp('activity', { t, url: 'http://localhost:8090/activity/?every=5000#libraries',
        server: new FakeServer().on('/api/activity/libraries', libraries).on('/api/activity/now', ACTIVITY.now)
            .on('/api/activity/jobs', ACTIVITY.jobs) });

    const photo = { path: 'D:\\Pictures\\Run\\a.jpg', filename: 'a.jpg', title: '', captions: '', date_taken: '2026:03:15 09:00:00',
        people: [], keywords: [], suggestions: null, size };
    const library = await loadApp('tagpup', { t, server: new FakeServer()
        .on('/api/folder/scan', [photo]).on('/api/taxonomy/tree', []).on('/api/people', []).on('/api/tags', [])
        .on('/api/photo-faces', { faces: [], total: 0, unmatched: 0 }).on('/api/folder/suggest-status', { status: 'idle' }) });
    await openFolder(library, 'D:\\Pictures\\Run');
    await advance(library.window, 60);
    click(library.window, library.document.querySelector('.photo-item-file'));
    await advance(library.window, 40);

    const looked = await loadApp('workbench', { t, url: 'http://localhost:8090/hollow-farm/workbench/#admin/activity/looked',
        server: new FakeServer().on('/api/databases', { databases: ['hollow-farm'] }).on('/api/activity/looked', {
            days: 30, detail_days: 90, recording: true, people: [], folders: [], unread: [],
            sent: { today: { full: 1, views: 0, bytes: size }, days: 30, last_days: { full: 1, views: 0, bytes: size } } }) });
    await flush(activity.window, 8);
    await advance(looked.window, 40);

    const said = {
        guest: guest.document.querySelector('.drop-file-size').textContent,
        libraries: activity.document.querySelector('tr.library-row[data-library="harbour"]').querySelectorAll('td')[2].textContent,
        photo: library.document.getElementById('detail-size').textContent,
        looked: looked.document.querySelector('.usage-sent tbody tr').children[3].textContent,
    };
    assert.deepEqual(said, { guest: '11.8 MB', libraries: '11.8 MB', photo: '11.8 MB', looked: '11.8 MB' });
    await closeAllApps();
});
