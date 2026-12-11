/**
 * "Which one?": the question a page asks when a name is two people's.
 *
 * Typing "Sam" where a Sam under Friends and a Sam under Pets both exist cannot be answered by the page, and must not be
 * answered by the first in the list. The people are offered by name with the full tag beside each, and the answer is the
 * person chosen -- an object with the id -- or null when the question is declined (Cancel, Escape).
 *
 * It is one of the page's questions (web/common/dialog.js askOwner, its list of people the question's field), so it takes
 * their one slot: asking again while it is open gets the same answer as the first, and any other question -- about other
 * people, or a page's confirm -- answers it null and is asked in its place (#4140).
 */
import { askOwner } from './dialog.js';
import { buildElement } from './dom.js';
import { personTitle } from './vocabulary.js';

// The answer of a question asked, by the question's Promise: the same question asked again is answered from the list shown,
// the first asker's, never from a list built for the second and not shown.
const chosenFrom = new WeakMap();

/**
 * Ask which of `people` is meant. Resolves to the person chosen, or null. `title` and `about` are the question's words.
 */
export function choosePerson(people, { title = 'Which person?', about = '' } = {}) {
    const list = Array.isArray(people) ? people : [];
    const options = buildElement('div', { className: 'person-choice-options', attrs: { role: 'radiogroup', 'aria-label': title } },
        list.map((person, index) => buildElement('label', {
            className: 'person-choice-option', title: personTitle(person), data: { personId: person.id },
        }, [
            buildElement('input', { attrs: { type: 'radio', name: 'person-choice', value: String(index), checked: index === 0 } }),
            buildElement('span', { className: 'person-choice-label', text: String(person.name ?? '') }),
            buildElement('span', { className: 'person-choice-tag', text: person.tag ? ` ${personTitle(person)}` : '' }),
        ])));
    const asked = askOwner({
        className: 'person-choice', title, text: about, field: options,
        key: JSON.stringify(['person', list.map(person => person.id)]),
        choices: [['cancel', 'Cancel'], ['choose', 'Choose']], primary: 'choose', cancel: 'cancel',
    });
    if (!chosenFrom.has(asked)) {
        chosenFrom.set(asked, asked.then((answer) => {
            const picked = answer === 'choose' ? options.querySelector('input:checked') : null;
            return picked ? list[Number(picked.value)] || null : null;
        }));
    }
    return chosenFrom.get(asked);
}
