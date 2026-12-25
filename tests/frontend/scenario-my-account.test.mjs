/**
 * Owner scenario (I27): a family member signed in away from this PC opens My account (/account, web/signin/account.js)
 * from the rail's Account or the phone's account button: their name and email are there to change; a new email asks
 * for their password first, a name alone does not; a new password is typed twice, and the server's sentence is shown
 * when it refuses; their other devices are counted and signed out; Sign out goes to sign in. A press while one is sent
 * sends nothing more. The admin signed in at the private address, with a public address set, is offered "Add a phone
 * for the public address" (I60): pressed, one link is made and shown with its QR code; an old sign-in is told the
 * server's sentence. Nobody else is offered it. Fictional names only.
 */
import { test, afterEach } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { JSDOM, VirtualConsole } from "jsdom";
import { FakeServer, REPO_ROOT, COMMON_DIR, pageScript, answer, flush, click } from "./harness.mjs";

// The sign-in pages are served beside the apps' (signin/ under the site's root): the harness reads a page's modules from
// its own folder, so the page is put in one of its own, its script there, as the browser would find it.
const SIGNIN = path.join(REPO_ROOT, "web", "signin");
const HTML = fs.readFileSync(path.join(SIGNIN, "account.html"), "utf8").replace('src="signin/account.js"', 'src="account.js"');
const PAGE = fs.mkdtempSync(path.join(os.tmpdir(), "tagpup-account-"));
fs.writeFileSync(path.join(PAGE, "account.html"), HTML);
fs.copyFileSync(path.join(SIGNIN, "account.js"), path.join(PAGE, "account.js"));
const SCRIPT = pageScript(PAGE, COMMON_DIR, "account.html");
fs.rmSync(PAGE, { recursive: true, force: true });

const WREN = { success: true, login: "wren", display_name: "Wren Holloway", email: "wren@example.org", admin: false, elsewhere: 2 };

const opened = [];
afterEach(() => { while (opened.length) opened.pop().close(); });

async function open(server, before = () => {}) {
  const virtualConsole = new VirtualConsole();
  const errors = [];
  virtualConsole.on("jsdomError", (e) => errors.push(e));
  const dom = new JSDOM(HTML, { url: "https://photos.example.org/account", runScripts: "outside-only", virtualConsole });
  const { window } = dom;
  opened.push(window);
  server.install(window);
  before(window);
  window.eval(SCRIPT);
  await flush(window, 4);
  const $ = (id) => window.document.getElementById(id);
  const submit = async (form) => {
    form.dispatchEvent(new window.Event("submit", { cancelable: true, bubbles: true }));
    await flush(window, 4);
  };
  return { window, $, submit, errors };
}

function server(me = WREN) {
  return new FakeServer().on(/\/api\/account$/, me);
}

test("their name, email and other devices are shown; a name changed alone asks no password", async () => {
  const fake = server().on(/\/api\/account\/details$/, { success: true, changed: 1 });
  const { $, submit } = await open(fake);
  assert.equal($("account-name").value, "Wren Holloway");
  assert.equal($("account-email").value, "wren@example.org");
  assert.match($("account-who").textContent, /wren/);
  assert.match($("account-elsewhere").textContent, /2 other devices/);
  assert.equal($("account-sign-out-elsewhere").hidden, false);
  assert.equal($("account-email-check").hidden, true, "no password asked while the email is as saved");
  $("account-name").value = "Wren H.";
  await submit($("account-details"));
  assert.deepEqual(fake.lastBody("/api/account/details"), { display_name: "Wren H.", email: "wren@example.org", password: "" });
  assert.equal($("account-details-said").textContent, "Saved.");
});

test("a new email saved signs out the other devices, and says so", async () => {
  const fake = server().on(/\/api\/account\/details$/, { success: true, changed: 1, elsewhere_ended: 2 });
  const { window, $, submit } = await open(fake);
  $("account-email").value = "wren.h@example.org";
  $("account-email").dispatchEvent(new window.Event("input"));
  $("account-email-password").value = "a long meadow walk";
  await submit($("account-details"));
  assert.equal($("account-details-said").textContent, "Saved, and your other devices are signed out.");
  assert.match($("account-elsewhere").textContent, /only here/);
  assert.equal($("account-email-check").hidden, true, "saved, the email is as saved again");
});

test("a new email asks for the password, and the server's refusal is said as it is", async () => {
  const fake = server().on(/\/api\/account\/details$/, answer(400, { success: false, error: "That email is someone else's already." }));
  const { window, $, submit } = await open(fake);
  $("account-email").value = "tamsin@example.org";
  $("account-email").dispatchEvent(new window.Event("input"));
  assert.equal($("account-email-check").hidden, false);
  assert.equal($("account-email-password").required, true);
  $("account-email-password").value = "a long meadow walk";
  await submit($("account-details"));
  assert.deepEqual(fake.lastBody("/api/account/details"),
    { display_name: "Wren Holloway", email: "tamsin@example.org", password: "a long meadow walk" });
  assert.equal($("account-details-said").textContent, "That email is someone else's already.");
});

test("a new password typed twice differently is not sent; typed alike it is, and the other devices are signed out", async () => {
  const fake = server().on(/\/api\/account\/password$/, { success: true, changed: 1, elsewhere_ended: 2 });
  const { $, submit } = await open(fake);
  $("account-current").value = "a long meadow walk";
  $("account-new").value = "a longer river path";
  $("account-again").value = "a longer river pith";
  await submit($("account-password"));
  assert.equal(fake.urls().filter((u) => u.endsWith("/api/account/password")).length, 0);
  assert.match($("account-password-said").textContent, /not the same/);
  $("account-again").value = "a longer river path";
  await submit($("account-password"));
  assert.deepEqual(fake.lastBody("/api/account/password"), { current: "a long meadow walk", new: "a longer river path" });
  assert.match($("account-password-said").textContent, /other devices are signed out/);
  assert.equal($("account-current").value, "", "the form is emptied");
  assert.equal($("account-sign-out-elsewhere").hidden, true);
});

test("Sign out everywhere else, pressed twice quickly, is sent once and says so", async () => {
  const fake = server().on(/\/api\/account\/sign-out-elsewhere$/, { success: true, changed: 2 });
  const { window, $ } = await open(fake);
  click(window, $("account-sign-out-elsewhere"));
  click(window, $("account-sign-out-elsewhere"));
  await flush(window, 4);
  assert.equal(fake.urls().filter((u) => u.endsWith("/api/account/sign-out-elsewhere")).length, 1);
  assert.equal($("account-devices-said").textContent, "Signed out everywhere else.");
  assert.match($("account-elsewhere").textContent, /only here/);
  assert.equal($("account-sign-out-elsewhere").hidden, true);
});

test("signed in nowhere else, there is nothing to sign out elsewhere", async () => {
  const { $ } = await open(server({ ...WREN, elsewhere: 0 }));
  assert.match($("account-elsewhere").textContent, /only here/);
  assert.equal($("account-sign-out-elsewhere").hidden, true);
});

test("Back to the photos goes straight to where My account was opened, by the browser's Back: no stop at the site's root", async () => {
  const from = "/birch-lane/mobile.html?tab=grid#recent";
  const { window, $ } = await open(server(), (w) => w.sessionStorage.setItem("tagpup.account.from", from));
  const back = $("account-back");
  assert.equal(back.getAttribute("href"), from);
  let backs = 0;
  window.history.back = () => { backs += 1; };
  window.history.pushState({}, "", "/account");   // the page it came from is a step back
  const press = new window.MouseEvent("click", { bubbles: true, cancelable: true, button: 0 });
  back.dispatchEvent(press);
  assert.equal(backs, 1);
  assert.equal(press.defaultPrevented, true, "one step back, not a new load of the page");
});

test("opened from nowhere said, Back goes to the library opened last; an address of another site is none", async () => {
  const remembered = (w) => w.localStorage.setItem("tagpup.library", "birch-lane");
  const plain = await open(server(), remembered);
  assert.equal(plain.$("account-back").getAttribute("href"), "/birch-lane/");
  for (const elsewhere of ["//evil.example.org/", "https://evil.example.org/", "/\\evil.example.org", "/account"]) {
    const { $ } = await open(server(), (w) => { remembered(w); w.sessionStorage.setItem("tagpup.account.from", elsewhere); });
    assert.equal($("account-back").getAttribute("href"), "/birch-lane/", elsewhere);
  }
});

const WARDEN = { ...WREN, login: "warden", display_name: "Ada Warden", admin: true, capped: false,
  public_address: "https://pond.example.org" };
const LINK = "https://pond.example.org/add-phone#Qm9ndXNUb2tlbk9mRm9ydHlUaHJlZUNoYXJhY3RlcnNYWQ";

test("the Admin card opens the overview, and is shown to an admin who is not capped, no one else (I68)", async () => {
  for (const [who, shown] of [[WREN, false], [{ ...WARDEN, capped: true }, false], [WARDEN, true]]) {
    const { $ } = await open(server(who));
    assert.equal($("account-admin").hidden, !shown, JSON.stringify(who));
  }
  const { $ } = await open(server(WARDEN));
  assert.equal($("account-admin").querySelector("a").getAttribute("href"), "/workbench/#admin");
});

test("Add a phone for the public address is offered only to an admin, at the private address, with a public address", async () => {
  for (const [who, shown] of [[WREN, false], [{ ...WARDEN, capped: true }, false], [{ ...WARDEN, public_address: null }, false],
    [WARDEN, true]]) {
    const { $ } = await open(server(who));
    assert.equal($("account-phone").hidden, !shown, JSON.stringify(who));
  }
});

test("pressed twice quickly, one phone link is made and shown with its QR code; an old sign-in is told why not", async () => {
  const fake = server(WARDEN).on(/\/api\/account\/phone-link$/, { success: true, link: LINK, expires_at: "2026-12-20T18:40:00Z" });
  const { window, $ } = await open(fake);
  click(window, $("account-phone-make"));
  click(window, $("account-phone-make"));
  await flush(window, 4);
  assert.equal(fake.urls().filter((u) => u.endsWith("/api/account/phone-link")).length, 1);
  assert.equal($("account-phone-made").hidden, false);
  assert.equal($("account-phone-link").value, LINK);
  assert.ok($("account-phone-qr").querySelector("svg.qr-code"), "its QR code, drawn in the page");
  const said = "To add a passkey, sign out and sign in again first: one is added only in the 10 minutes after a sign-in.";
  const stale = server(WARDEN).on(/\/api\/account\/phone-link$/, answer(400, { success: false, error: said }));
  const old = await open(stale);
  click(old.window, old.$("account-phone-make"));
  await flush(old.window, 4);
  assert.equal(old.$("account-phone-said").textContent, said);
  assert.equal(old.$("account-phone-made").hidden, true, "no link shown");
});
