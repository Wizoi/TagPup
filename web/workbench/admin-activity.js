/**
 * Activity, a page of Admin (`#admin/activity`; admin.js): what changed in the library and what is looked at. Its tabs:
 * Changes (history.js, its filters in the address's query) and Looked at (usage.js). `facts` are its card's on the
 * overview, of the reply's `changes`: the newest of every library.
 */
import { icon } from './common/icons.js';
import { changesView } from './history.js';
import { usageView } from './usage.js';

const photos = count => `${count.toLocaleString()} ${count === 1 ? 'photo' : 'photos'}`;

export const activityPage = {
    id: 'activity', part: 'changes', title: 'Activity', question: 'What changed in the libraries?', mark: () => icon('clock'),
    tabs: [{ id: 'changes', text: 'Changes', view: changesView }, { id: 'looked', text: 'Looked at', view: usageView }],
    facts: ({ newest, unread }) => [
        ...(newest.length ? newest.map(change => [`${change.library} #${change.id}`,
            `${change.operation}, ${photos(change.photos)}, ${change.status}, by ${change.actor || 'this PC'}, ${change.created}`])
            : [['Changes', 'None yet']]),
        ...unread.map(({ name, error }) => [name, `Not read: ${error}`]),
    ],
};
