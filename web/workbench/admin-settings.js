/**
 * Settings, a page of Admin (`#admin/settings`; admin.js): how it is set. Its tab: This library (settings.js). `facts`
 * are its card's on the overview, of the reply's `settings`.
 */
import { icon } from './common/icons.js';
import { settingsView } from './settings.js';

export const settingsPage = {
    id: 'settings', title: 'Settings', question: 'How is it set?', mark: () => icon('settings'),
    tabs: [{ id: 'library', text: 'This library', view: settingsView }],
    facts: ({ libraries, recording, fixed }) => [
        ['Libraries', String(libraries)],
        ['What people look at', recording === null ? 'Not known: no library yet' : recording ? 'Recorded' : 'Not recorded'],
        ['Set outside the pages', `${fixed} ${fixed === 1 ? 'value' : 'values'}`],
    ],
};
