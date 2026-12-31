"""The tag tree's routes, which every page uses: the tag editor is one module both
pages open (web/common/tag-editor.js; docs/ARCHITECTURE.md, phase 7.6).

They were TagPup's alone, on its blueprint, while the Faces page had no way to edit the tree.
Each is thin: it reads the request, calls tagpup.services.tags, and shapes the reply the
editor reads.

A rename or a delete rewrites photos, so what TagPup's page was last shown of a folder
no longer holds: the rewrite moves the photos and taxonomy counters, by which that cache
lets it go (tagpup.web.tagpup_routes.FolderCache), from any page.

A rename or a delete also writes faces' names, which Name faces from tags would write over
while it writes. The Faces page's own writes were refused meanwhile and these were not, on either
port; they ask the same guard now (tagpup.web.faces_page_routes.naming_refusal).
"""
import logging

from flask import Blueprint, jsonify, request

from tagpup.services import tags as tags_service
from tagpup.web import responses, state, faces_page_routes

logger = logging.getLogger(__name__)
routes = Blueprint("taxonomy", __name__)


@routes.get("/api/taxonomy/tree")
def taxonomy_tree():
    try:
        return jsonify(tags_service.tree(state.require(), state.withheld()))
    except Exception as e:
        logger.error("Could not read the tag tree: %s", e, exc_info=True)
        return responses.error(500, str(e))


def _tree_edit(edit):
    """Run an edit of the tag tree (tagpup.services.tags) on the request's library:
    (its Result, None) or (None, the error reply) -- 404 for a node that is not there,
    400 for a request refused, 500 for anything else. The one place a tree edit forgets the cached scans."""
    try:
        result = edit(state.require())
    except responses.ANSWERED as why:
        return None, responses.of(why)
    except Exception as e:
        logger.error("Could not edit the tag tree: %s", e, exc_info=True)
        return None, responses.error(500, str(e))
    if result.refused:
        return None, responses.error(400, result.refused)
    return result, None


@routes.post("/api/taxonomy/create")
def taxonomy_create():
    body = request.get_json(silent=True) or {}
    result, failed = _tree_edit(lambda library: tags_service.create(
        library, body.get("name", ""), body.get("parent_id"), body.get("has_face", 0)))
    if failed:
        return failed
    return jsonify({"success": True, "id": result.details["id"], "tag": result.details["tag"]})


@routes.post("/api/taxonomy/update")
def taxonomy_update():
    body = request.get_json(silent=True) or {}
    tag_id = body.get("id")
    if tag_id is None:
        return responses.error(400, "Missing 'id' parameter")
    _result, failed = _tree_edit(lambda library: tags_service.set_flags(
        library, tag_id, body.get("has_face"), body.get("hidden_from_autocomplete")))
    if failed:
        return failed
    return jsonify({"success": True})


@routes.post("/api/taxonomy/delete-check")
def taxonomy_delete_check():
    body = request.get_json(silent=True) or {}
    tag_id = body.get("tag_id")
    if tag_id is None:
        return responses.error(400, "Missing 'tag_id' parameter")
    try:
        usage = tags_service.usage(state.require(), tag_id)
    except responses.ANSWERED as why:
        return responses.of(why)
    except Exception as e:
        logger.error("Could not count a tag's use: %s", e, exc_info=True)
        return responses.error(500, str(e))
    return jsonify(dict(usage, success=True))


@routes.post("/api/taxonomy/delete-confirm")
def taxonomy_delete_confirm():
    refused = faces_page_routes.naming_refusal(state.current())
    if refused:
        return refused
    body = request.get_json(silent=True) or {}
    tag_id, action = body.get("tag_id"), body.get("action")
    if tag_id is None or not action:
        return responses.error(400, "Missing parameters")
    def delete(library):
        with state.fields(library) as fields:
            return tags_service.delete(library, tag_id, action, body.get("target_tag"), fields, force=bool(body.get("force")))
    result, failed = _tree_edit(delete)
    if failed:
        return failed
    reply = {"success": result.ok, "photos_affected": result.details["photos_affected"],
             "photos_rewritten": result.details["photos_rewritten"]}
    if not result.ok:
        reply["error"] = result.message()
    return jsonify(reply)


@routes.post("/api/taxonomy/rename")
def taxonomy_rename():
    refused = faces_page_routes.naming_refusal(state.current())
    if refused:
        return refused
    body = request.get_json(silent=True) or {}
    tag_id, new_name = body.get("tag_id"), str(body.get("new_name") or "").strip()
    if tag_id is None or not new_name:
        return responses.error(400, "Missing parameters")
    def rename(library):
        with state.fields(library) as fields:
            return tags_service.rename(library, tag_id, new_name, fields)
    result, failed = _tree_edit(rename)
    if failed:
        return failed
    # The tree has the new name once every photo is rewritten; one that could not be keeps the old, and so does the tree.
    if not result.ok and not result.changed:
        return faces_page_routes.not_renamed(result)
    reply = {"success": True, "photos_affected": result.details["photos_affected"],
             "photos_rewritten": result.details["photos_rewritten"]}
    if not result.ok:
        reply["warning"] = result.message()
        reply["failed"] = result.details.get("failed_photos", [])
    return jsonify(reply)
