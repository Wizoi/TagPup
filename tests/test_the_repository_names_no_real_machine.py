"""The repository is public: no tracked file names a real machine, share, tailnet or home folder.

A test, a fixture or a comment that needs a server, a tailnet or a folder uses a stand-in: the share host
`photoserver` (`photoserver-test` for a second), a tailnet name under `example-tailnet.ts.net`, a drive folder such
as `D:/Photos`. A path copied from a real machine into a test was the way the owner's server, PC and home folders
reached the repository before it went public; this test is the generic half of that guard (the owner keeps a list of
the real names outside the repository, checked before a push).

A new stand-in is a generic word, added below on purpose.
"""
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from tagpup.core import processes  # noqa: E402

#: Share hosts a test or a document may name: the stand-ins, and words a path's or a regex's spelling shows as a host by
#: accident (`\\?\UNC\...`, `\\.\Device`, a `{pictures}\Season` folder after a placeholder, `\\bbackInPage`, `<Tools>\\key\\tagpup-key`).
HOSTS = frozenset("""
    photoserver photoserver-test photo-server-in-the-hall nas harbour-nas server fileserver other localhost
    unc device data deep downloads pictures season clients scripts tagpup tagpuptestcache bbackinpage homeserver host key
""".split())

#: Folders at the top of drive D: a test or a document may name.
D_FOLDERS = frozenset("""
    photos photosx pictures library training meet meets run trip trips harbour east cross-country finish scans
    clips moved gone elsewhere other other0 other2 other-2 serverfolders evict fotos data test_data tagpup path
    definitely nope also nowhere where folder aaaa bbbb old pho notundertheroots
""".split())

#: Folders under a `src` folder: the checkout a test pretends to be in.
SRC_FOLDERS = frozenset({"tagpup", "x", "wt"})

UNC = re.compile(r"(?<![:\w\\/])(?:\\\\\\\\|\\\\|//)([A-Za-z][A-Za-z0-9-]{2,})(?:\\\\|\\|/)(?=[A-Za-z0-9$])")
ESCAPE = re.compile(r"(?:x[0-9a-fA-F]{2}|u[0-9a-fA-F]{4}|U[0-9a-fA-F]{8})")
TAILNET = re.compile(r"[A-Za-z0-9-]+\.([A-Za-z0-9-]+)\.ts\.net\b")
D_PATH = re.compile(r"(?<![A-Za-z])[Dd]:(?:\\\\|\\|/)+([A-Za-z0-9_.-]+)")
SRC_PATH = re.compile(r"(?<![A-Za-z])[A-Za-z]:(?:\\\\|\\|/)+[Ss][Rr][Cc](?:\\\\|\\|/)+([A-Za-z0-9_.-]+)")
USERS_PATH = re.compile(r"(?<![A-Za-z])[A-Za-z]:(?:\\\\|\\|/)+Users(?:\\\\|\\|/)+([A-Za-z0-9_.-]+)", re.I)
#: A file at the top of D: is a stand-in by its extension; a folder of one or two letters by its length, a year or a
#: date by its digits.
A_FILE = re.compile(r".+\.[A-Za-z0-9]{2,4}$")

#: The users a path under C:/Users may name: stand-ins, and the fictional people of the tests.
USERS = frozenset({"me", "someone", "user", "you", "public", "default", "wren", "..."})


def leaks(text):
    """The names in `text` that are no stand-in: (kind, name) pairs."""
    found = []
    for m in UNC.finditer(text):
        host = m.group(1)
        if not ESCAPE.match(host) and host.lower() not in HOSTS:
            found.append(("share host", host))
    for m in TAILNET.finditer(text):
        if m.group(1) != "example-tailnet":
            found.append(("tailnet", m.group(0)))
    for m in D_PATH.finditer(text):
        folder = m.group(1).rstrip(".")
        if len(folder) > 2 and not A_FILE.match(folder) and not folder[0].isdigit() and folder.lower() not in D_FOLDERS:
            found.append(("folder on D:", folder))
    for m in SRC_PATH.finditer(text):
        if m.group(1).lower() not in SRC_FOLDERS:
            found.append(("checkout under src", m.group(1)))
    for m in USERS_PATH.finditer(text):
        if m.group(1).lower() not in USERS:
            found.append(("home folder", m.group(1)))
    return found


def tracked_texts():
    listed = processes.run(["git", "-C", ROOT, "ls-files", "-z"], capture_output=True, text=True, encoding="utf-8")
    for name in listed.stdout.split("\0"):
        # This file's own examples of a real-looking name are what it checks for, not a leak.
        if not name or name == "tests/" + os.path.basename(__file__) or name.endswith((".png", ".jpg", ".ico", ".woff2",
                                                                                       ".ttf", ".db")):
            continue
        try:
            with open(os.path.join(ROOT, name), encoding="utf-8") as handle:
                yield name, handle.read()
        except (UnicodeDecodeError, OSError):
            continue


class NoTrackedFileNamesARealMachine(unittest.TestCase):
    def test_every_share_tailnet_and_folder_a_tracked_file_names_is_a_stand_in(self):
        found = sorted({(name, kind, value) for name, text in tracked_texts() for kind, value in leaks(text)})
        self.assertEqual([], found, "a real machine's name in a tracked file: use a stand-in (photoserver, "
                                    "example-tailnet, D:/Photos), or add a generic word to this test's lists")

    def test_the_check_tells_a_real_name_from_a_stand_in(self):
        self.assertEqual([], leaks(r'"\\\\photoserver\\Pictures\\2024", //photoserver/Pictures, \\nas\photos '
                                   r'desktop-pc.example-tailnet.ts.net D:/Photos/Run 2 D:\\p\\a.jpg D:/a.jpg '
                                   r'C:/src/TagPup/docs "\\x00-\\x1f" C:\Users\me https://ns.adobe.com/xap/1.0/'))
        self.assertEqual([("share host", "wizardhall"), ("tailnet", "laptop.tail9f8e7d.ts.net"),
                          ("folder on D:", "MyFamily"), ("checkout under src", "jdoe"), ("home folder", "jdoe")],
                         leaks(r'"\\\\wizardhall\\Pictures" laptop.tail9f8e7d.ts.net D:\MyFamily\x '
                               r'C:\src\jdoe\repo C:\Users\jdoe\x'))


if __name__ == "__main__":
    unittest.main()
