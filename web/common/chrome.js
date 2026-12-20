/**
 * The header every desktop page wears (docs/plans/workbench-first-slice.md, S3): the mark, the page's name and the
 * library pill, built into `<header id="chrome">` before the page's own controls (its `.chrome-page` slot).
 *
 * The pill is the one place a desktop page chooses a library (THE LIBRARY PILL IS THE SWITCHER, owner 2026-12-06): a
 * button naming the library this page works in, and a listbox of the page's own (#909: a native select's list is an
 * operating-system popup, and Chrome drew a blank block under its last option) holding the libraries, by name only,
 * and "New library...". The list is read once a page, when it first opens (or at start on a page that names no
 * library); rapid clicks share that one read, a read that fails says so with Try again. Choosing another library asks
 * the page's `beforeLeaving(go, stay)`; a second choice while the first is still asked about replaces it, and once the
 * page goes, nothing more is chosen. New library... asks it before its dialog opens, and the library made is gone to
 * with nothing more asked: a No makes nothing, where asked after the library was made it left the library made, its
 * welcome mark set and the dialog on "Making the library..." (#3948). Status is every library's: its header has no pill.
 * Last in the header, the running job (job-line.js, S5), on every page but one on no library, which is about to choose one.
 * Beside the header, the rail of the pages there are (rail.js, cut 3a): its move to another page goes the pill's one way
 * out (`leaving`), so a rail click and a choice of library, rapid or crossed, make one navigation, to the last.
 *
 * Keys: on the button, Down, Up, Enter, Space or a letter open the list; in the list, Down/Up/Home/End move, Enter or
 * Space choose, Escape closes and gives the focus back to the button, Tab closes (or, when the list could not be read,
 * goes to Try again, which reads and gives the focus back to the list), and typing a name's first letters goes to the
 * first row starting so. A click outside closes it.
 */
import { buildElement } from './dom.js';
import { jobLine } from './job-line.js';
import { goToLibrary, libraryOfThePage, listLibraries, newLibrary, rememberedAndListed } from './library.js';
import { can } from './me.js';
import { wireRail } from './rail.js';

const PAGE_NAMES = Object.freeze({ tagpup: 'TagPup', faces: 'Faces', status: 'Status', workbench: 'Library' });

/**
 * The last row of the pill's list, offered only where the person may make one: the admin's, at this PC's own door and
 * signed in at the private door (me.js `admin`; /api/databases/create is the admin's, tagpup/web/auth.py NEEDS).
 */
export const NEW_LIBRARY = 'New library...';

const MARK = 'common/icons/tagpup-mark.png';

function mark() {
    // The dog tag, one picture on every page; its size is set so the header holds still while it loads.
    const picture = buildElement('img', { attrs: { src: MARK, alt: '', width: '28', height: '28' } });
    return buildElement('span', { className: 'chrome-mark' }, [picture]);
}

/**
 * The page's one way out, for the pill and the rail: `leave(go)` asks the page's `beforeLeaving(go, stay)` once; another
 * way out chosen while that is asked replaces where it goes (the last wins); once the page goes nothing more is done.
 * `go(gone)` calls `gone()` as the page goes (New library... only once its library is made: a No to its dialog leaves
 * the page here, and another choice may still go). `why` is given to `beforeLeaving` as its third argument: the rail's
 * `{ page: 'Faces' }`, a move to another page of this library, which the page's question names; the pill's none.
 */
function leaving(beforeLeaving) {
    let asked = null;    // the way out the page is still asked about: { go }
    let left = false;    // the page is going
    const gone = () => { left = true; };
    return function leave(go, why) {
        if (left) return;
        if (asked) {
            asked.go = go;   // still asked about the first: the last choice is where it goes
            return;
        }
        const choice = asked = { go };
        beforeLeaving(() => {
            if (asked !== choice || left) return;
            asked = null;
            choice.go(gone);
        }, () => {
            if (asked === choice) asked = null;
        }, why);
    };
}

/**
 * Build the header of `page` ('tagpup', 'faces', 'workbench' or 'status') and the rail beside it, after it in the order of Tab;
 * `beforeLeaving(go, stay)` is asked before another library or another page. Returns the page's one way out, `leave`,
 * for a page's own moves that may leave something behind (the workbench's views).
 */
export function wireChrome({ page, beforeLeaving = (go) => go() }) {
    const header = document.getElementById('chrome');
    const slot = header.querySelector('.chrome-page');
    const leave = leaving(beforeLeaving);
    header.insertBefore(mark(), slot);
    header.insertBefore(buildElement('h1', { className: 'chrome-name', text: PAGE_NAMES[page] }), slot);
    if (page === 'status' || libraryOfThePage()) header.append(jobLine(page === 'status' ? '' : libraryOfThePage()));
    header.after(wireRail(page, leave));
    document.body.classList.add('with-rail');
    if (page !== 'status') header.insertBefore(libraryPill(document, leave), slot);
    return leave;
}

function libraryPill(doc, leave) {
    const here = libraryOfThePage();
    const root = buildElement('div', { className: 'chrome-pill' });
    const button = buildElement('button', { className: 'chrome-pill-button', attrs: { type: 'button' } });
    button.setAttribute('aria-haspopup', 'listbox');
    button.setAttribute('aria-expanded', 'false');
    button.setAttribute('aria-controls', 'chrome-libraries');
    button.title = here ? `Every change on this page goes to ${here}` : 'Choose a library to work in';
    const name = buildElement('span', { className: 'chrome-pill-name', text: here || 'Choose a library' });
    button.append(name, buildElement('span', { className: 'chrome-pill-caret', text: '▾', attrs: { 'aria-hidden': 'true' } }));
    button.setAttribute('aria-label', 'Library: ' + name.textContent);
    const menu = buildElement('div', { className: 'chrome-pill-menu hidden' });
    const list = buildElement('ul', { id: 'chrome-libraries' });
    list.setAttribute('role', 'listbox');
    list.setAttribute('aria-label', 'Libraries');
    list.tabIndex = -1;
    const note = buildElement('p', { className: 'chrome-pill-note' });
    note.setAttribute('role', 'status');
    const retry = buildElement('button', { className: 'chrome-pill-retry hidden', text: 'Try again', attrs: { type: 'button' } });
    menu.append(list, note, retry);
    root.append(button, menu);

    let listed = null;   // the libraries' names, once read
    let reading = null;  // the read in flight
    let failed = false;
    let rows = [];       // [{ name, li }]; the new-library row's name is null
    let active = -1;
    let moved = false;   // the keys moved off the library this page works in, since the list opened
    let typed = '';
    let typedAt = 0;
    let closedAt = 0;    // when a loss of focus last closed the list

    const isOpen = () => !menu.classList.contains('hidden');

    function read() {
        if (!listed && !reading) {
            failed = false;
            reading = listLibraries()
                .then((names) => { listed = names; }, () => { failed = true; })
                .finally(() => { reading = null; draw(); });
            draw();
        }
        return reading || Promise.resolve();
    }

    function draw() {
        list.textContent = '';
        rows = [];
        for (const each of [...(listed || []), ...(can('admin') ? [null] : [])]) {
            const li = buildElement('li', {
                id: 'chrome-library-' + rows.length,
                className: each === null ? 'chrome-pill-option chrome-pill-new' : 'chrome-pill-option',
                text: each === null ? NEW_LIBRARY : each,
            });
            li.setAttribute('role', 'option');
            li.setAttribute('aria-selected', String(each !== null && each === here));
            li.addEventListener('mousedown', (e) => e.preventDefault());   // keep the focus in the list
            li.addEventListener('click', () => choose(each));
            list.append(li);
            rows.push({ name: each, li });
        }
        note.textContent = reading ? 'Reading the libraries...' : failed ? 'Could not list the libraries.' : '';
        retry.classList.toggle('hidden', !failed);
        if (isOpen()) setActive(moved ? active : rows.findIndex((row) => row.name === here));
    }
    // What the person may do is read once the page is up (me.js): New library comes or goes with it.
    doc.addEventListener('tagpup:me', () => { if (isOpen()) draw(); });

    function move(index) {
        moved = true;
        setActive(index);
    }

    function setActive(index) {
        if (!rows.length) return;
        active = Math.max(0, Math.min(rows.length - 1, index));
        rows.forEach((row, i) => row.li.classList.toggle('active', i === active));
        list.setAttribute('aria-activedescendant', rows[active].li.id);
        rows[active].li.scrollIntoView({ block: 'nearest' });
    }

    function open() {
        if (isOpen()) return;
        menu.classList.remove('hidden');
        button.setAttribute('aria-expanded', 'true');
        moved = false;
        read();
        draw();
        list.focus();
        doc.addEventListener('mousedown', outside, true);
    }

    function close(giveFocusBack = true) {
        if (!isOpen()) return;
        menu.classList.add('hidden');
        button.setAttribute('aria-expanded', 'false');
        list.removeAttribute('aria-activedescendant');
        doc.removeEventListener('mousedown', outside, true);
        if (giveFocusBack) button.focus();
    }

    function outside(event) {
        if (!root.contains(event.target)) close(false);
    }

    function choose(chosen) {
        close();
        if (chosen === null || chosen !== here) leaveFor(chosen);   // null: New library...
    }

    function leaveFor(library) {
        if (library !== null) {
            leave((gone) => {
                gone();
                goToLibrary(library);
            });
            return;
        }
        leave((gone) => newLibrary(gone));
    }

    function typeAhead(char) {
        const now = Date.now();
        typed = (now - typedAt > 700 ? '' : typed) + char.toLowerCase();
        typedAt = now;
        const from = typed.length === 1 ? active + 1 : active;   // one letter repeated walks on; a word stays
        for (let n = 0; n < rows.length; n++) {
            const i = (from + n) % rows.length;
            if (rows[i].li.textContent.toLowerCase().startsWith(typed)) return move(i);
        }
    }

    const letter = (e) => e.key.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey;
    // A button that does not take focus on a press (Safari, Firefox on a Mac) leaves it in the list, which then closes on
    // the press itself; the click that ends the same gesture would open it again.
    button.addEventListener('click', () => {
        if (isOpen()) close();
        else if (Date.now() - closedAt > 300) open();
    });
    button.addEventListener('keydown', (e) => {
        if (!['ArrowDown', 'ArrowUp', 'Enter', ' '].includes(e.key) && !letter(e)) return;
        e.preventDefault();
        open();
        if (letter(e) && e.key !== ' ') typeAhead(e.key);
    });
    list.addEventListener('keydown', (e) => {
        const key = e.key;
        if (key === 'ArrowDown') move(active + 1);
        else if (key === 'ArrowUp') move(active - 1);
        else if (key === 'Home') move(0);
        else if (key === 'End') move(rows.length - 1);
        else if (key === 'Enter' || key === ' ') choose(rows[active].name);
        else if (key === 'Escape') { e.stopPropagation(); close(); }
        else if (key === 'Tab' && !e.shiftKey && !retry.classList.contains('hidden')) retry.focus();
        else if (key === 'Tab') return close(false);
        else if (letter(e)) typeAhead(key);
        else return;
        e.preventDefault();
    });
    menu.addEventListener('focusout', (e) => {
        if (e.relatedTarget && root.contains(e.relatedTarget)) return;
        if (isOpen()) closedAt = Date.now();
        close(false);
    });
    retry.addEventListener('mousedown', (e) => e.preventDefault());
    retry.addEventListener('click', () => { list.focus(); read(); });
    retry.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') { e.stopPropagation(); close(); }
    });

    // A page whose address names no library goes to the one this browser opened last, while it is still listed, with the
    // view its hash names (the rail's On This Day from Status, which names no library); otherwise the list opens, asking for one.
    if (!here) read().then(() => {
        const remembered = listed ? rememberedAndListed(listed) : '';
        if (remembered) goToLibrary(remembered);
        else open();
    });
    return root;
}
