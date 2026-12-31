"""A gathering's sources fetched into the holding area (docs/plans/event-gathering.md, F5): a Picker session's media
items, a OneDrive folder's children or its Camera Roll's taken in the window (a folder's too on an event's gathering:
_Run._near). Run by the fetch job (tagpup.jobs.gather_fetch),
never on a request's thread.

Each item: asked `seen` first (its remote id sent to the library before, or held by an open gathering: not
downloaded, counted in the source's cursor by who holds it, `held`), else taken in
(gather_import.take_in), then arrived (`arrive`): its time taken read from the held file -- the file's own Date Taken,
read in the gathering's zone, wins; the service's only where the file holds none -- its picture decoded, the library
asked for the same picture (gather_duplicates.in_library) and the candidate settled (gather_duplicates.settle, its
`picture_of` decoding from holding). The file's own date wins so that every source dates one photo alike: Google's
createTime of a photo whose Exif holds no zone is Google's guess of it, hours from the same file's date read in the
gathering's zone, and F3 stacks a near copy only within 5 s.

A guest's drop (tagpup.services.sources.drop) is taken in and settled on the fetch job's thread (tagpup.jobs.gather_fetch:
the drop asks its `settle` once a file is whole), never in the request: each settle and fetch of a gathering first takes
in its whole uploads (drop.take_in_whole), and the server's start asks a settle of each gathering holding one
(`left_unsettled`): an upload left whole by a drain or a crash is taken in on the next pass. A drop-only gathering is
never fetched. A held file's name is its hash, so it is read as the kind its candidate keeps.

Which sources give a compressed copy the original's taken_at: a Picker "storage saver" photo and a Picker video
(re-encoded, kept in its Exif and QuickTime date), and a OneDrive file (as uploaded). A messenger's copy (sent through a chat app, then dropped) has its Exif stripped: no taken_at,
never stacked, found again only by its same bytes.

How it fails. Stopped (an update's drain, the server closed) or killed between items: each source's cursor (its row of
source_cursors) keeps the page under way, so Fetch again lists that page again and skips what it took in by `seen`.
Killed between an arrival and its settle, or between a drop and
its: the candidate is pending with no signature, and the next settle of the gathering settles it (`_settled`:
a fetch's first step, the next drop's, the server's start: `left_unsettled`); stopped (a drain), a settle stops
between candidates. A Finish lets go of the held files of a settle's candidates only once the read of each under way
has ended (holding.reading): one let go is not settled. A source removed
meanwhile, or removed and added again (a new session): its row is read before each item, and gone or started
over it stops; what it took in stays, and no write of its cursor lands over the new start (its STARTED stamp,
gather_review.move_source). A connection's token is asked
for before each request (connected_accounts.access_token refreshes one about to expire); a 401 to a token is asked
once more with the token refreshed (it may have run out at the service first), and a second 401 marks the connection
(sign in again). A connection that needs signing in, a 401 to an address sent no token (a OneDrive download link that
ran out: Fetch again lists the page again, its links new), or Google's links run out (60 minutes), stops the source
with a sentence. A service that
does not answer, answers 5xx or 429, or is cut off part way through a file, stops the source, said, for Fetch again.
An item answered otherwise (a 404: gone at the service) is counted, the rest taken in, and the source ends stopped:
Fetch again lists it from the start and tries the missed ones again. Google's 400 is "not finished picking" only as its
FAILED_PRECONDITION; another is a session Google refuses. A OneDrive next page's link that ran out lists the folder from
its start again, once a run. A OneDrive walk by date keeps the folders still to list in its cursor beside the page
(`at`, `walk`): a stop goes on in the folder it stopped in; one that ended with items missed walks again from the Camera
Roll. A page listed again (a stop, a kill, a next page's link that ran out) counts its skipped items again from the
counts its page began with (COUNTED), so the counts kept say each item skipped once. Whatever else stops a source
stops it alone (_stopped_by). Nothing is changed at Google or
Microsoft, but a Picker session fetched whole, its done kept in its row, is deleted at Google (gatherings.end_session),
best effort, within google_picker.END_SECONDS and said in the log only; not when the fetch was told to stop (an update's
drain waits for nothing of it): one left so runs out at Google by itself.
"""
import contextlib
import logging

from tagpup.core import dates
from tagpup.core.result import NotFound, Refused, Result, Unavailable
from tagpup.files import field_values, holding, images
from tagpup.services import connected_accounts, gather_duplicates, gather_import, gatherings, https_json, share_links
from tagpup.services.sources import drop, google_picker, icloud_link, onedrive
from tagpup.store import gather
from tagpup.store import gather_review as store

logger = logging.getLogger(__name__)

#: The sources fetched a page at a time.
LISTERS = {"google_picker": google_picker, "onedrive": onedrive, "icloud_link": icloud_link}
#: Where the file's date came from, and the service's.
FROM_FILE, FROM_SERVICE = "file", "service"
#: A cursor's counts of the items it skipped, by who holds each (`held_by`): {"library" or a gathering's id: n}.
HELD = "held"
#: Of a skipped item: it reached the library (a candidate imported, or a duplicate of a library photo).
IN_LIBRARY = "library"
#: A cursor's counts as its page under way and its folder began ({"page": counts, "folder": counts}, each
#: {"seen": n, HELD: {...}}): a page listed again counts from them.
COUNTED = "counted_from"

STOPPED_HERE = "Stopped part way: Fetch again goes on from here."
GONE = "This source was removed."
NO_CONNECTION = "The connection this source read through was removed."
EXPIRED = "Google's download links ran out (they last an hour): pick the rest again in Google Photos."
NOT_READY = "Google has not finished the picks yet: Fetch again in a moment."
AWAY = "%s: Fetch again later."
LINKS_RAN_OUT = "%s's download links ran out: Fetch again asks for new ones."
REFUSED_SESSION = "Google refused this Picker session (it may have run out): pick again in Google Photos."
NOT_FETCHED = "%d could not be fetched: Fetch again tries them again."
NOT_TAKEN = "%d not taken: %s."
BROKE = "Something went wrong fetching this source (the log says what): Fetch again goes on from here."
UNCHECKED = "candidates not yet checked for duplicates"
#: An album item not taken: it stated, or sent, more than icloud_link takes (`_Run._album_item`).
PAST_ITS_SIZE = "it sent more than it stated, or more than %d MB" % (icloud_link.MOST_FILE >> 20)


class _SourceStopped(Exception):
    """This source stops here, with its sentence; the next goes on."""

    def __init__(self, said, state=store.STOPPED):
        super().__init__(said)
        self.said, self.state = said, state


def _stopped_by(error):
    """(state, sentence) of a source stopped by `error`, any Exception: the one guard of a fetch, so whatever stops one
    source (or the check of unchecked candidates before them) stops it alone, said, and the rest are fetched. One no arm
    names is logged with its trace and said as BROKE."""
    if isinstance(error, _SourceStopped):
        return error.state, error.said
    if isinstance(error, Unavailable):
        return store.STOPPED, AWAY % error
    if isinstance(error, (connected_accounts.NotUsable, Refused)):
        return store.STOPPED, str(error)
    logger.error("A gathering's fetch stopped: %s", type(error).__name__, exc_info=error)
    return store.STOPPED, BROKE


def held_by(holder):
    """The key `holder` (gather_duplicates.seen's answer) is counted under in a cursor's HELD: IN_LIBRARY, or the id of
    the open gathering holding it, as text (a JSON key). The fetch's and the count's one rule."""
    return IN_LIBRARY if holder.in_library else str(holder.gathering_id)


def gather_path_of(data_folder):
    return gather.file_in(data_folder)


def picture_of(gather_path):
    """picture_of for gather_duplicates.settle: {candidate id: its held file's Picture, None when it does not decode}."""
    folder = gather_import.holding_folder(gather_path)

    def decoded(held):
        found = {}
        for candidate_id, name in held.items():
            try:
                found[candidate_id] = gather_duplicates.picture(images.opened(holding.path_of(folder, name), True))
            except (OSError, ValueError, SyntaxError):
                found[candidate_id] = None
        return found
    return decoded


def arrive(library, gather_path, candidate_id, held_name, kind, service_taken, zone, compressed, reader):
    """Date, check and settle the candidate just taken in (the module): (Verdict, Resolved); None when its file is not
    held, a Finish letting it go (holding.reading, which the Finish waits for while this reads and writes). Its held
    name says no kind: it is read as `kind`, its candidate's. A library that cannot be read raises (in_library), its
    candidate left unsettled for the next settle."""
    folder = gather_import.holding_folder(gather_path)
    with holding.reading(folder, held_name) as held:
        if held is None:
            return None
        path = holding.path_of(folder, held_name)
        record = reader.whole([path], kinds={path: kind})[0]
        raw = {} if record.get("read_error") or record.get("unread") else record.get("raw_metadata") or {}
        own = dates.instant_taken(raw, kind, dates.zone_named(zone))   # the gathering's zone is kept by its IANA name
        gather.write(gather_path, lambda conn: store.arrived(
            conn, candidate_id, own or service_taken, FROM_FILE if own else FROM_SERVICE if service_taken else None,
            compressed))
        its_picture = picture_of(gather_path)({candidate_id: held_name})[candidate_id] if kind == "photo" else None
        library_photo = gather_duplicates.in_library(library.path, its_picture.fingerprint if its_picture else None,
                                                     dates.date_taken(raw, None, kind))
        return gather_duplicates.settle(gather_path, candidate_id, its_picture, library_photo, picture_of(gather_path))


def _open_row(library, gather_path, gathering_id, result):
    """The gathering's row, or None with `result` refused: the one question "is this gathering there, and not finished"
    (gatherings.open_row), said once, a fetch's and a settle's."""
    try:
        row = gather.read(gather_path, lambda conn: gatherings.open_row(conn, library, gathering_id))
    except (NotFound, Refused) as e:
        result.refuse(str(e))
        return None
    if row is None:   # no gather file yet: nothing gathered
        result.refuse(gatherings.NO_SUCH)
    return row


def _settled(result, library, gather_path, gathering_id, zone, reader, stopping):
    """Arrive again each candidate of the gathering taken in and never settled (store.unsettled), until `stopping()` says
    stop: how many were settled, those before a library that cannot be read part way counted too, which is said in
    `result` as UNCHECKED (the rest wait for the next settle)."""
    settled = 0
    try:
        rows = gather.read(gather_path, lambda conn: store.unsettled(conn, gathering_id), [])
        for candidate_id, held_name, kind, taken_at, compressed in rows:
            if stopping():
                break
            settled += arrive(library, gather_path, candidate_id, held_name, kind, taken_at, zone, compressed,
                              reader) is not None
    except Exception as e:   # the library away; a fetch's sources go on
        result.fail(UNCHECKED, _stopped_by(e)[1])
    return settled


def settle(data_folder, gathering_id, stopping):
    """Take in the gathering's whole drop uploads (`_drops_taken_in`), then settle its candidates taken in and never
    settled, until `stopping()` says stop: run by the fetch job (a guest's drop asks it, and the server's start for
    `left_unsettled`'s), in the library the gathering's row names (share_links.library_of). A Result: `changed` the
    candidates settled; refused for a gathering finished (its whole uploads refused by their link's end, and removed)."""
    gather_path = gather_path_of(data_folder)
    result = Result()
    _drops_taken_in(data_folder, gathering_id, stopping)
    library = share_links.library_of(data_folder, gather.read(
        gather_path, lambda conn: store.gathering(conn, gathering_id)[1]))
    row = _open_row(library, gather_path, gathering_id, result)
    if row is not None:
        with field_values.opened() as reader:
            result.changed = _settled(result, library, gather_path, gathering_id, row[5], reader, stopping)
    return result


def left_unsettled(data_folder, library):
    """The ids of `library`'s open gatherings holding candidates taken in and never settled, and of its gatherings
    holding whole drop uploads not taken in (drop.waiting): a drain or a crash between a guest's last chunk and its
    take-in, or its take-in and its settle, taken in and settled as the server starts
    (tagpup.jobs.gather_fetch.Fetcher.settle_left)."""
    waiting = drop.waiting(data_folder)

    def gatherings_of(conn):
        theirs = [gathering_id for gathering_id in waiting
                  if (store.gathering(conn, gathering_id) or (None, None))[1] == library.file_key]
        return sorted(set(store.with_unsettled(conn, library.file_key)) | set(theirs))
    return gather.read(gather_path_of(data_folder), gatherings_of, [])


def _drops_taken_in(data_folder, gathering_id, stopping):
    """The gathering's whole drop uploads taken in (drop.take_in_whole): a settle's and a fetch's first step, on the fetch
    job's thread. One that fails is the log's, the rest of the settle or fetch going on: its uploads wait whole for the
    next pass."""
    try:
        drop.take_in_whole(data_folder, gathering_id, stopping)
    except Exception:
        logger.exception("The whole drop uploads of gathering %d were not taken in", gathering_id)


def fetch(library, data_folder, gathering_id, stopping, only):
    """Fetch the gathering's source `only`, (source, account_id, place) as store.sources keys it, from where it stopped,
    until `stopping()` says stop, the gathering's candidates never settled settled first (`settle`'s): the one source
    pressed, no other begun or started again (the owner presses each source's own Fetch). A source done or gone
    fetches nothing. A Result: `changed` the files taken in, details `seen` (skipped: reached the library or held by an
    open gathering, its cursor's HELD saying which) and `sources` {"source/account": its state}."""
    gather_path = gather_path_of(data_folder)
    result = Result()
    _drops_taken_in(data_folder, gathering_id, stopping)
    row = _open_row(library, gather_path, gathering_id, result)
    if row is None:
        return result
    window, zone, event = (row[3], row[4]), row[5], row[10] is not None   # no event folder, made or planned: a backfill's
    result.details.update(seen=0, sources={})
    with field_values.opened() as reader:
        _settled(result, library, gather_path, gathering_id, zone, reader, stopping)
        run = _Run(library, data_folder, gather_path, gathering_id, only, zone, (window, event), reader, stopping,
                   result)
        if not stopping() and run.go():
            source, account_id, place = only
            named = "%s/%d" % (source, account_id) + ("/" + place if place else "")
            result.details["sources"][named] = run.cursor.get("state")
    return result


def to_fetch(data_folder, gathering_id, only):
    """Whether the source `only` has anything left to fetch (store.to_fetch, the rule the run's begin asks): False for a
    done or removed one, so the job records no run for it."""
    return bool(gather.read(gather_path_of(data_folder),
                            lambda conn: store.to_fetch(store.source(conn, gathering_id, *only)), False))


def near(window, camera_roll, event):
    """The window a OneDrive listing keeps only the items near (onedrive.listed), None for every item: the
    gathering's for the Camera Roll, whose meaning it is, and for a chosen folder on an event's gathering (the
    owner, 2026-12-18, "only near the dates"); None for a chosen folder on a backfill's, the whole folder. A stopped
    walk listed again is narrowed alike, so it brings nothing twice (`seen`) and skips none."""
    return window if camera_roll or event else None




class _Run:
    """One source fetched: its cursor kept after each page and each item."""

    def __init__(self, library, data_folder, gather_path, gathering_id, keyed, zone, dated, reader, stopping, result):
        self.library, self.data_folder, self.gather_path = library, data_folder, gather_path
        (self.source, self.account_id, self.place), self.gathering_id, self.zone = keyed, gathering_id, zone
        self.window, self.event = dated
        self.reader, self.stopping, self.result, self.cursor = reader, stopping, result, {}
        self.senders, self.said_done = {}, None   # the run's senders by name (_sender); a done run's sentence

    def keep(self, **changes):
        self.cursor.update(changes)
        if not gather.write(self.gather_path, lambda conn: store.move_source(
                conn, self.gathering_id, self.source, self.account_id, self.cursor, gather_import.now(), self.place)):
            raise _SourceStopped(GONE)

    def _begin(self, conn):
        """The source's cursor as it is now, marked fetching in this one write; None when it is done or gone. Read here,
        not when the run began: a source started over meanwhile (gatherings.add_source) is fetched from its new start."""
        cursor = store.source(conn, self.gathering_id, self.source, self.account_id, self.place)
        if not store.to_fetch(cursor):
            return None
        cursor.update(state=store.FETCHING, said=None)
        store.move_source(conn, self.gathering_id, self.source, self.account_id, cursor, gather_import.now(),
                          self.place)
        return cursor

    def go(self):
        """Fetch the source from where its cursor says: False when it is done or gone, nothing fetched. Whatever stops
        it stops it alone (_stopped_by), its state and sentence kept in its row unless it was removed or started over
        meanwhile; the next source goes on."""
        cursor = gather.write(self.gather_path, self._begin)
        if cursor is None:
            return False
        self.cursor = cursor
        try:
            missed = self._pages()
            state, said = (store.STOPPED, NOT_FETCHED % missed) if missed else (store.DONE, self.said_done)
        except Exception as e:
            state, said = _stopped_by(e)
        self.cursor.update(state=state, said=said)
        with contextlib.suppress(_SourceStopped):   # removed, or started over: its row is not this run's to write
            self.keep()
            if state == store.DONE and self.source == "google_picker" and not self.stopping():
                gatherings.end_session(self.data_folder, self.account_id, self.cursor["session"])
        return True

    def _still(self):
        """Before each item: stopped, or the source removed (or removed and added again: another start)?"""
        if self.stopping():
            raise _SourceStopped(STOPPED_HERE)
        if not gather.read(self.gather_path, lambda conn: store.same_start(conn, self.gathering_id, self.source,
                                                                           self.account_id, self.cursor, self.place)):
            raise _SourceStopped(GONE)

    def _token(self, refused=None):
        try:
            if refused:
                return connected_accounts.access_token(self.data_folder, self.account_id, refused=refused)
            return connected_accounts.access_token(self.data_folder, self.account_id)
        except NotFound:
            raise _SourceStopped(NO_CONNECTION) from None

    def _holder(self, remote_id):
        """Who holds the item `remote_id` (held_by's key), or None: it is fetched."""
        found = remote_id is not None and gather.read(self.gather_path, lambda conn: gather_duplicates.seen(
            conn, self.library.file_key, self.source, self.account_id, remote_id))
        return held_by(found) if found else None

    def _skipped(self, holder):
        """One item skipped, counted by who holds it (`holder`, held_by's key; None: refused by its take-in, a name
        or a kind it does not take, counted as seen alone)."""
        self.cursor["seen"] = self.cursor.get("seen", 0) + 1
        self.result.details["seen"] += 1
        if holder is not None:
            held = self.cursor.setdefault(HELD, {})
            held[holder] = held.get(holder, 0) + 1

    def _mark(self, *which):
        """The counts now kept as where the page (and the folder) under way begins to count from (COUNTED)."""
        marks = dict(self.cursor.get(COUNTED) or {})
        marks.update({each: {"seen": self.cursor.get("seen", 0), HELD: dict(self.cursor.get(HELD) or {})}
                      for each in which})
        return {COUNTED: marks}

    def _recount(self):
        """The page about to be listed counts from where it began (COUNTED), what a listing of it before skipped not
        counted twice; a cursor with no marks (its start, or one kept before they were) marks the counts it has."""
        marks = self.cursor.get(COUNTED) or {}
        if "page" not in marks:
            self.cursor.update(self._mark("page", "folder"))
            return
        self.cursor.update(seen=marks["page"]["seen"], **{HELD: dict(marks["page"][HELD])})

    def _sender(self, name):
        """The contributor of an item its service says `name` sent (an album's item, by Apple's contributor), made the
        first time and kept for the run; the source's own sender (its cursor's) for None."""
        if name is None:
            return self.cursor["contributor"]
        if name not in self.senders:
            self.senders[name] = gather.write(self.gather_path, lambda conn: store.contributor_of(
                conn, self.gathering_id, self.source, self.account_id, name, None, gather_import.now()))
        return self.senders[name]

    def _take(self, stream, name, kind, remote_id, taken, compressed, sender=None):
        """The item taken in as a candidate sent by `sender` (_sender). An album's item, of whatever sender, was added
        by the source's own sender, the admin who pasted the album's link: kept as its `added_by` in the write that
        makes it (None for every other source), so both are named after the album is removed. The one rule of who
        added an item (the plan's): by its source, never by whether Apple named a contributor."""
        added_by = self.cursor["contributor"] if self.source == "icloud_link" else None
        taken_in = gather_import.take_in(self.gather_path, self.gathering_id, self._sender(sender), self.source,
                                         stream, name, kind=kind, remote_id=remote_id, account_id=self.account_id,
                                         taken_at=taken, added_by=added_by)
        if taken_in.refused == gather_import.FINISHED:
            raise _SourceStopped(gather_import.FINISHED)
        if taken_in.refused or not taken_in.details["new"]:   # SEEN or the same bytes: this gathering holds it
            here = taken_in.refused in (None, gather_import.SEEN)
            self._skipped(str(self.gathering_id) if here else None)
            return
        candidate_id = taken_in.details["candidate"]
        arrive(self.library, self.gather_path, candidate_id, taken_in.details["sha256"], kind, taken, self.zone,
               compressed, self.reader)
        self.cursor["fetched"] = self.cursor.get("fetched", 0) + 1
        self.result.changed += 1

    def _asked(self, call, bearer, lister):
        """`call(bearer)`'s (status, answer), a 401 to a token by connected_accounts.asked's one rule: refused twice,
        the source stops (sign in again: the connection marked)."""
        try:
            return connected_accounts.asked(self.data_folder, self.account_id, call, bearer)
        except connected_accounts.RefusedTwice:
            raise _SourceStopped(connected_accounts.REFUSED_SIGN_IN % lister.NAME) from None
        except NotFound:
            raise _SourceStopped(NO_CONNECTION) from None

    def _no_item_of_its_own(self, status, lister):
        """Stop the source for an answer that is about the service, not an item: a 401 to an address sent no token (its
        link ran out: Fetch again; a token's is _asked's), a 429 (too many asked: later). 5xx is https_json's
        Unavailable already."""
        if status == 401:
            raise _SourceStopped(LINKS_RAN_OUT % lister.NAME)
        if status == 429:
            raise _SourceStopped(AWAY % ("%s asked TagPup to wait" % lister.NAME))

    def _near(self, camera_roll):
        return near(self.window, camera_roll, self.event)

    def _pages(self):
        """Each page of the source's listing from where the cursor says, each item taken in: how many items could not
        be (an answer of their own, a 404 say), so the source ends stopped and Fetch again lists them again from the
        start, what came in skipped as seen. An album is listed in one answer (_album)."""
        if self.source == "icloud_link":
            return self._album()
        lister = LISTERS[self.source]
        where = self.cursor.get("session") or self.cursor.get("folder")
        walked = self.source == "onedrive"   # its folder and every folder under it, Camera Roll or chosen
        missed, listed_again = 0, False
        while True:
            self._still()
            self._recount()
            if walked:
                url = onedrive.walk_url(where, self.cursor.get("at"), self.cursor.get("page"))
            else:
                url = lister.page_url(where, self.cursor.get("page"))
            bearer = self._token()
            status, answer = self._asked(lambda token: https_json.ask(url, bearer=token, hosts=lister.takes_token), bearer,
                                         lister)
            if status == 400 and self.source == "google_picker":
                if google_picker.not_picked_yet(answer):
                    raise _SourceStopped(NOT_READY, store.WAITING)
                raise _SourceStopped(REFUSED_SESSION)
            if (self.source == "onedrive" and status in onedrive.STALE_PAGE and self.cursor.get("page")
                    and not listed_again):
                listed_again = True   # the next page's link ran out: the folder from its start, once
                marks = self.cursor.get(COUNTED) or {}
                self.keep(page=None, **{COUNTED: dict(marks, page=marks.get("folder"))})
                continue
            try:   # a folder deleted since it was listed
                gone = walked and onedrive.gone(where, self.cursor.get("at"), status)
            except onedrive.NoStart as why:
                raise _SourceStopped(str(why)) from None
            if not gone:
                self._no_item_of_its_own(status, lister)
                if status != 200 or answer is None:
                    raise Unavailable("%s answered %d to the listing" % (lister.NAME, status))
            if self.source == "onedrive":
                found, below, following = ([], [], None) if gone else onedrive.listed(
                    answer, self._near(where == ""), where.rpartition(":")[0])
            else:
                (found, following), below = lister.items(answer), []
            walk = None
            if walked:
                walk = self.cursor.get("walk") or []
                walk = walk + [folder for folder in below if folder not in walk]
            for remote_id, name, kind, taken, url, compressed in found:
                self._still()
                holder = self._holder(remote_id)
                if holder is not None:
                    self._skipped(holder)
                    continue
                bearer = self._token() if self.source == "google_picker" else None
                status, _taken = self._asked(lambda token: https_json.download(
                    url, lambda stream: self._take(stream, name, kind, remote_id, taken, compressed), bearer=token,
                    hosts=lister.serves_files), bearer, lister)
                if status in (403, 404) and self.source == "google_picker":
                    raise _SourceStopped(EXPIRED)
                if status != 200:
                    self._no_item_of_its_own(status, lister)
                    missed += 1
                    self.cursor["failed"] = self.cursor.get("failed", 0) + 1
                    self.result.fail("%s item" % self.source, "%s answered %d" % (lister.NAME, status))
                self.keep()
            if following is None and walk:   # this folder done: the next under the walk's start
                self.keep(at=walk[0], walk=walk[1:], page=None, **self._mark("page", "folder"))
                continue
            if following is None:
                if missed:   # Fetch again lists from the start: the missed ones again, counted from none
                    self.cursor.update(page=None, **({"at": None, "walk": []} if walked else {}),
                                       **{COUNTED: dict.fromkeys(("page", "folder"), {"seen": 0, HELD: {}})})
                return missed
            self.keep(page=following, **({"walk": walk} if walked else {}), **self._mark("page"))

    def _album(self):
        """An iCloud shared album's run (icloud_link), asked with no account: its token opened from the cursor's seal
        (Refused, PASTE_AGAIN, when it cannot be: nothing asked), its listing asked once, in full or since the tag the
        last done run kept (`ctag`), its items those of the gathering's window, then a page of icloud_link.PER_ASK at a
        time (_album_page). A cut run lists again in full next time, what came in skipped by its remote id. The tag is
        kept, by `go`'s write of the run done, only when nothing was missed and every item Apple listed was in the
        window: a tag never passes an item left out by its date, so dates widened later (gatherings.redate) list it
        again. An answer of 0 items is nothing new, changes nothing that came in and keeps the tag it had, said
        (EMPTIED) unless it is Apple's own "nothing since your tag" (the same tag back). An item whose bytes the library
        does not take (icloud_link.NotTaken) is final, not missed: it keeps no tag back, and the done run says how many
        and why (NOT_TAKEN). How many items were missed."""
        token = icloud_link.opened(self.cursor.get("link"))
        self._still()
        self._recount()
        sent = self.cursor.get("ctag")
        album = icloud_link.listed(token, sent, self._near(True))
        missed, not_taken = 0, []
        for start in range(0, len(album.items), icloud_link.PER_ASK):
            missed += self._album_page(token, album.host, album.items[start:start + icloud_link.PER_ASK], not_taken)
        if not_taken:
            self.said_done = NOT_TAKEN % (len(not_taken), "; ".join(dict.fromkeys(not_taken)))
        if not album.listed:
            if sent is None or album.ctag != sent:
                self.said_done = icloud_link.EMPTIED
        elif not missed and len(album.items) == album.listed:
            self.cursor["ctag"] = album.ctag
        return missed

    def _album_page(self, token, host, page, not_taken):
        """One page of an album's items: those held skipped and counted, the rest's download addresses asked, each
        downloaded and taken in. A download refused (its address ran out, say) asks the page's addresses again, once;
        refused again, or past its size, the item is counted failed and the page goes on; one whose bytes the library
        does not take is added to `not_taken` (why, as a sentence) and the page goes on. How many were missed."""
        wanted = []
        for item in page:
            self._still()
            holder = self._holder(store.album_item(self.place, item.guid))
            if holder is None:
                wanted.append(item)
            else:
                self._skipped(holder)
        if not wanted:
            return 0
        urls = icloud_link.addresses(token, host, [item.guid for item in wanted])
        missed, asked_again = 0, False
        for item in wanted:
            self._still()
            status = self._album_item(item, urls.get(item.checksum))
            if (status is None or isinstance(status, int) and 400 <= status < 500) and not asked_again:
                asked_again = True
                urls = icloud_link.addresses(token, host, [item.guid for item in wanted])
                status = self._album_item(item, urls.get(item.checksum))
            if isinstance(status, icloud_link.NotTaken):
                not_taken.append(status.why)
            elif status != 200:
                missed += 1
                self.cursor["failed"] = self.cursor.get("failed", 0) + 1
                self.result.fail("icloud_link item", "%s answered %d" % (icloud_link.NAME, status)
                                 if isinstance(status, int) else status or "Apple gave no address for it")
            self.keep()
        return missed

    def _album_item(self, item, url):
        """An album's item downloaded from `url` (Apple's content hosts alone, no token) and taken in as Apple's reduced
        copy, sent by Apple's contributor: 200, or the download's status, None for no address, PAST_ITS_SIZE for one
        stating or sending more than icloud_link takes, the NotTaken for bytes the library does not take. A 429 stops the source (later)."""
        if url is None:
            return None
        if item.size > icloud_link.MOST_FILE:
            return PAST_ITS_SIZE
        try:
            status, _taken = https_json.download(url, lambda stream: self._take(
                *icloud_link.named(icloud_link.capped(stream, item), item),
                store.album_item(self.place, item.guid), item.taken, True, item.sender),
                hosts=icloud_link.serves_files)
        except icloud_link.TooLarge:
            return PAST_ITS_SIZE
        except icloud_link.NotTaken as e:
            return e
        if status == 429:
            self._no_item_of_its_own(status, icloud_link)
        return status
