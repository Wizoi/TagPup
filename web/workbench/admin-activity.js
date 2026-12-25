/**
 * Activity, a page of Admin (`#admin/activity`; admin.js): what changed in the libraries and what people looked at. Its
 * tabs, over every library or one, each with its filters in the address's query: Changes (history.js) and Looked at
 * (looked.js). `facts` are its card's on the overview, of the reply's `changes`: the newest of every library.
 */
import { icon } from './common/icons.js';
import { changesView } from './history.js';
import { lookedView } from './looked.js';

const photos = count => `${count.toLocaleString()} ${count === 1 ? 'photo' : 'photos'}`;

export const activityPage = {
    id: 'activity', part: 'changes', title: 'Activity', question: 'What changed in the libraries?', mark: () => icon('clock'),
    tabs: [{ id: 'changes', text: 'Changes', view: changesView }, { id: 'looked', text: 'Looked at', view: lookedView }],
    facts: ({ newest, unread }) => [
        ...(newest.length ? newest.map(change => [`${change.library} #${change.id}`,
            `${change.operation}, ${photos(change.photos)}, ${change.status}, by ${change.actor || 'this PC'}, ${change.created}`])
            : [['Changes', 'None yet']]),
        ...unread.map(({ name, error }) => [name, `Not read: ${error}`]),
    ],
};
