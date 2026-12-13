import base64
import io
import json
import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from scripts import run_tts


def sample_wav():
    data = io.BytesIO()
    with wave.open(data, 'wb') as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(8000)
        wav.writeframes(b'\0\0' * 800)
    return data.getvalue()


class TTSTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.config = self.root / 'voiceover_config.json'
        self.output = self.root / 'output'
        self.data = {'schema_version': 1, 'model': 'gemini-3.8-flash-tts', 'voice': 'Koda',
                     'blocks': [{'style': 'Steady', 'text': 'Hello <short pause> world.'}]}
        self.config.write_text(json.dumps(self.data), encoding='utf-8')
        audio = base64.b64encode(sample_wav()).decode()
        self.create = Mock(return_value=SimpleNamespace(output_audio=SimpleNamespace(data=audio)))
        self.client = SimpleNamespace(interactions=SimpleNamespace(create=self.create))

    def test_generate_and_resume_without_key(self):
        run_tts.run(self.config, self.output, api_key='test', client=self.client)
        self.assertEqual(self.create.call_count, 1)
        self.assertEqual((self.output / 'clean_transcript.txt').read_text(), 'Hello world.\n')
        with wave.open(str(self.output / 'narration.wav')) as wav:
            self.assertEqual(wav.getnframes(), 800)
        result = run_tts.run(self.config, self.output, api_key='', client=self.client)
        self.assertEqual(result['cached_chunks'], 1)
        self.assertEqual(self.create.call_count, 1)

    def test_invalid_config_stops_before_request(self):
        self.data['blocks'][0]['text'] = '<pause>'
        self.config.write_text(json.dumps(self.data))
        with self.assertRaises(run_tts.ConfigError):
            run_tts.run(self.config, self.output, api_key='test', client=self.client)
        self.create.assert_not_called()

    def test_truncated_cache_is_rejected_before_request(self):
        run_tts.run(self.config, self.output, api_key='test', client=self.client)
        chunk = next((self.output / 'chunks').glob('*.wav'))
        chunk.write_bytes(chunk.read_bytes()[:-10])
        with self.assertRaises(ValueError):
            run_tts.run(self.config, self.output, api_key='test', client=self.client)
        self.assertEqual(self.create.call_count, 1)


if __name__ == '__main__':
    unittest.main()
