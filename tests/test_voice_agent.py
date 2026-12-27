import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tools.deepgram_agent_once import Capture, settings


class VoiceAgentCaptureTests(unittest.TestCase):
    def test_ready_gate_is_not_satisfied_without_settings_applied(self):
        with tempfile.TemporaryDirectory() as folder:
            capture = Capture(Path(folder))
            capture.on_message(SimpleNamespace(type="UserStartedSpeaking"))
            self.assertFalse(capture.ready.is_set())
            capture.on_message(SimpleNamespace(type="SettingsApplied"))
            self.assertTrue(capture.ready.is_set())

    def test_turn_writes_real_pcm_and_only_allows_default_assistant_text(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder)
            capture = Capture(output)
            capture.on_message(SimpleNamespace(type="SettingsApplied"))
            capture.on_message(SimpleNamespace(type="UserStartedSpeaking"))
            capture.on_message(SimpleNamespace(
                type="ConversationText", role="assistant", content="A backchannel.",
                conversational_behavior="backchannel",
            ))
            self.assertFalse(capture.finished.is_set())
            capture.on_message(SimpleNamespace(
                type="ConversationText", role="user", content="Teach me sales trends.",
                conversational_behavior="default",
            ))
            self.assertFalse(capture.finished.is_set())
            capture.on_message(SimpleNamespace(
                type="ConversationText", role="assistant", content="Start with weekly totals.",
                conversational_behavior="default",
            ))
            capture.on_message(b"\x01\x00\x02\x00")
            capture.on_message(SimpleNamespace(type="AgentAudioDone"))
            audio = output / "agent-turn-01.wav"
            self.assertTrue(capture.finished.is_set())
            self.assertTrue(audio.is_file())
            self.assertEqual(capture.result["transcript"], "Start with weekly totals.")
            import wave
            with wave.open(str(audio), "rb") as handle:
                self.assertEqual(handle.getframerate(), 24000)
                self.assertEqual(handle.getnchannels(), 1)
                self.assertEqual(handle.readframes(handle.getnframes()), b"\x01\x00\x02\x00")
            self.assertEqual(capture.result["audio_format"]["sample_rate_hz"], 24000)
            self.assertGreaterEqual(capture.result["audio_format"]["duration_seconds"], 0)

    def test_assistant_without_user_audio_cannot_complete(self):
        with tempfile.TemporaryDirectory() as folder:
            capture = Capture(Path(folder))
            capture.on_message(SimpleNamespace(
                type="ConversationText", role="assistant", content="Greeting.", conversational_behavior="default"
            ))
            capture.on_message(b"\x01\x00")
            capture.on_message(SimpleNamespace(type="AgentAudioDone"))
            self.assertFalse(capture.finished.is_set())
            self.assertIsNone(capture.result)

    def test_provider_error_is_not_downgraded_to_success(self):
        with tempfile.TemporaryDirectory() as folder:
            capture = Capture(Path(folder))
            capture.on_message(SimpleNamespace(type="INVALID_SETTINGS", description="ignored"))
            self.assertTrue(capture.failed.is_set())
            self.assertFalse(capture.finished.is_set())
            self.assertIsNone(capture.result)

    def test_official_sdk_settings_use_declared_models_and_raw_pcm(self):
        config = settings()
        data = config.model_dump(by_alias=True, exclude_none=True)
        self.assertEqual(data["agent"]["listen"]["provider"]["model"], "nova-3")
        self.assertEqual(data["agent"]["think"]["provider"]["model"], "gpt-4o-mini")
        self.assertEqual(data["agent"]["speak"]["provider"]["model"], "aura-2-thalia-en")
        self.assertEqual(data["agent"]["think"]["provider"]["temperature"], 0.3)
        self.assertEqual(data["audio"]["input"]["encoding"], "linear16")
        self.assertEqual(data["audio"]["input"]["sample_rate"], 24000)
        self.assertEqual(data["audio"]["output"]["container"], "none")
        self.assertIn("patient", data["agent"]["think"]["prompt"])
    def test_sdk_error_code_and_description_survive_sanitization(self):
        from deepgram.agent.v1.types import AgentV1Error

        fake_secret = "unit-only-credential-value"
        with tempfile.TemporaryDirectory() as folder:
            capture = Capture(Path(folder), secrets=(fake_secret,))
            capture.on_message(AgentV1Error(
                type="Error", code="UPSTREAM_DENIED",
                description=f"Rejected credential {fake_secret}.",
            ))
            self.assertTrue(capture.failed.is_set())
            self.assertTrue(capture.settled.is_set())
            self.assertFalse(capture.finished.is_set())
            self.assertEqual(capture.failure, "UPSTREAM_DENIED")
            self.assertEqual(
                capture.events[-1]["description"], "Rejected credential [REDACTED]."
            )
            self.assertNotIn(fake_secret, json.dumps(capture.events))
            self.assertIsNone(capture.result)

    def test_connection_exception_produces_sanitized_report(self):
        import tools.deepgram_agent_once as agent

        fake_secret = "test-only-secret-not-a-real-key"
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "agent-attempt"
            argv = ["agent-test", "--live", "--timeout", "1", "--output", str(output)]
            with patch("deepgram.DeepgramClient") as sdk:
                sdk.return_value.agent.v1.connect.side_effect = RuntimeError(
                    f"connect rejected {fake_secret}"
                )
                with patch.object(agent, "configured_key", return_value=fake_secret):
                    with patch.object(sys, "argv", argv):
                        self.assertEqual(agent.main(), 2)
            report_text = (output / "report.json").read_text(encoding="utf-8")
            report = json.loads(report_text)
            self.assertEqual(report["status"], "failed")
            self.assertEqual(report["transport_error"]["type"], "RuntimeError")
            self.assertEqual(report["transport_error"]["stage"], "connection")
            self.assertEqual(
                report["transport_error"]["description"], "connect rejected [REDACTED]"
            )
            self.assertNotIn(fake_secret, report_text)
            self.assertFalse(report["credential_recorded"])

    def test_sdk_error_after_input_cannot_become_completed_audio(self):
        with tempfile.TemporaryDirectory() as folder:
            capture = Capture(Path(folder))
            capture.on_message(SimpleNamespace(type="INVALID_SETTINGS"))
            capture.on_message(SimpleNamespace(
                type="ConversationText", role="user", content="Hello.",
                conversational_behavior="default",
            ))
            capture.on_message(SimpleNamespace(
                type="ConversationText", role="assistant", content="Response.",
                conversational_behavior="default",
            ))
            capture.on_message(b"\x01\x00")
            capture.on_message(SimpleNamespace(type="AgentAudioDone"))
            self.assertIsNone(capture.result)
            self.assertFalse(capture.finished.is_set())
    def test_input_decode_failure_is_reported_before_provider_connection(self):
        import tools.deepgram_agent_once as agent

        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "decode-failure"
            argv = ["agent-test", "--live", "--timeout", "1", "--output", str(output)]
            with patch("deepgram.DeepgramClient") as sdk:
                with patch.object(agent, "configured_key", return_value="test-only-key"):
                    with patch.object(agent, "pcm_from_mp3", side_effect=OSError("local decoder failed")):
                        with patch.object(sys, "argv", argv):
                            self.assertEqual(agent.main(), 2)
            report = json.loads((output / "report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "failed")
            self.assertEqual(report["transport_error"]["type"], "OSError")
            self.assertEqual(report["transport_error"]["stage"], "input_decoding")
            self.assertEqual(report["events"][0]["stage"], "input_decoding")
            self.assertTrue((output / "events.jsonl").is_file())
            sdk.assert_not_called()

    def test_interrupt_persists_stage_and_is_not_a_success(self):
        import tools.deepgram_agent_once as agent

        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "interrupt"
            argv = ["agent-test", "--live", "--timeout", "1", "--output", str(output)]
            with patch("deepgram.DeepgramClient") as sdk:
                sdk.return_value.agent.v1.connect.side_effect = KeyboardInterrupt()
                with patch.object(agent, "configured_key", return_value="test-only-key"):
                    with patch.object(sys, "argv", argv):
                        self.assertEqual(agent.main(), 130)
            report = json.loads((output / "report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "interrupted")
            self.assertEqual(report["transport_error"]["type"], "KeyboardInterrupt")
            self.assertEqual(report["transport_error"]["stage"], "connection")
            self.assertEqual(report["output"], [])
            persisted = [
                json.loads(line)
                for line in (output / "events.jsonl").read_text(encoding="utf-8").splitlines()
            ]
            self.assertTrue(any(event["event"] == "input_decoded" for event in persisted))
            self.assertEqual(persisted[-1]["stage"], "connection")


class FakeAgentConnection:
    def __init__(self, reply_after_zero_chunks=None):
        self.handler = None
        self.sent = []
        self.zero_chunks = 0
        self.reply_after_zero_chunks = reply_after_zero_chunks

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def on(self, event_type, handler):
        self.handler = handler

    def start_listening(self):
        return None

    def send_settings(self, config):
        self.handler(SimpleNamespace(type="SettingsApplied"))

    def send_media(self, data):
        import tools.deepgram_agent_once as agent

        frame = bytes(data)
        self.sent.append(frame)
        if frame != bytes(agent.CHUNK_BYTES):
            return
        self.zero_chunks += 1
        if self.zero_chunks != self.reply_after_zero_chunks:
            return
        self.handler(SimpleNamespace(
            type="ConversationText", role="user", content="Teach me sales trends.",
            conversational_behavior="default",
        ))
        self.handler(SimpleNamespace(
            type="ConversationText", role="assistant", content="Start with weekly totals.",
            conversational_behavior="default",
        ))
        self.handler(b"\x01\x00\x02\x00")
        self.handler(SimpleNamespace(type="AgentAudioDone"))


class VoiceAgentContinuousAudioTests(unittest.TestCase):
    def test_paced_input_stream_sends_every_byte_in_order(self):
        import tools.deepgram_agent_once as agent

        sent = []
        class Connection:
            def send_media(self, data):
                sent.append(bytes(data))

        pcm = b"\x01\x02" * agent.CHUNK_BYTES + b"\x03\x04" * 123
        count, reason = agent.stream_pcm_paced(Connection(), pcm, threading.Event())
        self.assertEqual(reason, "input_complete")
        self.assertEqual(count, len(pcm))
        self.assertEqual(b"".join(sent), pcm)
        self.assertTrue(all(0 < len(frame) <= agent.CHUNK_BYTES for frame in sent))

    def test_silence_stream_continues_until_capture_settles(self):
        import tools.deepgram_agent_once as agent

        frames = []
        class Connection:
            def send_media(self, data):
                frames.append(bytes(data))

        already_set = threading.Event()
        already_set.set()
        self.assertEqual(
            agent.stream_silence_paced(Connection(), already_set, 1.0),
            (0, "capture_settled"),
        )

        stop = threading.Event()
        timer = threading.Timer(0.34, stop.set)
        timer.start()
        try:
            started = time.perf_counter()
            count, reason = agent.stream_silence_paced(Connection(), stop, 3.0)
            elapsed = time.perf_counter() - started
        finally:
            timer.cancel()
        self.assertEqual(reason, "capture_settled")
        self.assertGreaterEqual(len(frames), 3)
        self.assertEqual(count, len(frames) * agent.CHUNK_BYTES)
        self.assertTrue(all(frame == bytes(agent.CHUNK_BYTES) for frame in frames))
        self.assertGreaterEqual(elapsed, 0.3)
        self.assertLess(elapsed, 2.0)

    def test_silence_stream_stops_at_bounded_deadline(self):
        import tools.deepgram_agent_once as agent

        frames = []
        class Connection:
            def send_media(self, data):
                frames.append(bytes(data))

        started = time.perf_counter()
        count, reason = agent.stream_silence_paced(Connection(), threading.Event(), 0.24)
        elapsed = time.perf_counter() - started
        self.assertEqual(reason, "deadline")
        self.assertGreaterEqual(len(frames), 2)
        self.assertEqual(count, len(frames) * agent.CHUNK_BYTES)
        self.assertLess(elapsed, 1.0)

    def _run_main(self, output, connection, timeout):
        import tools.deepgram_agent_once as agent

        fake_client = SimpleNamespace(
            agent=SimpleNamespace(v1=SimpleNamespace(connect=lambda: connection))
        )
        argv = ["agent-test", "--live", "--timeout", str(timeout), "--output", str(output)]
        with patch("deepgram.DeepgramClient", return_value=fake_client), \
                patch.object(agent, "pcm_from_mp3", return_value=b"\x01\x00" * 2400), \
                patch.object(agent, "configured_key", return_value="test-only-key"), \
                patch.object(sys, "argv", argv), \
                patch("builtins.print"):
            return agent.main()

    def test_main_keeps_streaming_silence_until_agent_reply(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "continuous-success"
            connection = FakeAgentConnection(reply_after_zero_chunks=4)
            self.assertEqual(self._run_main(output, connection, 1.0), 0)
            report = json.loads((output / "report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "completed_real_voice_agent_turn")
            self.assertEqual(report["error"], None)
            self.assertEqual(connection.zero_chunks, 4)
            self.assertEqual(report["streaming"]["input_stop_reason"], "input_complete")
            self.assertEqual(report["streaming"]["silence_stop_reason"], "capture_settled")
            self.assertEqual(report["streaming"]["silence_ms"], 400)
            self.assertEqual(report["output"][0]["transcript"], "Start with weekly totals.")
            self.assertTrue((output / "agent-turn-01.wav").is_file())
            events = [event["event"] for event in report["events"]]
            self.assertIn("input_streamed", events)
            self.assertIn("silence_stream_stopped", events)

    def test_main_without_reply_ends_incomplete_at_deadline(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "continuous-timeout"
            connection = FakeAgentConnection()
            self.assertEqual(self._run_main(output, connection, 0.25), 2)
            report = json.loads((output / "report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "incomplete")
            self.assertEqual(report["error"], "incomplete_before_deadline")
            self.assertEqual(report["output"], [])
            self.assertEqual(report["streaming"]["input_stop_reason"], "input_complete")
            self.assertEqual(report["streaming"]["silence_stop_reason"], "deadline")
            self.assertGreaterEqual(connection.zero_chunks, 2)
            self.assertFalse((output / "agent-turn-01.wav").exists())


if __name__ == "__main__":
    unittest.main()
