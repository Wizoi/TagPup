"""The routes that serve a photo's bytes, by what each serves (docs/plans/door-hardening.md, DV4): the one table the
after_request hook of tagpup.web.app reads to count what a person, or a public link, takes in a day
(tagpup.services.usage.served), and the routes that serve bytes uncounted, each with why (APART).

SERVED is {url rule: (whose, what)}: `whose` is PERSON (the person signed in at a remote door) or LINK (a public link,
by its token's hash: no lookup, nothing of the link kept); `what(args, view_args)` is (kind, thing): kind usage.FULL (the
file whole) or usage.VIEW (a smaller copy, a thumbnail, a crop), thing what is distinct (("photo", id), ("face", id), a
link's ("item", n)), or None when the request names none by id (a path, which only this PC's own browser may ask).

The guard tests/test_every_route_that_serves_bytes_is_counted_or_says_why.py fails a route that serves bytes and is in
neither table, and a key that is no route.
"""
from tagpup.services import link_tokens, usage

PERSON, LINK = usage.PERSON, usage.LINK


def _number(text):
    try:
        return int(text)
    except (TypeError, ValueError):
        return None


def _photo_named(args):
    found = _number(args.get("id"))
    return None if found is None else ("photo", found)


def _photo_file(args, _view_args):
    """The file whole when no size is asked (none, 0 or not a number: what tagpup.web.responses.photo sends whole)."""
    whole = not _number(args.get("size"))
    return (usage.FULL if whole else usage.VIEW), _photo_named(args)


def _face(args, _view_args):
    found = _number(args.get("id"))
    return usage.VIEW, None if found is None else ("face", found)


SERVED = {
    "/api/photo-file": (PERSON, _photo_file),
    "/api/photo-thumb": (PERSON, lambda args, _view_args: (usage.VIEW, _photo_named(args))),
    "/api/face-crop": (PERSON, _face),
    "/api/video-file": (PERSON, lambda args, _view_args: (usage.FULL, _photo_named(args))),
    "/s/<token>/i/<int:n>": (LINK, lambda _args, view_args: (usage.FULL, ("item", view_args["n"]))),
    "/s/<token>/t/<int:n>": (LINK, lambda _args, view_args: (usage.VIEW, ("item", view_args["n"]))),
}

#: The routes that serve bytes and are not counted, and why.
APART = {
    "/api/albums/download": "a ZIP of an album: the photos it holds are not named to this table (left to a later unit)",
    "/s/<token>/download": "a ZIP of a link's photos: the photos it holds are not named to this table (left to a later "
                           "unit)",
    "/s/<token>/door": "an album link's cover, so few pixels nothing in it is recognisable",
    "/api/gather/picture": "the admin's alone, and the admin is not counted",
    "/api/activity/logs/<name>/download": "a log, the admin's alone",
    "/api/activity/logs/<name>/raw": "a log, the admin's alone",
    "/s/<token>": "a link's page, no photo",
    "/s/<token>/drop": "a drop link's page, no photo",
    "/s/": "a sentence, no photo",
    "/s/<path:rest>": "a sentence, no photo",
    "/robots.txt": "a sentence, no photo",
    "/s/share.css": "a link page's own file",
    "/s/share.js": "a link page's own file",
    "/s/drop.css": "a drop page's own file",
    "/s/drop.js": "a drop page's own file",
}


def taken(rule, args, view_args, person):
    """(who, kind, thing) of a request of `rule` answered with bytes, or None when it is not counted: a rule not in
    SERVED, one naming nothing by id, or a person's route asked with `person` None (this PC's door). `who` is
    (PERSON, login) or (LINK, the token's hash)."""
    found = SERVED.get(rule)
    if found is None:
        return None
    whose, what = found
    kind, thing = what(args, view_args or {})
    if thing is None:
        return None
    if whose == LINK:
        return (LINK, link_tokens.hash_of(view_args["token"])), kind, thing
    return None if person is None else ((PERSON, person.login), kind, thing)
