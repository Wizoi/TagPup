/**
 * Building the page from text, never from markup.
 *
 * What the pages show is the library's: tag names, people's names, captions and
 * paths, most of them written by other programs into the photo files. Put into
 * `innerHTML`, one holding "<" is markup -- an element the page never meant, or a
 * script -- and one holding a quote breaks the attribute it was put in. TagPup's
 * placement question put the typed tag and every tag path it offered into markup
 * that way. So the pages build elements, and text goes in as text:
 *
 *     replaceContent(list, buildElement('span', { className: 'muted', text: 'None' }));
 *     buildElement('label', { className: 'option' }, [
 *         buildElement('input', { attrs: { type: 'radio', name: 'pick', value: tag } }),
 *         buildElement('span', { text: tag }),
 *     ]);
 *
 * tests/frontend/dom-output.test.mjs fails a page module that writes anything but a
 * fixed string into innerHTML, outerHTML or insertAdjacentHTML.
 */

/** A plain click (the main button, no Ctrl, Meta, Shift or Alt) is the page's to handle; any other is the browser's (a new
 * tab or window, a download, from the link's address). */
export function isPlainClick(event) {
    return event.button === 0 && !event.ctrlKey && !event.metaKey && !event.shiftKey && !event.altKey;
}

/**
 * A new `tag` element. `options`: `className`, `id`, `text` (its text), `title`,
 * `style` (the style attribute, as written in markup), `attrs` (attributes by name;
 * true is present and empty, false or null absent) and `data` (data- attributes).
 * `children` are elements or strings; a string goes in as text.
 */
export function buildElement(tag, options = {}, children = []) {
    const { className, id, text, title, style, attrs, data } = options;
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (id) node.id = id;
    if (title !== undefined && title !== null) node.title = String(title);
    if (style) node.setAttribute('style', style);
    for (const [name, value] of Object.entries(attrs || {})) {
        if (value === false || value === null || value === undefined) continue;
        node.setAttribute(name, value === true ? '' : String(value));
    }
    for (const [name, value] of Object.entries(data || {})) node.dataset[name] = String(value);
    if (text !== undefined && text !== null) node.textContent = String(text);
    for (const child of [].concat(children)) {
        if (child !== null && child !== undefined && child !== false) node.append(child);
    }
    return node;
}

/**
 * A new SVG element `tag` (an inline drawing's: svg, path, line, title; web/activity/resources.js), its `attrs` by
 * name (false or null absent) and its `children`, elements or strings, a string as text.
 */
export function buildSvg(tag, attrs = {}, children = []) {
    const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [name, value] of Object.entries(attrs)) {
        if (value !== false && value !== null && value !== undefined) node.setAttribute(name, String(value));
    }
    for (const child of [].concat(children)) {
        if (child !== null && child !== undefined && child !== false) node.append(child);
    }
    return node;
}

/**
 * `text` as the pieces a line is made of, `word` in it (its first) the element `makeAction()` makes: [the words before,
 * the element, the words after]. The element says `word`: an index's Re-examine, on both pages
 * (web/tagpup/suggestions.js, web/faces/indexing.js); every sentence offering it holds the word.
 */
export function withAction(text, word, makeAction) {
    const [before, ...after] = String(text || '').split(word);
    return [before, makeAction(), after.join(word)];
}

/** Show `children` -- elements or strings, a string as text -- in place of what `container` held. */
export function replaceContent(container, ...children) {
    container.replaceChildren(...children.filter(child => child !== null && child !== undefined && child !== false));
    return container;
}
