"""Who is making the changes this thread makes: the person signed in at the remote door, or this PC (docs/plans/logins-
roles-and-public-access.md, "Who made a change", "A contributor undoes only their own").

The one carrier of it. The web layer sets it for each request (tagpup.web.app, from tagpup.web.auth.person) and lets go
when the request ends; at the local door, from this PC's own address, it is the home's admin account, this PC
acting as its owner (tagpup.web.auth.acting; None while there is none); a CLI run, the MCP server and a job's
thread are this PC (None). Work
a person asked for that runs later is carried to where it runs, and nothing else sets it: the index queue keeps the
asker with each job and acts as them while it runs (tagpup.jobs.indexing), the indexer it starts is told them in its
environment (child_environment, ENV), and the faces that follow a change of files are unnamed on behalf of whoever made
that change (on_behalf_of; tagpup.services.file_changes). The journal's writers stamp a change with `login()` in the transaction that records it
(tagpup.store.file_journal.made_by), and the job runner a run (tagpup.store.job_runs); the journal's service asks
`sees_all` and `login` to list and undo only what this actor may (tagpup.services.journal).

A change records the person's login, never their display name: a rename rewrites no history, and History looks the
name up when it shows the change. A thread started meanwhile is not in it (a contextvar): what it writes is this PC's.
"""
import contextlib
import contextvars
import os
from dataclasses import dataclass

#: The environment variable a process started for a person is told their login in (child_environment): what it changes
#: is theirs, with this PC's powers, as their queued work's thread has.
ENV = "TAGPUP_ACTOR"

#: What this PC is called where it acts as no one signed in: /api/me at the local door, a gathering's contributors.
THIS_PC_NAME = "This PC"


@dataclass(frozen=True)
class Actor:
    """A person at the remote door: their login (case-folded, as tagpup.services.accounts stores it) and whether they
    are the admin, who may see and undo every change."""
    login: str
    admin: bool


_acting = contextvars.ContextVar("tagpup_actor", default=None)


def current():
    """The Actor of this thread's request (at the local door, the admin this PC acts as), or None: this PC."""
    return _acting.get()


def login():
    """What a change made now records as its actor: the person's login -- this thread's, else the one this process was
    started for (ENV) -- or None for this PC."""
    who = _acting.get()
    return who.login if who is not None else (os.environ.get(ENV) or None)


def sees_all():
    """May this actor see and undo every change? This PC and the admin may; anyone else only their own."""
    who = _acting.get()
    return who is None or who.admin


def begin(who):
    """Act as `who` (an Actor, or None for this PC) until `end(token)`: the web layer's, at a request's start."""
    return _acting.set(who)


def end(token):
    _acting.reset(token)


def child_environment(env):
    """Tell a process about to start, by its environment `env`, whom it works for: what it changes records them (login)."""
    who = login()
    if who is None:
        env.pop(ENV, None)
    else:
        env[ENV] = who


def on_behalf_of(login_of):
    """While the block runs, a change made records `login_of` (None: this PC), with the powers this thread has now: work
    finished for the person who asked it, wherever it runs (a settle's thread, another person's request)."""
    return acting(None if login_of is None else Actor(login_of, sees_all()))


@contextlib.contextmanager
def acting(who):
    """While the block runs, this thread acts as `who`."""
    token = begin(who)
    try:
        yield
    finally:
        end(token)
