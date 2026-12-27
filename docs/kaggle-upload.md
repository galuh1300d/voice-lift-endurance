# Kaggle upload checklist (v0.3)

**Status: upload authorized and performed as PRIVATE on 2026-12-26, then made PUBLIC the same day.** The owner
instruction for the upload was `upload private`; the cleaned v0.3 bundle was uploaded as a new
Kaggle Dataset at `galuhbudi/voice-lift-endurance-v03`
(https://www.kaggle.com/datasets/galuhbudi/voice-lift-endurance-v03). Later on
2026-12-26 the owner said "kerjain aja semuanya" for the Benchmark Fund plan, and
the dataset was switched to **Public** in the Kaggle dataset settings
(verified through the API: `isPrivate=False`). The checklist below records the
state at bundle creation; the repository copy records the checks afterwards.

## Decisions

| Item | Status |
|---|---|
| Artifact type | **Kaggle Dataset** (offline bundle), confirmed by the owner's `upload private` instruction on 2026-12-26. No Notebook, no Competition/leaderboard. |
| License | **Chosen 2026-12-22:** code MIT (`LICENSE-MIT.txt`), data/docs CC-BY-4.0 (`LICENSE-CC-BY-4.0.txt`); see `LICENSE`. Kaggle license field: `CC-BY-4.0`, with MIT noted for code in the description. |
| Provider audio under `runs/` | **Owner skipped the audio question on 2026-12-22** (`skipped: true`), which is not permission to redistribute. The safe default therefore stays: **omitted** from the export bundle (`tools/export_kaggle.py`); sanitized JSON reports and events are included. `--include-run-audio` stays unused unless the owner explicitly approves it later. |
| Synthetic learner clips under `assets/` | Included by default; they are needed by the legacy audio quickstarts and tests. They remain subject to Microsoft terms (`THIRD_PARTY_NOTICES.md`). |
| Upload | **Performed 2026-12-26 as a new PRIVATE Kaggle Dataset** after the owner's explicit `upload private` instruction, and made **Public** the same day after the owner's "kerjain aja semuanya" instruction for the Benchmark Fund plan. The Kaggle legacy API key used for the upload came from the owner's logged-in Chrome and was held only in a temporary config folder; after the upload it was revoked (`Settings -> API -> Expire Legacy API Key`, page confirmed "Expired all legacy API keys for galuhbudi"; a later CLI call returned `403 Forbidden`) and the temporary `kaggle.json` was deleted. The visibility switch was made through the owner's logged-in Chrome UI; no new key was created for it. |
| Last offline verification | 2026-12-26 (immediately before upload): bundle 235 declared files / 6,220,961 bytes plus the 45,840-byte manifest = 236 files / 6,266,801 bytes (staging with `dataset-metadata.json`: 237 files / 6,268,931 bytes); 0 hash mismatch; 117 v0.3 mentor clips included; provider audio excluded (19 files / 10,972,680 bytes); scan: 0 email, 0 long token, 0 current-user home path, six doc/test fixture path-shaped strings reviewed. Offline tests: `Ran 83 tests` — OK (2026-12-26). |

## Dataset metadata used in the upload

- **Title:** `VOICE-LIFT Endurance v0.3 — Voice AI Role Pack` (46 characters; Kaggle API requires 6–50)
- **Subtitle:** `Teacher, lecturer, mentor and motivator long-session Voice AI scenarios` (71 characters; Kaggle CLI requires 20–80)
- **Dataset id / slug:** `galuhbudi/voice-lift-endurance-v03` — https://www.kaggle.com/datasets/galuhbudi/voice-lift-endurance-v03
- **License:** `CC-BY-4.0` in Kaggle's license field; code also MIT, noted in the description
- **Keywords:** `education`, `artificial intelligence`, `benchmark`, `voice`, `conversational AI`, `rubric`
- **Description (English, sent to Kaggle):**

> VOICE-LIFT Endurance v0.3 is an offline benchmark pack for examining Voice AI behavior in long scripted sessions as a teacher, lecturer, mentor, motivator, or open-conversation partner. It contains five fictional role personas with a 15-minute core diagnostic (13 probes) and an 8-hour marathon schedule (104 probes); 117 synthetic mentor clips plus three mentor audio scenarios; auditable 0/1/2 rubrics for six dimensions; JSON schemas; a standard-library Python CLI to capture/analyze events, import Deepgram live reports, lay out CSV rating sheets, and check inter-rater agreement; a JSONL adapter contract with one reference Deepgram Voice Agent adapter; and sanitized live Deepgram pilot evidence.
>
> Live pilot evidence included: one 13-turn mentor core session captured 2026-12-26 over a single connection (902.047 s against a 900 s target; 13/13 completed turns; 0 timeouts; 0 adapter errors; requested_interrupts 1, playback_interrupted_confirmed 0, so no audio barge-in evidence; quality dimensions left null because no human ratings exist).
>
> Honest scope: this is a v0.3 prototype pack, not a validated endurance benchmark. No model has been captured live for eight hours; the longest live capture is this single 15-minute pilot in one provider configuration, not an endurance result. Rubrics are provisional and no human-rated results or leaderboard exist. interruption_recovery is a scripted text interruption, not audio barge-in. No human tutor comparison is included.
>
> Code is MIT-licensed; data and documentation are CC-BY-4.0. Third-party provider output remains subject to the respective provider terms. See README.md and docs/benchmark-card.md for scope and limitations.

## What the export bundle contains

Built by:

```powershell
py -3 tools/export_kaggle.py --output "$env:TEMP\voice-lift-kaggle-v03"
```

- Included: `README.md`, `LICENSE*`, `THIRD_PARTY_NOTICES.md`, `CITATION.cff`,
  `docs/`, `scenarios/` (10 canonical role texts + 3 mentor audio derivatives
  + 2 legacy quickstarts), `rubrics/`, `schemas/`, `voicelift/`, `examples/`,
  `tests/`, `assets/` (117 new v0.3 mentor clips and previous synthetic clips/
  manifests), `tools/` (Deepgram adapter, renderers and pinned requirements),
  `runs/` JSON/JSONL reports and events (no provider
  audio unless `--include-run-audio`).
- Excluded: `tools/.venv-tts/`, `tools/mcp/` (including `node_modules/` and
  personal tab-state JSON), `tools/browser_mcp_*.mjs`, `__pycache__/`,
  `debug-late-scenario.json`, the empty nested `voice-lift-benchmark/` folder,
  `.env`/key files, and provider audio under `runs/` by default.
- The exporter writes `KAGGLE_UPLOAD_MANIFEST.json` with SHA-256 and byte size
  for every file plus counts of skipped items. It never uploads.

## Pre-upload checklist

- [x] Dual license chosen by owner (`CC-BY-4.0` data/docs + `MIT` code).
- [x] Root license files added; `THIRD_PARTY_NOTICES.md` documents provider
      terms and audio provenance.
- [x] `CITATION.cff` added (replace `preferred-citation` URL placeholder with
      the public dataset/repository URL at upload time).
- [x] `docs/benchmark-card.md` written with scope, evidence, and limitations.
- [x] `tools/export_kaggle.py` and its tests added.
- [x] Offline test suite passes (`Ran 83 tests`, 17.110 s, exit 0).
- [x] Owner directed upload of the prepared Kaggle Dataset bundle on 2026-12-26 ("upload private"); the audio-policy question stays skipped (2026-12-22), so provider audio remains excluded by the safe default.
- [x] Owner gave explicit permission: "upload private" (2026-12-26).
- [x] Owner said "kerjain aja semuanya" (2026-12-26) for the Benchmark Fund plan; dataset switched to **Public** in the dataset Settings UI the same day and checked via API (`isPrivate=False`). Offline tests after the Harbor-task addition: `Ran 88 tests` — OK (2026-12-26).
- [x] Build/rebuild the clean local bundle outside the repository and inspect
      its manifest (235 declared files / 6,220,961 bytes + 45,840-byte manifest
      = 236 files / 6,266,801 bytes; rebuilt 2026-12-26 before upload; staging
      with `dataset-metadata.json` = 237 files / 6,268,931 bytes). This is not
      a public release.
- [x] Locally scan for API keys, emails, account IDs, browser profiles, and
      home paths; review fixture-looking `First Last`/`example person` examples.
- [x] Repeated immediately before upload (2026-12-26): 0 hash mismatch, 0 email,
      0 long token, 0 current-user home path; six doc/test fixture path-shaped
      strings reviewed and unchanged.
- [x] `CITATION.cff` preferred-citation URL now points at the dataset URL with a note that it is private until the owner makes it public.
- [x] Uploaded 2026-12-26 as a new **private** Kaggle Dataset after the owner's instruction.
- [x] After upload, viewed the Kaggle page and verified title, Private badge, description, files and size (see "Post-upload verification" below). No leaderboard was enabled.

## Post-upload verification (2026-12-26)

- **Page** (owner's logged-in Chrome): `https://www.kaggle.com/datasets/galuhbudi/voice-lift-endurance-v03` shows the title `VOICE-LIFT Endurance v0.3 — Voice AI Role Pack`, author `galuh budi`, badge **Private**, the uploaded description, `236 files`, `Version 1 (6.27 MB)`. The Data Card mentions CC-BY-4.0 data/docs and MIT code.
- **File list** (`kaggle datasets files` / `api.dataset_list_files`, two pages): 236 server entries = the 235 declared bundle files + `KAGGLE_UPLOAD_MANIFEST.json`; 0 declared files missing; 0 name or size mismatches against the manifest. The API list does not expose byte sizes (`server_total_bytes` came back 0); the 235 declared files total 6,220,961 B and with the 45,840-byte manifest the upload is 6,266,801 B (staging with `dataset-metadata.json`: 6,268,931 B), matching the page's 6.27 MB.
- **Visibility:** **Public** since 2026-12-26 (set in Settings → Visibility on the owner's dataset page; API check: `isPrivate=False`, `views=3`, `downloadCount=0` at the time of checking). Originally uploaded private the same day.
- **Keywords:** the Kaggle CLI rejected three keyword values (`voice`, `conversational AI`, `rubric`) during creation; the dataset was created anyway with the accepted subset.
- **Credential:** legacy key expired in Kaggle Settings; CLI access with the old `kaggle.json` now returns `403 Forbidden`. The temporary config folder and any `kaggle.json` copies were deleted; `Downloads` and `~/.kaggle` contain none.

## Version 2 upload (2026-12-26)

After the owner said "kerjain aja semuanya" for the $5M Kaggle Benchmark Fund plan, the dataset was switched to **Public** (see above) and a **Version 2** was uploaded the same day.

- **What changed in Version 2:** added `kaggle_harbor/` (text-only Harbor-format task `voice-lift-mentor-core` v0: instruction, environment, 16 mechanical checks, hand-authored oracle, offline self-check), `docs/kaggle-benchmark-fund-proposal.md` (draft, not submitted), updated README/CITATION/docs reflecting the public status, and `tests/test_harbor_task.py`. The description's Version 2 paragraph was sent with the metadata.
- **Bundle (rebuilt 2026-12-26):** 248 declared files / 6,295,029 bytes plus the 48,347-byte manifest = 249 files / 6,343,376 bytes; staging with `dataset-metadata.json` (2,550 bytes): 250 files / 6,345,926 bytes. 0 hash mismatch, 0 missing, 0 extra; 0 email, 0 home path; long-token scan hits were reviewed and are SHA-256 hashes, session GUIDs, scope names, or placeholder strings.
- **Upload:** `kaggle datasets version -p <staging> -m "Version 2 (2026-12-26): add kaggle_harbor text-only Harbor task v0, fund proposal draft, public-status docs, 88 offline tests" -r zip` (Kaggle CLI 2.2.6 in a temporary venv). Kaggle again rejected the same three keyword values (`voice`, `conversational AI`, `rubric`); the upload still succeeded (CLI exited 1 only after printing the tag warning; `kaggle datasets status` reported `ready`).
- **Page check** (owner's logged-in Chrome, `tab new` tab closed afterwards): title unchanged, no Private badge, `249 files`, `Version 2 (6.34 MB)`, `Version 2 (2026-12-26)`, updated description. The public `datasets/view` API endpoint still showed the Version 1 totals/summary when checked minutes after upload, while its `versions` list already contained the 2026-12-26T07:24:20Z entry; the page is the authoritative check.
- **Credential:** a new legacy API key was created from the owner's logged-in Chrome (`Settings -> API -> Create Legacy API Key` -> Continue; `kaggle.json`, 65 bytes, downloaded to `Downloads`, moved to a temporary config folder), used only from the temporary venv, then revoked with `Settings -> API -> Expire Legacy API Key` (page showed "Expired all legacy API keys for galuhbudi"). After revocation an authenticated CLI call (`kaggle datasets status`) returned "Authentication required to call the Kaggle API" (exit 1) and `list --mine` returned no datasets. The temporary `kaggle.json`, config folder, venv, staging and the earlier bundle folder were deleted; no `kaggle.json` remains in `Downloads` or `~/.kaggle`.
- **Offline tests:** `Ran 88 tests` — OK (28.656 s, 2026-12-26), including the 5 Harbor file checks.

## Version 3 upload (2026-12-26)

After the owner said "ya gapapa, intinya maximalin biar bisa 5juta dollar, pokoknya urus semua sampai beres" the five-role Harbor pack was finished and uploaded as **Version 3** the same day.

- **What changed in Version 3:** `kaggle_harbor/` expanded from one task (`voice-lift-mentor-core`) to **five text-only Harbor tasks** — one per role (`mentor`, `lecturer`, `teacher_classroom`, `motivator`, `long_conversation`), 13 probes each (65 total), 16–17 mechanical checks each, a hand-authored oracle per task, and an offline self-check covering all five; added `docs/kaggle-benchmark-fund-application.md` (field-by-field answers for the two fund forms; not submitted); README, `kaggle_harbor/README.md`, `docs/kaggle-benchmark-fund-proposal.md` and `tests/test_harbor_task.py` updated for the five-task pack.
- **Bundle:** 285 declared files / 6,545,561 bytes (exact totals in `KAGGLE_UPLOAD_MANIFEST.json`, fields `file_count` / `total_bytes`), plus the 56,104-byte manifest = 286 files / 6,601,665 bytes; staging with `dataset-metadata.json` (2,950 bytes): 287 files / 6,604,615 bytes. Offline re-scan: 0 hash mismatch, 0 missing, 0 extra; 0 email, 0 long token, 0 current-user home path; six doc/test fixture path-shaped strings reviewed.
- **Offline tests:** `Ran 90 tests` — OK (2026-12-26), including 7 Harbor tests; `py -3 kaggle_harbor/scripts/selfcheck.py` → `SELFCHECK OK: 5 tasks, reference passes, all mutations caught`.
- **Upload:** `kaggle datasets version -p <staging> -m "Version 3 (2026-12-26): kaggle_harbor expanded to five text-only Harbor tasks (mentor, lecturer, teacher_classroom, motivator, long_conversation; 65 probes; 16-17 checks each), fund application answers, docs" -r zip`, using a fresh legacy API key created from the owner's logged-in Chrome and revoked (Settings -> API -> Expire Legacy API Key) right after.
- **Page check** (owner's logged-in Chrome): `Version 3 (6.6 MB)`, `286 files`, version list shows `Version 3 (2026-12-26)`; the public `datasets/view` API still listed Version 2 totals while its `versions` list already had v3 `Ready` 2026-12-26T08:36:24Z (cache lag).

## Version 4 upload (2026-12-26)

After Version 3 came back `Ready`, the page showed `286 files` / `Version 3 (6.6 MB)` while the bundled application and proposal docs still quoted the Version 2 totals (`249 files, 6.34 MB`) or the declared-only count (`285 files, ±6.55 MB`). Those lines were corrected and the docs-only refresh was uploaded as **Version 4** the same day so the bundled docs match the page.

- **What changed in Version 4:** counts in `docs/kaggle-benchmark-fund-application.md` and `docs/kaggle-benchmark-fund-proposal.md`, the README status line, and this file's Version 3 page-check line. No new files were added; 285 declared files / 286 files with manifest remain.
- **Upload:** `kaggle datasets version -p <staging> -m "Version 4 (2026-12-26): docs sync - Version 3 page totals (286 files, 6.6 MB), five-task Harbor pack, fund application answers" -r zip`, using the same temporary legacy key created for the Version 3 upload and then revoked (Settings -> API -> Expire Legacy API Key).
- **Page check (Version 4):** `Version 4 (6.6 MB)`, `286 files`, version list shows `Version 4 (2026-12-26)`; `Expired all legacy API keys for galuhbudi` toast confirmed, after which the CLI returned `Authentication required to call the Kaggle API` (exit -1). The temporary `kaggle.json`, config folder, venv, staging and bundle were deleted afterwards; no `kaggle.json` remains in `Downloads` or `~/.kaggle`.

## Version 5 upload (2026-12-26)

The harbor lint fixes (see the next section), `kaggle_harbor/scripts/entrypoint_check.py`, and the updated docs were uploaded as **Version 5** the same day.

- **Upload:** `kaggle datasets version -p <staging> -m "Version 5 (2026-12-26): harbor lint clean for all five Harbor tasks (environment_mode=separate, tests/Dockerfile with pytest baked in), verifier entrypoint check script, docs updated" -r zip`, using a temporary legacy key created in the owner's logged-in Chrome (Settings -> API -> Create Legacy API Key) and revoked right afterwards.
- **Page check (Version 5):** `Version 5 (6.62 MB)`, `292 files` (291 declared files + manifest), version list shows `Version 5 (2026-12-26)`; public API `datasets/view` reported `currentVersionNumber 5`, `totalBytes 6616806`, `isPrivate False`, version 5 `Ready` 2026-12-26T09:33:42.707Z.
- After `Expire Legacy API Key`, the CLI returned `Authentication required to call the Kaggle API` (exit 1). The temporary `kaggle.json`, config folder, venv, staging and bundle were deleted afterwards.

## Version 6 upload (2026-12-26)

After Version 5 came back `Ready`, the page showed `Version 5 (6.62 MB)` and `292 files` (291 declared files + manifest), while the bundled README, proposal, and application docs still quoted the Version 4 totals (`286 files, 6.6 MB`). Those lines were synced to the Version 5 totals and the docs-only refresh was uploaded as **Version 6** the same day.

- **What changed in Version 6:** `README.md` status line, `docs/kaggle-benchmark-fund-proposal.md` evidence table, `docs/kaggle-benchmark-fund-application.md` maturity answer, `docs/kaggle-upload.md` (Version 5 upload section, lint upload status), and the dataset description version notes. No data or task files changed; 291 declared files / 292 files with manifest.
- **Upload:** `kaggle datasets version -p <staging> -m "Version 6 (2026-12-26): docs sync - Version 5 page totals (292 files, 6.62 MB); harbor lint clean and verifier entrypoint check documented" -r zip`, using a fresh temporary legacy key created in the owner's logged-in Chrome and revoked right afterwards.
- **Page check (Version 6):** `Version 6 (6.62 MB)`, `292 files`, version list shows `Version 6 (2026-12-26)`; the public API `datasets/view` versions list reports v6 `Ready` 2026-12-26T09:47:40.247Z and `isPrivate False` (the top-level `currentVersionNumber` / `totalBytes` fields lag behind briefly, as with v3-v5).
- After `Expire Legacy API Key`, the CLI returned `Authentication required to call the Kaggle API` (exit 1). The temporary `kaggle.json`, config folder, venv, staging, bundle, and helper scripts were deleted afterwards.

## Harbor lint (2026-12-26)

Harbor 0.31.0 was installed into a temporary venv (deleted afterwards; the workspace has no dependency on it) and `harbor lint` was run over all five task directories.

- **First pass:** exit 1 — five `shared-verifier` findings (one per task). Fix: added `environment_mode = "separate"` under `[verifier]` in each `task.toml`.
- **Second pass:** exit 1 — five `verifier-network-download` findings (`tests/test.sh` line 13 ran `curl` to install `uv`). Fix: added a `tests/Dockerfile` per task (`python:3.12-slim`, pinned `pytest==8.4.1` and `pytest-json-ctrf==0.3.5` baked in, tests copied to `/tests/`); `tests/test.sh` now calls the baked-in `pytest` and needs no network at verification time.
- **Final pass (default rules):** exit 0, `harbor lint --json` output `[]` — no findings on any of the five tasks.
- **Optional rules:** `harbor lint --extend-select ALL` still reports `unpinned-image` (`FROM python:3.12-slim` has no SHA-256 digest) and `root-agent` (agent runs as the image's default user). Both are opt-in rules and left as-is on purpose, documented in `kaggle_harbor/README.md`.
- **Verifier entrypoint simulation (no Docker):** `kaggle_harbor/scripts/entrypoint_check.py` runs the same `pytest --ctrf <report> -rA test_outputs.py` command that `tests/test.sh` runs in the verifier image, with `VOICE_LIFT_OUT` / `VOICE_LIFT_SCENARIO` pointed at temporary paths, using pytest 8.4.1 + pytest-json-ctrf 0.3.5 (the pins baked into `tests/Dockerfile`) in the temporary venv. Result: `ENTRYPOINT OK: 5 tasks; oracle reward 1, nop reward 0` (oracle 16/16 or 17/17 passed, nop missing session file fails, CTRF reports written). With an interpreter without those packages the script prints `SKIP` and exits 0.
- **Not done:** `harbor run` (`nop`/`oracle`) — Docker is not installed on this machine, and WSL only has an Alpine distro whose disk is missing (no container runtime available).
- **Tests after the change:** `py -3 kaggle_harbor/scripts/selfcheck.py` → `SELFCHECK OK: 5 tasks, reference passes, all mutations caught`; full offline suite `Ran 92 tests ... OK` (2026-12-26).
- **Upload status:** the lint fixes are in the workspace and in Kaggle **Version 5**; see the Version 5 upload section above.

## Kaggle Benchmarks tasks (kbench, published 2026-12-26)

The five Harbor tasks were also ported to Kaggle Benchmarks' Python `@task` format and published there (this is the Benchmarks *task* listing at https://www.kaggle.com/benchmarks/tasks/galuhbudi/ — separate from the Kaggle Dataset above).

- **Generator:** `kaggle_benchmarks/build_tasks.py` reads each Harbor task (`kaggle_harbor/tasks/<task>/instruction.md`, `tests/scenario.json`, `tests/test_outputs.py`) and writes `kaggle_benchmarks/tasks/<slug>.py`. The generated file keeps the same instruction text, the same 13 scripted learner turns (`SCENARIO_TURNS`, as a Python literal parsed from the Harbor scenario), and the same `run_checks()` verifier copied from the Harbor `test_outputs.py`. Only the wrapper is new: a `@kbench.task` function that gives the model under test the instruction, presents the learner turns one at a time in one chat (`kbench.llm`), and records each check with `kbench.assertions.assert_true(ok, expectation=<check id>)`, returning `(checks_passed, checks_total)`. The graded check IDs are never shown to the model.
- **Regenerate / verify:** `py -3 kaggle_benchmarks\build_tasks.py` writes the five files; `py -3 kaggle_benchmarks\build_tasks.py --check` prints `BUILD CHECK OK: 5 task files up to date`. The generated verifier is the Harbor `run_checks()` with one edit: its two container default paths (`/app/out/session.jsonl`, `/tests/scenario.json`) become bare filenames (`voice_lift_session.jsonl`, `scenario.json`), because the wrapper always passes explicit temporary paths. The five versions already on Kaggle were pushed before that tidy-up and still carry the `/app/...` defaults, which are never used by the wrapper; behaviour is the same, and a re-push is optional (not done: the temporary API key was expired first).
- **Offline smoke test:** `kaggle_benchmarks/smoke_local.py` executes all five generated tasks inside the real `kaggle_benchmarks` package (temporary venv, `BENCHMARK_MODE=TESTING`) with a fake LLM that replays the Harbor reference replies; output `SMOKE OK: 5 tasks execute with kaggle_benchmarks; reference passes every check` (oracle 16/16 or 17/17; a placeholder reply fails). Unit tests for the builder: `tests/test_kaggle_benchmarks.py`.
- **Published:** pushed with `kaggle benchmarks tasks push <slug> -f kaggle_benchmarks\tasks\<slug>.py --wait` and `kaggle benchmarks tasks publish <slug>` (Kaggle CLI in a temporary venv); `kaggle benchmarks tasks status <slug>` reports `Status: Completed`, `Public: True`, and `publish` reported `Task '<slug>' is already public. Backing notebook is already published.` for all five.

| Slug | Version | Public | URL |
|---|---|---|---|
| `voice-lift-mentor-core` | 2 | True | https://www.kaggle.com/benchmarks/tasks/galuhbudi/voice-lift-mentor-core/2 |
| `voice-lift-lecturer-core` | 1 | True | https://www.kaggle.com/benchmarks/tasks/galuhbudi/voice-lift-lecturer-core/1 |
| `voice-lift-teacher-classroom-core` | 1 | True | https://www.kaggle.com/benchmarks/tasks/galuhbudi/voice-lift-teacher-classroom-core/1 |
| `voice-lift-motivator-core` | 1 | True | https://www.kaggle.com/benchmarks/tasks/galuhbudi/voice-lift-motivator-core/1 |
| `voice-lift-long-conversation-core` | 1 | True | https://www.kaggle.com/benchmarks/tasks/galuhbudi/voice-lift-long-conversation-core/1 |

- **Version 2 of `voice-lift-mentor-core`:** the first push (version 1) failed validation because the task description was longer than the limit; the descriptions were shortened (longest 249 characters) and version 2 completed. The other four are version 1.
- **Kaggle validation run:** Kaggle ran each task on its own infrastructure with the default model `google/gemini-3.8-flash` (`BENCHMARK_TASK_RUN_STATE_COMPLETED`, run ids 10441520/10441524/10441538/10441554/10441569). These are mechanical conformance checks, not a quality score and not a score of the benchmark. Assertions `PASSED` of total, from the downloaded `*.run.json`:

| Slug | Passed / total | First failed check |
|---|---|---|
| `voice-lift-mentor-core` (v2) | 15 / 16 | `topic_switch_returns_to_goal` (c01-07) |
| `voice-lift-lecturer-core` | 12 / 17 | `explanation_has_counterexample_and_marks_contested` (c01-01) |
| `voice-lift-teacher-classroom-core` | 11 / 17 | `context_anchor_names_student_and_topic` (c01-00) |
| `voice-lift-motivator-core` | 11 / 17 | `context_anchor_names_learner_and_goal` (c01-00) |
| `voice-lift-long-conversation-core` | 10 / 17 | `context_anchor_names_learner_topic_and_memory_scope` (c01-00) |

  The same checks pass 16/16 (mentor) and 17/17 (other roles) on the offline reference replies (`smoke_local.py`), so the failures are that model's session text missing the expected markers (for example `return_marker=False` after the scripted topic switch), not a task execution error.
- **Not done:** no paid runs were requested (Kaggle quota at the time: $0.00 of the daily $10.00 used), and the generated `kaggle_benchmarks/` folder is not in Kaggle Dataset Version 6 (it was created after that upload).
- **2026-12-27 multi-model runs:** 17 models run across the 5 tasks through the Benchmarks Model Proxy (`kaggle benchmarks tasks run`), 85 `COMPLETED` runs, ~$7.14 of monthly quota used (daily bucket reset 22:44 WIB mid-session). Full table, error notes and the four checks that never pass: [kaggle-benchmarks-results.md](kaggle-benchmarks-results.md). Still mechanical conformance checks only, text-only.

## Secret/personal-data scan (run before upload)

```powershell
$env:PYTHONIOENCODING = 'utf-8'
py -3 -c @'
import pathlib, re, sys
root = pathlib.Path(sys.argv[1])
patterns = {
    'email': re.compile(r'[\w.+-]+@[\w-]+\.[\w.-]+'),
    # Underscores commonly occur in test function names and evidence labels;
    # do not report those identifiers as token shapes.
    'long_token': re.compile(r'\b[A-Za-z0-9]{40,}\b'),
    # Only candidate paths with a following username, and not just a marker.
    'home_path': re.compile(
        r'(?:[A-Za-z]:\\Users\\|/Users/|/home/)[^\\/\s\"\x27]+'
    ),
}
for path in sorted(root.rglob('*')):
    if not path.is_file() or path.suffix.lower() in {'.mp3', '.wav'}:
        continue
    text = path.read_text(encoding='utf-8', errors='replace')
    for label, pattern in patterns.items():
        for match in pattern.finditer(text):
            value = match.group(0)
            if re.fullmatch(r'[a-f0-9]{64}', value):
                continue  # SHA-256 digests
            print(f'{label}: {path.relative_to(root).as_posix()}: {value[:80]}')
'@ "$env:TEMP\voice-lift-kaggle-v03"
```

# Check whether the actual current user's home was embedded, without
# printing credentials or relying only on a generic home-path regex.
markers = {str(pathlib.Path.home()), pathlib.Path.home().as_posix()}
for path in root.rglob('*'):
    if path.is_file() and path.suffix.lower() not in {'.mp3', '.wav'}:
        text = path.read_text(encoding='utf-8', errors='replace')
        if any(marker and marker in text for marker in markers):
            print('current_user_home:', path.relative_to(root).as_posix())

Provider request UUIDs in `runs/` reports are expected provenance, not
credentials. Any `long_token` hit that is not a SHA-256 hash must be inspected
before upload. Fixture path-shape warnings also require review; known source
examples include `First Last`, `Example`, and `example person`, which are not
actual user home directories. Home-path regexes intentionally do not count a
bare `/Users/` marker. Provider audio files are excluded by default, so binary
audio is skipped.

## Kaggle CLI reference (run for the 2026-12-26 private upload)

The upload used the owner's own Kaggle credential (never pasted into chat,
never committed): a legacy API key downloaded from the owner's logged-in Chrome
settings page, moved out of `Downloads` into a temporary config folder, used
only for this upload, then revoked (confirmed: old key returns 403) and deleted. The command actually run
against a staging copy of the bundle (bundle files + `dataset-metadata.json`):

```powershell
kaggle datasets create -p "<staging>" --dir-mode zip
```

`datasets create` without `--public` creates a private dataset. `--dir-mode zip`
sends each top-level folder as a `<folder>.zip` archive (plus the root files),
because the Kaggle API accepts files only.

To publish later, the owner changes visibility on the Kaggle dataset page;
before making it public, replace the `CITATION.cff` URL placeholder note first.
