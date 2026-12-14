// A stranger opens a public link on a slow phone (I35; web/share/share.js): a grid of sixty pictures never asks the
// server more than its 30 a second from one address, nor more than a few at once; a picture refused for asking too fast
// is asked again, and the photo open in the viewer goes ahead of the grid's; a title or a name holding markup is shown as
// the text it is; the grid's rows fill the width, a picture arriving never moves a row above it, and a link of a few
// photos shows them large. What a stylesheet decides (a card hidden, a photo fitted) a real browser checks
// (tests/test_a_stranger_sees_the_shared_page_in_a_browser.py).
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { JSDOM } from 'jsdom';
import { REPO_ROOT, pageScript, flush } from './harness.mjs';

const { AT_ONCE, PER_SECOND, AGAIN_MS, addressesOf, pictureQueue, counted, justify, few } = await import('../../web/share/share.js');

function clock() {
    let now = 0;
    const timers = [];
    return {
        now: () => now,
        later: (fn, ms) => timers.push({ at: now + ms, fn }),
        async run(until) {
            while (now <= until) {
                for (const due of timers.filter(t => t.at <= now)) {
                    timers.splice(timers.indexOf(due), 1);
                    due.fn();
                }
                await new Promise(resolve => setImmediate(resolve));
                now += 10;
            }
        },
    };
}

test('a grid of sixty asks at most PER_SECOND a second and AT_ONCE at once, all of them in the end', async () => {
    const time = clock();
    const started = [];
    let out = 0;
    let most = 0;
    const fetcher = (url) => {
        started.push([time.now(), url]);
        out += 1;
        most = Math.max(most, out);
        return new Promise(resolve => time.later(() => { out -= 1; resolve({ status: 200, ok: true }); }, 20));
    };
    const queue = pictureQueue(fetcher, time);
    const asked = Array.from({ length: 60 }, (_, i) => queue.ask(addressesOf('/s/abc').grid(i + 1)));
    await time.run(5000);
    assert.equal((await Promise.all(asked)).length, 60);
    assert.ok(most <= AT_ONCE, `${most} at once`);
    for (const [at] of started) {
        assert.ok(started.filter(([other]) => other > at - 1000 && other <= at).length <= PER_SECOND);
    }
    assert.ok(PER_SECOND < 30, 'under the server\'s own limit');
});

test('a picture refused for asking too fast is asked again, and the open photo goes first', async () => {
    const time = clock();
    const order = [];
    let refuse = 1;
    const fetcher = (url) => {
        order.push(url);
        if (url.endsWith('/t/1') && refuse-- > 0) return Promise.resolve({ status: 429, ok: false });
        return Promise.resolve({ status: 200, ok: true });
    };
    const queue = pictureQueue(fetcher, time);
    const grid = queue.ask('/s/abc/t/1');
    await time.run(AGAIN_MS + 50);
    assert.equal((await grid).status, 200);
    assert.deepEqual(order, ['/s/abc/t/1', '/s/abc/t/1']);
    const begun = [];
    const held = pictureQueue((url) => {
        begun.push(url);
        return new Promise(resolve => time.later(() => resolve({ status: 200, ok: true }), 100));
    }, time);
    for (let n = 1; n <= AT_ONCE + 2; n++) held.ask(`/s/abc/t/${n}`);
    held.ask('/s/abc/i/9', true);
    await time.run(time.now() + 200);
    assert.equal(begun[AT_ONCE], '/s/abc/i/9', 'the photo open in the viewer is asked before the rest of the grid');
    assert.equal(addressesOf('/s/abc/').large(3), '/s/abc/i/3');
    assert.equal(counted(1), '1 photo');
    assert.equal(counted(1200), '1,200 photos');
});

test('every address the page asks is under its own link', () => {
    const at = addressesOf('/s/Zx9_-token');
    for (const url of [at.data, at.passcode, at.grid(1), at.large(40)]) assert.match(url, /^\/s\/Zx9_-token\//);
});

test('after Update link the pictures are asked at new addresses, so none a browser kept is shown for another item', () => {
    const before = addressesOf('/s/Zx9_-token');
    const after = addressesOf('/s/Zx9_-token', '3fa2b1c0d9e8');
    assert.equal(after.grid(2), '/s/Zx9_-token/t/2?v=3fa2b1c0d9e8');
    assert.equal(after.large(2), '/s/Zx9_-token/i/2?v=3fa2b1c0d9e8');
    assert.notEqual(before.grid(2), after.grid(2));
    assert.equal(after.data, before.data, 'the data is asked where it always is');
});

test('each row of the grid fills its width, and a picture arriving never moves a row above it', () => {
    const width = 1376;
    const gap = 4;
    const shapes = [1.5, 0.75, 3.33, 1, 1.5, 0.67, 1.78, 1.5, 0.75, 1.5, 2.4, 0.8];
    const all = justify(shapes, width, 240, gap);
    assert.ok(all.rows.length >= 2);
    for (const row of all.rows) {
        const used = shapes.slice(row.from, row.to).reduce((sum, r) => sum + r * row.height, 0) + gap * (row.to - row.from - 1);
        assert.ok(Math.abs(used - width) < 0.01, `a row ${used} wide`);
        assert.ok(row.height <= 240, 'no row taller than asked');
    }
    assert.ok(all.rest < shapes.length && all.rest === all.rows.at(-1).to, 'the short last row is left at the rows\' height');
    const known = shapes.map((r, i) => (i < 7 ? r : null));
    const early = justify(known, width, 240, gap);
    assert.deepEqual(early.rows, all.rows.filter(row => row.to <= early.rest), 'the rows laid before stay as they were');
    assert.ok(early.rest <= 7, 'nothing is laid past the first shape not known');
});

test('a link of one to three photos shows them large, centred rows no wider than the window', () => {
    const [one] = few([0.75], 1376, 630, 12);
    assert.deepEqual([one.from, one.to, one.height], [0, 1, 630], 'one portrait as tall as the window allows');
    const three = few([1.5, 0.75, 3.33], 1376, 630, 12);
    assert.deepEqual(three.map(row => [row.from, row.to]), [[0, 2], [2, 3]]);
    assert.ok(three[1].height <= three[0].height, 'the last row no taller than the one above');
    for (const row of three) assert.ok([1.5, 0.75, 3.33].slice(row.from, row.to).reduce((s, r) => s + r * row.height, 0) <= 1376.01);
    const phone = few([1.5, 1.5, 1.5], 390, 590, 12);
    assert.equal(phone.length, 3, 'on a phone each on a row of its own');
    assert.ok(phone.every(row => Math.abs(row.height * 1.5 - 390) < 0.01), 'each as wide as the phone');
});

test('a link titled with markup shows its title and its sharer as text, never as elements', async (t) => {
    const share = path.join(REPO_ROOT, 'web', 'share');
    const dom = new JSDOM(fs.readFileSync(path.join(share, 'index.html'), 'utf8'), {
        url: 'https://photos.example.org/s/Zx9_-token', runScripts: 'outside-only', pretendToBeVisual: true });
    const { window } = dom;
    t.after(() => window.close());
    window.IntersectionObserver = class { observe() {} unobserve() {} disconnect() {} };
    const title = 'Beach <img src="x" onerror="alert(1)"> days';
    const told = { success: true, title, count: 2, shared_by: '<b>Tern</b> Holloway' };
    window.fetch = async () => ({ status: 200, ok: true, json: async () => told });
    window.eval(pageScript(share));
    await flush(window, 8);
    const heading = window.document.getElementById('share-title');
    assert.equal(window.document.getElementById('share-album').hidden, false, 'the album did not open');
    assert.equal(heading.textContent, title);
    assert.equal(heading.children.length, 0, 'the title became an element');
    assert.equal(window.document.title, title);
    const by = window.document.getElementById('share-by');
    assert.equal(by.textContent, 'Shared by <b>Tern</b> Holloway');
    assert.equal(by.children.length, 0, 'the name became an element');
    assert.equal(window.document.querySelectorAll('img[src="x"], b').length, 0);
});

/** The viewer page in a document of its own at an album link, its requests answered by `answer(url)`. */
async function openedPage(t, answer) {
    const share = path.join(REPO_ROOT, 'web', 'share');
    const dom = new JSDOM(fs.readFileSync(path.join(share, 'index.html'), 'utf8'), {
        url: 'https://photos.example.org/s/Zx9_-token', runScripts: 'outside-only', pretendToBeVisual: true });
    const { window } = dom;
    t.after(() => window.close());
    window.IntersectionObserver = class { observe() {} unobserve() {} disconnect() {} };
    window.URL.createObjectURL = () => 'blob:picture';
    const asked = [];
    window.fetch = async (url) => {
        asked.push(String(url));
        return answer(String(url));
    };
    window.eval(pageScript(share));
    await flush(window, 12);
    return { window, asked };
}

const headers = (named = {}) => ({ get: name => named[name] ?? null });

test('a picture answered 409 (the album changed since the page read it) reads the album again, its pictures at the new version', async (t) => {
    let version = 'old';
    const album = { description: '', header_style: 'full', header_y: 50, header: 1, cover: 1, slideshow: true, download: false };
    const { asked } = await openedPage(t, (url) => {
        if (url.endsWith('/data')) {
            const told = { success: true, title: 'Shore days', count: 3, version, album };
            version = 'new';
            return { status: 200, ok: true, headers: headers(), json: async () => told };
        }
        if (url.includes('v=old')) return { status: 409, ok: false, headers: headers(), text: async () => 'changed' };
        return { status: 200, ok: true, headers: headers(), blob: async () => ({}) };
    });
    assert.equal(asked.filter(url => url.endsWith('/data')).length, 2, 'the album read again once');
    assert.ok(asked.some(url => url.endsWith('/i/1?v=new')), 'the header asked at the new version');
});

test("a passcode link's card shows a door picture only when its 401 says it has one (an album's)", async (t) => {
    for (const [said, door] of [[{}, false], [{ 'X-Share-Door': '1' }, true]]) {
        const { window } = await openedPage(t, () => ({ status: 401, ok: false, headers: headers(said), text: async () => '' }));
        assert.equal(window.document.getElementById('share-passcode').hidden, false, 'the card asks the passcode');
        assert.equal(Boolean(window.document.getElementById('share-door').getAttribute('src')), door,
            door ? "an album's door" : "a collection's link asks no /door");
    }
});
