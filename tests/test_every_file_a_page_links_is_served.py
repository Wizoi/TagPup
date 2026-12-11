"""Every file a page links is served by its app (#3955): Today's stylesheet was linked by the desktop page but no route
served it, so the page ran with no style at all and no test asked.

Each page is asked for through its app, under a library's URL as the browser asks: its stylesheets and their imports,
its scripts and every module they import, its manifest and icon; each must answer 200. Pages: TagPup's desktop and
phone pages, the Tuner's, the Activity page.
"""
import os
import re
import sys
import unittest
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import web_client  # noqa: E402

#: (the app, the page's address under the library).
PAGES = (("tagpup", "/library/"), ("tagpup", "/library/mobile.html"), ("tagpup", "/library/activity/"),
         ("tuner", "/library/"))
LINK = re.compile(r'<link\b[^>]*\brel="(?:stylesheet|manifest|icon)"[^>]*\bhref="([^"#:]+)"')
SCRIPT = re.compile(r'<script\b[^>]*\bsrc="([^"#:]+)"')
IMPORT = re.compile(r'''^\s*(?:import|export)\b[^'"]*?\bfrom\s*['"](\.{1,2}/[^'"]+)['"]|^\s*import\s*['"](\.{1,2}/[^'"]+)['"]''',
                    re.M)
CSS_IMPORT = re.compile(r'@import\s+url\("([^"]+)"\)')


class EveryFileAPageLinksIsServed(unittest.TestCase):
    def test_each_page_answers_every_file_it_links_and_every_module_it_imports(self):
        for kind, page in PAGES:
            with self.subTest(page="%s %s" % (kind, page)):
                app, _home = web_client.app_for(self, kind)
                client = app.test_client()
                reply = client.get(page)
                self.assertEqual(200, reply.status_code, page)
                html = reply.get_data(as_text=True)
                asked = [urllib.parse.urljoin(page, href) for href in LINK.findall(html) + SCRIPT.findall(html)]
                self.assertTrue(asked, "the page links nothing: the pattern no longer reads it")
                seen, failed = set(), []
                while asked:
                    url = asked.pop()
                    if url in seen:
                        continue
                    seen.add(url)
                    answer = client.get(url)
                    if answer.status_code != 200:
                        failed.append("%s %d" % (url, answer.status_code))
                        continue
                    text = answer.get_data(as_text=True) if url.endswith((".js", ".css")) else ""
                    found = ([a or b for a, b in IMPORT.findall(text)] if url.endswith(".js")
                             else CSS_IMPORT.findall(text))
                    asked.extend(urllib.parse.urljoin(url, each) for each in found)
                self.assertEqual([], failed, "linked or imported by %s, not served" % page)
                self.assertGreater(len(seen), 5, "the modules the scripts import were followed")


if __name__ == "__main__":
    unittest.main()
