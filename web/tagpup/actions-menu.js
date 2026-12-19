// TagPup's page: the Actions menu in a view's header -- Start Photo Analysis, Show in library and Smart Rename,
// each a button whose own module does its work and whose offer is verbs.js's table (Suggest's, suggestions.js).
// This only opens and closes it: its button opens it, and a click on an item (after the item's own work), Escape, a click
// or the focus anywhere else, or Tab out of it closes it. The keys in it: ArrowDown and ArrowUp move between the items
// shown and enabled; the page steps through photos on the arrow keys, so the menu keeps them. Where it opens is
// web/common/popup-place.js's.
import { placeBeside } from './common/popup-place.js';
import { btnViewActions, viewActionsMenu } from './elements.js';

const items = () => [...viewActionsMenu.querySelectorAll('[role="menuitem"]')]
    .filter(item => !item.classList.contains('hidden') && !item.disabled);

const isOpen = () => !viewActionsMenu.classList.contains('hidden');

function onOutside(event) {
    if (viewActionsMenu.contains(event.target) || btnViewActions.contains(event.target)) return;
    closeActions();
}

/** Close the menu; with `returnFocus` its button has the focus again. */
export function closeActions({ returnFocus = false } = {}) {
    if (!isOpen()) return;
    viewActionsMenu.classList.add('hidden');
    btnViewActions.setAttribute('aria-expanded', 'false');
    document.removeEventListener('mousedown', onOutside, true);
    document.removeEventListener('focusin', onOutside, true);
    if (returnFocus) btnViewActions.focus();
}

function openActions() {
    viewActionsMenu.classList.remove('hidden');
    placeBeside(viewActionsMenu, btnViewActions);
    btnViewActions.setAttribute('aria-expanded', 'true');
    document.addEventListener('mousedown', onOutside, true);
    document.addEventListener('focusin', onOutside, true);
    const first = items()[0];
    if (first) first.focus();
}

export function wireActionsMenu() {
    btnViewActions.addEventListener('click', () => (isOpen() ? closeActions({ returnFocus: true }) : openActions()));
    // An item's own listener does its work; the menu closes after it.
    viewActionsMenu.addEventListener('click', (event) => {
        if (event.target.closest('[role="menuitem"]')) closeActions();
    });
    viewActionsMenu.addEventListener('keydown', (event) => {
        if (event.key === 'Escape') {
            event.preventDefault();
            event.stopPropagation();
            closeActions({ returnFocus: true });
        } else if (event.key === 'Tab') {
            closeActions();
        } else if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
            event.preventDefault();
            event.stopPropagation();
            const all = items();
            if (!all.length) return;
            const at = all.indexOf(document.activeElement);
            all[(at + (event.key === 'ArrowDown' ? 1 : -1) + all.length) % all.length].focus();
        }
    });
}
