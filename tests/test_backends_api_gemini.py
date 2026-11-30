import unittest
from unittest.mock import patch, MagicMock

import system_logic.backends.api_gemini as target_module

class Test_backends_api_gemini(unittest.TestCase):
    def test_basic_import(self):
        self.assertIsNotNone(target_module)

    def test_generate_stream_requires_key_before_network(self):
        with patch.object(target_module, "gemini_key", return_value=("", "GEMINI_API_KEY")), \
             patch.object(target_module.urllib.request, "urlopen") as mock_open:
            with self.assertRaisesRegex(ValueError, "GEMINI_API_KEY"):
                list(target_module.generate_stream({}, [{"role": "user", "content": "ping"}], 5, 16))
            mock_open.assert_not_called()

    def test_generate_stream_uses_configured_key(self):
        response = MagicMock()
        response.readline.side_effect = [
            b'data: {"candidates":[{"content":{"parts":[{"text":"ok"}]}}]}\n',
            b"",
        ]
        response.__enter__.return_value = response
        with patch.object(target_module, "gemini_key", return_value=("test-key", "GEMINI_API_KEY")), \
             patch.object(target_module.urllib.request, "urlopen", return_value=response) as mock_open:
            self.assertEqual(list(target_module.generate_stream({}, [{"role": "user", "content": "ping"}], 5, 16)), ["ok"])
            request = mock_open.call_args.args[0]
            self.assertIn("key=test-key", request.full_url)

if __name__ == '__main__':
    unittest.main()
