"""A length of time in words: the one way the server says a duration (docs/plans/security-page.md, "The mechanisms").

A number of seconds typed into a sentence drifts from the constant it states ("10 minutes" in a message while the
constant says 15): every sentence that states a duration makes it here from the value itself, and the pages make theirs
from the reply they fetch. Whole units only, the largest that divides the length exactly: 600 seconds is "10 minutes",
43,200 "12 hours", 90 "90 seconds", never "1.5 minutes". Imports nothing of TagPup.
"""
import datetime

#: One day, the unit a length kept for days is counted in.
DAY = datetime.timedelta(days=1)
#: The units a length is said in, the largest first: (seconds in one, its name for one, its name for more). A second
#: divides every whole length, so the last always does.
UNITS = ((86400, "day", "days"), (3600, "hour", "hours"), (60, "minute", "minutes"), (1, "second", "seconds"))


def seconds_of(length):
    """`length` (a timedelta, or a number of seconds) as a whole number of seconds; a fraction of a second, or less than
    none, is refused: no length of TagPup's has one, and rounding it would say a length that is not the constant's."""
    seconds = length.total_seconds() if isinstance(length, datetime.timedelta) else length
    if isinstance(seconds, bool) or seconds != int(seconds) or seconds < 0:
        raise ValueError("not a whole number of seconds: %r" % (length,))
    return int(seconds)


def said(length):
    """`length` in words, in the largest unit that divides it exactly: "1 day", "7 days", "12 hours", "10 minutes"."""
    seconds = seconds_of(length)
    size, one, more = next(unit for unit in UNITS if seconds % unit[0] == 0)
    count = seconds // size
    return "%d %s" % (count, one if count == 1 else more)
