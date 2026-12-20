"""A held clip in review: its poster and what a browser plays of it (docs/plans/event-gathering.md, F8; the held file is
tagpup.files.holding's, its candidate tagpup.services.gather_import's), made by tagpup.services.clip_makings, the one
making of a clip ready to play (docs/plans/hevc-playable-copy.md, H2a).

    folder = gather_import.holding_folder(gather_path)
    held = held_clips.ask(folder, candidate.held_name, ".mov", config.locate_ffmpeg)
    # clip_makings.Made(poster=None, playable=None, media_type=None, converted=False, under_way=True, problem=None)
    held = held_clips.ask(folder, candidate.held_name, ".mov", config.locate_ffmpeg)   # later
    # clip_makings.Made(poster="...\\made\\<hash>.jpg", playable="...\\<hash>", media_type="video/quicktime", ...)

**The contract** (for the routes, F5, and the review pages, F6 and F7): clip_makings.ask's, of the held file, its
destination its own `made/` copy (one making a held clip). `extension` is the candidate's file name's (`.mov`): the held
file is named by its hash alone, and what a browser opens is told by the container's name as well as its codecs. A
route streams what plays through `span`, a piece at a time, each read inside holding.reading and closed in that call:
never a handle of its own, which would hold a release (Windows deletes no file a program has open) until the player let
go.

Both made files belong to the held file: kept in the holding area's `made/` beside it, never in a library or an event
folder, and removed with it (holding.remove, every release's and import's removal). Import copies the held file itself,
never its converted copy: the original is what the library keeps.

The making's read guard is holding.reading: a clip released while it is made has its ffmpeg stopped, its release waiting
for that a while (holding.released, after the gather file's transaction), and nothing made of it kept; a file no longer
held says NOT_HELD (the same bytes may be sent again, and a later ask looks again). The rest of how it fails, and an
update's drain, are clip_makings'.
"""
import functools

from tagpup.files import holding
from tagpup.services import clip_makings

NOT_HELD = "This video is no longer held: it was imported or let go."


def ask(folder, name, extension, find_ffmpeg, wait=None):
    """clip_makings.Made of the held file `name` in the holding area `folder`, a clip sent with a name ending in
    `extension`; its making started when nothing is made or under way (clip_makings.ask). `find_ffmpeg` is
    tagpup.config.locate_ffmpeg. `wait`: seconds to wait for a making under way first (a test). Raises Unavailable
    without ffmpeg, ValueError for a name that is not a held file's."""
    asked = clip_makings.Asked(holding.path_of(folder, name), extension, holding.made_path(folder, name, holding.POSTER),
                               holding.made_path(folder, name, holding.PLAYABLE),
                               functools.partial(holding.reading, folder, name), NOT_HELD, clip_makings.unplayable)
    return clip_makings.ask(asked, find_ffmpeg, wait=wait)


def span(folder, name, converted, start, length):
    """`length` bytes from `start` of what a browser plays of the held clip `name` of the holding area `folder` (ask's
    `playable`: its converted copy when `converted`, else the held file itself), fewer at its end; None when it is no
    longer held (released meanwhile). Opened, read and closed inside holding.reading in this one call, so a release waits
    for one read at most. Raises the OSError of the open or the read (FileNotFoundError: no copy made)."""
    with holding.reading(folder, name) as stop:
        if stop is None:
            return None
        path = holding.made_path(folder, name, holding.PLAYABLE) if converted else holding.path_of(folder, name)
        with open(path, "rb") as handle:
            handle.seek(start)
            return handle.read(length)
