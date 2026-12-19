"""The gather file's connected accounts (its file and schema are tagpup.store.gather's): the SQL of
tagpup.services.connected_accounts, the one service that writes them. Kept apart from gather.py so each wave-2 service
over the gather file keeps its statements in a module of its own.

A connection is found by its id, or by (owner, service, the account's id at the service) among those not removed
(connected_accounts_once keys its folder too: `found` asks for one of no folder chosen yet when told); a list reads ACCOUNT_COLUMNS, never the token, and the token is read only to use it.
"""
from tagpup.store.gather import ACCOUNT_COLUMNS, CONNECTED, NEEDS_SIGN_IN, REMOVED

_NAMES = tuple(name.strip() for name in ACCOUNT_COLUMNS.split(","))


def _as_dict(row):
    return None if row is None else dict(zip(_NAMES, row))


def listed(cursor):
    """Every connection not removed, as dicts of ACCOUNT_COLUMNS, by owner, service and when it was made."""
    rows = cursor.execute("SELECT " + ACCOUNT_COLUMNS + " FROM connected_accounts WHERE status != ?"
                          " ORDER BY owner_person_id, service, id", (REMOVED,)).fetchall()
    return [_as_dict(row) for row in rows]


def one(cursor, account_id):
    """The connection `account_id`, removed or not, as a dict of ACCOUNT_COLUMNS; None when there is none."""
    return _as_dict(cursor.execute("SELECT " + ACCOUNT_COLUMNS + " FROM connected_accounts WHERE id = ?",
                                   (account_id,)).fetchone())


def token_of(cursor, account_id):
    """(service, status, sealed token) of the connection `account_id`; None when there is none."""
    return cursor.execute("SELECT service, status, token FROM connected_accounts WHERE id = ?",
                          (account_id,)).fetchone()


def found(cursor, owner_person_id, service, service_account_id, unchosen=False):
    """The id of the owner's connection to that account of the service, not removed (`unchosen`: the one whose folder
    is still to choose); None when there is none."""
    row = cursor.execute("SELECT id FROM connected_accounts WHERE owner_person_id = ? AND service = ?"
                         " AND service_account_id = ? AND status != ?" + (" AND folder IS NULL" if unchosen else ""),
                         (owner_person_id, service, service_account_id, REMOVED)).fetchone()
    return None if row is None else row[0]


def add(conn, owner_person_id, for_person_id, for_name, service, service_account_id, account_name, token, at,
        folder=""):
    """A connection made, connected, scanning `folder` (None: still to choose). Its id."""
    return conn.execute(
        "INSERT INTO connected_accounts (owner_person_id, for_person_id, for_name, service, service_account_id,"
        " account_name, token, status, last_used_at, created_at, folder) VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?)",
        (owner_person_id, for_person_id, for_name, service, service_account_id, account_name, token, CONNECTED,
         at, folder)).lastrowid


def folder_chosen(conn, account_id, folder, folder_name):
    """The folder of a connection not removed whose folder is still to choose, kept: rows changed (0: chosen already,
    or removed). sqlite3.IntegrityError when the owner's same account is connected for that folder already."""
    return conn.execute("UPDATE connected_accounts SET folder = ?, folder_name = ? WHERE id = ? AND folder IS NULL"
                        " AND status != ?", (folder, folder_name, account_id, REMOVED)).rowcount


def signed_in_again(conn, account_id, account_name, token):
    """A connection not removed given its new token and the name the account shows now, connected: rows changed."""
    return conn.execute("UPDATE connected_accounts SET token = ?, account_name = ?, status = ? WHERE id = ?"
                        " AND status != ?", (token, account_name, CONNECTED, account_id, REMOVED)).rowcount


def used(conn, account_id, at, token=None):
    """A connected connection's token given out at `at`, its refreshed token kept when one is given: rows changed (0:
    it is not connected any more, removed or needing a sign-in meanwhile)."""
    if token is None:
        return conn.execute("UPDATE connected_accounts SET last_used_at = ? WHERE id = ? AND status = ?",
                            (at, account_id, CONNECTED)).rowcount
    return conn.execute("UPDATE connected_accounts SET token = ?, last_used_at = ? WHERE id = ? AND status = ?",
                        (token, at, account_id, CONNECTED)).rowcount


def needs_sign_in(conn, account_id):
    """A connected connection whose token the service refused marked so: rows changed."""
    return conn.execute("UPDATE connected_accounts SET status = ? WHERE id = ? AND status = ?",
                        (NEEDS_SIGN_IN, account_id, CONNECTED)).rowcount


def removed(conn, account_id):
    """A connection marked removed and its token dropped: rows changed (0 for one removed already)."""
    return conn.execute("UPDATE connected_accounts SET status = ?, token = NULL WHERE id = ? AND status != ?",
                        (REMOVED, account_id, REMOVED)).rowcount
