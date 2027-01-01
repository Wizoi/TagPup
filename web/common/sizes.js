// How every page says a number of bytes, so one file reads the same wherever it is said: units of 1,024, as Windows
// Explorer and the server's own "MB" sentences count them.

/** "999 bytes", "820 KB", "3.4 MB", "1.2 GB": one decimal under 100 of a unit; "" for a size not read. */
export function sizeSaid(bytes) {
    if (!Number.isFinite(bytes) || bytes < 0) return '';
    const units = ['bytes', 'KB', 'MB', 'GB', 'TB'];
    let at = 0;
    let shown = bytes;
    while (shown >= 1024 && at < units.length - 1) { shown /= 1024; at += 1; }
    return `${at === 0 || shown >= 100 ? Math.round(shown) : shown.toFixed(1)} ${units[at]}`;
}
