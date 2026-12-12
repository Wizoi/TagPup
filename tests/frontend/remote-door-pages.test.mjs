// The remote door's pages (tagpup/web/auth.py): every write carries X-TagPup, a 401 sends the page to sign in keeping
// its address, once, and the sign-in page goes back only to an address of this site (I12).
import test from 'node:test';
import assert from 'node:assert/strict';

const moved = [];
const sent = [];
let status = 200;
globalThis.location = { origin: 'https://photos.example.org', pathname: '/library/mobile.html', search: '?tab=today', hash: '#7', assign: url => moved.push(url) };
globalThis.fetch = async (url, options) => {
    sent.push([url, options]);
    return { status, ok: status < 300, headers: { get: () => null }, json: async () => ({ success: status < 300 }) };
};

const { api } = await import('../../web/common/api.js');
const { nextAddress } = await import('../../web/signin/signin.js');

test('a write carries X-TagPup beside its own headers, a read does not', async () => {
    status = 200;
    await api.fetch('/api/library/ids', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
    await api.fetch('/api/tags');
    assert.deepEqual(sent.at(-2)[1].headers, { 'Content-Type': 'application/json', 'X-TagPup': '1' });
    assert.equal(sent.at(-1)[1], undefined);
});

test('a 401, signed out in another tab, goes to sign in with the address, once, and no caller is answered a failure to paint', async () => {
    status = 401;
    const settled = [];
    const asked = [api.fetch('/api/tags'), api.json('/api/people'), api.fetch('/api/library/ids', { method: 'POST', body: '{}' })];
    asked.forEach((made, at) => made.then(() => settled.push(at), () => settled.push(at)));
    for (let tick = 0; tick < 10; tick++) await new Promise(resolve => setTimeout(resolve, 0));
    assert.deepEqual(moved, ['/signin?next=' + encodeURIComponent('/library/mobile.html?tab=today#7')]);
    assert.deepEqual(settled, [],'a request answered 401 was settled while the page goes to sign in');
});

test('signed in, the page goes back to an address of this site only', () => {
    assert.equal(nextAddress('?next=%2Flibrary%2Fmobile.html'), '/library/mobile.html');
    assert.equal(nextAddress('?next=%2Flibrary%2F%3Ftab%3Dtoday%237'), '/library/?tab=today#7');
    for (const elsewhere of ['?next=https%3A%2F%2Fevil.example.org', '?next=%2F%2Fevil.example.org', '?next=%2F%5Cevil',
        '?next=%2F%09%2Fevil.example.org', '?next=%2F%0A%2Fevil.example.org', '?next=%2F%0D%2Fevil.example.org',
        '?next=%2F..%2F%2Fevil.example.org', '?next=%2F.%2F%2Fevil.example.org', '?next=%2Flibrary%2F..%2F%2Fevil.example.org%2Fx', '']) {
        assert.equal(nextAddress(elsewhere), '/', elsewhere);
    }
});
