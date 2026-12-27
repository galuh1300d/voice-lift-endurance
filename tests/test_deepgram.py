import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from voicelift.deepgram_rest import ProviderError, synthesize, transcribe, word_error_rate

FAKE_KEY = "local-test-not-a-real-credential"


class FakeResponse:
    def __init__(self, content: bytes, content_type: str):
        self.content = content
        self.headers = {"content-type": content_type, "dg-request-id": "fixture-request-id"}
    def read(self, _limit: int):
        return self.content
    def __enter__(self):
        return self
    def __exit__(self, *_):
        return False


class DeepgramRestTests(unittest.TestCase):
    def test_transcribe_sends_audio_not_script_and_preserves_provenance(self):
        payload = json.dumps({
            "metadata": {"model_info": {"name": "nova-3", "version": "test-only"}},
            "results": {"channels": [{"alternatives": [{"transcript": "The cat.", "confidence": 0.9}]}]},
        }).encode()
        seen = {}
        def fake_urlopen(request, timeout):
            seen["url"] = request.full_url
            seen["headers"] = dict(request.header_items())
            seen["body"] = request.data
            seen["timeout"] = timeout
            return FakeResponse(payload, "application/json")
        with tempfile.TemporaryDirectory() as folder, patch("voicelift.deepgram_rest.urlopen", fake_urlopen):
            audio = Path(folder) / "voice.mp3"
            audio.write_bytes(b"ID3" + b"audio-fixture")
            result = transcribe(audio, FAKE_KEY)
        self.assertEqual(result["transcript"], "The cat.")
        self.assertEqual(seen["body"], b"ID3" + b"audio-fixture")
        self.assertIn("model=nova-3", seen["url"])
        self.assertEqual(seen["timeout"], 45)

    def test_stt_headers_and_url(self):
        response = FakeResponse(json.dumps({"results": {"channels": [{"alternatives": [{"transcript": "hello"}]}]}}).encode(), "application/json")
        with tempfile.TemporaryDirectory() as folder, patch("voicelift.deepgram_rest.urlopen", return_value=response) as called:
            audio = Path(folder) / "voice.mp3"
            audio.write_bytes(b"ID3fixture")
            result = transcribe(audio, FAKE_KEY)
        headers = dict(called.call_args.args[0].header_items())
        self.assertEqual(headers["Authorization"], "Token " + FAKE_KEY)
        self.assertIn("model=nova-3", called.call_args.args[0].full_url)
        self.assertEqual(headers["Accept"], "application/json")
        self.assertEqual(result["provenance"]["request_id"], "fixture-request-id")

    def test_tts_accepts_audio_and_does_not_accept_error_json(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch("voicelift.deepgram_rest.urlopen", return_value=FakeResponse(b"ID3fixture" * 30, "audio/mpeg")):
                target = Path(folder) / "demo.mp3"
                result = synthesize("hello", target, FAKE_KEY)
                self.assertTrue(target.is_file())
                self.assertEqual(result["requested_tts_model"], "aura-2-thalia-en")
            with patch("voicelift.deepgram_rest.urlopen", return_value=FakeResponse(b'{"error":1000}', "application/json")):
                with self.assertRaises(ProviderError):
                    synthesize("again", Path(folder) / "bad.mp3", FAKE_KEY)

    def test_provider_body_and_credentials_do_not_leak(self):
        secret = "token-that-would-never-be-printed"
        error = HTTPError("https://example.test", 401, "Unauthorized", {"dg-request-id": "error-id"}, io.BytesIO(json.dumps({"api_key": secret}).encode()))
        with tempfile.TemporaryDirectory() as folder, patch("voicelift.deepgram_rest.urlopen", side_effect=error):
            audio = Path(folder) / "voice.mp3"
            audio.write_bytes(b"ID3")
            with self.assertRaises(ProviderError) as raised:
                transcribe(audio, FAKE_KEY)
            self.assertNotIn(secret, str(raised.exception))
            self.assertEqual(raised.exception.provider_request_id, "error-id")

    def test_wer_and_empty_reference(self):
        self.assertAlmostEqual(word_error_rate("the cat sat", "a cat")["word_error_rate"], 2 / 3)
        self.assertEqual(word_error_rate("The same sentence", "the same sentence")["word_error_rate"], 0)
        self.assertIsNone(word_error_rate("", "anything")["word_error_rate"])


if __name__ == "__main__":
    unittest.main()
