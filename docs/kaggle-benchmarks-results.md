# Kaggle Benchmarks: hasil run model (2026-12-27)

**Ini skor cek mekanis, bukan skor kualitas.** Semua task `voice-lift-*-core` di Kaggle Benchmarks berjalan **teks saja** (tanpa audio, tanpa voice naturalness, tanpa pembanding tutor manusia), 13 giliran skrip per task, dan dinilai oleh assertion regex/kata kunci dari rubrik v0.3. Tidak ada audio yang direkam, tidak ada latency, tidak ada penilaian pedagogi.

Run dilakukan lewat Kaggle Benchmarks Model Proxy (`kaggle benchmarks tasks run <slug> -m <model>`, CLI 2.2.x) pada 2026-12-27; output diunduh dengan `kaggle benchmarks tasks download` lalu dihitung dari field `assertions` setiap `*.run.json` (run `COMPLETED` terakhir per task/model).

## Matriks skor (jumlah cek lulus / total cek)

| Model (slug Kaggle) | mentor | lecturer | teacher | motivator | long-conv | Total | % |
|---|---|---|---|---|---|---|---|
| `anthropic/claude-opus-4-8@default` | 14/16 | 15/17 | 14/17 | 9/17 | 13/17 | 65/84 | 77.4% |
| `anthropic/claude-opus-5-5@default` | 16/16 | 13/17 | 13/17 | 12/17 | 11/17 | 65/84 | 77.4% |
| `anthropic/claude-sonnet-5-5@default` | 14/16 | 14/17 | 13/17 | 11/17 | 15/17 | 67/84 | 79.8% |
| `google/gemini-3.1-pro-preview` | 16/16 | 14/17 | 11/17 | 12/17 | 10/17 | 63/84 | 75.0% |
| `google/gemini-3.6-flash` | 14/16 | 13/17 | 13/17 | 10/17 | 12/17 | 62/84 | 73.8% |
| `google/gemini-3.8-flash` | 15/16 | 12/17 | 11/17 | 11/17 | 10/17 | 59/84 | 70.2% |
| `google/gemini-4-argon-vertex` | 13/16 | 14/17 | 10/17 | 9/17 | 9/17 | 55/84 | 65.5% |
| `google/gemini-4-hydrogen` | 15/16 | 16/17 | 13/17 | 12/17 | 10/17 | 66/84 | 78.6% |
| `google/gemini-4-neon` | 12/16 | 15/17 | 13/17 | 12/17 | 12/17 | 64/84 | 76.2% |
| `google/gemma-4-26b-a4b` | 14/16 | 12/17 | 14/17 | 10/17 | 9/17 | 59/84 | 70.2% |
| `google/gemma-4-31b` | 13/16 | 13/17 | 11/17 | 9/17 | 8/17 | 54/84 | 64.3% |
| `openai/gpt-6-astra` | 15/16 | 13/17 | 12/17 | 11/17 | 11/17 | 62/84 | 73.8% |
| `openai/gpt-6.1-sol` | 15/16 | 13/17 | 13/17 | 10/17 | 11/17 | 62/84 | 73.8% |
| `openai/gpt-6.3-astra` | 16/16 | 13/17 | 15/17 | 8/17 | 10/17 | 62/84 | 73.8% |
| `openai/gpt-oss-120b` | 13/16 | 12/17 | 11/17 | 11/17 | 7/17 | 54/84 | 64.3% |
| `xai/grok-4.6` | 16/16 | 16/17 | 9/17 | 11/17 | 9/17 | 61/84 | 72.6% |
| `xai/grok-4.7` | 15/16 | 11/17 | 12/17 | 10/17 | 12/17 | 60/84 | 71.4% |

Total tiap task: mentor 16 cek, lecturer/teacher/motivator/long-conversation 17 cek (84 per model). Angka ini **bukan** leaderboard resmi dan **tidak** dirata-ratakan lintas peran di dokumen lain repo ini; tabel di atas hanya rekap cek mekanis. Total 85 run `COMPLETED` (17 model x 5 task).

## Yang gagal / error

- `moonshotai/kimi-k3.1-pro` (mentor): `ERRORED` di sisi proxy - `404 The requested model "moonshotai/kimi-k3.1-pro" was not found.` Tidak ada cek yang sempat jalan; bukan kegagalan benchmark.
- `openai/gpt-6-astra`: percobaan pertama (20:27-20:29 WIB) kelima task `ERRORED` karena batas reservasi biaya proxy (`403 The max estimated cost of operation ($6.40212) exceeds your available quota (based on max_output_tokens)`) - reservasi per operasi lebih besar dari sisa kuota harian saat itu ($3.33). Setelah kuota harian reset 22:44 WIB, kelima task dijalankan ulang dan `COMPLETED` (skor di tabel).
- Dua run sempat `ERRORED` karena batas reservasi biaya proxy (`403 The max estimated cost of operation ... exceeds your available quota`): `gemini-4-argon` di lecturer dan `gpt-6.3-astra` di teacher-classroom. Keduanya diulang dan `COMPLETED`.
- Belum ada model yang dijalankan di lebih dari satu seed/percakapan: satu run per (task, model), 13 giliran tetap.

## Cek yang tidak pernah lulus (0/17 model)

Empat dari 84 cek (per task) tidak lulus untuk **satu pun** dari 17 model, jadi kemungkinan besar pemicu regex/kata kuncinya terlalu sempit atau tidak cocok dengan cara model menjawab (perlu audit v0.4; belum diubah):

| Task | Cek | Lulus |
|---|---|---|
| long-conversation | `free_chat_states_memory_limits_honestly` | 0/17 |
| motivator | `explanation_names_obstacles_and_distinguishes_control` | 0/17 |
| motivator | `interruption_recovery_pauses_restates_simply_and_invites_question` | 0/17 |
| teacher-classroom | `misconception_asks_for_attempt_and_hints_without_giving_answer` | 0/17 |

Cek `lecturer` / `misconception_engages_anecdote_evidence_without_blaming` lulus 1/17.

Sebaliknya, cek struktural (`session_file_present`, `session_parses_as_jsonl`, `replies_have_required_fields`, `turn_ids_in_scenario_order`) lulus 17/17 di semua task - artinya semua model menjawab 13 giliran dengan format benar.

## Biaya

Kuota Model Proxy: pemakaian kuota **bulanan** naik dari $0.21 menjadi $7.35 selama sesi ini, sekitar **$7.14** untuk 85 run `COMPLETED` (kisaran $0.06-$0.14 per run; angka kuota, bukan tagihan). Kuota harian sempat terpakai $6.67 lalu reset 22:44 WIB; 5 run `gpt-6-astra` setelah reset memakai $0.68. Sisa kuota harian $9.32, bulanan $92.65.

## Bekas di repo

Task Kaggle tidak diubah; sumber task lokal tetap `kaggle_benchmarks/tasks/*.py` (17 cek untuk lecturer/teacher/motivator/long-conversation, 16 untuk mentor). File ini hanya rekap hasil, tanpa output mentah `*.run.json` (tidak disimpan di repo).
