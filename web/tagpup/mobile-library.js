/**
 * The phone's library pill and list of libraries (docs/plans/workbench-first-slice.md, S6). The pill is the top bar's
 * title: the library this page works in, and a tap opens the list as a screen, a step of history (openScreen), so Back
 * closes it and rapid taps open it once and read it once. It offers no New library: making one needs a folder of the PC.
 *
 * The list: one big button each. The one open goes back to it; another opens the phone's page
 * on that library, a page of its own (goToLibrary), as the desktop page does: nothing of this library is carried
 * over or has to be reset. A page whose URL names no library goes to the one this browser opened last, while the
 * server still lists it (rememberedAndListed), and otherwise shows the list.
 *
 * The list is asked for each time the screen is shown, so a library made on the PC appears without a reload; a reply
 * to an older ask is dropped, so a slow first reply cannot draw over a newer one.
 */
import { buildElement, replaceContent } from './common/dom.js';
import { goToLibrary, listLibraries, rememberedAndListed } from './common/library.js';
import { state } from './mobile-state.js';
import { openScreen, stillShown, upAScreen } from './mobile-screens.js';
import { askNewest } from './common/newest-ask.js';

function libraryChoice(name) {
    const current = name === state.library;
    const choice = buildElement('button', {
        className: current ? 'library-choice current' : 'library-choice',
        text: name,
        attrs: { type: 'button', 'aria-current': current ? 'page' : null },
    });
    choice.addEventListener('click', () => (current ? upAScreen() : goToLibrary(name)));
    return choice;
}

/** Ask for the libraries and show them, or say the read failed with Try again. */
export function showLibraries() {
    const list = document.getElementById('library-list');
    const problem = document.getElementById('library-problem');
    problem.classList.add('hidden');
    askNewest(state.libraries, listLibraries(), (names) => {
        const remembered = state.library ? '' : rememberedAndListed(names);
        if (remembered) {
            goToLibrary(remembered);
            return;
        }
        replaceContent(list, ...names.map(libraryChoice));
    }, () => {
        replaceContent(list);
        problem.classList.remove('hidden');
    }, stillShown());
}

/** The pill for the screen shown: the library's name (another library is another page), turned up over the list. */
export function drawPill() {
    const pill = document.getElementById('bar-library');
    const name = state.library || 'Choose a library';
    document.getElementById('bar-library-name').textContent = name;
    pill.setAttribute('aria-label', 'Library: ' + name);
    pill.setAttribute('aria-expanded', String(state.screen === 'library'));
}

/** The pill opens the list; Try again asks once more. */
export function wireLibraries() {
    document.getElementById('bar-library').addEventListener('click', () => openScreen('library', null));
    document.getElementById('library-retry').addEventListener('click', showLibraries);
}
