/**
 * Status's Updates, on Now (web/activity/updates.js; Integration, I79; docs/plans/server-install-and-updates.md, U5c):
 * what the server's update check last found, with Check now and Hold updates, drawn from the replies the real routes make
 * (fixtures/update_replies.json, tests/test_the_admin_holds_or_checks_for_updates.py). A server that does not check says
 * its updates are installed by hand and offers no button; no check yet says so; a staged release and what it waits for,
 * and a failure said after three, are shown as the server words them, as text; rapid clicks on Check now send one
 * request; Hold updates turns into Resume updates and Check now waits until updates go on.
 */
import { test, afterEach } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { loadApp, FakeServer, flush, closeAllApps, click } from "./harness.mjs";

afterEach(() => closeAllApps());

const REPLIES = JSON.parse(fs.readFileSync(new URL("./fixtures/update_replies.json", import.meta.url), "utf8"));
const SERVED = JSON.parse(fs.readFileSync(new URL("./fixtures/activity.json", import.meta.url), "utf8")).quiet;

/** A server answering Now's other sections, and Updates with `updates` (a reply, or a function of the request). */
function server(updates, writes = {}) {
  return new FakeServer()
    .on("/api/activity/updates/check", writes.check || REPLIES.check_started)
    .on("/api/activity/updates/hold", writes.hold || ((url, body) => (body.held ? REPLIES.held : REPLIES.resumed)))
    .on("/api/activity/updates", updates)
    .on("/api/activity/now", SERVED.now)
    .on("/api/activity/jobs", SERVED.jobs)
    .on("/api/activity/server", { version: null, taking_work: true, busy: [], running_since: "2026-12-27 09:00:00",
                                  pid: 4242, background: [] })
    .on("/api/activity/home", { success: true, doors: [], version: { error: "not asked here" } });
}

async function open(t, fake) {
  const opened = await loadApp("activity", { t, server: fake, url: "http://localhost:8090/activity/?every=60000" });
  await flush(opened.window, 6);
  return opened;
}

const body = (document) => document.getElementById("updates-body");
const posts = (fake, route) => fake.calls.filter((call) => call.method === "POST" && call.url.endsWith(route));

test("a server that does not check says its updates are installed by hand, with no button", async (t) => {
  const { document } = await open(t, server(REPLIES.by_hand));
  assert.equal(body(document).textContent, "Updates are installed by hand on this machine.");
  assert.equal(body(document).querySelectorAll("button").length, 0);
});

test("before its first check, or with its state not whole, it says no check yet and offers both buttons", async (t) => {
  const { document } = await open(t, server(REPLIES.no_check_yet));
  assert.match(body(document).textContent, /Last checkNo check yet/);
  assert.match(body(document).textContent, /UpdatesOn: the server checks by itself/);
  assert.deepEqual([...body(document).querySelectorAll("button")].map((b) => [b.textContent, b.disabled]),
                   [["Check now", false], ["Hold updates", false]]);
});

test("a staged release, what it waits for and a failure are the server's words, as text", async (t) => {
  let reply = REPLIES.staged;
  const fake = server(() => reply);
  const { document, window } = await open(t, fake);
  const text = () => body(document).textContent;
  assert.match(text(), /Newest release20261224-090000-bbbbbbbb/);
  assert.match(text(), /Staged20261224-090000-bbbbbbbbWaits forthe switch to it/);
  assert.doesNotMatch(text(), /Last failure|Taken first/);

  reply = { ...REPLIES.failing, failure: "<img src=x onerror=alert(1)> did not answer" };
  click(window, document.getElementById("tab-jobs"));
  await flush(window, 4);
  click(window, document.getElementById("tab-now"));
  await flush(window, 6);
  assert.match(text(), /Last failure<img src=x onerror=alert\(1\)> did not answer \(3 checks in a row failed\)/);
  assert.equal(body(document).querySelector("img"), null, "a failure's words were put in as HTML");
  assert.equal(body(document).querySelector("dd .error").textContent.includes("3 checks in a row"), true, "said after three");
});

test("the newest passed over for an older release says why, and the fix, in the server's words", async (t) => {
  const { document } = await open(t, server(REPLIES.taken_first));
  const text = body(document).textContent;
  assert.match(text, /Taken first20261224-090000-bbbbbbbb, before 20261228-090000-cccccccc: it needs a newer image: .*\(pull the new image\)/);
  assert.doesNotMatch(text, /which every library opens/, "the libraries' reason given for the image's");
});

test("a state written before the reason was kept says no Taken first rather than null", async (t) => {
  const { document } = await open(t, server({ ...REPLIES.taken_first, passed_over: null }));
  const text = body(document).textContent;
  assert.match(text, /Newest release20261228-090000-cccccccc/);
  assert.doesNotMatch(text, /Taken first|null/);
});

test("a first check that failed does not say no release is published, and held no next check is promised", async (t) => {
  const failed = { ...REPLIES.failing, found: null, taking: null, failures: 1, said: false };
  let reply = failed;
  const { document, window } = await open(t, server(() => reply));
  const text = () => body(document).textContent;
  assert.match(text(), /Newest releaseNot known: the last check failed/);
  assert.match(text(), /\(tried again at the next check\)/);
  reply = { ...failed, held: true };
  click(window, document.getElementById("tab-jobs"));
  await flush(window, 4);
  click(window, document.getElementById("tab-now"));
  await flush(window, 6);
  assert.match(text(), /\(tried again once updates go on\)/);
  assert.doesNotMatch(text(), /next check/);
});

test("rapid clicks on Check now send one request, and a check under way already is said", async (t) => {
  let answer = REPLIES.check_started;
  const fake = server(REPLIES.staged, { check: () => answer });
  const { document, window } = await open(t, fake);
  const check = () => document.getElementById("updates-check");
  click(window, check());
  click(window, check());
  click(window, check());
  await flush(window, 8);
  assert.equal(posts(fake, "/api/activity/updates/check").length, 1);
  assert.equal(document.getElementById("updates-said").textContent, "A check has started: what it finds shows here when it ends.");
  answer = REPLIES.check_running;
  click(window, check());
  await flush(window, 8);
  assert.equal(document.getElementById("updates-said").textContent, "Not started: a run of it is under way already.");
  assert.equal(check().disabled, false);
});

test("Hold updates holds them: Resume updates offered, Check now waits until they go on", async (t) => {
  let reply = REPLIES.staged;
  const fake = server(() => reply, { hold: (url, sent) => { reply = sent.held ? REPLIES.held : REPLIES.resumed; return reply; } });
  const { document, window } = await open(t, fake);
  const hold = () => document.getElementById("updates-hold");
  click(window, hold());
  click(window, hold());
  await flush(window, 8);
  assert.deepEqual(posts(fake, "/api/activity/updates/hold").map((call) => call.body), [{ held: true }]);
  assert.equal(hold().textContent, "Resume updates");
  assert.equal(document.getElementById("updates-check").disabled, true);
  assert.match(body(document).textContent, /UpdatesHeld: no check looks for a release until they go on/);
  assert.match(body(document).textContent, /Staged20261224-090000-bbbbbbbb/, "held, the staged release stays");
  assert.equal(document.getElementById("updates-said").textContent, "Updates are held.");
  click(window, hold());
  await flush(window, 8);
  assert.deepEqual(posts(fake, "/api/activity/updates/hold").map((call) => call.body), [{ held: true }, { held: false }]);
  assert.equal(hold().textContent, "Hold updates");
  assert.equal(document.getElementById("updates-check").disabled, false);
});
