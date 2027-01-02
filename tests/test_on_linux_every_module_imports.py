"""On a Linux server every module of the product imports (docs/plans/linux-install.md, L1; scenario F27).

A Windows-only import at a module's top (winreg, once in tagpup.files.recycle_bin, which tagpup.files.shares imports) stopped
every page, job and entry point before its first line ran: each Windows call is made behind the function that needs
it. This walks the whole package, as the server, the CLI and the jobs reach it, and names each module that does not
import with its error. Runs on GitHub's Linux job only; on Windows it skips.
"""
import importlib
import os
import pkgutil
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_home  # noqa: E402


def every_module():
    """The name of every module and package under tagpup but an entry point's __main__ (run, not imported), and the
    packages whose own import failed ({name: error})."""
    import tagpup

    failed = {}

    def refused(name):
        failed[name] = "%s: %s" % sys.exc_info()[:2]
    names = ["tagpup"] + [found.name for found in pkgutil.walk_packages(tagpup.__path__, "tagpup.", onerror=refused)
                          if found.name.rsplit(".", 1)[-1] != "__main__"]
    return names, failed


@unittest.skipUnless(sys.platform.startswith("linux"), "the Linux server's import graph")
class EveryModuleImportsOnLinux(unittest.TestCase):
    def setUp(self):
        own_home.for_test(self, prefix="imports_")

    def test_every_module_of_the_product_imports(self):
        names, failed = every_module()
        for name in names:
            try:
                importlib.import_module(name)
            except Exception as error:   # any of them: the one assertion below names each with its error
                failed[name] = "%s: %s" % (type(error).__name__, error)
        self.assertEqual({}, failed, "modules that do not import on Linux")
        # Not a walk of nothing: the modules a Windows import once stopped are among those imported.
        for name in ("tagpup.files.recycle_bin", "tagpup.files.shares", "tagpup.files.lock_owners",
                     "tagpup.files.field_values", "tagpup.services.picture_scrub", "tagpup.web.app"):
            self.assertIn(name, names)


if __name__ == "__main__":
    unittest.main()
