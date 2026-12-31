/**
 * The replies the page's write routes make, as the real routes made them (tests/frontend/fixtures/*_replies.json, each
 * written by the Python test that names it, page_fixtures.hold_to), and the one rule of a page test's fake server: a
 * write route's reply is one of those shapes, never a reply spelled by hand that no route makes (#3342). Every `wrong`
 * of the photos-written cuts agreed with a reply spelled in the test that shipped it (#3326, #3330).
 *
 * The shape of a reply is its status and the names of its fields, and the names of the fields of each photo it names in
 * `written` and in `errors`: the values are the test's own (its paths, stamps and tags), the fields are the server's. A
 * field a route adds only when it happened (a tag write's `named_faces`, `unnamed_faces`, `renamed_faces`) is accepted
 * only once a real reply carrying it is in the route's fixture. A reply of another shape fails its test file
 * (harness.mjs FakeServer), naming the route and the shapes the route makes.
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const FIXTURES = path.join(path.dirname(fileURLToPath(import.meta.url)), "fixtures");
const read = (name) => JSON.parse(fs.readFileSync(path.join(FIXTURES, name), "utf8"));

/** The {status, reply} entries of a fixture laid out {name: {status, reply}} (tags, rename, delete). */
const named = (entries) => Object.values(entries);

/** save_replies.json holds its statuses apart ({status: {name: code}, name: reply}); a turn's reply is the rotate route's. */
function saves() {
  const { status, ...replies } = read("save_replies.json");
  return Object.entries(replies).filter(([name]) => name !== "rotated_picture_changed")
    .map(([name, reply]) => ({ status: status[name], reply }));
}

/** The path of a request's URL, without its query: "/library/api/clip/converted". */
const pathOf = (url) => url.split("?")[0];

/** A request to the route whose path ends in `tail` ("api/photo/delete"), by `method`. */
const at = (tail, method) => (url, how) => how === method && pathOf(url).endsWith(tail);

/** A request to the one write entry point (POST /api/photos/write) of the op `op`. */
const write = (op) => (url, how, body) => at("api/photos/write", "POST")(url, how) && Boolean(body) && body.op === op;

const CONVERT = read("convert_replies.json");

/**
 * A bulk edit's replies (POST /api/library/bulk-edit): the page's (bulk_edit_replies.json, tests/test_bulk_edits.py
 * RepliesForThePage: a tags and a people edit naming what each photo holds now in `written`, a shift naming none, an edit
 * refused) and the strip's (batches.json, tests/test_batch_strip_replies.py: a Delete, a stop part-way, a refusal).
 */
function bulkEdits() {
  const strip = read("batches.json");
  const written = ["deleted", "deleted_for_good", "deleted_with_missing", "stopped_reply", "share_stopped_reply"]
    .map((name) => ({ status: 200, reply: strip[name] }));
  const refused = ["queue_full", "over_the_cap", "cancelled_before_it_began"]
    .map((name) => ({ status: strip[name].status, reply: strip[name].body }));
  return [...named(read("bulk_edit_replies.json")), ...written, ...refused];
}
/** The hides' and unhides' replies (today_hiding_replies.json, tests/test_opening_today.py), by name. */
const HIDING = read("today_hiding_replies.json");
const hiding = (...names) => names.map((name) => HIDING[name]);
/** The Gather view's replies (gather_replies.json, tests/test_a_gathering_fetched_reviewed_and_imported.py), by name. */
const GATHER = read("gather_replies.json");
const gather = (...names) => names.map((name) => GATHER[name]);
/** The Gather view's way in (gather_start_replies.json, tests/test_the_gathering_start_replies.py), by name. */
const START = read("gather_start_replies.json");
const start = (...names) => names.map((name) => START[name]);

/**
 * The page's write routes: what a request to each is, and the replies the real route made. A route listed here is
 * answered by a test only from its fixture (harness.mjs saved, savedAs, notSaved, changedOnDisk, taggedAs,
 * tagFiles, renamedAs, deletedAs, convertedAs; view-page.mjs editReply). Rotate (POST /api/photo/rotate) and one photo's Smart Rename are not
 * yet here: no fixture holds their plain replies.
 */
export const WRITE_ROUTES = [
  { route: "a save (POST /api/photos/write, op set)", is: write("set"), replies: saves() },
  { route: "a tag change (POST /api/photos/write, op tags)", is: write("tags"), replies: named(read("tags_replies.json")) },
  { route: "a folder's Smart Rename (POST /api/folder/rename-photos)", is: at("api/folder/rename-photos", "POST"),
    replies: named(read("rename_replies.json")) },
  { route: "a Delete (POST /api/photo/delete)", is: at("api/photo/delete", "POST"), replies: named(read("delete_replies.json")) },
  { route: "a Convert (POST /api/clip/convert)", is: at("api/clip/convert", "POST"), replies: named(CONVERT.start) },
  { route: "a Convert's end (GET /api/clip/converted)", is: at("api/clip/converted", "GET"), replies: named(CONVERT.end) },
  { route: "a bulk edit (POST /api/library/bulk-edit)", is: at("api/library/bulk-edit", "POST"), replies: bulkEdits() },
  { route: "a hide from Today (POST /api/today/hide)", is: at("api/today/hide", "POST"),
    replies: hiding("hide", "hide_again", "hide_person", "hide_day", "refused") },
  { route: "an unhide (POST /api/today/unhide)", is: at("api/today/unhide", "POST"), replies: hiding("unhide") },
  { route: "a gathering's decision (POST /api/gather/decide)", is: at("api/gather/decide", "POST"),
    replies: gather("decide", "decide_finished") },
  { route: "a gathering's review (POST /api/gather/describe)", is: at("api/gather/describe", "POST"),
    replies: gather("describe", "describe_skipped", "describe_refused") },
  { route: "a gathering's import (POST /api/gather/import)", is: at("api/gather/import", "POST"),
    replies: [...gather("import_cut_off", "import_indexed", "import_folder_gone"), ...start("save_planned_there"),
      ...named(read("gather_new_folder_replies.json"))] },
  { route: "a gathering's Choose the folder (POST /api/gather/folder)", is: at("api/gather/folder", "POST"),
    replies: [...gather("folder", "folder_refused"), ...start("choose_planned_there")] },
  { route: "a gathering's Fetch again (POST /api/gather/fetch)", is: at("api/gather/fetch", "POST"),
    replies: [...gather("fetch"), ...start("onedrive_bring_in")] },
  { route: "a gathering's Finish (POST /api/gather/finish)", is: at("api/gather/finish", "POST"),
    replies: gather("finish", "finish_indexed", "finish_not_saved", "finish_fetching", "finish_taking_in") },
  { route: "a gathering's Cancel (POST /api/gather/cancel)", is: at("api/gather/cancel", "POST"),
    replies: gather("cancel", "cancel_ended") },
  { route: "a gathering's Change dates (POST /api/gather/dates)", is: at("api/gather/dates", "POST"),
    replies: gather("dates", "dates_refused") },
  { route: "a gathering's Create (POST /api/gather/create)", is: at("api/gather/create", "POST"),
    replies: start("create", "create_open", "create_refused", "create_folder_there") },
  { route: "a OneDrive connection's folder chosen once (POST /api/gather/onedrive/choose)",
    is: at("api/gather/onedrive/choose", "POST"), replies: start("onedrive_choose", "onedrive_choose_kept") },
  { route: "a Google Picker session (POST /api/gather/google/session)", is: at("api/gather/google/session", "POST"),
    replies: start("google_session", "google_sign_in_again") },
  { route: "a drop link made (POST /api/drop/make)", is: at("api/drop/make", "POST"), replies: start("drop_make") },
];

/**
 * The replies every route makes beside its own: a write that raised, 500, and a share that did not answer, 503
 * ({success, error}: tagpup/web/responses.py error and of); and the server turning a request away while it updates (503
 * {success, updating, error}: tagpup/web/libraries.py _refuse_updating).
 */
const EVERY_ROUTE = [
  { status: 500, reply: { success: false, error: "" } },
  { status: 503, reply: { success: false, error: "" } },
  { status: 503, reply: { success: false, updating: true, error: "" } },
];

const fieldsOf = (object) => Object.keys(object || {}).sort().join(",");

/** The field lists the photos of `part` ("written" or "errors") have in a route's real replies. */
function partsOf(replies, part) {
  const lists = new Set();
  for (const { reply } of replies) {
    const held = reply && reply[part];
    for (const each of Array.isArray(held) ? held : Object.values(held || {})) lists.add(fieldsOf(each));
  }
  return lists;
}

/**
 * Why the reply `payload` (with `status`) to the request (url, method, body) is one no route makes, or null: it is not
 * a write route's, or its shape is one of the route's real replies' or one every route makes.
 */
export function unmadeReply(url, method, body, status, payload) {
  const route = WRITE_ROUTES.find((each) => each.is(url, method, body));
  if (!route) return null;
  const fields = fieldsOf(payload);
  const made = [...route.replies, ...EVERY_ROUTE];
  if (!made.some((each) => (each.status ?? 200) === status && fieldsOf(each.reply) === fields)) {
    const shapes = [...new Set(route.replies.map((each) => `${each.status ?? 200} {${fieldsOf(each.reply)}}`))].join("; ");
    return `${route.route}: the reply ${status} {${fields}} is not one the route makes (${shapes})`;
  }
  for (const part of ["written", "errors"]) {
    const held = payload[part];
    const lists = partsOf(route.replies, part);
    for (const each of Array.isArray(held) ? held : Object.values(held || {})) {
      if (!lists.has(fieldsOf(each))) {
        return `${route.route}: a photo of its \`${part}\` has {${fieldsOf(each)}}, which no reply of the route has `
          + `(${[...lists].map((l) => `{${l}}`).join("; ")})`;
      }
    }
  }
  return null;
}
