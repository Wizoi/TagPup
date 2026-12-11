"""No page spells a colour, a corner or an effect of its own: web/common/theme.css holds them, once for each set
(docs/plans/workbench-first-slice.md, S2).

A literal colour in a page's stylesheet is the same in the dark set and the light one: white text on a light ground, an
indigo tint the theme no longer has, a second palette (Activity's was one, S1). So every colour is a token of theme.css
(a tint of one is `color-mix(in srgb, var(--accent) 12%, transparent)`; words over a scrim on a photo `--on-scrim`, the
same in both sets as the scrim is), every corner `var(--radius)` or, for a dot or a count, `var(--radius-pill)`; and the
look's effects are gone: no gradient, no blur, no clipped text fill, no press that shrinks a button (an `:active`
scale under 1; a dialog's entry `scale(0.97)` to `scale(1)` is motion, kept), no shadow but a focus ring
(`0 0 0 Npx var(--x)`), since a card is told from what is under it by its tone and its line.

Amber's fill is never words: `color: var(--accent)` is 1.7:1 on the light ground (words in amber are `--accent-text`),
and words on the amber fill are `--on-accent`, the one ink measured on it in both sets (a ground token there read 1.5:1
in one set or the other). The names theme.css kept for one cut as aliases (S1) are gone: no stylesheet, page or module
under web/ spells one, theme.css included, a fallback (`var(--card-shadow, none)`) or a script's `style` too.

Every stylesheet under web/ but theme.css is counted, with each page's `style="..."` attributes; what a file still
spells is its line in LEFT, a count that may only go down (the failure prints the line to paste); a file at nought has
no line. Only colours a value spells count, never a selector (`#face-edit` is an id, #3918).
"""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_the_pages_wear_one_theme import PAGES, WEB, read, stylesheets, without_comments  # noqa: E402

THEME = "common/theme.css"

#: What each file still spells, by its path under web/. Only down; a file at nought has no line.
LEFT = {
    # The phone's (Views'; dark on every host until it has a More screen): amber as words three times, which is its
    # fill only in the light set, and the chosen library's inset bar.
    "tagpup/mobile.css": 4,
}

NAMED = ("white", "black", "red", "green", "blue", "gray", "grey", "orange", "yellow", "purple", "pink", "silver",
         "gold", "navy", "teal", "maroon", "olive", "lime", "aqua", "fuchsia", "crimson")
COLOUR = re.compile(r"#[0-9a-f]{3,8}\b|\b(?:rgba?|hsla?)\(|(?<![\w-])(?:%s)(?![\w-])" % "|".join(NAMED), re.I)
DECLARATION = re.compile(r"([\w-]+)\s*:\s*([^;{}]+?)\s*(?=[;}])")
RING = re.compile(r"^0 0 0 \d+px var\(--[\w-]+\)$")
PRESS = re.compile(r"scale\(\s*0?\.\d+\s*\)")
TOKEN = re.compile(r"var\([^()]*\)")
#: The names theme.css kept for one cut as aliases (S1), each now the token it became.
RETIRED = ("font-heading", "font-body", "radius-small", "radius-card", "radius-sheet", "badge-matched",
           "badge-matched-bg", "badge-unmatched", "badge-unmatched-bg", "accent-glow", "card-shadow", "bg-card",
           "text-color")
SPELLS_RETIRED = re.compile(r"--(?:%s)(?![\w-])" % "|".join(RETIRED))
#: A colour a script sets: `el.style.x = ...;` or `color: ...` inside a style string (#3894, #3916, #3930).
SCRIPT_STYLE = re.compile(r"\.style\.\w+\s*=\s*[^;]*;|[\w-]*(?:color|background|border|fill|stroke|outline)[\w-]*"
                          r"\s*:\s*[^;'\"`]*", re.I)
AMBER_WORDS = re.compile(r"(?<![\w-])color\s*[:=]\s*'var\(--accent\)'")


def counted():
    """Every file the guard counts, by its path under web/: each stylesheet but theme.css, and each page's html."""
    names = ["%s/%s" % (folder, html) for folder, html, _desktop in PAGES]
    for folder, _dirs, files in os.walk(WEB):
        for name in files:
            path = os.path.relpath(os.path.join(folder, name), WEB).replace(os.sep, "/")
            if name.endswith(".css") and path != THEME:
                names.append(path)
    return sorted(names)


def css_of(name):
    """A stylesheet without its comments, or a page's style attributes, each as a rule of its own."""
    text = read(WEB, *name.split("/"))
    if name.endswith(".html"):
        return "\n".join("[style] {%s;}" % attr for attr in re.findall(r'\sstyle="([^"]*)"', text))
    return without_comments(text)


def rules(css):
    """{the rule's place: (its selector, {property: value})}, `!important` taken off a value."""
    found = {}
    for match in DECLARATION.finditer(css):
        brace = css.rfind("{", 0, match.start())
        start = max(css.rfind("}", 0, brace), css.rfind("{", 0, brace)) + 1
        value = match.group(2).replace("!important", "").strip()
        found.setdefault(brace, (" ".join(css[start:brace].split()), {}))[1][match.group(1).lower()] = value
    return found


def spelled(name):
    """What the file spells of its own, one line a thing: the selector, then the declaration."""
    said = []
    for selector, props in rules(css_of(name)).values():
        for prop, value in props.items():
            what = "%s { %s: %s }" % (selector, prop, value)
            said += [what] * len(COLOUR.findall(value))
            if "radius" in prop and [part for part in TOKEN.sub("", value).split() if part != "0"]:
                said.append(what)
            if ("gradient(" in value or "blur(" in value or prop == "backdrop-filter" or "text-fill-color" in prop
                    or prop in ("box-shadow", "text-shadow") and value != "none" and not RING.match(value)
                    or prop == "transform" and ":active" in selector and PRESS.search(value)):
                said.append(what)
            if prop == "color" and value == "var(--accent)":
                said.append(what + "  (amber's fill as words: --accent-text)")
        fill = props.get("background", props.get("background-color"))
        if fill == "var(--accent)" and props.get("color", "var(--on-accent)") != "var(--on-accent)":
            said.append("%s { color: %s }  (words on amber: --on-accent)" % (selector, props["color"]))
    return said


class NoColourOrCornerOutsideTheTheme(unittest.TestCase):
    def test_what_each_file_spells_only_goes_down(self):
        changed = []
        for name in counted():
            said = spelled(name)
            if len(said) != LEFT.get(name, 0):
                changed.append('    "%s": %d,  (LEFT has %s)\n        %s' % (
                    name, len(said), LEFT.get(name, "no line"), "\n        ".join(said)))
        self.assertEqual([], changed, "a file spells a colour, a corner or an effect of its own: use the tokens of "
                                      "web/common/theme.css; a count that went down lowers its line in LEFT")

    def test_no_script_sets_a_colour_of_its_own(self):
        spelt = []
        for folder, _dirs, files in os.walk(WEB):
            for name in files:
                if name.endswith(".js"):
                    text = without_comments(read(folder, name))
                    where = os.path.relpath(os.path.join(folder, name), WEB).replace(os.sep, "/")
                    spelt += ["%s: %s" % (where, " ".join(m.group(0).split()))
                              for m in SCRIPT_STYLE.finditer(text)
                              if COLOUR.search(m.group(0)) or AMBER_WORDS.search(m.group(0))]
        self.assertEqual([], spelt, "a script spells a colour: use a token of web/common/theme.css (--ok, --warn, "
                                    "--danger; amber as words is --accent-text)")

    def test_every_stylesheet_a_page_loads_is_counted(self):
        files = set(counted())
        for folder, html, _desktop in PAGES:
            for sheet in stylesheets(folder, html):
                name = os.path.relpath(sheet, WEB).replace(os.sep, "/")
                if name != THEME:
                    self.assertIn(name, files, "%s/%s loads %s, which nothing counts" % (folder, html, name))

    def test_every_line_of_the_table_names_a_file_with_something_left(self):
        files = set(counted())
        for name, left in LEFT.items():
            self.assertIn(name, files, "LEFT names a file that is gone")
            self.assertNotEqual(0, left, "%s is at nought: delete its line" % name)

    def test_nothing_under_web_spells_a_name_theme_css_kept_only_as_an_alias(self):
        spelt = []
        for folder, _dirs, files in os.walk(WEB):
            for name in files:
                if name.endswith((".css", ".html", ".js")) and SPELLS_RETIRED.search(read(folder, name)):
                    spelt.append(os.path.relpath(os.path.join(folder, name), WEB).replace(os.sep, "/"))
        self.assertEqual([], sorted(spelt), "the alias names are gone: spell the token each became")


if __name__ == "__main__":
    unittest.main()
