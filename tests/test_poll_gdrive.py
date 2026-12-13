import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import poll_gdrive


class DriveInputTests(unittest.TestCase):
    def test_select_config_or_legacy_and_skip_existing(self):
        config = {'schema_version': 1, 'model': 'gemini-3.8-flash-tts', 'voice': 'Koda',
                  'blocks': [{'style': 'steady', 'text': 'Hello.'}]}
        entries = [{'id': 'cfg', 'name': 'episode.json'}, {'id': 'py', 'name': 'episode.py'}]
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            meta = root / 'meta.json'
            with patch.object(poll_gdrive, 'get_drive_files', return_value=entries), \
                 patch.object(poll_gdrive, 'branch_exists', return_value=False), \
                 patch.object(poll_gdrive, 'download_file', return_value=json.dumps(config).encode()), \
                 patch('pathlib.Path.write_text', autospec=True) as write:
                self.assertEqual(poll_gdrive.main(['--out-meta', str(meta)]), 0)
                values = [call.args[1] for call in write.call_args_list]
                self.assertTrue(any('"input_type": "config"' in value for value in values))
            with patch.object(poll_gdrive, 'get_drive_files', return_value=[entries[1]]), \
                 patch.object(poll_gdrive, 'branch_exists', return_value=False), \
                 patch.object(poll_gdrive, 'download_file', return_value=b'import os\n'):
                self.assertEqual(poll_gdrive.main(['--out-script', str(root/'script.py'), '--out-meta', str(meta)]), 0)
                self.assertEqual(json.loads(meta.read_text())['input_type'], 'legacy')
            with patch.object(poll_gdrive, 'get_drive_files', return_value=entries), \
                 patch.object(poll_gdrive, 'branch_exists', return_value=True), \
                 patch.object(poll_gdrive, 'download_file') as download:
                self.assertEqual(poll_gdrive.main(['--out-meta', str(meta)]), 0)
                download.assert_not_called()
                self.assertEqual(json.loads(meta.read_text()), {'found': False})


if __name__ == '__main__':
    unittest.main()
