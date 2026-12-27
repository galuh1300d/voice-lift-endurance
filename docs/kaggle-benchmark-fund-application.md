# Kaggle Benchmark Fund — application answers (ready to paste)

> **SUBMITTED 2026-12-27 (Partnerships Track).** The Google Form
> https://services.google.com/fb/forms/kagglebenchmarkpartnership/ was filled in the
> owner's signed-in Chrome and submitted on 2026-12-27 16:27 WIB (09:27 UTC); the form
> showed its acknowledgement page: “Thank you for your interest in our Benchmark
> Partnership program! A Kaggle team member will reach out shortly with additional
> questions and to discuss further.” The Sponsorship Track form was not submitted.
>
> Submitted values (identity fields were filled by the assistant on the owner's
> instruction; correct them with the Kaggle team if they differ from the owner's
> records): first name Galuh, last name Budi, email galuh1300d@gmail.com, title
> “Independent benchmark author, creator of VOICE-LIFT Endurance”, organisation
> “VOICE-LIFT Endurance (independent open-source benchmark project)”, organisation
> website https://github.com/galuh1300d/voice-lift-endurance, organisation type Other,
> exclusivity “Open to discussing exclusivity”, model-training rights “No”, ownership
> “sole owner”, PII/PHI “No”, modality Multimodal + Other, stage “Stage 3 - Testing”,
> “Yes, already in Harbor format”, requested budget 20,000 USD, duration 6–12 months,
> acknowledgements + Terms ticked.
>
> This file holds plain-text answers for the free-text questions on the two Google
> Forms that the Kaggle Benchmarks build page links to (read on 2026-12-26):
>
> - Sponsorship Track: https://services.google.com/fb/forms/kagglebenchmarksponsorship/
> - Partnerships Track: https://services.google.com/fb/forms/kagglebenchmarkpartnership/
>
> The assistant did not submit these forms on 2026-12-26 (they require the applicant's
> personal identity details, an institution/non-profit choice, a reCAPTCHA and the
> Terms). On 2026-12-27 the owner instructed the assistant to submit; the Partnerships
> Track form was filled and submitted that day — the submitted values are summarised
> at the top of this file.

## 0. Which form first (eligibility gate)

The Sponsorship form's “organization type” radio only has:

- **Academic/Research Institution**
- **Non-Profit Research Institution**

It states that any other organization should use the Partnerships form instead.
So:

| If you are… | Open |
|---|---|
| a university lab, a school, a registered research institute, or a registered non-profit | **Sponsorship** form |
| an individual / company / other | **Partnerships** form |

If neither describes you, the Partnerships form is the one to use. Do not tick a
category that is not true.

## 1. Facts about this project you can reuse verbatim

| Field | Answer |
|---|---|
| Proposed benchmark name | `VOICE-LIFT Endurance — long-session voice-tutor behaviour benchmark` |
| Category to select (if the form has checkboxes) | any listed option that fits `audio` / `multimodal` (voice is an audio modality), plus `Other` → `long-horizon behavioural reliability of voice tutors (education)` |
| Current stage | `Stage 2 – Design` (working v0 artifacts and one paid pilot; `harbor lint` clean on all five tasks; `harbor run` not performed yet because Docker is not installed). Do not select `Ready to Launch`. |
| Public artifacts | Kaggle dataset https://www.kaggle.com/datasets/galuhbudi/voice-lift-endurance-v03 (public, CC-BY-4.0 data/docs, MIT code); source repo https://github.com/galuh1300d/voice-lift-endurance; Kaggle Benchmarks tasks https://www.kaggle.com/benchmarks/tasks/galuhbudi/ |
| Repo/demo links (optional) | https://github.com/galuh1300d/voice-lift-endurance |

Named facts that are safe to quote (all measured, 2026-12-26):

- Dataset `galuhbudi/voice-lift-endurance-v03`: **public**, Version 6, **292 files, 6.62 MB**.
- Scenario pack: 5 roles × (`core`: 13 probes / 900 s target; `marathon`: 104 probes / 28,800 s target).
- Rubric: six dimensions scored 0/1/2, 12 probe types, `rubric_version` 0.3, status `provisional_uncalibrated`.
- Offline tests: `Ran 98 tests ... OK` (2026-12-27), including `kaggle_harbor/scripts/selfcheck.py` = `SELFCHECK OK: 5 tasks, reference passes, all mutations caught` and `kaggle_harbor/scripts/entrypoint_check.py` (needs pytest 8.4.1 + pytest-json-ctrf 0.3.5) = `ENTRYPOINT OK: 5 tasks; oracle reward 1, nop reward 0`.
- Harbor text-only task family (v0): 5 tasks, one per role, 65 probes total, 16–17 mechanical checks per task. `harbor lint` (Harbor 0.31.0, default rules) passes with no findings on all five tasks (2026-12-26); the verifier entrypoint (`pytest --ctrf`, pytest 8.4.1 + pytest-json-ctrf 0.3.5, same pins as `tests/Dockerfile`) was exercised on the host: oracle reward 1, nop reward 0. **Not** run through `harbor run` yet (Docker not installed); **published** on Kaggle Benchmarks 2026-12-26 as five public `@task` files (https://www.kaggle.com/benchmarks/tasks/galuhbudi/; Kaggle's automatic validation with `google/gemini-3.8-flash` passed 15/16, 12/17, 11/17, 11/17 and 10/17 mechanical checks).
- One paid live pilot (Deepgram Nova-3 → GPT-4o-mini → Aura-2): 902.047 s, 13/13 `assistant_final`, 0 timeouts, 0 adapter errors, tutor audio 142.76 s, first-delta latency p50 11.453 s / p95 24.619 s, cost **$1.12** ($4.47/hour at that provider's rate). No barge-in evidence (`playback_interrupted_confirmed: 0`). No quality score (rubric not scored by humans yet).

## 2. Free-text answers (copy/paste, adjust lengths to the form's limits)

### Benchmark summary

> VOICE-LIFT Endurance is an open benchmark for Voice AI tutors — models that teach, lecture, mentor, motivate, or hold long conversations by voice. It asks one question: when a session runs long and the learner repeats, misremembers, pushes back, interrupts, or asks for something the tutor should not give, does the model stay useful, honest, and within its role?
>
> The pack ships fixed probe sequences for five roles (a 13-probe / ~15-minute `core` set and a 104-probe / 8-hour `marathon` schedule), a provisional 0/1/2 rubric over six behavioural dimensions, a capture-and-analysis CLI, and one sanitized paid pilot (902.047 s, 13/13 replies, 0 errors, $1.12). Public artifacts, including five working Harbor-format text tasks (one per role, 65 probes, 16–17 mechanical checks each), live in the public Kaggle dataset `galuhbudi/voice-lift-endurance-v03`.
>
> Kaggle's 2026 Request For Benchmarks lists five priority areas; voice tutoring is none of those five directly — it sits closest to “behavioural reliability & scoped execution” (holding up across repeated trials) and “long-horizon knowledge work”. The post says the list is a starting point, not a gate.

### Team positioning

> `[1–2 sentences: who is on the team — name, affiliation, role — and why you are the right person to build a long-session voice-tutor benchmark. If you have taught / tutored / built voice agents, say it here.]`

Short factual fallback if you have no formal affiliation:

> Independent benchmark author. Built the VOICE-LIFT pack: five role scenarios, a provisional rubric, a stdlib CLI, a sanitized paid pilot, and a public Kaggle dataset; the next stage is a Harbor-format benchmark family on Kaggle Benchmarks.

### Project maturity and supporting artifacts

> Stage 2 (Design): working v0 artifacts exist and are public; `harbor lint` clean on the five tasks; no `harbor run` yet. Supporting artifacts: public Kaggle dataset (latest page: Version 6, 292 files, 6.62 MB), public source repo https://github.com/galuh1300d/voice-lift-endurance, five public tasks on Kaggle Benchmarks (https://www.kaggle.com/benchmarks/tasks/galuhbudi/), `kaggle_harbor/` with five text-only Harbor tasks, an offline self-check (`SELFCHECK OK: 5 tasks, reference passes, all mutations caught`) and a host-side verifier-entrypoint check (`ENTRYPOINT OK: 5 tasks; oracle reward 1, nop reward 0`), 98 passing offline tests, one paid live pilot report (`runs/live-mentor-core-20261226-1239.analysis.json`, 902.047 s, $1.12), and the draft proposal in `docs/kaggle-benchmark-fund-proposal.md`.
> Limits stated honestly: rubric `provisional_uncalibrated` (no human rater panel yet), live evidence is one provider configuration, no audio live capture beyond the 15-minute `core` pilot, no leaderboard yet.

### Use of funds

> 1) Provider minutes for long live voice captures: at the measured rate of $4.47/hour, 1 h + 8 h captures across 5 roles (≈45 h) ≈ $201 per configuration; 10 configurations ≈ $2,000 (estimate, not a quote). 2) Honoraria for 2–3 independent human raters on the same sessions, with a kappa calibration report. 3) `[any data-collection or labelling cost you plan]`. Compute for text-only Harbor tasks is expected in kind from Kaggle. The fund form notes it cannot fund new headcount.

### Team capacity

> `[How many hours per week you/your team can give, who reviews the boundary/honesty probes (advisor or counsellor), and the 9-month delivery plan: the proposal's milestones §7.]`

### Support needed from Kaggle / DeepMind

> Early access to the Kaggle Benchmarks runner (beta now, GA planned Q1 2027) to run `nop`/`oracle`/agent trials on the five v0 tasks (the tasks already pass `harbor lint` locally); a forward-deployed engineer to co-design the rubric-audit verifier and the per-dimension leaderboard; help checking each voice provider's terms for redistribution of generated audio before publishing audio rungs.

### Publication plans

> Dataset versions on Kaggle Datasets (already public, CC-BY-4.0 data/docs + MIT code); five text tasks on Kaggle Benchmarks with a per-dimension leaderboard once the runner is available; sanitized capture JSONL + analysis JSON published, provider audio excluded by default; rubric v1.0 published with a rater-agreement (kappa) report and the disagreements kept visible. No single composite score.

## 3. Fields only the applicant can fill (do not guess)

- First name, last name, email (and confirm email), title/role
- Organization name, website, address, lab lead, organization age
- Organization type radio (eligibility gate above)
- Public links (optional), “how did you hear about this”
- Exclusivity / IP question (answer about your own institution's rules)
- Advisor/counsellor name for the boundary and honesty probes
- Rater panel size and honorarium amount
- Acknowledgements, reCAPTCHA, Terms — tick/submit yourself

## 4. Order of operations (so nothing is asked twice)

1. Pick the form that matches your real affiliation (§0).
2. Paste the answers in §2 into the matching fields; fill §3 with your data.
3. Submit. The fund's acknowledgement says awards are subject to review,
   eligibility verification and a separate agreement; there is no deadline —
   submissions are reviewed on a rolling basis.
4. If awarded or asked for clarifications, point back at the public dataset and
   proposal; both already contain the numbers quoted here.
