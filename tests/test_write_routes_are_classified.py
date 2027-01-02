"""Every route that writes is classified against "Name faces from tags" (docs/INVARIANTS.md; Integration-and-apps review 2026-10-09, C13).

While the naming job writes names the writes its plan would be written over
are answered 409 (tagpup.web.name_faces_routes.GUARDED, and the Faces page's own through faces_page_routes.naming_refusal). The list was
kept by hand, and four routes were missing from it. Now a new POST route fails here until it is guarded, or listed below with the
reason it need not be. The naming apply is itself guarded against the rows it read (journal `expect` on the face's name, tag and
exclusion and on the photo's tags, tagpup.services.faces_from_tags._edits), so a route is safe when it changes none of those, and
none of the faces' vectors or the people the plan read, and writes no photo file the job also writes (the job writes no file).
"""
import inspect
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import web_client  # noqa: E402

from tagpup.web import name_faces_routes  # noqa: E402

WRITES = {"POST", "PUT", "PATCH", "DELETE"}

#: Write routes that need no refusal while names are given, each with why. Keyed as Flask names the route.
ALLOWED = {
    # The job's own, and its neighbours' controls.
    "/api/name-faces/start": "the job itself; it refuses to start beside another job, and a second click is a 409 naming it",
    "/api/name-faces/confirm": "the job itself",
    "/api/name-faces/cancel": "the job itself",
    "/api/activity/batches/cancel": "stops a batch of photo files after its chunk, with what it wrote applied; writes nothing of its own",
    "/api/folder/suggest-cancel": "stops Suggest, which writes no name, face or tag",
    "/api/folder/index-cancel": "drops folders not started; writes no row",
    "/api/folder/suggest-start": "Suggest writes its own suggestion rows and rows for photos never read, no face name, tag or file; the job refuses to start beside it",
    # Reads asked with a body, or a command to the machine.
    "/api/library/ids": "a read (the ids of a selection), a POST for the size of its body",
    "/api/library/selection/delete-check": "a read: what deleting would take",
    "/api/library/selection/tally": "a read: counts of a selection",
    "/api/taxonomy/delete-check": "a read: what deleting a node would change",
    "/api/activity/jobs/run": "runs a recurring job now; the Activity page names the library in the body, so no route guard sees it: "
                              "the sync job refuses itself while names are given (Runtime.sync, tested in test_name_faces_routes), "
                              "the others (snapshots, prune-journal) change no name, face or tag",
    "/api/activity/models/unload": "frees the models in memory; no data",
    "/api/activity/updates/check": "starts the update check, which writes only the installed copy's own folders; no data",
    "/api/activity/updates/hold": "the installed copy's hold file, never a library: no data",
    "/api/activity/resources/dismiss": "the machine's resource records' dismissed file, never the library: no data",
    "/api/alerts/set": "the home's phone alerts file beside the accounts file, never a library: no data",
    "/api/alerts/remove": "the home's phone alerts file beside the accounts file, never a library: no data",
    "/api/alerts/test": "sends a test phone alert; writes nothing",
    "/api/activity/public-address/close": "the home's public address switch file and its accounts file's sessions, never a library: no data",
    "/api/activity/public-address/open": "the home's public address switch file and an accounts event, never a library: no data",
    "/api/activity/security/set": "the home's security settings file beside the accounts file and an accounts event, never a library: no data",
    "/api/photo/open": "opens the file in the viewer; no data",
    "/api/browse-folder": "opens the folder dialog on this PC (a POST so no page of another site can embed it); no data",
    "/api/photo/open-explorer": "shows the file in Explorer; no data",
    "/api/server/drain": "the update's own; the job is work a drain waits for (lifecycle.long_work)",
    # Writes that touch nothing the plan reads.
    "/api/databases/create": "makes another library",
    "/api/settings": "the library's settings; they apply to the next index or Suggest, not to names already read",
    "/api/deleted/empty": "removes only files in the TagPup bin, no row, name, face or tag",
    "/api/usage": "the home's usage file (tagpup.services.usage), never the library: no face, tag or photo",
    "/api/collections/create": "a person's collection in the home's collections file (tagpup.services.collections), never the library: no face, tag or photo",
    "/api/collections/rename": "a person's collection in the home's collections file (tagpup.services.collections), never the library: no face, tag or photo",
    "/api/collections/delete": "a person's collection in the home's collections file (tagpup.services.collections), never the library: no face, tag or photo",
    "/api/collections/add": "a person's collection in the home's collections file (tagpup.services.collections), never the library: no face, tag or photo",
    "/api/collections/remove": "a person's collection in the home's collections file (tagpup.services.collections), never the library: no face, tag or photo",
    "/api/collections/favorite": "a person's Favorites collection in the home's collections file (tagpup.services.collections), never the library: no face, tag or photo",
    "/api/collections/members": "who a collection is shared with, in the home's collections file (tagpup.services.collections), never the library: no face, tag or photo",
    **{"/api/gather/" + name: "a gathering in the home's gather file and its holding area, never the library: no face, tag or photo" for name in ("create", "decide", "describe", "cancel", "dates", "folder", "sources/add", "sources/remove",
                                     "fetch", "google/session", "onedrive/choose")},
    "/api/albums/publish": "an album in the home's collections file (tagpup.services.albums), never the library: no face, tag or photo",
    "/api/albums/edit": "an album in the home's collections file (tagpup.services.albums), never the library: no face, tag or photo",
    "/api/albums/unpublish": "an album in the home's collections file (tagpup.services.albums), never the library: no face, tag or photo",
    "/api/albums/shelves": "a library's shelves in the home's collections file (tagpup.services.albums), never the library: no face, tag or photo",
    "/api/shares/make": "a public link in the home's collections file (tagpup.services.share_links), never the library: no face, tag or photo",
    "/api/shares/update": "a public link in the home's collections file (tagpup.services.share_links), never the library: no face, tag or photo",
    "/api/shares/revoke": "a public link in the home's collections file (tagpup.services.share_links), never the library: no face, tag or photo",
    "/s/<token>/passcode": "a pass to a public link, kept in the server's memory (tagpup.services.share_links): no library, face, tag or photo",
    "/s/<token>/drop/passcode": "a pass to a drop link, kept in the server's memory (share_links.unlock): no library, face, tag or photo",
    "/s/<token>/drop/guest": "a guest of a gathering in the home's gather file (tagpup.services.sources.drop): no library, face, tag or photo",
    "/s/<token>/drop/upload": "an upload begun in the gather file's folder, outside every library: no face, tag or photo",
    "/s/<token>/drop/chunk": "a guest's file into the gathering's holding area (gather_import.take_in), outside every library: no face, tag or photo",
    "/api/drop/make": "a gathering's drop link in the home's gather file (tagpup.services.sources.drop), never the library: no face, tag or photo",
    "/api/drop/close": "a gathering's drop link in the home's gather file (tagpup.services.sources.drop), never the library: no face, tag or photo",
    "/api/drop/reopen": "a gathering's drop link in the home's gather file (tagpup.services.sources.drop), never the library: no face, tag or photo",
    "/api/usage/recording": "a setting of the home's usage file, never the library's",
    "/api/usage/clear": "deletes rows of the home's usage file, never the library's: no face, tag or photo",
    "/api/today/hide": "a setting of the library, what On This Day leaves out; no face, tag or tree is written",
    "/api/today/unhide": "a setting of the library, what On This Day leaves out; no face, tag or tree is written",
    "/api/sync/review/ignore": "marks a folder ignored in the review list; adds no photo (include does, and is guarded)",
    "/api/taxonomy/create": "adds a node to the tree; no face, photo or existing node changes",
    # The accounts (the workbench's Users view): written in the home's accounts file alone.
    "/api/accounts/first-admin": "the home's accounts file (tagpup.services.accounts), never the library: no face, tag or photo",
    "/api/accounts/add": "the home's accounts file (tagpup.services.accounts), never the library: no face, tag or photo",
    "/api/accounts/email": "the home's accounts file (tagpup.services.accounts), never the library: no face, tag or photo",
    "/api/accounts/sign-in-providers": "the home's sign-in providers file beside the accounts file: no face, tag or photo",
    "/api/accounts/sign-in-providers/remove": "the home's sign-in providers file beside the accounts file: no face, tag or photo",
    "/api/connected/start": "a connection begun, kept in this process (tagpup.services.connected_accounts): no face, tag or photo",
    "/api/connected/sign-in-again": "a connection begun again, kept in this process: no face, tag or photo",
    "/api/connected/remove": "a connected account in the home's gather file, revoked at the service: no face, tag or photo",
    "/api/connected/clients": "the home's sign-in providers file beside the accounts file (tagpup.services.oauth_clients): no face, tag or photo",
    "/api/connected/clients/remove": "the home's sign-in providers file beside the accounts file: no face, tag or photo",
    "/api/accounts/invite": "the home's accounts file (tagpup.services.accounts), never the library: no face, tag or photo",
    "/api/accounts/grant": "the home's accounts file (tagpup.services.accounts), never the library: no face, tag or photo",
    "/api/accounts/may-share": "the home's accounts file (tagpup.services.accounts), never the library: no face, tag or photo",
    "/api/accounts/admin": "the home's accounts file (tagpup.services.accounts), never the library: no face, tag or photo",
    "/api/accounts/disable": "the home's accounts file (tagpup.services.accounts), never the library: no face, tag or photo",
    "/api/accounts/enable": "the home's accounts file (tagpup.services.accounts), never the library: no face, tag or photo",
    "/api/accounts/let-in": "the home's accounts file (tagpup.services.accounts), never the library: no face, tag or photo",
    "/api/accounts/remove-request": "the home's accounts file (tagpup.services.accounts), never the library: no face, tag or photo",
    "/api/accounts/turn-away-waiting": "the home's accounts file (tagpup.services.accounts), never the library: no face, tag or photo",
    "/api/accounts/sign-out-everywhere": "the home's accounts file (tagpup.services.accounts), never the library: no face, tag or photo",
    "/api/accounts/sessions/end": "the home's accounts file (tagpup.services.accounts), never the library: no face, tag or photo",
    "/api/accounts/passkeys/remove": "the home's accounts file (tagpup.services.accounts), never the library: no face, tag or photo",
    # Decided from the code: not guarded (a folder's Time Shift is op shift of /api/library/bulk-edit, guarded whole).
    "/api/folder/rename-photos": "renames files and re-points the photo row by id; faces, tags and vectors follow the photo id, "
                                 "which the plan and the apply are keyed by",
    "/api/photo/smart-rename": "one photo's Smart Rename (photos.smart_rename_one): rename-photos' renaming for a batch of one",
    "/api/clip/convert": "converts one clip's file into an MP4 (tagpup.services.convert, a batch of one): its row moved by "
                         "id, the tags, title and kept name it held carried; the same pictures, as a rotate's are",
    "/api/clip/playable-copy": "makes an H.264 copy of a clip into the library's cache (tagpup.services.photos."
                               "playable_copy), never a photo file, row, face or tag: what the apply reads is unchanged",
    "/api/photo/rotate": "turns the file's Orientation (a TIFF's boxes too) and drops the photo's vectors; no name, tag or "
                         "exclusion, which are the columns the apply expects; a name decided from the vectors stays true of the same pixels",
}


def rule_of(rule):
    """The route as `GUARDED` and `ALLOWED` key it: from "/api/", without the library the URL names; a route outside
    /api/ (a public link's, /s/) as it is."""
    at = rule.find("/api/")
    return rule[at:] if at >= 0 else rule


def refuses_in_the_route(view):
    return "naming_refusal" in inspect.getsource(view)


class EveryWriteRouteIsClassified(unittest.TestCase):
    def routes(self):
        found = {}
        app, _home = web_client.app_for(self)
        for rule in app.url_map.iter_rules():
            if not rule.methods & WRITES:
                continue
            blueprint = rule.endpoint.split(".")[0]
            before = {each.__name__ for each in app.before_request_funcs.get(blueprint, [])}
            guarded = ("refuse_face_writes_while_naming" in before or refuses_in_the_route(app.view_functions[rule.endpoint]))
            found.setdefault(rule_of(rule.rule), set()).add(guarded)
        return found

    def test_each_is_guarded_while_names_are_given_or_listed_with_a_reason(self):
        found = self.routes()
        unclassified = sorted(rule for rule, guarded in found.items()
                              if rule not in name_faces_routes.GUARDED and rule not in ALLOWED and guarded != {True})
        self.assertEqual([], unclassified, "add each to name_faces_routes.GUARDED, or to ALLOWED here with the reason it is safe")

    def test_the_lists_hold_no_route_that_is_gone_and_no_route_twice(self):
        found = self.routes()
        self.assertEqual([], sorted(set(ALLOWED) - set(found)), "allowed, but no such route")
        self.assertEqual([], sorted(name_faces_routes.GUARDED - set(found)), "guarded, but no such route")
        self.assertEqual([], sorted(set(ALLOWED) & name_faces_routes.GUARDED), "both guarded and allowed")
        self.assertTrue(all(ALLOWED.values()), "every allowed route has its reason")


if __name__ == "__main__":
    unittest.main()
