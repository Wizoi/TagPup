/**
 * The page asks the owner something -- a question with choices, a sentence to read, a name to type -- in TagPup's own
 * dialog (web/common/dialog.js askOwner, tellOwner, askName), where it used the browser's confirm, alert and prompt
 * (docs/plans/workbench-cut-5-inspector-and-dialogs.md, cut 5b-1).
 *
 * The owner answers it from the keyboard or the mouse: Enter takes the primary (or the button the focus is on), Escape
 * cancels, and the focus goes back to the control that opened it, so the arrows step photos again at once. Rapid clicks
 * ask once; a second question cancels the first rather than answering it with the first's choice; a sentence waits its turn
 * behind a question, and a question behind a sentence; the page left with a question open sends nothing. The tests answer through the harness's `answerDialogs`, as 5b-2 and 5c will.
 *
 * "Which person?" (web/common/person-choice.js) is one of them since cut 5c: one slot for every question, so a person question
 * and a page question are never open together (#4140). A control's question holds the control (holdWhileAsked): a press while
 * it is open, or while what its answer does is still under way, asks nothing and writes nothing.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, flush, click, closeAllApps, pageExports, answerDialogs } from "./harness.mjs";

afterEach(() => closeAllApps());

/** TagPup with no folder open, the owner on a button of the page: what the question opens over. */
async function aPageThatAsks(t) {
  const server = new FakeServer()
    .on("/api/apps", { this: "tagpup", apps: {} })
    .on("/api/taxonomy/tree", [])
    .on("/api/tags", [])
    .on("/api/people", [])
    .on("/api/databases", { databases: ["photo_index"] })
    .on("/api/folder/suggest-status", { status: "idle" })
    .on("/api/folder/index-status", { status: "completed", percent: 100, message: "Ready" });
  const ctx = await loadApp("tagpup", { t, server });
  const { window, document } = ctx;
  const dialogs = pageExports(window, "web/common/dialog.js");
  const opener = document.createElement("button");
  opener.textContent = "Remove";
  document.body.append(opener);
  opener.focus();
  // What reaches the page behind: its own listeners are on the document.
  const heard = [];
  document.addEventListener("keydown", (event) => heard.push(event.key));
  const shown = () => [...document.querySelectorAll(".page-question")];
  return { ...ctx, dialogs, opener, heard, shown };
}

function press(window, target, key, mods = {}) {
  const event = new window.KeyboardEvent("keydown", { key, bubbles: true, cancelable: true, ...mods });
  target.dispatchEvent(event);
  return event;
}

function keyUp(window, key) {
  window.dispatchEvent(new window.KeyboardEvent("keyup", { key, bubbles: true }));
}

/** Whether a promise has settled, and with what. */
function watch(promise) {
  const seen = { settled: false, value: undefined, times: 0 };
  promise.then((value) => { seen.settled = true; seen.value = value; seen.times += 1; });
  return seen;
}

const REMOVE = {
  title: "Remove this folder?", text: "Its 12 photos leave the library.\nThe files stay on the disk.",
  choices: [["cancel", "Cancel"], ["remove", "Remove"]], primary: "remove", cancel: "cancel",
};

describe("askOwner: a question with choices", () => {
  test("Enter takes the primary, the focus goes back to what opened it, and no key reaches the page behind", async (t) => {
    const ctx = await aPageThatAsks(t);
    const { window, document, opener } = ctx;
    const answer = watch(ctx.dialogs.askOwner(REMOVE));
    const [dialog] = ctx.shown();
    assert.ok(ctx.dialogs.dialogOpen(), "the page's shortcuts would not know a dialog is open");
    assert.equal(dialog.querySelector("h2").textContent, REMOVE.title);
    assert.equal(dialog.querySelector(".page-question-text").textContent, REMOVE.text, "the words, as text, lines kept");
    assert.equal(document.activeElement.textContent, "Remove", "the primary has the focus");

    press(window, document.activeElement, "Enter");
    press(window, document.activeElement, "Enter", { repeat: true });   // held: its repeat answers nothing more
    await flush(window);
    assert.deepEqual([answer.value, answer.times], ["remove", 1]);
    assert.deepEqual(ctx.shown(), []);
    keyUp(window, "Enter");
    assert.equal(document.activeElement, opener, "the focus did not go back to the control that opened it");
    assert.deepEqual(ctx.heard, [], "a key reached the page behind the question");
  });

  test("Escape, and Enter on another choice, answer what they say; the words are never markup", async (t) => {
    const ctx = await aPageThatAsks(t);
    const { window, document, opener } = ctx;
    const escaped = watch(ctx.dialogs.askOwner({ ...REMOVE, title: "<b>Remove</b>?" }));
    assert.equal(ctx.shown()[0].querySelector("h2 b"), null, "the title was read as markup");
    press(window, document.activeElement, "Escape");
    await flush(window);
    assert.equal(escaped.value, "cancel");
    assert.equal(document.activeElement, opener);

    const chosen = watch(ctx.dialogs.askOwner(REMOVE));
    const cancel = [...ctx.shown()[0].querySelectorAll("button")].find((b) => b.textContent === "Cancel");
    cancel.focus();
    press(window, cancel, "Enter");
    await flush(window);
    assert.equal(chosen.value, "cancel", "Enter on Cancel took the primary");
    assert.deepEqual(ctx.heard, []);
  });

  test("asked twice by rapid clicks it is one question; another question asked over it answers the first its cancel", async (t) => {
    const ctx = await aPageThatAsks(t);
    const { window } = ctx;
    const first = ctx.dialogs.askOwner(REMOVE);
    const again = ctx.dialogs.askOwner(REMOVE);
    assert.equal(again, first, "the same question twice is not one answer");
    assert.equal(ctx.shown().length, 1, "a second dialog for the same question");

    const answeredFirst = watch(first);
    const other = watch(ctx.dialogs.askOwner({ ...REMOVE, title: "Remove this tag?" }));
    await flush(window);
    assert.deepEqual([answeredFirst.value, answeredFirst.times], ["cancel", 1], "the first question was not cancelled");
    assert.equal(ctx.shown().length, 1);
    assert.equal(ctx.shown()[0].querySelector("h2").textContent, "Remove this tag?");
    click(window, ctx.shown()[0].querySelector("[data-choice='remove']"));
    await flush(window);
    assert.equal(other.value, "remove");
    assert.equal(answeredFirst.value, "cancel", "the first was answered by the second's choice");
  });

  test("the page left with a question open sends nothing and answers nothing", async (t) => {
    const ctx = await aPageThatAsks(t);
    const { window, server } = ctx;
    const before = server.calls.length;
    const answer = watch(ctx.dialogs.askOwner(REMOVE).then((choice) => {
      if (choice === "remove") window.fetch("/api/folder/remove", { method: "POST" });
      return choice;
    }));
    window.dispatchEvent(new window.Event("pagehide"));
    await flush(window, 6);
    assert.equal(answer.settled, false, "leaving the page answered the question");
    assert.equal(server.calls.length, before, "a request went out as the page left");
    assert.equal(ctx.shown().length, 1, "the question is gone for a page kept for Back");
  });
});

describe("tellOwner: a sentence to read", () => {
  test("OK has the focus; Enter or Escape closes it and the focus goes back", async (t) => {
    const ctx = await aPageThatAsks(t);
    const { window, document, opener } = ctx;
    const said = watch(ctx.dialogs.tellOwner("Could not add the folder:\nthe share did not answer."));
    const [dialog] = ctx.shown();
    assert.equal(dialog.querySelector(".page-question-text").textContent, "Could not add the folder:\nthe share did not answer.");
    assert.equal(dialog.querySelector(".modal-header"), null, "a sentence said with no title has no header");
    assert.equal(document.activeElement.textContent, "OK");
    press(window, document.activeElement, "Enter");
    await flush(window);
    keyUp(window, "Enter");
    assert.equal(said.times, 1);
    assert.equal(document.activeElement, opener);

    const again = watch(ctx.dialogs.tellOwner("Renamed, but one file was busy.", { title: "Rename" }));
    assert.equal(ctx.shown()[0].querySelector("h2").textContent, "Rename");
    press(window, document.activeElement, "Escape");
    await flush(window);
    assert.equal(again.times, 1);
    assert.deepEqual(ctx.shown(), []);
    assert.deepEqual(ctx.heard, []);
  });

  test("a write's failure said while the owner answers a question waits its turn; what is asked over a sentence waits for it (#4196)", async (t) => {
    const ctx = await aPageThatAsks(t);
    const { window, document } = ctx;
    const text = () => ctx.shown().map((dialog) => dialog.querySelector("h2, .page-question-text").textContent);
    // Delete pressed; a title saved earlier fails while its question is open, twice (a retry), in the background.
    const remove = watch(ctx.dialogs.askOwner(REMOVE));
    const failed = watch(ctx.dialogs.tellOwner("Error saving title: the share did not answer"));
    const twice = ctx.dialogs.tellOwner("Error saving title: the share did not answer");
    await flush(window);
    assert.equal(remove.settled, false, "the sentence answered the owner's question Cancel");
    assert.deepEqual(text(), ["Remove this folder?"], "the sentence was shown over the question");

    click(window, ctx.shown()[0].querySelector("[data-choice='remove']"));
    await flush(window);
    assert.equal(remove.value, "remove", "the owner's answer was not the one taken");
    assert.deepEqual(text(), ["Error saving title: the share did not answer"], "the sentence was not said once the question closed");
    assert.equal(document.activeElement.textContent, "OK");

    // The page asks again (a second Delete) while the sentence is open: the question waits; the sentence is read first.
    const next = watch(ctx.dialogs.askOwner({ ...REMOVE, title: "Remove this tag?" }));
    await flush(window);
    assert.equal(failed.settled, false, "the question closed the sentence");
    assert.deepEqual(text(), ["Error saving title: the share did not answer"]);
    press(window, document.activeElement, "Enter");
    await flush(window);
    keyUp(window, "Enter");
    assert.equal(failed.times, 1);
    assert.equal(await twice, undefined, "the same sentence twice was said twice, or never answered");
    assert.deepEqual(text(), ["Remove this tag?"], "the question waiting was not asked");
    press(window, document.activeElement, "Escape");
    await flush(window);
    assert.equal(next.value, "cancel");
    assert.deepEqual(ctx.shown(), []);
    assert.deepEqual(ctx.heard, []);
  });
});

describe("askName: a name typed", () => {
  test("the field starts at its name; Enter answers it trimmed, an empty one is no answer, Escape is null", async (t) => {
    const ctx = await aPageThatAsks(t);
    const { window, document, opener } = ctx;
    const named = watch(ctx.dialogs.askName("New name for the tag", "Harbour"));
    const [dialog] = ctx.shown();
    const field = dialog.querySelector("input");
    const ok = dialog.querySelector(".btn-primary");
    assert.equal(document.activeElement, field, "the focus is not in the field");
    assert.equal(field.value, "Harbour");

    field.value = "   ";
    field.dispatchEvent(new window.Event("input", { bubbles: true }));
    assert.ok(ok.disabled, "OK takes an empty name");
    press(window, field, "Enter");
    await flush(window);
    assert.equal(named.settled, false, "Enter answered an empty name");

    field.value = "  Harbour Days ";
    field.dispatchEvent(new window.Event("input", { bubbles: true }));
    press(window, field, "Enter");
    await flush(window);
    keyUp(window, "Enter");
    assert.equal(named.value, "Harbour Days");
    assert.equal(document.activeElement, opener);

    const cancelled = watch(ctx.dialogs.askName("New root category"));
    press(window, document.activeElement, "Escape");
    await flush(window);
    assert.deepEqual([cancelled.settled, cancelled.value], [true, null]);
    assert.deepEqual(ctx.heard, []);
  });
});

describe("Which person? shares the one slot, and a control is held while its question is open", () => {
  const SAMS = [{ id: 7, name: "Sam", tag: "People/Friends/Sam" }, { id: 8, name: "Sam", tag: "Pets/Sam" }];

  test("the same people asked twice is one question, answered from the list shown; a page question over it answers it none", async (t) => {
    const ctx = await aPageThatAsks(t);
    const { window, document, opener } = ctx;
    const choose = pageExports(window, "web/common/person-choice.js").choosePerson;
    const first = watch(choose(SAMS));
    const again = watch(choose(SAMS.map((person) => ({ ...person }))));
    assert.equal(ctx.shown().length, 1, "a second dialog for the same people");
    const [dialog] = ctx.shown();
    assert.ok(dialog.classList.contains("person-choice"));
    assert.equal(document.activeElement, dialog.querySelector("input[value='0']"), "the focus is not on the first person");
    dialog.querySelector("input[value='1']").checked = true;
    press(window, dialog.querySelector("input[value='1']"), "Enter");
    await flush(window);
    keyUp(window, "Enter");
    assert.deepEqual([first.value.id, again.value.id], [8, 8], "an asker was answered from a list that was not shown");
    assert.equal(document.activeElement, opener);

    const person = watch(choose(SAMS));
    const page = watch(ctx.dialogs.askOwner(REMOVE));
    await flush(window);
    assert.deepEqual([person.settled, person.value], [true, null], "the person question stayed open under the page's");
    assert.equal(ctx.shown().length, 1, "two questions open at once");
    press(window, document.activeElement, "Escape");
    await flush(window);
    assert.equal(page.value, "cancel");
    assert.deepEqual(ctx.heard, []);
  });

  test("a press while its question is open, or its answer is still being acted on, asks nothing and writes nothing", async (t) => {
    const ctx = await aPageThatAsks(t);
    const { window, server, opener } = ctx;
    let finishWrite = null;
    const writes = [];
    const press_ = () => ctx.dialogs.holdWhileAsked(opener, () => ctx.dialogs.askOwner(REMOVE).then((choice) => {
      if (choice !== "remove") return null;
      writes.push(choice);
      return new Promise((resolve) => { finishWrite = resolve; });
    }));
    press_();
    press_();
    assert.equal(ctx.shown().length, 1);
    click(window, ctx.shown()[0].querySelector("[data-choice='remove']"));
    await flush(window);
    press_();
    await flush(window);
    assert.deepEqual([ctx.shown().length, writes.length], [0, 1], "a press while the write was under way asked again");
    finishWrite();
    await flush(window);
    press_();
    assert.equal(ctx.shown().length, 1, "the control stayed held after its write ended");
    press(window, window.document.activeElement, "Escape");
    await flush(window);
    assert.equal(writes.length, 1, "Escape wrote");
    assert.equal(server.calls.filter((c) => c.method === "POST").length, 0);
  });

  test("a name asked with the people offered as it is typed", async (t) => {
    const ctx = await aPageThatAsks(t);
    const { window } = ctx;
    const named = watch(ctx.dialogs.askName("Assign 12 faces in cluster to:", "", { list: "people-datalist" }));
    const field = ctx.shown()[0].querySelector("input");
    assert.equal(field.getAttribute("list"), "people-datalist");
    press(window, field, "Escape");
    await flush(window);
    assert.equal(named.value, null);
  });
});

describe("answerDialogs: the tests answer the page's questions as the owner would", () => {
  test("a choice, the primary, a cancel, a name and a sentence, each recorded", async (t) => {
    const ctx = await aPageThatAsks(t);
    const { window, dialogs } = ctx;
    const answers = answerDialogs(ctx, true);
    assert.equal(await dialogs.askOwner(REMOVE), "remove");
    answers.answer = false;
    assert.equal(await dialogs.askOwner(REMOVE), "cancel");
    answers.answer = (question) => (question.kind === "name" ? "Wren Halloway" : "cancel");
    assert.equal(await dialogs.askName("Who is this?", ""), "Wren Halloway");
    assert.equal(await dialogs.askOwner(REMOVE), "cancel");
    answers.answer = null;
    assert.equal(await dialogs.askName("Who is this?", "Sam"), null);
    assert.equal(await dialogs.tellOwner("Saved."), undefined);
    await flush(window);
    assert.deepEqual(answers.asked.map((q) => [q.kind, q.answered]),
      [["ask", true], ["ask", false], ["name", "Wren Halloway"], ["ask", "cancel"], ["name", null], ["say", null]]);
    assert.deepEqual(answers.asked[0].choices, [["cancel", "Cancel"], ["remove", "Remove"]]);
    assert.deepEqual(ctx.shown(), []);
    answers.stop();
  });
});
