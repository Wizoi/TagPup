/**
 * What the selection panel says is suggested, and when it says it.
 *
 * A report that looked alarming and turned out to be neither of the things it looked
 * like. After Apply All on a folder, the panel read "Suggested people: None"; a click
 * on an unrelated tag's x then made eleven people appear there, which reads as "that
 * click removed them from the photos".
 *
 * Nothing had been removed -- the keyword counts in the files matched the panel's own
 * people chips exactly. Two separate faults made it look otherwise:
 *
 *   - Apply All rescans, and a rescan clears folderSuggestions, so the panel showed
 *     "None" truthfully. The suggestions then arrived from the poller and nothing
 *     refreshed the panel, so they surfaced on the next click, whatever it happened
 *     to be.
 *   - "already on this photo" was `tags.includes(leaf)`, comparing a bare suggestion
 *     against tags that are paths. It never matched. The list was right only because
 *     photo.people happens to hold leaf names, and would have offered everybody the
 *     moment it did not.
 */
import { test, describe } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, photoRecord, flush, click, openFolder, pageExports, peopleRecordsOf, PEOPLE_ROUTE, TAGS, tagFiles, answerDialogs,
  LEAVE_OPEN } from "./harness.mjs";
import { editReply } from "./view-page.mjs";

const FOLDER = "D:/Library/2020";

const TAXONOMY = [
  { id: 1, tag: "People", name: "People", parent_id: null, has_face: 1 },
  { id: 2, tag: "People/Kira Bao", name: "Kira Bao", parent_id: 1, has_face: 1 },
  { id: 3, tag: "People/Rory Olwen", name: "Rory Olwen", parent_id: 1, has_face: 1 },
];

function build(photos, suggestions) {
  return new FakeServer()
    .on("/api/tags", ["People/Kira Bao", "People/Rory Olwen", "Cross Country"])
    .on("/api/taxonomy/tree", TAXONOMY)
    .first(PEOPLE_ROUTE, peopleRecordsOf(TAXONOMY))
    .on("/api/databases", { databases: ["photo_index"], selected: "photo_index" })
    .on("/api/folder/index-status", { status: "completed", percent: 100, message: "Ready" })
    .on("/api/folder/scan", photos)
    .on("/api/photo-faces", { faces: [], total: 0, unmatched: 0 })
    .on(TAGS, tagFiles(photos))
    .on("/api/folder/suggest-status", suggestions);
}

async function loadSelected(t, photos, suggestions) {
  const ctx = await loadApp("tagpup", {
    t,
    url: "http://localhost:8090/photo_index/",
    server: build(photos, suggestions),
  });
  await openFolder(ctx, FOLDER);
  for (const box of ctx.document.querySelectorAll(".thumbnail-checkbox")) {
    click(ctx.window, box);
  }
  await flush(ctx.window, 6);
  return ctx;
}

const suggestedPeople = (ctx) =>
  [...ctx.document.querySelectorAll("#selection-suggested-people-list .suggestion-chip")]
    .map((c) => c.textContent);

const suggestedTags = (ctx) =>
  [...ctx.document.querySelectorAll("#selection-suggested-tags-list .suggestion-chip")]
    .map((c) => c.textContent);

describe("someone already on the photo is not offered again", () => {
  test("a person tagged by their path is not suggested by their leaf", async (t) => {
    const photo = photoRecord({
      filename: "a.jpg",
      tags: ["Cross Country", "People/Kira Bao"],
      people: [],   // deliberately empty: the leaf list must not be what saves this
    });
    const ctx = await loadSelected(t, [photo], {
      status: "completed",
      suggestions: { [photo.path]: { people: [{ name: "Kira Bao", score: 0.9 }], tags: [] } },
    });

    assert.deepEqual(
      suggestedPeople(ctx), [],
      "a person already tagged on the photo was offered as a suggestion"
    );
  });

  test("the leaf list alone still suppresses it", async (t) => {
    const photo = photoRecord({
      filename: "a.jpg",
      tags: ["Cross Country"],
      people: ["Kira Bao"],
    });
    const ctx = await loadSelected(t, [photo], {
      status: "completed",
      suggestions: { [photo.path]: { people: [{ name: "Kira Bao", score: 0.9 }], tags: [] } },
    });
    assert.deepEqual(suggestedPeople(ctx), []);
  });

  test("a person the photo really lacks is still offered", async (t) => {
    const photo = photoRecord({
      filename: "a.jpg",
      tags: ["Cross Country", "People/Kira Bao"],
      people: ["Kira Bao"],
    });
    const ctx = await loadSelected(t, [photo], {
      status: "completed",
      suggestions: {
        [photo.path]: { people: [{ name: "Rory Olwen", score: 0.9 }], tags: [] },
      },
    });
    assert.ok(
      suggestedPeople(ctx).some((s) => s.includes("Rory Olwen")),
      "a genuinely missing person was not offered"
    );
  });

  test("a pathed person arriving through the tags list is suppressed too", async (t) => {
    // The suggester puts people in suggested_tags as well, already resolved.
    const photo = photoRecord({
      filename: "a.jpg",
      tags: ["People/Kira Bao"],
      people: [],
    });
    const ctx = await loadSelected(t, [photo], {
      status: "completed",
      suggestions: {
        [photo.path]: { people: [], tags: [{ tag: "People/Kira Bao", score: 0.9 }] },
      },
    });
    assert.deepEqual(suggestedPeople(ctx), []);
  });

  test("a plain keyword already present is not offered", async (t) => {
    const photo = photoRecord({ filename: "a.jpg", tags: ["Cross Country"], people: [] });
    const ctx = await loadSelected(t, [photo], {
      status: "completed",
      suggestions: {
        [photo.path]: { people: [], tags: [{ tag: "Cross Country", score: 0.9 }] },
      },
    });
    assert.deepEqual(suggestedTags(ctx), []);
  });

  test("a plain keyword the photo lacks is offered", async (t) => {
    const photo = photoRecord({ filename: "a.jpg", tags: [], people: [] });
    const ctx = await loadSelected(t, [photo], {
      status: "completed",
      suggestions: {
        [photo.path]: { people: [], tags: [{ tag: "Cross Country", score: 0.9 }] },
      },
    });
    assert.ok(suggestedTags(ctx).some((s) => s.includes("Cross Country")));
  });
});

describe("suggestions do not surface on an unrelated click", () => {
  test("removing a tag does not change anyone else's count", async (t) => {
    // The shape of the original report: one x click, and the panel appeared to lose
    // people. The people chips must be unmoved by it.
    const photos = [
      photoRecord({ filename: "a.jpg", tags: ["People/Kira Bao", "Saskia Wrenn"], people: ["Kira Bao"] }),
      photoRecord({ filename: "b.jpg", tags: ["People/Kira Bao"], people: ["Kira Bao"] }),
    ];
    const ctx = await loadSelected(t, photos, { status: "idle" });

    const peopleChips = () =>
      [...ctx.document.querySelectorAll("#selection-people-list .selection-summary-chip")]
        .map((c) => c.textContent.trim());

    const before = peopleChips();
    assert.ok(before.some((c) => c.includes("Kira Bao (2)")), `unexpected: ${before}`);

    const tagChip = [...ctx.document.querySelectorAll("#selection-tags-list .selection-summary-chip")]
      .find((c) => c.textContent.includes("Saskia Wrenn"));
    assert.ok(tagChip, "the tag chip under test was not rendered");
    click(ctx.window, tagChip.querySelector(".selection-summary-chip-remove"));
    await flush(ctx.window, 6);

    assert.ok(
      peopleChips().some((c) => c.includes("Kira Bao (2)")),
      `removing an unrelated tag changed the people counts: ${peopleChips()}`
    );
  });
});

describe("the panel says what the lists mean", () => {
  test("the suggestion headings say these are not on the photos yet", async (t) => {
    // "AI Suggested People (Selection)" beside a list of people who ARE applied reads
    // as a report of what just happened, which is how one x click looked like a purge.
    const ctx = await loadSelected(t, [photoRecord({ filename: "a.jpg" })], { status: "idle" });
    const headings = [...ctx.document.querySelectorAll(".selection-summary-group .detail-label")]
      .map((el) => el.textContent);

    assert.ok(
      headings.some((h) => /Suggested People/i.test(h) && /not yet/i.test(h)),
      `people heading does not say what the list is: ${JSON.stringify(headings)}`
    );
    assert.ok(
      headings.some((h) => /Suggested Tags/i.test(h) && /not yet/i.test(h)),
      `tags heading does not say what the list is: ${JSON.stringify(headings)}`
    );
  });
});

describe("a suggestion says how sure it is, and lands where it was asked for", () => {
  // Reported as "I clicked Apply All and these are still listed". They were: the panel
  // lists every suggestion, while Auto-Apply writes only those at 0.75 or above. The
  // leftovers were real and correctly skipped, but nothing on screen said so.
  const twoPhotos = [
    photoRecord({ filename: "a.jpg", tags: ["Cross Country"], people: [] }),
    photoRecord({ filename: "b.jpg", tags: ["Cross Country"], people: [] }),
  ];

  function suggestOnFirstOnly(photos, score) {
    return {
      status: "completed",
      suggestions: {
        [photos[0].path]: { people: [{ name: "Anh Tran", score }], tags: [] },
      },
    };
  }

  test("the chip carries its confidence", async (t) => {
    const ctx = await loadSelected(t, twoPhotos, suggestOnFirstOnly(twoPhotos, 0.63));
    const chip = suggestedPeople(ctx).find((c) => c.includes("Anh Tran"));
    assert.ok(chip, "the suggestion was not rendered");
    assert.match(chip, /63%/, `confidence not shown: ${chip}`);
  });

  test("a low-confidence one is drawn differently", async (t) => {
    // It still gets applied -- Apply All writes everything offered -- but how sure the
    // machine was is worth seeing before pressing a button that writes to every
    // selected photo.
    const ctx = await loadSelected(t, twoPhotos, suggestOnFirstOnly(twoPhotos, 0.63));
    const el = [...ctx.document.querySelectorAll("#selection-suggested-people-list .suggestion-chip")]
      .find((c) => c.textContent.includes("Anh Tran"));
    assert.ok(el.classList.contains("suggestion-chip-unsure"));
    assert.match(el.title, /Apply All/i, `the tooltip does not say it will be applied: ${el.title}`);
  });

  test("one above the bar is not marked", async (t) => {
    const ctx = await loadSelected(t, twoPhotos, suggestOnFirstOnly(twoPhotos, 0.92));
    const el = [...ctx.document.querySelectorAll("#selection-suggested-people-list .suggestion-chip")]
      .find((c) => c.textContent.includes("Anh Tran"));
    assert.ok(!el.classList.contains("suggestion-chip-unsure"));
  });

  test("clicking it applies only to the photo that suggested it", async (t) => {
    // It used to apply to the whole selection: a suggestion for one photo, written
    // onto all 77 selected, is the opposite of what the suggestion meant.
    const ctx = await loadSelected(t, twoPhotos, suggestOnFirstOnly(twoPhotos, 0.63));
    const el = [...ctx.document.querySelectorAll("#selection-suggested-people-list .suggestion-chip")]
      .find((c) => c.textContent.includes("Anh Tran"));

    // Asked as every selection edit is, and sent as the folder's bulk edit of the photos that asked for it (bulk-edit.js editPhotos).
    const asked = [];
    answerDialogs(ctx, ({ message }) => { asked.push(message); return true; });
    ctx.server.on("/api/library/bulk-edit", editReply({ op: "people", total: 1, requested: 1, changed: 1 }));
    click(ctx.window, el);
    await flush(ctx.window, 6);

    assert.equal(asked.length, 1);
    assert.match(asked[0], /to 1 photo\?/);
    const body = ctx.server.lastBody("/api/library/bulk-edit");
    assert.ok(body, "clicking the suggestion sent nothing");
    assert.deepEqual(body.selection, { paths: [twoPhotos[0].path] },
      `applied to photos that never suggested it: ${JSON.stringify(body.selection)}`);
    assert.deepEqual(body.params, { add: ["Anh Tran"], remove: [] });
  });
});

describe("Apply All applies all of it", () => {
  // Reported as ambiguity, and it was: the panel offered 153 suggestions, the button
  // wrote the 141 scoring 0.75 or above, and the 12 it left were indistinguishable
  // from the ones it took. A button called Apply All that applies most of them is
  // worse than one that asks. What is offered is now what gets written.
  const photos = [photoRecord({ filename: "a.jpg", tags: [], people: [] })];

  async function applyAll(t, score) {
    const ctx = await loadSelected(t, photos, {
      status: "completed",
      suggestions: {
        [photos[0].path]: { people: [], tags: [{ tag: "Regatta", score }] },
      },
    });
    ctx.server.on("/api/folder/auto-apply", { success: true });
    answerDialogs(ctx, true);
    ctx.document.getElementById("btn-folder-auto-apply").click();
    await flush(ctx.window, 6);
    return ctx;
  }

  test("it asks the server for every suggestion, not the confident ones", async (t) => {
    const ctx = await applyAll(t, 0.9);
    const body = ctx.server.lastBody("/api/folder/auto-apply");
    assert.ok(body, "Apply All sent nothing");
    assert.equal(body.threshold, undefined, `a threshold was sent, so some suggestions would be skipped: ${body.threshold}`);
  });

  test("a low-confidence suggestion still enables the button", async (t) => {
    // It used to stay disabled when everything on offer was below the bar, which
    // looked like there was nothing to apply when the panel plainly listed things.
    const ctx = await applyAll(t, 0.31);
    assert.equal(
      ctx.document.getElementById("btn-folder-auto-apply").disabled, false,
      "the button was disabled while suggestions were on screen"
    );
  });
});

describe("Apply All's question: what it asked about is what it applies, or nothing", () => {
  const two = [
    photoRecord({ filename: "a.jpg", tags: [], people: [] }),
    photoRecord({ filename: "b.jpg", tags: [], people: [] }),
  ];
  const offered = (photos) => Object.fromEntries(photos.map((photo) => [photo.path, { people: [], tags: [{ tag: "Regatta", score: 0.9 }] }]));
  const DONE = { status: "completed", suggestions: offered(two) };
  const status = (ctx) => ctx.document.getElementById("status-text").textContent;

  /** Both photos selected, Apply All pressed and its question left open; `dialogs.asked` its questions. */
  async function asking(t) {
    const ctx = await loadSelected(t, two, DONE);
    // What Suggest's poll answers now (`ctx.polled`), and Apply All's write.
    ctx.polled = DONE;
    ctx.server.first("/api/folder/suggest-status", () => ctx.polled);
    ctx.server.on("/api/folder/auto-apply", { success: true, written: {}, change: 7 });
    ctx.dialogs = answerDialogs(ctx, LEAVE_OPEN);
    ctx.button = ctx.document.getElementById("btn-folder-auto-apply");
    assert.equal(ctx.button.disabled, false, "Apply All is not offered");
    click(ctx.window, ctx.button);
    await flush(ctx.window, 4);
    ctx.question = () => ctx.document.querySelector(".page-question");
    ctx.sent = () => ctx.server.calls.filter((call) => call.url.includes("/api/folder/auto-apply"));
    // Enter on the question, `times` in one turn (a key held, or pressed twice before the page answers).
    ctx.enter = async (times = 1) => {
      const question = ctx.question();
      for (let i = 0; i < times; i++) {
        question.dispatchEvent(new ctx.window.KeyboardEvent("keydown", { key: "Enter", bubbles: true, cancelable: true }));
      }
      await flush(ctx.window, 8);
    };
    ctx.poll = async (answer) => {
      ctx.polled = answer;
      pageExports(ctx.window, "web/tagpup/suggestions.js").checkSuggestionsStatus(FOLDER);   // its next poll, at once
      await flush(ctx.window, 8);
    };
    return ctx;
  }

  test("a second click while it is asked asks nothing more; Enter twice answers once: one write, of the photos asked about", async (t) => {
    const ctx = await asking(t);
    click(ctx.window, ctx.button);
    await flush(ctx.window, 4);
    assert.equal(ctx.dialogs.asked.length, 1, "asked twice");
    assert.equal(ctx.document.querySelectorAll(".page-question").length, 1);
    assert.equal(ctx.sent().length, 0, "sent before the answer");
    // The selection changed under the question (the selection's own code, as a click on a card does): the scope asked is kept.
    pageExports(ctx.window, "web/tagpup/selected.js").setSelection([two[0].path]);
    await ctx.enter(2);
    assert.equal(ctx.sent().length, 1, "one answer sent twice");
    assert.deepEqual(ctx.server.lastBody("/api/folder/auto-apply"), { folder_path: FOLDER, photo_paths: two.map((photo) => photo.path) });
    click(ctx.window, ctx.button);
    await flush(ctx.window, 4);
    assert.equal(ctx.dialogs.asked.length, 2, "once written, Apply All asks again");
  });

  test("another folder opened under the question: its yes applies nothing, and says so", async (t) => {
    const ctx = await asking(t);
    ctx.server.first("/api/folder/scan", [photoRecord({ filename: "c.jpg", path: "D:\\Library\\2021\\c.jpg" })]);
    ctx.polled = { status: "idle" };
    await openFolder(ctx, "D:/Library/2021");
    await ctx.enter();
    assert.equal(ctx.sent().length, 0, "the suggestions of the folder left were applied");
    assert.equal(status(ctx), "Nothing applied: the suggestions of 2020 were let go while Apply All asked");
  });

  test("a Suggest run started again under the question, holding none of them yet: nothing applied; once it ends holding them, applied", async (t) => {
    const ctx = await asking(t);
    await ctx.poll({ status: "running", completed: 0, total: 2, suggestions: {} });
    await ctx.enter();
    assert.equal(ctx.sent().length, 0, "suggestions the page no longer holds were applied");

    await ctx.poll(DONE);
    click(ctx.window, ctx.button);
    await flush(ctx.window, 4);
    assert.equal(ctx.dialogs.asked.length, 2, "Apply All did not ask again");
    await ctx.poll({ status: "running", completed: 1, total: 2, suggestions: offered([two[1]]) });
    await ctx.poll(DONE);
    await ctx.enter();
    assert.equal(ctx.sent().length, 1, "a run that ended under the question left nothing applied");
    assert.deepEqual(ctx.server.lastBody("/api/folder/auto-apply").photo_paths, two.map((photo) => photo.path));
  });

  test("a yes the server refuses (409: too many writes wait) is said, and Apply All may be pressed again", async (t) => {
    const ctx = await asking(t);
    const told = [];
    ctx.dialogs.answer = (question) => { if (question.kind === "say") { told.push(question.text); return true; } return LEAVE_OPEN; };
    ctx.server.first("/api/folder/auto-apply", { success: false, error: "Too many writes wait their turn" }, { status: 409 });
    await ctx.enter();
    await flush(ctx.window, 8);
    assert.equal(ctx.sent().length, 1);
    assert.equal(told.length, 1, "the refusal was not said");
    assert.match(told[0], /Too many writes wait their turn/);
    click(ctx.window, ctx.button);
    await flush(ctx.window, 4);
    assert.equal(ctx.dialogs.asked.filter((q) => q.kind !== "say").length, 2, "a refused write left Apply All held");
  });
});

describe("a finished run in a folder the library holds says what the library lacks and the photos it could not read", () => {
  test("the status line carries the run's notes, as it does for a run that only looks", async (t) => {
    // A new library's saved run: no named face to compare with (#3409), and a photo that could not be read.
    const photo = photoRecord({ filename: "a.jpg", tags: [], people: [] });
    const ctx = await loadSelected(t, [photo], {
      status: "completed", unread: 1, suggestions: {},
      notes: ["The library has no named faces yet, so no people are suggested.",
        "1 photo(s) could not be analysed, nothing was recorded of them (disk I/O error)."],
    });
    assert.match(ctx.document.getElementById("status-text").textContent,
      /^The library has no named faces yet, so no people are suggested\. 1 photo\(s\) could not be analysed.*disk I\/O error/);
  });
});

describe("Apply All says the photos the server wrote (#4192)", () => {
  test("a write of fewer photos than were asked says so, and counts the written", async (t) => {
    const two = [photoRecord({ filename: "a.jpg", tags: [], people: [] }), photoRecord({ filename: "b.jpg", tags: [], people: [] })];
    const offers = Object.fromEntries(two.map((photo) => [photo.path, { people: [], tags: [{ tag: "Regatta", score: 0.9 }] }]));
    const ctx = await loadSelected(t, two, { status: "completed", suggestions: offers });
    ctx.server.on("/api/folder/auto-apply", { success: true, written: { [two[0].path]: { tags: ["Regatta"] } }, change: 7 });
    answerDialogs(ctx, true);
    // The folder is read again after the write and its scan sets the line back to Ready: the end sentence is said again (#4058).
    const line = ctx.document.getElementById("status-text");
    const said = [];
    new ctx.window.MutationObserver((records) => {
      for (const record of records) for (const node of record.addedNodes) said.push(node.textContent);
    }).observe(line, { childList: true, characterData: true, subtree: true });
    click(ctx.window, ctx.document.getElementById("btn-folder-auto-apply"));
    await flush(ctx.window, 12);
    const ended = said.find((sentence) => sentence.startsWith("Suggestions applied"));
    assert.ok(ended, `no end sentence: ${said.join(" | ")}`);
    assert.match(ended, /^Suggestions applied to 1 photo\(s\)/, ended);
    assert.match(ended, /2 were asked/, ended);
    const kept = ctx.document.getElementById("status-text").textContent;
    assert.match(kept, /^Suggestions applied to 1 photo\(s\) \(2 were asked\)/, `the rescan's Ready replaced it: ${kept}`);
  });

  test("a failed Apply All's sentence is the line after the rescan too (#4188)", async (t) => {
    const photo = photoRecord({ filename: "a.jpg", tags: [], people: [] });
    const offers = { [photo.path]: { people: [], tags: [{ tag: "Regatta", score: 0.9 }] } };
    const ctx = await loadSelected(t, [photo], { status: "completed", suggestions: offers });
    ctx.server.on("/api/folder/auto-apply", { success: false, error: "Too many writes wait their turn" }, { status: 409 });
    answerDialogs(ctx, true);
    click(ctx.window, ctx.document.getElementById("btn-folder-auto-apply"));
    await flush(ctx.window, 12);
    assert.equal(ctx.document.getElementById("status-text").textContent, "Applying suggestions failed");
  });

  test("the sentence is not said on the line of another folder opened meanwhile", async (t) => {
    const photo = photoRecord({ filename: "a.jpg", tags: [], people: [] });
    const offers = { [photo.path]: { people: [], tags: [{ tag: "Regatta", score: 0.9 }] } };
    const ctx = await loadSelected(t, [photo], { status: "completed", suggestions: offers });
    ctx.server.on("/api/folder/auto-apply", { success: true, written: { [photo.path]: { tags: ["Regatta"] } }, change: 7 });
    answerDialogs(ctx, true);
    click(ctx.window, ctx.document.getElementById("btn-folder-auto-apply"));
    ctx.server.first("/api/folder/scan", [photoRecord({ filename: "c.jpg", path: "D:\\Library\\2021\\c.jpg" })]);
    await openFolder(ctx, "D:/Library/2021");
    await flush(ctx.window, 12);
    assert.doesNotMatch(ctx.document.getElementById("status-text").textContent, /Suggestions applied/);
  });
});
