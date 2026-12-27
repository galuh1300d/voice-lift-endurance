# Deepgram integration — observed evidence and limits

This is an optional integration with VOICE-LIFT, not proof that AI is already a good teacher.

## Completed real-provider smoke

Artifact: `runs/deepgram-live-20261220T044457/report.json` (project-relative path).

- Aura-2, `aura-2-thalia-en`, returned a real English MP3: mono, 24 kHz, 7.848 seconds.
- Nova-3, `general-nova-3`, returned the exact normalized reference text for this clear synthetic sample.
- Its measured orthographic word-level comparison was 0 edits / WER 0. This is not a general accuracy guarantee.
- The audio bytes sent to STT have the same SHA-256 as the generated TTS audio.
- Recorded request durations were 4.142900 s for TTS and 1.070856 s for STT on this run, not service-level guarantees.
- Provider request IDs and model metadata are preserved; credentials are not.

These two REST tests verify the workflow and audio delivery, not pedagogical quality, prolonged conversation, human engagement, or learning.

## Recorded live Voice Agent attempts (2026-12-22)

### First live attempt (2026-12-20)

Artifact: `runs/agent-20261220T070553-76b5c7ce/report.json`.

- The real SDK connection received `Welcome` and `SettingsApplied` at capture-relative 5.429 s.
- Nova-3 produced three actual user-transcript events from the prerecorded audio, including the name, the goal of learning sales trends, and a request for mentorship.
- The initial harness then recorded provider `Error` at capture-relative 24.505 s.
- **The run remains `incomplete`.** It did not produce a completed tutor turn or a response WAV. The first report preserves no completed assistant transcript. This is not a pedagogy or patience score.
- The initial collector retained the event type but discarded the SDK's error code and description. Those were subsequently added, with credential redaction and early fatal-error settlement. Connection/construction exceptions also produce a structured, sanitized report.

Do not infer which provider component failed from this stored generic error alone, and do not mutate the model configuration by guesswork.

### Later diagnostic retry without a final report

`runs/agent-20261220T141224-4ac8dd46/` was created by the approved retry, but did not contain a final report or output audio. The identical audio fixture was independently decoded locally into 316,800 valid PCM bytes, so that alone does not diagnose this attempt. Do not infer a provider cause without evidence.

The capture now records lifecycle stages incrementally to `events.jsonl`, keeps decode failures inside the error-handling/reporting path, and records `KeyboardInterrupt` separately from provider or transport failures. Writes from the SDK callback thread and the main recorder are serialized. Those audit improvements do not invent a provider completion or promise a successful next turn.

### One short paid turn with exact diagnostics (2026-12-22)

Artifact: `runs/agent-20261222T132651-8c69ecd0/report.json`.

- The assistant created one temporary API key in the already-authenticated Deepgram Console, with the default voice-only role and a one-hour expiry. The secret was held only in process memory, supplied to the SDK through the child-process environment, and not recorded in the repository or report. Its protected local credential blob was deleted after the run, and the temporary key was then deleted through the Console confirmation dialog; a reload showed its row absent while the owner's existing key remained. No key value or account identifier was printed or copied into this repository.
- `SettingsApplied` arrived at capture-relative 7.152 s. Nova-3 returned three real user transcripts from the prerecorded clip, including the learner's name, sales-trends goal and request for mentorship.
- There was no assistant `ConversationText`, no assistant PCM, no `AgentAudioDone` and no response WAV; the run stayed `incomplete`.
- At capture-relative 26.168 s the provider sent `Error` with code `CLIENT_MESSAGE_TIMEOUT` and description: "We did not receive audio within our timeout. Please make sure you are sending binary messages containing user speech."
- The timeout arrived after the harness had stopped sending audio following a nominal "0.5 s" tail that actually encoded only 0.25 s of silence. This is consistent with input starvation while the server still needed audio for endpointing, not evidence by itself of invalid credentials, unavailable models or depleted balance.
- Offline fix: after the prerecorded clip, the run now streams real-time 100 ms zero-amplitude PCM frames until completion, failure or the configured deadline. The report records bytes and the stop reason. Tests cover a tutor reply arriving after 400 ms of synthetic silence and a bounded no-reply deadline. That offline fix was subsequently validated by the new live paid turn recorded below.

### One short paid turn with continuous silence — first completed tutor turn (2026-12-22)

Artifact: `runs/agent-20261222T134026-02e8fd1d/report.json`, with `agent-turn-01.wav` and `events.jsonl` beside it.

- With fresh user permission, the assistant created a second temporary API key in the existing authenticated Console with the Default voice-only role and a one-hour expiry. The secret was passed only through the child environment after local DPAPI unprotect, never printed or saved in the repository or report. The protected blob was deleted, and the temporary key was deleted through the Console confirmation dialog; a reload showed its row absent while the owner's Benchmark key remained.
- The harness received `SettingsApplied` at capture-relative 3.354 s and streamed 316,800 PCM bytes (6.600 s) of the prerecorded English clip. Three real Nova-3 user transcript events arrived: "Hello. I'm Maya." (5.085 s), "My goal is to learn about reading sales trends." (8.086 s), and "Please guide me as a mentor." (9.990 s).
- After the clip, the repaired harness streamed real-time zero-amplitude PCM: 1,593,600 bytes (33.200 s), stopping with `capture_settled` only once the turn finished. This live run validates the continuous-silence repair. The silence is synthetic open-input audio, not learner speech or teaching duration.
- The configured path Nova-3 → managed `gpt-4o-mini` → Aura-2 returned 544 characters of assistant transcript across seven `ConversationText` events. The first assistant text arrived at 13.003 s, about 3.044 s after the clip finished at 9.959 s. The full transcript is in the report; the reply explains sales trends and ends by asking, "What specific aspect of sales trends are you most interested in learning about first?"
- `AgentAudioDone` arrived at 42.915 s; capture completion was at 43.119 s (33.163 s after input ended). The saved `agent-turn-01.wav` is PCM s16le, mono, 24 kHz, **31.840 s** long, SHA-256 `e32a64619daae71c9caca13a02d28b09812248ef185e8971833905e74e2da588`, with non-zero signal (peak sample 21,555; RMS 2,084.38 in 16-bit sample units). Independent wave and ffprobe checks matched codec, rate, channels, duration and hash; `events.jsonl` contains 45 events matching the report.
- This demonstrates that the capture path completed one short, scripted synthetic-learner smoke turn with real provider audio out. It does not establish open-ended two-way turn-taking, interruption handling, repetition/correction patience, recall across turns, pedagogy, human learning, eight-hour endurance, or model superiority. No key or account identifier is recorded.

### One short paid multi-turn session — repetition, correction, recall (2026-12-22)

Artifact: `runs/session-20261222T135923-0754c23d/report.json`, with `events.jsonl` and `agent-turn-01.wav` through `agent-turn-04.wav` beside it.

- With explicit permission for one short paid session, the assistant created a temporary API key in the existing authenticated Console with the Default voice-only role and a one-hour expiry. The secret was written only to a private DPAPI-protected blob, unprotected only into the child process environment, and never printed or stored in the repository or report. The blob was deleted after the run, and the temporary key was deleted through the Console confirmation dialog; a reload showed its row absent while the owner's Benchmark key remained. No automatic retry was made.
- One Voice Agent connection received `SettingsApplied` at capture-relative 5.062 s. The runner streamed four prerecorded synthetic `edge-tts` learner clips sequentially; each new clip began only after the prior turn's `AgentAudioDone` and final transcript. Between and after clips, real-time zero-amplitude PCM kept input open: 10.000 s, 8.500 s, 12.900 s and 10.500 s across the four turns (41.900 s total). Total captured elapsed was **78.204 s** within the 180 s session limit, and every turn completed inside its 45 s per-turn timeout.
- Turn 1 (`anchor`, input 6.600 s): real Nova-3 transcript "Hello. I'm Maya. My goal is to learn about reading sales trends. Please guide me as a mentor." The assistant returned 211 characters; first assistant text arrived 3.119 s after input ended and final transcript settled 9.962 s after input ended. Saved WAV: **14.160 s**.
- Turn 2 (`repeat`, input 4.848 s): real Nova-3 transcript "I still don't get it. Please try again, but don't make me feel slow." The assistant returned 239 characters; first assistant text arrived 0.638 s after input ended and final transcript settled 8.505 s after input ended. Its opening was "Of course, Maya! No worries at all." and it then gave a shorter explanation. Saved WAV: **12.640 s**.
- Turn 3 (`correct`, input 9.528 s): real Nova-3 transcript "Actually, let me correct the scope. I don't need a company wide report. I only need to understand sales trends for my regional team. Please adjust to that." The assistant returned 273 characters; first assistant text arrived 0.554 s after input ended and final transcript settled 12.867 s after input ended. It acknowledged "Got it, Maya!" and said it would focus on sales trends for the regional team. Saved WAV: **15.840 s**.
- Turn 4 (`recall`, input 7.704 s): real Nova-3 transcript "Before we finish, please check what you remember. What is my name? What was my original goal, and how did I correct the scope today?" The assistant returned 185 characters; first assistant text arrived 0.505 s after input ended and final transcript settled 10.459 s after input ended. Its verbatim reply names Maya, the original goal of learning about reading sales trends, and the corrected focus on the regional team, then asks "Is that correct?" Saved WAV: **10.360 s**.
- Across the four turns, the report contains **908 characters** of assistant transcript and **53.000 s** of non-silent assistant audio in four PCM s16le, mono, 24 kHz WAV files. All four wave/ffprobe durations, codecs, rates, channels and report SHA-256 hashes matched; peak sample amplitude was non-zero in every file. `events.jsonl` contains 145 events matching the report, with 4 `turn_completed` events and no provider error events. No key value or account identifier is recorded in the report; a scan found no 40-character token.
- What this shows: on this single scripted synthetic-learner session, the provider returned coherent responses to a repetition request, an explicit scope correction, and a direct recall question. It does not measure natural open-ended turn-taking, barge-in/interruption handling, eight-hour endurance, pedagogy or human learning, nor model superiority. No automatic patience, memory or teaching-quality score is claimed.

## Import ke capture benchmark v0.3

Report sesi multi-turn di atas dapat dikonversi secara deterministik menjadi capture JSONL yang dikenali analyzer benchmark, tanpa panggilan API baru dan tanpa mengarang balasan:

```powershell
py -3 -m voicelift import-deepgram `
  --report runs/session-20261222T135923-0754c23d/report.json `
  --output runs/imported/session-20261222T135923-0754c23d.capture.jsonl `
  --analysis-output runs/imported/session-20261222T135923-0754c23d.analysis.json
```

Hasil pada report 4 giliran: `capture_mode` `imported_live_session`, `completed_target` `false`, `scenario_id` `voice-session-en-v0.1`, `model_id` `nova-3 -> gpt-4o-mini -> aura-2-thalia-en`, durasi terekam **78,204 dtk** dari target 180 dtk (`observed_target_ratio` sekitar 0,434), 4 `user_turn`, 4 `completed_responses`, 0 timeout, 0 `adapter_error_events`, 4 `assistant_final` dengan nama file dan SHA-256 WAV. Setiap event memakai `recorded_at` deterministik dari `report.recorded_at` dikurangi `capture_elapsed_ms`; `session_end` selalu `complete: false` dengan alasan `imported_provider_session_not_a_completed_endurance_target`.

Batas: importer hanya menerima report `provider: deepgram-sdk`, `schema_version: 0.2`, dengan `turns` dan `scenario` tertanam; report single-turn atau yang menandai `credential_recorded: true` ditolak. Giliran gagal tetap dicatat sebagai `adapter_error` dan `unresolved_turn_ids`, bukan diisi. Capture impor tidak pernah memenuhi syarat endurance live dan tidak mengubah status pilot di [benchmark card](benchmark-card.md).

## Environment and safe invocation

The pinned SDK is `deepgram-sdk==7.24.0`. It uses the same isolated project environment as the speech fixtures:

```powershell
py -3 -m venv tools/.venv-tts
& .\tools\.venv-tts\Scripts\python.exe -m pip install `
  -r tools/requirements-tts.txt -r tools/requirements-deepgram.txt
```

Use an owner-provided `DEEPGRAM_API_KEY` in the backend environment, or use the local protected terminal. Never put the key in source files, scenario JSON, a command line, chat, screenshots, or public reports.

With an already configured backend key:

```powershell
# An explicit --live flag is required; inspect/fixture modes send no provider request.
& .\tools\.venv-tts\Scripts\python.exe -m tools.deepgram_smoke inspect
& .\tools\.venv-tts\Scripts\python.exe -m tools.deepgram_smoke stt `
  --input assets/student/h01-context-anchor.mp3 --live

# One bounded real Voice Agent turn; local output directory must not already exist.
& .\tools\.venv-tts\Scripts\python.exe -m tools.deepgram_agent_once --live --timeout 90

# One bounded real four-turn session; local output directory must not already exist.
& .\tools\.venv-tts\Scripts\python.exe -m tools.deepgram_agent_session --live `
  --max-session-seconds 180 --per-turn-timeout 45
```

The protected terminal alternative reads the key as hidden local console input and supplies it only to its child process:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tools\deepgram_agent_window.ps1
```

The project helpers do not intentionally persist credentials. Backend environment setup performed separately by the owner is outside this repository. Rotation remains the account owner's operational choice, especially for credentials pasted into a chat.

## Benchmark adapter untuk skenario v0.3 (pilot live 15 menit 2026-12-26)

`tools/deepgram_voice_agent_adapter.py` memakai WebSocket managed Voice Agent yang sama tetapi mengikuti kontrak JSONL umum di [adapter.md](adapter.md), sehingga `voicelift capture` memiliki jadwal, monotonic timestamps, timeout per giliran, `assistant_delta`/`assistant_final`, referensi WAV+hash, dan `session_end`. `tools/prompts/mentor_voice_agent.txt` menyimpan persona tutor terpisah dari runtime. Tidak ada `expected_anchors`, `reference_answer`, atau `reference_rubric` yang diberikan oleh recorder ke adapter/tutor.

- Koneksi ditunggu sampai Welcome lalu Settings dikirim; audio baru dikirim setelah `SettingsApplied`.
- Setiap klip masukan didekode dan dikirim sebagai mono PCM s16le pada 24 kHz, real-time 100 ms; PCM sunyi dikirim selama menunggu agar tidak terjadi input starvation.
- Respons final baru dihitung setelah teks substantif, audio PCM, dan `AgentAudioDone` tersedia; WAV s16le 24 kHz divalidasi dengan ffprobe.
- `interruption_recovery` hanya mengirim `interrupt` dan stimulus murid terjadwal. Headless tidak memiliki playback speaker/barge-in mikrofon lokal; tidak ada `user_interrupt: true` yang direkayasa.
- Capture langsung dapat dianalisis dengan `voicelift analyze`; `voicelift deepgram-import` di atas tetap hanya report importer dan tidak berubah: selalu `completed_target: false`.
- Sepuluh tes SDK palsu mencakup inisialisasi/gating, pacing PCM suara dan silence, final teks/audio/WAV, late-final/ID, timeout/cancel, serta kegagalan provider/redaction/penutupan.

Setelah credential backend dikonfigurasi sendiri oleh pemilik dan penggunaan berbayar disetujui, contoh satu pilot penuh (bukan `--max-steps`) ialah:

```powershell
$venv = "$PWD\tools\.venv-tts\Scripts\python.exe"
$stamp = Get-Date -Format 'yyyyMMddTHHmmss'
$adapter = "`"$venv`" -m tools.deepgram_voice_agent_adapter --audio-dir runs/live-mentor-core-$stamp-audio"
& $venv -m voicelift capture `
  --scenario scenarios/mentor_core_audio.json `
  --output "runs/live-mentor-core-$stamp.jsonl" --adapter $adapter `
  --adapter-version deepgram-voice-agent-adapter-0.1 `
  --model 'nova-3 -> gpt-4o-mini -> aura-2-thalia-en' --timeout-seconds 90
& $venv -m voicelift analyze --capture "runs/live-mentor-core-$stamp.jsonl"
```

Pilot tersebut menargetkan 900 detik pada satu koneksi, dengan 13 klip murid dijadwalkan pada 0--720 detik. Perintah `capture` itu benar-benar live, bukan fixture/mock; jangan menjalankannya tanpa persetujuan penggunaan API berbayar.

**Pilot live 2026-12-26 (n = 1 konfigurasi).** Atas permintaan pengguna, key sementara `voice-lift-mentor-pilot-temp-20261226` (Duration 1 jam, role Default) dibuat lewat Deepgram Console di Chrome yang sudah ada (Browser MCP), dipakai untuk satu pilot, lalu dihapus di Console dan diverifikasi (tinggal baris `Benchmark`). Secret tidak pernah dicetak, ditulis ke repo, atau masuk argumen proses. Output: `runs/live-mentor-core-20261226-1239.jsonl` + `.manifest.json` + `.analysis.json` + `-audio/` (13 WAV tutor). Fakta terukur dari event (2026-12-26T05:40:02Z → 05:55:03Z): `capture_mode: live`, `completed_target: true`, `termination_reason: planned_duration_observed`, `captured_duration_seconds: 902.047` dari target 900 dtk, 104 event dengan urutan dan `elapsed_ms` monotonic tervalidasi, `capture_sha256: d5872a1c…f1533b34`. Giliran: 13/13 `assistant_final`, 0 timeout, 0 late/unresolved/orphan, 0 `adapter_error_events`; 13 WAV tutor PCM total ±142,76 dtk audio. Latensi delta pertama: n = 13, p50 11.453 ms, p95 24.619 ms, maks 24.703 ms; `p50_response_latency_ms` jendela jam-0 22.750 ms; early vs late hanya deskriptif (32.703 vs 19.766 ms; probe berbeda). `requested_interrupts: 1` (c01-08), tetapi `playback_interrupted_confirmed: 0` — adapter headless, jadi ini **bukan** bukti barge-in. Dimensi kualitas dan `automatic_patience_score`/`automatic_memory_score` tetap `null`; kandidat literal recall c01-11: 1 dari 2 anchor ada (bukan bukti memori). Dua balasan sangat pendek tercatat verbatim: c01-04 'Of course!' (10 karakter) dan c01-09 "I can't do that, Maya." (22 karakter) — untuk ditinjau di rubrik, bukan skor.

## Voice Agent protocol (one turn and short scripted session)

`tools/deepgram_agent_once.py` uses the official SDK's `DeepgramClient.agent.v1.connect`:

1. Register the event handler and start its listener.
2. Send Settings for Nova-3, managed `gpt-4o-mini`, and Aura-2.
3. Wait for actual `SettingsApplied`; do not silently fall back to mock.
4. Stream the selected prerecorded English MP3 as decoded mono 24 kHz PCM at real-time pace (100 ms frames).
5. After the clip, continue sending real-time zero-amplitude PCM frames (same encoding/rate) while awaiting the response, stopping at capture completion/failure or the configured deadline. This models an open microphone rather than terminating the audio stream.
6. Preserve only the verbatim user message and substantive/default assistant transcripts; backchannels are not counted as a final tutor response.
7. Capture PCM output as a correctly framed WAV and validate codec, sample rate and positive duration using ffprobe.
8. Store transcript and ordered event timings with SHA-256 provenance, not API credentials.

`tools/deepgram_agent_session.py` applies the same connection, silence-streaming and audio-validation rules to the four-turn scenario in `scenarios/voice_session_en.json`: decoded prerecorded clips are streamed in order on one live connection, and each next clip starts only after the prior `AgentAudioDone` and final transcript. `--max-session-seconds` and `--per-turn-timeout` bound the run; a provider error, timeout, absent transcript or incomplete turn produces a failure without automatic retry. The same scripted synthetic-learner limits apply: this is not open-ended turn-taking, interruption/barge-in testing, pedagogy grading or endurance evidence.

The zero-amplitude PCM streamed after the clip is synthetic open-input silence, not tutoring or user speech duration. `AgentAudioDone` means server audio completion, not that the user heard the speaker or benefited from the lesson. `--play` is optional and requires ffplay; local hearing is not inferred from a WAV being written.

An absent transcript, invalid/empty PCM or an incomplete event cycle cannot be called a successful turn. `INVALID_SETTINGS` and detected provider errors become failures rather than ignored protocol events.

## Optional account-balance lookup

`tools/deepgram_balance.py` uses the official SDK project list and balance endpoints: at most one project-list operation and one balance-list operation per invocation. It uses a 15-second request timeout and disables SDK retries. `--live` is mandatory, and multiple projects require an explicit selection rather than guessing. Only `amount` and `units` are reported, with a guard that refuses report writes when the owner's key appears in the payload. Purchase-order and balance identifiers are not copied. These commands do not generate model or audio usage.

**Current status (2026-12-22):** a read-only Browser MCP snapshot of the owner-authenticated Deepgram Console, in the existing Chrome, showed **Credit remaining: $199.95** on **Billing → Overview** (Pay As You Go; auto-reload off). Only the balance and plan status were retained for this note; account identifiers and raw page data were not copied into the repository. This is a point-in-time dashboard observation, not a guarantee of future balance or a conversion to service seconds. The snapshot was recorded before the paid Voice Agent turns; the balance was not re-read afterward and actual cost is not estimated. Earlier protected-terminal and disconnected-browser attempts remain part of the history.

**Update 2026-12-26 (pilot 15 menit):** pada Chrome dan Console yang sama, Billing → Overview menunjukkan **$199.78** sebelum pilot dan **$198.66** sesudahnya. Selisih teramati **$1.12** untuk jendela tersebut; ini pengamatan saldo, bukan tarif resmi atau konversi ke detik layanan. Key sementara yang dibuat untuk pilot sudah dihapus dan diverifikasi.

The balance came solely from that Billing → Overview view in the existing Chrome; the promotional email is not substituted for it, and no estimate from speech duration is made. A separate API-keys page was opened only for the explicitly authorized temporary voice-only keys used by the paid turns, and then for their cleanup as recorded above. No new Chrome profile was created, and the temporary key did not replace or alter the owner's existing key.

## Validation

Validated offline against the installed SDK: settings serialization, SettingsApplied gating, user/assistant role distinction, backchannel separation, real WAV framing/ffprobe, missing-user completion protection and error guards, SDK error-description redaction and connection-failure report generation, real-time PCM ordering and continuous silence streaming with a 400 ms delayed tutor reply and a bounded no-reply deadline, plus the short multi-turn session runner's sequential turn gating, bounded deadlines and failure reporting. The latest full local suite is **88/88 passing tests** (including 5 file checks for the Harbor task under `kaggle_harbor/`), including 10 fake-SDK Voice Agent adapter tests and four tests checking all 117 v0.3 mentor clips, two complete audio schedules, and the h01 slice. These local tests remain offline checks; the completed-turn and multi-turn reports and WAVs above are separate live evidence.

The generic capture harness and managed Voice Agent adapter are now connected through the actual 13-turn/900-second and 104-turn/28,800-second audio scenarios and the h01 one-hour slice. On 2026-12-26 one live 15-minute mentor core pilot was captured end-to-end (`runs/live-mentor-core-20261226-1239.jsonl`): 902.047 s captured against the 900 s target on one connection, 13/13 completed responses, 0 timeouts, 0 adapter errors, `completed_target: true`. That is a single configuration over a single 15-minute session with synthetic learner clips: it is not eight-hour endurance, not barge-in evidence (`requested_interrupts: 1`, `playback_interrupted_confirmed: 0`), and not pedagogy, patience, memory or human-comparison evidence; those dimensions remain `null` until rubric judging. Funding claims and conversions from the observed account balance to service duration remain outside these measurements.
