/**
 * What an undo's answer (/api/history/<id>/undo, apply true; tagpup.web.history_routes) says was done: the one rule both
 * pages read it by, TagPup's Ctrl+Z (web/tagpup/undo.js) and the History page (web/workbench/history.js) (#4217).
 */

/**
 * Why the undo of a change was not made, or null when it was. Made: the server began it (`begun`: the change marked as
 * being undone, even when it stopped part-way and was refused after -- the library's next settle puts the rest back), its
 * answer's `success`, or the files it names as not put back -- the change is undone, those files left as conflicts
 * (file_changes.undo). Not made, the change still applied: the journal's refusal (`refused`: its why_not, a busy
 * library), or the server's error (`error`: a 409 while a root change holds the library, a 500), which names no file
 * (#4061).
 */
export function undoRefusal(answer) {
    if (!answer) return 'the server did not answer';
    if (answer.begun) return null;
    if (answer.refused) return answer.refused;
    return answer.success || (answer.errors || []).length ? null : (answer.error || 'it failed');
}
