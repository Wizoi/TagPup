/**
 * Owner scenario (I136): the admin tightens a security value on Admin > Security (`#admin/security`;
 * web/workbench/admin-security.js; docs/plans/security-page.md, SP4c). Each value the reply marks `editable` is a field
 * in the unit of its step, its default and bounds said beside it, where the reply says `may_edit`; elsewhere the same row
 * is Locked. Save sends the one value; two presses send one; while it is out every Save waits; the row then says what
 * the server wrote and whether the phone was told, from the reply, and the page is drawn from that reply. A refusal is
 * said in the server's words with the value typed kept; a value that is no whole number is said so and nothing is sent.
 * Back to default is offered only off the default. What the security file holds but does not set, and why it cannot be
 * read, are said at the top. The whole of it in a real browser against the real server:
 * tests/test_the_admin_reads_the_security_page_in_a_browser.py. Fictional names only.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, flush, click, closeAllApps, answer } from "./harness.mjs";

afterEach(() => closeAllApps());

const AT = "http://localhost:8090/hollow-farm/workbench/#admin/security";
const SET = "/api/activity/security/set";
const HOUR = 3600;

/** GET /api/activity/security's shape (security_values.answer) for a home whose file sets `set` ({key: number}). */
function reply(set = {}, { mayEdit = true, ignored = [], unreadable = null, more = {} } = {}) {
  const value = (key, label, unit, byDefault, editable, said = () => null) => {
    const now = key in set ? set[key] : byDefault;
    return { key, label, unit, value: now, default: byDefault, said: said(now), set_in: key in set ? "security file" : "code", editable };
  };
  const hours = (n) => `${n / HOUR} hour${n === HOUR ? "" : "s"}`;
  const days = (n) => `${n} day${n === 1 ? "" : "s"}`;
  return {
    groups: [
      { id: "sign_in", title: "Sign-in protection", values: [
        { key: "account_limit", label: "Wrong passwords for one login", unit: "limit", value: { failures: 5, window: 900, lock: 900 },
          default: { failures: 5, window: 900, lock: 900 }, said: "5 in 15 minutes, then refused for 15 minutes", set_in: "code", editable: null }] },
      { id: "sessions", title: "Sessions and confirming it's you", values: [
        value("short_session", "A session of an admin or contributor", "seconds", 12 * HOUR, { min: HOUR, max: 12 * HOUR, step: HOUR, among: null }, hours),
        value("long_session", "A session that stays signed in", "days", 30, { min: 1, max: 30, step: 1, among: null }, days)] },
      { id: "public_links", title: "Public links", values: [
        value("link_default_days", "A public link's lifetime unless another is chosen", "days", 30, { min: 1, max: 30, step: 1, among: [1, 7, 30] }, days)] },
      { id: "alerts", title: "Alerts", values: [
        value("per_hour", "Alerts of one kind the phone is sent in an hour", "count", 5, { min: 3, max: 10, step: 1, among: null })] },
    ],
    file: "C:\\TagPup\\data\\accounts\\security-settings.json", ignored, unreadable, may_edit: mayEdit, ...more,
  };
}

/** The page, its GET answered by `read()` and its POST by `change(body)` (a reply, or `answer(status, body)`). */
async function securityPage(t, { read = () => reply(), change = () => reply() } = {}) {
  const server = new FakeServer()
    .on("/api/databases", { databases: ["hollow-farm"] })
    .on("/api/server", { version: "20270101-101500-abc1234" })
    .on((url, body) => url.endsWith(SET) && Boolean(body), (_url, body) => change(body))
    .on("/api/activity/security", () => read());
  const ctx = await loadApp("workbench", { t, url: AT, server });
  await flush(ctx.window, 10);
  const { document, window } = ctx;
  ctx.row = (key) => document.querySelector(`.security-page .settings-row[data-key="${key}"]`);
  ctx.field = (key) => document.getElementById(`security-${key}`);
  ctx.said = (key) => ctx.row(key).querySelector(".security-said").textContent;
  ctx.press = (key, text) => [...ctx.row(key).querySelectorAll(".security-field button")].find((b) => b.textContent === text);
  ctx.type = (key, value) => { ctx.field(key).value = value; };
  ctx.sent = () => server.calls.filter((c) => c.url.endsWith(SET) && c.method === "POST").map((c) => c.body);
  ctx.settle = () => flush(window, 10);
  return ctx;
}

describe("the admin tightens a security value (I136)", () => {
  test("each editable value is a field in its step's unit, its default and bounds said, the rest locked", async (t) => {
    const ctx = await securityPage(t);
    assert.equal(ctx.field("short_session").value, "12", "a length kept in seconds is typed in hours");
    assert.equal(ctx.row("short_session").querySelector(".security-field span").textContent, "hours");
    assert.match(ctx.row("short_session").textContent, /Default: 12 hours\. From 1 hour to 12 hours\. Not set in the security file/);
    assert.equal(ctx.field("long_session").value, "30");
    assert.equal(ctx.field("link_default_days").tagName, "SELECT", "one of a few is chosen, never typed");
    assert.deepEqual([...ctx.field("link_default_days").options].map((o) => o.text), ["1 day", "7 days", "30 days"]);
    assert.equal(ctx.field("link_default_days").value, "30");
    assert.equal(ctx.field("per_hour").value, "5");
    assert.equal(ctx.row("per_hour").querySelector(".security-field span"), null, "a count has no unit");
    assert.ok(ctx.press("short_session", "Back to default").hidden, "at its default: nothing to go back to");
    assert.equal(ctx.row("account_limit").querySelector(".settings-lock").textContent, "Locked");
    assert.equal(ctx.row("short_session").querySelector(".settings-lock"), null);
    assert.match(ctx.document.querySelector(".security-notes").textContent, /kept in C:\\TagPup\\data\\accounts\\security-settings\.json/);
  });

  test("Save sends the value once, every Save waits while it is out, and the row says what was written and that the phone was not told", async (t) => {
    let letGo;
    const out = new Promise((done) => { letGo = done; });
    const ctx = await securityPage(t, { change: () => out.then(() => ({ ...reply({ short_session: 2 * HOUR }), changed: 1, told: false })) });
    ctx.type("short_session", "2");
    click(ctx.window, ctx.press("short_session", "Save"));
    click(ctx.window, ctx.press("short_session", "Save"));
    await ctx.settle();
    assert.equal(ctx.said("short_session"), "Saving...");
    assert.ok([...ctx.document.querySelectorAll(".security-field button")].every((b) => b.disabled), "one change at a time");
    click(ctx.window, ctx.press("long_session", "Save"));
    letGo();
    await ctx.settle();
    assert.deepEqual(ctx.sent(), [{ key: "short_session", value: 2 * HOUR }], "two presses, and another row's, send one");
    assert.equal(ctx.said("short_session"), "Changed to 2 hours. The phone was not told.");
    assert.equal(ctx.field("short_session").value, "2", "drawn from the reply");
    assert.match(ctx.row("short_session").textContent, /Now: 2 hours\..*/);
    assert.match(ctx.row("short_session").textContent, /Set in the security file\./);
    assert.ok(!ctx.press("short_session", "Back to default").hidden);
    assert.ok(!ctx.press("long_session", "Save").disabled, "the next change may be made");
  });

  test("the phone told, the same value again, and Back to default each say the reply's words", async (t) => {
    let answers = [];
    const ctx = await securityPage(t, { read: () => reply({ per_hour: 4 }), change: () => answers.shift() });
    answers = [{ ...reply({ per_hour: 3 }), changed: 1, told: true }];
    ctx.type("per_hour", "3");
    click(ctx.window, ctx.press("per_hour", "Save"));
    await ctx.settle();
    assert.equal(ctx.said("per_hour"), "Changed to 3. The phone was told.");
    answers = [{ ...reply({ per_hour: 3 }), changed: 0, told: false }];
    click(ctx.window, ctx.press("per_hour", "Save"));
    await ctx.settle();
    assert.equal(ctx.said("per_hour"), "It was 3 already: nothing changed.");
    answers = [{ ...reply(), changed: 1, told: false }];
    click(ctx.window, ctx.press("per_hour", "Back to default"));
    await ctx.settle();
    assert.deepEqual(ctx.sent().at(-1), { key: "per_hour", value: 5 }, "the reply's default, sent as any value");
    assert.equal(ctx.said("per_hour"), "Back to its default, 5. The phone was not told.");
    assert.ok(ctx.press("per_hour", "Back to default").hidden);
  });

  test("a refusal is said in the server's words, the value typed kept; no whole number sends nothing", async (t) => {
    const refused = "An admin's or a contributor's session is 1 hour to 12 hours, in whole hours.";
    const ctx = await securityPage(t, { change: () => answer(400, { success: false, error: refused }) });
    ctx.type("short_session", "13");
    click(ctx.window, ctx.press("short_session", "Save"));
    await ctx.settle();
    assert.equal(ctx.said("short_session"), refused);
    assert.ok(ctx.row("short_session").querySelector(".security-said").classList.contains("validation-error"));
    assert.equal(ctx.field("short_session").value, "13", "kept, to be put right");
    assert.ok(!ctx.press("short_session", "Save").disabled);
    ctx.type("short_session", "1.5");
    click(ctx.window, ctx.press("short_session", "Save"));
    ctx.type("long_session", "");
    click(ctx.window, ctx.press("long_session", "Save"));
    await ctx.settle();
    assert.equal(ctx.said("short_session"), "Type a whole number of hours.");
    assert.equal(ctx.said("long_session"), "Type a whole number of days.");
    assert.equal(ctx.sent().length, 1, "only the first reached the server");
  });

  test("one change saved leaves another row's typed value and refusal as they were", async (t) => {
    const refused = "That is shorter than a session that stays signed in: change that first.";
    const answers = [answer(400, { success: false, error: refused }),
      { ...reply({ long_session: 20 }), changed: 1, told: false }];
    const ctx = await securityPage(t, { change: () => answers.shift() });
    ctx.type("short_session", "2");
    click(ctx.window, ctx.press("short_session", "Save"));
    await ctx.settle();
    ctx.type("per_hour", "7");
    ctx.type("link_default_days", "7");
    ctx.type("long_session", "20");
    click(ctx.window, ctx.press("long_session", "Save"));
    await ctx.settle();
    assert.equal(ctx.field("long_session").value, "20");
    assert.equal(ctx.field("short_session").value, "2", "typed and refused: still there to save");
    assert.equal(ctx.said("short_session"), refused);
    assert.ok(ctx.row("short_session").querySelector(".security-said").classList.contains("validation-error"));
    assert.equal(ctx.field("per_hour").value, "7", "typed, not saved yet");
    assert.equal(ctx.field("link_default_days").value, "7", "chosen, not saved yet");
  });

  test("the keyboard stays where it was when the reply draws the page", async (t) => {
    let letGo;
    let out = new Promise((done) => { letGo = done; });
    const ctx = await securityPage(t, { change: () => out.then(() => ({ ...reply({ short_session: 2 * HOUR }), changed: 1, told: false })) });
    const enter = () => ctx.field("short_session").dispatchEvent(new ctx.window.KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
    ctx.field("short_session").focus();
    ctx.type("short_session", "2");
    enter();
    letGo();
    await ctx.settle();
    assert.equal(ctx.document.activeElement, ctx.field("short_session"), "the field drawn in its place");

    out = new Promise((done) => { letGo = done; });
    ctx.press("short_session", "Save").focus();
    click(ctx.window, ctx.press("short_session", "Save"));
    ctx.document.activeElement.blur();   // as a browser drops the focus of a button that is disabled
    letGo();
    await ctx.settle();
    assert.equal(ctx.document.activeElement, ctx.press("short_session", "Save"));

    out = new Promise((done) => { letGo = done; });
    enter();
    ctx.field("per_hour").focus();   // on to the next row while the change is out
    letGo();
    await ctx.settle();
    assert.equal(ctx.document.activeElement, ctx.field("per_hour"));
  });

  test("where the reply says it may not be changed, every row is Locked and no field is drawn", async (t) => {
    const ctx = await securityPage(t, { read: () => reply({ long_session: 10 }, { mayEdit: false }) });
    assert.equal(ctx.document.querySelectorAll(".security-field").length, 0);
    assert.equal(ctx.row("long_session").querySelector(".settings-lock").textContent, "Locked");
    assert.match(ctx.row("long_session").textContent, /10 days/);
    assert.match(ctx.row("long_session").textContent, /Default: 30 days\..*Set in the security file\..*this PC's own browser or at the private address/);
    assert.doesNotMatch(ctx.document.querySelector(".security-notes").textContent, /kept in/, "no file named where nothing is changed");
  });

  test("what a hand-edited file holds but does not set, and a file that cannot be read, are said at the top", async (t) => {
    const unreadable = "The security settings file cannot be read (JSONDecodeError): the values read before it hold, or the defaults.";
    const ctx = await securityPage(t, { read: () => reply({}, { unreadable, ignored: [
      { key: "short_session", why: "An admin's or a contributor's session is 1 hour to 12 hours, in whole hours" },
      { key: "shortest_walk", why: "not a value changed here" }] }) });
    const notes = ctx.document.querySelector(".security-notes").textContent;
    assert.match(notes, new RegExp(unreadable.replace(/[().]/g, "\\$&")));
    assert.match(notes, /holds 2 entries that set nothing; each one's default holds:/);
    assert.match(notes, /shortest_walk: not a value changed here/);
    assert.equal(ctx.field("short_session").value, "12", "its default holds");
  });
});
