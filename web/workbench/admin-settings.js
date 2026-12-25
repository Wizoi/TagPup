/**
 * Settings, a page of Admin (`#admin/settings`; admin.js): how it is set, by scope. Its tabs: This library
 * (settings.js), Everyone (recording.js), and This PC and this browser (settings-here.js), searched together
 * (settings-rows.js). `facts` are its card's on the overview, of the reply's `settings`.
 */
import { icon } from './common/icons.js';
import { everyoneRows, everyoneView } from './recording.js';
import { hereRows, hereView } from './settings-here.js';
import { searched } from './settings-rows.js';
import { libraryRows, readForSearch, settingsView } from './settings.js';

export const settingsPage = {
    id: 'settings', title: 'Settings', question: 'How is it set?', mark: () => icon('settings'),
    tabs: searched([
        { id: 'library', text: 'This library', view: settingsView, rows: libraryRows, read: readForSearch },
        { id: 'home', text: 'Everyone', view: everyoneView, rows: everyoneRows },
        { id: 'pc', text: 'This PC and this browser', view: hereView, rows: hereRows },
    ]),
    facts: ({ libraries, recording, fixed }) => [
        ['Libraries', String(libraries)],
        ['What people look at', recording === null ? 'Not known: no library yet' : recording ? 'Recorded' : 'Not recorded'],
        ['Set outside the pages', `${fixed} ${fixed === 1 ? 'value' : 'values'}`],
    ],
};
