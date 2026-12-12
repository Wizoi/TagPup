/**
 * What family look at, counted by the page (Integration, I27; web/common/usage.js): a card half on screen for a second
 * is seen once a page load, a card scrolled past is not; a photo opened counts its time, not while the tab is hidden;
 * one batch goes as the page goes; nothing leaves the page at this PC's own door. A fake observer and clock: no wait.
 */
import { test, describe } from "node:test";
import assert from "node:assert/strict";
import { makeUsage, SEEN_AFTER_MS } from "../../web/common/usage.js";

function scene({ signedIn = true } = {}) {
  const sent = [];
  const listeners = {};
  let clock = 0;
  let timers = [];
  const target = (name) => ({ addEventListener: (kind, fn) => { listeners[`${name}:${kind}`] = fn; } });
  const doc = { ...target("doc"), hidden: false };
  let observer = null;
  class Observer {
    constructor(fn) { this.fn = fn; this.watched = new Set(); observer = this; }
    observe(card) { this.watched.add(card); }
    unobserve(card) { this.watched.delete(card); }
  }
  const usage = makeUsage({
    win: target("win"), doc, Observer, send: (body) => { sent.push(body); }, signedIn: () => signedIn,
    now: () => clock,
    later: (fn, ms) => { const t = { at: clock + ms, fn }; timers.push(t); return t; },
    cancel: (t) => { timers = timers.filter((each) => each !== t); },
    every: () => {},
  });
  return {
    usage, sent, doc,
    get observer() { return observer; },
    pass(ms) {
      clock += ms;
      const due = timers.filter((t) => t.at <= clock);
      timers = timers.filter((t) => t.at > clock);
      due.forEach((t) => t.fn());
    },
    show(card, on) { observer.fn([{ target: card, isIntersecting: on, intersectionRatio: on ? 0.6 : 0 }]); },
    fire(name) { listeners[name](); },
    timersOut: () => timers.length,
  };
}

const card = () => ({ isConnected: true });

describe("a card is seen after a second in view", () => {
  test("a card in view a second is seen once a page load; one scrolled past is not", () => {
    const s = scene();
    const [stays, flies, back] = [card(), card(), card()];
    s.usage.watch(stays, 11);
    s.usage.watch(flies, 12);
    s.usage.watch(back, 11);
    s.show(stays, true);
    s.show(flies, true);
    s.pass(SEEN_AFTER_MS / 2);
    s.show(flies, false);                       // a fly-by: its timer cleared, nothing counted
    assert.equal(s.timersOut(), 1);
    s.pass(SEEN_AFTER_MS);
    s.show(back, true);                         // the same photo again, scrolled back to: already seen
    s.pass(SEEN_AFTER_MS * 2);
    s.fire("win:pagehide");
    assert.deepEqual(s.sent, [{ seen: [11], opened: [], visits: [] }]);
  });

  test("a photo opened counts its time, paused while the tab is hidden, in one batch as the page goes", () => {
    const s = scene();
    s.usage.visit("today", "phone");
    s.usage.opened(21);
    s.pass(4000);
    s.doc.hidden = true;
    s.fire("doc:visibilitychange");             // hidden: what was counted already is sent, the open view is paused
    s.pass(60000);
    s.doc.hidden = false;
    s.fire("doc:visibilitychange");
    s.pass(1000);
    s.fire("win:pagehide");
    assert.equal(s.sent.length, 1, "one batch");
    assert.deepEqual(s.sent[0].opened, [[21, 5000]]);
    assert.deepEqual(s.sent[0].visits, [["today", "phone", 0, 65000, 0, 1, 5000]]);
  });

  test("a card removed from the page is let go at the next send", () => {
    const s = scene();
    const gone = card();
    s.usage.watch(gone, 31);
    gone.isConnected = false;
    s.fire("win:pagehide");
    assert.equal(s.observer.watched.size, 0);
  });
});

describe("this PC is not counted", () => {
  test("at this PC's own door nothing is sent", () => {
    const s = scene({ signedIn: false });
    const one = card();
    s.usage.watch(one, 41);
    s.show(one, true);
    s.pass(SEEN_AFTER_MS);
    s.usage.opened(41);
    s.fire("win:pagehide");
    assert.deepEqual(s.sent, []);
  });
});
