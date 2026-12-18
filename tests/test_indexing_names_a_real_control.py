"""Adding a folder names the control that names faces from tags, and that control exists.

The messages told the owner to "run Recluster". No page has had a Recluster button since
The Faces page lost the route no page called (docs/findings.md, #8 and #22). Nor has any page had the
button "Name faces from tags" since the owner took it off (DECISIONS 2026-12-11): the messages name
`cluster-faces` in the CLI.

The Re-examine the sentence offers is the pages' action by the index's status field, not by these words
(test_new_faces_are_matched_after_an_index: the field is set exactly when the sentence says Re-examine).
"""
import os
import re
import sys
import unittest

WORKSPACE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WORKSPACE_DIR)

from tagpup.core.result import Result  # noqa: E402
from tagpup.services import indexing  # noqa: E402


class AddingAFolderNamesARealControl(unittest.TestCase):
    def messages(self):
        """What adding a folder says of the faces it made when their photos carry a person's keyword that no face has:
        it offers to name them from the photos' tags (indexing.new_faces_said; the whole run:
        test_new_faces_are_matched_after_an_index)."""
        return [indexing.new_faces_said(Result(attempted=3, details={"faces": decided, "keyword_photos": 2}))
                for decided in (0, 1)]

    def test_no_message_names_a_button_that_is_gone(self):
        for message in self.messages():
            self.assertNotIn("Recluster", message)
            self.assertNotIn("Name faces from tags", message)

    def test_each_names_a_command_the_cli_has(self):
        with open(os.path.join(WORKSPACE_DIR, "tagpup_cli.py"), encoding="utf-8") as f:
            commands = set(re.findall(r'@cli\.command\("([^"]+)"\)', f.read()))
        self.assertIn(indexing.CLUSTER_AGAIN.split()[0], commands)
        for message in self.messages():
            self.assertIn(indexing.CLUSTER_AGAIN, message)

if __name__ == "__main__":
    unittest.main()
