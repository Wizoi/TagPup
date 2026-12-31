"""A route says what failed only through tagpup.web.responses (Integration, guard; docs/plans/door-hardening.md, DH7): the
text of an exception it caught -- an OSError names the file, the share and the home's folders; a database error the
library's file -- reaches an answer only through responses.told, which says one fixed sentence and a reference at a
remote door, or as a failure's status (a 5xx but 503), which responses.error says through it. A 503 is try again, said
as written: an exception's text in one goes through told too. Logging it, raising from it and asking its kind are not
answers.

A route that answers a caught exception as a 500 logs it at ERROR itself: a reply returned is seen by no handler of
Flask's, and told's own line is a warning, so Activity's error count would miss the failure.

Read from the source of every module of tagpup/web: a handler of a kind whose text the code did not write (Exception,
BaseException, OSError and its kinds, RuntimeError, sqlite3's) that puts the exception in anything else fails here,
named by file and line. A refusal the services raise (tagpup.core.result's, the links', a sign-in provider's) is a
sentence written for the person and is not read here. The exception itself appended to a list (`failed.append(error)`,
a server's loop keeping it to raise) says no text and passes; its text put there is read.
"""
import ast
import builtins
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "tagpup", "web")

#: The kinds whose text is the system's, not a sentence the code wrote.
RAW = frozenset({"Exception", "BaseException", "RuntimeError"} | {
    name for name, kind in vars(builtins).items() if isinstance(kind, type) and issubclass(kind, OSError)})
LOGGING = frozenset({"debug", "info", "warning", "error", "exception", "critical", "log"})
AT_ERROR = frozenset({"error", "exception", "critical"})
#: What may be asked of a caught exception without saying its text: its numbers, its kind, and the system's sentence for
#: its number ("Access is denied"), which names no file (the file is its `filename`).
ASKED = frozenset({"errno", "winerror", "strerror", "__class__", "__name__"})
#: The calls that put what they are given in words or in an answer: a reply (responses', Flask's) or a refusal a route
#: raises for responses.of to say.
WORDS = frozenset({"str", "repr", "format", "error", "abort", "jsonify", "of", "abort_with", "refused", "make_response",
                   "Response", "Refused", "NotFound", "Conflict", "Unavailable", "_plain", "append"})


def _names(node):
    """The kind names of an except clause's type: `OSError`, `sqlite3.Error` -> `sqlite3.Error`, a tuple of them."""
    if node is None:
        return {"BaseException"}
    if isinstance(node, ast.Tuple):
        return set().union(*(_names(each) for each in node.elts))
    if isinstance(node, ast.Name):
        return {node.id}
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
        return {"%s.%s" % (node.value.id, node.attr)}
    return set()


def _raw(handler):
    return any(name in RAW or name.startswith("sqlite3.") for name in _names(handler.type))


def _called(node):
    func = node.func
    return func.attr if isinstance(func, ast.Attribute) else func.id if isinstance(func, ast.Name) else None


def _a_failure_status(call):
    first = call.args[0] if call.args else None
    return isinstance(first, ast.Constant) and isinstance(first.value, int) and first.value >= 500 \
        and first.value != 503


def _logs(call):
    func = call.func
    if not (isinstance(func, ast.Attribute) and func.attr in LOGGING):
        return False
    owner = func.value
    named = owner.id if isinstance(owner, ast.Name) else owner.attr if isinstance(owner, ast.Attribute) else ""
    return "log" in named.lower()


def _keeps(call, name):
    """Whether `call` appends the exception itself, not its text: kept, to be raised or asked of later."""
    return _called(call) == "append" and len(call.args) == 1 \
        and isinstance(call.args[0], ast.Name) and call.args[0].id == name


def _unlogged(handler):
    """Whether `handler` answers a 500 and logs nothing at ERROR."""
    calls = [node for statement in handler.body for node in ast.walk(statement) if isinstance(node, ast.Call)]
    return any(_called(call) == "error" and _a_failure_status(call) for call in calls) \
        and not any(_logs(call) and call.func.attr in AT_ERROR for call in calls)


def _said(handler, path):
    """Where `handler`'s exception is put in words or in an answer (a str, a %, an f-string, a dict, an error, a refusal)
    but through told, a failure status, a log, a raise's cause or a question of its kind: "path:line" each."""
    name = handler.name
    found = []

    def visit(node, safe, worded):
        if isinstance(node, ast.Call):
            called = _called(node)
            if called in ("told", "isinstance", "type") or _logs(node) or (
                    called in ("error", "abort") and _a_failure_status(node)):
                safe = True
            elif called in WORDS and not _keeps(node, name):
                worded = True
        elif isinstance(node, (ast.JoinedStr, ast.Dict)) or (isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod)):
            worded = True
        elif isinstance(node, ast.Assign) and any(isinstance(target, ast.Subscript) for target in node.targets):
            worded = True   # entry["error"] = e
        if isinstance(node, ast.Raise) and node.cause is not None:   # `from e`: the cause, kept for the log
            if node.exc is not None:
                visit(node.exc, safe, worded)
            return
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == name \
                and node.attr in ASKED:
            return
        if isinstance(node, ast.Name) and node.id == name and isinstance(node.ctx, ast.Load) and worded and not safe:
            found.append("%s:%d" % (os.path.relpath(path, ROOT).replace(os.sep, "/"), node.lineno))
        for child in ast.iter_child_nodes(node):
            visit(child, safe, worded)

    for statement in handler.body:
        visit(statement, False, False)
    return found


def handlers():
    """(path, handler) of every except clause of tagpup/web."""
    for folder, _dirs, files in os.walk(WEB):
        for file in sorted(files):
            if not file.endswith(".py"):
                continue
            path = os.path.join(folder, file)
            with open(path, encoding="utf-8") as handle:
                tree = ast.parse(handle.read(), path)
            for node in ast.walk(tree):
                if isinstance(node, ast.ExceptHandler):
                    yield path, node


def said_anywhere():
    return [each for path, node in handlers() if node.name and _raw(node) for each in _said(node, path)]


def unlogged_anywhere():
    return ["%s:%d" % (os.path.relpath(path, ROOT).replace(os.sep, "/"), node.lineno)
            for path, node in handlers() if _unlogged(node)]


class ARouteTellsAFailureThroughResponses(unittest.TestCase):
    def test_no_route_says_an_exceptions_own_text_but_through_told(self):
        self.assertEqual([], said_anywhere())

    def test_a_route_that_answers_a_500_logs_it_at_error(self):
        self.assertEqual([], unlogged_anywhere())

    def test_the_guard_sees_a_500_logged_nowhere_or_only_as_a_warning(self):
        for line in ("pass", "logger.warning('x %s', e)"):
            source = ("def route():\n    try:\n        pass\n    except Exception as e:\n"
                      "        %s\n        return responses.error(500, str(e))\n" % line)
            handler = [node for node in ast.walk(ast.parse(source)) if isinstance(node, ast.ExceptHandler)][0]
            self.assertTrue(_unlogged(handler), line)

    def test_the_exception_kept_is_no_answer_but_its_text_in_a_list_is(self):
        for kept, seen in (("failed.append(error)", 0), ("unread.append(str(error))", 1),
                           ("unread.append({'error': error})", 1)):
            source = "try:\n    pass\nexcept BaseException as error:\n    %s\n" % kept
            handler = [node for node in ast.walk(ast.parse(source)) if isinstance(node, ast.ExceptHandler)][0]
            self.assertEqual(seen, len(_said(handler, os.path.join(ROOT, "route.py"))), kept)

    def test_the_guard_sees_an_answer_that_says_the_text(self):
        source = ("def route():\n    try:\n        pass\n    except OSError as e:\n"
                  "        logger.warning('x %s', e)\n        return responses.error(400, str(e))\n")
        handler = [node for node in ast.walk(ast.parse(source)) if isinstance(node, ast.ExceptHandler)][0]
        self.assertEqual(["route.py:6"], [each.replace(os.sep, "/").split("/")[-1] for each in
                                          _said(handler, os.path.join(ROOT, "route.py"))])

    def test_the_guard_sees_a_try_again_that_says_the_text(self):
        source = ("def route():\n    try:\n        pass\n    except OSError as e:\n"
                  "        return responses.error(503, 'Could not: %s' % e)\n")
        handler = [node for node in ast.walk(ast.parse(source)) if isinstance(node, ast.ExceptHandler)][0]
        self.assertEqual(["route.py:5"], [each.replace(os.sep, "/").split("/")[-1] for each in
                                          _said(handler, os.path.join(ROOT, "route.py"))])

    def test_told_a_failure_status_and_a_log_pass(self):
        source = ("def route():\n    try:\n        pass\n    except Exception as e:\n"
                  "        logger.error('x %s', e)\n        listed = {'error': responses.told(e)}\n"
                  "        return responses.error(500, str(e))\n")
        handler = [node for node in ast.walk(ast.parse(source)) if isinstance(node, ast.ExceptHandler)][0]
        self.assertEqual([], _said(handler, os.path.join(ROOT, "route.py")))


if __name__ == "__main__":
    unittest.main()
