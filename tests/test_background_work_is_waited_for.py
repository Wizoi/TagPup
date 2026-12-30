"""Every module that starts background work is waited for by the update's drain, or says why it need not be
(docs/INVARIANTS.md; Integration-and-apps review 2026-10-09, C14).

`tagpup.web.lifecycle.under_way` is the list a drain refuses to end the server beside (long_work): a Suggest run, an index, the
naming of faces, an assignment of faces, the startup migrations. It was a hand list, and a new job joined it only if somebody
remembered. A module under tagpup/jobs or tagpup/services that starts a thread, or has a `running()` of its own, fails here until
`long_work` asks it, or it is listed below with the reason a drain need not wait for it. A module whose work lives on the runtime
is asked through what `under_way` is handed (ASKED_THROUGH_THE_RUNTIME), with the argument that hands it, which `under_way`
must read: a parameter it only declares asks nothing.
"""
import ast
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tagpup.web import lifecycle  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

#: Modules with a thread or a `running()` that long_work does not ask, each with why.
NOT_WAITED_FOR = {
    "tagpup.jobs.recurring": "the recurring jobs and the idle release run on tagpup.runtime.Background, which a drain stops and waits for (Lifecycle.busy)",
    "tagpup.jobs.watching": "the folder watcher is one of Background's tasks, stopped by the drain the same way",
    "tagpup.jobs.gather_fetch": "the gathering fetch is one of Background's tasks: a drain stops it after its item (busy only while stopping), each source's cursor keeping where Fetch again goes on; it writes no library file, only the holding area and the gather file",
    "tagpup.jobs.identify": "the Unknown Faces grid built ahead (BuildAhead) is one of Background's tasks: never busy (a cache); "
                            "the drain's stop sets its stop and does not wait (a daemon that reads only), the build giving up "
                            "at its next progress report and caching nothing after it",
    "tagpup.jobs.resource_watch": "the server's resource watch is one of Background's tasks: never busy (a sampler, "
                                  "which writes only the machine's resource records, never a library or a photo); its "
                                  "stop writes one end record and returns within the drain's deadline, a look held up "
                                  "by a tool left to end at the tool's own deadline",
    "tagpup.services.file_changes": "a settle on a thread is a batch, asked through batches (under_way's batches.sentences; "
                                    "a drain's batches.stop_all stops it at its chunk, or before it begins)",
    "tagpup.services.convert": "a conversion's thread carries a batch of one, asked through batches as a settle's is (its "
                               "stop is ffmpeg's: batches.stop_all kills ffmpeg, the original kept)",
    "tagpup.services.usage": "the usage writer is best effort by decision (docs/plans/usage-statistics-and-edit-audit.md): "
                             "an update never waits for it, and the queue it holds when the process ends is lost; it "
                             "writes only the home's usage file, never a library or a photo",
    "tagpup.services.alerts": "the phone alerts' sender is one of Background's tasks (tagpup.runtime's PHONE_ALERTS), "
                              "never busy: an update waits for no alert; its stop returns at once, a send under way "
                              "ending on its daemon thread within its timeout; it writes nothing",
    "tagpup.services.albums": "Picked for you's prompt thread (_make_prompt_later) makes one text vector and writes only the "
                              "home's prompt vectors file, whole or not at all (tagpup.store.prompt_vectors); cut by the "
                              "process's end it keeps nothing, and the next ask makes it again",
}

#: Modules whose work `under_way` reads from the runtime it is handed, not by calling the module: {module: (the argument of
#: under_way that hands it, why)}.
ASKED_THROUGH_THE_RUNTIME = {
    "tagpup.jobs.indexing": ("queues", "its queues are the runtime's (Runtime.index_queues), handed to under_way as queues"),
}


def modules():
    for folder in ("jobs", "services"):
        for name in sorted(os.listdir(os.path.join(ROOT, "tagpup", folder))):
            if name.endswith(".py") and name != "__init__.py":
                yield "tagpup.%s.%s" % (folder, name[:-3]), os.path.join(ROOT, "tagpup", folder, name)


def starts_background_work(path):
    """Does the module start a thread, or define a module-level `running`?"""
    with open(path, encoding="utf-8") as handle:
        tree = ast.parse(handle.read())
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "Thread":
            return True
    return any(isinstance(node, ast.FunctionDef) and node.name == "running" for node in tree.body)


def asked_by_long_work():
    """The modules `lifecycle.under_way` calls something of (`under_way`, `running`, `bringing_up_to_date`), by their full
    names, and those it is handed the work of by an argument it reads (ASKED_THROUGH_THE_RUNTIME)."""
    with open(lifecycle.__file__, encoding="utf-8") as handle:
        tree = ast.parse(handle.read())
    aliases = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            for each in node.names:
                aliases[each.asname or each.name] = "%s.%s" % (node.module, each.name)
    work = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "under_way")
    read = {node.id for node in ast.walk(work) if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)}
    handed = {argument.arg for argument in work.args.args} & read
    called = {aliases[call.func.value.id] for call in ast.walk(work)
              if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Name)
              and call.func.value.id in aliases}
    return called | {name for name, (argument, _why) in ASKED_THROUGH_THE_RUNTIME.items() if argument in handed}


class EveryJobIsWaitedFor(unittest.TestCase):
    def test_each_module_that_starts_work_is_asked_by_long_work_or_listed_with_a_reason(self):
        asked = asked_by_long_work()
        found = {name for name, path in modules() if starts_background_work(path)}
        self.assertEqual([], sorted(found - asked - set(NOT_WAITED_FOR)),
                         "add the module's running() to lifecycle.long_work, or to NOT_WAITED_FOR with the reason")

    def test_the_list_holds_no_module_that_is_gone_or_asked_already(self):
        found = {name for name, path in modules() if starts_background_work(path)}
        self.assertEqual([], sorted(set(NOT_WAITED_FOR) - found), "listed, but it starts nothing")
        self.assertEqual([], sorted(set(NOT_WAITED_FOR) & asked_by_long_work()), "listed, but long_work asks it")
        self.assertTrue(all(NOT_WAITED_FOR.values()))
        self.assertTrue(all(why for _argument, why in ASKED_THROUGH_THE_RUNTIME.values()))
        self.assertEqual([], sorted(set(ASKED_THROUGH_THE_RUNTIME) - found), "asked through the runtime, but it starts nothing")

    def test_the_scan_sees_the_jobs_long_work_names_today(self):
        asked = asked_by_long_work()
        for name in ("tagpup.jobs.suggestions", "tagpup.jobs.indexing", "tagpup.jobs.naming_faces", "tagpup.services.libraries"):
            self.assertIn(name, asked)


if __name__ == "__main__":
    unittest.main()
