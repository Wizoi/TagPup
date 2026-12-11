"""End-to-end verification of the TagPup / TagTuner workflow, in isolation.

Runs the whole loop against a throwaway copy of a database, on its own ports, so it
cannot disturb a live session and a live session cannot confound its results.

These keep it out of the way:

  * It works on a copy. Nothing it does reaches the real database.
  * It indexes and suggests on a copy of --folder, in a temporary directory. Indexing
    writes an identity into photos that lack one, and those are somebody's photos.
  * Its servers take free ports, so two runs -- or a run and a test suite -- never
    answer each other's requests.
  * It refuses to start while another indexer is running, because indexing is
    GPU-bound and two jobs on one GPU make each other crawl.
  * It kills every subprocess it started before exiting. The server spawns the
    indexer with Popen, which on Windows outlives its parent -- an earlier run of
    this script left an indexer writing to a live database for twenty minutes.

Usage:
    .venv\\Scripts\\python scripts/verify_workflow.py --source data/ridge-track.db \\
        --folder "D:\\path\\to\\an\\unindexed\\folder"

    --keep      leave the copy behind for inspection
    --no-index  skip the indexing stage (fast; assumes the folder is already there)
"""
import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import _root  # noqa: E402,F401
from sandbox import enter, environment, remove_sandbox  # noqa: E402
from tagpup.store import db as tagpup_db  # noqa: E402
from tagpup import config as tagpup_config  # noqa: E402
from tagpup.core import clustering  # noqa: E402
from tagpup.core import processes  # noqa: E402
from tagpup.store import checks  # noqa: E402
from tagpup.store import faces as store_faces  # noqa: E402

#: Chosen when the run starts. They were fixed (9401, 9402), so two runs at once --
#: or a run beside a test suite -- could reach each other's servers.
TUNER_PORT = TAGPUP_PORT = None

#: The home the run works in, a temporary one of its own (main): its libraries, records, logs,
#: Downloads and recurring jobs are never the owner's checkout's (docs/findings.md, #817).
SANDBOX_HOME = None


def free_port():
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def sandbox_folder(folder, into):
    """A copy of `folder` under `into`, to index and suggest on. Returns its path.

    Indexing writes into the photos it reads -- an identity, where one is missing --
    and this ran on the folder given, which is somebody's real photos.
    """
    target = os.path.join(into, os.path.basename(os.path.normpath(folder)))
    shutil.copytree(folder, target)
    return target


class Report:
    def __init__(self):
        self.failures = []
        self.passes = 0

    def check(self, label, ok, detail=""):
        print(f"  [{'PASS' if ok else 'FAIL'}] {label}" + (f" -- {detail}" if detail else ""),
              flush=True)
        if ok:
            self.passes += 1
        else:
            self.failures.append(f"{label} ({detail})" if detail else label)
        return ok

    def summary(self):
        print(f"\n{self.passes} passed, {len(self.failures)} failed")
        for f in self.failures:
            print(f"   FAILED: {f}")
        return 0 if not self.failures else 1


def indexers_running():
    """PIDs of any tagpup_cli index process, ours or anyone's."""
    try:
        out = processes.run(
            ["powershell", "-NoProfile", "-Command",
             "Get-CimInstance Win32_Process -Filter \"Name = 'python.exe'\" | "
             "Where-Object { $_.CommandLine -like '*tagpup_cli.py*index*' } | "
             "Select-Object -ExpandProperty ProcessId"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True,
        ).stdout.decode(errors="ignore")
        return [int(x) for x in out.split() if x.strip().isdigit()]
    except Exception:
        return []


def start_servers(work_db):
    """The one server (tagpup_web.py) on this run's ports, as a process of its own, on
    the working copy. It builds the runtime, Suggest's models, which the apps served bare lacked."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return processes.start([sys.executable, os.path.join(root, "tagpup_web.py"), "--db", os.path.abspath(work_db),
                            "--tuner-port", str(TUNER_PORT), "--tagpup-port", str(TAGPUP_PORT)],
                           env=environment(SANDBOX_HOME, TAGPUP_NO_JOBS="1"))


def kill_tree(pid):
    try:
        processes.kill_tree(pid)
    except Exception:
        pass


def call(port, path, body=None, timeout=1800):
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}{path}",
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json"} if body is not None else {},
        method="POST" if body is not None else "GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            try:
                return r.status, json.loads(raw.decode())
            except Exception:
                return r.status, raw
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(errors="replace")[:200]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default=tagpup_config.library_path("ridge-track.db"))
    ap.add_argument("--folder", required=False)
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--no-index", action="store_true")
    args = ap.parse_args()

    # Refuse to compete for the GPU. An indexer already running means a real session
    # is mid-job; starting another makes both crawl and the results meaningless.
    busy = indexers_running()
    if busy and not args.no_index:
        print(f"An indexer is already running (PID {', '.join(map(str, busy))}).")
        print("Indexing is GPU-bound; running a second job would slow both and make")
        print("these timings meaningless. Wait for it to finish, or pass --no-index.")
        return 2

    # A home of its own, this process's too: the copy of the library, the server and everything it
    # writes -- records, logs, Downloads -- are in it, and none in the checkout's.
    global SANDBOX_HOME
    SANDBOX_HOME = tempfile.mkdtemp(prefix="verify_workflow_home_")
    os.makedirs(os.path.join(SANDBOX_HOME, tagpup_config.DATA))
    enter(SANDBOX_HOME)

    # test_ prefix keeps the copy out of the database selector in both interfaces.
    work_db = tagpup_config.library_path("test_verify_workflow.db")
    if os.path.exists(work_db):
        os.remove(work_db)

    src = tagpup_db.connect(f"file:{args.source}?mode=ro", uri=True, timeout=60.0)
    dst = tagpup_db.connect(work_db, timeout=60.0)
    src.backup(dst)
    dst.close()
    src.close()
    print(f"working on a copy: {work_db} ({os.path.getsize(work_db)/1e6:.1f} MB)\n")

    photos_dir = tempfile.mkdtemp(prefix="verify_workflow_photos_")
    if args.folder:
        print(f"copying {args.folder} to work on ...")
        args.folder = sandbox_folder(args.folder, photos_dir)
        print(f"working on a copy: {args.folder}\n")

    global TUNER_PORT, TAGPUP_PORT
    TUNER_PORT, TAGPUP_PORT = free_port(), free_port()

    server = start_servers(work_db)
    time.sleep(3.0)

    started_before = set(indexers_running())
    report = Report()
    try:
        run_checks(report, work_db, args)
    finally:
        # Anything this run spawned dies with it, even on an exception.
        for pid in set(indexers_running()) - started_before:
            print(f"  cleaning up indexer PID {pid}")
            kill_tree(pid)
        if server is not None:
            kill_tree(server.pid)
            server.wait(timeout=30)
        if not args.keep:
            try:
                os.remove(work_db)
            except OSError:
                print(f"  ({work_db} is still open; the next run will clear it)")
        else:
            print(f"\ncopy kept at {work_db}")
        if args.keep:
            print(f"the sandbox home is kept at {SANDBOX_HOME}")
        else:
            remove_sandbox(SANDBOX_HOME)
        # The photo copies go whatever --keep says: they are only ever a copy.
        for attempt in range(20):
            shutil.rmtree(photos_dir, ignore_errors=True)
            if not os.path.exists(photos_dir):
                break
            time.sleep(0.5)
        else:
            print(f"  could not delete {photos_dir}; remove it by hand")

    return report.summary()


def read(work_db, question, *args):
    """Ask the working copy `question`, a tagpup.store function, read-only."""
    conn = tagpup_db.connect(tagpup_db.readonly_uri(work_db), uri=True)
    try:
        return question(conn, *args)
    finally:
        conn.close()


def run_checks(report, work_db, args):
    before = read(work_db, checks.summary)
    photos0, faces0, named0, manual0 = before["photos"], before["faces"], before["named"], before["manual"]
    print(f"baseline: photos={photos0} faces={faces0} named={named0} manual={manual0}\n")

    folder = args.folder
    if folder and not args.no_index:
        print("TagTuner: bring a folder into the index")
        t0 = time.time()
        status, body = call(TUNER_PORT, "/api/folder/index-start", {"folder_path": folder})
        report.check("index-start accepted", status == 200 and isinstance(body, dict)
                     and body.get("success"), str(body)[:70])

        q = urllib.parse.quote(folder)
        final = {}
        deadline = time.time() + 3600
        while time.time() < deadline:
            _, final = call(TUNER_PORT, f"/api/folder/index-status?path={q}")
            if isinstance(final, dict) and final.get("status") in ("completed", "failed"):
                break
            time.sleep(2)
        elapsed = time.time() - t0
        report.check("indexing completed",
                     isinstance(final, dict) and final.get("status") == "completed",
                     str(final.get("message", ""))[:60] if isinstance(final, dict) else str(final))

        after = read(work_db, checks.summary)
        photos1, faces1 = after["photos"], after["faces"]
        added = photos1 - photos0
        report.check("new photos indexed", added > 0, f"{photos0} -> {photos1}")
        report.check("faces detected in them", faces1 > faces0, f"{faces0} -> {faces1}")
        if added > 0:
            print(f"        throughput: {elapsed/added:.2f}s per photo ({added} in {elapsed:.0f}s)")
        report.check("untagged photos were indexed",
                     after["untagged"] > 0)
        manual1, named1 = after["manual"], after["named"]
        report.check("indexing preserved every manual name", manual1 == manual0,
                     f"manual {manual0} -> {manual1}")
        report.check("indexing assigned no names by itself", named1 == named0,
                     f"named {named0} -> {named1}")

    print("\nTagTuner: the identify queue")
    t0 = time.time()
    _, queue = call(TUNER_PORT, "/api/unmatched-faces/people")
    cold_ms = (time.time() - t0) * 1000
    report.check("queue is populated", isinstance(queue, list) and len(queue) > 0,
                 f"{len(queue) if isinstance(queue, list) else '?'} entries, {cold_ms:.0f}ms cold")
    t0 = time.time()
    call(TUNER_PORT, "/api/unmatched-faces/people")
    report.check("queue is cached", (time.time() - t0) * 1000 < 500,
                 f"{(time.time() - t0) * 1000:.0f}ms warm")

    print("\nTagTuner: exclude a face, then restore it")
    # Pick the face out of somebody's candidate list rather than taking whichever face
    # has the highest id. The check below is that an excluded face stops being offered;
    # a face nobody was being offered in the first place passes it without testing it.
    peer, face, offered_before = None, None, set()
    for candidate in read(work_db, store_faces.latest_unnamed_ids, 40):
        _, cand = call(TUNER_PORT, f"/api/face-matches-unmatched?id={candidate}")
        ids = {m["id"] for m in cand.get("matches", [])} if isinstance(cand, dict) else set()
        if ids:
            peer, offered_before, face = candidate, ids, max(ids)
            break
    if face is None:
        report.check("a face was available to exclude", False,
                     "no unnamed face is offered as a candidate to any other")
    else:
        status, body = call(TUNER_PORT, "/api/faces/exclude",
                            {"face_ids": [face], "reason": "stranger"})
        report.check("exclude accepted", status == 200, str(body)[:60])
        _, q2 = call(TUNER_PORT, "/api/unmatched-faces/people")
        report.check("Excluded bucket appears",
                     "Excluded" in {e["name"] for e in q2} if isinstance(q2, list) else False)
        _, listing = call(TUNER_PORT, "/api/faces/excluded")
        report.check("bucket shows the reason",
                     any(f["id"] == face and f["reason"] == "stranger"
                         for f in listing.get("faces", [])))
        _, offered = call(TUNER_PORT, f"/api/face-matches-unmatched?id={peer}")
        ids = {m["id"] for m in offered.get("matches", [])} if isinstance(offered, dict) else set()
        report.check(
            "excluded face is not offered to anyone",
            face not in ids,
            f"face {peer} was offered {len(offered_before)} candidate(s) including {face}, "
            f"now {len(ids)}",
        )
        call(TUNER_PORT, "/api/faces/restore", {"face_ids": [face]})
        report.check("restore leaves no residue",
                     read(work_db, store_faces.is_excluded, face) is False)

    print("\nTagPup: the faces on a photo")
    sample = read(work_db, store_faces.busiest_photo)
    if sample:
        _, faces = call(TAGPUP_PORT, f"/api/photo-faces?path={urllib.parse.quote(sample)}")
        report.check("photo-faces lists them", faces.get("total", 0) > 0,
                     f"{faces.get('total')} faces, {faces.get('unmatched')} unidentified")
        suggested = [f for f in faces.get("faces", []) if f.get("suggestion")]
        if suggested:
            sims = [f["similarity"] for f in suggested]
            # The likeness half: the page shows no margin, and the server asked it (services.faces.panel).
            cuts = clustering.cuts_of(read(work_db, store_faces.model_key))   # the library's face model's
            report.check("every suggestion clears the offer floor", all(cuts.is_offered(s, math.inf) for s in sims),
                         f"{len(suggested)} suggested, min={min(sims):.3f}")
        else:
            report.check("suggestions behave", True, "none confident enough, which is valid")
        first = faces.get("faces", [{}])[0]
        if first.get("id"):
            status, raw = call(TAGPUP_PORT, f"/api/face-crop?id={first['id']}")
            report.check("face crop is served", status == 200 and len(raw) > 0,
                         f"{len(raw) if isinstance(raw, bytes) else 0} bytes")

    if folder:
        print("\nTagPup: tag suggestions")
        q = urllib.parse.quote(folder)
        status, body = call(TAGPUP_PORT, "/api/folder/suggest-start", {"folder_path": folder})
        report.check("suggest-start accepted", status == 200, str(body)[:60])
        sug, deadline = {}, time.time() + 1800
        while time.time() < deadline:
            _, sug = call(TAGPUP_PORT, f"/api/folder/suggest-status?path={q}")
            if isinstance(sug, dict) and sug.get("status") in ("completed", "error"):
                break
            time.sleep(3)
        report.check("suggestions completed",
                     isinstance(sug, dict) and sug.get("status") == "completed",
                     f"{sug.get('completed')}/{sug.get('total')}")
        scores = []
        for entry in (sug.get("suggestions") or {}).values():
            scores += [t["score"] for t in entry.get("tags", [])]
            scores += [p["score"] for p in entry.get("people", [])]
        report.check("suggestions were produced", len(scores) > 0, f"{len(scores)} scored items")
        if scores:
            report.check("scores reach the display threshold",
                         max(scores) >= 0.6,
                         f"max={max(scores):.2f}, {sum(1 for x in scores if x >= 0.6)} at/above 0.6")


if __name__ == "__main__":
    raise SystemExit(main())
