// The server (/api/activity/server): its background tasks, on Now, and its models, on Resources' tile of the graphics
// card, with Unload models now; its version is home.js's.
import { api } from './common/api.js';
import { buildElement } from './common/dom.js';
import { state } from './state.js';
import { answerOf, askAgain } from './common/poll.js';
import { fill } from './view.js';

/** Read how the server is, and show it. */
export function loadServer() {
    return answerOf(api.site.json('/api/activity/server')).then(data => {
        if (!data || data.success === false) return data;
        state.server = data;
        renderServer();
        return data;
    });
}

function fact(label, ...value) {
    return buildElement('div', { className: 'fact' }, [buildElement('span', { className: 'label', text: label }), ...value]);
}

/** Unload models now: the server lets every model go and gives up the graphics card, unless
 *  a run (Suggest, or the startup warm-up) holds them, and says which in a sentence. Shown beside the button. */
export function unloadModels() {
    if (state.unloading) return Promise.resolve(null);
    state.unloading = true;
    state.unloaded = { text: 'Unloading...', ok: true };
    renderServer();
    return api.site.json('/api/activity/models/unload', { method: 'POST' }).then(answer => {
        const text = (answer && (answer.message || answer.error)) || 'Could not unload them.';
        state.unloaded = { text, ok: !!(answer && answer.success) };
    }).catch(err => {
        state.unloaded = { text: `Could not unload them: ${err.message || err}`, ok: false };
    }).then(() => {
        state.unloading = false;
        return Promise.all([askAgain('server'), askAgain('resources')]);   // what is loaded, and whose the card is
    }).then(() => { renderServer(); });
}

/** What is loaded, and Unload models now, which keeps the keyboard's focus as it is drawn again. */
function renderModels(models) {
    const focused = document.activeElement && document.activeElement.id === 'unload-models';
    const button = buildElement('button', { className: 'btn', attrs: { type: 'button' }, id: 'unload-models',
                                            text: 'Unload models now' });
    button.disabled = !models.loaded.length;   // not while it unloads (unloadModels sends one): disabled, it would lose the focus
    button.addEventListener('click', unloadModels);
    const said = state.unloaded;
    fill(document.getElementById('resources-models'), buildElement('p', { className: 'detail', text: models.text }), button,
         said ? buildElement('p', { className: said.ok ? 'detail' : 'error', id: 'unload-models-said', attrs: { role: 'status' },
                                    text: said.text }) : null);
    if (focused) button.focus();
}

/** Show what state.server holds. */
export function renderServer() {
    const data = state.server;
    if (!data) return;
    fill(document.getElementById('server-body'), buildElement('div', { className: 'card' }, [
        fact('Background', buildElement('span', { text: (data.background || []).join(', ') || 'none' }))]));
    if (data.models) renderModels(data.models);
}
