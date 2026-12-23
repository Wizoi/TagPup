/**
 * The pages' dialogs and the keyboard: whether one is open, and how one keeps the keys.
 *
 * TagPup steps its photos on the arrows and acts on Ctrl+Z, Ctrl+D and Ctrl+S; the Faces page
 * moves its sidebar on ArrowUp and ArrowDown. They listen on the document, so a key
 * pressed in a dialog -- or on its background, where a click leaves the focus -- went
 * on to act on the page behind it: a photo stepped, tags carried over, an undo run,
 * with the question still open in front. Each page handler asks dialogOpen() first and
 * leaves the key alone while one is open, whichever dialog it is.
 *
 * A dialog is open when it is shown the pages' way: a `.modal-overlay` or the shared
 * `.tag-editor` (its delete question included) with `active`, or a Faces page `.modal`
 * without `hidden`. A new dialog built from those classes is covered without a line
 * here; tests/frontend/dialogs-keep-the-keys.test.mjs opens each one.
 *
 * Every dialog keeps the keyboard the same way, here (owner, 2026-11-15): Escape cancels
 * it, Tab and Shift+Tab go round its controls, and the focus goes back to what opened it,
 * so the arrows step photos again at once after Date Taken is saved or cancelled. A
 * dialog calls holdFocus() right after it is shown and releaseFocus() right after it is
 * hidden; the page calls wireDialogKeys() once, where it wires its other features. Enter
 * is left to the browser and to each dialog: on a focused button it presses that button.
 *
 * The page's own questions are here too (below): askOwner (and its yes/no, askYes), tellOwner and askName, TagPup's dialogs where the browser's confirm,
 * alert and prompt were (docs/plans/workbench-cut-5-inspector-and-dialogs.md). A native one held every key and every
 * timer of the page and wore the browser's look; these keep the keys as every dialog does and answer by a Promise.
 * tests/frontend/no-native-dialogs.test.mjs counts the native calls left in web/, a count that only goes down.
 */
import { buildElement } from './dom.js';
import { imageZoomOpen } from './image-zoom.js';

/** What an open dialog matches. */
export const OPEN_DIALOG = '.modal-overlay.active, .tag-editor.active, .modal:not(.hidden)';

/** Is a dialog open over the page? */
export function dialogOpen() {
    return document.querySelector(OPEN_DIALOG) !== null;
}

/** What a menu or popover open over the page matches: the control that opened it says so (the library pill, a More menu). */
const OPEN_POPUP = '[aria-haspopup][aria-expanded="true"]';

/**
 * Is anything over the page: a dialog, the enlarged photo (web/common/image-zoom.js), or a menu or popover open? A key of the
 * page behind (a decision's Y, S, N, Z) waits while one is: it would act on what the owner is not looking at.
 */
export function somethingOver() {
    return dialogOpen() || imageZoomOpen() || document.querySelector(OPEN_POPUP) !== null;
}

// The dialogs holding the keyboard, the top one last: { dialog, cancel, opener }.
const heldDialogs = [];
// The keys down now, and those whose repeats are swallowed: a key held as a dialog opens or
// closes acts once (Escape held closes one dialog, and its repeats do not reach the page's
// Back; Enter held on the Date Taken button does not save from the field on its repeat).
const keysDown = new Set();
const keysSwallowed = new Set();
// Where the focus waits to go until Enter is up: a dialog opened by an Enter keydown (the placement question, asked as a tag is
// typed) focused a button before the same key's keypress, and the keypress pressed it (#3037); one closed on an Enter keydown
// (Assign cluster's name field) put the focus back on its opener, a button, the same way (#3039). A function that moves it.
let afterEnter = null;
let dialogKeysWired = false;

const TAB_STOPS = 'a[href], button, input, select, textarea, [tabindex], [contenteditable="true"]';

function stillOpen(entry) {
    return entry.dialog.isConnected && entry.dialog.matches(OPEN_DIALOG);
}

/** The dialog on top, entries no longer shown dropped: a close that forgot to release cannot trap the keyboard. */
function topDialog() {
    for (let i = heldDialogs.length - 1; i >= 0; i--) {
        if (!stillOpen(heldDialogs[i])) heldDialogs.splice(i, 1);
    }
    return heldDialogs.length ? heldDialogs[heldDialogs.length - 1] : null;
}

/** Is it shown: no ancestor hidden by attribute, by the pages' `.hidden` class, or by display:none. */
function shownOnPage(element) {
    const view = element.ownerDocument.defaultView;
    for (let node = element; node && node.nodeType === 1; node = node.parentElement) {
        if (node.hidden || node.classList.contains('hidden')) return false;
        if (view.getComputedStyle(node).display === 'none') return false;
    }
    return true;
}

/** Can Tab reach it: enabled, in the tab order, shown; a radio only if checked or if none of its group is. */
function tabReaches(element, dialog) {
    if (element.disabled || element.tabIndex < 0) return false;
    if (element.type === 'radio' && !element.checked && element.name) {
        const group = [...dialog.querySelectorAll('input[type="radio"]')].filter(radio => radio.name === element.name);
        if (group.some(radio => radio.checked)) return false;
    }
    return shownOnPage(element);
}

/** The first (or last) element Tab reaches in the dialog: only the ends are looked at, cheap on a big tag tree. */
function tabEnd(dialog, last = false) {
    const all = dialog.querySelectorAll(TAB_STOPS);
    for (let k = 0; k < all.length; k++) {
        const element = all[last ? all.length - 1 - k : k];
        if (tabReaches(element, dialog)) return element;
    }
    return null;
}

/** The keys down now are swallowed on their repeats, until they are let go or pressed again. */
function swallowHeldKeys() {
    for (const key of keysDown) keysSwallowed.add(key);
}

/**
 * The dialog holds the keyboard: what has the focus now is where it goes back to, and the focus moves
 * to `focus`, else the first enabled primary button, else the first control Tab reaches. Asked again while
 * it holds (a rapid second click), nothing changes: the first opener is kept. `cancel()` is what Escape does.
 */
export function holdFocus(dialog, { cancel, focus } = {}) {
    topDialog();
    if (!dialog) return;
    if (heldDialogs.some(entry => entry.dialog === dialog)) {
        // Asked again (a rapid second click) while the first rebuilt what held the focus: the focus is brought back in.
        if (!dialog.contains(document.activeElement) && !keysDown.has('Enter')) tabEnd(dialog)?.focus();
        return;
    }
    heldDialogs.push({ dialog, cancel: typeof cancel === 'function' ? cancel : null, opener: document.activeElement });
    swallowHeldKeys();
    const primary = [...dialog.querySelectorAll('.btn-primary')].find(button => tabReaches(button, dialog));
    const target = (focus && focus.isConnected && !focus.disabled ? focus : null) || primary || tabEnd(dialog);
    if (target && target.tagName === 'BUTTON' && keysDown.has('Enter')) {
        afterEnter = () => {
            if (target.isConnected && !target.disabled && heldDialogs.some(entry => entry.dialog.contains(target))) target.focus();
        };
    } else if (target) target.focus();
}

/** Is the opener still there to go back to: in the page, enabled and shown. */
function canGoBackTo(opener) {
    return Boolean(opener && opener !== opener.ownerDocument.body && opener.isConnected
        && typeof opener.focus === 'function' && !opener.disabled && shownOnPage(opener));
}

/**
 * The dialog, hidden or removed, lets the keyboard go. If it was on top, the focus goes back to its opener when
 * that is still there; otherwise to the first control of the dialog now on top, else nowhere (the body).
 */
export function releaseFocus(dialog) {
    const at = heldDialogs.findIndex(entry => entry.dialog === dialog);
    if (at < 0) return;
    const onTop = !heldDialogs.slice(at + 1).some(stillOpen);
    const [entry] = heldDialogs.splice(at, 1);
    swallowHeldKeys();
    if (!onTop) return;
    if (canGoBackTo(entry.opener)) {
        if (keysDown.has('Enter')) afterEnter = () => { if (canGoBackTo(entry.opener)) entry.opener.focus(); };
        else entry.opener.focus();
        return;
    }
    const under = topDialog();
    const inside = under ? tabEnd(under.dialog) : null;
    if (inside) inside.focus();
    else if (document.activeElement && document.activeElement !== document.body) document.activeElement.blur();
}

/** Tab and Shift+Tab go round the top dialog's controls; a focus outside it (the body) is brought in. */
function keepTabInside(event, dialog) {
    const first = tabEnd(dialog);
    if (!first) {
        event.preventDefault();
        return;
    }
    const last = tabEnd(dialog, true);
    const at = document.activeElement;
    // Before the first (the dialog itself, which holds it) or after the last: Tab would leave the dialog.
    const before = (element) => element !== first && Boolean(element.compareDocumentPosition(first) & element.DOCUMENT_POSITION_FOLLOWING);
    const after = (element) => element !== last
        && Boolean(last.compareDocumentPosition(element) & element.DOCUMENT_POSITION_FOLLOWING);
    let to = null;
    if (!at || !dialog.contains(at)) to = event.shiftKey ? last : first;
    else if (event.shiftKey && (at === first || before(at))) to = last;
    else if (!event.shiftKey && (at === last || after(at))) to = first;
    if (to) {
        event.preventDefault();
        to.focus();
    }
}

function onDialogKeyDown(event) {
    keysDown.add(event.key);
    if (event.repeat && keysSwallowed.has(event.key)) {
        event.preventDefault();
        event.stopPropagation();
        return;
    }
    if (!event.repeat) keysSwallowed.delete(event.key);
    if (event.key !== 'Escape' && event.key !== 'Tab') return;
    const top = topDialog();
    if (!top) return;
    if (event.key === 'Escape') {
        // Nothing underneath hears it: a dialog over another closes alone, and the page's Back stays still.
        event.preventDefault();
        event.stopPropagation();
        if (top.cancel) top.cancel();
        return;
    }
    if (event.ctrlKey || event.altKey || event.metaKey) return;
    keepTabInside(event, top.dialog);
}

function onDialogKeyUp(event) {
    keysDown.delete(event.key);
    keysSwallowed.delete(event.key);
    if (event.key !== 'Enter' || !afterEnter) return;
    const move = afterEnter;
    afterEnter = null;
    move();
}

/** The page's one pair of key listeners for every dialog: on the window, capturing, so they hear a key first. */
export function wireDialogKeys() {
    if (dialogKeysWired) return;
    dialogKeysWired = true;
    window.addEventListener('keydown', onDialogKeyDown, true);
    window.addEventListener('keyup', onDialogKeyUp, true);
}

// ---- The page's own questions: askOwner, tellOwner, askName ---------------------------------------------------------------------

// The question open now, { key, sentence, promise, cancel, show }: one at a time, every page question and "Which person?"
// (person-choice.js) alike. The same question asked again while it is open (a rapid second click) gets the same answer and one
// dialog; another question answers the first its cancel value, closes it and is asked in its place: never answered by the
// first's choice. A sentence (tellOwner) is never closed by another dialog nor closes one: whichever comes second waits its
// turn in `waiting`, first first (#4196). A write's failure is said from the background, often while the owner answers
// something else; closing that question answered it Cancel, and a sentence closed by a question was never read.
let questionOpen = null;
const waiting = [];

/** The question open answered its cancel value, as Escape answers it: true when one was open. The phone's Back
 * (mobile-screens.js) closes it, and only it, as a phone's Back closes a dialog. */
export function cancelQuestion() {
    if (!questionOpen) return false;
    questionOpen.cancel();
    return true;
}

// The controls whose question is open, or whose answer is still being acted on (holdWhileAsked).
const heldControls = new WeakSet();

/**
 * A control's question and what its answer does, one at a time (docs/plans/workbench-cut-5-inspector-and-dialogs.md, Decided 5):
 * `work()` -- the question asked, then what the answer does, as a Promise -- runs unless `control` (the button pressed) is
 * still in one. A press meanwhile does nothing and resolves undefined: a native confirm held the page while it was open,
 * and a question that waits on a Promise does not, so a second press (or one while a plan is still being read before the
 * question) would ask again and act twice on one answer. Returns what `work` resolves.
 */
export function holdWhileAsked(control, work) {
    if (heldControls.has(control)) return Promise.resolve();
    heldControls.add(control);
    return new Promise((resolve) => resolve(work())).finally(() => heldControls.delete(control));
}

/**
 * Ask the question `build(finish)` makes ({ overlay, focus }) unless the same `key` is open; `finish(value)` closes it and
 * answers, once. Escape, and another question asked over it, answer `cancelValue`. The page leaving (pagehide) answers
 * nothing and sends nothing: a page kept for Back shows the question again, still unanswered.
 */
function showQuestion(key, cancelValue, build, { sentence = false } = {}) {
    const same = [questionOpen, ...waiting].find(asked => asked && asked.key === key);
    if (same) return same.promise;
    const mine = { key, sentence, promise: null, cancel: null, show: null };
    mine.promise = new Promise((resolve) => {
        let overlay = null;
        let busy = () => false;
        const finish = (value) => {
            if (!overlay) return;   // answered already: a second click or Enter in the same turn
            const closing = overlay;
            overlay = null;
            closing.remove();
            releaseFocus(closing);
            if (questionOpen === mine) {
                questionOpen = null;
                if (waiting.length) waiting.shift().show();
            }
            resolve(value);
        };
        // A question checking its answer (askOwner's `check`) is not cancelled meanwhile, as its buttons are held: the check lands anyway.
        mine.cancel = () => { if (!busy()) finish(cancelValue); };
        mine.show = () => {
            questionOpen = mine;
            const built = build(finish);
            overlay = built.overlay;
            if (built.busy) busy = built.busy;
            // No key reaches the page behind while it is open (Escape and Tab are heard first, by wireDialogKeys's listeners).
            overlay.addEventListener('keydown', (event) => event.stopPropagation());
            document.body.append(overlay);
            holdFocus(overlay, { cancel: mine.cancel, focus: built.focus });
        };
    });
    // A question over a question takes its place; the slot freed may go to a sentence that was waiting behind it.
    if (questionOpen && !questionOpen.sentence && !sentence) questionOpen.cancel();
    if (questionOpen) waiting.push(mine);
    else mine.show();
    return mine.promise;
}

/** A question's frame, of the pages' modal classes (so dialogOpen() sees it): its title, its words as text, never markup; `field` below them. */
function questionFrame(kind, { className, title, text }, field, buttons) {
    return buildElement('div', {
        className: ['modal-overlay', 'active', 'page-question', className].filter(Boolean).join(' '),
        attrs: { role: kind === 'say' ? 'alertdialog' : 'dialog', 'aria-modal': 'true', 'aria-label': title || text },
        data: { question: kind },
    }, [
        buildElement('div', { className: 'modal-container' }, [
            title ? buildElement('div', { className: 'modal-header' }, [buildElement('h2', { text: title })]) : null,
            // No words and no field (a list of choices alone): no empty band between the title and the choices.
            text || field ? buildElement('div', { className: 'modal-body' }, [
                text ? buildElement('p', { className: 'page-question-text', text }) : null,
                field,
            ]) : null,
            buildElement('div', { className: 'modal-footer' }, buttons),
        ]),
    ]);
}

function questionButton(words, { primary = false, cancel = false, choice } = {}) {
    return buildElement('button', {
        className: ['btn', primary ? 'btn-primary' : 'btn-secondary', cancel ? 'btn-cancel' : ''].filter(Boolean).join(' '),
        text: words, attrs: { type: 'button' }, data: choice === undefined ? {} : { choice },
    });
}

/**
 * The confirm: `title` and `text` (as text), `choices` [value, words] in the footer's order. `primary` has the focus, so
 * Enter takes it (or the button the focus is on); Escape takes `cancel`, which need not be a choice. The focus goes back to
 * what had it however it closes. Resolves the value chosen. `className` names the question for its page and its tests;
 * the same words and choices are the same question, or the same `key` when it has a `field` (an element shown under the
 * words, which has the focus: "Which person?"'s list of people, person-choice.js, whose words two lists may share).
 * With `check(value)`, a choice other than `cancel` is checked before it answers (web/common/confirm.js: the password sent):
 * the question closes when it resolves true, and stays open when false (the check said why, in the field); its buttons
 * are held while it runs, so a second press or Enter checks nothing twice, and Escape waits for its answer.
 */
export function askOwner({ title = '', text = '', choices = [], primary, cancel, className = '', field = null, key = null,
    check = null } = {}) {
    return showQuestion(key ?? JSON.stringify(['ask', title, text, choices]), cancel, (finish) => {
        const valueOf = new Map();
        let checking = false;
        const choose = async (value) => {
            if (!check || value === cancel) {
                finish(value);
                return;
            }
            if (checking) return;
            checking = true;
            buttons.forEach(button => { button.disabled = true; });
            let passed = false;
            try {
                passed = await check(value);
            } finally {
                checking = false;
                buttons.forEach(button => { button.disabled = false; });
            }
            if (passed) finish(value);
        };
        const buttons = choices.map(([value, words]) => {
            const button = questionButton(words, { primary: value === primary, cancel: value === cancel, choice: value });
            valueOf.set(button, value);
            button.addEventListener('click', () => choose(value));
            return button;
        });
        const overlay = questionFrame('ask', { className, title, text }, field, buttons);
        overlay.addEventListener('keydown', (event) => {
            if (event.key !== 'Enter') return;
            event.preventDefault();
            choose(valueOf.has(document.activeElement) ? valueOf.get(document.activeElement) : primary);
        });
        const first = field && field.querySelector(TAB_STOPS);
        return { overlay, focus: first || buttons.find(button => valueOf.get(button) === primary), busy: () => checking };
    });
}

/**
 * A yes or no, the one form of it (both pages): `text` (under `title`) with Cancel and `yes` (its words: OK unless the verb is
 * named), `yes` the primary, so Enter takes it. Resolves true when it was chosen; Cancel and Escape resolve false.
 */
export function askYes(text, { title = '', yes = 'OK' } = {}) {
    return askOwner({ title, text, choices: [['cancel', 'Cancel'], ['ok', yes]], primary: 'ok', cancel: 'cancel' })
        .then(choice => choice === 'ok');
}

/**
 * The alert: `text` said, with OK (Enter or Escape). Resolves once it is closed. Said while another dialog of these is open,
 * it waits its turn, and what is asked while it is open waits for it: a caller in a write queue need not await it.
 */
export function tellOwner(text, { title = '' } = {}) {
    return showQuestion(JSON.stringify(['say', title, text]), undefined, (finish) => {
        const ok = questionButton('OK', { primary: true });
        ok.addEventListener('click', () => finish());
        const overlay = questionFrame('say', { title, text }, null, [ok]);
        overlay.addEventListener('keydown', (event) => {
            if (event.key !== 'Enter') return;
            event.preventDefault();
            finish();
        });
        return { overlay, focus: ok };
    }, { sentence: true });
}

/**
 * The prompt: a name typed under `title`, starting from `initial` (selected). Resolves the name, trimmed, or null when
 * cancelled (Cancel, Escape). OK, and Enter in the field, wait for a name: an empty one is not an answer. `list` is the id
 * of a datalist the field offers as it is typed (the Faces page's people, for Assign Cluster). `type` 'password' hides
 * what is typed (an iCloud album's link, a key to its photos: gathering-icloud.js). With `check(name)`, OK sends it before
 * it answers: `checking` is said under the field while it runs, its buttons and Escape held; it resolves true to close,
 * else the sentence to say there, the field kept as typed for a second try (the sentence gone once it is typed in).
 */
export function askName(title, initial = '', { list = null, type = 'text', check = null, checking = '' } = {}) {
    return showQuestion(JSON.stringify(['name', title, initial]), null, (finish) => {
        const field = buildElement('input', {
            className: 'page-question-field',
            attrs: { type, value: initial ?? '', autocomplete: 'off', 'aria-label': title, list },
        });
        const said = check ? buildElement('p', { className: 'page-question-text page-question-said', attrs: { role: 'status' } }) : null;
        const cancel = questionButton('Cancel', { cancel: true });
        const ok = questionButton('OK', { primary: true });
        const typed = () => field.value.trim();
        let busy = false;
        const held = (now) => {
            busy = now;
            field.readOnly = now;
            cancel.disabled = now;
            ok.disabled = now || !typed();
        };
        const answer = async () => {
            const name = typed();
            if (!name || busy) return;
            if (!check) {
                finish(name);
                return;
            }
            held(true);
            said.textContent = checking;
            let passed = false;
            try {
                passed = await check(name);
            } finally {
                held(false);
            }
            if (passed === true) {
                finish(name);
                return;
            }
            said.textContent = passed || '';
            field.focus();
        };
        ok.disabled = !typed();
        field.addEventListener('input', () => {
            ok.disabled = busy || !typed();
            if (said) said.textContent = '';   // a refusal said of what was typed before
        });
        field.addEventListener('focus', () => field.select(), { once: true });
        ok.addEventListener('click', answer);
        cancel.addEventListener('click', () => finish(null));
        const overlay = questionFrame('name', { title }, said ? buildElement('div', {}, [field, said]) : field, [cancel, ok]);
        overlay.addEventListener('keydown', (event) => {
            if (event.key !== 'Enter') return;
            event.preventDefault();
            if (busy) return;
            if (document.activeElement === cancel) finish(null);
            else answer();
        });
        return { overlay, focus: field, busy: () => busy };
    });
}
