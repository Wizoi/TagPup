// The workbench page (at /<library>/workbench/): Admin, a library's History and Tags, each a view the address's
// hash names (views.js), under the header every desktop page wears. Every request goes through api.js, under the
// library the address names. Wires the page, then starts it last.
import { wireChrome } from './common/chrome.js';
import { wireDialogKeys } from './common/dialog.js';
import { wireRootsBanner } from './common/roots-banner.js';
import { wireMe } from './common/me.js';
import { wireAdmin } from './admin.js';
import { wireHistory } from './history.js';
import { wireSettings } from './settings.js';
import { beforeLeaving, showView, wireViews } from './views.js';

document.addEventListener('DOMContentLoaded', () => {
    // The header: the mark, the page's name, the library pill, the running job; and the banner of the other pages.
    const leave = wireChrome({ page: 'workbench', beforeLeaving });
    wireRootsBanner();
    const heard = wireMe();   // what the person may do here: the rest is not shown, and a view only to whom it is
    // A view's dialogs (Manage folders, the tag tree's delete question) keep the keyboard (dialog.js).
    wireDialogKeys();
    wireViews(leave);
    wireAdmin();
    wireSettings();
    wireHistory();

    heard.then(() => showView());
});
