"""I95: a server, Windows or Linux, runs the one ffmpeg build locks/ffmpeg.json pins, and that build does what TagPup
asks of ffmpeg: `-encoders` lists h264_nvenc and libx264 (a conversion's two encoders, NVENC and its fallback) with
native aac and mjpeg, `-hwaccels` lists cuda, ffprobe runs and reads a clip's stream, and a read given the product's
`-protocol_whitelist file` and `-format_whitelist` (tagpup.files.video_frames) takes each of the six demuxers and the
file protocol it names, and refuses a clip of a reader it leaves out.

`asked_of_the_pin` is the check; this file runs it on GitHub's Linux job, where the job puts the linux64-gpl pin on
the PATH (on Windows every test here skips), and tests/test_github_tests_what_a_server_installs.py on Windows, where
tests.yml puts the win64-gpl pin there; release.yml asks it of that pin before it writes a release. On a developer's PC, whose ffmpeg is PATH's or winget's, it skips; on GitHub a
PATH without the pin fails.
"""
import json
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from tagpup.core import processes  # noqa: E402
from tagpup.files import video_frames  # noqa: E402

#: The one ffmpeg build: its tag, version, mirror, renew-by date and each platform's archive.
PIN = os.path.join(ROOT, "locks", "ffmpeg.json")
ON_GITHUB = os.environ.get("GITHUB_ACTIONS") == "true"
#: Seconds one ffmpeg or ffprobe run of the check may take.
RUN_SECONDS = 60


def the_pin():
    with open(PIN, encoding="utf-8") as handle:
        return json.load(handle)


def run(*command):
    """(exit code, what it printed) of one run, both streams together."""
    done = processes.run(list(command), capture_output=True, text=True, encoding="utf-8", errors="replace",
                         timeout=RUN_SECONDS)
    return done.returncode, done.stdout + done.stderr


def listed(out):
    """The names of an `-encoders` or `-demuxers` list: the column after its flags, whose width is the dashes' line;
    a demuxer of several names (`mov,mp4,m4a,...`) gives each."""
    lines = out.splitlines()
    rule = next(i for i, line in enumerate(lines) if line.strip() and set(line.strip()) == {"-"})
    width = len(lines[rule].strip())
    return {name for line in lines[rule + 1:] if line[width + 2:].split()
            for name in line[width + 2:].split()[0].split(",")}


def asked_of_the_pin(test):
    """Fail `test` unless the ffmpeg and ffprobe on PATH are the pinned build and it does what TagPup asks; skip it,
    off GitHub, when they are another build."""
    version = the_pin()["version"]
    found = {name: shutil.which(name) for name in ("ffmpeg", "ffprobe")}
    for name, path in found.items():
        said = run(path, "-version")[1].splitlines()[:1] if path else []
        if not (said and said[0].startswith("%s version %s-" % (name, version))):
            why = "%s on PATH is %s, not the pinned build %s" % (name, said[0] if said else "not there", version)
            if ON_GITHUB:
                test.fail(why + ": the workflow puts locks/ffmpeg.json's build on the PATH")
            test.skipTest(why)
    ffmpeg, ffprobe = found["ffmpeg"], found["ffprobe"]
    code, out = run(ffmpeg, "-hide_banner", "-encoders")
    test.assertEqual(0, code, out)
    test.assertEqual([], sorted({"h264_nvenc", "libx264", "aac", "mjpeg"} - listed(out)), "encoders the build lacks")
    code, out = run(ffmpeg, "-hide_banner", "-hwaccels")
    test.assertEqual(0, code, out)
    test.assertIn("cuda", out.split())
    protocols, readers = video_frames.PROTOCOLS, video_frames.READERS
    code, out = run(ffmpeg, "-hide_banner", "-demuxers")
    test.assertEqual(0, code, out)
    test.assertEqual([], sorted(set(readers[1].split(",")) - listed(out)), "demuxers the build lacks")
    code, out = run(ffmpeg, "-hide_banner", "-protocols")
    test.assertEqual(0, code, out)
    inputs = out.split("Input:", 1)[1].split("Output:", 1)[0].split()
    test.assertEqual([], sorted(set(protocols[1].split(",")) - set(inputs)), "input protocols the build lacks")

    folder = tempfile.mkdtemp(prefix="pinned_ffmpeg_")
    test.addCleanup(shutil.rmtree, folder, True)
    for name in ("clip.avi", "clip.mkv"):
        code, out = run(ffmpeg, "-hide_banner", "-v", "error", "-f", "lavfi", "-i", "color=c=gray:s=32x32:d=0.2",
                        "-c:v", "mjpeg", os.path.join(folder, name))
        test.assertEqual(0, code, out)
    code, out = run(ffprobe, "-v", "error", "-show_entries", "stream=codec_name", "-of", "csv=p=0",
                    os.path.join(folder, "clip.avi"))
    test.assertEqual((0, "mjpeg"), (code, out.strip()), "ffprobe reads a clip's stream")
    taken = [ffmpeg, "-hide_banner", "-v", "error", *protocols, *readers, "-i"]
    code, out = run(*taken, os.path.join(folder, "clip.avi"), "-f", "null", "-")
    test.assertEqual(0, code, "an avi read within the product's whitelists: %s" % out)
    code, out = run(*taken, os.path.join(folder, "clip.mkv"), "-f", "null", "-")
    test.assertNotEqual(0, code, "a matroska clip, a reader the whitelist leaves out, is refused")
    test.assertIn("not on whitelist", out)


@unittest.skipUnless(sys.platform.startswith("linux"), "the Linux server's ffmpeg: GitHub's Linux job")
class ALinuxServerRunsThePinnedFfmpeg(unittest.TestCase):
    def test_the_pinned_linux_build_does_what_tagpup_asks_of_ffmpeg(self):
        asked_of_the_pin(self)


if __name__ == "__main__":
    unittest.main()
