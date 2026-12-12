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
const { nextAddress, send, wireReveal } = await import('../../web/signin/signin.js');

test('a person checks the password they typed with Show, then hides it again', () => {
    const field = { type: 'password', focus() {} };
    const button = {
        dataset: { reveal: 'signin-password' }, textContent: 'Show', attrs: {},
        addEventListener(kind, fn) { this.press = fn; },
        setAttribute(name, value) { this.attrs[name] = value; },
    };
    wireReveal({ querySelectorAll: () => [button], getElementById: id => (id === 'signin-password' ? field : null) });
    button.press();
    assert.deepEqual([field.type, button.textContent, button.attrs['aria-pressed']], ['text', 'Hide', 'true']);
    button.press();
    assert.deepEqual([field.type, button.textContent, button.attrs['aria-pressed']], ['password', 'Show', 'false']);
});

test('a second press of Sign in while the server answers sends nothing twice', async () => {
    status = 200;
    const button = { disabled: false };
    const form = { querySelector: () => button, querySelectorAll: () => [] };
    const said = { textContent: '', closest: () => form };
    const asking = send('/api/signin', { login: 'wren', password: 'x' }, said);
    assert.equal(button.disabled, true, 'the button could be pressed again while signing in');
    assert.equal(await asking, true);
    assert.equal(button.disabled, false);
});

test('a password shown with Show is hidden again when it is sent, so a refusal leaves it unreadable', async () => {
    status = 200;
    const field = { type: 'text', focus() {} };
    const reveal = {
        dataset: { reveal: 'signin-password' }, textContent: 'Hide', attrs: {},
        setAttribute(name, value) { this.attrs[name] = value; },
    };
    const form = {
        querySelector: () => null,
        querySelectorAll: () => [reveal],
        ownerDocument: { getElementById: id => (id === 'signin-password' ? field : null) },
    };
    await send('/api/signin', { login: 'wren', password: 'x' }, { textContent: '', closest: () => form });
    assert.deepEqual([field.type, reveal.textContent, reveal.attrs['aria-pressed']], ['password', 'Show', 'false']);
});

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
