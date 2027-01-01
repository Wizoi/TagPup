"""Every security value of TagPup, grouped by what it protects: the catalogue Admin > Security reads
(docs/plans/security-page.md, "The groups" and "The mechanisms"; GET /api/activity/security, tagpup.web.activity_routes).

A value is a key, a label, a unit and the constant that decides it, read where it lives each time it is asked: never a
number typed here again (tests/test_the_admin_reads_every_security_value.py fails a number literal in this file), and
never a copy taken at import, so a constant renamed or removed fails that test rather than showing a stale number. The
values held above this layer (tagpup.web's request threads and bodies, a link's pictures, Sign in with Google's waits;
tagpup.logs' refused-requests log; tagpup.jobs' watch of the public address), which a service may not import
(tests/test_layers.py), are given in a `Held`, built by the one route that asks from those modules' constants.

Every value is shown; the few the admin may tighten (tagpup.services.security_settings) carry their `editable` bounds,
their value now and where it is set, and the file's entries it ignored; `may_edit` is the route's to say. A `Limit` (so many
in a window, then refused for a while) is one value said as one sentence, never three rows. A duration is said in words
by tagpup.core.durations; a number of bytes is the page's to say (web/common/sizes.js).
"""
import datetime
from typing import Any, Callable, NamedTuple, Tuple

from tagpup.core import durations
from tagpup.services import accounts, alerts, connected_accounts, link_tokens, photos, public_door
from tagpup.services import resource_health, security_settings, share_links, usage
from tagpup.services.sources import drop
from tagpup.store import usage as usage_records

#: A value's unit, as the reply says it: a length in seconds or in days (a list of days may hold null, no end), a number
#: of things, of bytes, a `Limit` ({"failures", "window", "lock"}, its seconds), or a share of a whole (0 to 1).
SECONDS, DAYS, COUNT, BYTES, LIMIT, SHARE = "seconds", "days", "count", "bytes", "limit", "share"
UNITS = (SECONDS, DAYS, COUNT, BYTES, LIMIT, SHARE)
#: Where a value is set, in the words of tagpup.services.home_status._fixed: the code's, or the security file's.
CODE, SECURITY_FILE = "code", "security file"


class Held(NamedTuple):
    """The values held above the services (tagpup.web, tagpup.logs, tagpup.jobs), read from their constants by
    tagpup.web.activity_routes when it asks, one field a constant."""
    threads: int                # tagpup.web.app.THREADS
    local_share: int            # tagpup.web.app.LOCAL_SHARE
    person_share: int           # tagpup.web.app.PERSON_SHARE
    connections: int            # tagpup.web.app.CONNECTIONS
    wait_seconds: float         # tagpup.web.app.WAIT_SECONDS
    most_remote_body: int       # tagpup.web.app.MOST_REMOTE_BODY
    most_body: int              # tagpup.web.app.MOST_BODY
    retry_after_seconds: float  # tagpup.web.responses.RETRY_AFTER_SECONDS
    picture_seconds: float      # tagpup.web.share_routes.PICTURE_SECONDS
    passes_a_browser_keeps: int  # tagpup.web.share_routes.MOST_HELD
    events_shown: int           # tagpup.web.accounts_routes.EVENTS_SHOWN
    provider_timeout: float     # tagpup.web.identity.oidc.TIMEOUT
    discovery_kept: float       # tagpup.web.identity.oidc.DISCOVERY_KEPT
    provider_away_kept: float   # tagpup.web.identity.oidc.AWAY_KEPT
    clock_leeway: float         # tagpup.web.identity.oidc.LEEWAY
    top_addresses: int          # tagpup.logs.TOP_ADDRESSES
    addresses_held: int         # tagpup.logs.ADDRESSES_HELD
    refusals_kept_days: int     # tagpup.logs.REFUSALS_KEPT_DAYS
    public_seconds: float       # tagpup.jobs.resource_watch.PUBLIC_SECONDS
    public_timeout: float       # tagpup.jobs.resource_watch.PUBLIC_TIMEOUT


class Value(NamedTuple):
    """One security value: `read(held)` is its constant, asked each time."""
    key: str
    label: str
    unit: str
    read: Callable[[Held], Any]


class Group(NamedTuple):
    id: str
    title: str
    values: Tuple[Value, ...]


GROUPS = (
    Group("sign_in", "Sign-in protection", (
        Value("account_limit", "Wrong passwords for one account from one address", LIMIT,
              lambda held: accounts.ACCOUNT_LIMIT),
        Value("address_limit", "Failed sign-ins from one address, to any account", LIMIT,
              lambda held: accounts.ADDRESS_LIMIT),
        Value("new_address_limit", "Failed sign-ins to one account from addresses it never signed in from, before it "
              "refuses new addresses", LIMIT, lambda held: accounts.NEW_ADDRESS_LIMIT),
        Value("door_ceiling", "Failed sign-ins from addresses never seen, at the private or the public "
              "address, before that address pauses them and the phone is told", LIMIT, lambda held: accounts.CEILING),
        Value("taken_limit", "Times one address is told an email belongs to someone else", LIMIT,
              lambda held: accounts.TAKEN_LIMIT),
        Value("known_kept", "How long a person's known sign-in addresses are kept before they are read again",
              SECONDS, lambda held: accounts.KNOWN_KEPT),
        Value("longest_window", "The longest window a sign-in limit counts over", SECONDS,
              lambda held: accounts.LONGEST_WINDOW),
        Value("min_password", "Shortest password, in characters", COUNT, lambda held: accounts.MIN_PASSWORD),
        Value("password_cost", "A password's hash's cost (scrypt's n, r and p)", COUNT, lambda held: accounts.COST),
        Value("setup_code_lifetime", "A container's setup code for the first admin: how long it works after the start",
              SECONDS, lambda held: accounts.SETUP_CODE_LIFETIME),
        Value("setup_code_attempts", "A container's setup code: the wrong codes that end it until the next start",
              COUNT, lambda held: accounts.SETUP_CODE_ATTEMPTS),
        Value("setup_code_bits", "A container's setup code: its length in bits", COUNT,
              lambda held: accounts.SETUP_CODE_BITS),
        Value("provider_timeout", "Sign in with Google: how long one request to Google may take", SECONDS,
              lambda held: held.provider_timeout),
        Value("discovery_kept", "Sign in with Google: how long Google's sign-in settings are kept", SECONDS,
              lambda held: held.discovery_kept),
        Value("provider_away_kept", "Sign in with Google: how long Google is taken as away after it did not answer",
              SECONDS, lambda held: held.provider_away_kept),
        Value("clock_leeway", "Sign in with Google: how far Google's clock may be from this PC's", SECONDS,
              lambda held: held.clock_leeway),
        Value("connect_wait", "Connecting Google Photos or OneDrive: how long its sign-in may take", SECONDS,
              lambda held: connected_accounts.CEREMONY_SECONDS),
        Value("connect_early", "Connecting Google Photos or OneDrive: how early its token is renewed before it ends",
              SECONDS, lambda held: connected_accounts.EARLY),
    )),
    Group("sessions", "Sessions and confirming it's you", (
        Value("short_session", "A session of an admin or contributor who did not choose to stay signed in, from its "
              "last use", SECONDS, lambda held: security_settings.SHORT_SESSION),
        Value("long_session", "A viewer's session, or one that chose to stay signed in, from its last use", DAYS,
              lambda held: security_settings.LONG_SESSION),
        Value("most_session", "The longest any session lasts from its sign-in, however often it is used", DAYS,
              lambda held: security_settings.MOST_SESSION),
        Value("seen_every", "How often a session's last use is written", SECONDS, lambda held: accounts.SEEN_EVERY),
        Value("recent_sign_in", "How long after signing in or confirming it's you a way in may be made or changed",
              SECONDS, lambda held: accounts.RECENT_SIGN_IN),
        Value("events_kept", "How long sign-in and account events are kept", DAYS, lambda held: accounts.EVENTS_KEPT),
        Value("events_shown", "Events listed on one person's page", COUNT, lambda held: held.events_shown),
    )),
    Group("ways_in", "Ways in", (
        Value("invite_lifetime", "How long an invite link works, once", DAYS,
              lambda held: security_settings.INVITE_LIFETIME),
        Value("phone_link_lifetime", "How long an Add a phone link works, once", SECONDS,
              lambda held: accounts.PHONE_LINK_LIFETIME),
        Value("ceremony_lifetime", "How long a passkey, or Sign in with Google, may take to finish", SECONDS,
              lambda held: accounts.CEREMONY_LIFETIME),
        Value("new_passkey_shown", "How long a new passkey is marked as added lately", DAYS,
              lambda held: accounts.NEW_PASSKEY_SHOWN),
        Value("begun_limit", "Passkey or Google sign-in steps one address may begin", LIMIT,
              lambda held: accounts.BEGUN_LIMIT),
        Value("pending_ceremonies", "Passkey and Google sign-ins of nobody yet, pending at once", COUNT,
              lambda held: accounts.PENDING_CEREMONIES),
        Value("pending_of_one", "Pending passkey ceremonies of one kind for one person: the newest replaces the oldest",
              COUNT, lambda held: accounts.PENDING_OF_ONE),
        Value("begun_at_a_door", "Sign-ins of nobody yet begun at the public address, and at the others together",
              LIMIT, lambda held: accounts.BEGUN_AT_A_DOOR),
    )),
    Group("join_requests", "Join requests", (
        Value("asking_limit", "People waiting to join at once", COUNT, lambda held: accounts.ASKING_LIMIT),
        Value("asking_kept", "How long a request to join, or one turned away, is kept", DAYS,
              lambda held: accounts.ASKING_KEPT),
        Value("asks_of_an_address", "Requests to join taken from one address in a day", COUNT,
              lambda held: accounts.ASKS_OF_AN_ADDRESS),
        Value("asks_an_hour", "Requests to join taken from everyone in an hour", COUNT,
              lambda held: accounts.ASKS_AN_HOUR),
    )),
    Group("public_links", "Public links", (
        Value("link_lifetimes", "The lifetimes a public link may be given", DAYS,
              lambda held: share_links.EXPIRY_DAYS),
        Value("link_default_days", "A public link's lifetime unless another is chosen", DAYS,
              lambda held: security_settings.LINK_DEFAULT),
        Value("passcode_length", "Shortest and longest passcode, in characters", COUNT,
              lambda held: link_tokens.PASSCODE_LENGTH),
        Value("passcode_tries", "Passcode tries, right or wrong, from one address at one link", LIMIT,
              lambda held: share_links.PASSCODE_TRIES),
        Value("passcode_limit", "Wrong passcodes from one address at one link", LIMIT,
              lambda held: share_links.PASSCODE_LIMIT),
        Value("link_passcode_limit", "Wrong passcodes at one link from every address", LIMIT,
              lambda held: share_links.LINK_PASSCODE_LIMIT),
        Value("pass_seconds", "How long a right passcode lets a browser in", SECONDS,
              lambda held: share_links.PASS_SECONDS),
        Value("most_passes", "Passes held at once, before new visitors are refused", COUNT,
              lambda held: share_links.MOST_PASSES),
        Value("passes_a_browser_keeps", "Passes one browser keeps", COUNT, lambda held: held.passes_a_browser_keeps),
        Value("unknown_limit", "Links that do not exist, asked for from one address", LIMIT,
              lambda held: share_links.UNKNOWN_LIMIT),
        Value("picture_seconds", "How long a browser may keep a link's picture", SECONDS,
              lambda held: held.picture_seconds),
        Value("door_side", "Long side of a passcode link's cover, in pixels", COUNT, lambda held: share_links.DOOR_SIDE),
        Value("sharer_days", "The longest a link someone other than the admin makes may last", DAYS,
              lambda held: security_settings.SHARER_LONGEST),
        Value("sharer_most", "Most photos in a link someone other than the admin makes", COUNT,
              lambda held: link_tokens.SHARER_MOST),
        Value("sharer_open", "Photos past which such a link needs a passcode", COUNT,
              lambda held: link_tokens.SHARER_OPEN),
        Value("sharer_live", "Live links one person other than the admin has at once", COUNT,
              lambda held: link_tokens.SHARER_LIVE),
    )),
    Group("guest_uploads", "Guest uploads", (
        Value("drop_most_days", "The longest a drop link stays open", DAYS, lambda held: security_settings.DROP_LONGEST),
        Value("drop_passcode_characters", "A drop link's passcode, in characters", COUNT,
              lambda held: drop.PASSCODE_CHARACTERS),
        Value("most_guests", "Guests one drop link takes", COUNT, lambda held: drop.MOST_GUESTS),
        Value("guests_per_address", "Guests named from one address", LIMIT, lambda held: drop.GUESTS_PER_ADDRESS),
        Value("guests_per_link", "Guests named at one drop link", LIMIT, lambda held: drop.GUESTS_PER_LINK),
        Value("uploads_per_address", "Uploads begun from one address", LIMIT, lambda held: drop.UPLOADS_PER_ADDRESS),
        Value("uploads_per_link", "Uploads begun at one drop link", LIMIT, lambda held: drop.UPLOADS_PER_LINK),
        Value("chunks_per_address", "Upload pieces from one address", LIMIT, lambda held: drop.CHUNKS_PER_ADDRESS),
        Value("chunks_per_link", "Upload pieces at one drop link", LIMIT, lambda held: drop.CHUNKS_PER_LINK),
        Value("most_open", "Unfinished uploads open at once at one drop link", COUNT, lambda held: drop.MOST_OPEN),
        Value("open_a_guest", "Unfinished uploads open at once of one guest", COUNT, lambda held: drop.OPEN_A_GUEST),
        Value("open_an_address", "Unfinished uploads open at once from one address", COUNT,
              lambda held: drop.OPEN_AN_ADDRESS),
        Value("most_file", "Largest file a guest may send", BYTES, lambda held: drop.MOST_FILE),
        Value("most_chunk", "Largest upload piece", BYTES, lambda held: drop.MOST_CHUNK),
        Value("drop_most_held", "Most one drop link holds before its files are taken in or turned away", BYTES,
              lambda held: drop.MOST_HELD),
        Value("room", "Disk space always kept free, whatever uploads ask", BYTES, lambda held: drop.ROOM),
        Value("partial_seconds", "An unfinished upload left idle is removed after", SECONDS,
              lambda held: drop.PARTIAL_SECONDS),
        Value("most_pixels", "Largest JPEG a guest may send, in pixels", COUNT, lambda held: drop.MOST_PIXELS),
        Value("most_lossless_pixels", "Largest PNG or TIFF a guest may send, in pixels", COUNT,
              lambda held: drop.MOST_LOSSLESS_PIXELS),
        Value("most_name", "Longest file name a guest may send, in characters", COUNT, lambda held: drop.MOST_NAME),
        Value("most_boxes", "Most boxes read of a guest's clip, at its top level and in its movie box", COUNT,
              lambda held: drop.MOST_BOXES),
        Value("most_segments", "Most markers read of a guest's JPEG before its picture", COUNT,
              lambda held: drop.MOST_SEGMENTS),
    )),
    Group("flood", "Flood protection", (
        Value("threads", "Requests this PC's server works on at once", COUNT, lambda held: held.threads),
        Value("local_share", "Fewer than that the private and public addresses work on together", COUNT, lambda held: held.local_share),
        Value("person_share", "Requests one person may have under way at once at the private and public addresses", COUNT,
              lambda held: held.person_share),
        Value("connections", "Open connections a server takes", COUNT, lambda held: held.connections),
        Value("wait_seconds", "Longest a request waits its turn before it is told the server is busy", SECONDS,
              lambda held: held.wait_seconds),
        Value("retry_after", "How long a busy reply asks the browser to wait", SECONDS,
              lambda held: held.retry_after_seconds),
        Value("most_remote_body", "Largest request at the private and public addresses", BYTES, lambda held: held.most_remote_body),
        Value("most_body", "Largest request anywhere", BYTES, lambda held: held.most_body),
        Value("decodes_at_a_door", "Pictures or clips made at once at each of the private and public addresses, for everyone together",
              COUNT,
              lambda held: photos.DECODES_AT_A_DOOR),
        Value("decodes_a_person", "Of them, one person's at once", COUNT, lambda held: photos.DECODES_A_PERSON),
        Value("decode_wait", "Longest a picture waits its turn before the request is told the server is busy",
              SECONDS, lambda held: photos.DECODE_WAIT_SECONDS),
        Value("video_span", "Most of a video one request is sent", BYTES, lambda held: photos.VIDEO_SPAN),
        Value("page_sizes", "The sizes of copy a page may ask for, in pixels", COUNT,
              lambda held: photos.PAGE_SIZES),
        Value("program_sizes", "The sizes of copy a program may ask for, in pixels", COUNT,
              lambda held: photos.PROGRAM_SIZES),
        Value("picture_rate", "A public link's pictures sent to one address", LIMIT,
              lambda held: share_links.PICTURE_RATE),
        Value("link_downloads", "Public links' downloads under way at once", COUNT,
              lambda held: share_links.LINK_DOWNLOADS),
        Value("zip_waits", "Longest a public link's download waits for its pictures, in all", SECONDS,
              lambda held: share_links.ZIP_WAITS_SECONDS),
        Value("most_keys", "Limit counters kept before finished ones are swept", COUNT,
              lambda held: accounts.MOST_KEYS),
        Value("report_items", "Things in one page's report of what it saw", COUNT, lambda held: usage.MOST_ITEMS),
        Value("reports_queued", "Things of such reports waiting to be written", COUNT,
              lambda held: usage.MOST_QUEUED),
        Value("report_per_person", "Of them, one person's", COUNT, lambda held: usage.PER_PERSON),
        Value("counted_a_day", "Things seen or opened counted for one person in a day", COUNT,
              lambda held: usage_records.MOST_A_DAY),
        Value("top_addresses", "Addresses named on each line of the refused-requests log", COUNT,
              lambda held: held.top_addresses),
        Value("addresses_held", "Addresses held each minute for that log", COUNT, lambda held: held.addresses_held),
        Value("refusals_kept_days", "How long the refused-requests log is kept", DAYS,
              lambda held: held.refusals_kept_days),
    )),
    Group("alerts", "Alerts", (
        Value("most_full", "Full-size photos one person or link takes in a day before the phone is told", COUNT,
              lambda held: security_settings.MOST_FULL),
        Value("most_views", "Things one person or link views in a day before the phone is told", COUNT,
              lambda held: security_settings.MOST_VIEWS),
        Value("most_loud", "Either, in a day, before the phone is told again, louder", COUNT,
              lambda held: usage.MOST_LOUD),
        Value("full_side", "A copy whose long side is this many pixels is a download", COUNT,
              lambda held: photos.FULL_SIDE),
        Value("full_share", "So is a copy this share of its photo's long side", SHARE, lambda held: photos.FULL_SHARE),
        Value("retell_seconds", "A mark the phone was not told of, its kind's alerts spent, is asked again after",
              SECONDS, lambda held: usage.RETELL_SECONDS),
        Value("served_seconds", "How often what was sent is written down", SECONDS, lambda held: usage.SERVED_SECONDS),
        Value("detail_days", "How long what people looked at is kept day by day", DAYS, lambda held: usage.DETAIL_DAYS),
        Value("many_photos_a_day", "Photos one contributor's changes touch in a day before the phone is told", COUNT,
              lambda held: security_settings.MANY_PHOTOS_A_DAY),
        Value("per_hour", "Alerts of one kind the phone is sent in an hour", COUNT,
              lambda held: security_settings.PER_HOUR),
        Value("per_day", "Alerts of one kind the phone is sent in a day", COUNT,
              lambda held: security_settings.PER_DAY),
        Value("loud_priority", "The louder alerts' priority on the phone", COUNT, lambda held: alerts.HIGH),
        Value("alerts_queued", "Alerts waiting to be sent", COUNT, lambda held: alerts.MOST_QUEUED),
        Value("alert_timeout", "How long one send of an alert may take", SECONDS, lambda held: alerts.TIMEOUT),
        Value("alert_tries", "Tries one alert is given", COUNT, lambda held: alerts.TRIES),
    )),
    Group("public_address", "The public address", (
        Value("closed_sentence", "Longest sentence its visitors are told while it is closed, in characters", COUNT,
              lambda held: public_door.MOST),
        Value("public_seconds", "How often it is looked at from outside", SECONDS, lambda held: held.public_seconds),
        Value("public_timeout", "How long one look may take", SECONDS, lambda held: held.public_timeout),
        Value("silent_looks", "Looks in a row it does not answer before the phone is told", COUNT,
              lambda held: resource_health.SILENT_LOOKS),
        Value("tell_every", "How often new warnings are looked for, to tell the phone", SECONDS,
              lambda held: resource_health.TELL_EVERY),
    )),
)


def _days(length):
    """A length of whole days as their number: a timedelta, or a number of days as the constant holds it. A timedelta
    that is not whole days is refused rather than shown shorter than it is."""
    if not isinstance(length, datetime.timedelta):
        return length
    days, rest = divmod(length, durations.DAY)
    if rest:
        raise ValueError("not a whole number of days: %r" % (length,))
    return days


def as_reply(unit, raw):
    """A constant as the reply carries it in `unit`: a length a number of seconds or days, a `Limit` its three numbers,
    a set of sizes sorted, a hash's cost its parts by name."""
    if unit == LIMIT:
        return {"failures": raw.failures, "window": durations.seconds_of(raw.window),
                "lock": durations.seconds_of(raw.lock)}
    if unit == SECONDS:
        return durations.seconds_of(raw)
    if unit == DAYS:
        return [_days(days) if days is not None else None for days in raw] if isinstance(raw, tuple) else _days(raw)
    if isinstance(raw, (set, frozenset)):
        return sorted(raw)
    if hasattr(raw, "_asdict"):
        return dict(raw._asdict())
    return list(raw) if isinstance(raw, tuple) else raw


def said(unit, value):
    """A length or a `Limit` in words (tagpup.core.durations), one sentence; None for a number, which is said as it is."""
    if unit == SECONDS:
        return durations.said(value)
    if unit == DAYS:
        if isinstance(value, list):
            return ", ".join(durations.said(durations.DAY * days) if days is not None else "no end" for days in value)
        return durations.said(durations.DAY * value)
    if unit == LIMIT:
        counted = "{:,} in {}".format(value["failures"], durations.said(value["window"]))
        if not value["lock"]:
            return "at most " + counted
        return "%s, then refused for %s" % (counted, durations.said(value["lock"]))
    return None


def _unit_of(key):
    return next(value.unit for group in GROUPS for value in group.values if value.key == key)


def value_of(key, number):
    """The value a POST's `number` of an editable value's unit (seconds or days, as the reply says it, or a count) is,
    or None: a key not editable, or a number that is not a whole one (a bool, a float, a string) or too large to be a
    length."""
    if key not in security_settings.EDITABLE or type(number) is not int:
        return None
    if _unit_of(key) == COUNT:
        return number
    try:
        return datetime.timedelta(**{"days" if _unit_of(key) == DAYS else "seconds": number})
    except OverflowError:
        return None


def answer(held, accounts_file, may_edit, file_shown):
    """The reply of GET /api/activity/security: every group, each value with its default read from its constant now,
    and an editable one (security_settings.EDITABLE) its value in the home of `accounts_file`, where it is set and its
    `editable` bounds in its unit; `ignored`, each entry of the security file it does not set and why; `unreadable`, why
    the file cannot be read now, or None; `file` as `file_shown` names it (its whole path at this PC alone, the
    route's to say), and `may_edit` as the route says."""
    now = security_settings.read(accounts_file)
    groups = []
    for group in GROUPS:
        values = []
        for value in group.values:
            default = as_reply(value.unit, value.read(held))
            current, set_in, editable = default, CODE, None
            if value.key in security_settings.EDITABLE:
                current = as_reply(value.unit, now.values[value.key])
                set_in = SECURITY_FILE if value.key in now.set_here else CODE
                least, most, step, among = security_settings.bounds(value.key)
                editable = {"min": as_reply(value.unit, least), "max": as_reply(value.unit, most),
                            "step": as_reply(value.unit, step),
                            "among": as_reply(value.unit, among) if among is not None else None}
            values.append({"key": value.key, "label": value.label, "value": current, "default": default,
                           "said": said(value.unit, current), "unit": value.unit, "set_in": set_in,
                           "editable": editable})
        groups.append({"id": group.id, "title": group.title, "values": values})
    return {"groups": groups, "file": file_shown, "ignored": [{"key": key, "why": why} for key, why in now.ignored],
            "unreadable": now.trouble, "may_edit": may_edit}
