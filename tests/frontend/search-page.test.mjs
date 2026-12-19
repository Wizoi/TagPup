/**
 * Phase 9e-2: the search box of the Library pane (web/tagpup/search.js, search-model.js; a search is a view of kind `search`,
 * library-source.js). Words in one box and Enter; All of / Any of / None of, each a list of the library's tags and people picked
 * by a combobox; Within the sidebar's selection. The address holds the search, so Back, Forward and a bookmark restore it, the
 * box and the chips with it. How it fails: the vocabulary changing while the picker is open, a person named like a branch, a
 * bookmark's tag that is gone, an address too long, a list of 1,000, words of punctuation only, the server's 400, a
 * later search overtaking an earlier one. Every name is fictional; the real library is photographs of real people.
 */
import { test, describe, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { closeAllApps, click, flush, pageExports, testClock } from "./harness.mjs";
import { loadViewPage, pageErrors, personRow } from "./view-page.mjs";

beforeEach((t) => testClock(t));   // the page's timers run when a test advances them

afterEach(() => {
  closeAllApps();
  assert.deepEqual(pageErrors(), [], "the page raised an error");
});

const YEAR = new Date().getFullYear();

/** Pairs of sources and whether the page keeps one chip for them: tests/fixtures/chip_keys.json, which the server is held to as
 * well (tests/test_chip_keys_follow_the_server.py: what the page calls one chip the server reads as the same photos). */
const CHIP_KEYS = JSON.parse(readFileSync(new URL("../fixtures/chip_keys.json", import.meta.url), "utf-8"));
/** The server's caps, kinds, orders, a search's parts and which terms say something: tests/fixtures/view_rules.json, held to
 * the server by tests/test_view_rules_follow_the_server.py. */
const VIEW_RULES = JSON.parse(readFileSync(new URL("../fixtures/view_rules.json", import.meta.url), "utf-8"));

/** The navigator's keywords, as GET /api/library/navigator?section=keywords answers: a People branch with two people in it. */
const KEYWORDS = () => [
  { tag: "People", name: "People", parent: null, count: 30 },
  { tag: "People/Family", name: "Family", parent: "People", count: 20 },
  { tag: "People/Family/Rowan Thackeray", name: "Rowan Thackeray", parent: "People/Family", count: 12 },
  { tag: "People/Family/Hazel Brookmire", name: "Hazel Brookmire", parent: "People/Family", count: 9 },
  { tag: "Trips", name: "Trips", parent: null, count: 50 },
  { tag: "Trips/Coast", name: "Coast", parent: "Trips", count: 40 },
  { tag: "Trips/Lighthouse", name: "Lighthouse", parent: "Trips", count: 6 },
  { tag: "Places", name: "Places", parent: null, count: 8 },
  { tag: "Places/Home", name: "Home", parent: "Places", count: 8 },
];

/**
 * The navigator's people, as the route answers them (tagpup.services.library_view.navigator): the filed people under their
 * branch, and "Family" -- the leaf of a branch, listed because a photo is tagged People/Family -- not filed, as the route says.
 */
const PEOPLE = () => ({
  people: [
    personRow(1, "Rowan Thackeray", 12, "People/Family"),
    personRow(2, "Hazel Brookmire", 9, "People/Family"),
    personRow(3, "Wren Halloway", 4),
  ],
  groups: [{ tag: "People/Family", name: "Family", parent: null, count: 20 }],
  unfiled: 7,
});

const NAVIGATOR = () => ({ keywords: { keywords: KEYWORDS() }, people: PEOPLE() });

/** The ids requests the page sent, with their bodies. */
const idsCalls = (ctx) => ctx.server.calls.filter((call) => call.url.includes("/api/library/ids"));
/** The last search asked: its body (a search is always POSTed). */
function lastSearch(ctx) {
  const call = idsCalls(ctx).at(-1);
  assert.equal(call.method, "POST", "a search goes in a body");
  assert.equal(call.body.kind, "search");
  return call.body;
}

const words = (ctx) => ctx.document.getElementById("library-search-words");
const note = (ctx) => ctx.document.getElementById("library-search-note");
const pick = (ctx, list) => ctx.document.querySelector(`.library-search-list[data-list="${list}"] .library-search-pick`);
const options = (ctx, list) => [...ctx.document.querySelectorAll(`#library-search-options-${list} [role="option"]`)];
const optionLabels = (ctx, list) => options(ctx, list).map((o) => o.querySelector(".library-search-option-label").textContent);
const chips = (ctx, list) => [...ctx.document.querySelectorAll(`.library-search-list[data-list="${list}"] .library-search-chip`)];
const chipTexts = (ctx, list) => chips(ctx, list).map((c) => c.querySelector(".library-search-chip-text").textContent);
const valueInAddress = (ctx) => JSON.parse(new URLSearchParams(ctx.window.location.search).get("value"));

async function search(ctx, text) {
  words(ctx).value = text;
  words(ctx).dispatchEvent(new ctx.window.Event("input"));
  ctx.key(words(ctx), "Enter");
  await ctx.settle();
}

async function type(ctx, list, text) {
  const box = pick(ctx, list);
  box.focus();
  box.value = text;
  box.dispatchEvent(new ctx.window.Event("input"));
  await ctx.settle(40);
}

describe("one chip for one source (the page's key against the server's reading)", () => {
  test("memberKey calls a pair one chip exactly where tests/fixtures/chip_keys.json says", async (t) => {
    const ctx = await loadViewPage(t, { search: `?view=year&value=${YEAR - 1}` });
    const { memberKey } = pageExports(ctx.window, "web/tagpup/search-model.js");
    for (const each of CHIP_KEYS.pairs) {
      assert.equal(memberKey(each.a) === memberKey(each.b), each.same_chip, each.name);
    }
  });

  test("every kind a union may hold (view_rules.json member_kinds) has a section, a chip key and labels of its own", async (t) => {
    // A kind added to the server's KINDS and not to the pages fails here: navigator-model.js has no section for it,
    // tests/fixtures/chip_keys.json no pair the server is held to, and library-source.js labels it as it labels a kind it
    // does not know (charter of Views, contract 7: a view kind moves in every layer together).
    const ctx = await loadViewPage(t, { search: `?view=year&value=${YEAR - 1}` });
    const { sectionOf } = pageExports(ctx.window, "web/tagpup/navigator-model.js");
    const { memberKey, chipLabel } = pageExports(ctx.window, "web/tagpup/search-model.js");
    const { memberLabel, viewLabel } = pageExports(ctx.window, "web/tagpup/library-source.js");
    const paired = new Set(CHIP_KEYS.pairs.flatMap((each) => [each.a.kind, each.b.kind]));
    const labels = (member) => [memberLabel(member), viewLabel(member), chipLabel(member).title];
    const unknown = labels({ kind: "no_such_kind", value: "2024-01", recursive: false });
    for (const kind of VIEW_RULES.member_kinds) {
      const member = { kind, value: "2024-01", recursive: false };
      if (kind !== "all") assert.ok(sectionOf(member), `${kind} has no section of the navigator`);
      assert.ok(paired.has(kind), `${kind} has no pair in tests/fixtures/chip_keys.json`);
      assert.ok(memberKey(member).startsWith(`${kind}:`), `${kind}'s chip key`);
      assert.notDeepEqual(labels(member), unknown, `${kind} is labelled as a kind the page does not know`);
    }
    assert.equal(sectionOf({ kind: "no_such_kind", value: "2024-01" }), null);
  });

  test("On This Day's window is read from its address as the server spells it, and said in words", async (t) => {
    // The server's reply names a `day` source "MM-DD..MM-DD,YYYY..YYYY" (services.library_view.day_text); a click from Today
    // opens the Library grid on it, so the address round-trips and the header, a chip and an empty view say it.
    const ctx = await loadViewPage(t, { search: `?view=year&value=${YEAR - 1}` });
    const { viewSpecFromSearch, viewSearch, memberLabel, viewLabel, emptySentence } = pageExports(ctx.window, "web/tagpup/library-source.js");
    const week = viewSpecFromSearch("?view=day&value=12-27..01-02,1990..2025");
    assert.equal(week.kind, "day");
    assert.equal(week.value, "12-27..01-02,1990..2025");
    assert.equal(viewSpecFromSearch(viewSearch(week)).value, week.value, "the address round-trips");
    assert.equal(memberLabel(week), "December 27 to January 2, 1990 to 2025");
    const day = { kind: "day", value: "06-14..06-14,2024..2024", recursive: false };
    assert.equal(viewLabel(day), "Photos of June 14, 2024");
    assert.equal(emptySentence(day), "The library holds no photo of June 14, 2024.");
    assert.ok(viewSpecFromSearch("?view=day&value=06-14").error, "a window spelt otherwise is an error the page shows");
  });

  test("a gathering's view: its address round-trips with Show and Set aside, its ids ask them, and no union or row holds it", async (t) => {
    // The server narrows a gathering by `show` and `aside` (services.library_view.gathering_ids) and refuses one in a union
    // or a search: the page asks them of the ids request and never makes a gathering a member (docs/plans/gather-redesign.md, V1).
    const ctx = await loadViewPage(t, { search: `?view=year&value=${YEAR - 1}` });
    const { viewSpecFromSearch, viewSearch, idsRequest, sameView, MEMBER_KINDS } = pageExports(ctx.window, "web/tagpup/library-source.js");
    const { membersOf, sectionOf } = pageExports(ctx.window, "web/tagpup/navigator-model.js");
    const kept = viewSpecFromSearch("?view=gathering&value=3&order=taken&show=kept&aside=near");
    assert.deepEqual({ kind: kept.kind, value: kept.value, show: kept.show, aside: kept.aside }, { kind: "gathering", value: "3", show: "kept", aside: "near" });
    assert.ok(sameView(viewSpecFromSearch(viewSearch(kept)), kept), "the address round-trips");
    assert.ok(!sameView(kept, { ...kept, show: "all" }), "another Show is another view");
    assert.match(idsRequest(kept)[0], /kind=gathering&value=3&order=taken&show=kept&aside=near$/);
    assert.ok(viewSpecFromSearch("?view=gathering&value=3&order=name").error, "a gathering is shown by Date Taken alone");
    assert.ok(viewSpecFromSearch("?view=gathering&value=3&show=maybe").error);
    assert.ok(viewSpecFromSearch("?view=any_of&value=" + encodeURIComponent('[{"kind":"gathering","value":"3"}]')).error);
    assert.ok(!MEMBER_KINDS.includes("gathering"));
    assert.deepEqual([...membersOf(kept)], [], "a Ctrl-click from a gathering starts the selection again");
    assert.equal(sectionOf(kept), null);
  });

  test("a gathering's view filtered to Videos or sorted the other way keeps its Show and Set aside", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=gathering&value=3&order=taken&show=kept&aside=near" });
    const lastIds = () => new URL(idsCalls(ctx).at(-1).url, "http://localhost").searchParams;
    ctx.document.getElementById("btn-filter-media").click();
    [...ctx.document.querySelectorAll("#filter-menu [role='menuitemradio']")].find((each) => each.textContent === "Videos").click();
    await ctx.settle();
    assert.deepEqual([ctx.state.library.media, ctx.state.library.show, ctx.state.library.aside], ["video", "kept", "near"]);
    assert.deepEqual([lastIds().get("media"), lastIds().get("show"), lastIds().get("aside")], ["video", "kept", "near"]);
    ctx.document.getElementById("btn-sort-by").click();
    ctx.document.querySelector('#sort-menu [data-direction="desc"]').click();
    await ctx.settle();
    assert.deepEqual([ctx.state.library.order, ctx.state.library.show, ctx.state.library.aside], ["taken-desc", "kept", "near"]);
    assert.deepEqual([lastIds().get("show"), lastIds().get("aside")], ["kept", "near"]);
  });

  test("a union is headed by its members' leaves; viewLabel keeps the whole text", async (t) => {
    const ctx = await loadViewPage(t, { search: `?view=year&value=${YEAR - 1}` });
    const { memberLabel, viewLabel, viewHeading } = pageExports(ctx.window, "web/tagpup/library-source.js");
    const keyword = { kind: "keyword", value: "Family/Immediate/Rowan" };
    const only = { kind: "keyword_only", value: "Family/Immediate/Rowan" };
    const folder = { kind: "folder", value: "D:\\Library\\2003", recursive: true };
    const union = { kind: "any_of", value: [keyword, only, folder] };
    assert.equal(memberLabel(folder), "2003");
    assert.equal(memberLabel(keyword, true), "Rowan");
    assert.equal(memberLabel(only, true), "Rowan alone");
    assert.equal(viewHeading(union), "Rowan, Rowan alone and 2003");
    assert.equal(viewLabel(union), "Family/Immediate/Rowan, Family/Immediate/Rowan alone and 2003", "the strip has room");
    assert.equal(viewHeading({ kind: "year", value: "2003" }), viewLabel({ kind: "year", value: "2003" }));
  });

  test("what the page refuses before it asks is what the server refuses: tests/fixtures/view_rules.json", async (t) => {
    const ctx = await loadViewPage(t, { search: `?view=year&value=${YEAR - 1}` });
    const source = pageExports(ctx.window, "web/tagpup/library-source.js");
    assert.equal(source.BATCH, VIEW_RULES.max_cards);
    assert.equal(source.MAX_MEMBERS, VIEW_RULES.max_members);
    assert.equal(source.MAX_WORDS, VIEW_RULES.max_words);
    assert.deepEqual([...source.LIBRARY_KINDS], VIEW_RULES.kinds);
    assert.deepEqual([...source.MEMBER_KINDS], VIEW_RULES.member_kinds);
    assert.deepEqual([...source.LIBRARY_ORDERS], VIEW_RULES.orders);
    assert.equal(source.DEFAULT_ORDER, VIEW_RULES.default_order);
    assert.deepEqual([...source.SEARCH_LISTS, "words"], VIEW_RULES.search_parts);
    for (const each of VIEW_RULES.terms) {
      assert.equal(source.termSaysSomething(each.term), each.says_something, JSON.stringify(each.term));
    }
  });
});

describe("words, Enter, and the address", () => {
  test("Enter searches the words: one POST, the address holds it, the header names it; Back and Forward restore the box", async (t) => {
    const ctx = await loadViewPage(t, { search: `?view=year&value=${YEAR - 1}` });
    const before = idsCalls(ctx).length;
    words(ctx).value = "beach";
    words(ctx).dispatchEvent(new ctx.window.Event("input"));
    await ctx.settle();
    assert.equal(idsCalls(ctx).length, before, "typing searches nothing: Enter does");
    ctx.key(words(ctx), "Enter");
    await ctx.settle();
    assert.equal(idsCalls(ctx).length, before + 1);
    assert.deepEqual(lastSearch(ctx).value, { words: "beach" });
    assert.equal(new URLSearchParams(ctx.window.location.search).get("view"), "search");
    assert.deepEqual(valueInAddress(ctx), { words: "beach" });
    assert.match(ctx.stripText(), /Search: “beach”/);
    assert.equal(ctx.state.library.status, "ready");
    assert.equal(ctx.real().length > 0 || ctx.cards().length > 0, true, "the result is in the grid");
    // Back: the year, the box empty; Forward: the search, the words back in the box.
    const searched = ctx.window.location.search;
    await ctx.popTo(`?view=year&value=${YEAR - 1}`);
    assert.equal(ctx.state.library.kind, "year");
    assert.equal(words(ctx).value, "");
    await ctx.popTo(searched);
    assert.equal(ctx.state.library.kind, "search");
    assert.equal(words(ctx).value, "beach");
  });

  test("a bookmark of a search opens it, the box and the chips holding it; its parts are sent in their one order", async (t) => {
    const value = { words: "sand dunes", none_of: [{ kind: "person", value: "People/Wren Halloway" }], all_of: [{ kind: "keyword", value: "Trips/Coast" }] };
    const ctx = await loadViewPage(t, { search: `?view=search&value=${encodeURIComponent(JSON.stringify(value))}&order=name`, navigator: NAVIGATOR() });
    assert.equal(ctx.state.library.kind, "search");
    assert.equal(words(ctx).value, "sand dunes");
    assert.deepEqual(chipTexts(ctx, "all_of"), ["Trips/Coast"]);
    assert.deepEqual(chipTexts(ctx, "none_of"), ["Wren Halloway"]);
    assert.deepEqual(Object.keys(lastSearch(ctx).value), ["all_of", "none_of", "words"]);
    assert.equal(lastSearch(ctx).order, "name");
    assert.equal(ctx.document.getElementById("btn-library-search-filters").getAttribute("aria-expanded"), "true", "the filters show their chips");
  });

  test("rapid Enter: the same words twice ask once; new words while the first answer is out -- the later search wins", async (t) => {
    let ctx = null;
    const onIds = () => {
      const body = ctx && ctx.server.lastBody("/api/library/ids");
      const asked = body && body.value && body.value.words;
      const ids = asked === "beach" ? [1, 2, 3] : asked === "sand" ? [7, 8] : [11, 12, 13];
      return { source: {}, total: ids.length, ids, videos: [], complete: true };
    };
    ctx = await loadViewPage(t, { search: "?view=all", onIds });
    await search(ctx, "beach");
    const asked = idsCalls(ctx).length;
    await search(ctx, "beach");
    assert.equal(idsCalls(ctx).length, asked, "the same search again asks nothing");
    ctx.hold.ids = true;
    words(ctx).value = "beaches";
    ctx.key(words(ctx), "Enter");
    words(ctx).value = "sand";
    ctx.key(words(ctx), "Enter");
    ctx.hold.ids = false;
    await ctx.release("ids");
    await ctx.settle();
    assert.equal(ctx.state.library.value.words, "sand");
    assert.deepEqual(ctx.state.library.ids, [7, 8], "the earlier answer is dropped");
    assert.equal(words(ctx).value, "sand");
    // Each change of a search open replaced it: Back is the view before the first search.
    assert.equal(ctx.window.history.state && ctx.window.history.state.searchBack, 1);
  });

  test("a search with no results says so, in the strip and the grid", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=all", onIds: () => ({ source: {}, total: 0, ids: [], videos: [], complete: true }) });
    await search(ctx, "zeppelin");
    assert.equal(ctx.state.library.status, "empty");
    assert.match(ctx.stripText(), /Nothing in the library matches this search\./);
    assert.match(ctx.document.getElementById("thumbnails-grid").textContent, /Nothing in the library matches this search\./);
  });

  test("words of only punctuation: a sentence and nothing sent; beside a chip they are left out, and said so", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=all", navigator: NAVIGATOR() });
    const before = idsCalls(ctx).length;
    await search(ctx, "- !! ?");
    assert.equal(idsCalls(ctx).length, before, "nothing asked");
    assert.match(note(ctx).textContent, /has no letter or digit/);
    assert.equal(ctx.state.library.kind, "all");
    // "..." is three characters: the server looks for it inside file names, so it is sent as typed.
    await search(ctx, "...");
    assert.deepEqual(lastSearch(ctx).value, { words: "..." });
    // With a tag beside them, the punctuation is left out.
    words(ctx).value = "--";
    await type(ctx, "all_of", "Coast");
    ctx.key(pick(ctx, "all_of"), "Enter");
    await ctx.settle();
    assert.deepEqual(lastSearch(ctx).value, { all_of: [{ kind: "keyword", value: "Trips/Coast" }] });
    assert.match(note(ctx).textContent, /left out of the search/);
  });

  test("Clear returns to the view before the search, even after a sort of it; a bookmarked search closes onto no view", async (t) => {
    const ctx = await loadViewPage(t, { search: `?view=month&value=${YEAR - 1}-07` });
    await search(ctx, "beach");
    // Sort by name: a new place in the history, two back from the month.
    ctx.document.getElementById("btn-sort-by").click();
    ctx.document.querySelector('#sort-menu [data-field="name"]').click();
    await ctx.settle();
    assert.equal(ctx.state.library.order, "name", "the field chosen, A to Z");
    assert.equal(ctx.window.history.state.searchBack, 2);
    const went = [];
    ctx.window.history.go = (delta) => went.push(delta);
    ctx.document.getElementById("btn-library-search-clear").click();
    assert.deepEqual(went, [-2], "back to the month");
    assert.equal(words(ctx).value, "beach", "the box is emptied as the month opens, not before (#769)");
    await ctx.popTo(`?view=month&value=${YEAR - 1}-07`);
    assert.equal(words(ctx).value, "");
  });

  test("a bookmarked search cleared: no view, the address loses it, the box is empty", async (t) => {
    const ctx = await loadViewPage(t, { search: `?view=search&value=${encodeURIComponent('{"words":"beach"}')}` });
    assert.equal(words(ctx).value, "beach");
    ctx.document.getElementById("btn-library-search-clear").click();
    await ctx.settle();
    assert.equal(ctx.state.library, null);
    assert.equal(new URLSearchParams(ctx.window.location.search).get("view"), null);
    assert.equal(words(ctx).value, "");
  });

  test("a Ctrl-click in the navigator while a search is open starts a selection, never a union holding the search", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=all" });
    await search(ctx, "beach");
    await ctx.openTab("people");
    click(ctx.window, ctx.rows("people")[0], { ctrlKey: true });
    await ctx.settle();
    assert.equal(ctx.state.library.kind, "person");
    assert.equal(words(ctx).value, "", "the search was left: the box is empty");
  });
});

describe("the picker: the library's tags and people", () => {
  test("people by name, tags as paths; a person's own node is not offered twice; a branch named like a person is never a person", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=all", navigator: NAVIGATOR() });
    ctx.document.getElementById("btn-library-search-filters").click();
    await type(ctx, "all_of", "row");
    assert.deepEqual(optionLabels(ctx, "all_of"), ["Rowan Thackeray"], "the person, by name, not People/Family/Rowan Thackeray");
    assert.equal(pick(ctx, "all_of").getAttribute("aria-expanded"), "true");
    await type(ctx, "all_of", "fam");
    assert.deepEqual(optionLabels(ctx, "all_of"), ["People/Family"], "the branch is a tag; its name is not offered as a person (#660)");
    ctx.key(pick(ctx, "all_of"), "Enter");
    await ctx.settle();
    assert.deepEqual(lastSearch(ctx).value, { all_of: [{ kind: "keyword", value: "People/Family" }] });
    assert.deepEqual(chipTexts(ctx, "all_of"), ["People/Family"]);
  });

  test("No tag is offered by its words with its count; picked into None of the search asks for the tagged; none, none offered", async (t) => {
    const navigator = { keywords: { keywords: KEYWORDS(), untagged: 59 }, people: PEOPLE() };
    const ctx = await loadViewPage(t, { search: "?view=all", navigator });
    ctx.document.getElementById("btn-library-search-filters").click();
    await type(ctx, "none_of", "no tag");
    assert.deepEqual(optionLabels(ctx, "none_of"), ["No tag"]);
    assert.match(options(ctx, "none_of")[0].textContent, /photos with no tag · 59/);
    ctx.key(pick(ctx, "none_of"), "Enter");
    await ctx.settle();
    assert.deepEqual(lastSearch(ctx).value, { none_of: [{ kind: "untagged", value: null }] });
    assert.deepEqual(chipTexts(ctx, "none_of"), ["No tag"]);
    assert.equal(chips(ctx, "none_of")[0].title, "Photos with no tag in the tag tree");
    await type(ctx, "any_of", "untag");
    assert.deepEqual(optionLabels(ctx, "any_of"), ["No tag"]);
    const tagged = await loadViewPage(t, { search: "?view=all", navigator: { keywords: { keywords: KEYWORDS(), untagged: 0 }, people: PEOPLE() } });
    await type(tagged, "any_of", "no tag");
    assert.deepEqual(optionLabels(tagged, "any_of"), []);
  });

  test("keys: ArrowDown and Enter add; Escape closes; Backspace on an empty box takes the last chip off and searches again", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=all", navigator: NAVIGATOR() });
    await type(ctx, "any_of", "h");
    const labels = optionLabels(ctx, "any_of");
    assert.ok(labels.includes("Hazel Brookmire") && labels.includes("Places/Home"), labels.join(", "));
    assert.equal(labels[0], "Hazel Brookmire", "a name that starts with it first, people first");
    ctx.key(pick(ctx, "any_of"), "ArrowDown");
    const second = labels[1];
    ctx.key(pick(ctx, "any_of"), "Enter");
    await ctx.settle();
    await type(ctx, "any_of", "wren");
    ctx.key(pick(ctx, "any_of"), "Enter");
    await ctx.settle();
    assert.deepEqual(chipTexts(ctx, "any_of"), [second, "Wren Halloway"]);
    assert.equal(lastSearch(ctx).value.any_of.length, 2);
    await type(ctx, "none_of", "lig");
    assert.equal(optionLabels(ctx, "none_of").length, 1);
    ctx.key(pick(ctx, "none_of"), "Escape");
    assert.ok(ctx.document.getElementById("library-search-options-none_of").classList.contains("hidden"));
    assert.equal(pick(ctx, "none_of").value, "lig", "Escape closes the list and keeps the text");
    ctx.key(pick(ctx, "none_of"), "Escape");
    assert.equal(pick(ctx, "none_of").value, "", "a second Escape empties the box");
    pick(ctx, "any_of").focus();
    ctx.key(pick(ctx, "any_of"), "Backspace");
    await ctx.settle();
    assert.deepEqual(chipTexts(ctx, "any_of"), [second]);
    assert.deepEqual(lastSearch(ctx).value, { any_of: [lastSearch(ctx).value.any_of[0]] });
    // The chip's x takes it off too: nothing left, the search is cleared.
    const went = [];
    ctx.window.history.go = (delta) => went.push(delta);
    chips(ctx, "any_of")[0].querySelector("button").click();
    await ctx.settle();
    assert.deepEqual(went, [-1]);
  });

  test("a name that is no tag or person of the library: the list says so, and Enter adds nothing", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=all", navigator: NAVIGATOR() });
    const before = idsCalls(ctx).length;
    await type(ctx, "all_of", "zeppelin");
    assert.match(ctx.document.getElementById("library-search-options-all_of").textContent, /No tag or person of this library is called “zeppelin”/);
    ctx.key(pick(ctx, "all_of"), "Enter");
    await ctx.settle();
    assert.equal(idsCalls(ctx).length, before);
    assert.match(note(ctx).textContent, /pick one from the list/);
  });

  test("the vocabulary changes while the picker is in use: a tag renamed on the Tags page is offered by its new name", async (t) => {
    const world = { keywords: KEYWORDS() };
    const ctx = await loadViewPage(t, {
      search: "?view=all", navigator: { keywords: () => ({ keywords: world.keywords }), people: PEOPLE() },
    });
    // The page's tag tree, as the tag editor reads it.
    const tree = [
      { id: 1, tag: "Trips", name: "Trips", parent_id: null, has_face: 0, hidden_from_autocomplete: 0, usage_count: 0 },
      { id: 2, tag: "Trips/Coast", name: "Coast", parent_id: 1, has_face: 0, hidden_from_autocomplete: 0, usage_count: 40 },
    ];
    ctx.server.first("/api/taxonomy/tree", () => JSON.parse(JSON.stringify(tree)));
    await ctx.module("tags.js").loadTaxonomy();
    await type(ctx, "all_of", "coa");
    assert.deepEqual(optionLabels(ctx, "all_of"), ["Trips/Coast"]);
    ctx.key(pick(ctx, "all_of"), "Enter");
    ctx.window.dispatchEvent(new ctx.window.KeyboardEvent("keyup", { key: "Enter" }));   // the key goes up, as it does
    await ctx.settle();
    assert.deepEqual(chipTexts(ctx, "all_of"), ["Trips/Coast"]);
    await type(ctx, "all_of", "s");
    // The owner switches to the Tags page's tab and renames the tag there: the server holds the new name, and the Tags
    // page stamps the edit in this browser (web/common/tag-editor.js, through web/common/changed-elsewhere.js). Back on this tab:
    const shown = (state) => {
      Object.defineProperty(ctx.document, "visibilityState", { value: state, configurable: true });
      ctx.document.dispatchEvent(new ctx.window.Event("visibilitychange"));
    };
    shown("hidden");
    tree[1] = { ...tree[1], tag: "Trips/Shore", name: "Shore" };
    world.keywords = KEYWORDS().map((k) => (k.tag === "Trips/Coast" ? { ...k, tag: "Trips/Shore", name: "Shore" } : k));
    pageExports(ctx.window, "web/common/changed-elsewhere.js").stampChanged("tags");
    shown("visible");
    await ctx.settle();
    pick(ctx, "all_of").dispatchEvent(new ctx.window.Event("focus"));
    await ctx.until(() => optionLabels(ctx, "all_of").includes("Trips/Shore"));
    assert.ok(!optionLabels(ctx, "all_of").includes("Trips/Coast"), "the old name is not offered");
    // The chip already added names a tag the library no longer has: it says so; the search answers what the library holds.
    const chip = chips(ctx, "all_of")[0];
    assert.ok(chip.classList.contains("library-search-chip-unknown"));
    assert.match(chip.title, /no such tag now/);
  });

  test("a bookmark's tag that no longer exists: the chip says so, the search is sent, the empty view says why", async (t) => {
    const value = { all_of: [{ kind: "keyword", value: "Trips/Pier" }, { kind: "person", value: "People/Family/Rowan Thackeray" }] };
    const ctx = await loadViewPage(t, {
      search: `?view=search&value=${encodeURIComponent(JSON.stringify(value))}`, navigator: NAVIGATOR(),
      onIds: () => ({ source: {}, total: 0, ids: [], videos: [], complete: true }),
    });
    await ctx.until(() => chips(ctx, "all_of").some((c) => c.classList.contains("library-search-chip-unknown")));
    const [pier, rowan] = chips(ctx, "all_of");
    assert.ok(pier.classList.contains("library-search-chip-unknown"));
    assert.ok(!rowan.classList.contains("library-search-chip-unknown"));
    assert.deepEqual(lastSearch(ctx).value.all_of.map((m) => m.value), ["Trips/Pier", "People/Family/Rowan Thackeray"]);
    assert.match(ctx.stripText(), /Nothing in the library matches this search/);
  });

  test("names go into the page as text: a tag holding markup is shown as typed and makes no element", async (t) => {
    const keywords = [...KEYWORDS(), { tag: "Trips/<img src=x onerror=alert(1)>", name: "<img src=x onerror=alert(1)>", parent: "Trips", count: 2 }];
    const ctx = await loadViewPage(t, { search: "?view=all", navigator: { keywords: { keywords }, people: PEOPLE() } });
    await type(ctx, "all_of", "<img");
    assert.deepEqual(optionLabels(ctx, "all_of"), ["Trips/<img src=x onerror=alert(1)>"]);
    ctx.key(pick(ctx, "all_of"), "Enter");
    await ctx.settle();
    assert.equal(ctx.document.querySelector("#library-search img"), null);
    assert.equal(ctx.document.querySelector("#library-strip img"), null);
    assert.deepEqual(chipTexts(ctx, "all_of"), ["Trips/<img src=x onerror=alert(1)>"]);
    assert.match(ctx.stripText(), /Search: all of Trips\/<img src=x onerror=alert\(1\)>/);
  });
});

describe("within the sidebar's selection", () => {
  test("ticked in a month's view: the month is the first of All of, a chip from then on", async (t) => {
    const ctx = await loadViewPage(t, { search: `?view=month&value=${YEAR - 1}-07`, navigator: NAVIGATOR() });
    const within = ctx.document.getElementById("library-search-within");
    assert.equal(within.disabled, false);
    assert.ok(!ctx.document.getElementById("library-search-within-row").classList.contains("hidden"), "offered under the box");
    assert.match(ctx.document.getElementById("library-search-within-name").textContent, /July/);
    within.checked = true;
    within.dispatchEvent(new ctx.window.Event("change"));
    await ctx.settle();
    assert.equal(idsCalls(ctx).at(-1).method, "GET", "ticked alone it searches nothing");
    await search(ctx, "beach");
    assert.deepEqual(lastSearch(ctx).value, { all_of: [{ kind: "month", value: `${YEAR - 1}-07` }], words: "beach" });
    assert.deepEqual(chipTexts(ctx, "all_of"), [`Within July ${YEAR - 1}`]);
    assert.equal(within.disabled, true, "a search is no selection of the navigator");
    assert.ok(ctx.document.getElementById("library-search-within-row").classList.contains("hidden"));
  });

  test("a union of many rows within, and an address it would make too long: the sentence, nothing sent", async (t) => {
    const share = "\\\\photo-server-in-the-hall\\family-pictures-archive";
    const folders = (n) => Array.from({ length: n }, (_, i) => ({
      kind: "folder", value: `${share}\\${String(i).padStart(4, "0")} ${"a long event name ".repeat(6)}`.trim(), recursive: true,
    }));
    // As many folders as a search within them for one short word holds: the union opens, and so does that search; a search
    // within it for a long word does not.
    let ctx = await loadViewPage(t, { search: "?view=all" });
    const source = ctx.module("library-source.js");
    const within = (n, words) => ({ kind: "search", value: source.searchValue({ all_of: [{ kind: "any_of", value: folders(n) }], words }), order: "taken" });
    let n = 420;
    while (source.addressTooLong(within(n, "beach"))) n -= 1;
    assert.ok(source.addressTooLong(within(n, "x".repeat(400))));
    closeAllApps();
    pageErrors();
    ctx = await loadViewPage(t, { search: `?view=any_of&value=${encodeURIComponent(JSON.stringify(folders(n)))}` });
    assert.equal(ctx.state.library.kind, "any_of");
    assert.equal(ctx.state.library.value.length, n);
    const box = ctx.document.getElementById("library-search-within");
    box.checked = true;
    box.dispatchEvent(new ctx.window.Event("change"));
    const before = idsCalls(ctx).length;
    await search(ctx, "x".repeat(400));
    assert.equal(idsCalls(ctx).length, before, "nothing asked");
    assert.match(note(ctx).textContent, /too long to name in the page’s address/);
    assert.equal(ctx.state.library.kind, "any_of", "the view is as it was");
    // A shorter search within it fits.
    await search(ctx, "beach");
    assert.equal(lastSearch(ctx).value.all_of[0].kind, "any_of");
    assert.equal(lastSearch(ctx).value.all_of[0].value.length, n);
  });
});

describe("long lists", () => {
  test("a bookmark of 1,000 people in Any of: one request, 50 chips and a count; a 1,001st is refused with a sentence", async (t) => {
    const people = Array.from({ length: 1000 }, (_, i) => ({ kind: "person", value: `Quill Ironside ${i + 1}` }));
    const ctx = await loadViewPage(t, {
      search: `?view=search&value=${encodeURIComponent(JSON.stringify({ any_of: people }))}`, navigator: NAVIGATOR(),
    });
    assert.equal(idsCalls(ctx).length, 1);
    assert.equal(lastSearch(ctx).value.any_of.length, 1000);
    assert.equal(chips(ctx, "any_of").length, 50);
    assert.match(ctx.document.querySelector('.library-search-list[data-list="any_of"] .library-search-more').textContent, /and 950 more/);
    await type(ctx, "any_of", "wren");
    ctx.key(pick(ctx, "any_of"), "Enter");
    await ctx.settle();
    assert.equal(idsCalls(ctx).length, 1, "nothing more asked");
    assert.match(note(ctx).textContent, /Any of holds at most 1,000/);
    assert.equal(ctx.state.search.lists.any_of.length, 1000);
  });

  test("an address of a search that cannot be one: a sentence, no request", async (t) => {
    for (const [value, said] of [
      ['{"nones_of":[]}', /part TagPup does not know/],
      ['{"all_of":[{"kind":"search","value":{}}]}', /cannot hold a search/],
      ["{}", /asks for nothing/],
      ["[1,2]", /cannot be read/],
      [JSON.stringify({ any_of: Array.from({ length: 1001 }, (_, i) => ({ kind: "year", value: String(1000 + i) })) }), /at most 1,000/],
    ]) {
      const ctx = await loadViewPage(t, { search: `?view=search&value=${encodeURIComponent(value)}` });
      assert.equal(idsCalls(ctx).length, 0, value.slice(0, 40));
      assert.match(ctx.stripText(), said);
      closeAllApps();
    }
  });
});

describe("what the server says", () => {
  test("400: the server's sentence by the box and in the strip", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=all" });
    ctx.server.first("/api/library/ids", { success: false, error: "A search looks for at most 20 words at once; that is 21." }, { status: 400 });
    await search(ctx, Array.from({ length: 21 }, (_, i) => `w${i}`).join(" "));
    assert.equal(ctx.state.library.status, "error");
    assert.equal(note(ctx).textContent, "A search looks for at most 20 words at once; that is 21.");
    assert.ok(note(ctx).classList.contains("library-search-problem"));
    assert.match(ctx.stripText(), /at most 20 words/);
  });

});

describe("a search is a view like any other", () => {
  test("Select all and the tally name the search as the selection's source", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=all" });
    await search(ctx, "beach");
    ctx.document.getElementById("select-all-thumbnails").click();
    await ctx.until(() => ctx.server.calls.some((call) => call.url.includes("/selection/tally")));
    const tally = ctx.server.calls.filter((call) => call.url.includes("/selection/tally")).at(-1);
    assert.deepEqual(tally.body.selection.source, { kind: "search", value: { words: "beach" }, recursive: false });
  });

  test("going to another library takes the search out of the address (VIEW_PARAMS)", async () => {
    const calls = [];
    globalThis.window = { location: { pathname: "/photo_index/", hash: "", search: `?view=search&value=${encodeURIComponent('{"words":"beach"}')}&order=name`, set href(v) { calls.push(v); } } };
    globalThis.localStorage = { getItem: () => null, setItem() {}, removeItem() {} };
    try {
      const { goToLibrary } = await import("../../web/common/library.js");
      goToLibrary("other");
    } finally {
      delete globalThis.window;
      delete globalThis.localStorage;
    }
    assert.deepEqual(calls, ["/other/"]);
  });
});

/** Open a photo of the view in the details panel and type a caption without saving it: the page now asks before leaving it. */
async function unsavedEdits(ctx) {
  ctx.cards().find((card) => card.querySelector(".btn-thumbnail-detail")).querySelector(".btn-thumbnail-detail").click();
  await ctx.settle(60);
  const title = ctx.document.getElementById("input-photo-title");
  title.value = "Unsaved caption";
  title.dispatchEvent(new ctx.window.Event("input", { bubbles: true }));
}

/** Answer "Save changes?": cancel, discard or save. */
async function answer(ctx, choice) {
  const modal = ctx.document.querySelector(".unsaved-edits-modal.active") || ctx.document.querySelector(".unsaved-edits-modal");
  assert.ok(modal, "Save, Discard or Cancel is asked");
  modal.querySelector(`[data-choice='${choice}']`).click();
  await ctx.settle(120);
}

describe("the 9e-2 review (#768-#772)", () => {
  test("#768: a run of writes with the picker open reads its names once, on the navigator's pause, not once a write", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=all", navigator: NAVIGATOR() });
    await type(ctx, "all_of", "coa");
    const asked = () => ctx.navigatorAsked.filter((name) => name === "keywords" || name === "people").length;
    const before = asked();
    const { upper } = ctx.module("hooks.js");
    // Five saves finishing 40 ms apart: what each does (write-queue.js) is tell the navigator its counts changed.
    for (let i = 0; i < 5; i++) {
      upper.navigatorCountsChanged();
      await ctx.settle(40);
    }
    assert.equal(asked(), before, "nothing read while the writes come");
    await ctx.until(() => asked() > before);
    await ctx.settle(100);
    assert.equal(asked(), before + 2, "the keywords and the people, once, on the navigator's own pause");
    assert.deepEqual(optionLabels(ctx, "all_of"), ["Trips/Coast"], "and the picker is still open");
  });

  test("#769: Within ticked and Enter, Cancel for unsaved edits: Within stays ticked, the words stay, nothing is asked", async (t) => {
    const ctx = await loadViewPage(t, { search: `?view=month&value=${YEAR - 1}-07`, navigator: NAVIGATOR() });
    await unsavedEdits(ctx);
    const within = ctx.document.getElementById("library-search-within");
    within.checked = true;
    within.dispatchEvent(new ctx.window.Event("change"));
    const before = idsCalls(ctx).length;
    words(ctx).value = "beach";
    ctx.key(words(ctx), "Enter");
    await ctx.settle(60);
    await answer(ctx, "cancel");
    assert.equal(idsCalls(ctx).length, before, "nothing asked");
    assert.equal(ctx.state.library.kind, "month");
    assert.equal(ctx.state.search.within, true);
    assert.equal(within.checked, true, "Within is still ticked");
    assert.equal(words(ctx).value, "beach");
    // And the next Enter, the edits discarded, searches within the month.
    ctx.key(words(ctx), "Enter");
    await ctx.settle(60);
    await answer(ctx, "discard");
    assert.deepEqual(lastSearch(ctx).value, { all_of: [{ kind: "month", value: `${YEAR - 1}-07` }], words: "beach" });
    assert.equal(within.checked, false, "the month is a chip now");
  });

  test("#769: Clear with unsaved edits, Cancel: the search and its words stay", async (t) => {
    const ctx = await loadViewPage(t, { search: `?view=year&value=${YEAR - 1}` });
    await search(ctx, "beach");
    await unsavedEdits(ctx);
    ctx.document.getElementById("btn-library-search-clear").click();
    await ctx.settle(120);
    await answer(ctx, "cancel");
    assert.equal(ctx.state.library.kind, "search");
    assert.equal(words(ctx).value, "beach", "the words the owner typed are kept");
    assert.equal(new URLSearchParams(ctx.window.location.search).get("view"), "search");
  });

  test("#770: view, search, Back with unsaved edits, Cancel, then Clear: back to the view before the search", async (t) => {
    const ctx = await loadViewPage(t, { search: `?view=year&value=${YEAR - 1}` });
    await search(ctx, "beach");
    await unsavedEdits(ctx);
    ctx.window.history.back();
    await ctx.settle(200);
    await answer(ctx, "cancel");
    await ctx.settle(200);
    assert.equal(ctx.state.library.kind, "search", "the search is still shown");
    assert.equal(new URLSearchParams(ctx.window.location.search).get("view"), "search", "and the address names it");
    assert.equal(ctx.window.history.state.searchBack, 1, "its place says where the view before it is");
    assert.equal(ctx.document.querySelector(".unsaved-edits-modal.active"), null, "the return asked nothing more");
    ctx.document.getElementById("btn-library-search-clear").click();
    await ctx.settle(200);
    await answer(ctx, "discard");
    await ctx.settle(200);
    assert.equal(ctx.state.library && ctx.state.library.kind, "year", "Clear went back to the year");
    assert.equal(words(ctx).value, "");
  });

  test("#771: Enter before the picker's first read has answered waits for it, then adds the name", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=all", navigator: NAVIGATOR() });
    ctx.hold.keywords = true;
    ctx.hold.people = true;
    await type(ctx, "all_of", "coa");
    assert.match(ctx.document.getElementById("library-search-options-all_of").textContent, /Reading the library’s tags and people/);
    const before = idsCalls(ctx).length;
    ctx.key(pick(ctx, "all_of"), "Enter");
    await ctx.settle(40);
    assert.doesNotMatch(note(ctx).textContent, /No tag or person/);
    assert.match(note(ctx).textContent, /Reading the library’s tags and people/);
    assert.equal(idsCalls(ctx).length, before);
    ctx.hold.keywords = false;
    ctx.hold.people = false;
    await ctx.release();
    await ctx.settle();
    assert.deepEqual(chipTexts(ctx, "all_of"), ["Trips/Coast"]);
    assert.deepEqual(lastSearch(ctx).value, { all_of: [{ kind: "keyword", value: "Trips/Coast" }] });
    assert.equal(note(ctx).textContent, "");
  });

  test("#772: tags the library cannot answer are asked once, not on each key; a sentence says only people are offered", async (t) => {
    const ctx = await loadViewPage(t, {
      search: "?view=all",
      navigator: { keywords: { status: 500, body: { error: "The library is busy." } }, people: PEOPLE() },
    });
    ctx.server.first("/api/library/navigator?section=keywords", (url) => {
      ctx.navigatorAsked.push("keywords");
      return { success: false, error: "The library is busy." };
    }, { status: 500 });
    await type(ctx, "any_of", "w");
    await type(ctx, "any_of", "wr");
    await type(ctx, "any_of", "wre");
    assert.equal(ctx.navigatorAsked.filter((name) => name === "keywords").length, 1, "asked once");
    assert.deepEqual(optionLabels(ctx, "any_of"), ["Wren Halloway"], "the people are offered");
    assert.match(ctx.document.getElementById("library-search-options-any_of").textContent,
      /Could not read the library’s tags, so only people are offered: The library is busy\./);
  });
});
