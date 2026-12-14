/**
 * The album editor (docs/plans/albums.md, cut 2; the mockup's #view=editor), `#albums?album=<id>&edit`: the panel of an
 * album's settings beside a preview of what family see, scaled to fit (album-page.js drawAlbum). In the mockup's order:
 * From (its collection), Title, Cover, Header (a window dragged up or down over it), Header style, Description,
 * Shelves, Who can see it (Family, Unlisted link, Passcode: cut 4), Show on the album (switches). Title and
 * description checked as typed (validation kinds "album title", "album description"), each keystroke changing only the
 * preview's words. Save draft, Publish, Unpublish: one at a time however fast they are pressed (holdWhileAsked), each
 * sending what was changed; a reply settles only what it sent, so an edit typed meanwhile stays to send. Publish as
 * album (a collection's, a folder's: collections-page.js, collections-add.js) and New album open this editor on the
 * collection: the server answers a collection not yet an album with its defaults (`saved: false`), and nothing is
 * written until Save draft or Publish. Picked for you (cut 3): the editor is drawn first, then a cover or header not
 * chosen (and not changed meanwhile) is filled with the server's top suggestion when it arrives (/api/albums/suggest,
 * both in one answer), said under it with its reason; Pick again asks again and fills both; Change
 * lists the album's photos best first, the top SUGGESTED marked with why, or By date. Suggestions that cannot be read
 * leave the editor as it was, saying nothing. Who can see it: Unlisted link or Passcode gives a published album one live
 * link (the server's, made by the save); Passcode shows a passcode field (6 to 64 characters, checked as typed; left
 * empty, the link's own is kept), and once published the link's address with Copy, as the collection Share sheet's.
 * A save that changes who can see it opens the editor again, so the address shown is the server's, keeping what was
 * typed while it was asked (typedMeanwhile); Publish of an Unlisted or Passcode album stays in the editor so, showing
 * the new link.
 */
import { api, failureSaid } from './common/api.js';
import { buildElement, replaceContent } from './common/dom.js';
import { askOwner, holdWhileAsked } from './common/dialog.js';
import { icon } from './common/icons.js';
import { showHash } from './common/rail.js';
import { ruleProblem } from './common/validate.js';
import { chooseCollection, listPath, readCards, readCollections } from './common/collections-calls.js';
import { state } from './state.js';
import { countSaid } from './format.js';
import { albumHash, albumPath, albumsById, askAlbums, drawAlbum, readAlbums, readMore, sayAlbums, sendAlbums } from './album-page.js';

const STYLES = Object.freeze([['full', 'Full'], ['fade', 'Fade'], ['color', 'Color']]);
const SWITCHES = Object.freeze([['slideshow', 'Slideshow', () => icon('play')], ['people', 'People', () => icon('people')],
    ['download', 'Download', () => icon('download')]]);
const SEEN_BY = Object.freeze([
    ['family', 'Family', 'Everyone signed in to this library. Not listed anywhere else, never searchable.'],
    ['unlisted', 'Unlisted link', 'Anyone with the link sees this album only, never who is in it.'],
    ['passcode', 'Passcode', 'The link asks for a passcode first.'],
]);
/** The width the preview draws the album at, then scaled to the room it has (as the mockup's preview). */
const PREVIEW_WIDTH = 1140;
/** What a save holds while it is sent: one at a time, whichever of the editor's buttons asked it. */
const SAVING = Object.freeze({ name: 'album save' });
/** What Pick again holds while it asks: one at a time however fast it is pressed. */
const PICKING = Object.freeze({ name: 'album pick again' });
/** How many of the best first are marked Suggested in Change. */
const SUGGESTED = 3;
const WHICH = Object.freeze(['cover', 'header']);
const suggestPath = (id) => `/api/albums/suggest?id=${encodeURIComponent(id)}`;
/** A passcode's length, as the server takes one (share_links.PASSCODE_LENGTH). */
const PASSCODE_LENGTH = Object.freeze([6, 64]);
const PASSCODE_SAID = `A passcode is ${PASSCODE_LENGTH[0]} to ${PASSCODE_LENGTH[1]} characters.`;

/** Collection `id`'s album editor, on its album or, for a collection not yet one, its defaults: nothing written. */
export const publishAsAlbum = (id) => Promise.resolve(showHash(albumHash(id, true)));

/** New album: which of the person's collections, then its editor. */
export function newAlbum() {
    return readCollections(listPath())
        .then(reply => chooseCollection(reply.collections.filter(kept => !kept.favorites), 'Publish which collection as an album?'))
        .then(kept => kept && kept !== 'new' && publishAsAlbum(kept.id))
        .catch(err => sayAlbums(failureSaid(err, 'The album could not be made.'), true));
}

const pressed = (button, on) => button.setAttribute('aria-pressed', String(Boolean(on)));

function chip(text, act, { on = null, title = text } = {}) {
    const made = buildElement('button', { className: 'today-chip', text, title, attrs: { type: 'button' } });
    if (on !== null) pressed(made, on);
    made.disabled = !act;
    if (act) made.addEventListener('click', act);
    return made;
}

const labelled = (name, hint, ...parts) => buildElement('div', { className: 'album-form-part' }, [
    buildElement('h2', {}, [name, hint ? buildElement('small', { text: hint }) : null]), ...parts]);
const thumbOf = (card) => buildElement('img', { attrs: { alt: '', src: api.image(card.thumb) } });

/** The preview's album: the one open with the settings as edited; its People are the album's list, shown by the switch. */
const previewOf = ({ album, draft }) => ({ ...album, ...draft, people: album.people, people_shown: draft.people, mine: false });

/** A field checked as typed as `kind`, its problem said under it and kept (`problems`) for Save and Publish. */
function checked(kind, value, change, long = false) {
    const box = buildElement(long ? 'textarea' : 'input', { className: 'album-field', attrs: long ? { rows: 4 } : { type: 'text' } });
    box.value = value || '';
    const said = buildElement('p', { className: 'album-problem', attrs: { role: 'status' } });
    box.addEventListener('input', () => {
        const problem = ruleProblem(kind, box.value.trim());
        state.albums.edit.problems[kind] = problem;
        said.textContent = problem || '';
        box.setAttribute('aria-invalid', problem ? 'true' : 'false');
        change(box.value);
        paintSaves();
    });
    return [box, said];
}

function paintSaves() {
    const held = Object.values(state.albums.edit.problems).some(Boolean);
    albumsById('album-editor').querySelectorAll('[data-save]').forEach(button => { button.disabled = held; });
}

/**
 * Ask the server's suggestions for the cover and the header (Picked for you), and read the cards of those not read yet:
 * `edit.picks` {cover, header} each [{id, reason}] best first. Resolves false, keeping what was, when they cannot be read.
 */
function readPicks(edit) {
    return readAlbums(suggestPath(edit.id)).then(reply => {
        const wanted = [...new Set(WHICH.flatMap(which => reply[which].map(pick => pick.id)))].filter(id => !state.albums.cards.has(id));
        return (wanted.length ? readCards(wanted) : Promise.resolve({ cards: [] })).then(read => {
            if (state.albums.edit !== edit) return false;
            read.cards.forEach(card => state.albums.cards.set(card.id, card));
            WHICH.forEach(which => { edit.picks[which] = reply[which]; });
            return true;
        });
    }).catch(() => false);
}

/** Fill `whiches` with their top suggestion, to be saved as chosen, and say so under each ("Picked for you"). */
function fillPicks(edit, whiches) {
    whiches.forEach(which => {
        const best = edit.picks[which][0];
        if (!best) return;
        edit.draft[which] = best.id;
        edit.changed.add(which);
        edit.pickedFor[which] = best;
    });
}

/** Pick again: both asked again and filled, one ask at a time. */
const pickAgain = () => holdWhileAsked(PICKING, () => {
    const edit = state.albums.edit;
    return readPicks(edit).then(read => {
        if (!read || state.albums.edit !== edit) return;
        fillPicks(edit, WHICH);
        drawEditor();
    });
});

/** Which photo of the album for `which` ('cover' or 'header'): its id, or null for Cancel. Best first (the top SUGGESTED
 * marked with why) or By date, a page of them at a time. */
function choosePhoto(which) {
    const byDate = state.albums.album.days.flatMap(day => day.ids);
    const picks = state.albums.edit.picks[which];
    const reasons = new Map(picks.map((each, n) => [each.id, n < SUGGESTED ? each.reason : null]));
    const best = [...new Set([...picks.map(each => each.id), ...byDate])];
    const pick = { id: state.albums.edit.draft[which], dated: !picks.length };
    const grid = buildElement('div', { className: 'album-choices', attrs: { role: 'listbox', 'aria-label': "The album's photos" } });
    const more = chip('Show more', () => readMore(state.albums.asked).then(draw));
    const order = buildElement('div', { className: 'album-chips' }, [['Best first', false], ['By date', true]].map(([words, dated]) =>
        chip(words, picks.length ? (event) => {
            pick.dated = dated;
            order.querySelectorAll('button').forEach(each => pressed(each, each === event.currentTarget));
            draw();
        } : null, { on: pick.dated === dated })));
    function draw() {
        const ids = pick.dated ? byDate : best;
        replaceContent(grid, ...ids.filter(id => state.albums.cards.has(id)).map(id => {
            const why = pick.dated ? undefined : reasons.get(id);
            const choice = buildElement('button', { className: 'album-choice', attrs: { type: 'button', role: 'option', 'aria-selected': String(id === pick.id) } },
                [thumbOf(state.albums.cards.get(id)), why !== undefined && why !== null ? buildElement('span', { className: 'album-suggested', text: 'Suggested' }) : null,
                    why ? buildElement('small', { className: 'album-why', text: why }) : null]);
            choice.addEventListener('click', () => {
                pick.id = id;
                grid.querySelectorAll('.album-choice').forEach(each => each.setAttribute('aria-selected', String(each === choice)));
            });
            return choice;
        }));
        more.hidden = state.albums.shown >= byDate.length;
    }
    draw();
    return askOwner({ title: `Change ${which}`, field: buildElement('div', {}, [order, grid, more]), key: `album-${which}`, className: 'album-change',
        choices: [['cancel', 'Cancel'], ['use', `Use this ${which}`]], primary: 'use', cancel: 'cancel' })
        .then(choice => (choice === 'use' ? pick.id : null));
}

/**
 * The header photo whole, a window over it dragged (or moved by the arrows) up and down. The window's shape is the
 * preview's header as the stylesheet draws it (albums.css, the one place it is written), measured.
 */
function cropBox(card, preview) {
    const { draft, changed } = state.albums.edit;
    const frame = buildElement('div', { className: 'album-crop-window', attrs: { tabindex: 0, role: 'slider', 'aria-label': 'Header: drag up or down to crop',
        'aria-valuemin': 0, 'aria-valuemax': 100, 'aria-valuenow': draft.header_y } });
    const box = buildElement('div', { className: 'album-crop' }, [thumbOf(card), frame]);
    const shape = () => {
        const shown = preview.querySelector('.album-header-photo');
        return shown && shown.clientHeight ? shown.clientWidth / shown.clientHeight : 0;
    };
    const room = () => (shape() ? Math.max(0, box.clientHeight - box.clientWidth / shape()) : 0);
    const place = () => {
        if (!shape()) return;
        frame.style.height = `${Math.min(box.clientHeight, box.clientWidth / shape())}px`;
        frame.style.top = `${room() * draft.header_y / 100}px`;
    };
    const moveTo = (y) => {
        draft.header_y = Math.round(Math.min(100, Math.max(0, y)));
        changed.add('header_y');
        frame.setAttribute('aria-valuenow', String(draft.header_y));
        place();
        const shown = preview.querySelector('.album-header-img');
        if (shown) shown.style.objectPosition = `50% ${draft.header_y}%`;
    };
    box.querySelector('img').addEventListener('load', place);
    frame.addEventListener('pointerdown', (event) => {
        const start = { y: event.clientY, at: draft.header_y };
        if (frame.setPointerCapture) frame.setPointerCapture(event.pointerId);
        const move = (moved) => { if (room()) moveTo(start.at + ((moved.clientY - start.y) / room()) * 100); };
        const up = () => { frame.removeEventListener('pointermove', move); frame.removeEventListener('pointerup', up); };
        frame.addEventListener('pointermove', move);
        frame.addEventListener('pointerup', up);
    });
    frame.addEventListener('keydown', (event) => {
        const step = { ArrowUp: -5, ArrowDown: 5 }[event.key];
        if (!step) return;
        event.preventDefault();
        moveTo(draft.header_y + step);
    });
    return box;
}

const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

/** What was changed while `sent` was asked -- a name not sent, or sent and changed again since -- and the problems said
 *  meanwhile (none were when it was sent): what openEditor keeps over the album it reads again. */
function typedMeanwhile(edit, sent) {
    const names = [...edit.changed].filter(name => !(name in sent) || !same(edit.draft[name], sent[name]));
    return { draft: Object.fromEntries(names.map(name => [name, edit.draft[name]])), problems: { ...edit.problems } };
}

/**
 * Send `verb` (edit, publish, unpublish) with what was changed (Unpublish sends none, and keeps them to send): one at a
 * time; Publish opens the album published. The reply settles only the names it sent whose values are still as sent, and
 * the album held takes what it saved (a cover chosen is no longer "Picked again"); the form is not drawn again under the
 * caret, only its foot.
 */
function save(verb) {
    return holdWhileAsked(SAVING, () => {
        const edit = state.albums.edit;
        const problem = Object.values(edit.problems).find(Boolean);
        if (problem) return sayAlbums(problem, true);
        const sent = {};
        if (verb !== 'unpublish') edit.changed.forEach(name => { sent[name] = edit.draft[name]; });
        return sendAlbums(verb, { id: edit.id, ...sent }).then(reply => {
            if (state.albums.edit !== edit) return;
            const linked = (sent.visibility ?? edit.album.visibility) !== 'family';
            if (verb === 'publish' && !linked) return showHash(albumHash(edit.id));
            if (verb === 'publish') {
                return openEditor(edit.id, typedMeanwhile(edit, sent)).then(() => sayAlbums('Published. Copy its link to share it.'));
            }
            if (verb === 'unpublish') {
                edit.album.link = null;
                albumsById('album-editor').querySelectorAll('.album-link').forEach(row => row.remove());
            } else if ('visibility' in sent || 'passcode' in sent) {
                return openEditor(edit.id, typedMeanwhile(edit, sent)).then(() => sayAlbums('Saved.'));
            }
            Object.entries(sent).forEach(([name, value]) => { if (same(edit.draft[name], value)) edit.changed.delete(name); });
            ['cover', 'header'].filter(which => which in sent).forEach(which => {
                edit.album[`${which}_moved`] = false;
                albumsById('album-editor').querySelectorAll(`[data-moved="${which}"]`).forEach(note => note.remove());
            });
            Object.assign(edit.album, { published: reply.published, saved: true });
            paintFoot();
            return sayAlbums(verb === 'unpublish' ? 'Unpublished: only you see it now.' : 'Saved.');
        }, err => sayAlbums(failureSaid(err, 'The album could not be saved: the server did not answer.'), true));
    });
}

/** The panel's foot: where the album stands, and its buttons. */
function paintFoot() {
    const { album } = state.albums.edit;
    const button = (text, verb, primary = false) => {
        const made = buildElement('button', { className: primary ? 'today-pill collections-primary' : 'today-pill', text, attrs: { type: 'button', 'data-save': verb } });
        made.addEventListener('click', () => save(verb));
        return made;
    };
    replaceContent(albumsById('album-editor').querySelector('.album-editor-foot'),
        buildElement('span', { className: 'album-shelf-hint', text: album.published ? 'Published: family see it' : album.saved ? 'A draft: only you see it' : 'Not saved yet' }),
        ...(album.published ? [button('Unpublish', 'unpublish'), button('Save changes', 'edit', true)]
            : [button('Save draft', 'edit'), button('Publish', 'publish', true)]));
    paintSaves();
}

/** The preview at PREVIEW_WIDTH, scaled to the room it has. */
function fitPreview() {
    const box = albumsById('album-editor').querySelector('.album-preview');
    if (box && box.clientWidth) box.firstElementChild.style.zoom = String(box.clientWidth / PREVIEW_WIDTH);
}

function drawEditor() {
    const edit = state.albums.edit;
    const { draft, changed, album } = edit;
    const inner = buildElement('div', { className: 'album-preview-inner' });
    const redraw = () => drawAlbum(inner, previewOf(edit), state.albums.cards, { preview: true });
    const set = (name, value, again = false) => {
        draft[name] = value;
        changed.add(name);
        return again ? drawEditor() : redraw();
    };
    // A word typed changes the preview's words alone, never the whole preview.
    const typed = (name, selector) => (value) => {
        draft[name] = value;
        changed.add(name);
        const shown = inner.querySelector(selector);
        shown.textContent = value;
        shown.hidden = !value;
    };
    const photo = (which) => {
        const card = state.albums.cards.get(draft[which]);
        const moved = album[`${which}_moved`] && !changed.has(which);
        const picked = edit.pickedFor[which];
        return [which === 'header' && card ? cropBox(card, inner) : card ? thumbOf(card) : icon('photo'),
            buildElement('div', { className: 'album-chips' }, [chip('Change', () => choosePhoto(which).then(id => id !== null && set(which, id, true))),
                which === 'cover' ? chip('Pick again', pickAgain, { title: 'Pick the cover and the header again from the album' }) : null]),
            picked && picked.id === draft[which] ? buildElement('p', { className: 'album-why', attrs: { 'data-picked': which } },
                [buildElement('b', { text: 'Picked for you' }), picked.reason ? `: ${picked.reason}` : '']) : null,
            moved ? buildElement('p', { className: 'album-problem', text: `Picked again: the ${which} you chose is no longer in the album.`, attrs: { 'data-moved': which } }) : null];
    };
    const shelves = edit.shelves.map(shelf => chip(shelf.name, (event) => {
        draft.shelves = draft.shelves.includes(shelf.id) ? draft.shelves.filter(id => id !== shelf.id) : [...draft.shelves, shelf.id];
        changed.add('shelves');
        pressed(event.currentTarget, draft.shelves.includes(shelf.id));
    }, { on: draft.shelves.includes(shelf.id) }));
    const seenBy = SEEN_BY.map(([value, words, said]) => {
        const radio = buildElement('input', { attrs: { type: 'radio', name: 'album-visibility', value } });
        radio.checked = draft.visibility === value;
        radio.addEventListener('change', () => {
            if (value !== 'passcode') {
                delete edit.problems.passcode;
                delete draft.passcode;
                changed.delete('passcode');
            }
            set('visibility', value, true);
        });
        return buildElement('label', { className: radio.checked ? 'album-seen on' : 'album-seen' }, [radio, buildElement('span', { text: words }), buildElement('small', { text: said })]);
    });
    if (draft.visibility === 'passcode') seenBy.push(...passcodeField(edit));
    const link = linkRow(edit);
    if (link) seenBy.push(link);
    const switches = SWITCHES.map(([name, words, picture]) => {
        const made = buildElement('button', { className: 'album-switch', attrs: { type: 'button', role: 'switch', 'aria-checked': String(Boolean(draft[name])) } },
            [picture(), words, buildElement('span', { className: 'album-switch-knob' })]);
        made.addEventListener('click', () => {
            set(name, !draft[name]);
            made.setAttribute('aria-checked', String(Boolean(draft[name])));
        });
        return made;
    });
    const source = buildElement('div', { className: 'album-source' }, [
        buildElement('div', {}, [`Collection “${album.collection || album.title}”`, buildElement('small', { text: countSaid(album.count) })]),
        chip('Open', () => showHash('#collections'), { title: 'Open Collections, where this collection is' })]);
    const form = buildElement('div', { className: 'album-form' }, [
        buildElement('h1', { text: album.published ? 'Edit album' : 'Publish as album' }),
        buildElement('div', { className: 'album-form-fields' }, [
            labelled('From', album.live ? 'stays live: new photos in its folders appear' : '', source),
            labelled('Title', '', ...checked('album title', draft.title, typed('title', '.album-title'))),
            labelled('Cover', 'on the Albums page', ...photo('cover')),
            labelled('Header', 'drag the window to crop', ...photo('header')),
            labelled('Header style', '', buildElement('div', { className: 'album-chips' },
                STYLES.map(([name, words]) => chip(words, () => set('header_style', name, true), { on: draft.header_style === name })))),
            labelled('Description', 'shown under the header', ...checked('album description', draft.description, typed('description', '.album-description'), true)),
            labelled('Shelves', 'any number', shelves.length ? buildElement('div', { className: 'album-chips' }, shelves)
                : buildElement('p', { className: 'album-shelf-hint', text: 'No shelves yet: make them with Shelves on the Albums page.' })),
            labelled('Who can see it', '', buildElement('div', { className: 'album-seen-by' }, seenBy)),
            labelled('Show on the album', '', buildElement('div', { className: 'album-switches' }, switches)),
        ]),
        buildElement('div', { className: 'album-editor-foot' }),
    ]);
    replaceContent(albumsById('album-editor'), buildElement('div', { className: 'album-editor' }, [form,
        buildElement('div', { className: 'album-preview-box' }, [buildElement('p', { className: 'album-shelf-hint', text: 'Preview: what family see' }),
            buildElement('div', { className: 'album-preview' }, [inner])])]));
    redraw();
    fitPreview();
    paintFoot();
}

/** The passcode field of a Passcode album: checked as typed; empty, the link's own passcode is kept. */
function passcodeField(edit) {
    const box = buildElement('input', { className: 'album-field album-passcode', attrs: {
        type: 'password', autocomplete: 'new-password', maxlength: PASSCODE_LENGTH[1], 'aria-label': 'Passcode',
        placeholder: edit.album.link ? 'Type a new passcode to change it' : `At least ${PASSCODE_LENGTH[0]} characters` } });
    box.value = edit.draft.passcode || '';
    const said = buildElement('p', { className: 'album-problem', attrs: { role: 'status' } });
    box.addEventListener('input', () => {
        const typed = box.value;
        const problem = typed && (typed.length < PASSCODE_LENGTH[0] || typed.length > PASSCODE_LENGTH[1]) ? PASSCODE_SAID : '';
        edit.problems.passcode = problem;
        said.textContent = problem;
        box.setAttribute('aria-invalid', problem ? 'true' : 'false');
        edit.draft.passcode = typed;
        if (typed) edit.changed.add('passcode');
        else edit.changed.delete('passcode');
        paintSaves();
    });
    return [box, said];
}

/**
 * The live link of a published Unlisted or Passcode album, its address with Copy, and when it shows fewer photos than
 * the album how many (the server's `count` of `of`: a link shows only the photos its owner added); none otherwise.
 */
function linkRow(edit) {
    const { album, draft } = edit;
    if (!album.link || !album.published || draft.visibility === 'family') return null;
    const address = album.link.address || album.link.path;
    const field = buildElement('input', { className: 'share-address', attrs: { type: 'text', readonly: true, value: address, 'aria-label': 'The link' } });
    const copy = buildElement('button', { className: 'today-pill collections-primary', text: 'Copy', attrs: { type: 'button' } });
    copy.addEventListener('click', () => {
        field.select();
        const copied = navigator.clipboard && navigator.clipboard.writeText ? navigator.clipboard.writeText(address) : Promise.reject(new Error('none'));
        copied.then(() => sayAlbums('The link is copied.'), () => sayAlbums('Press Ctrl+C to copy the selected link.'));
    });
    return buildElement('div', { className: 'album-link' }, [
        buildElement('div', { className: 'share-address-row' }, [field, copy]),
        album.link.note ? buildElement('p', { className: 'album-shelf-hint', text: album.link.note }) : null,
        album.link.count < album.link.of ? buildElement('p', { className: 'album-shelf-hint album-link-fewer',
            text: `The link shows ${album.link.count.toLocaleString()} of ${album.link.of.toLocaleString()}: only photos you added. Add one again to put it on the link.` }) : null]);
}

/** The editor drawn again, a title or description being typed keeping its place (the picks arriving mid-word). */
function redrawKeepingTyping() {
    const fields = () => [...albumsById('album-editor').querySelectorAll('.album-field')];
    const typing = fields().indexOf(document.activeElement);
    const at = typing >= 0 ? [document.activeElement.selectionStart, document.activeElement.selectionEnd] : null;
    drawEditor();
    if (typing < 0) return;
    const field = fields()[typing];
    field.focus();
    field.setSelectionRange(...at);
}

/** The editor of album `id` (the person's own; another's opens as family see it): it, a page of its photos and the shelves read. */
export function openEditor(id, kept = { draft: {}, problems: {} }) {
    return askAlbums(albumPath(id), (album, asked) => {
        if (!album.mine) return showHash(albumHash(id));
        const draft = { title: album.title, description: album.description, cover: album.cover, header: album.header, header_y: album.header_y,
            header_style: album.header_style, visibility: album.visibility, slideshow: album.slideshow, people: album.people_shown,
            download: album.download, shelves: album.shelves || [], ...kept.draft };
        const edit = { id, album, draft, changed: new Set(Object.keys(kept.draft)), problems: { ...kept.problems }, shelves: [],
            picks: { cover: [], header: [] }, pickedFor: {} };
        Object.assign(state.albums, { album, shown: 0, cards: new Map(), edit });
        sayAlbums('');
        // The picks are asked beside the rest but never waited on: the editor is drawn first, and filled when they arrive.
        const picks = readPicks(edit);
        return Promise.all([readMore(asked), readAlbums('/api/albums').catch(() => ({ shelves: [] }))]).then(([read, list]) => {
            if (!read || asked !== state.albums.asked) return;
            edit.shelves = list.shelves;
            drawEditor();
            picks.then(picked => {
                if (!picked || state.albums.edit !== edit) return;
                const unchosen = WHICH.filter(which => (!album[`${which}_chosen`] || album[`${which}_moved`]) && !edit.changed.has(which));
                if (!unchosen.length) return;
                fillPicks(edit, unchosen);
                redrawKeepingTyping();
            });
        });
    });
}

/** The preview scaled again when the window changes size. */
export const wireAlbumEditor = () => window.addEventListener('resize', () => { if (state.albums.edit) fitPreview(); });
