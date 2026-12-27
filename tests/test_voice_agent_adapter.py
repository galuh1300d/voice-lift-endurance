import hashlib
import io
import json
import os
import tempfile
import threading
import time
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tools import deepgram_voice_agent_adapter as adapter_mod

FAKE_KEY = "unit-only-adapter-secret-value"


class _Enum:
    def __init__(self, value):
        self.value = value


def _message(kind, **fields):
    return SimpleNamespace(type=_Enum(kind), **fields)


class FakeConnection:
    """Deterministic stand-in for the Deepgram SDK Voice Agent socket."""

    def __init__(self, *, reply_text=None, reply_audio=b"", error=None, reply_on_input=True):
        self.handler = None
        self.settings = None
        self.frames = []
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._reply_text = reply_text
        self._reply_audio = reply_audio
        self._error = error
        self._reply_on_input = reply_on_input
        self._replied = False

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self._stop.set()
        return False

    def on(self, event_type, handler):
        self.handler = handler

    def start_listening(self):
        self._stop.wait(30)

    def send_settings(self, config):
        self.settings = config
        if self._error is not None:
            code, description = self._error
            threading.Thread(
                target=lambda: self.handler(_message(code, description=description)),
                daemon=True,
            ).start()
            return
        threading.Thread(target=lambda: self.handler(_message("SettingsApplied")), daemon=True).start()

    def send_media(self, data):
        payload = bytes(data)
        with self._lock:
            self.frames.append(payload)
            trigger = (
                self._reply_on_input
                and self._reply_text is not None
                and not self._replied
                and payload != bytes(4800)
            )
            if trigger:
                self._replied = True
        if trigger:
            threading.Thread(target=self._emit_reply, daemon=True).start()

    def _emit_reply(self):
        self.handler(_message("AgentStartedSpeaking"))
        self.handler(_message(
            "ConversationText", role="assistant", content=self._reply_text,
            conversational_behavior="default",
        ))
        audio = self._reply_audio
        for index in range(0, len(audio), 4096):
            self.handler(audio[index:index + 4096])
        self.handler(_message("AgentAudioDone"))


class _StdinQueue:
    def __init__(self):
        import queue
        self._queue = queue.Queue()

    def push(self, message):
        self._queue.put(json.dumps(message) + "\n")

    def close(self):
        self._queue.put(None)

    def __iter__(self):
        while True:
            item = self._queue.get(timeout=20)
            if item is None:
                return
            yield item


class _StdoutCollector:
    def __init__(self):
        self._lock = threading.Lock()
        self._parts = []

    def write(self, text):
        with self._lock:
            self._parts.append(text)
        return len(text)

    def flush(self):
        pass

    def text(self):
        with self._lock:
            return "".join(self._parts)

    def messages(self):
        return [json.loads(line) for line in self.text().splitlines() if line.strip()]

    def wait_for(self, predicate, timeout=10.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate(self.messages()):
                return True
            time.sleep(0.02)
        return False


class VoiceAgentAdapterTests(unittest.TestCase):
    def _start(self, tmp, connection, *, decode=b"\x01\x00" * 2400, start_sender=True):
        audio_dir = tmp / "audio-out"
        adapter = adapter_mod.VoiceAgentAdapter(
            key=FAKE_KEY,
            prompt="You are a patient mentor.",
            audio_dir=audio_dir,
            client_factory=lambda key: SimpleNamespace(
                agent=SimpleNamespace(
                    v1=SimpleNamespace(connect=lambda: connection)
                )
            ),
            settings_timeout=5.0,
            decode_fn=lambda path: decode,
            probe_fn=lambda path: {"codec": "pcm_s16le"},
            start_sender=start_sender,
            root=tmp,
        )
        stdin = _StdinQueue()
        stdout = _StdoutCollector()
        outcome = {}

        def target():
            outcome["code"] = adapter.run(stdin=stdin, stdout=stdout)

        thread = threading.Thread(target=target, daemon=True)
        thread.start()
        return adapter, stdin, stdout, thread, outcome, audio_dir

    def _initialize(self, stdin, run_id="run-1"):
        stdin.push({
            "type": "initialize", "run_id": run_id, "role": "mentor",
            "language": "en-US", "objectives": ["reading sales trends"],
        })

    def _turn(self, stdin, tmp, turn_id="t1", sha=None):
        clip = tmp / f"{turn_id}.mp3"
        if not clip.exists():
            clip.write_bytes(b"fake-mp3-bytes")
        digest = sha or hashlib.sha256(clip.read_bytes()).hexdigest()
        stdin.push({
            "type": "user_turn", "turn_id": turn_id, "text": None,
            "audio": {"path": str(clip), "sha256": digest}, "metadata": {},
        })

    def test_happy_turn_writes_pcm_evidence_and_never_prints_key(self):
        with tempfile.TemporaryDirectory() as folder:
            tmp = Path(folder)
            audio = b"\x02\x00" * 4800  # 0.2 s of 24 kHz mono 16-bit PCM
            connection = FakeConnection(reply_text="Start with weekly totals.", reply_audio=audio)
            adapter, stdin, stdout, thread, outcome, audio_dir = self._start(tmp, connection)
            try:
                self._initialize(stdin)
                self._turn(stdin, tmp)
                self.assertTrue(stdout.wait_for(
                    lambda ms: any(m["type"] == "assistant_final" for m in ms)
                ), stdout.text())
                stdin.push({"type": "close_session", "run_id": "run-1"})
            finally:
                stdin.close()
                thread.join(timeout=10)
            self.assertFalse(thread.is_alive())
            self.assertEqual(outcome.get("code"), 0)
            messages = stdout.messages()
            kinds = [m["type"] for m in messages]
            self.assertIn("assistant_delta", kinds)
            self.assertEqual(kinds.count("assistant_final"), 1)
            final = next(m for m in messages if m["type"] == "assistant_final")
            self.assertEqual(final["turn_id"], "t1")
            self.assertEqual(final["text"], "Start with weekly totals.")
            self.assertEqual(final["audio"]["duration_ms"], 200)
            wav = audio_dir / "turn-t1.wav"
            self.assertTrue(wav.is_file())
            with wave.open(str(wav), "rb") as handle:
                self.assertEqual(handle.getnchannels(), 1)
                self.assertEqual(handle.getsampwidth(), 2)
                self.assertEqual(handle.getframerate(), 24000)
                self.assertEqual(handle.readframes(handle.getnframes()), audio)
            self.assertNotIn(FAKE_KEY, stdout.text())
            notes = json.loads((audio_dir / "adapter_notes.json").read_text(encoding="utf-8"))
            self.assertEqual(notes["exit_reason"], "close")
            self.assertFalse(notes["credential_recorded"])
            self.assertEqual(notes["finals_emitted"], 1)
            self.assertNotIn(FAKE_KEY, json.dumps(notes))
            voice = [m for m in messages if m["type"] == "voice_activity"]
            activities = [m["timing"]["activity"] for m in voice]
            self.assertIn("input_stream_started", activities)
            self.assertIn("agent_started_speaking", activities)

    def test_provider_error_is_reported_and_exits_nonzero(self):
        with tempfile.TemporaryDirectory() as folder:
            tmp = Path(folder)
            connection = FakeConnection(error=("FAILED_TO_THINK", "upstream unavailable"))
            adapter, stdin, stdout, thread, outcome, audio_dir = self._start(tmp, connection)
            try:
                self._initialize(stdin)
                thread.join(timeout=10)
            finally:
                stdin.close()
            self.assertFalse(thread.is_alive())
            self.assertEqual(outcome.get("code"), 2)
            errors = [m for m in stdout.messages() if m["type"] == "adapter_error"]
            self.assertTrue(errors)
            self.assertEqual(errors[0]["code"], "FAILED_TO_THINK")
            self.assertNotIn(FAKE_KEY, stdout.text())
            self.assertFalse((audio_dir / "turn-t1.wav").exists())

    def test_missing_credential_is_an_error_without_provider_call(self):
        with tempfile.TemporaryDirectory() as folder:
            out = io.StringIO()
            with patch.object(adapter_mod, "configured_key", return_value=None):
                code = adapter_mod.main(
                    ["--audio-dir", str(Path(folder) / "out")],
                    stdin=io.StringIO(""), stdout=out,
                )
            self.assertEqual(code, 2)
            message = json.loads(out.getvalue().splitlines()[0])
            self.assertEqual(message["type"], "adapter_error")
            self.assertEqual(message["code"], "missing_credential")

    def test_sha256_mismatch_is_rejected_before_any_provider_stream(self):
        with tempfile.TemporaryDirectory() as folder:
            tmp = Path(folder)
            connection = FakeConnection()
            adapter, stdin, stdout, thread, outcome, audio_dir = self._start(tmp, connection)
            try:
                self._initialize(stdin)
                self._turn(stdin, tmp, sha="0" * 64)
                self.assertTrue(stdout.wait_for(
                    lambda ms: any(m.get("code") == "audio_sha256_mismatch" for m in ms)
                ), stdout.text())
                stdin.push({"type": "close_session", "run_id": "run-1"})
            finally:
                stdin.close()
                thread.join(timeout=10)
            errors = [m for m in stdout.messages() if m["type"] == "adapter_error"]
            self.assertEqual(errors[0]["code"], "audio_sha256_mismatch")
            self.assertFalse(any(m["type"] == "assistant_final" for m in stdout.messages()))

    def test_cancel_before_stream_marks_turn_and_never_emits_final(self):
        with tempfile.TemporaryDirectory() as folder:
            tmp = Path(folder)
            connection = FakeConnection()
            adapter, stdin, stdout, thread, outcome, audio_dir = self._start(
                tmp, connection, start_sender=False
            )
            try:
                self._initialize(stdin)
                self._turn(stdin, tmp, turn_id="t1")
                stdin.push({"type": "cancel", "turn_id": "t1"})
                stdin.push({"type": "interrupt", "turn_id": "t1"})
                stdin.push({"type": "close_session", "run_id": "run-1"})
                thread.join(timeout=10)
            finally:
                stdin.close()
            self.assertEqual(outcome.get("code"), 0)
            self.assertEqual(adapter._turns["t1"].input_stop_reason, "cancelled_before_stream")
            self.assertEqual(adapter._interrupt_requests, 1)
            kinds = [m["type"] for m in stdout.messages()]
            self.assertNotIn("user_interrupt", kinds)
            self.assertNotIn("assistant_final", kinds)

    def test_new_user_turn_flags_previous_unfinished_turn(self):
        with tempfile.TemporaryDirectory() as folder:
            tmp = Path(folder)
            connection = FakeConnection()
            adapter, stdin, stdout, thread, outcome, audio_dir = self._start(
                tmp, connection, start_sender=False
            )
            try:
                self._initialize(stdin)
                self._turn(stdin, tmp, turn_id="t1")
                self._turn(stdin, tmp, turn_id="t2")
                stdin.push({"type": "close_session", "run_id": "run-1"})
                thread.join(timeout=10)
            finally:
                stdin.close()
            errors = [m for m in stdout.messages() if m["type"] == "adapter_error"]
            self.assertEqual([(e["turn_id"], e["code"]) for e in errors],
                             [("t1", "previous_turn_unfinished")])

    def test_audio_duration_from_real_probe_is_validated_pcm(self):
        # The production probe reads a real WAV written by the adapter.
        from tools.deepgram_live_once import audio_probe

        with tempfile.TemporaryDirectory() as folder:
            tmp = Path(folder)
            audio = b"\x03\x00" * 2400
            connection = FakeConnection(reply_text="Hello Maya.", reply_audio=audio)
            adapter, stdin, stdout, thread, outcome, audio_dir = self._start(tmp, connection)
            adapter.probe_fn = audio_probe
            try:
                self._initialize(stdin)
                self._turn(stdin, tmp)
                self.assertTrue(stdout.wait_for(
                    lambda ms: any(m["type"] == "assistant_final" for m in ms)
                ), stdout.text())
                stdin.push({"type": "close_session", "run_id": "run-1"})
            finally:
                stdin.close()
                thread.join(timeout=10)
            final = next(m for m in stdout.messages() if m["type"] == "assistant_final")
            self.assertEqual(final["audio"]["duration_ms"], 100)
            wav = audio_dir / "turn-t1.wav"
            self.assertTrue(wav.is_file())

    def test_main_without_prompt_file_reports_error(self):
        with tempfile.TemporaryDirectory() as folder:
            out = io.StringIO()
            with patch.object(adapter_mod, "configured_key", return_value=FAKE_KEY):
                code = adapter_mod.main(
                    ["--audio-dir", str(Path(folder) / "out"),
                     "--prompt-file", str(Path(folder) / "missing.txt")],
                    stdin=io.StringIO(""), stdout=out,
                )
            self.assertEqual(code, 2)
            self.assertEqual(json.loads(out.getvalue().splitlines()[0])["code"],
                             "prompt_file_unreadable")


class DerivedAudioScenarioTests(unittest.TestCase):
    def test_audio_scenarios_cover_core_hour_and_marathon(self):
        root = Path(__file__).resolve().parent.parent
        for name, expected_turns, target in [
            ("mentor_core_audio.json", 13, 900),
            ("mentor_hour01_audio.json", 13, 3600),
            ("mentor_marathon_audio.json", 104, 28800),
        ]:
            data = json.loads((root / "scenarios" / name).read_text(encoding="utf-8"))
            self.assertEqual(data["target_duration_seconds"], target, name)
            self.assertEqual(len(data["turns"]), expected_turns, name)
            for turn in data["turns"]:
                self.assertIn("audio_path", turn, name)
                clip = (root / "scenarios" / turn["audio_path"]).resolve()
                self.assertTrue(clip.is_file(), f"{name}: {turn['audio_path']}")

    def test_audio_scenarios_load_through_recorder_contract(self):
        from voicelift.recorder import load_scenario

        root = Path(__file__).resolve().parent.parent
        scenario = load_scenario(root / "scenarios/mentor_core_audio.json")
        self.assertEqual(len(scenario["turns"]), 13)
        for turn in scenario["turns"]:
            self.assertTrue(turn["audio_path"])
            self.assertTrue(Path(turn["audio_path"]).is_absolute())


if __name__ == "__main__":
    unittest.main()
