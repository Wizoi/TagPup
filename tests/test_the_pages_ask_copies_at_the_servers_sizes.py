"""The sizes the pages ask a photo's copy at are the server's (photos.PAGE_SIZES; docs/plans/door-hardening.md, DH6b):
the server makes a copy at those alone and refuses any other (I111, test_a_viewers_script_leaves_this_pc_its_photos),
so a size a page starts to ask, or stops asking, is a change to that one list too. Read from the pages' code: every
call of photoFileUrl (web/common/file-addresses.js) and the sizes its second argument can be.
A program that is not a page keeps its sizes in photos.PROGRAM_SIZES, whatever the pages come to ask.
"""
import os
import re
import unittest
from unittest import mock

from tagpup.services import photos

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
#: A constant of a page's module: `const NAME = 300;`, or a list of them (`[300, 1080]`, `Object.freeze([...])`).
CONSTANT = re.compile(r"\bconst\s+([A-Z_][A-Z0-9_]*)\s*=\s*(?:Object\.freeze\()?(\[[\d,\s]*\]|\d+)")
#: The sizes a page asks through a value it was handed rather than one of its constants: the slideshow's (a copy for
#: the device, one of its SIZES) and an album's header (albumHeader's `size`, its default or each caller's third).
HANDED = {os.path.join("common", "slideshow.js"): "SIZES", os.path.join("tagpup", "album-page.js"): "albumHeader"}


def _arguments(text, start):
    """The top-level arguments of the call whose `(` is at `start` in `text`, as written."""
    depth, at, found = 0, start + 1, []
    for index in range(start, len(text)):
        if text[index] in "([{":
            depth += 1
        elif text[index] in ")]}":
            depth -= 1
            if depth == 0:
                return found + [text[at:index].strip()]
        elif text[index] == "," and depth == 1:
            found.append(text[at:index].strip())
            at = index + 1
    raise AssertionError("a call that does not close")


def _calls(text, name):
    return [_arguments(text, match.end() - 1) for match in re.finditer(r"\b%s\(" % name, text)]


def _numbers(expression, constants):
    """The pixel sizes `expression` can be: its numbers, and the values of the module's constants it names."""
    sizes = {int(number) for number in re.findall(r"(?<![\w.\[])\d+(?![\w.])", re.sub(r"\[\d+\]", "", expression))}
    for name in re.findall(r"\b[A-Z_][A-Z0-9_]*\b", expression):
        sizes |= constants[name]
    return sizes


def sizes_the_pages_ask():
    """Every size a page's code asks a photo's copy at: {module: its sizes}. No size, or 0, is the file itself."""
    asked = {}
    for folder, _dirs, files in os.walk(WEB):
        for name in files:
            if not name.endswith(".js") or "node_modules" in folder:
                continue
            path = os.path.join(folder, name)
            module = os.path.relpath(path, WEB)
            with open(path, encoding="utf-8") as f:
                text = f.read()
            calls = _calls(text, "photoFileUrl")
            if module == os.path.join("common", "file-addresses.js") or not (calls or "albumHeader(" in text):
                continue
            constants = {found: {int(n) for n in re.findall(r"\d+", value)} for found, value in CONSTANT.findall(text)}
            sizes = set()
            for args in calls:
                if len(args) > 1:
                    wanted = args[1]
                    if HANDED.get(module) == "SIZES" and wanted == "show.px":
                        sizes |= constants["SIZES"]
                    elif HANDED.get(module) == "albumHeader" and wanted == "size":
                        sizes |= {int(n) for n in re.findall(r"albumHeader\([^)]*size\s*=\s*(\d+)", text)}
                    else:
                        read = _numbers(wanted, constants)
                        if not read:
                            raise AssertionError("%s asks a copy at %r, a size this test cannot read" % (module, wanted))
                        sizes |= read
            for args in _calls(text, "albumHeader"):
                if len(args) > 2 and not args[2].startswith("size"):
                    sizes |= _numbers(args[2], constants)
            sizes.discard(0)
            if sizes:
                asked[module] = sizes
    return asked


class TheSizesThePagesAsk(unittest.TestCase):
    def test_the_server_makes_copies_at_the_sizes_the_pages_ask_and_no_other(self):
        asked = sizes_the_pages_ask()
        for module in ("tagpup/grid.js", "tagpup/photo.js", "common/slideshow.js", "tagpup/mobile-albums.js",
                       "faces/selection.js", "workbench/looked.js", "common/today-export.js"):
            self.assertIn(os.path.normpath(module), asked, "the pages' sizes read from each module that asks one")
        self.assertEqual(sorted(photos.PAGE_SIZES), sorted(set().union(*asked.values())),
                         "photos.PAGE_SIZES is the pages' sizes: %s" % asked)

    def test_a_program_that_is_not_a_page_keeps_its_size_when_the_pages_stop_asking_it(self):
        """A picture frame's sync asks 2048 at this PC's door; only an album's header happens to ask it too."""
        with mock.patch.object(photos, "PAGE_SIZES", photos.PAGE_SIZES - {2048}):
            self.assertEqual(photos.page_size("2048"), 2048)


if __name__ == "__main__":
    unittest.main()
