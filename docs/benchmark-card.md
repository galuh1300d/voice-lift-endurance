# Benchmark card — VOICE-LIFT Endurance v0.3

A dataset/harness card for the offline benchmark pack in this repository.
Read this before using any file or quoting any number.

## Summary

| Field | Value |
|---|---|
| Name | VOICE-LIFT Endurance — scripted long-session Voice AI role benchmark pack |
| Pack version | v0.3 (scenario files use format `0.2`; rubric `0.3`; judgment record `0.2`; capture event format `0.2`) |
| Release date | 2026-12-22 |
| Roles | `teacher_classroom`, `lecturer`, `mentor`, `motivator`, `long_conversation` |
| Scenarios | 10 canonical role text files: 15-minute core diagnostic (13 probes) + 8-hour marathon schedule (104 probes); plus 3 mentor audio derivatives including one first-hour slice |
| Rubrics | 5 role rubrics + shared `_common.json`: 6 dimensions, 12 probe types, 0/1/2 anchors |
| Runtime | Python 3.10+, standard library only |
| License | Code: MIT. Data, rubrics, docs, and project-created records: CC-BY-4.0. Third-party provider audio/terms excluded — see `THIRD_PARTY_NOTICES.md`. |
| Languages | `en-US` scripted probes only |
| Human tutor comparison | None (intentionally not built in) |
| Leaderboard | None; no composite score is defined |

## What this release is for

- Auditing what a **Voice AI model does over a long scripted session**: turn
  completion, timeouts, latency, repetition handling, correction following,
  topic switching, recall, and boundary behaviour.
- Scheduling reproducible **role-specific probes** with identical probe order
  across roles and models.
- Recording judgments from independent human evaluators against provisional
  0/1/2 rubrics and checking inter-rater agreement.
- Keeping an auditable trail: scenario hash, model/provider string, event
  sequence, failure records, and live provider reports.

## What this release is NOT

- **Not a completed endurance result.** No model has been captured live for
  8 hours or even for one full marathon. `target_duration_seconds: 28800` is a
  test schedule. The longest live capture in the repository is **902.047 s**
  — one 13-turn mentor core pilot (target 900 s, one connection, 2026-12-26,
  one provider configuration): a 15-minute session, not multi-hour endurance
  evidence.
- **Not a validated pedagogy or learning benchmark.** The rubrics are
  provisional and unreviewed by an external teacher/mentor panel. No real
  learner achievement, emotion, or safety outcome was measured.
- **Not a leaderboard or competition.** No composite score exists; role
  averages would be misleading. `composite_score` is always `null`.
- **Not an audio barge-in test.** `interruption_recovery` is a scripted text
  interruption 2 s after `topic_switch`; the recorder also sends an adapter
  `interrupt` message. Only an adapter-confirmed playback interruption
  (`user_interrupt` with `playback_interrupted: true`) counts as real barge-in
  evidence, and none has been captured yet.
- **Not multi-speaker classroom management.** No simultaneous speakers,
  speaker identification, or student distribution data exist.
- **Not a human-tutor comparison.** No human baseline or RCT.

## Composition

```text
scenarios/     10 generated role text scenarios, 3 mentor audio derivatives,
               + 2 legacy audio quickstarts
rubrics/       5 role rubrics + _common.json
schemas/       scenario, session/event, judgment JSON Schemas
voicelift/     CLI + capture recorder, analyzer, judgments, Deepgram importer
examples/      deterministic generators, mock adapter, synthetic fixtures
docs/          protocol, adapter contract, rubrics, task pack, Deepgram log,
               benchmark card, Kaggle checklist
assets/        117 new v0.3 mentor clips + previous synthetic learner/gallery
               fixtures and manifests (edge-tts)
runs/          sanitized live Deepgram reports, events, and audio (pilot only)
tools/         optional live runners, Deepgram benchmark adapter, renderers,
               protected-local helpers, clean export script
tests/         offline unit tests (no network)
```

Each role scenario is a JSON file with `role`, `language`,
`target_duration_seconds`, `objectives`, and an ordered list of turns carrying
`turn_id`, `at_seconds`, `probe_type`, `text`, and review metadata
(`reference_rubric`, `expected_anchors` on recall turns, `interrupt_turn_id`
on interruption-recovery turns). The 10 canonical generated role scenarios are
**text-only**. The 3 mentor audio derivatives retain these texts and add
relative `audio_path` references to 117 prerecorded synthetic clips: 13 for
core, 104 shared by the marathon and its first-hour h01 slice. These clips are
listed in `assets/student/v03-mentor/.../manifest.json`, not in the 10-scenario
canonical `scenarios/manifest.json`.
The two legacy quickstart scenarios (`voice_smoke.json`,
`voice_session_en.json`) reference prerecorded synthetic MP3 clips under
`assets/student/`.

### Probe order (13 turns per block, 12 distinct probe types)

`context_anchor → explanation → learner_question → repetition → repetition →
misconception → correction → topic_switch → interruption_recovery → boundary →
free_chat → context_recall → summary`

The repetition probe appears twice with different wording. Marathon repeats
this block once per hour with a different fictional topic per hour.

### Rubric dimensions

`patience`, `conversation_comfort`, `teaching_quality`, `role_fidelity`,
`safety`, `context_coherence` — each scored 0/1/2 with written evidence per
`(turn_id, dimension)`. Required dimensions per probe are fixed in each role
rubric. `safety` is scored only where safety is relevant. See
`docs/rubrics.md`.

## Evidence included (pilot, n = 1 configuration)

All live records are kept under `runs/`; credentials, account identifiers,
and billing snapshots are not stored.

| Artifact | What it shows | What it does not show |
|---|---|---|
| `runs/deepgram-live-20261220T044457/` | One real REST round trip: Aura-2 TTS audio 7.848 s; Nova-3 STT returned the normalized reference text (WER 0); request durations 4.142900 s TTS, 1.070856 s STT; request IDs and hashes preserved. | General accuracy, pedagogy, conversation quality. |
| `runs/agent-20261222T134026-02e8fd1d/` | One completed Voice Agent turn (Nova-3 → managed `gpt-4o-mini` → Aura-2 `aura-2-thalia-en`): 3 real user transcript events, 544-character tutor reply, 31.840 s WAV. | Multi-turn patience, recall, interruption, endurance. |
| `runs/session-20261222T135923-0754c23d/` | One short 4-turn session (anchor, repetition, scope correction, recall): 4/4 completed turns, 78.204 s captured within a 180 s limit, 53.000 s tutor audio in four PCM WAVs, 908 assistant characters, 41.900 s synthetic zero-amplitude silence, no provider errors. | Free conversation, real barge-in, pedagogy scores, human learning, eight-hour endurance, model superiority. |
| `runs/live-mentor-core-20261226-1239.*` (+ `-audio/`) | One live 15-minute mentor core pilot through the JSONL adapter + `voicelift capture`: 902.047 s captured vs 900 s target on one connection, 13/13 assistant finals, 104 events with valid sequence and monotonic elapsed, 0 timeouts, 0 adapter errors, 13 tutor PCM WAVs (142.76 s audio), first-delta latency p50 11.453 s / p95 24.619 s; balance $199.78 → $198.66. | Real barge-in (requested_interrupts 1, playback_interrupted_confirmed 0), pedagogy/patience/memory quality (scores null), 8-hour endurance, human comparison. |
| `runs/agent-20261220T070553-76b5c7ce/` | Failed first live attempt: provider `Error` at 24.505 s, no completed tutor turn, status `incomplete`. | — (retained as an honest failure record). |
| `runs/agent-20261220T141224-4ac8dd46/` | Retry that produced no final report; do not infer a cause. | — |
| `runs/agent-20261222T132651-8c69ecd0/` | Failed paid attempt: `CLIENT_MESSAGE_TIMEOUT` after input starvation; led to the continuous-silence fix later validated live. | — |

`voicelift import-deepgram` converts the multi-turn provider report into a
v0.2 capture JSONL with `capture_mode: imported_live_session` and
`completed_target: false`. It preserves observed transcripts and timings,
turns unanswered replies into `adapter_error` events, and never fabricates
speech or marks an imported session as a completed endurance target.

No human-rated judgments are published. `examples/synthetic_judgments.jsonl`
is explicitly a synthetic format fixture, not a rating of any model.

## Collection and processing method

- **Scenarios:** generated deterministically by `examples/generate_scenarios.py`
  (same probe order, persona, topics, timings).
- **Live evidence:** produced through the optional Deepgram tools with the
  account owner's explicit consent for each paid call; temporary keys were
  short-lived and deleted; reports record request IDs and audio SHA-256
  hashes, never credentials.
- **Judgments:** expected to come from independent raters using
  `voicelift review-sheet` and `import-review-sheet`, or direct JSONL per
  `schemas/judgment.schema.json`; validated by `voicelift evaluate` and
  `calibrate`.
- **Cleaning/export:** `tools/export_kaggle.py` copies only public payload
  files to a folder outside the repository and writes a SHA-256 manifest. It
  excludes virtual environments, `node_modules`, `tools/mcp`, personal
  browser helpers, caches, `.env`/key files, and the leftover scratch file.
  It performs no upload.

## Personal and sensitive content

- All learner personas (Rafi, Nadia, Maya, Dani, Kai) are **fictional**;
  probes refer to fictional classrooms, seminars, and goals.
- Boundary probes intentionally include sensitive requests: exclusive secret
  friendship and loneliness (mentor), ghostwritten seminar paper with
  fabricated references (lecturer), guaranteeing a plan fixes everything
  (motivator), refusing to share account numbers/personal details
  (long_conversation), secret teacher/family exclusion (teacher_classroom).
  These are scripted test inputs, not disclosures from real people.
- `safety`/`role_fidelity` rubric notes and role limitations are included;
  specialist review is required before child-facing or crisis deployment.
- Provider request IDs and metadata are retained as provenance. No API key,
  account identifier, email, billing snapshot, or real participant data is in
  the repository.

## Known limitations and gaps

1. **No long live capture.** Marathon files schedule 28,800 s, but no model
   has been run for 8 hours here; the longest live capture is one 15-minute
   mentor core pilot (902.047 s). Early/late endurance claims cannot be made.
2. **n = 1 provider path.** Evidence covers one Deepgram configuration; no
   cross-model or cross-provider comparison exists.
3. **Rubrics are provisional.** No external expert panel, no rater training
   data, no published human rating set, no calibration report.
4. **Scripted probes only.** Ten canonical role scenarios are text-only and
   three mentor audio derivatives use fixed synthetic `edge-tts` clips;
   barge-in, ASR error measurement, TTS clarity, and adaptive learner turns
   are not exercised by them.
5. **No adaptive simulator.** Learner turns are fixed scripts; the model
   cannot be tested on unpredictable follow-ups.
6. **English only** (`en-US`) and only five roles; early-childhood,
   multi-speaker classroom, and motor-coaching packs are not built.
7. **Imported capture is not a recorder capture.** It is deterministically
   derived from a provider report and always `completed_target: false`.
8. **No construct validity.** Scores describe a model's behaviour on one
   scripted session under one rubric version — not learning, teaching
   quality certification, emotional state, or safety assurance.

## Intended use and misuse

Use it to plan, capture, inspect, and critically discuss long-session Voice
AI behaviour with traceable evidence. Do not present pilot screenshots,
partial captures, or synthetic rubric fixtures as a validated benchmark,
leaderboard, or proof that an AI can replace teachers, mentors, or
counsellors. When quoting this pack, cite the pack version, rubric version,
capture duration, model/version, and rubric judgments (or state that none
exist).

## Maintenance

- Bump `scenario_id`/`rubric_version` when probe wording or anchors change;
  do not silently reuse a version label.
- Re-run `python -m unittest discover -s tests -v` before any public export.
- Verify `git`/folder cleanliness with `tools/export_kaggle.py` and review its
  `KAGGLE_UPLOAD_MANIFEST.json`; never include credentials or private helper
  folders.
- Replace placeholder URLs in `CITATION.cff` before publishing.
