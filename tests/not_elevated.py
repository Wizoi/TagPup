"""The token a test installs a release as: an account of this machine, Administrators not enabled in it, as a desktop
sandbox installs (`FACTS`, an account.WindowsFacts, no domain controller's). GitHub's runner is
an elevated administrator, whom an install refuses before it opens anything (tagpup.deploy.install.refusal, I86), so a
test that stages or installs gives these facts: in its own process by `for_test`, and to a child it starts by
`copy_code`, the code the child runs being the test's own copy (production's code is a release's, verified)."""
import os
import shutil
from unittest import mock

from tagpup.deploy import account

#: An account of a machine (its SID), and its token's facts not elevated.
OWNER = "S-1-5-21-1111111111-2222222222-3333333333-1001"
FACTS = account.WindowsFacts(OWNER, False, (), (), False)


def for_test(test):
    """The token's facts FACTS for the rest of `test` (a TestCase), undone at its cleanup."""
    patched = mock.patch.object(account, "token_facts", return_value=FACTS)
    patched.start()
    test.addCleanup(patched.stop)


def copy_code(root, to):
    """A copy of the code at `root` (its tagpup and scripts) in `to`, whose account.token_facts answers FACTS: what a child
    process the test starts asks of its own token. `to`."""
    for name in ("tagpup", "scripts"):
        shutil.copytree(os.path.join(root, name), os.path.join(to, name), ignore=shutil.ignore_patterns("__pycache__"))
    with open(os.path.join(to, "tagpup", "deploy", "account.py"), "a", encoding="utf-8") as handle:
        handle.write("\n\ndef token_facts():   # the test's copy (tests/not_elevated.py)\n    return %r\n" % (FACTS,))
    return to
