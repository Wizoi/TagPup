/**
 * The pages' icons (docs/plans/workbench-first-slice.md, S4): one sprite, web/common/icons/icons.svg, a <symbol> each,
 * drawn in the words' colour by web/common/icons.css. Markup names one as
 * `<svg class="icon" aria-hidden="true"><use href="common/icons/icons.svg#name"/></svg>`; a module builds it here. The
 * address is relative to the page, so each page's server sends it (tagpup.web.libraries.COMMON_FILES), as it sends
 * the page's stylesheets. tests/frontend/icons.test.mjs holds every name used to a symbol, and the pages to no emoji.
 */
const SVG = 'http://www.w3.org/2000/svg';
const SPRITE = 'common/icons/icons.svg';

/** The icon `name` of the sprite, hidden from a screen reader: the words or the title beside it say what it is. */
export function icon(name) {
    const svg = document.createElementNS(SVG, 'svg');
    svg.setAttribute('class', 'icon');
    svg.setAttribute('aria-hidden', 'true');
    svg.setAttribute('focusable', 'false');
    const use = document.createElementNS(SVG, 'use');
    use.setAttribute('href', `${SPRITE}#${name}`);
    svg.append(use);
    return svg;
}

/** `element` holding the icon `name`, a space and `text`, in place of what it held: a button whose words change (a count). */
export function withIcon(element, name, text) {
    element.replaceChildren(icon(name), ` ${text}`);
    return element;
}
