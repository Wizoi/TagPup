"""A OneDrive account as a source of an event gathering (docs/plans/event-gathering.md, O1), two ways:

- By date, the default (the source's `folder` ""): the photos and videos of the account's Camera Roll (Graph's special
  folder `cameraroll`, where OneDrive's phone apps upload) and of every folder under it, those taken within the
  gathering's window (`listed`). The walk lists one folder at a time, a page at a time (`walk_url`), the folders still
  to list kept in the source's cursor (tagpup.services.gather_fetch), so a stop goes on from the page it stopped in.
- A chosen folder (its reference, as `folders` lists it): the photos and videos directly in it (its children; a
  subfolder is not walked, F5): a folder a family shared for the event. On an event's gathering only those near its
  dates, by the same window (the owner, 2026-12-18: a shared folder of years brought every year into one event's
  queue); on a backfill's (a gathering of no folder) every one, whatever its time.

A folder's reference is its item id on the account's own drive, or `<drive id>:<item id>` for a folder another account
shared and this one added to its drive (Graph's `remoteItem`: listed at the drive that holds it); `folders` takes ""
for the drive's root. A reference is never a path (`checked`).

Microsoft Graph lists a folder's children (`@odata.nextLink` the next page) with a pre-authenticated
`@microsoft.graph.downloadUrl` each, asked without the token (a redirect is followed only to FILE_HOSTS: tagpup.services.https_json).
OneDrive keeps the file as it was uploaded, so its Date Taken is the file's own (`photo.takenDateTime` is read from it);
a copy a person made smaller before uploading keeps it only if their tool kept the Exif.

The window (`listed`, the one place a listing is narrowed to a gathering's dates; gather_fetch._Run._near says
which listings are): Graph's `photo.takenDateTime` is the camera's clock as the Exif holds it, with no zone, sent as
if it were UTC; a file with none is timed by `fileSystemInfo.createdDateTime`, the phone's file time. So an item is kept when its
time is within the window widened by MARGIN, the most a zone is from UTC, either side: none taken in the window is
missed, and what the margin lets in is dated by the file itself on arrival and shown out of the window
(gather_fetch.arrive).
"""
import datetime
import re
import urllib.parse

from tagpup.core.result import NotFound, Refused, SignInAgain, Unavailable
from tagpup.services import connected_accounts, https_json
from tagpup.store import gather

GRAPH = "https://graph.microsoft.com/v1.0"
#: Children asked a page: Graph's own default.
TOP = 200
#: The Camera Roll's children: the by-date walk's first folder.
CAMERA_ROLL = GRAPH + "/me/drive/special/cameraroll/children?$top=%d" % TOP
#: What `folders` asks of each child: what the folder chooser shows, never a download address.
SHOWN = "id,name,folder,file,image,photo,video,remoteItem"
#: The most children `folders` reads of one folder.
MOST_SHOWN = 1000
#: How far the by-date window is widened either side: the most a zone is from UTC (module).
MARGIN = datetime.timedelta(hours=14)
#: A folder's reference: an item id, or a drive id and an item id (module). Graph's ids are letters, digits, `!`, `-`
#: and `_`; never a slash, a backslash or a dot.
REFERENCE = re.compile(r"[A-Za-z0-9!_-]{1,200}(:[A-Za-z0-9!_-]{1,200})?")
#: The service, as a sentence names it.
NAME = "Microsoft"
#: Graph's host: the one the account's token is sent to, a next page's link too.
GRAPH_HOST = "graph.microsoft.com"
#: The hosts a file's pre-authenticated download address is on (no token is sent there); a personal account's are on
#: my.microsoftpersonalcontent.com.
FILE_HOSTS = (".1drv.com", ".sharepoint.com", ".livefilestore.com", ".microsoftpersonalcontent.com")
#: What a next page's link is answered once it has run out (its skip token expired, the folder changed): the folder is
#: listed again from its start, what came in skipped as seen.
STALE_PAGE = (400, 404, 410)
NOT_A_FOLDER = "That is not a OneDrive folder."
NOT_THERE = "That OneDrive folder is not there, or this account cannot see it."
NO_CAMERA_ROLL = "This OneDrive account has no Camera Roll: choose a folder instead."
INSTANT = "%Y-%m-%dT%H:%M:%SZ"




def checked(reference):
    """`reference` when it is one (the module), "" too; Refused otherwise, a path above all."""
    if reference == "" or (isinstance(reference, str) and REFERENCE.fullmatch(reference)):
        return reference
    raise Refused(NOT_A_FOLDER)


def _item(reference):
    """The Graph address of the folder `reference` ("" the drive's root)."""
    if not reference:
        return GRAPH + "/me/drive/root"
    drive, _, item = reference.rpartition(":")
    if drive:
        return GRAPH + "/drives/%s/items/%s" % (urllib.parse.quote(drive, safe=""), urllib.parse.quote(item, safe=""))
    return GRAPH + "/me/drive/items/" + urllib.parse.quote(item, safe="")


def page_url(folder, next_link=None):
    return next_link or _item(folder) + "/children?$top=%d" % TOP


class NoCameraRoll(NotFound):
    """The by-date walk's start, the Camera Roll, is not there."""


def gone(by_date, at, status):
    """Whether a by-date walk's page `at` (None: the Camera Roll) answered 404 because its folder was deleted since it
    was listed: none to take, the walk goes on. NoCameraRoll when the Camera Roll itself is not there. The one rule
    of the fetch's walk and the count's."""
    if not (by_date and status == 404):
        return False
    if at is None:
        raise NoCameraRoll(NO_CAMERA_ROLL)
    return True


def walk_url(at, next_link=None):
    """A page of the by-date walk: the Camera Roll's (`at` None), or a folder's under it."""
    return next_link or (CAMERA_ROLL if at is None else page_url(at))


def _kind(item):
    """"photo", "video", or None for a child that is no file, or neither."""
    if "file" not in item:
        return None
    return "video" if "video" in item else "photo" if "photo" in item or "image" in item else None


def items(answer):
    """[(remote id, file name, kind, taken instant, download url, compressed)] of a listing's answer, and the next page's
    link (None: the last). A child that is no file, or neither photo nor video, is left out."""
    found = []
    for item in answer.get("value") or ():
        url = item.get("@microsoft.graph.downloadUrl")
        kind = _kind(item)
        if not item.get("id") or not url or kind is None:
            continue
        taken = (item.get("photo") or {}).get("takenDateTime")
        found.append((item["id"], item.get("name") or item["id"], kind, _instant(taken), url, False))
    return found, answer.get("@odata.nextLink") or None


def listed(answer, window):
    """A page of a folder's children, the by-date walk's or a chosen folder's: `items` of those whose time (the module)
    is within `window` (start, end: the gathering's UTC instants) widened by MARGIN, every one when `window` is None;
    the references of its subfolders; and the next page's link."""
    children = answer.get("value") or ()
    found, following = items(answer)
    below = [item["id"] for item in children if "folder" in item and item.get("id")]
    if window is None:
        return found, below, following
    low, high = _shifted(window[0], -MARGIN), _shifted(window[1], MARGIN)
    inside = {item.get("id") for item in children if low <= (_when(item) or "") <= high}
    return [each for each in found if each[0] in inside], below, following


def _when(item):
    return _instant((item.get("photo") or {}).get("takenDateTime")) or _instant(
        (item.get("fileSystemInfo") or {}).get("createdDateTime"))


def _instant(value):
    """Graph's time ("2026-11-22T10:00:00.123Z") as the gather file keeps an instant, or None."""
    return value[:19] + "Z" if isinstance(value, str) and len(value) >= 19 else None


def _shifted(instant, by):
    return (datetime.datetime.strptime(instant, INSTANT) + by).strftime(INSTANT)


def folders(data_folder, account_id, reference):
    """The folder chooser's look at the OneDrive folder `reference` ("" the drive's root) of the connection
    `account_id`: {folder: {id, name, path}, parent: its parent's reference or None (the root; a shared folder whose
    parent this account cannot see), folders: [{id, name, child_count}] by name, photos: how many photos and videos
    are directly in it, more: whether it holds more than MOST_SHOWN children, only those counted}. Nothing is changed
    at Microsoft. Refused (a sentence) for a reference that is none or a connection not there or not Microsoft's; SignInAgain
    for one that needs signing in (a second 401 marks it so); NotFound for a folder not there or not this account's to see;
    Unavailable when Microsoft does not answer or asks TagPup to wait (any other 4xx is NotFound: a refusal about the
    folder)."""
    reference = checked(reference)
    connected_accounts.connection(data_folder, account_id, connected_accounts.MICROSOFT)
    asked = _Asker(data_folder, account_id)
    shown = asked(_item(reference) + "?$select=id,name,root,parentReference")
    children, url = [], _item(reference) + "/children?$top=%d&$select=%s" % (TOP, SHOWN)
    while url and len(children) < MOST_SHOWN:
        answer = asked(url)
        children += answer.get("value") or ()
        url = answer.get("@odata.nextLink")
    children = children[:MOST_SHOWN]
    drive = reference.rpartition(":")[0]
    below = sorted(filter(None, (_folder_of(child, drive) for child in children)), key=lambda f: f["name"].casefold())
    return {"folder": {"id": reference if drive else shown.get("id"), "name": shown.get("name") or "",
                       "path": _path_of(shown)},
            "parent": _parent_of(shown, drive), "folders": below,
            "photos": sum(1 for child in children if _kind(child)), "more": url is not None}


def choose(data_folder, account_id, folder, folder_name):
    """The folder the connection `account_id` scans, chosen once after signing in ("" its Camera Roll, else a folder's
    reference as `folders` lists it): connected_accounts.choose_folder's Result. Refused for a reference that is none."""
    return connected_accounts.choose_folder(data_folder, account_id, checked(folder), folder_name)


def listed_ids(data_folder, account_id, folder, window):
    """The remote ids of the photos and videos the OneDrive source of `folder` would list for its fetch (`listed`,
    narrowed to `window`, None for every one): the by-date walk's ("") Camera Roll and every folder under it, or a chosen
    folder's own children, a page at a time as the fetch walks them. Nothing downloaded, nothing changed at Microsoft.
    Refused, SignInAgain, NotFound and Unavailable as `folders`."""
    folder = checked(folder)
    connected_accounts.connection(data_folder, account_id, connected_accounts.MICROSOFT)
    asked = _Asker(data_folder, account_id)
    by_date, walk, found, at = folder == "", [], [], None
    url = walk_url(None) if by_date else page_url(folder)
    while url:
        status, answer = asked.status(url)
        if gone(by_date, at, status):
            listing, below, following = [], [], None
        else:
            listing, below, following = listed(asked.checked(status, answer), window)
        found += [each[0] for each in listing]
        if by_date:
            walk += [each for each in below if each not in walk]
        if following is None and walk:
            at = walk.pop(0)
            url = page_url(at)
        else:
            url = following
    return found


def _folder_of(child, drive):
    """A child as the chooser lists a folder, or None: one of this drive's folders, or a shared one added to it."""
    remote = child.get("remoteItem") or {}
    if isinstance(remote.get("folder"), dict) and remote.get("id"):
        drive_id = (remote.get("parentReference") or {}).get("driveId")
        if not drive_id:
            return None
        return {"id": "%s:%s" % (drive_id, remote["id"]), "name": child.get("name") or remote.get("name") or "",
                "child_count": remote["folder"].get("childCount")}
    if isinstance(child.get("folder"), dict) and child.get("id"):
        return {"id": "%s:%s" % (drive, child["id"]) if drive else child["id"], "name": child.get("name") or "",
                "child_count": child["folder"].get("childCount")}
    return None


def _parent_of(shown, drive):
    parent = shown.get("parentReference") or {}
    if "root" in shown or not parent.get("id") or (drive and not parent.get("path")):
        return None
    return "%s:%s" % (drive, parent["id"]) if drive else parent["id"]


def _path_of(shown):
    """Where the folder is on its drive, as OneDrive shows it ("/Pictures/Camera Roll"); "/" the root."""
    if "root" in shown:
        return "/"
    above = (shown.get("parentReference") or {}).get("path") or ""
    above = urllib.parse.unquote(above.partition("root:")[2]) if "root:" in above else ""
    return above.rstrip("/") + "/" + (shown.get("name") or "")


class _Asker:
    """Graph asked with the connection's token, by the one rule of a 401 (connected_accounts.asked): one it refused
    twice, or already marked so, is SignInAgain; one that gives no token otherwise (its client not set) Refused."""

    def __init__(self, data_folder, account_id):
        self.data_folder, self.account_id = data_folder, account_id

    def __call__(self, url):
        return self.checked(*self.status(url))

    def status(self, url):
        """(status, answer) of `url`, a 429 or a refusal of the connection raised."""
        try:
            status, answer = connected_accounts.asked(
                self.data_folder, self.account_id, lambda token: https_json.ask(url, bearer=token, hosts=takes_token),
                connected_accounts.access_token(self.data_folder, self.account_id))
        except connected_accounts.RefusedTwice:
            raise SignInAgain(connected_accounts.REFUSED_SIGN_IN % NAME) from None
        except NotFound:
            raise Refused(connected_accounts.NOT_CONNECTED) from None
        except connected_accounts.NotUsable as why:
            marked = connected_accounts.connection(self.data_folder, self.account_id,
                                                   connected_accounts.MICROSOFT)["status"] == gather.NEEDS_SIGN_IN
            raise (SignInAgain if marked else Refused)(str(why)) from None
        if status == 429:
            raise Unavailable("Microsoft asked TagPup to wait")
        return status, answer

    @staticmethod
    def checked(status, answer):
        """The answer of a 200; NotFound for any other 4xx, Unavailable otherwise."""
        if 400 <= status < 500:
            raise NotFound(NOT_THERE)
        if status != 200 or answer is None:
            raise Unavailable("Microsoft answered %d" % status)
        return answer


def takes_token(host):
    """May the account's token be sent to `host`? Graph's alone, whatever a next page's link names."""
    return host == GRAPH_HOST


def serves_files(host):
    """Is `host` one a file is downloaded from (or redirected to), with no token?"""
    return host.endswith(FILE_HOSTS)
