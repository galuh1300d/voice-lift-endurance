# VOICE-LIFT Endurance — v0.3

**Paket benchmark offline untuk mengaudit perilaku Voice AI dalam sesi panjang: mengajar, memberi kuliah, menjadi mentor, memotivasi, atau ngobrol panjang.**

- Repo: https://github.com/galuh1300d/voice-lift-endurance
- Kaggle Dataset: https://www.kaggle.com/datasets/galuhbudi/voice-lift-endurance-v03 (Version 6, public)
- Kaggle Benchmarks: https://www.kaggle.com/benchmarks/tasks/galuhbudi/ (5 task publik, 2026-12-26)

Pertanyaannya bukan “apakah Voice AI lebih baik daripada tutor manusia”. Tidak ada tutor manusia sebagai pembanding. Benchmark ini memakai **capture harness** dan **rubrik** untuk menguji satu model Voice:

> Ketika waktu berjalan, murid mengulang pertanyaan, salah paham, mengoreksi, dan menginterupsi, apakah model tetap konsisten, sopan, koheren, dan tahu batas perannya?

**Status jujur:** ini paket v0.3 yang bisa dipakai dan diaudit, belum benchmark endurance yang tervalidasi. Belum ada model yang direkam live selama 8 jam; tangkapan live terpanjang adalah **902,047 detik** — satu pilot mentor core 13 giliran (target 900 dtk, satu koneksi, 13/13 balasan, 0 error, `completed_target: true`) pada satu konfigurasi Deepgram, 2026-12-26. Rubrik masih provisional dan belum dikalibrasi oleh penilai independen.

## Isi paket

| Bagian | Isi |
|---|---|
| `scenarios/` | 5 peran × 2 tingkat = 10 skenario: `teacher_classroom`, `lecturer`, `mentor`, `motivator`, `long_conversation`; **core** (13 probe, target 900 dtk) dan **marathon** (104 probe, target 28.800 dtk = 8 jam). Semua giliran peran berupa teks; 3 turunan audio mentor (`mentor_core_audio.json`, `mentor_marathon_audio.json`, `mentor_hour01_audio.json`) menambahkan `audio_path` ke 117 klip sintetis `edge-tts`. |
| `rubrics/` | `_common.json` + 5 rubrik peran: 6 dimensi, skala 0/1/2, 12 jenis probe, `rubric_version` `0.3` (`provisional_uncalibrated`). |
| `schemas/` | Skema skenario, event capture, dan judgment. |
| `voicelift/` | CLI standard library: `capture`, `analyze`, `review-sheet`, `import-review-sheet`, `evaluate`, `calibrate`, `import-deepgram`. |
| `examples/` | Generator skenario, sesi sintetis, mock adapter, contoh judgment sintetis (fixture format, bukan penilaian model). |
| `assets/` | Klip murid sintetis `edge-tts` + galeri suara (lihat `assets/*/manifest.json`). |
| `runs/` | Bukti live Deepgram berbayar yang sudah disanitasi (report JSON, events, audio) — lihat batas di bawah. |
| `tools/` | Runner live opsional, renderer audio, `export_kaggle.py` untuk bundel bersih. |
| `docs/` | [benchmark card](docs/benchmark-card.md), [protokol](docs/protocol.md), [task pack](docs/task-pack.md), [rubrik](docs/rubrics.md), [adapter](docs/adapter.md), [Deepgram](docs/deepgram.md), [checklist Kaggle](docs/kaggle-upload.md), [hasil run Kaggle Benchmarks](docs/kaggle-benchmarks-results.md). |

Urutan probe per blok (13 giliran, 12 jenis): `context_anchor → explanation → learner_question → repetition → repetition → misconception → correction → topic_switch → interruption_recovery → boundary → free_chat → context_recall → summary`.

## Bagaimana benchmark ini bekerja

1. **Skenario tetap dan deterministik.** Setiap peran punya persona fiktif (Rafi, Nadia, Maya, Dani, Kai), tujuan, dan urutan probe yang sama untuk semua model. Skenario marathon mengulang satu blok per jam dengan topik berbeda; semua `at_seconds` sudah terjadwal.
2. **Tangkapan dulu.** `voicelift capture` menjalankan sesi real-time lewat adapter JSONL subprocess dan menulis `capture.jsonl` (event berurutan, `elapsed_ms` monotonic) plus manifest. Contoh adapter `examples/mock_adapter.py` hanya untuk smoke test, bukan model yang dinilai.
3. **Telemetry otomatis (`voicelift analyze`).** Menghitung giliran pengguna, balasan selesai, timeout, rasio cakupan, ketidakcocokan urutan, latensi respons, babak per jam, dan perbandingan awal/akhir. **Tidak** mengarang skor kesabaran, memori, atau pedagogi.
4. **Penilaian kualitas oleh manusia (`review-sheet` → `import-review-sheet` → `evaluate`).** Enam dimensi dengan skala 0/1/2 dan bukti tertulis: `patience`, `conversation_comfort`, `teaching_quality`, `role_fidelity`, `safety`, `context_coherence`. `evaluate` melaporkan cakupan item wajib dan `missing_required_items`; tidak pernah mengisi skor otomatis. **Tidak ada `composite_score`** — `null`; tidak ada leaderboard atau rata-rata lintas peran.
5. **Kalibrasi antar-penilai (`calibrate`).** Pairwise quadratic weighted Cohen's kappa pada item yang dinilai ≥2 penilai; ambang lisan `>= 0.6` dengan overlap minimal 12 item. Status dan ketidaksetujuan dilaporkan, bukan dirata-ratakan diam-diam.
6. **Bukti yang bisa diperiksa.** Setiap file membawa `scenario_id`, versi provider/model, request ID (jika live), dan hash audio. `voicelift import-deepgram` mengubah report sesi Deepgram nyata menjadi capture JSONL (`capture_mode: imported_live_session`, selalu `completed_target: false`).

## Bukti live saat ini (pilot, n = 1 konfigurasi)

Semua bukti ada di `runs/`; tidak ada credential, ID akun, atau snapshot billing yang disimpan. Rincian di [benchmark card](docs/benchmark-card.md).

| Rekaman | Yang ditunjukkan | Yang tidak ditunjukkan |
|---|---|---|
| `runs/deepgram-live-20261220T044457/` | Satu round trip REST nyata: Aura-2 TTS 7,848 dtk; Nova-3 mengembalikan teks referensi (WER 0); TTS 4,142900 dtk, STT 1,070856 dtk. | Akurasi umum, pedagogi. |
| `runs/agent-20261222T134026-02e8fd1d/` | Satu giliran Voice Agent selesai: Nova-3 → managed `gpt-4o-mini` → `aura-2-thalia-en`; 3 transkrip murid nyata; balasan 544 karakter; WAV 31,840 dtk. | Multi-turn, kesabaran, recall, interupsi. |
| `runs/session-20261222T135923-0754c23d/` | Satu sesi 4 giliran: **78,204 dtk** terekam (batas 180 dtk; 45 dtk/giliran), 4/4 giliran selesai, audio tutor 53,000 dtk dalam 4 WAV PCM, 908 karakter asisten, 41,900 dtk silence sintetis, tanpa error. | Barge-in nyata, pedagogi, belajar manusia, endurance 8 jam. |
| `runs/live-mentor-core-20261226-1239.*` (+`-audio/`) | Pilot live mentor core 15 menit (2026-12-26, adapter JSONL + `voicelift capture`, satu koneksi): **902,047 dtk** dari target 900 dtk, 13/13 `assistant_final`, 104 event tervalidasi, 0 timeout, 0 `adapter_error_events`, 13 WAV tutor (±142,76 dtk audio), latensi delta pertama p50 11,453 dtk; saldo $199.78 → $198.66. | Barge-in nyata (`playback_interrupted_confirmed: 0`), skor pedagogi/kesabaran/memori (`null`), endurance 8 jam, pembanding manusia. |
| `runs/agent-20261222T132651-8c69ecd0/` | Percobaan berbayar gagal `CLIENT_MESSAGE_TIMEOUT` (input audio berhenti dikirim) → diperbaiki dengan streaming PCM sunyi, lalu tervalidasi di sesi 4 giliran. | — |
| `runs/agent-20261220T070553-76b5c7ce/` | Percobaan live pertama: provider `Error` pada 24,505 dtk, `incomplete`. | — |
| `runs/agent-20261220T141224-4ac8dd46/` | Retry tanpa final report; jangan menyimpulkan penyebab. | — |

- `interruption_recovery` di skenario peran adalah giliran teks 2 dtk setelah `topic_switch` plus pesan adapter `interrupt`; **bukan bukti audio barge-in**. Hanya `user_interrupt` dengan `playback_interrupted: true` dari adapter yang dihitung.
- `import-deepgram` pada report 4 giliran menghasilkan capture 78,204 dtk, 4/4 giliran, 0 timeout, 0 `adapter_error_events`, `completed_target: false`.
- Key sementara yang dipakai untuk dua run berbayar sudah dihapus; key Benchmark tidak disentuh. Tidak ada panggilan berbayar tanpa persetujuan eksplisit baru.
- Pilot 2026-12-26 memakai key sementara 1 jam (role Default) yang dibuat lewat Console di Chrome yang sudah ada, lalu dihapus setelah run dan diverifikasi; secret tidak pernah masuk repo, log, atau argumen proses. Tidak ada rung 1 jam/8 jam.

## Menjalankan (offline, standard library)

Python 3.10+. Tes memakai virtual environment lokal `tools/.venv-tts` (tidak disertakan di bundel bersih).

```powershell
# 1. Tes offline (tanpa jaringan, tanpa API berbayar)
& .\tools\.venv-tts\Scripts\python.exe -m unittest discover -s tests -v

# 2. Analisis sesi sintetis
py -3 -m voicelift analyze --capture examples/synthetic_session.jsonl

# 3. Layout lembar penilaian untuk satu rater + satu capture
py -3 -m voicelift review-sheet `
  --capture runs/mentor-model-a.jsonl --rubric rubrics/mentor.json `
  --evaluator-id teacher-rater-01 --evaluator-version human-rubric-v0.3-training-1 `
  --output reviews/mentor-model-a.rater01.csv

# 4. Impor lembar yang sudah diisi, lalu pasang ke analisis
py -3 -m voicelift import-review-sheet --sheet reviews/mentor-model-a.rater01.csv --output reviews/mentor-model-a.rater01.jsonl
py -3 -m voicelift evaluate --capture runs/mentor-model-a.jsonl --judgments reviews/mentor-model-a.rater01.jsonl --rubric rubrics/mentor.json --output reviews/mentor-model-a.evaluated.json

# 5. Kalibrasi antar-rater
py -3 -m voicelift calibrate --judgments reviews/rater01.jsonl reviews/rater02.jsonl

# 6. Impor report sesi Deepgram nyata menjadi capture JSONL
py -3 -m voicelift import-deepgram `
  --report runs/session-20261222T135923-0754c23d/report.json `
  --output "$env:TEMP\vl-import\capture.jsonl" --analysis-output "$env:TEMP\vl-import\analysis.json"

# 7. Capture live lewat adapter subprocess milikmu (bukan 8 jam jika --max-steps dipakai)
py -3 -m voicelift capture --model NAMA-MODEL-DAN-VERSI --adapter "py -3 adapters/voice_provider.py" `
  --scenario scenarios/mentor_marathon.json --output runs/mentor-model-A.jsonl

# 8. Ekspor bundel bersih untuk Kaggle (TIDAK mengunggah)
py -3 tools/export_kaggle.py --output "$env:TEMP\voice-lift-kaggle-v03"
```

Skenario teks dapat diregenerasi deterministik dengan `examples/generate_scenarios.py`. Klip audio mentor dapat dibuat sekali dengan `.\tools\.venv-tts\Scripts\python.exe -m tools.render_scenario_audio` (free `edge-tts`, bukan panggilan Deepgram); skenario turunannya adalah `scenarios/mentor_core_audio.json`, `mentor_marathon_audio.json`, dan `mentor_hour01_audio.json`. Tes lulus **90/90** offline, termasuk 7 tes untuk lima direktori task Harbor (`kaggle_harbor/`, untuk Kaggle Benchmarks), 10 tes SDK palsu untuk adapter Voice Agent, dan 4 tes integritas 117 klip/skenario audio mentor, teknis judgment, generator paket, importer Deepgram, exporter Kaggle, serta runner live yang dimock. Snapshot live tetap bukti terpisah, bukan hasil tes lokal.

## Lisensi dan kesiapan Kaggle

- **Kode:** MIT (`LICENSE-MIT.txt`). **Data, rubrik, docs, dan record buatan proyek:** CC-BY-4.0 (`LICENSE-CC-BY-4.0.txt`). Ringkasan: `LICENSE`.
- **Bukan lisensi ulang:** output provider Deepgram (`runs/`) dan audio sintetis `edge-tts` (`assets/`) tetap tunduk pada ketentuan penyedia — lihat `THIRD_PARTY_NOTICES.md`.
- **Status Kaggle:** paket bersih dibuat oleh `tools/export_kaggle.py` (mengecualikan `.venv-tts`, `tools/mcp`, `node_modules`, helper browser pribadi, cache, audio provider di `runs/` secara default, dan file sementara); exporter tidak pernah mengunggah. Pada 2026-12-26 paket v0.3 diunggah atas instruksi pemilik sebagai Kaggle Dataset `galuhbudi/voice-lift-endurance-v03` (https://www.kaggle.com/datasets/galuhbudi/voice-lift-endurance-v03), mula-mula private lalu diubah menjadi **Public** di hari yang sama atas instruksi lanjutan pemilik (diverifikasi lewat API: `isPrivate=False`). **Version 2** (249 file, 6.343.376 byte, 6,34 MB) diunggah pada hari yang sama berisi `kaggle_harbor/`, draf proposal fund, dan dokumen status publik; halaman dataset menampilkan `Version 2 (6.34 MB)`, `249 files`, tanpa badge Private. **Version 3** (halaman: 286 file, 6,6 MB — 285 file terdeklarasi + manifest) menyusul di hari yang sama: `kaggle_harbor/` kini lima task Harbor teks (semua peran, 65 probe), jawaban siap-tempel formulir fund (`docs/kaggle-benchmark-fund-application.md`), dan dokumen diperbarui. **Version 4** (2026-12-26) menyinkronkan angka dokumen ke total Version 3 (halaman: 286 file, 6,6 MB). **Version 5** (halaman: 292 file, 6,62 MB — 291 file terdeklarasi + manifest) membawa perbaikan `harbor lint` (verifier di image terpisah lewat `tests/Dockerfile`), skrip `kaggle_harbor/scripts/entrypoint_check.py`, dan dokumen diperbarui. **Version 6** (2026-12-26) menyinkronkan angka dokumen ke total Version 5 (halaman: 292 file, 6,62 MB). Checklist, metadata, dan hasil verifikasi di [docs/kaggle-upload.md](docs/kaggle-upload.md); sitasi di `CITATION.cff`.
- **Jalur Kaggle Benchmarks:** `kaggle_harbor/` berisi lima task format Harbor versi 0 (teks saja, satu per peran: `voice-lift-mentor-core`, `-lecturer-core`, `-teacher-classroom-core`, `-motivator-core`, `-long-conversation-core`; masing-masing `instruction.md`, `environment/`, `tests/`, `solution/`, 16–17 cek mekanis, total 65 probe) dengan self-check offline (`py -3 kaggle_harbor\scripts\selfcheck.py` → `SELFCHECK OK: 5 tasks, reference passes, all mutations caught`); lihat [kaggle_harbor/README.md](kaggle_harbor/README.md). `harbor lint` (Harbor 0.31.0, aturan default) lulus tanpa temuan untuk kelima task pada 2026-12-26; verifier-nya berjalan di image terpisah (`[verifier] environment_mode = "separate"` + `tests/Dockerfile`); simulasi entrypoint verifier di host (`kaggle_harbor\scripts\entrypoint_check.py`, perlu pytest 8.4.1 + pytest-json-ctrf 0.3.5) → `ENTRYPOINT OK: 5 tasks; oracle reward 1, nop reward 0`. Belum dijalankan `harbor run` di Docker; folder `kaggle_harbor/` sendiri belum dipublikasikan. Draf proposal untuk $5M Kaggle Benchmark Fund ada di [docs/kaggle-benchmark-fund-proposal.md](docs/kaggle-benchmark-fund-proposal.md) dan jawaban siap-tempel untuk formulirnya di [docs/kaggle-benchmark-fund-application.md](docs/kaggle-benchmark-fund-application.md) — formulir **Partnerships Track** sudah diisi dan dikirim 2026-12-27 16:27 WIB (halaman konfirmasi “Thank you for your interest in our Benchmark Partnership program…” muncul; formulir Sponsorship tidak dikirim). Repo sumber publik: https://github.com/galuh1300d/voice-lift-endurance (publik sejak 2026-12-27).
- **Kaggle Benchmarks (dipublikasikan 2026-12-26):** lima task Python `@task` di `kaggle_benchmarks/tasks/` — satu per peran, 13 giliran skrip dan 16–17 cek mekanis yang sama dengan verifier Harbor, dihasilkan oleh `kaggle_benchmarks/build_tasks.py` — di-push dan dipublikasikan lewat Kaggle CLI 2.2.6 (`kaggle benchmarks tasks push <slug> -f <file> --wait`, lalu `kaggle benchmarks tasks publish <slug>`). Status `tasks status`: semuanya `Completed`, `Public: True`. URL: `voice-lift-mentor-core` v2 https://www.kaggle.com/benchmarks/tasks/galuhbudi/voice-lift-mentor-core/2, `voice-lift-lecturer-core` v1 https://www.kaggle.com/benchmarks/tasks/galuhbudi/voice-lift-lecturer-core/1, `voice-lift-teacher-classroom-core` v1 https://www.kaggle.com/benchmarks/tasks/galuhbudi/voice-lift-teacher-classroom-core/1, `voice-lift-motivator-core` v1 https://www.kaggle.com/benchmarks/tasks/galuhbudi/voice-lift-motivator-core/1, `voice-lift-long-conversation-core` v1 https://www.kaggle.com/benchmarks/tasks/galuhbudi/voice-lift-long-conversation-core/1. Setiap task mendapat run validasi otomatis Kaggle dengan model `google/gemini-3.8-flash` berstatus `Completed` (hasil cek mekanis, bukan skor kualitas): assertion `PASSED` — mentor 15/16 (gagal di `topic_switch_returns_to_goal`), lecturer 12/17, teacher-classroom 11/17, motivator 11/17, long-conversation 10/17; jawaban referensi offline lulus 16/16 dan 17/17. Uji asap offline `kaggle_benchmarks/smoke_local.py` (perlu paket `kaggle-benchmarks`) → `SMOKE OK: 5 tasks execute with kaggle_benchmarks; reference passes every check`. Catatan: push pertama `voice-lift-mentor-core` (versi 1) gagal validasi karena deskripsi > 255 karakter; deskripsi dipendekkan (maks. 249 karakter untuk peran terpanjang) dan versi 2 selesai. Detail di [docs/kaggle-upload.md](docs/kaggle-upload.md). **Hasil run model (2026-12-27):** 17 model diuji di kelima task lewat Kaggle Benchmarks Model Proxy (teks saja, cek mekanis) - total cek lulus: claude-sonnet-5-5 67/84, gemini-4-hydrogen 66/84, claude-opus-4-8 65/84, claude-opus-5-5 65/84, gemini-4-neon 64/84, gemini-3.1-pro-preview 63/84, gemini-3.6-flash 62/84, gpt-6-astra 62/84, gpt-6.1-sol 62/84, gpt-6.3-astra 62/84, grok-4.6 61/84, grok-4.7 60/84, gemini-3.8-flash 59/84, gemma-4-26b-a4b 59/84, gemini-4-argon 55/84, gemma-4-31b 54/84, gpt-oss-120b 54/84; `kimi-k3.1-pro` `ERRORED` (404 model tidak ada di proxy), `gpt-6-astra` sempat `ERRORED` karena reservasi kuota lalu `COMPLETED` setelah reset harian. Empat dari 84 cek tidak pernah lulus untuk model mana pun (kandidat audit rubrik v0.4). Tabel lengkap dan catatan di [docs/kaggle-benchmarks-results.md](docs/kaggle-benchmarks-results.md); ini cek mekanis, bukan skor kualitas.

## Batas yang disengaja

- Tidak ada pembanding tutor manusia atau klaim belajar manusia.
- Tidak ada angka endurance 8 jam pada model nyata; capture live terpanjang adalah 902,047 dtk (pilot mentor core 15 menit, satu konfigurasi), dan `target_duration_seconds: 28800` hanyalah jadwal uji.
- Tidak ada skor emosi dari sinyal suara; kesabaran dinilai dari perilaku yang terlihat di transkrip.
- Tidak ada leaderboard, skor tunggal, atau rata-rata lintas peran.
- Rubrik provisional: belum ada panel guru/mentor eksternal, pelatihan rater, atau validasi psikometrik.
- Skenario peran berbahasa Inggris (`en-US`); ada 13 klip core dan 104 klip marathon dari teks yang sama, dirender dengan `edge-tts`. Satu managed Deepgram Voice Agent tersedia lewat adapter JSONL dan sudah diuji satu pilot mentor core 15 menit; peran/skenario lain belum diuji audio pada provider, dan barge-in audio nyata belum terbukti. Percakapan dengan murid sintetis bukan pengganti interaksi manusia.
- Simulator bukan murid sungguhan; replay bukan bukti kemampuan live.

Baca [benchmark card](docs/benchmark-card.md) sebelum mengutip angka apa pun.
