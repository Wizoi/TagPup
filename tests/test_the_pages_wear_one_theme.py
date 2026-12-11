"""Every page wears one theme, from one place (docs/plans/workbench-first-slice.md, S1; #782, #3890).

web/common/theme.css holds both colour sets, the dark one on :root and the light one under data-theme="light", each with
its `color-scheme`, which every select and its list inherit: the white strip under a dark page's list came back after a
fix in each page's own stylesheet (#782), so no other stylesheet sets a scheme or an option's colour, and
web/common/dark-select.css keeps an option the select's own colour. web/common/theme-early.js, the first script of every
desktop page's head, is the one place the theme cookie is spelled; the phone's page does not run it and wears
dark until it has a More screen (owner, 2026-12-07; #3896). A token a page uses with no fallback is defined by theme.css or
the stylesheet itself: `--bg-card` and `--text-color` were defined by nothing the desktop pages load, so a background went
transparent and a colour was inherited (#3890), and the Activity page used four tokens of a theme it did not import.
The desktop's type is IBM Plex from web/common/fonts/, served by the pages' own server, never a CDN: nothing a page loads
comes from another host.
"""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import web_client  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "web")
#: Each page: (its folder, its html, a desktop page). The phone's page beside TagPup's (docs/plans/phone-viewer.md).
PAGES = (("tagpup", "index.html", True), ("tuner", "index.html", True), ("activity", "index.html", True),
         ("workbench", "index.html", True),
         ("tagpup", "mobile.html", False))
THEME_SCRIPT = "common/theme-early.js"
COOKIE = "tagpup-theme"
FONTS = ("IBMPlexSans-Regular", "IBMPlexSans-SemiBold", "IBMPlexMono-Regular")
USE = re.compile(r"var\(\s*(--[\w-]+)\s*([,)])")
DEFINED = re.compile(r"(--[\w-]+)\s*:")


def read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as handle:
        return handle.read()


def without_comments(text):
    return re.sub(r"/\*.*?\*/", "", text, flags=re.S)


def head(folder, html):
    return read(WEB, folder, html).split("</head>")[0]


def stylesheets(folder, html):
    """The files of every stylesheet the page loads, its links and what they import, in order."""
    found = []

    def take(href):
        path = os.path.normpath(os.path.join(WEB, folder, href) if not href.startswith("common/")
                                else os.path.join(WEB, href))
        if path in found:
            return
        found.append(path)
        for imported in re.findall(r'@import\s+url\("([^"]+)"\)', read(path)):
            take(imported)

    for href in re.findall(r'<link[^>]*rel="stylesheet"[^>]*href="([^"]+)"', head(folder, html)):
        take(href)
    return found


def modules(folder, html):
    """The page's own modules and the shared ones: the phone's are mobile*.js, the desktop page's the rest."""
    own = [os.path.join(WEB, folder, name) for name in sorted(os.listdir(os.path.join(WEB, folder)))
           if name.endswith(".js") and name.startswith("mobile") == (html == "mobile.html")]
    return own + [os.path.join(WEB, "common", name) for name in sorted(os.listdir(os.path.join(WEB, "common")))
                  if name.endswith(".js")]


class TheTokens(unittest.TestCase):
    def test_every_token_a_page_uses_is_defined_by_what_it_loads(self):
        for folder, html, _desktop in PAGES:
            sheets = stylesheets(folder, html)
            defined = set()
            for sheet in sheets:
                defined |= set(DEFINED.findall(without_comments(read(sheet))))
            markup = read(WEB, folder, html)
            defined |= set(DEFINED.findall(markup))
            undefined = []
            for source in sheets + [os.path.join(WEB, folder, html)] + modules(folder, html):
                text = read(source)
                if source.endswith(".css"):
                    text = without_comments(text)
                for name, after in USE.findall(text):
                    if after == ")" and name not in defined:
                        undefined.append("%s %s" % (os.path.relpath(source, WEB), name))
            self.assertEqual([], sorted(set(undefined)), "%s/%s uses tokens nothing it loads defines" % (folder, html))

    def test_theme_css_is_imported_by_every_pages_own_stylesheet(self):
        for folder, html, _desktop in PAGES:
            sheets = [os.path.relpath(s, WEB).replace(os.sep, "/") for s in stylesheets(folder, html)]
            self.assertIn("common/theme.css", sheets, "%s/%s" % (folder, html))

    def test_no_page_holds_a_colour_set_of_its_own(self):
        # A page's stylesheet defines no token the theme defines: Activity's own palette was a second set (S1).
        theme = set(DEFINED.findall(without_comments(read(WEB, "common", "theme.css"))))
        for folder, html, _desktop in PAGES:
            for sheet in stylesheets(folder, html):
                if sheet.endswith("theme.css"):
                    continue
                ours = set(DEFINED.findall(without_comments(read(sheet)))) & theme
                self.assertEqual(set(), ours, os.path.relpath(sheet, WEB))

    def test_the_light_set_overrides_only_what_the_dark_set_defines(self):
        css = without_comments(read(WEB, "common", "theme.css"))
        dark = re.search(r"(?m)^:root\s*\{([^}]*)\}", css).group(1)
        light = re.search(r':root\[data-theme="light"\]\s*\{([^}]*)\}', css).group(1)
        self.assertLessEqual(set(DEFINED.findall(light)), set(DEFINED.findall(dark)))
        self.assertRegex(dark, r"color-scheme:\s*dark;")
        self.assertRegex(light, r"color-scheme:\s*light;")

    def test_words_read_on_every_ground_of_both_sets(self):
        # 4.5:1 for words (phone-redesign.md), on each of the four grounds: light amber as words was 3.6 on the page's
        # ground (#3895); light --ok was 4.1 on it (#3931). --text-muted is a hint, never the only words.
        css = without_comments(read(WEB, "common", "theme.css"))
        dark = dict(re.findall(r"(--[\w-]+):\s*(#[0-9A-Fa-f]{6});", re.search(r"(?m)^:root\s*\{([^}]*)\}", css).group(1)))
        light = dict(dark, **dict(re.findall(r"(--[\w-]+):\s*(#[0-9A-Fa-f]{6});", re.search(
            r':root\[data-theme="light"\]\s*\{([^}]*)\}', css).group(1))))

        def luminance(colour):
            channels = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            r, g, b = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
            return 0.2126 * r + 0.7152 * g + 0.0722 * b

        low = []
        for name, tokens in (("dark", dark), ("light", light)):
            for words in ("--text-primary", "--text-secondary", "--accent-text", "--warn", "--ok", "--danger"):
                for ground in ("--bg-primary", "--bg-secondary", "--bg-tertiary", "--surface-3"):
                    a, b = sorted((luminance(tokens[words]), luminance(tokens[ground])))
                    if (b + 0.05) / (a + 0.05) < 4.5:
                        low.append("%s %s on %s %.1f" % (name, words, ground, (b + 0.05) / (a + 0.05)))
        self.assertEqual([], low)


class TheScheme(unittest.TestCase):
    def test_the_scheme_is_the_themes_and_nothing_else_chooses_one(self):
        # A second place that styles the list is the second fix for one symptom (#782).
        for folder in ("tagpup", "tuner", "activity", "common"):
            for name in sorted(os.listdir(os.path.join(WEB, folder))):
                if not name.endswith((".css", ".html")):
                    continue
                text = without_comments(read(WEB, folder, name))
                self.assertNotIn("prefers-color-scheme", text, "%s/%s follows the system" % (folder, name))
                if name == "theme.css":
                    continue
                self.assertNotIn("color-scheme", text, "%s/%s sets a color-scheme" % (folder, name))
                if name.endswith(".css") and name != "dark-select.css":
                    self.assertIsNone(re.search(r"(?<![\w-])option(?![\w-])[^{}]*\{", text),
                                      "%s/%s styles an option" % (folder, name))

    def test_an_option_is_its_selects_colour(self):
        options = re.search(r"select option,\s*select optgroup\s*\{([^}]*)\}", read(WEB, "common", "dark-select.css"))
        self.assertIsNotNone(options)
        self.assertIn("background-color: inherit", options.group(1))
        self.assertIn("color: inherit", options.group(1))

    def test_every_page_links_the_select_rule_and_no_select_opts_out(self):
        for folder, html, _desktop in PAGES:
            links = re.findall(r'<link[^>]*rel="stylesheet"[^>]*href="([^"]+)"', read(WEB, folder, html))
            self.assertIn("common/dark-select.css", links, "%s/%s" % (folder, html))
            for tag in re.findall(r"<select\b[^>]*>", read(WEB, folder, html)):
                style = re.search(r'style="([^"]*)"', tag)
                self.assertNotRegex(style.group(1) if style else "", r"color-scheme|appearance", "%s/%s: %s" % (folder, html, tag))


class TheChoice(unittest.TestCase):
    def test_the_theme_script_is_the_first_thing_each_desktop_page_runs(self):
        for folder, html, desktop in PAGES:
            top = head(folder, html)
            if not desktop:
                # The phone wears dark whatever this host chose: its theme colour and manifest are the dark set's (#3896).
                self.assertNotIn(THEME_SCRIPT, read(WEB, folder, html), "%s/%s" % (folder, html))
                continue
            script = top.find('<script src="%s"></script>' % THEME_SCRIPT)
            self.assertGreater(script, 0, "%s/%s has no theme script in its head" % (folder, html))
            self.assertEqual(-1, top.find("<link", 0, script), "%s/%s: a stylesheet before the theme" % (folder, html))
            self.assertEqual(script, top.find("<script"), "%s/%s: a script before the theme" % (folder, html))

    def test_only_the_theme_script_spells_the_cookie_and_none_asks_the_system(self):
        spelled = []
        for top in ("web", "tagpup"):
            for folder, _dirs, files in os.walk(os.path.join(ROOT, top)):
                for name in files:
                    if name.endswith((".js", ".css", ".html", ".py")) and COOKIE in read(folder, name):
                        spelled.append(os.path.relpath(os.path.join(folder, name), ROOT).replace(os.sep, "/"))
        self.assertEqual(["web/common/theme-early.js"], spelled)
        self.assertNotIn("matchMedia", read(WEB, "common", "theme-early.js"))


class TheFonts(unittest.TestCase):
    def test_nothing_a_page_loads_comes_from_another_host(self):
        for folder, html, _desktop in PAGES:
            top = head(folder, html)
            self.assertEqual([], re.findall(r'(?:href|src)="(?:https?:)?//[^"]*"', top), "%s/%s" % (folder, html))
            for sheet in stylesheets(folder, html):
                self.assertEqual([], re.findall(r"url\(\s*[\"']?(?:https?:)?//", read(sheet)), sheet)

    def test_the_desktop_pages_link_the_fonts_and_the_phone_does_not(self):
        for folder, html, desktop in PAGES:
            links = re.findall(r'<link[^>]*rel="stylesheet"[^>]*href="([^"]+)"', read(WEB, folder, html))
            self.assertEqual(desktop, "common/fonts.css" in links, "%s/%s" % (folder, html))

    def test_each_font_is_there_with_its_licence(self):
        named = re.findall(r'url\("fonts/([\w-]+)\.woff2"\)', read(WEB, "common", "fonts.css"))
        self.assertEqual(sorted(FONTS), sorted(named))
        for name in FONTS:
            with open(os.path.join(WEB, "common", "fonts", name + ".woff2"), "rb") as handle:
                self.assertEqual(b"wOF2", handle.read(4), name)
        licence = read(WEB, "common", "fonts", "OFL.txt")
        self.assertIn('IBM Corp. with Reserved Font Name "Plex"', licence)
        self.assertIn("SIL OPEN FONT LICENSE Version 1.1", licence)

    def test_the_theme_and_the_fonts_are_served_to_each_page_never_cached(self):
        for kind, prefix in (("tagpup", "/library/common/"), ("tuner", "/library/common/"), ("tagpup", "/activity/common/")):
            client = web_client.app_for(self, kind)[0].test_client()
            for name, kind_of in (("theme-early.js", "application/javascript"), ("theme.css", "text/css"),
                                  ("fonts.css", "text/css"), ("dark-select.css", "text/css")):
                reply = client.get(prefix + name)
                self.assertEqual((200, kind_of), (reply.status_code, reply.mimetype), prefix + name)
            for name in FONTS:
                reply = client.get(prefix + "fonts/%s.woff2" % name)
                self.assertEqual((200, "font/woff2"), (reply.status_code, reply.mimetype), prefix + name)
                self.assertIn("no-store", reply.headers["Cache-Control"])
                with open(os.path.join(WEB, "common", "fonts", name + ".woff2"), "rb") as handle:
                    self.assertEqual(handle.read(), reply.data, name)
            for bad in ("fonts/OFL.woff2", "fonts/..%2Ftheme.woff2", "fonts/IBMPlexSans-Regular.ttf", "fonts/a.b.woff2"):
                self.assertEqual(404, client.get(prefix + bad).status_code, prefix + bad)


if __name__ == "__main__":
    unittest.main()
