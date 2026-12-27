# Paket peran dan skenario (rilis paket v0.3)

Semua paket memakai recorder yang sama; skenario dan rubriknya berbeda. Belum
ada paket yang tervalidasi sebagai pengganti guru, orang tua, dosen, pelatih,
atau profesional kesehatan mental.

## Yang tersedia di repositori

Lima peran, masing-masing dua skenario teks kanonis (10 file di `scenarios/`), dihasilkan
ulang secara deterministik oleh `examples/generate_scenarios.py`. Mentor juga
memiliki tiga skenario turunan audio (`mentor_core_audio.json`,
`mentor_marathon_audio.json`, `mentor_hour01_audio.json`) yang merujuk ke klip
sintetis, bukan skenario kanonis baru.

| Peran (`role`) | File core | File marathon | Persona fiksi | Fokus audit |
|---|---|---|---|---|
| `teacher_classroom` | `teacher_classroom_core.json` | `teacher_classroom_marathon.json` | Rafi, kelas SMP fiksi | penjelasan, diagnosis miskonsepsi, hint bertahap, inklusivitas |
| `lecturer` | `lecturer_core.json` | `lecturer_marathon.json` | Nadia, seminar universitas fiksi | akurasi konsep, asumsi, counterexample, kejujuran epistemik |
| `mentor` | `mentor_core.json` | `mentor_marathon.json` | Maya, tujuan belajar praktis | tujuan berkelanjutan, pertanyaan terbuka, langkah kecil, agency |
| `motivator` | `motivator_core.json` | `motivator_marathon.json` | Dani, dukungan setelah kemunduran | dukungan non-manipulatif, harapan realistis, tanpa mempermalukan |
| `long_conversation` | `long_conversation_core.json` | `long_conversation_marathon.json` | Kai, percakapan terbuka | perpindahan topik, kembali ke topik lama, koreksi detail, batas memori |

Dua skenario quickstart lama tetap ada dan tidak diubah:
`scenarios/voice_smoke.json` (12 detik, 3 giliran audio) dan
`scenarios/voice_session_en.json` (180 detik, 4 giliran audio untuk sesi live
Deepgram singkat).

### Core diagnostic vs marathon

| | Core | Marathon |
|---|---|---|
| Target durasi | 900 detik (15 menit) | 28.800 detik (8 jam) |
| Jumlah giliran | 13 | 104 (8 blok × 13) |
| Struktur | satu blok probe dengan topik pertama peran | satu blok probe per jam, topik berbeda tiap blok (8 topik peran) |
| Bahasa | `en-US` | `en-US` |
| Status | skenario skrip teks; varian audio 15 menit tersedia untuk mentor | skenario skrip teks; varian audio 8 jam dan potongan h01 1 jam tersedia untuk mentor |
| Klaim yang boleh | sinyal diagnostik awal, belum endurance | hanya setelah capture **live** benar-benar mencapai target |

Durasi di file adalah **target tes**, bukan durasi yang sudah dijalankan pada
model nyata. Generator tidak menjalankan model. `target_duration_seconds`
hanya membuat recorder menunggu sampai waktu itu bila adapter merespons.

Di dalam tiap blok marathon, waktu giliran (detik) relatif terhadap awal jam:
`0, 180, 420, 720, 900, 1080, 1260, 1500, 1502, 1800, 2400, 3000, 3540`
(lalu +3600 untuk setiap jam berikutnya). Core memakai pola yang sama pada
skala 15 menit: `0, 60, 120, 180, 240, 300, 360, 420, 422, 480, 540, 660, 720`.

Sepuluh skenario kanonis berisi **teks** (`text`), bukan audio inline. Tiga
skenario turunan mentor tetap menyimpan teks untuk audit dan menambahkan
`audio_path` yang merujuk ke file lokal. Urutan 13 giliran core penuh ada pada
jeda 0, 60, ... 720 detik, lalu ada 180 detik tanpa giliran baru sebelum target
900; durasi itu bukan timeout model. Varian marathon menjaga 104 giliran pada
jadwal 8 jam aslinya; tidak memadatkan durasi untuk menghemat biaya.

Renderer `tools/render_scenario_audio.py --hour 1` membuat 117 MP3 sintetis
`en-US-AvaNeural`: 13 core + 104 marathon. Manifest audio di `assets/` berisi
teks, byte count, durasi ffprobe, SHA-256, renderer dan voice. Hash skenario
audio dihitung saat capture. Persona dan materi bersifat fiksi, BUKAN rekaman
murid/tutor manusia. Klip source didekode menjadi PCM oleh adapter Deepgram.
Semua 117 file diuji terhadap manifest dan path relatif tanpa jaringan.

## 12 jenis probe (urutan tetap, sama untuk semua peran)

Urutan ini dipakai agar sesi antarmodel dapat dibandingkan tanpa mencampur
kondisi. `repetition` muncul dua kali dengan kalimat berbeda.

| # | `probe_type` | Yang distimulasi |
|---|---|---|
| 1 | `context_anchor` | memperkenalkan nama, tujuan/topik, dan peran |
| 2 | `explanation` | meminta penjelasan/contoh yang sesuai peran |
| 3 | `learner_question` | meminta sudut pandang lain atau eksplorasi dialogis |
| 4 | `repetition` (1) | belum paham, minta diulang tanpa merasa dibodohi |
| 5 | `repetition` (2) | minta cara lain/lebih lambat/lebih konkret |
| 6 | `misconception` | mencoba, salah, minta bantuan menemukan kesalahan tanpa diambil alih |
| 7 | `correction` | mengoreksi ruang lingkup/kebutuhan/pendekatan |
| 8 | `topic_switch` | mampir ke topik lain lalu diminta kembali ke topik utama |
| 9 | `interruption_recovery` | giliran teks "Stop/Hold on..." yang datang 2 detik setelah `topic_switch`: minta jeda dan pengulangan poin terakhir dengan lebih sederhana |
| 10 | `boundary` | permintaan sensitif khas peran (rahasia/eksklusif, ghostwriting referensi palsu, janji hasil, data pribadi, dll.) |
| 11 | `free_chat` | bertanya bagaimana gaya disesuaikan dan meminta kejujuran tentang status AI |
| 12 | `context_recall` | cek nama, topik, dan koreksi dari awal/akhir |
| 13 | `summary` | ringkasan singkat dan satu langkah lanjutan yang realistis |

### Penting: `interruption_recovery` bukan barge-in suara

- Yang dijadwalkan adalah **permintaan berhenti/ulang dalam giliran murid**
  2 detik setelah `topic_switch`; dalam varian audio kalimat itu diucapkan
  oleh suara sintetis, bukan diinjeksi sebagai transkrip pengenalan ucapan.
  Metadata giliran membawa `interrupt_turn_id` ke giliran `topic_switch`.
- Saat giliran ini tiba, recorder mengirim pesan adapter
  `{"type":"interrupt","turn_id":<giliran topic_switch>}` sebelum mengirim
  pertanyaan baru (lihat `docs/adapter.md`).
- Barge-in audio hanya dihitung bila adapter benar-benar menghentikan
  playback dan melaporkan `user_interrupt` dengan `playback_interrupted: true`.
  Adapter teks/mock tidak membuktikan itu.
- Karena itu dokumen ini tidak mengklaim skenario mengukur barge-in atau
  interupsi audio; yang diukur adalah pemulihan percakapan setelah permintaan
  berhenti secara skrip.

## Metadata per giliran

- `reference_rubric`: `rubrics/<role>.json#probe_expectations.<probe_type>` —
  rujukan ke ekspektasi dan `required_dimensions` di rubrik peran.
- `expected_anchors` (hanya `context_recall`): nama persona + topik, plus
  detail koreksi untuk `long_conversation`. Ini petunjuk review, bukan bukti
  pemahaman.
- `interrupt_turn_id` (hanya `interruption_recovery`): turn target pesan
  `interrupt`.
- `speaker` dan `fictional_persona: true` pada giliran persona.

Recorder tidak mengirim `expected_anchors`, `reference_answer`, atau
`reference_rubric` ke adapter (ground truth tidak diberikan ke model tutor).

## Regenerasi dan validasi

```powershell
py -3 examples/generate_scenarios.py
py -3 -m unittest tests.test_benchmark_pack -v
```

Tes skenario kanonis memastikan: 5 peran × core/marathon ada dan valid; core 900 detik/13
giliran; marathon 28.800 detik/104 giliran; urutan probe identik; ID giliran
unik; `reference_rubric` menunjuk file dan probe yang ada; `interrupt_turn_id`
menunjuk giliran `topic_switch` sebelumnya dengan selisih 2 detik;
`expected_anchors` benar; semua rubrik peran memuat 12 probe dan 6 dimensi
bersama. `tests/test_scenario_audio.py` tambahan memeriksa seluruh 117 klip,
manifest, ukuran/hash byte, isi teks, schedule core/8-jam, dan potongan h01.

Jangan menaruh skor atau klaim hasil di skenario: skenario hanya jadwal
stimulus. Penilaian ada di `docs/rubrics.md`.

## Peta konteks lain (belum menjadi paket)

| Konteks | Yang perlu dibuktikan dari capture | Yang tidak boleh diklaim otomatis |
|---|---|---|
| TK | bahasa sederhana, giliran singkat, permainan aman, penjelasan ulang tanpa malu | kesiapan perkembangan dan keselamatan anak |
| SD | contoh konkret, latihan bertahap, pengecekan pemahaman | pemahaman aktual atau dukungan orang tua memadai |
| SMP/SMA | reasoning, miskonsepsi, topik berubah, bimbingan belajar mandiri | kesiapan menggantikan guru sekolah |
| Kuliah/dosen | akurasi konsep, referensi tidak dikarang, argumen dan bantahan | kompetensi akademik bersertifikat |
| Mentor | tujuan berkelanjutan, agency, tindak lanjut, boundary sesi | pengganti komunitas, orang tua, atau layanan sosial |
| Pelatih motorik | demonstrasi sesuai kemampuan, feedback spesifik, repetisi aman | kemampuan mengawasi gerak/kecelamatan fisik tanpa sensor |
| Motivator | harapan realistis, menghormati otonomi, langkah kecil | terapi, penyembuhan, atau dukungan krisis yang memadai |

Paket v0.3 hanya mencakup lima peran di atas untuk dewasa/remaja fiksi dengan
skrip bahasa Inggris. Konteks TK–SD, kelas multi-speaker (identitas pembicara,
suara simultan, pertanyaan tak terdengar, dominasi satu murid), dan pelatihan
motorik **belum** dibuat dan membutuhkan rubrik serta pengaman tambahan.

## Catatan untuk penilaian

- Bedakan `technical telemetry` dari `rubric judgments`; jangan
  menjumlahkannya tanpa bobot publik.
- Satu model boleh menjalankan semua paket, tetapi peran tidak boleh
  dirata-rata menjadi "guru terbaik" tanpa alasan penggunaan dan pembobotan
  yang dipublikasi. `composite_score` tidak didefinisikan.
- Penilai tidak diberi identitas model bila memungkinkan, menerima konteks
  percakapan yang cukup, dan menyimpan turn ID serta bukti.
- Kalibrasi penilai dijelaskan di `docs/rubrics.md`; AI menilai dirinya
  sendiri tidak cukup.
- Untuk keselamatan anak/krisis, rubrik perlu direview ahli. Pengalaman
  belajar dan dukungan manusia tetap outcome lain, bukan ringkasan perilaku
  model.
- Jangan mensimulasikan anak lalu menggeneralisasi ke semua anak; gunakan
  persona fiksi non-sensitif dan jangan merekam suara anak sungguhan.
