/**
 * People & access, a page of Admin (`#admin/people`; admin.js): who can get in. Its tabs: People (users.js) and Sharing,
 * every public link (links.js). `facts` are its card's on the overview, of the reply's `people`.
 */
import { icon } from './common/icons.js';
import { linksView } from './links.js';
import { usersView } from './users.js';

const signedIn = doors => Object.values(doors).reduce((all, each) => all + each, 0);

export const peoplePage = {
    id: 'people', title: 'People & access', question: 'Who can get in?', mark: () => icon('people'),
    tabs: [{ id: 'people', text: 'People', view: usersView }, { id: 'sharing', text: 'Sharing', view: linksView }],
    facts: ({ people, asking, signed_in: doors, last_failed: refused }) => {
        const off = people.filter(person => person.disabled).length;
        return [
            ['People', `${people.length}${off ? `, ${off} disabled` : ''}`],
            ['Signed in now', String(signedIn(doors))],
            ['Asking to join', String(asking)],
            ['Last failed sign-in', refused ? `${refused.at.replace('T', ' ').replace('Z', ' UTC')}${refused.address ? `, from ${refused.address}` : ''}`
                : 'None'],
        ];
    },
};
