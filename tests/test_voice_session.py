import json
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import tools.deepgram_agent_session as session_mod
from tools.deepgram_agent_once import CHUNK_BYTES, settings


def make_scenario(folder: Path, turn_count: int = 2, mutate_turns=None) -> tuple[Path, Path]:
    assets = folder / "assets/student"
    scenario_dir = folder / "scenarios"
    assets.mkdir(parents=True, exist_ok=True)
    scenario_dir.mkdir(parents=True, exist_ok=True)
    turns = []
    for index in range(1, turn_count + 1):
        name = f"clip{index}.mp3"
        (assets / name).write_bytes(f"fixture-{index}".encode("utf-8"))
        turns.append({
            "turn_id": f"turn{index}",
            "at_seconds": (index - 1) * 5,
            "probe_type": "context_anchor" if index == 1 else "repetition",
            "text": None,
            "audio_path": f"../assets/student/{name}",
            "metadata": {
                "fixture_text_for_offline_review": f"fixture text {index}",
                "asset_origin": "edge-tts",
                "audio_input": True,
            },
        })
    if mutate_turns is not None:
        mutate_turns(turns)
    scenario = {
        "scenario_version": "0.2",
        "scenario_id": "unit-session",
        "role": "mentor",
        "language": "en-US",
        "target_duration_seconds": 60,
        "objectives": ["unit test session"],
        "turns": turns,
    }
    path = scenario_dir / "scenario.json"
    path.write_text(json.dumps(scenario), encoding="utf-8")
    return path, assets


class FakeSessionConnection:
    """Fake SDK connection that replies after a configured number of silence frames."""

    def __init__(
        self, replies: int = 2, zero_chunks_per_turn: int = 2,
        include_user: bool = True, include_assistant: bool = True,
        include_audio: bool = True, audio_done: bool = True,
        backchannel: bool = False, error_on_clip=None,
    ):
        self.handler = None
        self.sent = []
        self.settings_config = None
        self.turn_index = 0
        self.in_clip = False
        self.zero_chunks_in_turn = 0
        self.replies = replies
        self.zero_chunks_per_turn = zero_chunks_per_turn
        self.include_user = include_user
        self.include_assistant = include_assistant
        self.include_audio = include_audio
        self.audio_done = audio_done
        self.backchannel = backchannel
        self.error_on_clip = error_on_clip
        self.replied = []
        self.connect_calls = 0

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def on(self, event_type, handler):
        self.handler = handler

    def start_listening(self):
        return None

    def send_settings(self, config):
        self.settings_config = config
        self.handler(SimpleNamespace(type="SettingsApplied"))

    def send_media(self, data):
        frame = bytes(data)
        self.sent.append(frame)
        silence = bytes(CHUNK_BYTES)
        if frame != silence:
            if not self.in_clip:
                self.in_clip = True
                self.turn_index += 1
                self.zero_chunks_in_turn = 0
            if self.error_on_clip is not None and self.turn_index == self.error_on_clip[0]:
                self.error_on_clip[1](self.handler)
            return
        self.in_clip = False
        self.zero_chunks_in_turn += 1
        if self.turn_index > self.replies or self.zero_chunks_per_turn is None:
            return
        if self.zero_chunks_in_turn != self.zero_chunks_per_turn:
            return
        number = self.turn_index
        self.replied.append(number)
        if self.include_user:
            self.handler(SimpleNamespace(
                type="ConversationText", role="user", content=f"user transcript {number}",
                conversational_behavior="default",
            ))
        if self.backchannel:
            self.handler(SimpleNamespace(
                type="ConversationText", role="assistant", content="mm-hmm",
                conversational_behavior="backchannel",
            ))
        if self.include_assistant:
            self.handler(SimpleNamespace(
                type="ConversationText", role="assistant", content=f"assistant reply {number}",
                conversational_behavior="default",
            ))
        if self.include_audio:
            self.handler(bytes([number, 0, number, 0]))
        if self.audio_done:
            self.handler(SimpleNamespace(type="AgentAudioDone"))


class SessionTestsBase(unittest.TestCase):
    def run_session(self, scenario_path, assets, output, connection, *,
                    max_session=5.0, per_turn_timeout=2.0, pcm_side_effect=None):
        def connect():
            connection.connect_calls += 1
            return connection

        fake_client = SimpleNamespace(
            agent=SimpleNamespace(v1=SimpleNamespace(connect=connect))
        )
        argv = [
            "session-test", "--live", "--scenario", str(scenario_path),
            "--output", str(output),
            "--max-session-seconds", str(max_session),
            "--per-turn-timeout", str(per_turn_timeout),
        ]

        def fake_pcm(path):
            return b"\x01\x00" * 2400

        with patch("deepgram.DeepgramClient", return_value=fake_client), \
                patch.object(session_mod, "pcm_from_mp3", side_effect=pcm_side_effect or fake_pcm), \
                patch.object(session_mod, "configured_key", return_value="unit-only-secret"), \
                patch.object(session_mod, "ASSET_ROOT", assets), \
                patch.object(sys, "argv", argv), \
                patch("builtins.print"):
            return session_mod.main()


class VoiceSessionTests(SessionTestsBase):
    def test_session_prompt_override_keeps_declared_models(self):
        config = settings(prompt=session_mod.SESSION_PROMPT)
        data = config.model_dump(by_alias=True, exclude_none=True)
        self.assertIn("Remember details", data["agent"]["think"]["prompt"])
        self.assertIn("corrects you or adjusts the scope", data["agent"]["think"]["prompt"])
        self.assertEqual(data["agent"]["listen"]["provider"]["model"], "nova-3")
        self.assertEqual(data["agent"]["think"]["provider"]["model"], "gpt-4o-mini")
        self.assertEqual(data["agent"]["speak"]["provider"]["model"], "aura-2-thalia-en")

    def test_scenario_rejects_text_only_turn_and_path_escape(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            scenario_path, assets = make_scenario(root, 1)
            raw = json.loads(scenario_path.read_text(encoding="utf-8"))
            raw["turns"][0]["text"] = "typed instead of audio"
            scenario_path.write_text(json.dumps(raw), encoding="utf-8")
            with self.assertRaises(ValueError):
                session_mod.load_scenario(scenario_path, assets)
            raw["turns"][0]["text"] = None
            raw["turns"][0]["audio_path"] = "../../outside.mp3"
            scenario_path.write_text(json.dumps(raw), encoding="utf-8")
            with self.assertRaises(ValueError):
                session_mod.load_scenario(scenario_path, assets)

    def test_two_turn_session_completes_with_separate_transcripts_and_audio(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            scenario_path, assets = make_scenario(root, 2)
            output = root / "run"
            connection = FakeSessionConnection(replies=2, zero_chunks_per_turn=2, backchannel=True)
            self.assertEqual(self.run_session(scenario_path, assets, output, connection), 0)
            report_text = (output / "report.json").read_text(encoding="utf-8")
            report = json.loads(report_text)
            self.assertNotIn("unit-only-secret", report_text)
            self.assertEqual(report["status"], "completed_real_voice_agent_session")
            self.assertEqual(report["planned_turns"], 2)
            self.assertEqual(report["completed_turns"], 2)
            self.assertIsNone(report["error"])
            self.assertIsNone(report["transport_error"])
            self.assertFalse(report["credential_recorded"])
            self.assertIn("Remember details", report["scenario"]["system_prompt"])
            settings_payload = connection.settings_config.model_dump(by_alias=True, exclude_none=True)
            self.assertEqual(settings_payload["agent"]["think"]["prompt"], session_mod.SESSION_PROMPT)
            self.assertEqual([turn["status"] for turn in report["turns"]], ["completed", "completed"])
            self.assertEqual(report["turns"][0]["user_transcript"], "user transcript 1")
            self.assertEqual(report["turns"][1]["user_transcript"], "user transcript 2")
            self.assertEqual(report["turns"][0]["assistant_transcript"], "assistant reply 1")
            self.assertEqual(report["turns"][1]["assistant_transcript"], "assistant reply 2")
            self.assertNotIn("mm-hmm", report["turns"][0]["assistant_transcript"])
            self.assertEqual(report["turns"][0]["timeline"]["silence_ms"], 200)
            self.assertEqual(report["turns"][1]["timeline"]["silence_ms"], 200)
            self.assertEqual(report["turns"][0]["timeline"]["input_stop_reason"], "input_complete")
            self.assertGreaterEqual(
                report["turns"][1]["timeline"]["turn_started_ms"],
                report["turns"][0]["timeline"]["assistant_final_ms"],
            )
            for number, expected_frames in ((1, b"\x01\x00\x01\x00"), (2, b"\x02\x00\x02\x00")):
                audio_file = output / f"agent-turn-{number:02d}.wav"
                self.assertTrue(audio_file.is_file())
                with wave.open(str(audio_file), "rb") as handle:
                    self.assertEqual(handle.getframerate(), 24000)
                    self.assertEqual(handle.getnchannels(), 1)
                    self.assertEqual(handle.readframes(handle.getnframes()), expected_frames)
                self.assertEqual(report["turns"][number - 1]["output"][0]["audio_file"], audio_file.name)
            events = report["events"]
            turn_starts = [index for index, event in enumerate(events) if event["event"] == "turn_started"]
            turn_completed = [index for index, event in enumerate(events) if event["event"] == "turn_completed"]
            self.assertEqual(len(turn_starts), 2)
            self.assertEqual(len(turn_completed), 2)
            # Event order proves sequencing; elapsed_ms granularity can tie at 1 ms.
            self.assertLess(turn_completed[0], turn_starts[1])

    def test_missing_reply_stops_bounded_session_without_retry(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            scenario_path, assets = make_scenario(root, 3)
            output = root / "run"
            connection = FakeSessionConnection(replies=1, zero_chunks_per_turn=2)
            self.assertEqual(
                self.run_session(scenario_path, assets, output, connection,
                                 max_session=3.0, per_turn_timeout=0.25),
                2,
            )
            report = json.loads((output / "report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "incomplete")
            self.assertEqual(report["completed_turns"], 1)
            self.assertEqual(
                [turn["status"] for turn in report["turns"]],
                ["completed", "incomplete", "not_run"],
            )
            self.assertIn(
                report["error"],
                ("turn_timeout_before_assistant_completion", "session_deadline_before_assistant_completion"),
            )
            self.assertEqual(report["turns"][1]["failure"], report["error"])
            self.assertEqual(connection.turn_index, 2)
            self.assertEqual(connection.replied, [1])
            self.assertTrue((output / "agent-turn-01.wav").is_file())
            self.assertFalse((output / "agent-turn-02.wav").exists())
            self.assertFalse((output / "agent-turn-03.wav").exists())
            self.assertNotIn(
                "turn3",
                [event.get("turn_id") for event in report["events"] if event["event"] == "turn_started"],
            )

    def test_missing_user_transcript_cannot_complete_turn(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            scenario_path, assets = make_scenario(root, 1)
            output = root / "run"
            connection = FakeSessionConnection(replies=1, zero_chunks_per_turn=2, include_user=False)
            self.assertEqual(
                self.run_session(scenario_path, assets, output, connection, per_turn_timeout=0.25),
                2,
            )
            report = json.loads((output / "report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "incomplete")
            self.assertEqual(report["completed_turns"], 0)
            self.assertEqual(report["turns"][0]["status"], "incomplete")
            self.assertIsNone(report["turns"][0]["assistant_transcript"])
            self.assertFalse((output / "agent-turn-01.wav").exists())

    def test_provider_error_redacts_secret_and_fails_session(self):
        from deepgram.agent.v1.types import AgentV1Error

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            scenario_path, assets = make_scenario(root, 1)
            output = root / "run"
            secret = "unit-only-secret"

            def emit_error(handler):
                handler(AgentV1Error(
                    type="Error", code="UPSTREAM_DENIED",
                    description=f"Rejected credential {secret}.",
                ))

            connection = FakeSessionConnection(replies=1, error_on_clip=(1, emit_error))
            self.assertEqual(self.run_session(scenario_path, assets, output, connection), 2)
            report_text = (output / "report.json").read_text(encoding="utf-8")
            report = json.loads(report_text)
            self.assertNotIn(secret, report_text)
            self.assertEqual(report["status"], "failed")
            self.assertEqual(report["error"], "UPSTREAM_DENIED")
            self.assertEqual(report["turns"][0]["status"], "incomplete")
            self.assertFalse((output / "agent-turn-01.wav").exists())
            error_events = [event for event in report["events"] if event["event"] == "provider_error"]
            self.assertEqual(error_events[-1]["description"], "Rejected credential [REDACTED].")

    def test_input_decode_failure_before_provider_connection(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            scenario_path, assets = make_scenario(root, 1)
            output = root / "run"
            connection = FakeSessionConnection(replies=1)
            self.assertEqual(
                self.run_session(scenario_path, assets, output, connection,
                                 pcm_side_effect=OSError("local decoder failed")),
                2,
            )
            report = json.loads((output / "report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "failed")
            self.assertEqual(report["transport_error"]["type"], "OSError")
            self.assertEqual(report["transport_error"]["stage"], "input_decoding")
            self.assertEqual(report["turns"][0]["status"], "not_run")
            self.assertIn("input_decoding", [event.get("stage") for event in report["events"]])
            self.assertEqual(connection.connect_calls, 0)
            self.assertEqual(connection.sent, [])

    def test_settings_rejection_fails_fast_and_redacts_secret(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            scenario_path, assets = make_scenario(root, 1)
            output = root / "run"
            secret = "unit-only-secret"

            class RejectingConnection(FakeSessionConnection):
                def send_settings(self, config):
                    self.handler(SimpleNamespace(
                        type="INVALID_SETTINGS", code="INVALID_SETTINGS",
                        description=f"bad settings for {secret}",
                    ))

            connection = RejectingConnection(replies=0)
            started = __import__("time").perf_counter()
            self.assertEqual(self.run_session(scenario_path, assets, output, connection,
                                              max_session=5.0, per_turn_timeout=2.0), 2)
            self.assertLess(__import__("time").perf_counter() - started, 2.0)
            report_text = (output / "report.json").read_text(encoding="utf-8")
            report = json.loads(report_text)
            self.assertNotIn(secret, report_text)
            self.assertEqual(report["status"], "failed")
            self.assertEqual(report["error"], "INVALID_SETTINGS")
            self.assertEqual(report["transport_error"]["stage"], "applying_settings")
            self.assertEqual([turn["status"] for turn in report["turns"]], ["not_run"])
            self.assertEqual(connection.replied, [])

    def test_session_deadline_bounds_wait_for_first_response(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            scenario_path, assets = make_scenario(root, 2)
            output = root / "run"
            connection = FakeSessionConnection(replies=0)
            self.assertEqual(
                self.run_session(scenario_path, assets, output, connection,
                                 max_session=0.3, per_turn_timeout=2.0),
                2,
            )
            report = json.loads((output / "report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "incomplete")
            self.assertEqual(report["completed_turns"], 0)
            self.assertEqual(report["error"], "session_deadline_before_assistant_completion")
            self.assertEqual([turn["status"] for turn in report["turns"]], ["incomplete", "not_run"])
            self.assertFalse((output / "agent-turn-01.wav").exists())


if __name__ == "__main__":
    unittest.main()
