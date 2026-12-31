"""tools/retro_metrics.py counts a tiny git repository and a fake transcript folder made here, and keeps no text of a
transcript: a canary in a message's text, a tool's input, a user's record, a compaction's record and a subagent's meta
file (its description, its request, a branch name that is not a worktree-agent one) is in none of its outputs. Before a
merge the main session runs its --branch guard: a branch adding over the budget fails unless allowed."""
import contextlib
import datetime
import io
import json
import os
import shutil
import stat
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, ROOT)
import retro_metrics  # noqa: E402
from tagpup.core import processes  # noqa: E402

CANARY = "CANARY-Wrenna-Pellishaw-7731"
DAY = datetime.date
IN_THE_WINDOW = DAY(2026, 10, 2)


def _remove(path):
    def writable(func, name, _exc):
        os.chmod(name, stat.S_IWRITE)
        func(name)
    shutil.rmtree(path, onerror=writable)


class ARepository:
    def __init__(self, folder):
        self.folder = folder
        self.git("init", "-q", "-b", "main")

    def git(self, *args, when=None):
        env = dict(os.environ)
        if when:
            env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = when + "T12:00:00"
        done = processes.run(["git", "-C", self.folder, "-c", "user.name=Tess Tarrow", "-c",
                              "user.email=tess@example.invalid", "-c", "commit.gpgsign=false", *args],
                             capture_output=True, text=True, env=env)
        assert done.returncode == 0, done.stderr
        return done.stdout

    def write(self, path, text):
        full = os.path.join(self.folder, *path.split("/"))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)

    def commit(self, when, subject, *changes, remove=()):
        for path, text in changes:
            self.write(path, text)
            self.git("add", path)
        for path in remove:
            self.git("rm", "-q", path)
        self.git("commit", "-q", "-m", subject, when=when)


HEAD = "| # | Found | Finding | Status |\n|---|---|---|---|\n"


def build_repository(folder):
    repo = ARepository(folder)
    repo.commit("2026-10-01", "before the window", ("tagpup/a.py", "x = 1\n" * 10),
                ("tests/test_a.py", "def test_one():\n    pass\ndef test_two():\n    pass\n"),
                ("docs/findings.md", HEAD + "| 1 | 2026-10-01 | wrong: a thing | open |\n"))
    repo.git("branch", "worktree-agent-cafe")   # a worker that committed nothing on its own branch
    repo.commit("2026-10-02", "code and a lifted test\n\nCo-Authored-By: Fable Model 9 <f@example.invalid>",
                ("tagpup/a.py", "x = 1\n" * 15),
                ("tests/test_b.py", '"""' + "Lift" + 'ed: test_one"""\ndef test_three():\n    pass\n'))
    repo.git("checkout", "-q", "-b", "worktree-agent-abc1")
    repo.commit("2026-10-02", "a worker's change", ("web/x.js", "a;\nb;\nc;\n"))
    repo.git("checkout", "-q", "main")
    repo.git("merge", "-q", "--no-ff", "worktree-agent-abc1", "-m", "Merge worktree-agent-abc1: a thing",
             when="2026-10-03")
    repo.commit("2026-10-03", "findings only",
                ("docs/findings.md", HEAD + "| 1 | 2026-10-01 | wrong: a thing | fixed: abc |\n"
                 "| 2 | 2026-10-03 | wrong (once a library is switched): the reviewer saw it | open |\n"),
                ("docs/history/findings_closed_0001-0250.md", HEAD + "| 3 | 2026-10-02 | low: x | obsolete: gone |\n"))
    repo.commit("2026-10-03", "Revert the first test", remove=["tests/test_a.py"])
    repo.commit("2026-10-05", "after the window", ("tagpup/b.py", "y = 2\n"))
    repo.git("branch", "worktree-agent-f00d")   # its tip is the trunk's, committed after its run began
    repo.git("checkout", "-q", "-b", "worktree-agent-dead")   # a worker's branch, never merged: +4 -10
    repo.commit("2026-10-05", "a big change", ("tagpup/a.py", "x = 1\n" * 5), ("web/y.js", "a;\n" * 4))
    repo.git("checkout", "-q", "main")
    return repo


def at_noon(day):
    return datetime.datetime(day.year, day.month, day.day, 12).astimezone().isoformat()


def build_transcripts(folder):
    def record(kind, model, out, msg_id, day=IN_THE_WINDOW, sidechain=False, entrypoint="claude-vscode", **usage):
        return {"type": kind, "timestamp": at_noon(day), "sessionId": "s-1", "isSidechain": sidechain,
                "entrypoint": entrypoint,
                "message": {"id": msg_id, "model": model, "role": kind,
                            "content": [{"type": "text", "text": CANARY},
                                        {"type": "tool_use", "input": {"file_path": CANARY}}],
                            "usage": dict({"input_tokens": 10, "output_tokens": out, "cache_creation_input_tokens": 100,
                                           "cache_read_input_tokens": 1000}, **usage)}}
    main = [record("assistant", "claude-opus-test", 5, "m1"), record("assistant", "claude-opus-test", 20, "m1"),
            {"type": "user", "timestamp": at_noon(DAY(2026, 10, 2)), "message": {"content": CANARY}},
            record("assistant", "claude-opus-test", 99, "m2", day=DAY(2026, 9, 30))]
    main.append(compaction("auto", 170000))
    os.makedirs(os.path.join(folder, "s-1", "subagents"))
    files = [("s-1.jsonl", main)]
    for agent, kind, branch, stopped, calls in SUBAGENTS:
        records = [record("assistant", "fable-test-1", 2, "%s-%d" % (agent, n), sidechain=True, input_tokens=1,
                          entrypoint=CANARY if agent == "a4" else "claude-vscode",
                          cache_creation_input_tokens=0, cache_read_input_tokens=0) for n in range(calls)]
        if agent == "a1":
            records.append(compaction("manual", 90000))
        if agent in CWDS:   # a record's cwd, as the harness writes it: where the agent ran
            records.insert(0, {"type": "user", "timestamp": at_noon(IN_THE_WINDOW), "cwd": CWDS[agent],
                               "message": {"content": CANARY}})
        files.append(("s-1/subagents/agent-%s.jsonl" % agent, records))
        meta = {"description": CANARY, "requestShape": CANARY, "toolUseId": "toolu_1",
                "spawnDepth": 1, "requestNonInteractive": True}
        if kind:
            meta["agentType"] = kind
        if branch:
            meta.update(worktreeBranch=branch, spawnedWithWorktree=True, worktreePath="C:/wt/" + CANARY)
        if stopped:
            meta["stoppedByUser"] = True
        with open(os.path.join(folder, "s-1", "subagents", "agent-%s.meta.json" % agent), "w", encoding="utf-8") as h:
            json.dump(meta, h)
    for path, records in files:
        with open(os.path.join(folder, *path.split("/")), "w", encoding="utf-8") as handle:
            handle.write("\n".join(json.dumps(r) for r in records) + "\nnot json " + CANARY + "\n")


def compaction(trigger, before):
    return {"type": "system", "subtype": "compact_boundary", "timestamp": at_noon(IN_THE_WINDOW), "sessionId": "s-1",
            "content": CANARY, "compactMetadata": {"trigger": trigger, "preTokens": before, "postTokens": 9,
                                                   "preservedSegment": {"note": CANARY}}}


#: (agent, agentType, worktreeBranch, stoppedByUser, calls): one subagent of the fake session each, 3 tokens a call.
SUBAGENTS = (("a1", "tagpup-reviewer", None, False, 1), ("a2", "tagpup-worker", "worktree-agent-abc1", False, 2),
             ("a3", "tagpup-worker", "worktree-agent-beef", True, 1), ("a4", "general-purpose", "f-" + CANARY, False, 1),
             ("a5", "tagpup-worker-small", "worktree-agent-dead", False, 1),
             ("a6", "tagpup-worker-small", "worktree-agent-cafe", False, 1),
             ("a7", "tagpup-worker", "worktree-agent-f00d", False, 1),
             ("a8", "tagpup-quick-reviewer", None, False, 1), ("a9", "tagpup-owner-data", None, False, 1),
             ("a10", "tagpup-worker-small", None, False, 1),
             ("a11", "tagpup-security-reviewer", None, False, 1), ("a12", "tagpup-orchestrator", None, False, 2),
             ("a13", None, None, False, 1), ("a14", "odd " + CANARY, None, False, 1))


#: The folder a subagent ran in, where its meta file names no branch: a worktree, the main checkout, a folder that
#: is not an agent's worktree.
CWDS = {"a1": "C:\\repos\\app\\.claude\\worktrees\\agent-abc1", "a8": "C:\\repos\\app",
        "a9": "C:\\repos\\app\\.claude\\worktrees\\trial-" + CANARY}


class WhereItLooks(unittest.TestCase):
    def test_a_worktree_counts_the_transcripts_of_its_main_checkout(self):
        home = tempfile.mkdtemp(prefix="retro_where_")
        self.addCleanup(_remove, home)
        main = os.path.join(home, "Some Checkout")
        tree = os.path.join(main, ".claude", "worktrees", "a-branch")
        os.makedirs(os.path.join(main, ".git", "worktrees", "a-branch"))
        os.makedirs(tree)
        with open(os.path.join(tree, ".git"), "w", encoding="utf-8") as handle:
            handle.write("gitdir: %s\n" % os.path.join(main, ".git", "worktrees", "a-branch"))
        self.assertEqual((main, main), (retro_metrics.main_checkout(tree), retro_metrics.main_checkout(main)))
        self.assertEqual(os.path.basename(retro_metrics.transcripts_of(main)),
                         "".join(c if c.isalnum() else "-" for c in main))


class TheCountersOfAKnownWindow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home = tempfile.mkdtemp(prefix="retro_metrics_")
        cls.repo = os.path.join(cls.home, "repo")
        cls.transcripts = os.path.join(cls.home, "transcripts")
        os.makedirs(cls.repo)
        build_repository(cls.repo)
        build_transcripts(cls.transcripts)
        cls.out, cls.json = os.path.join(cls.home, "r.md"), os.path.join(cls.home, "r.json")
        retro_metrics.main(["--repo", cls.repo, "--rev", "main", "--transcripts", cls.transcripts, "--since",
                            "2026-10-02", "--until", "2026-10-03", "--out", cls.out, "--json", cls.json])
        with open(cls.json, encoding="utf-8") as handle:
            cls.report = json.load(handle)

    @classmethod
    def tearDownClass(cls):
        _remove(cls.home)

    def test_git(self):
        g = self.report["git"]
        self.assertEqual((5, 1), (g["commits"], g["merges"]))
        self.assertEqual({"code": [8, 0], "tests": [3, 4]}, {k: g["lines"][k] for k in ("code", "tests")})
        self.assertEqual(["2026-10-02", "2026-10-03"], list(g["per_day"]))
        self.assertEqual({"code": 10, "tests": 4}, {k: g["lines_in_tree"]["start"][k] for k in ("code", "tests")})
        self.assertEqual({"code": 18, "tests": 3}, {k: g["lines_in_tree"]["end"][k] for k in ("code", "tests")})
        self.assertEqual((1, 1, 1, 4), (g["worktree_merges"], g["reverts"], g["findings_only_commits"],
                                        g["files_changed_outside_docs"]))
        self.assertEqual({"Fable Model 9": 1, "(no trailer)": 4}, g["trailers"])

    def test_a_trunk_whose_history_begins_in_the_window_is_counted_from_its_first_commit(self):
        # Retro 2026-12-18: the repository was re-rooted at a public release inside the window, and the window was
        # counted from the empty tree: the whole project as one window's work, every finding ever closed in it.
        out = os.path.join(self.home, "rooted.json")
        retro_metrics.main(["--repo", self.repo, "--rev", "main", "--transcripts", self.transcripts, "--since",
                            "2026-09-30", "--until", "2026-10-02", "--out", os.path.join(self.home, "rooted.md"),
                            "--json", out])
        with open(out, encoding="utf-8") as handle:
            r = json.load(handle)
        root = ARepository(self.repo).git("rev-list", "--max-parents=0", "main").strip()
        self.assertEqual((root, root), (r["window"]["root"], r["window"]["start"]))
        self.assertEqual((1, [5, 0]), (r["git"]["commits"], r["git"]["lines"]["code"]), "the root's 10 lines not counted")
        self.assertEqual(0, r["findings"]["closed"], "a row closed before the root is not closed in the window")

    def test_findings(self):
        f = self.report["findings"]
        self.assertEqual((2, {"2026-10-02": 1, "2026-10-03": 1}, {"wrong": 1, "low": 1}),
                         (f["opened"], f["opened_per_day"], f["opened_per_severity"]))
        self.assertEqual((2, {"fixed": 1, "obsolete": 1}), (f["closed"], f["closed_per_kind"]))
        self.assertEqual((1, 3, 1, 1), (f["open_now"], f["highest"], f["opened_naming_review_or_owner"],
                                        f["closed_obsolete_or_stale"]))
        self.assertEqual({"lines": 4, "open_rows": 1}, f["findings_md_per_day"]["2026-10-03"])

    def test_tests(self):
        t = self.report["tests"]
        self.assertEqual(({"files": 1, "test_files": 1, "def_test": 2}, {"files": 1, "test_files": 1, "def_test": 1}),
                         (t["start"], t["end"]))
        self.assertEqual((1, 1, 1), (t["files_added"], t["files_deleted"], t["lifted_lines"]))

    def test_usage(self):
        u = self.report["usage"]
        opus, fable = u["per_model"]["claude-opus-test"], u["per_model"]["fable-test-1"]
        self.assertEqual((1, 10, 20, 100, 1000), (opus["turns"], opus["input_tokens"], opus["output_tokens"],
                                                  opus["cache_creation_input_tokens"], opus["cache_read_input_tokens"]))
        self.assertEqual(0, opus["large_context"])
        self.assertEqual((16, 16, 32, False), (fable["turns"], fable["input_tokens"], fable["output_tokens"],
                                             fable["priced"]))
        self.assertAlmostEqual(10 * 5e-6 + 20 * 25e-6 + 100 * 5e-6 * 1.25 + 1000 * 5e-6 * 0.1, u["cost_low"])
        self.assertAlmostEqual(3 * (10 * 5e-6 + 20 * 25e-6 + 100 * 5e-6 * 1.25 + 1000 * 5e-6 * 0.1), u["cost_high"])
        self.assertEqual(({"2026-10-02": 1}, {"2026-10-02": 14}, {"main": 1130, "subagent": 48}, ["fable-test-1"]),
                         (u["sessions_per_day"], u["subagent_files_per_day"], u["tokens_main_vs_subagent"],
                          u["unpriced_models"]))

    def test_agent_types_branches_and_the_runs_the_owner_stopped(self):
        a = self.report["usage"]["agents"]
        kinds = {t: (v["runs"], v["calls"], v["tokens"]) for t, v in a["by_agent_type"].items() if v["calls"]}
        self.assertEqual({"main session": (1, 1, 1130), "tagpup-worker": (3, 4, 12),
                          "tagpup-worker-small": (3, 3, 9), "tagpup-reviewer": (1, 1, 3),
                          "tagpup-quick-reviewer": (1, 1, 3), "tagpup-owner-data": (1, 1, 3),
                          "general-purpose": (1, 1, 3), "tagpup-security-reviewer": (1, 1, 3),
                          "tagpup-orchestrator": (1, 2, 6), "other": (2, 2, 6)}, kinds)
        self.assertEqual("main session", next(iter(a["by_agent_type"])))
        self.assertEqual((12, 21), (a["review"]["tokens"], a["work"]["tokens"]),
                         "the security reviewer is review work; the orchestrator is neither")
        self.assertEqual({"worktree-agent-abc1": ("merged", 9), "worktree-agent-beef": ("no merge found", 3),
                          "worktree-agent-dead": ("open", 3), "worktree-agent-cafe": ("nothing to merge", 3),
                          "worktree-agent-f00d": ("fast-forward", 3),
                          retro_metrics.OTHER_BRANCH: ("not a worktree branch", 3)},
                         {b: (v["state"], v["tokens"]) for b, v in a["by_branch"].items()})
        self.assertEqual((1, 9), (a["branches_per_state"]["merged"]["branches"],
                                  a["branches_per_state"]["merged"]["tokens"]))
        loose = a["branches_per_state"][retro_metrics.NO_BRANCH]
        self.assertEqual((1, 3), (loose["runs"], loose["tokens"]), "a worker tied to no branch is a state of its own")
        self.assertEqual({"worktree-agent-abc1": 1}, {b: v["review_runs"] for b, v in a["by_branch"].items()
                                                      if v["review_runs"]},
                         "the reviewer that ran in a branch's worktree is that branch's review run; the one that ran "
                         "in the main checkout and the one in a folder that is no agent's worktree are tied to none")
        self.assertEqual((1, 1, 3), tuple(a["stopped_by_the_owner"][k] for k in ("runs", "calls", "tokens")))

    def test_a_subagent_resumed_in_a_later_session_has_a_transcript_and_no_meta_file(self):
        # Seen 2026-10-17: a worker resumed after /clear left agent-<id>.jsonl with no agent-<id>.meta.json beside it.
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "agent-abc1.jsonl")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(json.dumps({"type": "user", "cwd": "C:/wt/.claude/worktrees/agent-abc1"}) + "\n")
            facts = retro_metrics.agent_meta(path)
        self.assertEqual("other", facts["agent_type"], "its type is not known, and it is not guessed")
        self.assertEqual("worktree-agent-abc1", facts["branch"], "the branch is still tied by the cwd")
        self.assertFalse(facts["stopped"])

    def test_a_run_with_no_meta_file_takes_the_type_its_own_records_name(self):
        # The harness writes `attributionAgent` in a transcript's records; a resumed worker was counted as `other`.
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            def type_of(name):
                path = os.path.join(folder, "agent-abc1.jsonl")
                with open(path, "w", encoding="utf-8") as handle:
                    handle.write(json.dumps({"type": "user", "message": {"content": CANARY}}) + "\n")
                    handle.write('not json "attributionAgent"\n')
                    handle.write(json.dumps({"type": "assistant", "attributionAgent": name}) + "\n")
                return retro_metrics.agent_meta(path)["agent_type"]
            self.assertEqual("tagpup-worker", type_of("tagpup-worker"))
            self.assertEqual("other", type_of("not a type name " + CANARY), "nothing of another shape is printed")

    def test_workers_that_passed_the_hook_and_the_relaunches_that_finished_them(self):
        def call(file, kind, branch, at, context):
            return {"agent_type": kind, "agent_file": file, "branch": branch, "at": at, "model": "fable-test-1",
                    "input_tokens": context, "output_tokens": 1, "cache_creation_input_tokens": 0,
                    "cache_read_input_tokens": 0}
        big = retro_metrics.LARGE_CONTEXT + 1
        records = [call("a.jsonl", "tagpup-worker", "worktree-agent-aa", 100, big),
                   call("b.jsonl", "tagpup-worker", "worktree-agent-aa", 200, 10),    # the relaunch of aa
                   call("c.jsonl", "tagpup-worker", "worktree-agent-bb", 300, 10),    # a branch of one run: no relaunch
                   call("d.jsonl", "tagpup-reviewer", None, 400, 10),                 # reviewed in the main checkout
                   call("e.jsonl", "tagpup-reviewer", "worktree-agent-aa", 500, 10)]  # tied to its branch
        got = retro_metrics.worker_restarts(records)
        self.assertEqual((1, big + 1), (got["at_the_hook"]["runs"], got["at_the_hook"]["tokens"]))
        self.assertEqual((1, 11), (got["relaunches"]["runs"], got["relaunches"]["tokens"]))
        self.assertEqual((1, 11), (got["unattached_reviews"]["runs"], got["unattached_reviews"]["tokens"]))

    def test_a_worker_run_is_held_to_the_commit_point_in_force_the_day_it_began(self):
        # Retro 2026-11-26 (#3451): a worker commits by about 175k since the hook moved to 250k that day; the retro
        # counted 29 of 39 runs against 150k only.
        def run(file, day, context):
            at = int(datetime.datetime.fromisoformat(at_noon(day)).timestamp())
            return {"agent_type": "tagpup-worker", "agent_file": file, "branch": None, "at": at, "model": "fable-test-1",
                    "input_tokens": context, "output_tokens": 1, "cache_creation_input_tokens": 0,
                    "cache_read_input_tokens": 0}
        records = [run("before.jsonl", DAY(2026, 11, 25), 160000),    # past its 150k
                   run("under.jsonl", DAY(2026, 11, 26), 160000),     # under its 175k, past the 150k line
                   run("past.jsonl", DAY(2026, 11, 27), 180000)]      # past its 175k
        got = retro_metrics.worker_restarts(records)
        self.assertEqual(3, got["worker_runs"])
        self.assertEqual(3, got["at_the_hook"]["runs"], "the 150k line every retro compares")
        self.assertEqual((2, 340002), (got["past_the_commit_point"]["runs"], got["past_the_commit_point"]["tokens"]))

    def test_each_agent_type_shows_the_wrong_and_data_rows_it_found_beside_its_tokens(self):
        # #6308: the retro compares what a review costs with what it finds, from the ledger's Found column.
        def found(n, day, who, finding="wrong: a thing"):
            return "| %d | %s %s | %s | open |\n" % (n, day, who, finding)
        os.makedirs(os.path.join(self.home, "yield"))
        repo = ARepository(os.path.join(self.home, "yield"))
        repo.commit("2026-10-02", "the ledger", ("docs/findings.md", HEAD
                    + found(1, "2026-10-02", "tagpup-reviewer on U1")
                    + found(2, "2026-10-02", "tagpup-security-reviewer (a sweep)", "data: a thing")
                    + found(3, "2026-10-03", "tagpup-security-reviewer, on U1", "wrong (on a share): a thing")
                    + found(4, "2026-10-03", "tagpup-reviewer on U1", "low: a thing")
                    + found(5, "2026-10-03", "owner review")
                    + found(6, "2026-10-03", "security review of U1")
                    + found(7, "2026-10-01", "tagpup-reviewer on U0")
                    + found(9, "2026-10-02", "main session (the stage's check)")),
                    ("docs/history/findings_closed_0001-0250.md", HEAD
                     + found(1, "2026-10-02", "tagpup-reviewer on U1")
                     + found(8, "2026-10-02", "tagpup-orchestrator on U1")))
        out = os.path.join(self.home, "yield.json")
        retro_metrics.main(["--repo", repo.folder, "--rev", "main", "--transcripts", self.transcripts, "--since",
                            "2026-10-02", "--until", "2026-10-03", "--out", out + ".md", "--json", out])
        with open(out, encoding="utf-8") as handle:
            y = json.load(handle)["usage"]["agents"]["yield"]
        found_by = {t: (v["wrong"], v["data"]) for t, v in y["by_agent_type"].items() if v["wrong"] or v["data"]}
        self.assertEqual({"tagpup-reviewer": (1, 0), "tagpup-security-reviewer": (1, 1),
                          "tagpup-orchestrator": (1, 0), "main session": (1, 0)}, found_by,
                         "a row in both files is one row; the main session is a finder under its two words")
        self.assertEqual({"wrong": 2, "data": 0}, y["names_no_agent_type"],
                         "a loose name is not guessed; a row before the window is not counted")
        self.assertIn("tagpup-quick-reviewer", y["by_agent_type"], "a type that found nothing still shows its cost")
        with open(out + ".md", encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn("### FINDINGS BY AGENT TYPE", text)
        self.assertIn("2 runs name no agent type", text)

    def test_main_sessions_and_their_compactions(self):
        a = self.report["usage"]["agents"]
        self.assertEqual({"s-1": {"app": "claude-vscode", "calls": 1, "average_context": 1110, "max_context": 1110, "compactions": 1,
                                  "compactions_auto": 1, "tokens_before_compaction": [170000]}}, a["main_sessions"])
        self.assertEqual((1110, 1), (a["main_average_context"], a["subagent_compactions"]))

    def test_tokens_by_the_app_that_ran_the_session(self):
        # Retro 2026-12-18: the owner asked how the desktop app's Code sessions went against the VS Code chat's.
        a = self.report["usage"]["agents"]
        self.assertEqual(["claude-vscode"], list(a["by_app"]), "a subagent counts under its session's app")
        app = a["by_app"]["claude-vscode"]
        self.assertEqual((1, 1, 14), (app["main_sessions"], app["main"]["calls"], app["subagents"]["runs"]))
        records, _ = retro_metrics.transcript_facts(self.transcripts)
        self.assertEqual({"claude-vscode", "other"}, {r["entrypoint"] for r in records}, "an odd name is masked")
        with open(self.out, encoding="utf-8") as handle:
            self.assertIn("### BY APP", handle.read())

    def test_workers(self):
        self.assertEqual({"count": 1, "median": 3, "p90": 3, "max": 3, "over_budget": 0, "removed": 0, "old_median": 3,
                          "old_over_budget": 0}, self.report["workers"]["worktree_branches"])
        self.assertEqual([{"day": "2026-10-03", "added": 3, "removed": 0, "subject": "", "reason": None}],
                         [{k: v for k, v in m.items() if k != "sha"} for m in self.report["workers"]["trunk_merges"]])

    def test_before_a_merge_a_branch_adding_over_the_budget_fails_unless_allowed(self):
        def run(*extra):
            printed = io.StringIO()
            with contextlib.redirect_stdout(printed):
                code = retro_metrics.main(["--repo", self.repo, "--rev", "main", "--branch", "worktree-agent-dead",
                                           *extra])
            return code, printed.getvalue()
        code, said = run("--budget", "3")
        self.assertEqual(1, code)
        self.assertIn("+4 -10", said)
        self.assertIn("OVER", said)
        code, said = run("--budget", "3", "--allow-over", "one migration, cannot be cut")
        self.assertEqual(0, code)
        self.assertIn("Over budget: one migration, cannot be cut", said, "the line for the merge message")
        self.assertNotIn("Uncuttable for", said, "it removes 10, more than the 4 it adds: the reason line is enough")
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            code = retro_metrics.main(["--repo", self.repo, "--rev", "worktree-agent-cafe", "--branch", "main",
                                       "--budget", "3", "--allow-over", "one migration"])
        self.assertEqual(0, code)
        self.assertIn("Over budget: one migration", printed.getvalue())
        self.assertIn("`Plan: docs/plans/<name>.md` and `Unit: <id>`, the plan saying `Uncuttable for <id>: <reason>`",
                      printed.getvalue(), "a branch adding more than it removes is told what else the hook wants")
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            run("--budget", "3", "--allow-over", " ")
        self.assertEqual(0, run("--budget", "4")[0], "the budget counts added lines: 10 removed are not over 4")
        self.assertEqual(0, run()[0])

    def test_no_transcript_text_reaches_any_output(self):
        records, compactions = retro_metrics.transcript_facts(self.transcripts)
        self.assertEqual((18, 2), (len(records), len(compactions)))
        self.assertNotIn(CANARY, json.dumps([records, compactions]))
        for path in (self.out, self.json):
            with open(path, encoding="utf-8") as handle:
                self.assertNotIn(CANARY, handle.read())


class AWorkerMergedUnderItsOwnBranchName(unittest.TestCase):
    """A worker that renamed its branch merges as `Merge perf/thing`: the run is tied to the merge by a `Worktree:`
    line in the merge's message, which --branch prints while the worker's worktree still exists."""

    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="retro-worktree-")
        self.addCleanup(_remove, self.folder)
        os.makedirs(os.path.join(self.folder, "main"))
        self.repo = ARepository(os.path.join(self.folder, "main"))
        self.repo.commit("2026-10-01", "start", ("a.txt", "a\n"))
        self.tree = os.path.join(self.folder, "main", ".claude", "worktrees", "agent-beef")
        self.repo.git("worktree", "add", "-q", "-b", "perf/thing", self.tree)

    def test_the_guard_prints_the_line_and_the_merge_it_leads_to_ties_the_run(self):
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            retro_metrics.main(["--repo", self.repo.folder, "--rev", "main", "--branch", "perf/thing"])
        self.assertIn("Worktree: agent-beef", printed.getvalue())
        started = {"worktree-agent-beef": 0}
        self.assertEqual({"worktree-agent-beef": "no merge found"},
                         retro_metrics.branch_states(self.repo.folder, "main", started))
        self.repo.git("-C", self.tree, "commit", "-q", "--allow-empty", "-m", "work")
        self.repo.git("merge", "-q", "--no-ff", "perf/thing", "-m", "Merge perf/thing: a thing",
                      "-m", "Worktree: agent-beef")
        self.repo.git("worktree", "remove", "--force", self.tree)
        self.repo.git("branch", "-D", "perf/thing")
        self.assertEqual({"worktree-agent-beef": "merged"},
                         retro_metrics.branch_states(self.repo.folder, "main", started))

    def test_a_branch_checked_out_in_no_agent_worktree_gets_no_line(self):
        self.repo.git("branch", "elsewhere")
        self.assertEqual("", retro_metrics.worktree_line(self.repo.folder, "elsewhere"))

    def test_a_worker_branch_rebased_onto_the_trunk_and_fast_forwarded_is_merged(self):
        # Retro 2026-11-26 (#3450): 34 branches "no merge found", 45.1% of the tokens, most of them rebased onto the trunk
        # and fast-forwarded (no merge commit to name them), their refs deleted with their worktrees. The trunk's reflog
        # still says `merge worktree-agent-<id>: Fast-forward`.
        self.repo.git("worktree", "remove", "--force", self.tree)
        self.repo.git("branch", "-D", "perf/thing")
        self.repo.git("branch", "worktree-agent-cafe")
        self.repo.commit("2026-10-02", "the trunk moves on", ("b.txt", "b\n"))
        self.repo.git("checkout", "-q", "worktree-agent-cafe")
        self.repo.commit("2026-10-02", "a worker's change", ("c.txt", "c\n"))
        self.repo.git("rebase", "-q", "main")
        self.repo.git("checkout", "-q", "main")
        self.repo.git("merge", "-q", "--ff-only", "worktree-agent-cafe")
        self.repo.git("branch", "-D", "worktree-agent-cafe")
        self.repo.git("branch", "worktree-agent-f00d")   # its ref deleted below, never merged
        self.repo.git("branch", "-D", "worktree-agent-f00d")
        started = {"worktree-agent-cafe": 0, "worktree-agent-f00d": 0}
        self.assertEqual({"worktree-agent-cafe": "merged", "worktree-agent-f00d": "no merge found"},
                         retro_metrics.branch_states(self.repo.folder, "main", started))


class AWorkerThatCommittedOnAnotherBranch(unittest.TestCase):
    """#4266: a worker isolated in `worktree-agent-aaa` whose brief names `feat/x` commits there; the tokens belong to
    the merge of `feat/x`, found by the sha its own `git commit` printed, not by its worktree branch."""

    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="retro-commits-")
        self.addCleanup(_remove, self.folder)
        os.makedirs(os.path.join(self.folder, "repo"))
        self.repo = ARepository(os.path.join(self.folder, "repo"))
        self.repo.commit("2026-10-01", "start", ("a.txt", "a\n"))
        self.repo.git("checkout", "-q", "-b", "feat/x")
        self.repo.commit("2026-10-02", "the work", ("b.txt", "b\n"))
        self.sha = self.repo.git("rev-parse", "--short", "HEAD").strip()
        self.repo.git("checkout", "-q", "main")
        self.repo.git("merge", "-q", "--no-ff", "feat/x", "-m", "Merge feat/x: the work")
        self.repo.git("branch", "worktree-agent-aaa", "main~1")   # the isolation's own branch, nothing on it
        self.transcripts = os.path.join(self.folder, "t")
        os.makedirs(os.path.join(self.transcripts, "s-1", "subagents"))

    def run_of(self, name, branch, calls, extra=()):
        records = [{"type": "assistant", "timestamp": at_noon(IN_THE_WINDOW), "sessionId": "s-1",
                    "message": {"id": name, "model": "fable-test-1", "usage": {"input_tokens": 7, "output_tokens": 0}}}]
        records.extend(extra)
        for number, (command, printed) in enumerate(calls):
            use = "toolu_%s_%d" % (name, number)
            records.append({"type": "assistant", "timestamp": at_noon(IN_THE_WINDOW), "sessionId": "s-1",
                            "message": {"id": use, "model": "fable-test-1", "usage": {"input_tokens": 0, "output_tokens": 0},
                                        "content": [{"type": "tool_use", "id": use, "name": "Bash",
                                                     "input": {"command": command}}]}})
            records.append({"type": "user", "timestamp": at_noon(IN_THE_WINDOW), "sessionId": "s-1",
                            "message": {"content": [{"type": "tool_result", "tool_use_id": use, "content": printed}]}})
        base = os.path.join(self.transcripts, "s-1", "subagents", "agent-%s" % name)
        with open(base + ".jsonl", "w", encoding="utf-8") as handle:
            handle.write("\n".join(json.dumps(r) for r in records) + "\n")
        meta = {"agentType": "tagpup-worker"}
        if branch:
            meta["worktreeBranch"] = branch
        with open(base + ".meta.json", "w", encoding="utf-8") as handle:
            json.dump(meta, handle)

    def section(self):
        records, compactions = retro_metrics.transcript_facts(self.transcripts)
        return retro_metrics.agents_section(records, compactions, self.repo.folder, "main")

    def test_the_run_lands_in_the_merged_row_of_the_merge_that_brought_its_commit_in(self):
        self.run_of("w1", "worktree-agent-aaa", [("git commit -m work", "[feat/x %s] the work\n 1 file" % self.sha)])
        got = self.section()
        self.assertEqual("merged", got["by_branch"]["worktree-agent-aaa"]["state"])
        self.assertEqual(7, got["branches_per_state"]["merged"]["tokens"])
        self.assertNotIn("nothing to merge", got["branches_per_state"])

    def test_a_commit_made_quietly_is_read_from_the_log_line_the_worker_printed_after_it(self):
        self.run_of("w1", "worktree-agent-aaa", [("git commit -q -m work && git log --oneline -1",
                                                  "%s the work\n1234567 an older commit" % self.sha)])
        self.assertEqual("merged", self.section()["by_branch"]["worktree-agent-aaa"]["state"])

    def test_a_run_with_no_commit_keeps_its_meta_tie_and_a_quoted_line_or_a_lost_sha_ties_nothing(self):
        quoted = {"type": "user", "timestamp": at_noon(IN_THE_WINDOW), "sessionId": "s-1",
                  "message": {"content": "[feat/x %s] a brief quoting git's line" % self.sha}}
        self.run_of("w1", "worktree-agent-aaa", [("git status", "[feat/x %s] not a commit" % self.sha)], [quoted])
        self.run_of("w2", None, [("git commit --amend", "[feat/y 0123abc] gone since")])
        got = self.section()
        self.assertEqual("nothing to merge", got["by_branch"]["worktree-agent-aaa"]["state"])
        self.assertEqual(1, got["branches_per_state"][retro_metrics.NO_BRANCH]["runs"])

    def test_a_run_whose_commit_is_on_the_trunk_line_itself_is_a_fast_forward_under_a_label_of_its_own(self):
        trunk = self.repo.git("rev-parse", "--short", "main~0").strip()
        self.run_of("w3", None, [("git commit -m x", "[main (root-commit) %s] x" % trunk)])
        got = self.section()
        self.assertEqual({"trunk commit " + trunk}, set(got["by_branch"]))
        self.assertEqual("fast-forward", got["by_branch"]["trunk commit " + trunk]["state"])

    def test_a_branch_the_trunk_fast_forwarded_to_is_merged_whether_or_not_its_run_printed_a_sha(self):
        self.repo.git("checkout", "-q", "-b", "worktree-agent-bbb")
        self.repo.commit("2026-10-03", "rebased work", ("c.txt", "c\n"))
        sha = self.repo.git("rev-parse", "--short", "HEAD").strip()
        self.repo.git("checkout", "-q", "main")
        self.repo.git("merge", "-q", "--ff-only", "worktree-agent-bbb")
        self.repo.git("branch", "-D", "worktree-agent-bbb")
        self.run_of("w4", "worktree-agent-bbb", [("git commit -m x", "[worktree-agent-bbb %s] x" % sha)])
        self.assertEqual("merged", self.section()["by_branch"]["worktree-agent-bbb"]["state"])


if __name__ == "__main__":
    unittest.main()
