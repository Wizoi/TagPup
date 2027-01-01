"""A person's day of changes far above normal, told to the owner's phone (alerts.MANY_CHANGES; docs/plans/door-
hardening.md, DC3).

The photos a person's changes touch in one day are counted, each once, however many changes touch it: those of a change of
photo files at the one plan every one goes through (file_journal.watch_plans), and those of the faces a face write without a
file changed (tagpup.services.faces). Past the home's many_photos_a_day (tagpup.services.security_settings, read at
each count: the admin may lower it) the owner is told, once that day. The admin and this PC are not
counted (actor.Actor.admin: an admin's session capped at the public address is a contributor's there, and counts), and
nothing is refused (owner, 2026-12-30: an alert, no write limit).

The count is one process's, begun from each library's journal at the person's first change there, so a restart or an
update's hand-over keeps what the journal holds. A face write without a file is in no journal and is not found again, and a
person already told may be told once more after a restart (a second telling rather than none).
"""
import datetime
import logging
import sqlite3
import threading

from tagpup.core import actor, paths
from tagpup.core import library as core_library
from tagpup.services import alerts, security_settings
from tagpup.store import accounts as accounts_store
from tagpup.store import file_journal

logger = logging.getLogger(__name__)

_lock = threading.Lock()
_counted_day = None
_photos = {}        # {login: {(library, photo)} touched on _counted_day, or None once the owner was told}
_begun = set()      # {(login, library)} whose journal was read into _photos on _counted_day


def _today():
    return datetime.date.today()


def count(db_path, photos):
    """Count `photos` (photo ids; a path for a photo with no row) of the library at `db_path`, changed by this thread's
    actor, against their day. Never raises: what it counts is already written."""
    global _counted_day
    who = actor.current()
    if who is None or who.admin or not photos:
        return
    library = paths.key(db_path)
    many = security_settings.value("many_photos_a_day", accounts_store.file_in(core_library.Library(db_path).folder))
    with _lock:
        today = _today()
        if today != _counted_day:
            _counted_day = today
            _photos.clear()
            _begun.clear()
        counted = _photos.setdefault(who.login, set())
        if counted is None:
            return
        if (who.login, library) not in _begun:
            try:
                journaled = file_journal.photos_changed_by(db_path, who.login, today.isoformat())
            except sqlite3.Error:
                logger.warning("the journal could not be read for a day's count of changes", exc_info=True)
            else:
                _begun.add((who.login, library))
                counted.update((library, _named(*each)) for each in journaled)
        counted.update((library, _named(photo, photo)) for photo in photos)
        # Asked again at the next change when not queued (no sender yet, or the kind's budget spent).
        if len(counted) > many and alerts.tell(alerts.MANY_CHANGES):
            _photos[who.login] = None


def _named(photo_id, path):
    return paths.key(path) if photo_id is None or isinstance(photo_id, str) else photo_id


def _planned(db_path, rows):
    count(db_path, [row.path if row.photo_id is None else row.photo_id for row in rows])


def forget():
    """Start every person's day again, the journals to be read again (a test's, as a restart does)."""
    global _counted_day
    with _lock:
        _counted_day = None
        _photos.clear()
        _begun.clear()


file_journal.watch_plans(_planned)
