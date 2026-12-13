"""Fail if a key-shaped value is in any file that could be shared."""

import re
import unittest

from arogya.config import ROOT

KEY = re.compile(rb"sk-(?:proj|svcacct|or|ant)-[A-Za-z0-9_-]{20,}|[ps]k-lf-[0-9a-f]{8}-[0-9a-f]{4}-")
SKIPPED = {".venv", ".tools", ".runtime", ".git", "__pycache__"}


class Secrets(unittest.TestCase):
    def test_no_keys_in_shareable_files(self):
        found = [
            str(path.relative_to(ROOT)) for path in ROOT.rglob("*")
            if path.is_file() and path.name != ".env" and not SKIPPED & set(path.relative_to(ROOT).parts)
            and KEY.search(path.read_bytes())
        ]
        # Show file names only, never the matching text.
        self.assertEqual(found, [])

    def test_env_file_is_ignored_by_git(self):
        self.assertIn(".env", (ROOT / ".gitignore").read_text().splitlines())


if __name__ == "__main__":
    unittest.main()
