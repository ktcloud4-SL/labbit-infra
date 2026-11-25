"""Unlisted nested metadata must not bypass this bundle's exact inventory."""
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import verify


class NestedMetadataInventory(unittest.TestCase):
    def assert_unlisted_nested_file_rejected(self, name):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'bundle'
            shutil.copytree(verify.ROOT, root, ignore=shutil.ignore_patterns('__pycache__'))
            (root / 'sources' / name).write_text('{}\n', encoding='utf-8')
            with patch.object(verify, 'ROOT', root):
                with self.assertRaisesRegex(ValueError, 'manifest coverage'):
                    verify.verify()

    def test_unlisted_nested_validation_rejected(self):
        self.assert_unlisted_nested_file_rejected('validation.json')

    def test_unlisted_nested_manifest_rejected(self):
        self.assert_unlisted_nested_file_rejected('manifest.json')


if __name__ == '__main__':
    unittest.main()
