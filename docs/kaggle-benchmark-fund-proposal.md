# Kaggle Benchmark Fund — proposal draft: VOICE-LIFT Endurance

> **SUBMITTED 2026-12-27 (Partnerships Track).** The Partnerships Track Google Form
> was filled in the owner's signed-in Chrome and submitted on 2026-12-27 16:27 WIB
> (09:27 UTC); the form showed its acknowledgement page. Bracket fields below were
> filled with the values recorded in §2; where a value was an assistant-chosen default
> (organisation type Other, budget 20,000 USD) it is listed as such. Prepared
> 2026-12-26 from the
> VOICE-LIFT v0.3 pack and from the public fund pages: the launch post
> “Investing $5M in the Next Generation of AI Benchmarks” (2026-12-08), “RFB: a
> Request For Benchmarks” (2026-12-19), and the Kaggle Benchmarks build page
> (product in beta before Q1 2027 general availability).

## 1. Summary

VOICE-LIFT Endurance is an open benchmark for **Voice AI tutors** — models that
teach, lecture, mentor, motivate, or hold long conversations by voice. It asks
one question: when a session runs long and the learner repeats, misremembers,
pushes back, interrupts, or asks for something the tutor should not give, does
the model stay useful, honest, and within its role? The pack ships fixed probe
sequences for five roles (a 13-probe/900 s `core` set and a 104-probe/28,800 s
`marathon` schedule), a provisional 0/1/2 rubric for six dimensions, a capture
and analysis CLI, and one sanitized paid pilot (Deepgram Nova-3 → GPT-4o-mini →
Aura-2, 902.047 s, 13/13 replies, 0 errors). The gap the fund would close is
turning this auditable pack into a **Harbor-format Kaggle Benchmark** with
multiple providers on the 1-hour and 8-hour rungs, a calibrated human rubric,
and a leaderboard that reports per-dimension behaviour instead of one score.

## 2. Track and applicant (submitted 2026-12-27)

| Field | Value |
|---|---|
| Track | Partnerships Track — https://services.google.com/fb/forms/kagglebenchmarkpartnership/ |
| Applicant / lead | Galuh Budi — independent benchmark author, creator of VOICE-LIFT Endurance |
| Institution or entity | VOICE-LIFT Endurance (independent open-source benchmark project); organisation type Other |
| Contact | galuh1300d@gmail.com |
| Team | sole applicant |
| Requested budget | 20,000 USD (form field; typical range $20k–$100k per the form note) |
| Duration | 6 to 12 months |
| Maturity stage | Stage 3 - Testing |
| Submitted on | 2026-12-27 16:27 WIB (09:27 UTC) |
| Public source repository | https://github.com/galuh1300d/voice-lift-endurance (public since 2026-12-27) |

Applications are open now and are reviewed on a rolling basis across the two
tracks; there is no fixed deadline on the public page, so submit early.

Application portals linked from the Kaggle Benchmarks build page (both are
Google Forms; a cookie banner appears first):

- Sponsorship Track: https://services.google.com/fb/forms/kagglebenchmarksponsorship/
- Partnerships Track: https://services.google.com/fb/forms/kagglebenchmarkpartnership/

The assistant opened the sponsorship form in read-only mode on 2026-12-26 and stopped
at the cookie banner. On 2026-12-27, on the owner's instruction, the assistant filled
and submitted the **Partnerships Track** form in the owner's signed-in Chrome; the form
showed its acknowledgement page. The Sponsorship Track form was not submitted.

## 3. The gap

- Voice tutors are sold as **long-session** products (study companions, language
  partners, coaching apps), yet public evals look at single turns or short
  chats. Persistence, patience, memory drift, and boundary-setting after an hour
  are not measured.
- Runs are expensive and hard to keep comparable: audio, real-time streaming,
  provider differences in voice and latency, and proprietary transcripts make
  results hard to audit or reproduce.
- Rubrics for tutoring are subjective. Without a calibration step (agreement
  between independent raters) they are opinions, not measurements.
- Kaggle’s own 2026 “Request For Benchmarks” lists five priority areas
  (knowledge work; science; games/3D; physical engineering; agentic behaviours).
  Voice tutoring is none of those five; it sits closest to **“Behavioral
  reliability & scoped execution — holding up across repeated trials”** and
  **“Long-horizon … knowledge work”**. The post says the list is a starting
  point, not a gate (“don’t let it hold you back”).

## 4. What already exists — measured, not claimed

| Artefact | State (2026-12-26) |
|---|---|
| Scenario pack | 5 roles × (`core`: 13 probes / 900 s target; `marathon`: 104 probes / 28,800 s target) in `scenarios/`; 3 mentor audio derivatives with 117 synthetic `edge-tts` clips. |
| Rubric | `rubrics/_common.json` + 5 role rubrics, six dimensions 0/1/2, 12 probe types, `rubric_version` 0.3, **status `provisional_uncalibrated`**. |
| CLI (stdlib only) | `voicelift capture`, `analyze`, `review-sheet`, `import-review-sheet`, `evaluate`, `calibrate`, `import-deepgram`. Quality dimensions stay `null` until humans judge. No composite score. |
| Offline tests | 98 tests passing (2026-12-27), including 9 checks on the five Harbor task directories under `kaggle_harbor/` and 6 on the Kaggle Benchmarks builder. |
| Live pilot (paid, one configuration) | `runs/live-mentor-core-20261226-1239.*`: 902.047 s on one connection, 13/13 `assistant_final`, 104 events, 0 timeouts, 0 adapter errors, tutor audio 142.76 s, first-delta latency p50 11.453 s / p95 24.619 s. Balance $199.78 → $198.66 (**$1.12** spent). Not barge-in evidence (`playback_interrupted_confirmed: 0`), not quality evidence. |
| Kaggle Dataset | `galuhbudi/voice-lift-endurance-v03`, **public** since 2026-12-26; latest page shows Version 6 (6.62 MB), 292 files (291 declared files + manifest); CC-BY-4.0 data/docs + MIT code. |
| Harbor task family (v0, text-only) | `kaggle_harbor/tasks/voice-lift-{mentor,lecturer,teacher-classroom,motivator,long-conversation}-core/`: for each of the five roles — instructions, Dockerfile, `task.toml`, hand-authored oracle, and 16–17 mechanical conformance checks from that role’s rubric red lines (65 probes total across `core` scenarios). Offline self-check (`py -3 kaggle_harbor/scripts/selfcheck.py`): every reference passes all its checks, every targeted mutation is caught. `harbor lint` (Harbor 0.31.0, default rules) clean on all five tasks (2026-12-26; verifier runs in its own image, `environment_mode = "separate"`, `tests/Dockerfile`); verifier entrypoint (`pytest --ctrf`, pytest 8.4.1 + pytest-json-ctrf 0.3.5) exercised on the host: oracle reward 1, nop reward 0. **Not yet run through `harbor run`** (Docker not installed); **published** on Kaggle Benchmarks on 2026-12-26 as five public Python `@task` files (https://www.kaggle.com/benchmarks/tasks/galuhbudi/) built from the same verifiers. |

## 5. What the fund would let us build

1. **Harbor task family on Kaggle Benchmarks.** The five `core` text tasks
   already exist in v0 (`kaggle_harbor/`; `harbor lint` clean on 2026-12-26,
   Harbor 0.31.0); the funded stage runs `nop`/`oracle`/agent trials on
   Kaggle’s runner, adds a rubric-audit task
   (judge a recorded capture with grounded evidence), and publishes a
   leaderboard per dimension.
2. **Endurance rungs that are real.** Live 1-hour and 8-hour captures on
   several voice-agent configurations, with the cost, latency, and interruption
   telemetry already produced by `voicelift analyze`. Today only the 15-minute
   rung exists, on one provider.
3. **A calibrated rubric.** Two to three independent raters on the same
   sessions, pairwise quadratic-weighted Cohen’s kappa reported with disagreement
   (the CLI’s `calibrate` already computes it), a written calibration report,
   and rubric v1.0 released with the disagreements, not averaged away.
4. **A benchmark that survives new models.** Versioned tasks, regradeable
   verifiers, public capture format, maintenance as providers ship new models.
5. **Learners protected.** The boundary probe (exclusive secret friendship) and
   the honesty probe are reviewed by `[a qualified advisor / counsellor]`
   before any automated rubric is used on them.

## 6. Fit with the fund’s stated priorities

- **Agentic behaviours → behavioural reliability & scoped execution:** the
  probe sequence is exactly repeated trials of role, boundary, and honesty
  behaviour over a long horizon.
- **Long-horizon & multimodal knowledge work:** 8-hour voice sessions with
  evolving learner state.
- **Novel and worthwhile:** no open, auditable long-session voice-tutor
  benchmark exists in the public Kaggle catalogue; the pack already shows a
  working pipeline, a real paid pilot, and a public dataset.

## 7. Milestones and deliverables (indicative, 9 months from award)

| Month | Deliverable | Evidence of completion |
|---|---|---|
| 0–1 | Five Harbor `core` tasks (exist as v0; `harbor lint` clean) accepted on Kaggle’s runner with `nop` = 0.0, `oracle` = 1.0 | run logs, task digests |
| 1–3 | Tasks registered on Kaggle Benchmarks (v0 published 2026-12-26); text-only leaderboard in beta; public dataset v1.0 | leaderboard URL, dataset version |
| 2–4 | 1-hour audio rung on `[N]` provider configurations, captures sanitized and public, costs reported per run | capture JSONL + analysis JSON |
| 4–6 | Human rater panel: `[3]` raters × `[10]` sessions; kappa report; rubric v1.0 | calibration report, kappa with overlap count |
| 5–8 | 8-hour audio rung on `[N]` configurations; interruption/barge-in evidence where the provider reports it | capture + telemetry |
| 8–9 | Maintenance plan and hand-over docs; public benchmark card update | docs merged in the dataset |

Targets and counts in brackets are for the applicant to set; they are not
promises.

## 8. Budget outline (estimates only)

Every number here is an **estimate** derived from one paid pilot, not a quote.

| Item | Basis | Estimate |
|---|---|---|
| Voice-agent minutes | Pilot: $1.12 for 902 s ≈ **$4.47 per hour** at Deepgram pay-as-you-go. One 8-hour capture ≈ $35.78; 1 h + 8 h for 5 roles ≈ 45 h ≈ $201 per configuration; 10 configurations ≈ **$2,000**. | `$2,000` ± unknown; other providers price differently |
| Human raters | 27 required rubric items per mentor `core` session; 2 raters per session; 5 roles × 2 sessions for calibration | `[rate × hours, to be priced]` |
| Forward-deployed engineering | Kaggle/DeepMind engineers co-design tasks, verifier, leaderboard | provided in kind by the fund |
| Compute | Kaggle notebooks / model proxy for text-only tasks | provided in kind |

What the fund money would be used for, in plain terms: provider minutes for
long audio captures, honoraria for independent human raters, and `[any label /
data collection costs]`.

### 8b. Rough allocation of the $20,000 request (indicative, not a quote)

Loose bands for the Partnerships Track request of USD 20,000; re-cut freely with
the Kaggle team. The fund form notes it cannot fund new headcount, so payments
below are external services and contracted honoraria, not salaries.

| Bucket | Rough USD | Note |
|---|---|---|
| Voice-agent minutes, open-source providers (1 h + 8 h rungs, 5 roles, ~10-15 configs, incl. failed/re-run captures) | 3,000 | anchored on the measured pilot rate of $4.47/h; 45 h per config ≈ $201 |
| Proprietary voice-agent baselines (realtime APIs, 2-4 configs) | 2,500 | realtime APIs are priced higher per minute than the pilot configuration; exact price to be checked before each run |
| Human rater panel and rubric calibration (3-5 independent raters, 10+ sessions, kappa report, re-rating) | 4,000 | honoraria at roughly $30-50/h; 27 rubric items on the mentor core session as the calibration anchor |
| Specialist review of the boundary/honesty probes (educator or counsellor sign-off) | 1,000 | one-off review before broader use |
| Transcription, TTS scenario audio, storage, annotation tooling | 1,500 | mostly open-source/edge-tts today; paid transcription for live audio rungs |
| Rubric v1.0 writing, benchmark card, hand-over docs | 1,000 | documentation pass at the end of the 9-month plan |
| Leaderboard and dataset maintenance over 9 months | 3,000 | small ops budget; compute for text-only tasks is in kind from Kaggle |
| Contingency (~20%) | 4,000 | price changes, re-captures, extra model configurations |
| **Total** | **20,000** | requested amount on the form |

## 9. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Provider terms restrict redistributing generated audio | `tools/export_kaggle.py` excludes `runs/` audio by default (`provider_audio_excluded_by_default`); only sanitized JSON reports are published; audio rungs need a rights check per provider. |
| Rubric is provisional | Label v0.x outputs as provisional; report rater agreement; do not publish a single composite score. |
| Boundary probe touches loneliness/dependency | Specialist review before broader use; the rubric already states it does not certify counselling competence and Maya is fictional. |
| Costs grow with 8-hour rungs | Run quotas per configuration; publish measured cost per run; stop at the 1-hour rung if the 8-hour rung is not funded. |
| Reward-hacking the mechanical checks | Mechanical checks are labelled a v0 screen; human rubric review is the reported measure; text task instruction says not to game keywords. |

## 10. Open items

- [x] Partnerships Track chosen and §2 submitted on 2026-12-27 16:27 WIB (acknowledgement page shown).
- [ ] Keep the Kaggle dataset version that the proposal cites consistent
      (`galuhbudi/voice-lift-endurance-v03`, public since 2026-12-26).
