import json
import os
import unittest
from unittest.mock import patch
from pathlib import Path
from deck_config import load_settings

class ConfigurationTests(unittest.TestCase):
    def test_environment_overrides_local_settings(self):
        with patch.object(Path, 'exists', return_value=True), patch.object(Path, 'read_text', return_value=json.dumps({'DECK_CITY': 'Hanoi', 'DECK_VORTEX_PATH': '%LOCALAPPDATA%/Vortex.exe'})), patch.dict(os.environ, {'DECK_CITY': 'Existing', 'LOCALAPPDATA': 'C:/Local'}, clear=True):
            load_settings('config.local.json')
            self.assertEqual(os.environ['DECK_CITY'], 'Existing')
            self.assertEqual(os.environ['DECK_VORTEX_PATH'], 'C:/Local/Vortex.exe')

    def test_unsupported_keys_and_non_string_values_rejected(self):
        for value in ({'PATH': 'bad'}, {'DECK_CITY': 123}, []):
            with patch.object(Path, 'exists', return_value=True), patch.object(Path, 'read_text', return_value=json.dumps(value)):
                with self.assertRaises(ValueError):
                    load_settings('config.local.json')

    def test_missing_file_keeps_defaults(self):
        with patch.object(Path, 'exists', return_value=False):
            load_settings('missing.json')
