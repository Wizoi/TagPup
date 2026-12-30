"""The tag tree, and changing a tag everywhere it lives.

A tag lives in the photo files, in the index's copy of each photo's tags, and in the tree
(tag_taxonomy); a person is a node of the tree, named on the faces and in each photo's list of people BY THE
NODE'S ID, with the name beside it as a cache of the node's leaf (docs/ARCHITECTURE.md, "People by id, stage 2"). The
tree's edits were TagPup's route handlers, each with SQL of its own,
and the Faces page's merge and person rename were copies of their own again. Each reached a
different set of those places (docs/findings.md, #38). They all come here now, and
through _retag and _rename_in_place.

**One transaction for the database, the files after.** Renaming a person moves the one node (its id stays, so every face and
listed person follows it and their cached name is refreshed in the same transaction: no moment has a face with a name no node
has), then the photo files are rewritten by the keyword writer's own machinery, which is resumable. A move between groups
keeps the id. A merge puts everything that names the one tag on the other before the tag's node goes, in the tree edit that
joins them (taxonomy.move_branch). Deleting a person that faces name is refused with the count, and `force` unnames those
faces in the same transaction as the node goes (taxonomy.delete_branch). A tag put under a person that faces or photos carry
is refused (rule a, taxonomy.refuse_child_of_person).
"""
import logging
import os

from tagpup.core import validation, vocabulary
from tagpup.core.result import NotFound, Result
from tagpup.services import people as people_service
from tagpup.services import tagging
from tagpup.services import settings as library_settings
from tagpup.services import today
from tagpup.store import db, faces, people, person_ids, photos, taxonomy
from tagpup.store import library_view as view_store

logger = logging.getLogger(__name__)

#: The name the Faces page shows the faces nobody is named on (tagpup.core.vocabulary).
UNMATCHED = vocabulary.UNMATCHED


def tree(library, withheld=None):
    """Every node of the tag tree, with `usage_count`: the photos carrying it or a tag
    under it. The tree view. Reads only. For a viewer (`withheld`, tagpup.web.state.withheld), the hidden tag's nodes are
    left out and each count is of the photos they are shown (store.library_view.keyword_counts on their connection)."""
    if not withheld:
        counts = photos.tag_usage(library.path)
        return [dict(node, usage_count=counts.get(node["tag"], 0)) for node in taxonomy.nodes(library.path)]
    conn = view_store.withhold(db.connect(db.readonly_uri(library.path), uri=True), withheld)
    try:
        listed = {node["id"]: node["count"] for node in view_store.keyword_counts(conn)}
    finally:
        conn.close()
    # A node made since the counts were read is not listed: it is told on the next read, never shown unasked.
    return [dict(node, usage_count=listed[node["id"]]) for node in taxonomy.nodes(library.path) if node["id"] in listed]


def people_roots(library):
    """The lowercased roots `library` files people under, the one read Suggest makes (TagTaxonomy.people_roots): what
    it leaves out of its tags. A program (scripts/) may not import the store, so it asks here."""
    return taxonomy.TagTaxonomy(library.path).people_roots()


def create(library, name, parent_id=None, has_face=0):
    """Add a tag to the tree: `name`, below the node `parent_id` if given, one node per
    level. Adding a tag in the tree view.

    `name` may itself be a path. Typed as the whole path from the root, it does not
    repeat the levels the parent already is. `has_face` is for a new root; a node made
    below another takes its parent's flag. Adding a tag already there changes nothing,
    found without case as the tree finds a keyword (taxonomy.spelling): each level the
    tree holds keeps the tree's spelling.

    details: `id` and `tag`, the node of the tag and its path.
    """
    result = Result(attempted=1)
    name = (name or "").strip()
    problem = validation.problem("tag", name)
    if problem:
        result.refuse(problem)
        return result

    # The name goes below the parent, one node per level. This used to walk the parent's
    # own levels again below it, so "Jane" under Crew/Divers also made Crew/Divers/Crew,
    # Crew/Divers/Crew/Divers and Crew/Divers/Crew/Divers/Jane.
    levels, above = vocabulary.segments(name), []
    if parent_id:
        parent = taxonomy.node(library.path, parent_id)
        if not parent:
            raise NotFound("Parent tag not found")
        above = vocabulary.segments(parent["tag"])
        if [vocabulary.key(p) for p in levels[:len(above)]] == [vocabulary.key(p) for p in above]:
            levels = levels[len(above):]
    typed, made = vocabulary.SEPARATOR.join(above + levels), {}
    problem = validation.path_size_problem(typed)
    if problem:
        result.refuse(problem)
        return result

    def add(conn):
        # As the tree spells it (taxonomy.spelling, the fold give_nodes makes): "private" beside Private is Private, never a
        # twin differing only in case, which a write spelling a photo's tag so filed under instead of the hidden tag.
        tag, hit = taxonomy.spelling(conn, typed)
        made.update(tag=tag, existed=hit is not None)
        taxonomy.refuse_child_of_person(conn, tag)
        return hit if hit is not None else taxonomy.add_node(conn, tag, root_has_face=has_face)

    try:
        node_id = db.write_with_connection(library.path, add, label="tag tree: add %s" % typed)
    except person_ids.PersonHasNoChildren as why:
        result.refuse(str(why))
        return result
    if not made["existed"]:
        result.changed = 1
    result.details.update(id=node_id, tag=made["tag"])
    return result


def set_flags(library, node_id, has_face=None, hidden=None):
    """Mark a node, and every node under it, as holding faces or hidden from autocomplete,
    or not: the switches in the tree view. None leaves a flag as it is.

    `changed`: the nodes the branch holds.
    """
    node = _node(library, node_id)
    result = Result(attempted=1)
    if has_face == 0 and _last_face_root(library, node["tag"]):
        result.refuse(_LAST_FACE_ROOT % node["tag"])
        return result
    result.changed = db.write_with_connection(
        library.path, lambda conn: taxonomy.set_branch_flags(conn, node["tag"], has_face, hidden),
        label="tag tree: flags of %s" % node["tag"])
    return result


def usage(library, node_id):
    """The photos carrying a node's tag or one under it, which deleting it would change:
    {"tag", "used", "count", "affected_photos", "faces_named", "history_rows_if_forced"}, the photos the first 100 of them and
    `faces_named` how many faces name the node or a person under it (deleting needs `force`, which unnames them and records them
    in History: `history_rows_if_forced`, three rows a face)."""
    node = _node(library, node_id)
    carrying = list(photos.carrying(library.path, node["tag"]))
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        named = sum(taxonomy.faces_named_by(conn, node["tag"]).values())
    finally:
        conn.close()
    return {"tag": node["tag"], "used": bool(carrying), "count": len(carrying),
            "affected_photos": carrying[:100], "faces_named": named, "history_rows_if_forced": 3 * named}


def delete(library, node_id, action, target, fields, force=False):
    """Take a node, and every node under it, out of the tree and off the photos carrying
    them: removed, or with `action` "move", replaced by the tag `target`, under which
    the branch goes on in the tree. Deleting in the tree view.

    A person that faces are named by is not deleted: refused with the count of faces and nothing written, unless `force`,
    which unnames those faces in the same transaction as the node goes (the photos' keywords are taken off, as for any tag).
    A moved person keeps their id, and their faces.

    A photo that could not be rewritten still carries the tag, so the tag still describes
    it and stays in the tree, and the Result fails. It used to be deleted anyway, and the
    reply said success.

    details: `tag`, `photos_affected`, `photos_rewritten`.
    """
    node = _node(library, node_id)
    old = node["tag"]
    result = Result(attempted=1)
    if _last_face_root(library, old):
        result.refuse(_LAST_FACE_ROOT % old)
        return result
    carrying = photos.carrying(library.path, old)
    new = None
    if action == "move":
        problem = validation.problem("tag", target)
        if problem:
            result.refuse(problem)
            return result
        new = _the_tree_spelling(library, vocabulary.normalize(target), old)
        if _under(new, old):
            result.refuse("A tag cannot be moved under itself.")
            return result
        if _refuse_under_person(library, new, result):
            return result
    if not new and not force and _refuse_if_named(library, old, result):
        return result
    # A move goes on whether or not photos carry the tag: a crash between the last file and the tree move leaves none, and the
    # branch must still go to its new place.
    _retag(library, old, new, list(carrying), fields, result, always_move=action == "move", force=force)
    result.details["tag"] = old
    return result


def rename(library, node_id, new_name, fields):
    """Give a node a new name: the node, the nodes under it, and every photo carrying any
    of them. For a node holding faces, the faces named for it and each photo's list of
    people too. Renaming in the tree view.

    Refused when the new path is a node already: this does not make two nodes one. A
    photo that could not be rewritten keeps the old tag; the Result fails for it, and the
    tree keeps the old name until the rename is made again (_retag).

    details: `photos_affected`, `photos_rewritten`, `faces_renamed`.
    """
    result = Result(attempted=1)
    new_name = (new_name or "").strip()
    # A node's own name is one level. A "/" in it gave the node a path deeper than its
    # parent's by two levels, with no node between, and a name that was a path.
    problem = validation.problem("name", new_name)
    if problem:
        result.refuse(problem)
        return result
    node = _node(library, node_id)
    result.details.update(photos_affected=0, photos_rewritten=0, faces_renamed=0)
    if node["name"] == new_name:
        return result
    parent = None
    if node["parent_id"] is not None:
        parent = taxonomy.node(library.path, node["parent_id"])
        if not parent:
            raise RuntimeError("Parent tag not found in DB")
    old = node["tag"]
    new = _the_tree_spelling(library, vocabulary.normalize((parent["tag"] + vocabulary.SEPARATOR if parent else "") + new_name),
                             old)
    if taxonomy.find(library.path, new):
        result.refuse("A tag with path '%s' already exists." % new)
        return result

    # The faces named for the node are named by its id: the tree edit gives them the new name in its own transaction (the
    # cache of a leaf), so nothing is left saying the old one. Counted AFTER the write: the faces of the people under the
    # node (a group's faces are those of everyone under it; their path changed), and for a person, those that now carry the
    # new name.
    under = [each["id"] for each in taxonomy.branch(library.path, old)] if node["has_face"] else []
    if not _rename_in_place(library, old, new, fields, result):
        return result
    leaf = len(under) == 1
    result.details["faces_renamed"] = _faces_of(library, under, named=vocabulary.leaf_of(new) if leaf else None)
    return result


def merge(library, source, target, fields, retire=False, apply=False, force=False):
    """Rename the tag `source` to `target` everywhere it lives, joining it with `target`
    where that is a tag already -- or, with `retire`, take it off everything. The Faces page's
    Rename, Merge and Retire.

    Without `apply` nothing is written, and details is the plan: `photos`,
    `photos_already_carrying_the_target`, `embeddings_to_drop`, `taxonomy_rows_to_drop`
    and `examples`. Applied, a photo that could not be rewritten still carries the tag, so
    the tree keeps it and the Result fails; the tag's cached CLIP embedding is dropped.

    When the two tags are people (faces name them), the plan says how many photos would list the one person twice
    (`photos_listing_both`: their list names both and the merge makes it name them once) and how many have a face of each
    (`photos_with_a_face_of_each`: both faces stay named). Retiring a person that faces name is refused with the count unless
    `force`, which unnames the faces.

    details, applied: `applied`, `photos_rewritten`.
    """
    result = Result(attempted=1)
    source, target = (source or "").strip(), (target or "").strip()
    if not source:
        result.refuse("Missing the tag to change")
        return result
    if not target and not retire:
        result.refuse("Missing the tag to merge into")
        return result
    problem = target and validation.problem("tag", target)
    if problem:
        result.refuse(problem)
        return result
    if _last_face_root(library, source) and (
            retire or vocabulary.root_of(target) not in taxonomy.face_roots(library.path)):
        result.refuse(_LAST_FACE_ROOT % source)
        return result
    # In its one spelling, as the tag tree holds it: "School / Fernwick" was written into
    # the files with its spaces.
    target = _the_tree_spelling(library, vocabulary.normalize(target), source) if target else target
    if target == source:
        result.refuse("That tag is already called that")
        return result
    if target and _under(target, source):
        result.refuse("A tag cannot be moved under itself.")
        return result

    if target and _refuse_under_person(library, target, result):
        return result
    carrying = photos.carrying(library.path, source)
    result.details.update({
        "from": source, "into": target or None, "retire_only": retire,
        "photos": len(carrying),
        "photos_already_carrying_the_target": sum(1 for tags in carrying.values() if target and target in tags),
        "embeddings_to_drop": taxonomy.tag_embeddings(library.path, source),
        "taxonomy_rows_to_drop": len(taxonomy.branch(library.path, source)),
        "examples": [os.path.basename(p) for p in list(carrying)[:5]],
        "applied": False,
    })
    result.details.update(_shared_by(library, source, target) if target else {})
    if retire and not force and _refuse_if_named(library, source, result):
        return result
    if not apply:
        return result

    if _retag(library, source, target or None, list(carrying), fields, result, always_move=True, force=force):
        db.write_with_connection(library.path, lambda conn: taxonomy.forget_tag_embeddings(conn, source),
                                 label="tag embeddings of %s" % source)
        result.details["applied"] = True
        logger.info("Merged tag %r into %r across %d photo(s)", source, target or "(nothing)", len(carrying))
    else:
        logger.warning("Tag merge of %r: %s", source, result.message())
    return result


def rename_person(library, person, new_name, fields):
    """Rename ONE person: the one picked -- `person` is the id of their node, or a tag path or a name (a name two people have
    is refused, naming them) -- everywhere: their node in the tree (its id stays, so their faces and the photos' lists follow it
    and take the new name in the same transaction), and the photos carrying their tag. The Faces page's Rename Person.

    It never merges: a person already filed at the new place is refused ("merge them instead", tags.merge). Other people
    called the same are other people and are left. A photo that could not be rewritten still names the person the old way;
    the Result fails for it. A name no person is called is refused. A bare keyword spelled like the person is another tag (a path of its own,
    owner 2026-10-11) and is not rewritten.

    details: `photos_affected`, `photos_rewritten`, `faces_renamed`.
    """
    result = Result(attempted=1)
    new_name = str(new_name or "").strip()
    if person is None or (isinstance(person, str) and not person.strip()):
        result.refuse("Missing old_name or new_name")
        return result
    result.details.update(photos_affected=0, photos_rewritten=0, faces_renamed=0)
    # The new name is held to a name's rules, which refuse "Unmatched" as well.
    problem = validation.problem("name", new_name)
    if problem:
        result.refuse(problem)
        return result
    if isinstance(person, str) and person.strip() == UNMATCHED:
        result.refuse("Cannot rename to/from '%s'" % UNMATCHED)
        return result
    if not os.path.exists(library.path):
        raise NotFound("Database not found")

    found = people_service.resolve(library, person)   # NotFound for a stale id; Refused naming the candidates
    if found is None:
        result.refuse("No person is called '%s': create the person first." % str(person).strip())
        return result
    if found.name == new_name:
        return result
    new_tag = _the_tree_spelling(library, vocabulary.with_leaf(found.tag, new_name), found.tag)
    there = taxonomy.find(library.path, new_tag)
    if there and there["id"] != found.id:
        result.refuse("A person is filed at '%s' already: merge them instead (on the Tags page, delete one and move its photos to the other), or choose another name." % new_tag)
        return result
    try:
        # The photo files first, then the node with its faces' cache in one transaction (_retag): a rename stopped half way
        # leaves the tree as it was.
        if not _rename_in_place(library, found.tag, new_tag, fields, result):
            return result
        result.details["faces_renamed"] = _faces_of(library, [found.id], named=new_name)   # counted after the write
    except Exception as e:
        # The node and the faces already have the new name; what is left is said, not thrown.
        logger.error("Person rename: failed to update the photo files: %s", e)
        result.fail(found.name, e)
    return result


def _faces_of(library, person_ids_, named=None):
    """How many faces name any of the people `person_ids_` -- and, with `named`, now carry that name -- read now."""
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        return faces.count_of_people(conn, person_ids_, named)
    finally:
        conn.close()


def _shared_by(library, source, target):
    """What merging the tag `source` into the tag `target` leaves of photos naming both people (see merge): {} when either is
    not a person a face or a photo's list names."""
    first, second = taxonomy.find(library.path, source), taxonomy.find(library.path, target)
    if not first or not second:
        return {}
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        listed, faced = people.sharing(conn, first["id"], second["id"])
    finally:
        conn.close()
    return {"photos_listing_both": listed, "photos_with_a_face_of_each": faced}


def _refuse_if_named(library, tag, result):
    """Refuse `result` (and say so) when faces are named by the node `tag` or a node under it: the sentence names how many."""
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        used = taxonomy.faces_named_by(conn, tag)
    finally:
        conn.close()
    if not used:
        return False
    result.refuse(str(person_ids.PersonInUse(sum(used.values()), sorted(used))))
    result.details["faces_named"] = sum(used.values())
    return True


def _refuse_under_person(library, tag, result):
    """Refuse `result` when the tag `tag` would be a new tag under a person that faces or photos carry (rule a)."""
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        taxonomy.refuse_child_of_person(conn, tag)
    except person_ids.PersonHasNoChildren as why:
        result.refuse(str(why))
        return True
    finally:
        conn.close()
    return False


def _retag(library, old, new, carrying, fields, result, always_move=False, add_up=False, force=False, rename=False):
    """Take the tag `old` off the photos in `carrying` -- replaced by `new`, if given --
    and then out of its place in the tree: its branch moved under `new`, joining the
    nodes there, or taken out. The ONE place that orders a tag-tree edit against its photo files, for a delete, a merge, a
    rename and a person's rename (`rename`: `new` is a free place, so no node is made there and the branch keeps its ids).

    The tree changes only once every photo is rewritten: a photo that still carries the
    tag is still described by it. Without photos, a delete takes the branch out, unless
    `always_move` (a rename: the branch goes to its new place anyway). Fails the Result
    for photos not rewritten; a batch that was stopped (Cancel, an update) or refused leaves the tree as it was and the
    Result refused, with the sentence naming its change: the files already written hold `new`, and making the same edit
    again rewrites the rest (a photo is rewritten once: one that holds `new` no longer carries `old`) and then moves the
    tree. Returns whether the tree was changed.
    """
    rewritten = unwritten = 0
    stopped = None
    why = _hidden_refusal(library, old) or (new and _size_refusal(library, old, new))
    if why:
        result.refuse(why)
        return False
    if new and (carrying or always_move):
        # Every refusal of the tree edit comes BEFORE the first file is written: a photo rewritten to a tag the tree then
        # refuses (a person onto something that is no person) is a file and an index that disagree with the tree.
        why = _tree_refusal(library, old, new, make_target=bool(carrying) and not rename)
        if why is not None:
            result.refuse(str(why))
            result.details["faces_named"] = getattr(why, "faces", 0)
            return False
    if carrying:
        if new and not rename:
            db.write_with_connection(library.path, lambda conn: taxonomy.add_node(conn, new),
                                     label="tag tree: add %s" % new)
        rewritten, unwritten, stopped, failed = _rewrite(library, carrying, old, new, fields)
        _name_failed(result, failed)
    _count(result, len(carrying), rewritten, add_up)
    if stopped:
        result.refuse("%s '%s' stays in the tag tree until every photo is rewritten: make the same edit again to finish the rest."
                      % (stopped, old))
        return False
    if unwritten:
        # The page alerts this sentence alone: it names the first photo left and why (a clip's refusal among them).
        first = (result.details.get("failed_photos") or [None])[0]
        result.fail(old, "%d of %d photo(s) could not be rewritten, so '%s' was kept; they still carry it.%s"
                    % (unwritten, len(carrying), old,
                       " The first, %s: %s" % (os.path.basename(first["path"]), first["why"]) if first else ""))
        return False
    moving = new and (carrying or always_move)
    try:
        db.write_with_connection(
            library.path,
            lambda conn: _move(conn, old, new) if moving else taxonomy.delete_branch(conn, old, force=force),
            label="tag tree: %s %s" % ("move" if moving else "delete", old))
    except person_ids.PersonInUse as why:
        # Faces were named for the tag between the check and the write (or a person given nowhere to go): nothing was changed
        # in the tree, and the tag stays.
        result.fail(old, str(why))
        return False
    result.changed = 1
    return True


def _size_refusal(library, old, new):
    """Why the branch `old` cannot go to `new`: the longest path it would then hold is past a tag's size. Or None."""
    tails = [node["tag"][len(old):] for node in taxonomy.branch(library.path, old)]
    return validation.path_size_problem(new + max(tails, key=lambda tail: len(tail.encode("utf-8")), default=""))


def _move(conn, old, new):
    """The tree edit of a move, a rename or a merge (taxonomy.move_branch) and, in its transaction, what names a person it
    joins into another outside the tree: Today's hidden people follow them to the person kept (today.follow_merge). A
    deleted person has no one to follow: their id stays listed, to be unhidden (today.hidden). The library's hidden tag
    (settings HIDDEN_TAG) follows too, when it is `old` or under it: renamed, moved or merged, it names the node its photos
    are under now, in the same transaction and History line (_carry_hidden_tag); a branch holding photos of it is never
    moved (_hidden_refusal)."""
    today.follow_merge(conn, taxonomy.move_branch(conn, old, new))
    _carry_hidden_tag(conn, old, new)


def _carry_hidden_tag(conn, old, new):
    """The library's hidden tag rewritten from under `old` to under `new` (a rename, a move, a merge into `new`) of a branch
    holding none of its photos (_hidden_refusal refused any other), so a photo tagged with the new name is withheld, as one
    journaled change of the settings on the move's connection (settings.change_on), never undone alone (the tree's edit
    is not in the journal: settings.HIDDEN_TAG_FOLLOWS); the way back is the edit made back. Without case, as the views
    find it (store.library_view.withhold). Nothing written when it names neither `old` nor a tag under it."""
    def edited(text):
        held = (text or "").strip()
        if held.casefold() == old.casefold():
            return new
        if held.casefold().startswith((old + vocabulary.SEPARATOR).casefold()):
            return new + held[len(old):]
        return None
    return library_settings.change_on(conn, {library_settings.HIDDEN_TAG: edited}, summary={library_settings.FOLLOWED_THE_TREE: 1})


#: Why a rename, move or merge of a branch holding photos of the hidden tag is refused: while the files are rewritten, one
#: already rewritten spells a tag no node holds yet, so it is under no node of the hidden tag and a viewer at the remote door
#: is shown it -- until the tree follows, or for good after a stopped rename.
HIDDEN_BRANCH = ("'%s' holds %d photo(s) of the hidden tag '%s', which a viewer would be shown once their files are "
                 "rewritten: change the hidden tag in Settings first (or take the tag off them), then make this edit.")


def _hidden_refusal(library, old):
    """HIDDEN_BRANCH, or None: refused when the branch `old` renamed, moved, merged or deleted -- the hidden tag (settings
    HIDDEN_TAG), a tag under it or one above it -- holds photos a viewer is not shown (a delete takes the tag off them, and
    they are shown) (store.library_view.withheld_under, on a read-only connection), before
    any file is written. An empty branch is moved, and the setting follows it (_carry_hidden_tag)."""
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        hidden = library_settings.on(conn)[library_settings.HIDDEN_TAG]
        held = view_store.withheld_under(view_store.withhold(conn, hidden), old)
    finally:
        conn.close()
    return HIDDEN_BRANCH % (old, held, hidden) if held else None


class _Rehearsed(Exception):
    """The edit rehearsed went through; it is rolled back."""


def _tree_refusal(library, old, new, make_target):
    """The PersonInUse the tree edit of `old` onto `new` would raise (the target made first when `make_target`, as _retag does),
    or None: the edit is run in a transaction that is rolled back, so the rule that refuses is the one rule, the tree's
    (taxonomy.move_branch, people.merge_person), and nothing is left behind."""
    def rehearse(conn):
        if make_target:
            taxonomy.add_node(conn, new)
        taxonomy.move_branch(conn, old, new)
        raise _Rehearsed

    try:
        db.write_with_connection(library.path, rehearse, label="tag tree: rehearse %s" % old)
    except _Rehearsed:
        return None
    except person_ids.PersonInUse as why:
        return why
    return None


def _rename_in_place(library, old, new, fields, result, add_up=False):
    """Rewrite the photos carrying the branch `old`, then move it to the free place `new` in the tree (_retag, which orders
    the two). A photo that could not be rewritten keeps the old tag, and the Result fails for it; the tree keeps the old
    name too, until the edit is made again. Returns whether the tree was moved."""
    carrying = list(photos.carrying(library.path, old))
    return _retag(library, old, new, carrying, fields, result, always_move=True, add_up=add_up, rename=True)


#: The most photos a reply names as not rewritten; the rest are counted.
MOST_FAILED = 50


def _name_failed(result, failed):
    """details `failed_photos` ([{"path", "why"}], the first MOST_FAILED: the page is the person's own, as the envelope of
    POST /api/photos/write names the photos it skipped) and `failed_count`, for the photos `failed` ([(path, why)]) that could not be rewritten."""
    listed = result.details.setdefault("failed_photos", [])
    listed.extend({"path": path, "why": str(why)[:200]} for path, why in failed[:max(0, MOST_FAILED - len(listed))])
    result.details["failed_count"] = result.details.get("failed_count", 0) + len(failed)


def _rewrite(library, carrying, old, new, fields):
    """(rewritten, not rewritten, why it was stopped or None, [(path, why)] of the photos that failed) of the photos in
    `carrying` (tagging.replace_tag). A photo whose file is gone is skipped, as one that does not carry the tag.

    The photos come from the index, and the rewrite reads each file first: a photo whose
    file no longer carries the tag is skipped, and its row made to say so. That photo is
    done, not one that could not be rewritten -- counted as one, a delete kept a tag no
    photo carried (docs/findings.md, #44). What is neither rewritten nor skipped -- an
    error, or a photo whose row could not be read -- may still carry it.
    """
    outcome = tagging.replace_tag(library, carrying, old, new, fields)
    return outcome.changed, len(carrying) - outcome.changed - len(outcome.skipped), outcome.refused, outcome.errors


def _count(result, affected, rewritten, add_up):
    """Record the photos an edit touched: added to what the Result holds with `add_up`
    (a person filed in more than one place), else in place of it."""
    if add_up:
        affected += result.details.get("photos_affected", 0)
        rewritten += result.details.get("photos_rewritten", 0)
    result.details.update(photos_affected=affected, photos_rewritten=rewritten)


def _the_tree_spelling(library, tag, own):
    """`tag`, the place a rename, move or merge of the tag `own` takes it to, as the tree spells the levels it holds
    (taxonomy.spelling, the fold every maker of a node makes), so "private" beside Private is Private -- refused as a tag
    already there, or joined by a merge -- never a twin differing only in case. As given when it is `own` or under it: a tag
    renamed to another case of its own name takes the new case."""
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        spelled, _hit = taxonomy.spelling(conn, tag)
    finally:
        conn.close()
    return tag if _under(spelled, own) else spelled


def _under(tag, other):
    """Is `tag` the tag `other`, or under it?"""
    return vocabulary.retag([tag], other)[1]


#: Why the last face root stays (docs/findings.md, #66).
_LAST_FACE_ROOT = ("'%s' is the only root that holds faces: without it, nobody in the library "
                   "is a person. Mark another root as holding faces first.")


def _last_face_root(library, tag):
    """Is `tag` the library's only root that holds faces? Taking it away, or its flag,
    would leave every person a word, so the owner chose that it stays (2026-09-24)."""
    return taxonomy.face_roots(library.path) == [tag]


def _node(library, node_id):
    node = taxonomy.node(library.path, node_id)
    if not node:
        raise NotFound("Tag not found")
    return node


# ---- The word tags, read ------------------------------------------------------------------

def autocomplete(library, withheld=None):
    """Every tag offered while one is typed, alphabetical (vocabulary.tag_sort_key, the order the
    pages show tags in): the tags photos carry and the tree's nodes, less those hidden from
    autocomplete and everything under them (tagpup.core.vocabulary.hidden_by). TagPup's /api/tags. For a viewer
    (`withheld`), less the hidden tag and the tags under it too (store.library_view.withheld_tags)."""
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        found = set()
        for tags in photos.tag_lists(conn):
            found.update(tags)
        found.update(taxonomy.tags(conn))
        hidden = taxonomy.hidden_tags(conn)
        if withheld:
            found -= view_store.withheld_tags(view_store.withhold(conn, withheld), found)
    finally:
        conn.close()
    return sorted((tag for tag in found if not vocabulary.hidden_by(tag, hidden)), key=vocabulary.tag_sort_key)
