/**
 * Owner scenario (I61; docs/plans/confirm-in-place.md, CIP2): an hour after signing in at the private address, the admin
 * adds a way in -- Add a passkey on Your passkeys, Add a phone for the public address on My account -- and the server
 * asks them to confirm it's them (409 `confirm`, the `ways` they may confirm by). No signing out: "Confirm it's you"
 * opens over the page (web/common/confirm.js), their password confirms (or a passkey of theirs), and the action is sent
 * once more and done, the passkey's prompt following with no other step. A wrong password is said in the box, which
 * stays open; the one that ends the session sends the page to sign in. Only Google: the box offers Sign out. A capped
 * session's plain refusal opens no box; a confirm followed by another refusal says that one, no second box; two
 * presses at once give one box. Fictional names only.
 */
import { test, afterEach } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { JSDOM, VirtualConsole } from "jsdom";
import { FakeServer, REPO_ROOT, COMMON_DIR, pageScript, pageExports, answer, flush, click } from "./harness.mjs";

// The sign-in pages are served beside the apps' (signin/ under the site's root): each page is put in a folder of its own
// with its scripts, as the browser finds them (scenario-my-account.test.mjs).
const SIGNIN = path.join(REPO_ROOT, "web", "signin");

function signinPage(html, scripts) {
  const page = fs.readFileSync(path.join(SIGNIN, html), "utf8").replace(`src="signin/${scripts[0]}"`, `src="${scripts[0]}"`);
  const folder = fs.mkdtempSync(path.join(os.tmpdir(), "tagpup-confirm-"));
  fs.writeFileSync(path.join(folder, html), page);
  for (const script of scripts) fs.copyFileSync(path.join(SIGNIN, script), path.join(folder, script));
  // One script, not modules: a module's own address (signin.js's, for the Google mark) is the one it is served at.
  const script = pageScript(folder, COMMON_DIR, html).replace(/import\.meta\.url/g, '"https://photos.example.org/signin/x.js"');
  fs.rmSync(folder, { recursive: true, force: true });
  return { html: page, script };
}

const ACCOUNT = signinPage("account.html", ["account.js"]);
const PASSKEYS = signinPage("passkeys.html", ["passkeys.js", "signin.js"]);

// The server's sentences (tagpup/services/accounts.py), as the reply carries them.
const SIGN_IN_AGAIN = "Confirm it's you first, or sign out and sign in again: a passkey is added only in the 10 minutes "
  + "after you sign in or confirm.";
const NOT_YOUR_PASSWORD = "That is not your current password. After a few wrong tries, wait a while before trying again.";
const CAPPED = "The admin adds a passkey at the private address, not this one: here a session is a contributor's. For a "
  + "phone here, use Add a phone for the public address on My account at the private address.";
const ADMINS_ONLY = "Only an admin makes a link to add a phone.";
const PASSWORD = "a long meadow walk";
const ADA = { success: true, login: "warden", display_name: "Ada Warden", email: "", admin: true, capped: false,
  public_address: "https://pond.example.org" };
const LINK = { success: true, changed: 1, link: "https://pond.example.org/add-phone#t0ken", expires_at: "2026-12-20T21:00:00Z" };

/** The refusal that asks to confirm (tagpup/web/responses.py `refused`, a CONFIRM), with `ways`. */
const confirmFirst = (ways = ["password", "passkey"]) => answer(409, { success: false, error: SIGN_IN_AGAIN, confirm: true, ways });

/** A route answering each request with the next of `replies` (the last again once they run out). */
function inTurn(...replies) {
  let at = 0;
  return () => replies[Math.min(at++, replies.length - 1)];
}

const opened = [];
afterEach(() => { while (opened.length) opened.pop().close(); });

async function open(page, server, address, before = () => {}) {
  const virtualConsole = new VirtualConsole();
  const errors = [];
  virtualConsole.on("jsdomError", (e) => errors.push(e));
  const dom = new JSDOM(page.html, { url: `https://photos.example.org${address}`, runScripts: "outside-only", virtualConsole });
  const { window } = dom;
  opened.push(window);
  server.install(window);
  before(window);
  window.eval(page.script);
  await flush(window, 4);
  const $ = (id) => window.document.getElementById(id);
  const box = () => window.document.querySelectorAll(".confirm-box");
  const choice = (value) => window.document.querySelector(`.confirm-box [data-choice="${value}"]`);
  return { window, $, box, choice, errors };
}

const asked = (server, route) => server.urls().filter((u) => u.endsWith(route)).length;

function account(phoneLink, confirm = { success: true, changed: 1 }) {
  return new FakeServer().on(/\/api\/account$/, ADA).on(/\/api\/account\/phone-link$/, phoneLink)
    .on(/\/api\/account\/confirm$/, confirm);
}

async function typed(window, field, words) {
  field.value = words;
  field.dispatchEvent(new window.Event("input", { bubbles: true }));
}

test("an hour after signing in, Add a phone asks Confirm it's you; the password confirms and the link is made, sent once more", async () => {
  const fake = account(inTurn(confirmFirst(), LINK));
  const { window, $, box, choice } = await open(ACCOUNT, fake, "/account");
  click(window, $("account-phone-make"));
  await flush(window, 4);
  assert.equal(box().length, 1, "the box over the page, no signing out");
  assert.match(box()[0].textContent, /Confirm it's you/);
  assert.ok(box()[0].textContent.includes(SIGN_IN_AGAIN), "the server's sentence says why, as it said it");
  assert.equal(choice("passkey"), null, "no passkey offered by a browser that cannot use one");
  await typed(window, box()[0].querySelector(".confirm-box-password"), PASSWORD);
  click(window, choice("password"));
  await flush(window, 6);
  assert.deepEqual(fake.lastBody("/api/account/confirm"), { password: PASSWORD });
  assert.equal(asked(fake, "/api/account/phone-link"), 2, "the action sent once more, once");
  assert.equal(box().length, 0, "the box is gone");
  assert.equal($("account-phone-made").hidden, false);
  assert.equal($("account-phone-link").value, LINK.link);
  assert.equal($("account-phone-said").textContent, "");
});

test("a wrong password is said in the box, which stays open, three times over; an empty one is not sent", async () => {
  const fake = account(inTurn(confirmFirst(), LINK), answer(400, { success: false, error: NOT_YOUR_PASSWORD }));
  const { window, $, box, choice } = await open(ACCOUNT, fake, "/account");
  click(window, $("account-phone-make"));
  await flush(window, 4);
  const field = () => box()[0].querySelector(".confirm-box-password");
  click(window, choice("password"));
  await flush(window, 4);
  assert.equal(asked(fake, "/api/account/confirm"), 0, "an empty password is no wrong try");
  assert.equal(box()[0].querySelector(".confirm-box-said").textContent, "Type your password first.");
  for (let tries = 1; tries <= 3; tries++) {
    await typed(window, field(), "a short meadow walk");
    field().dispatchEvent(new window.KeyboardEvent("keydown", { key: "Enter", bubbles: true }));   // Enter in the field
    await flush(window, 4);
    assert.equal(asked(fake, "/api/account/confirm"), tries);
    assert.equal(box().length, 1, "the box stays open");
    assert.equal(box()[0].querySelector(".confirm-box-said").textContent, NOT_YOUR_PASSWORD);
    assert.equal(field().value, "", "emptied for the next try");
  }
  assert.equal(asked(fake, "/api/account/phone-link"), 1, "nothing sent again while unconfirmed");
});

test("the wrong password that ends the session sends the page to sign in, and nothing is sent again", async () => {
  const fake = account(inTurn(confirmFirst(), LINK), answer(401, { success: false, error: "Sign in first." }));
  const { window, $, box, choice, errors } = await open(ACCOUNT, fake, "/account");
  click(window, $("account-phone-make"));
  await flush(window, 4);
  await typed(window, box()[0].querySelector(".confirm-box-password"), "a short meadow walk");
  click(window, choice("password"));
  await flush(window, 6);
  assert.ok(errors.some((e) => /navigation/i.test(e.message)), "the page went to sign in (api.js, location.assign)");
  assert.equal(asked(fake, "/api/account/phone-link"), 1, "the action is not sent again");
  assert.equal(box()[0].querySelector(".confirm-box-said").textContent, "", "no failure painted on a page that goes");
});

test("a person who signs in by Google alone has nothing to type: the box says so and offers Sign out", async () => {
  const fake = account(confirmFirst([])).on(/\/api\/signout$/, { success: true });
  const { window, $, box, choice } = await open(ACCOUNT, fake, "/account");
  click(window, $("account-phone-make"));
  await flush(window, 4);
  assert.equal(box().length, 1);
  assert.match(box()[0].textContent, /no password or passkey to confirm it's you with/);
  assert.equal(box()[0].querySelector(".confirm-box-password"), null);
  click(window, choice("out"));
  await flush(window, 4);
  assert.equal(asked(fake, "/api/signout"), 1, "signed out, to sign in again");
});

test("Cancel does nothing more, and the server's sentence is said under the button", async () => {
  const fake = account(confirmFirst());
  const { window, $, box, choice } = await open(ACCOUNT, fake, "/account");
  click(window, $("account-phone-make"));
  await flush(window, 4);
  click(window, choice("cancel"));
  await flush(window, 4);
  assert.equal(box().length, 0);
  assert.equal(asked(fake, "/api/account/confirm"), 0);
  assert.equal(asked(fake, "/api/account/phone-link"), 1);
  assert.equal($("account-phone-said").textContent, SIGN_IN_AGAIN);
});

test("a capped session's plain refusal is said as it is, and no box opens", async () => {
  const fake = account(answer(400, { success: false, error: CAPPED }));
  const { window, $, box } = await open(ACCOUNT, fake, "/account");
  click(window, $("account-phone-make"));
  await flush(window, 4);
  assert.equal(box().length, 0);
  assert.equal($("account-phone-said").textContent, CAPPED);
});

test("confirmed, then refused for another reason: that sentence, and no second box", async () => {
  const fake = account(inTurn(confirmFirst(), answer(400, { success: false, error: ADMINS_ONLY })));
  const { window, $, box, choice } = await open(ACCOUNT, fake, "/account");
  click(window, $("account-phone-make"));
  await flush(window, 4);
  await typed(window, box()[0].querySelector(".confirm-box-password"), PASSWORD);
  click(window, choice("password"));
  await flush(window, 6);
  assert.equal(box().length, 0, "no second box");
  assert.equal(asked(fake, "/api/account/phone-link"), 2);
  assert.equal($("account-phone-said").textContent, ADMINS_ONLY);
});

test("two actions refused at once, and a rapid second press, give one box; one confirm sends each once more", async () => {
  const fake = account(inTurn(confirmFirst(), LINK));
  const { window, $, box, choice } = await open(ACCOUNT, fake, "/account");
  click(window, $("account-phone-make"));
  click(window, $("account-phone-make"));
  const { confirmedIfAsked } = pageExports(window, "web/common/confirm.js");
  let sent = 0;
  const other = confirmedIfAsked(() => {
    sent += 1;
    if (sent === 1) {
      const refusal = new Error(SIGN_IN_AGAIN);
      refusal.extra = { success: false, error: SIGN_IN_AGAIN, confirm: true, ways: ["password"] };
      return Promise.reject(refusal);
    }
    return Promise.resolve("done");
  });
  await flush(window, 4);
  assert.equal(box().length, 1, "one box");
  assert.equal(asked(fake, "/api/account/phone-link"), 1, "the second press sent nothing");
  await typed(window, box()[0].querySelector(".confirm-box-password"), PASSWORD);
  click(window, choice("password"));
  await flush(window, 6);
  assert.equal(asked(fake, "/api/account/confirm"), 1, "one confirm");
  assert.equal(await other, "done");
  assert.equal(sent, 2);
  assert.equal(asked(fake, "/api/account/phone-link"), 2);
  assert.equal($("account-phone-link").value, LINK.link);
});

// ---- Your passkeys: Add a passkey, the owner's own scenario ----

const bytes = (...values) => new Uint8Array(values).buffer;
const OPTIONS = { success: true, ceremony: "c-1", options: { challenge: "AQID", rp: { id: "photos.example.org", name: "TagPup" },
  user: { id: "AQ", name: "warden", displayName: "Ada Warden" }, pubKeyCredParams: [], excludeCredentials: [] } };
const SIGN_IN_OPTIONS = { success: true, ceremony: "k-1", options: { challenge: "BAUG", allowCredentials: [{ id: "Bw", type: "public-key" }] } };
const LAPTOP = { id: 1, name: "Windows PC", door: null, created: "2026-12-20T20:00:00Z", last_used: null };

/** A browser that can use a passkey: `create` and `get` answer as the authenticator would, or throw as told. */
function withPasskeys(prompts) {
  return (window) => {
    window.PublicKeyCredential = function PublicKeyCredential() {};
    const credential = (response) => ({ id: "Bw", rawId: bytes(7), type: "public-key", response, getClientExtensionResults: () => ({}) });
    Object.defineProperty(window.navigator, "credentials", { configurable: true, value: {
      create: async () => {
        prompts.push("create");
        if (prompts.refuseCreate) throw new window.DOMException("The gesture expired.", "NotAllowedError");
        return credential({ clientDataJSON: bytes(1), attestationObject: bytes(2), getTransports: () => ["internal"] });
      },
      get: async () => {
        prompts.push("get");
        return credential({ clientDataJSON: bytes(3), authenticatorData: bytes(4), signature: bytes(5) });
      },
    } });
  };
}

function passkeysServer(listed) {
  return new FakeServer().on(/\/api\/passkeys$/, () => ({ success: true, passkeys: listed }))
    .on(/\/api\/passkeys\/add$/, () => { listed.push(LAPTOP); return { success: true, changed: 1, passkey_id: 1 }; })
    .on(/\/api\/account\/confirm$/, { success: true, changed: 1 })
    .on(/\/api\/account\/confirm\/passkey\/options$/, SIGN_IN_OPTIONS)
    .on(/\/api\/account\/confirm\/passkey$/, { success: true, changed: 1 });
}

test("the owner's scenario: Add a passkey an hour after signing in, the box, the password, the prompt follows, the passkey listed", async () => {
  const listed = [];
  const fake = passkeysServer(listed).on(/\/api\/passkeys\/options$/, inTurn(confirmFirst(["password"]), confirmFirst(["password"]), OPTIONS));
  const prompts = [];
  const { window, $, box, choice } = await open(PASSKEYS, fake, "/passkeys", withPasskeys(prompts));
  assert.equal(asked(fake, "/api/passkeys/options"), 1, "asked ahead as the page loads, the refusal held");
  click(window, $("signin-passkey"));
  await flush(window, 4);
  assert.equal(box().length, 1, "the box at the press, never at the load");
  await typed(window, box()[0].querySelector(".confirm-box-password"), PASSWORD);
  click(window, choice("password"));
  await flush(window, 8);
  assert.deepEqual(prompts, ["create"], "the passkey's prompt with no other step");
  assert.equal(fake.lastBody("/api/passkeys/add").ceremony, "c-1");
  assert.match($("passkeys-list").textContent, /Windows PC: added 2026-12-20/);
  assert.equal($("signin-said").textContent, "");
});

test("a prompt the browser refuses right after the box says to press again; the next press asks nothing", async () => {
  const listed = [];
  const fake = passkeysServer(listed).on(/\/api\/passkeys\/options$/, inTurn(confirmFirst(["password"]), confirmFirst(["password"]), OPTIONS));
  const prompts = [];
  prompts.refuseCreate = true;
  const { window, $, box, choice } = await open(PASSKEYS, fake, "/passkeys", withPasskeys(prompts));
  click(window, $("signin-passkey"));
  await flush(window, 4);
  await typed(window, box()[0].querySelector(".confirm-box-password"), PASSWORD);
  click(window, choice("password"));
  await flush(window, 8);
  assert.equal($("signin-said").textContent, "Confirmed. Press Add a passkey again.");
  prompts.refuseCreate = false;
  click(window, $("signin-passkey"));
  await flush(window, 8);
  assert.equal(box().length, 0, "no box within the server's window");
  assert.equal(asked(fake, "/api/account/confirm"), 1);
  assert.match($("passkeys-list").textContent, /Windows PC/);
});

test("a passkey of theirs confirms in the box, then the new one is made", async () => {
  const listed = [];
  const fake = passkeysServer(listed).on(/\/api\/passkeys\/options$/, inTurn(confirmFirst(), confirmFirst(), OPTIONS));
  const prompts = [];
  const { window, $, box, choice } = await open(PASSKEYS, fake, "/passkeys", withPasskeys(prompts));
  click(window, $("signin-passkey"));
  await flush(window, 4);
  assert.equal(box().length, 1);
  assert.equal(asked(fake, "/api/account/confirm/passkey/options"), 1, "its options in hand before the tap");
  click(window, choice("passkey"));
  await flush(window, 8);
  assert.equal(fake.lastBody("/api/account/confirm/passkey").ceremony, "k-1");
  assert.equal(asked(fake, "/api/account/confirm"), 0, "no password sent");
  assert.deepEqual(prompts, ["get", "create"]);
  assert.match($("passkeys-list").textContent, /Windows PC/);
});

// ---- Escape while the password is being checked; a refusal held from before another tab confirmed ----

test("Escape while the password is being checked leaves the box open until the server answers, then the action goes through", async () => {
  let release;
  const slow = new Promise((resolve) => { release = resolve; });
  const fake = account(inTurn(confirmFirst(["password"]), LINK), () => slow);
  const { window, $, box, choice } = await open(ACCOUNT, fake, "/account");
  click(window, $("account-phone-make"));
  await flush(window, 4);
  await typed(window, box()[0].querySelector(".confirm-box-password"), PASSWORD);
  click(window, choice("password"));
  await flush(window, 4);
  box()[0].dispatchEvent(new window.KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
  window.document.dispatchEvent(new window.KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
  await flush(window, 4);
  assert.equal(box().length, 1, "Escape is held while the check runs, as the buttons are");
  release({ success: true, changed: 1 });
  await flush(window, 8);
  assert.equal(box().length, 0);
  assert.equal($("account-phone-link").value, LINK.link, "the action done, not a sentence saying to confirm");
  assert.equal($("account-phone-said").textContent, "");
});

test("a refusal held from before another tab confirmed is asked again at the press: no box", async () => {
  const listed = [];
  const fake = passkeysServer(listed).on(/\/api\/passkeys\/options$/, inTurn(confirmFirst(["password"]), OPTIONS));
  const prompts = [];
  const { window, $, box } = await open(PASSKEYS, fake, "/passkeys", withPasskeys(prompts));
  assert.equal(asked(fake, "/api/passkeys/options"), 1, "the refusal held from the load");
  click(window, $("signin-passkey"));
  await flush(window, 8);
  assert.ok(asked(fake, "/api/passkeys/options") >= 2, "asked again at the press, the session confirmed meanwhile");
  assert.equal(box().length, 0, "no box for a session the server no longer refuses");
  assert.deepEqual(prompts, ["create"]);
});
