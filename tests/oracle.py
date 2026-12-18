"""ExifTool, the tests' oracle: its process, its whole read of a file, its write of one, and the comparison of what two
copies hold by its read (docs/plans/metadata-step-x.md, X5).

ExifTool is no part of TagPup: the library reads and writes its own formats (tagpup.files.field_values) and starts no
ExifTool; nothing under tagpup/, tagpup_cli.py, tagpup_web.py or scripts/ imports this module or pyexiftool
(tests/test_rules_have_one_owner.py). The tests hold the library to it, and so does tools/metadata_check.py, the check
of the library's writer against ExifTool's on copies of a library's photos, which imports it from here. Import it as
`from tests import oracle`, never by its bare name: the keeper of ExifTool's answers (REPLAY, tests/exiftool_replay.py)
is set on the one module `tests.oracle`, and a second copy of it imported as `oracle` would run every command for real.

* session(): a session of the machine's ExifTool (installed), for a test that makes or reads a file as another program
  does; config_path() its configuration of TagPup's namespace, for one that reads or writes a bake's fields.
* Oracle: ExifTool's whole read of files (whole: every tag of every group, and what it says of each as it reads it) and
  its rewrite of one (rewrite: `-o` into a new file; the values sent as the library's journal keeps them).
* written, outside, tags_differing and the constants above them: what a write of the library's did, and the tags on
  which two copies differ by the oracle's read (what is set aside by design, KNOWN, MADE).

An ExifTool session that cannot hang on its own error output.

pyexiftool (0.5.x) talks to one long-running `exiftool -stay_open` process over three
pipes, and after sending a command it reads **stdout to the end first, and only then
stderr**. ExifTool writes one warning or error line per file to stderr as it goes.
On Windows an anonymous pipe holds about 4 KB, so once a single command has produced
that much -- around 35 lines of "Warning: IPTCDigest is not current ... - <path>" or
"Error: File not found - <path>" -- ExifTool blocks writing stderr, never reaches
the end of its stdout, and pyexiftool waits for that end forever. At 0% CPU, for as
long as nobody notices: two maintenance scripts sat there for two days.

ExifToolSession is pyexiftool's ExifToolHelper with that one method replaced:

* stdout and stderr are read at the same time, so neither can fill up;
* every command has a deadline (`timeout`, seconds). When it passes, the ExifTool
  process is killed and ExifToolTimeout is raised naming the files the command was
  about, instead of the caller waiting for days. The next call starts a fresh
  process, as ExifToolHelper always does when it is not running.

It also speaks UTF-8 both ways. pyexiftool otherwise encodes arguments and decodes
answers with the locale's code page (cp1252 here) while ExifTool reads and writes
UTF-8: a keyword "Zoë" reached the file as "Zo?", a caption the file held as "ü" came
back as "Ã¼", and a photo named with a character outside cp1252 could not be passed
at all. `-charset filename=utf8` tells ExifTool on Windows that file names arrive,
and are to be reported, in UTF-8 too.

A command ExifTool fails raises ExifToolFailed, which says what ExifTool said. pyexiftool's
error says only "execute returned a non-zero exit status: 1", and that was all a page and
the log had of "Error creating file: <file>_exiftool_tmp" when two writes met. The
message names no photo -- a file's name can hold a caption, and so a name -- and the
whole of what ExifTool said is logged.

pyexiftool sends ExifTool one argument a line, so a value holding a line break -- a caption another program wrote over
two lines -- was written as its first line, and its second read as a file name ("File not found"). The oracle's rewrite
sends such values escaped (ESCAPED); a raw line break in any argument is refused before anything is sent (_argument).

Its ExifTool ends with the TagPup process that started it, however that ends (processes.end_with_this_process): a
writer killed hard left its ExifTool running for weeks (#2660).

A test run may give every command to a keeper of ExifTool's answers (REPLAY, set only by the tests package): it answers
a command it has seen for the same bytes and arguments from what it kept, and the process starts only for the first one
it has not.

Everything else -- get_tags, set_tags, check_execute, auto-start -- is ExifToolHelper's.
"""
import logging
import os
import platform
import random
import shutil
import threading
import time

import hashlib
import io
import json
import tempfile
from unittest import mock

import exiftool
from exiftool.exceptions import ExifToolExecuteError, ExifToolNotRunning, ExifToolVersionError

from tagpup.core import dates, fields as core_fields, paths, processes, vocabulary
from tagpup.files import bake, containers
from tagpup.services import photos as photo_actions, tagging

logger = logging.getLogger(__name__)

#: The keeper of ExifTool's answers (tests/exiftool_replay.py) the tests package sets when a run asks for it; None in
#: a test file run alone and in tools/metadata_check.py (tests/test_exiftool_answers_kept_for_tests.py). When set, every command goes through it (_DrainingExifTool.execute),
#: and when it is `lazy` a session starts its process for the first command it cannot answer, not at `with`
#: (ExifToolSession.run).
REPLAY = None

#: Where ExifTool's Windows installer puts it, under the user's profile.
WINDOWS_INSTALL = os.path.join("AppData", "Local", "Programs", "ExifTool", "exiftool.exe")


def installed():
    """The machine's ExifTool, the oracle's (no library names one: DECISIONS 2026-12-07, THE EXIFTOOL SETTING IS GONE):
    where its Windows installer puts it if it is there, else the one on PATH, else where the installer puts it, so that a
    start's error names it (a machine with no ExifTool fails an oracle test, never skips it)."""
    if platform.system() == "Windows":
        where = os.path.join(os.environ.get("USERPROFILE", ""), WINDOWS_INSTALL)
        if os.path.exists(where):  # unbounded: the ExifTool program's place on this PC, never a photo
            return where
    else:
        where = "/usr/bin/exiftool"
    return shutil.which("exiftool") or where


#: Seconds one ExifTool command may take. A batch of a hundred photos reads in a few
#: seconds; this is generous enough for a slow disk and still ends a stall the same
#: afternoon rather than two days later.
DEFAULT_TIMEOUT = 300

#: What ExifTool reads and writes; never the locale's code page.
ENCODING = "utf-8"

#: pyexiftool's own defaults: group names on every tag, numeric values.
DEFAULT_COMMON_ARGS = ("-G", "-n")

_BACKSLASH, _CR, _LF = chr(92), chr(13), chr(10)

#: ExifTool's option that reads every value of a write as C-style escapes: "\\" a backslash, "\n" an LF, "\r" a CR,
#: and a "$" or "@" as it is (ExifTool 13.59 on the development PC, 2026-12-07). A C string (`#[CSTR]` before an
#: argument) gave a "$" or "@" a backslash of its own, so a caption holding a line break and a "$" (7 captions of the
#: live libraries hold a "$", 2026-10-25) could not be sent; under this option it is, every value escaped (_escaped).
ESCAPED = "-ec"


def _argument(text):
    """One argument as a line of ExifTool's -stay_open input, as it is. One holding a line break would be read as two
    lines, its second a file name: it is refused before anything is sent (a value to write goes escaped, ESCAPED)."""
    if _CR in text or _LF in text:
        raise ValueError("An argument holding a line break cannot be given to ExifTool; nothing was sent")
    return text


def _escaped(tags):
    """`tags` ({tag: value or [values]}) as ExifTool reads them under ESCAPED -- each backslash of a text doubled, each
    CR and LF written as an escape, a number as it is -- or None when no text holds a line break (sent as they are, with
    no ESCAPED)."""
    texts = [text for value in tags.values() for text in (value if isinstance(value, list) else [value])
             if isinstance(text, str)]
    if not any(_CR in text or _LF in text for text in texts):
        return None

    def one(text):
        if not isinstance(text, str):
            return text
        return text.replace(_BACKSLASH, _BACKSLASH * 2).replace(_CR, _BACKSLASH + "r").replace(_LF, _BACKSLASH + "n")
    return {tag: [one(text) for text in value] if isinstance(value, list) else one(value) for tag, value in tags.items()}


#: Why a command failed whose deadline passed (its process killed), in the session's words: ExifTool %s (%s).
NOT_ANSWERED = "did not answer within %gs"


class ExifToolTimeout(RuntimeError):
    """ExifTool did not answer one command in time; its process has been killed. Its
    message names no photo, as ExifToolFailed's names none: it reaches the journal's
    conflict text, which History shows without revealing paths."""


#: Lines of what ExifTool said that go in ExifToolFailed's message; the rest is logged.
SAID_LINES = 2


class ExifToolFailed(ExifToolExecuteError):
    """ExifTool ran a command and failed it: pyexiftool's error, its message saying what
    ExifTool said (its first SAID_LINES error lines, each photo named "<file>"). Only the oracle's commands fail so
    since ExifTool writes nothing of the app's (P1 cut 2b): what the owner is told of a scratch file in the way of a
    write is the library's rewrite's (in_place.ScratchInTheWay)."""

    def __init__(self, exit_status, cmd_stdout, cmd_stderr, params):
        super().__init__(exit_status, cmd_stdout, cmd_stderr, params)
        said = said_briefly(cmd_stderr, params)
        if said:
            self.args = ("ExifTool: %s (exit status %s)" % (said, exit_status),) + self.args[1:]

    def __str__(self):
        return str(self.args[0])


def _text(value):
    if isinstance(value, bytes):
        return value.decode(ENCODING, "replace")
    return str(value or "")


def _said(stderr):
    """The lines of ExifTool's `stderr`, errors before warnings, blank ones dropped."""
    lines = [line.strip() for line in _text(stderr).splitlines() if line.strip()]
    return [line for line in lines if not line.startswith("Warning")] + \
        [line for line in lines if line.startswith("Warning")]


def said_briefly(stderr, params=()):
    """ExifTool's first SAID_LINES lines of `stderr` (errors before warnings), each file
    of the command, `params`, named "<file>": ExifTool spells a path with forward
    slashes, whichever it was given."""
    return processes.unnamed("; ".join(_said(stderr)[:SAID_LINES]), params)


def _files(params):
    return [_text(p) for p in params if _text(p) and not _text(p).startswith("-")]


def _counted(params):
    """How many files a command was about, for a message that names none."""
    n = len(_files(params))
    return "no files" if not n else "1 file" if n == 1 else "%d files" % n


def _read_until(fd, sentinel, sink):
    """Read `fd` until its output ends with `sentinel` (or the pipe closes).

    Unlike pyexiftool's reader this stops at end-of-file: a process that died
    mid-command would otherwise have it spin forever appending empty reads.
    """
    chunks = []
    tail = b""
    keep = len(sentinel) + 8
    while True:
        try:
            chunk = os.read(fd, 65536)
        except OSError:
            chunk = b""
        if not chunk:
            sink["eof"] = True
            break
        chunks.append(chunk)
        tail = (tail + chunk)[-keep:]
        if tail.strip().endswith(sentinel):
            break
    sink["data"] = b"".join(chunks)


def _describe(params):
    """The files a command was about, briefly, for an error message."""
    names = []
    for p in params:
        text = p.decode("utf-8", "replace") if isinstance(p, bytes) else str(p)
        if text and not text.startswith("-"):
            names.append(text)
    if not names:
        return "no files"
    if len(names) == 1:
        return names[0]
    return "%d files, %s ... %s" % (len(names), names[0], names[-1])


class _DrainingExifTool(exiftool.ExifTool):
    """ExifTool.execute, reading both output pipes at once and under a deadline."""

    timeout = DEFAULT_TIMEOUT
    #: Under REPLAY: a start under way, whose own -ver is ExifTool's (never the keeper's); under a lazy one, the start
    #: a command asked for (_sent), the one start run() makes then.
    _starting = False

    def execute(self, *params, raw_bytes=False):
        if REPLAY is not None and not self._starting:   # a start's own -ver is ExifTool's, never kept
            return REPLAY.execute(self, params, raw_bytes, lambda: self._sent(params, raw_bytes))
        return self._sent(params, raw_bytes)

    def _sent(self, params, raw_bytes):
        """The command sent to the ExifTool process, and its answer read."""
        if not self.running and REPLAY is not None and REPLAY.lazy:
            self._starting = True
            try:
                self.run()
            finally:
                self._starting = False
        if not self.running:
            raise ExifToolNotRunning("Cannot execute()")

        # The same framing pyexiftool uses: a numbered -execute so its {ready}
        # marker cannot be mistaken for file content, and the exit status echoed to
        # stderr between delimiters.
        signal_num = random.randint(100000, 999999)
        seq_execute = "-execute%d\n" % signal_num
        seq_ready = "{ready%d}" % signal_num
        seq_err_post = "post%d" % signal_num
        delim = "="

        cmd = []
        for p in params:
            if isinstance(p, bytes):
                cmd.append(p)
            elif isinstance(p, str):
                cmd.append(_argument(p).encode(self._encoding))
            else:
                raise TypeError("ERROR: Parameter was not bytes/str: %s => %s" % (type(p), p))
        cmd.extend((b"-echo4",
                    ("%s${status}%s%s" % (delim, delim, seq_err_post)).encode(self._encoding),
                    seq_execute.encode(self._encoding)))
        cmd_bytes = b"\n".join(cmd)

        out, err, wrote = {}, {}, {}
        process = self._process

        def write():
            try:
                process.stdin.write(cmd_bytes)
                process.stdin.flush()
                wrote["ok"] = True
            except (OSError, ValueError) as e:
                wrote["error"] = e

        threads = [
            threading.Thread(target=_read_until, daemon=True, name="exiftool-stdout",
                             args=(process.stdout.fileno(), seq_ready.encode(self._encoding), out)),
            threading.Thread(target=_read_until, daemon=True, name="exiftool-stderr",
                             args=(process.stderr.fileno(), seq_err_post.encode(self._encoding), err)),
            threading.Thread(target=write, daemon=True, name="exiftool-stdin"),
        ]
        for t in threads:
            t.start()

        deadline = time.monotonic() + self.timeout
        for t in threads:
            t.join(max(0.0, deadline - time.monotonic()))

        stalled = any(t.is_alive() for t in threads)
        if stalled or out.get("eof") or err.get("eof") or "error" in wrote:
            partial = err.get("data", b"").decode(self._encoding, "replace").strip()
            self._abandon(threads)
            if stalled:
                reason = NOT_ANSWERED % self.timeout
            else:
                reason = "exited in the middle of a command"
            logger.warning("ExifTool %s (%s); its process was killed.%s", reason, _describe(params),
                           " Last stderr: %s" % partial if partial else "")
            message = "ExifTool %s (%s); its process was killed." % (reason, _counted(params))
            if partial:
                message += " Last stderr: %s" % processes.unnamed(partial, params)[-500:]
            raise ExifToolTimeout(message)

        raw_stdout, raw_stderr = out["data"], err["data"]
        if not raw_bytes:
            raw_stdout = raw_stdout.decode(self._encoding)
            raw_stderr = raw_stderr.decode(self._encoding)
            err_delim = delim
        else:
            err_delim = delim.encode(self._encoding)

        cmd_stdout = raw_stdout.strip()[:-len(seq_ready)]
        cmd_stderr = raw_stderr.strip()[:-len(seq_err_post)]
        n = len(err_delim)
        if cmd_stderr[-n:] != err_delim:
            raise ExifToolVersionError(
                "Exiftool expected to return status on stderr, but got unexpected "
                "character: %r != %r" % (cmd_stderr[-n:], err_delim))
        first = cmd_stderr.rfind(err_delim, 0, -n)

        self._last_stderr = cmd_stderr[:first]
        self._last_stdout = cmd_stdout
        self._last_status = int(cmd_stderr[first + n:-n])
        return self._last_stdout

    def _abandon(self, threads):
        """Kill the process so every pipe closes and every helper thread ends."""
        process = self._process
        try:
            process.kill()
        except OSError:
            pass
        try:
            process.wait(timeout=10)
        except Exception:
            pass
        for t in threads:
            t.join(5)
        for pipe in (process.stdin, process.stdout, process.stderr):
            try:
                pipe.close()
            except Exception:
                pass
        self._flag_running_false()


class ExifToolSession(exiftool.ExifToolHelper, _DrainingExifTool):
    """ExifToolHelper that drains stderr as it goes and gives up after `timeout`: session()'s, and Oracle's."""

    def __init__(self, *args, timeout=DEFAULT_TIMEOUT, encoding=ENCODING,
                 common_args=DEFAULT_COMMON_ARGS, **kwargs):
        self.timeout = timeout
        common_args = list(common_args or [])
        if not any(str(a).lower().startswith("filename=") for a in common_args):
            common_args += ["-charset", "filename=utf8"]
        super().__init__(*args, encoding=encoding, common_args=common_args, **kwargs)

    def run(self):
        """ExifToolHelper's, its ExifTool then ending with this process (processes.end_with_this_process); every
        start goes through here, the one after a timeout too (ExifToolHelper.execute's auto-start). Under a lazy REPLAY
        only the start a command asks for (_DrainingExifTool._sent)."""
        if self.running or (REPLAY is not None and REPLAY.lazy and not self._starting):
            return
        starting, self._starting = self._starting, True
        try:
            super().run()
        finally:
            self._starting = starting
        processes.end_with_this_process(self._process.pid)

    def execute(self, *params, **kwargs):
        """ExifToolHelper's, raising ExifToolFailed, which says what ExifTool said, for a
        command ExifTool failed; logged in full, on one line, its errors before its warnings (#2015: the error that
        failed a command was logged lines below the warning before it)."""
        try:
            return super().execute(*params, **kwargs)
        except ExifToolExecuteError as e:
            if isinstance(e, ExifToolFailed):
                raise
            logger.warning("ExifTool failed a command (exit status %s, %s): %s", e.returncode,
                           _describe(e.cmd), "; ".join(_said(e.stderr)) or "it said nothing")
            raise ExifToolFailed(e.returncode, e.stdout, e.stderr, e.cmd) from None

    def set_tags(self, files, tags, params=None):
        """ExifToolHelper's, a value holding a line break sent escaped, every value with it, under ESCAPED: the one rule
        for Oracle.rewrite and every test's own write alike (_argument refuses a raw line break)."""
        escaped = _escaped(tags)
        if escaped is None:
            return super().set_tags(files, tags, params)
        params = [params] if isinstance(params, str) else list(params or [])
        return super().set_tags(files, escaped, [ESCAPED] + params)


#: What an ExifTool that cannot be started raises: its program missing, or refused by the machine (no_exiftool).
NOT_STARTED = "[WinError 2] The system cannot find the file specified"


def no_exiftool(starts=None):
    """A patch (a `with` block, entered as often as wanted; it gives the stand-in) under which every start of an ExifTool
    raises as one that cannot start does, each attempt appended to `starts`: pyexiftool's own ExifTool, which every
    session (ExifToolSession, any pyexiftool class) is made through. For a scenario of the library's own reads and
    writes, which start none: tests/test_rules_have_one_owner.py holds it for the code, this for a run."""
    def will_not_start(*args, **kwargs):
        if starts is not None:
            starts.append(args)
        raise FileNotFoundError(NOT_STARTED)
    return mock.patch.object(exiftool.ExifTool, "__init__", side_effect=will_not_start)


def session(**options):
    """A session of the machine's ExifTool (installed), given `options` (config_file=config_path() for one that reads or
    writes TagPup's namespace; common_args, timeout): use it in a `with` block."""
    return ExifToolSession(executable=installed(), **options)


#: TagPup's namespace for ExifTool to write it and read it back (config_path): the oracle's sessions open with it.
NAMESPACE_CONFIG = r"""%Image::ExifTool::UserDefined = (
    'Image::ExifTool::XMP::Main' => {
        tagpup => { SubDirectory => { TagTable => 'Image::ExifTool::UserDefined::tagpup' } },
    },
);
%Image::ExifTool::UserDefined::tagpup = (
    GROUPS => { 0 => 'XMP', 1 => 'XMP-tagpup', 2 => 'Image' },
    NAMESPACE => { 'tagpup' => '""" + bake.URI + r"""' },
    WRITABLE => 'string',
    PhotoModel => { }, FaceModel => { }, Fingerprint => { }, PhotoVector => { },
    FacesFound => { Writable => 'integer' },
    FaceVectors => { List => 'Seq' },
);
1;
"""


def _holds_config(path):
    try:
        with open(path, encoding="utf-8", newline="") as handle:
            return handle.read() == NAMESPACE_CONFIG
    except OSError:
        return False


def config_path():
    """The path of a file holding NAMESPACE_CONFIG, for the `config_file=` of a session that reads or writes a bake: in
    the user's temp folder, named for its text, so every process and thread shares one file of one text and a changed
    text is a new file. Written whole under a name of its own and moved into place, so a process stopped part way leaves
    no half of it."""
    digest = hashlib.sha256(NAMESPACE_CONFIG.encode("utf-8")).hexdigest()[:16]
    path = os.path.join(tempfile.gettempdir(), "tagpup-bake-%s.config" % digest)
    if _holds_config(path):
        return path
    part = "%s.%d.%d.part" % (path, os.getpid(), threading.get_ident())
    with open(part, "w", encoding="utf-8", newline="") as handle:
        handle.write(NAMESPACE_CONFIG)
    try:
        os.replace(part, path)
    except OSError:
        # Two test processes writing it at once: Windows refuses the replace of a file the other's ExifTool has open.
        # The other's holds the same text, or this is an error.
        os.remove(part)
        if not _holds_config(path):
            raise
    return path


#: The oracle's whole read of a file (its warnings are READER_READ's). The session's own common -G
#: (DEFAULT_COMMON_ARGS) is given after each command's and wins over a -G0:1 in it, naming IFD0's and IFD1's Orientation
#: alike, so the oracle has a session of its own whose common arguments are -n alone. Keys read so (ExifTool 13.59):
#: "EXIF:IFD0:Orientation", "XMP:XMP-dc:Subject"; a group whose family 1 is its family 0 is named once, "IPTC:Keywords",
#: and a second APP13's "IPTC:IPTC2:Keywords". The file system's group (File:System: the folder, the file's name, size
#: and dates) is left out: it is no field of the file, the comparison sets the File group aside (SET_ASIDE), and an
#: answer naming a folder or a file's dates is never kept for the tests' replay.
WHOLE_READ = ("-j", "-G0:1", "-a", "-all:all", "--System:all")
#: What ExifTool says of a file as it reads it, every warning and error of its validation: by their copy numbers (family
#: 4), as one key holds one ("ExifTool:Warning", "ExifTool:Copy1:Warning"); -G0:1 answers the first warning alone.
READER_READ = ("-j", "-G0:4", "-a", "-ExifTool:Warning", "-ExifTool:Error", "-validate")
#: The group of what ExifTool says of a file as it reads it, as ExifTool 13.59 names it: "ExifTool:Warning" (a warning,
#: "Value for IFD0 tag 0x011a XResolution overlaps IFD"), "ExifTool:Error", and "ExifTool:Validate" (the counts of errors,
#: warnings and minor warnings, "0 14 0").
READER_SAYS = "ExifTool"
#: What Oracle.rewrite's new file is named beside the file it rewrites, before it is moved over it.
REWRITTEN = ".oracle_new"


def written_values(values):
    """{field: what a write of `values` ({field: value}, as the library's journal keeps them) leaves in it}: None for a
    value of no text, which clears the field (fields.as_written); a list of its texts for a list field (fields.LIST_FIELDS)
    or a value of more than one text; else its one text. The one rule of a value written outside the library's writer:
    the oracle's rewrite's (Oracle.rewrite, by the name ExifTool writes each as) and the tests' table of files'
    (tests/files_table.py, by the key each is read by)."""
    made = {}
    for field, value in values.items():
        texts = core_fields.as_written(field, value)
        if not texts:
            made[field] = None
        elif core_fields.read_key(field) in core_fields.LIST_FIELDS or len(texts) > 1:
            made[field] = list(texts)
        else:
            made[field] = texts[0]
    return made


#: The oracle's rewrite edits every XMP packet a file holds, one outside its format's place too (a TIFF's later page's,
#: tag 700 of IFD1: tiff_pages), as ExifTool's write did until 13.67 and the library's does (segment_edits.new_tiff):
#: ExifTool's read answers a property from the last packet holding it, so a write leaving a later page's packet is read
#: back as not written. ExifTool 13.67 leaves such a packet unless told (its StrictXMP option, 1 by default; an older
#: ExifTool takes the option and has no use for it): of the 82 photo items of tests/corpus.py, tiff_pages alone is
#: written otherwise by 13.69 than by 13.59 by default, and none with it (counted 2026-12-18).
EVERY_PACKET = ("-api", "StrictXMP=0")


class Oracle:
    """ExifTool's whole read of files, every tag of every group (WHOLE_READ) under -n, and its rewrite of one, in a
    session of its own, which knows TagPup's namespace. Use it in a `with` block: its ExifTool, the machine's (installed),
    is started as the block is entered, and a start that fails raises there (a machine with no ExifTool fails an oracle
    test, never skips it)."""

    def __init__(self):
        self._et = None

    def __enter__(self):
        self._et = session(config_file=config_path(), common_args=["-n"])
        self._et.__enter__()
        return self

    def __exit__(self, *problem):
        et, self._et = self._et, None
        return et.__exit__(*problem)

    def whole(self, photo_paths):
        """{paths.key(path): {tag: value}} of ExifTool's whole read of each (WHOLE_READ), with what it says of each
        (READER_READ's READER_SAYS tags). A file the second read leaves out (held a moment by another program) is raised,
        never read as one that says nothing. A row holding no `ExifTool:Validate` was not ExifTool's read: raised too."""
        rows = {paths.key(row.get("SourceFile", "")): row
                for row in json.loads(self._et.execute(*WHOLE_READ, *photo_paths) or "[]")}
        answered = set()
        for said in json.loads(self._et.execute(*READER_READ, *photo_paths) or "[]"):
            key = paths.key(said.get("SourceFile", ""))
            answered.add(key)
            row = rows.setdefault(key, {})
            row.update((tag, value) for tag, value in said.items() if tag.split(":")[0] == READER_SAYS)
        if set(rows) - answered:
            raise OSError("ExifTool answered the whole read of a copy and not the read of what it says of it")
        if any("%s:Validate" % READER_SAYS not in row for row in rows.values()):
            raise OSError("a row of the oracle's read holds no ExifTool:Validate: it was not ExifTool's read")
        return rows

    def rewrite(self, photo_path, values, new_path=None):
        """ExifTool's rewrite of `values` ({field: value}, as the library's journal keeps them; non-empty) into the file
        at `photo_path`, in one command into the new file at `new_path`, the clears (a field whose value is empty,
        `-FIELD=`) before the values; with no `new_path`, into a new file beside it (REWRITTEN) then moved over it.
        Nothing is checked: the caller compares what each copy holds. A value holding a line break is sent escaped,
        every value with it (ExifToolSession.set_tags). `-m`: an objection ExifTool calls minor does not
        stop it (a photo with two rdf:about attributes in its XMP takes a write, DECISIONS 2026-10-27; it also stops
        ExifTool cutting an IPTC value to IPTC's length, so the value is cut first, fields.as_written). EVERY_PACKET:
        every XMP packet the file holds is edited, a later page's of a TIFF too, as the library's write edits them. A
        struct field's value is its one text (bake.region_text), an empty one clearing the structure whole. Raises
        ExifToolFailed when ExifTool fails, the file as it was."""
        target = new_path or photo_path + REWRITTEN
        params, clear = {}, []
        for field, value in written_values(values).items():
            if value is None:
                clear.append("-%s=" % field)
            else:
                params[core_fields.WRITTEN_AS.get(field, field)] = value
        if params:
            self._et.set_tags([photo_path], tags=params, params=[*EVERY_PACKET, "-m", "-o", target] + clear)
        else:
            self._et.execute(*clear, *EVERY_PACKET, "-m", "-o", target, photo_path)
        if new_path is None:
            os.replace(target, photo_path)


# ---- The comparison of two copies by the oracle's read (tools/metadata_check.py; the conformance suite) ----

#: Segments of a JPEG the writers edit (containers' kinds); every other is the photo's own.
METADATA = frozenset({"exif", "xmp", "xmp-extension", "iptc"})
#: The tags of what ExifTool says of a file (READER_SAYS) compared, by their name: its validation's counts ("0 14 0")
#: are not.
SAID = frozenset({"Warning", "Error"})
#: Groups and tags of ExifTool's read that are no field of the file: the file system's, those derived from others, the
#: version of the ExifTool that read it.
SET_ASIDE = frozenset({"SourceFile", "File", "Composite", "ExifTool:ExifToolVersion"})
#: Tags the two writers leave differently by design, as ExifTool 13.59 reads them (each seen in its output,
#: tests/test_a_library_checked_on_copies_against_exiftool.py): the XMP toolkit names the program that wrote the packet last, which
#: ExifTool's rewrite makes itself and the own writer's patch leaves; where the thumbnail lies in the EXIF block, which a
#: rewrite of the block lays out again and a patch leaves (the thumbnail's length is compared). Neither writer updates an
#: IPTCDigest held (DECISIONS 2026-11-03), so it is compared too. The IPTC version datasets (1:00, 2:00): ExifTool adds
#: them to every IPTC block it writes, the own writer to a record that holds a dataset (iptc_block), and leaves a block
#: an XMP-only save does not write as it was (DECISIONS 2026-11-03, 2026-11-05); no reader reads them.
KNOWN = frozenset({"XMP:XMP-x:XMPToolkit", "EXIF:IFD1:ThumbnailOffset", "IPTC:EnvelopeRecordVersion",
                   "IPTC:ApplicationRecordVersion"})
#: The tags the EXIF standard requires of an IFD, which ExifTool's rewrite gives an IFD it makes and the library's does
#: not: an EXIF segment the photo lacked (its IFD0) or an Exif IFD its EXIF lacked, made by the library, holds the fields
#: written alone (exif_block; DECISIONS 2026-12-01). A difference in one the original does not hold and the own copy
#: does not either is no difference; one the original holds is compared as any tag.
MADE = frozenset({"EXIF:IFD0:XResolution", "EXIF:IFD0:YResolution", "EXIF:IFD0:ResolutionUnit",
                  "EXIF:IFD0:YCbCrPositioning", "EXIF:ExifIFD:ExifVersion", "EXIF:ExifIFD:ComponentsConfiguration",
                  "EXIF:ExifIFD:ColorSpace", "EXIF:ExifIFD:ExifImageWidth", "EXIF:ExifIFD:ExifImageHeight"})
#: How ExifTool's validation begins its saying a copy lacks one ("Missing required JPEG IFD0 tag 0x0213
#: YCbCrPositioning": the IFD's family 1 group, the tag's id and its name).
MADE_SAYS = "Missing required JPEG "
#: What every operation's planner reads of a copy.
READ = tuple(dict.fromkeys(tagging.SAVE_READ + tuple(core_fields.caption_fields("")) + dates.DATE_TAKEN_FIELDS
                           + (core_fields.ORIENTATION, core_fields.PRESERVED_NAME)))
#: A keyword and a person no photo holds (fictional), a caption and a name kept; each but the person holds letters
#: outside ASCII (IPTC's character set, XMP's escaping, EXIF's UCS-2 XPComment and ASCII ImageDescription).
KEYWORD, PERSON = "Shadow Check/Lantern Walk \u00e0 Br\u00e9z\u00e9", "Wren Halloway"
CAPTION = "Lanterns along the harbour wall \u2014 caf\u00e9 & <quay>"
PRESERVED = "F\u00eate des lanternes \u2014 0412.jpg"
SHIFT_MINUTES = 90


def _keywords(add, remove):
    return lambda library: tagging.keywords_planner(library, lambda _path, held: (add(held), remove(held)))


def _fixed(values):
    return lambda _library: lambda _path, _held: values


def _preserved(_library):
    """Smart Rename's planner (photos.preserve_names): the name kept, unless the photo keeps one already."""
    return lambda _path, held: {} if held.get(core_fields.PRESERVED_NAME) else {core_fields.PRESERVED_NAME: PRESERVED}


#: (name, planner(library) -> plan_one(path, held) answering a file_changes.Plan or a dict of values).
OPERATIONS = (
    ("keyword added", _keywords(lambda held: [KEYWORD], lambda held: [])),
    ("last keyword taken off", _keywords(lambda held: [], lambda held: held[-1:])),
    ("person added", _keywords(lambda held: [vocabulary.person_tag(PERSON, [], [])], lambda held: [])),
    ("caption set", _fixed(core_fields.caption_fields(CAPTION))),
    ("caption cleared", _fixed(core_fields.caption_fields(""))),
    ("Date Taken shifted", lambda _library: photo_actions.date_shift_plan(SHIFT_MINUTES)),
    ("turned right", lambda _library: photo_actions.rotate_plan("right")),
    ("mirrored", lambda _library: photo_actions.rotate_plan("mirror")),
    ("preserved name set", _preserved),
)


def outside(data):
    """(every segment of the JPEG `data` but its metadata ones, its picture), or None when it is no JPEG with a scan."""
    layout = containers.read(io.BytesIO(data))
    if not isinstance(layout, containers.Jpeg) or not layout.has_picture:
        return None
    return [data[each.offset:each.end] for each in layout.segments if each.kind not in METADATA], data[layout.image_offset:]


def written(fields, path, values, own):
    """(how the library's write went: patch, rewrite, unchanged or failed; the fields it left stale; why it failed), of
    `values` into the file at `path` through `fields` (an operation's Fields). `own`: the write is a journaled one's,
    given a `saving` that saves nothing, the own writer's patch tried first, else the library's rewrite; else a write
    given no `saving` (a just-look photo's), the library's rewrite where it takes the photo."""
    how = []
    saving = (lambda _record, _before: how.append("patch")) if own else None
    try:
        stale = fields.write(path, values, saving=saving, scratch_written=lambda: how.append("rewrite"))
    except Exception as error:
        return "failed", (), str(error)
    return (how[0] if how else "unchanged"), tuple(stale), None


def _same(a, b):
    """Do two values of ExifTool's read hold the same, in any order, one held empty as one not held?"""
    return sorted(core_fields.field_values(a)) == sorted(core_fields.field_values(b))


def _said_of(row):
    """{(name, text)} of what ExifTool says of a file as it reads it (READER_SAYS's SAID tags, every copy)."""
    return {(tag.rsplit(":", 1)[-1], str(value)) for tag, value in row.items()
            if tag.split(":")[0] == READER_SAYS and tag.rsplit(":", 1)[-1] in SAID}


def _made_lacks(text, original):
    """Whether ExifTool's saying `text` of the own copy is that it lacks a MADE tag (MADE_SAYS) the original does not
    hold: the IFD the library made holds the fields written alone."""
    words = text.split()
    if not text.startswith(MADE_SAYS) or len(words) < 7:
        return False
    tag = "EXIF:%s:%s" % (words[3], words[-1])
    return tag in MADE and tag not in original


def tags_differing(original, theirs, own, stale):
    """The tags of ExifTool's whole read on which the two sides differ (a field the own writer left stale: own's holds
    other than the original's; what ExifTool says of the copy, READER_SAYS, named "ExifTool:Warning" or
    "ExifTool:Error": own's says a thing neither ExifTool's copy nor the original says, but that it lacks a MADE tag;
    a MADE tag neither the original nor own's holds: none). A tag's field is its family 0 group and its name
    (WHOLE_READ's keys)."""
    found = ["%s:%s" % (READER_SAYS, name) for name in
             sorted({name for name, text in _said_of(own) - _said_of(theirs) - _said_of(original)
                     if not _made_lacks(text, original)})]
    for tag in sorted(set(theirs) | set(own)):
        group = tag.split(":")[0]
        if group in SET_ASIDE or tag in SET_ASIDE or tag in KNOWN or group == READER_SAYS:
            continue
        if tag in MADE and tag not in original and tag not in own:
            continue
        if group == "MakerNotes" or "%s:%s" % (group, tag.rsplit(":", 1)[-1]) in stale:
            # A maker note ExifTool cannot parse (bad offsets) is dropped by its rewrite and kept byte for byte by the
            # own writer: the own writer's reads as the original's, or it is a difference (#3109).
            # A maker note tag that reads as ExifTool's copy reads is no difference either: ExifTool's rewrite of a note
            # it cannot parse changes what it reads, and the own copy agrees with it (#3112).
            if not _same(own.get(tag), original.get(tag)) and (
                    group != "MakerNotes" or not _same(own.get(tag), theirs.get(tag))):
                found.append(tag)
        elif not _same(theirs.get(tag), own.get(tag)):
            found.append(tag)
    return found
