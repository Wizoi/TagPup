/**
 * A browser's own text (its User-Agent, as the session kept it) said as a device: "Chrome on Windows". The text is what
 * the browser said of itself, so it is a help to tell devices apart, never proof of one. Nothing of Admin is in it.
 */

/** In the order asked: Edge, Opera and Samsung's name Chrome too, and Chrome names Safari. */
const BROWSERS = [[/Edg(A|iOS)?\//, 'Edge'], [/OPR\//, 'Opera'], [/SamsungBrowser\//, 'Samsung Internet'],
    [/(Firefox|FxiOS)\//, 'Firefox'], [/(Chrome|CriOS)\//, 'Chrome'], [/Safari\//, 'Safari']];
/** In the order asked: an iPhone names Mac OS, and Android and ChromeOS sit beside Linux. */
const SYSTEMS = [[/iPhone/, 'iPhone'], [/iPad/, 'iPad'], [/Android/, 'Android'], [/Windows/, 'Windows'],
    [/CrOS/, 'ChromeOS'], [/Macintosh/, 'Mac'], [/Linux/, 'Linux']];

const named = (known, text) => (known.find(([pattern]) => pattern.test(text)) || [null, ''])[1];

/** "Chrome on Android"; what is known of it alone; "Unknown device" for a text that names neither, or none. */
export function deviceOf(userAgent) {
    const said = userAgent || '';
    return [named(BROWSERS, said), named(SYSTEMS, said)].filter(Boolean).join(' on ') || 'Unknown device';
}

/** An instant as every page says it, the stored text in UTC ("2026-12-21 07:14 UTC"): a device reads the same on My account and in Admin. */
export function utc(at) {
    return at.replace('T', ' ').replace(/(:\d\d)(:\d\d)?Z$/, '$1 UTC');
}
