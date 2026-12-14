/**
 * The album editor (docs/plans/albums.md, cut 2), `#album=<id>&edit`: the panel of an album's settings beside a live
 * preview of what family see (album-page.js drawAlbum). Title and description checked as typed (validation kinds "album
 * title", "album description"), its shelves, who sees it (Family; Unlisted and Passcode come with cut 4), the switches,
 * the cover and the header chosen with Change from the album's photos (in the album's order: cut 3 orders them best
 * first), the header cropped by dragging a window up or down, and its style. Save draft, Publish, Unpublish: one at a
 * time however fast they are pressed (holdWhileAsked), each sending only what was changed. Publish as album (a
 * collection's, a folder's: collections-page.js, collections-add.js) and the Albums page's New album start here: the
 * album made as the owner's draft (POST /api/albums/edit), then this editor.
 */
import { api, failureSaid } from './common/api.js';
import { buildElement, replaceContent } from './common/dom.js';
import { askOwner, holdWhileAsked } from './common/dialog.js';
import { icon } from './common/icons.js';
import { showHash } from './common/rail.js';
import { ruleProblem } from './common/validate.js';
import { chooseCollection, listPath, readCollections } from './common/collections-calls.js';
import { state } from './state.js';
import { albumHash, albumPath, albumsById, askAlbums, drawAlbum, readAlbums, readMore, sayAlbums, sendAlbums } from './album-page.js';

/** The header's shape on the album's page, wide over shallow, by its style (albums.css). */
const HEADER_SHAPE = Object.freeze({ full: 16 / 5, fade: 16 / 5, color: 16 / 9 });
const STYLES = Object.freeze([['full', 'Full'], ['fade', 'Fade'], ['color', 'Color']]);
const SWITCHES = Object.freeze([['slideshow', 'Slideshow'], ['people', 'People'], ['download', 'Download']]);
/** What a save holds while it is sent: one at a time, whichever of the editor's buttons asked it. */
const SAVING = Object.freeze({ name: 'album save' });

/** Collection `id`'s album made, as its owner's draft when there is none, then its editor; a refusal rejects. */
export const publishAsAlbum = (id) => sendAlbums('edit', { id }).then(() => showHash(albumHash(id, true)));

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

const labelled = (name, ...parts) => buildElement('div', { className: 'album-form-part' }, [buildElement('h2', { text: name }), ...parts]);
const thumbOf = (card) => buildElement('img', { attrs: { alt: '', src: api.image(card.thumb) } });

/** The preview's album: the one open with the settings as edited. */
const previewOf = ({ album, draft }) => ({ ...album, ...draft, people_shown: draft.people, mine: false });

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

/** Which photo of the album for `which` ('cover' or 'header'): its id, or null for Cancel. A page of them at a time. */
function choosePhoto(which) {
    const ids = state.albums.album.days.flatMap(day => day.ids);
    const pick = { id: state.albums.edit.draft[which] };
    const grid = buildElement('div', { className: 'album-choices', attrs: { role: 'listbox', 'aria-label': "The album's photos" } });
    const more = chip('Show more', () => readMore(state.albums.asked).then(draw));
    function draw() {
        replaceContent(grid, ...ids.filter(id => state.albums.cards.has(id)).map(id => {
            const choice = buildElement('button', { className: 'album-choice', attrs: { type: 'button', role: 'option', 'aria-selected': String(id === pick.id) } },
                [thumbOf(state.albums.cards.get(id))]);
            choice.addEventListener('click', () => {
                pick.id = id;
                grid.querySelectorAll('.album-choice').forEach(each => each.setAttribute('aria-selected', String(each === choice)));
            });
            return choice;
        }));
        more.hidden = state.albums.shown >= ids.length;
    }
    draw();
    return askOwner({ title: `Change ${which}`, field: buildElement('div', {}, [grid, more]), key: `album-${which}`, className: 'album-change',
        choices: [['cancel', 'Cancel'], ['use', `Use this ${which}`]], primary: 'use', cancel: 'cancel' })
        .then(choice => (choice === 'use' ? pick.id : null));
}

/** The header photo whole, a window of the header's shape over it, dragged (or moved by the arrows) up and down. */
function cropBox(card, preview) {
    const { draft, changed } = state.albums.edit;
    const shape = HEADER_SHAPE[draft.header_style] || HEADER_SHAPE.full;
    const frame = buildElement('div', { className: 'album-crop-window', attrs: { tabindex: 0, role: 'slider', 'aria-label': 'Header: drag up or down to crop',
        'aria-valuemin': 0, 'aria-valuemax': 100, 'aria-valuenow': draft.header_y } });
    const box = buildElement('div', { className: 'album-crop' }, [thumbOf(card), frame]);
    const room = () => Math.max(0, box.clientHeight - box.clientWidth / shape);
    const place = () => {
        frame.style.height = `${Math.min(box.clientHeight, box.clientWidth / shape)}px`;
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

/** Send `verb` (edit, publish, unpublish) with what was changed: one at a time; Publish opens the album published. */
function save(verb) {
    return holdWhileAsked(SAVING, () => {
        const edit = state.albums.edit;
        const problem = Object.values(edit.problems).find(Boolean);
        if (problem) return sayAlbums(problem, true);
        const body = { id: edit.id };
        if (verb !== 'unpublish') edit.changed.forEach(name => { body[name] = edit.draft[name]; });
        return sendAlbums(verb, body).then(reply => {
            if (state.albums.edit !== edit) return;
            if (verb === 'publish') return showHash(albumHash(edit.id));
            edit.changed.clear();
            edit.album.published = reply.published;
            drawEditor();
            return sayAlbums(verb === 'unpublish' ? 'Unpublished: only you see it now.' : 'Saved.');
        }, err => sayAlbums(failureSaid(err, 'The album could not be saved: the server did not answer.'), true));
    });
}

function drawEditor() {
    const edit = state.albums.edit;
    const { draft, changed, album } = edit;
    const preview = buildElement('div', { className: 'album-preview' });
    const redraw = () => drawAlbum(preview, previewOf(edit), state.albums.cards, { preview: true });
    const set = (name, value, again = false) => {
        draft[name] = value;
        changed.add(name);
        return again ? drawEditor() : redraw();
    };
    const photo = (which) => {
        const card = state.albums.cards.get(draft[which]);
        const moved = album[`${which}_moved`] && !changed.has(which);
        return [which === 'header' && card ? cropBox(card, preview) : card ? thumbOf(card) : icon('photo'),
            chip('Change', () => choosePhoto(which).then(id => id !== null && set(which, id, true))),
            moved ? buildElement('p', { className: 'album-problem', text: `Picked again: the ${which} you chose is no longer in the album.` }) : null];
    };
    const shelves = edit.shelves.map(shelf => chip(shelf.name, (event) => {
        draft.shelves = draft.shelves.includes(shelf.id) ? draft.shelves.filter(id => id !== shelf.id) : [...draft.shelves, shelf.id];
        changed.add('shelves');
        pressed(event.currentTarget, draft.shelves.includes(shelf.id));
    }, { on: draft.shelves.includes(shelf.id) }));
    const button = (text, verb, primary = false) => {
        const made = buildElement('button', { className: primary ? 'today-pill collections-primary' : 'today-pill', text, attrs: { type: 'button', 'data-save': verb } });
        made.addEventListener('click', () => save(verb));
        return made;
    };
    const form = buildElement('div', { className: 'album-form' }, [
        buildElement('h1', { text: album.published ? 'Edit album' : 'Publish as album' }),
        labelled('Title', ...checked('album title', draft.title, value => set('title', value))),
        labelled('Description', ...checked('album description', draft.description, value => set('description', value), true)),
        labelled('Shelves', shelves.length ? buildElement('div', { className: 'album-chips' }, shelves)
            : buildElement('p', { className: 'album-shelf-hint', text: 'No shelves yet: make them with Shelves on the Albums page.' })),
        labelled('Who can see it', buildElement('div', { className: 'album-chips' }, [chip('Family', () => set('visibility', 'family'), { on: true }),
            chip('Unlisted · coming soon', null, { on: false, title: 'Anyone with the link: coming soon' }),
            chip('Passcode · coming soon', null, { on: false, title: 'A link that asks a passcode: coming soon' })])),
        labelled('Show', buildElement('div', { className: 'album-chips' }, SWITCHES.map(([name, words]) => chip(words, (event) => {
            set(name, !draft[name]);
            pressed(event.currentTarget, draft[name]);
        }, { on: draft[name] })))),
        labelled('Cover', ...photo('cover')),
        labelled('Header', ...photo('header')),
        labelled('Header style', buildElement('div', { className: 'album-chips' },
            STYLES.map(([name, words]) => chip(words, () => set('header_style', name, true), { on: draft.header_style === name })))),
        buildElement('div', { className: 'album-editor-foot' }, [
            buildElement('span', { className: 'album-shelf-hint', text: album.published ? 'Published: family see it' : 'Not published yet' }),
            ...(album.published ? [button('Unpublish', 'unpublish'), button('Save changes', 'edit', true)]
                : [button('Save draft', 'edit'), button('Publish', 'publish', true)]),
        ]),
    ]);
    replaceContent(albumsById('album-editor'), buildElement('div', { className: 'album-editor' }, [form,
        buildElement('div', { className: 'album-preview-box' }, [buildElement('p', { className: 'album-shelf-hint', text: 'Preview: what family see' }), preview])]));
    redraw();
    paintSaves();
}

/** The editor of album `id` (the person's own; another's opens as family see it): it, a page of its photos and the shelves read. */
export function openEditor(id) {
    return askAlbums(albumPath(id), (album, asked) => {
        if (!album.mine) return showHash(albumHash(id));
        const draft = { title: album.title, description: album.description, cover: album.cover, header: album.header, header_y: album.header_y,
            header_style: album.header_style, visibility: album.visibility, slideshow: album.slideshow, people: album.people_shown,
            download: album.download, shelves: album.shelves || [] };
        Object.assign(state.albums, { album, shown: 0, cards: new Map(), edit: { id, album, draft, changed: new Set(), problems: {}, shelves: [] } });
        sayAlbums('');
        return Promise.all([readMore(asked), readAlbums('/api/albums').catch(() => ({ shelves: [] }))]).then(([read, list]) => {
            if (!read || asked !== state.albums.asked) return;
            state.albums.edit.shelves = list.shelves;
            drawEditor();
        });
    });
}
