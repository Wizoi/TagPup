"""A OneDrive folder as a source of an event gathering (docs/plans/event-gathering.md): the photos and videos directly in
one folder of the account's drive (its children; a subfolder is not walked), a page at a time, and each one's download.

Microsoft Graph lists a folder's children (CHILDREN, `@odata.nextLink` the next page) with a pre-authenticated
`@microsoft.graph.downloadUrl` each, asked without the token (a redirect is followed only to FILE_HOSTS: tagpup.services.https_json).
OneDrive keeps the file as it was uploaded, so its Date Taken is the file's own (`photo.takenDateTime` is read from it);
a copy a person made smaller before uploading keeps it only if their tool kept the Exif.
"""
import urllib.parse

CHILDREN = "https://graph.microsoft.com/v1.0/me/drive/items/%s/children?$top=200"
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


def page_url(folder, next_link=None):
    return next_link or CHILDREN % urllib.parse.quote(folder, safe="")


def items(answer):
    """[(remote id, file name, kind, taken instant, download url, compressed)] of a listing's answer, and the next page's
    link (None: the last). A child that is no file, or neither photo nor video, is left out."""
    found = []
    for item in answer.get("value") or ():
        url = item.get("@microsoft.graph.downloadUrl")
        kind = "video" if "video" in item else "photo" if "photo" in item or "image" in item else None
        if not item.get("id") or not url or "file" not in item or kind is None:
            continue
        taken = (item.get("photo") or {}).get("takenDateTime")
        found.append((item["id"], item.get("name") or item["id"], kind,
                      taken[:19] + "Z" if isinstance(taken, str) and len(taken) >= 19 else None, url, False))
    return found, answer.get("@odata.nextLink") or None


def takes_token(host):
    """May the account's token be sent to `host`? Graph's alone, whatever a next page's link names."""
    return host == GRAPH_HOST


def serves_files(host):
    """Is `host` one a file is downloaded from (or redirected to), with no token?"""
    return host.endswith(FILE_HOSTS)
