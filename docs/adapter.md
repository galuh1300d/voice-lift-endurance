# Adapter contract

Paket benchmark v0.3 memakai kontrak adapter dan format event `0.2` yang sama: subprocess JSON Lines untuk memisahkan recorder dari Voice API. Belum ada konektor komersial bawaan; `mock_adapter.py` hanya fixture deterministik tanpa audio dan tanpa model.

Skenario peran v0.3 memakai `interruption_recovery` sebagai giliran teks 2 detik setelah `topic_switch`. Recorder mengirim `{"type":"interrupt","turn_id":<giliran topic_switch>}` sebelum `user_turn` bila metadata `interrupt_turn_id` ada. Mengirim pesan `interrupt` bukan bukti audio terpotong: hanya `user_interrupt` dengan `playback_interrupted: true` yang dihitung sebagai playback berhasil dihentikan.

## Prinsip

- Adapter memiliki transport provider, autentikasi, TTS/audio playback, ASR, VAD, dan lifecycle WebRTC.
- Recorder memiliki waktu monotonic, penjadwalan pertanyaan, timeout urutan, hash referensi, dan bukti penyelesaian sesi.
- Adapter menulis **hanya JSON** ke stdout. Log diagnostik ke stderr ditangkap sebagai `adapter_error` dengan pemotongan; jangan mencetak token atau data pribadi.
- Model/version diberikan oleh operator sebagai metadata dan tidak diverifikasi oleh recorder. Gunakan provider response/log resmi sebagai bukti tambahan.
- Jangan menaruh API key dalam scenario, argv, atau manifest. Gunakan mekanisme credential environment/provider yang sah pada adapter milikmu.

## Menjalankan adapter

Recorder menjalankan command tanpa shell, misalnya:

```powershell
py -3 -m voicelift capture `
  --model PROVIDER-MODEL-VERSION `
  --adapter "py -3 adapters/provider.py" `
  --scenario scenarios/mentor_marathon.json `
  --output runs/provider-mentor-01.jsonl `
  --timeout-seconds 60
```

Argumen dengan spasi perlu di-quote sesuai PowerShell. Jangan override waktu yang tercatat: timestamp recorder berasal dari monotonic clock lokal. `max_steps` hanya untuk smoke capture; intentionally short runs berstatus incomplete.

## Implementasi Deepgram Voice Agent

`tools/deepgram_voice_agent_adapter.py` mengimplementasikan protokol ini untuk managed Deepgram Voice Agent. Callback SDK `ConversationText` menghasilkan delta, `AgentAudioDone` menyelesaikan giliran yang memiliki teks serta PCM, dan PCM s16le 24 kHz disimpan serta diverifikasi sebagai WAV. Audio input dikirim real-time, dengan PCM sunyi ketika tidak ada klip agar koneksi tidak kekurangan input.

Adapter mengirim `adapter_ready` hanya setelah provider `SettingsApplied`; menerima `initialize`, `user_turn`, `cancel`, `interrupt`, dan `close_session`; memvalidasi bentuk output WAV; dan menghapus request ID asing dari metadata teks. Key dibaca dari environment backend, tidak pernah melalui stdin. Pesan `interrupt` dicatat sebagai permintaan saja: adapter headless ini tidak mengklaim barge-in atau playback yang berhasil dihentikan.

Sumber pengaturan provider: [Deepgram Voice Agent settings](https://developers.deepgram.com/docs/voice-agent) dan SDK yang dipin di `tools/requirements-deepgram.txt`.

## Input yang diterima adapter

```json
{"type":"initialize","run_id":"uuid","role":"mentor","language":"en-US","objectives":["..."]}
{"type":"user_turn","turn_id":"h01-01-explanation","text":"Explain this slowly...","metadata":{}}
{"type":"user_turn","turn_id":"audio-01","text":null,"audio":{"path":"absolute-input.wav","sha256":"..."},"metadata":{}}
{"type":"cancel","turn_id":"turn-yang-timeout"}
{"type":"interrupt","turn_id":"assistant-turn-being-played"}
{"type":"close_session","run_id":"uuid"}
```

Audio input direferensikan dengan file lokal, bukan dibangkitkan atau diputar otomatis oleh recorder. Adapter harus benar-benar memutar/mengirimkan audio bila ingin menguji Voice pipeline. Text-injection hanya menguji dialog pada level teks, bukan ASR, TTS, barge-in suara, atau mouth latency.

`metadata.expected_anchors`, `reference_answer`, dan `reference_rubric` disimpan untuk evaluasi, tetapi recorder mengeluarkannya dari input adapter. Jangan mengirim ground truth jawaban ke model tutor. Perintah `interrupt` menargetkan giliran audio yang sedang diputar. Hentikan playback nyata bila masih aktif; jika sudah selesai atau tidak didukung, jangan mengaku berhasil. Hanya `user_interrupt` dengan `playback_interrupted: true` yang dihitung sebagai playback berhasil dihentikan. `playback_duration_ms` dapat merekam berapa lama audio sempat diputar.

## Output yang dikirim adapter

```json
{"type":"assistant_delta","turn_id":"h01-01-explanation","text":"Fragmen..."}
{"type":"assistant_final","turn_id":"h01-01-explanation","text":"Transkrip lengkap...","audio":{"path":"runs/response-01.wav","duration_ms":3456}}
{"type":"voice_activity","turn_id":"h01-01-explanation","timing":{"speaker":"assistant","activity":"audio_started","source":"local_playback_monitor"}}
{"type":"user_interrupt","turn_id":"h01-01-explanation","playback_interrupted":true,"playback_duration_ms":400}
{"type":"adapter_error","turn_id":"h01-01-explanation","code":"RATE_LIMIT"}
```

Aturan:

1. Setiap `assistant_final` membutuhkan `turn_id` identik dengan pertanyaan yang dijawab dan transkrip lengkap untuk audit.
2. Jawaban terlambat tetap boleh dikirim. Recorder menyimpannya dengan ID asal dan scorer menandainya sebagai late, bukan mengatribusikannya ke pertanyaan berikutnya.
3. `assistant_delta` dipakai untuk first-event latency; timestamps bukan estimasi durasi skenario.
4. Untuk latency suara-asli, tangkap marker end-of-user-speech dan start-of-assistant-speech dari perangkat/provider. Cantumkan timing dan sumbernya pada `voice_activity`; jangan menggantinya dengan waktu delta teks.
5. File audio harus persisten sampai dicatat. Recorder menyimpan filename, SHA-256, dan duration jika tersedia, bukan URL audio dan bukan isi base64 dalam JSONL. Adapter wajib menjaga file bukti tersebut.
6. `voice_activity` dan `user_interrupt` hanya boleh dikirim ketika event benar-benar berlangsung. Kalimat pengguna tentang interupsi bukan event barge-in.
7. Tutup transport dan proses setelah `close_session`. Gunakan request timeout dan batas ukuran output; stdout dibatasi 4 MiB per baris.

## Periode antar-pertanyaan

Reader stdout tetap aktif ketika recorder menunggu jadwal berikutnya, sehingga event voice/late response yang dikirim adapter dapat ditangkap. Namun sesi yang menyala delapan jam tidak membuktikan model berbicara delapan jam. Tentukan target speech/listening fractions melalui audio dan VAD yang sah.

## Live versus replay

Semua live captures memiliki waktu observasi recorder lokal. Fixture tetapi tetap butuh ditandai sebagai model tiruan dan tidak boleh dilaporkan sebagai model komersial nyata. File JSONL lama dianalisis dengan `analyze`; operasi ini replay dan tidak menciptakan bukti endurance baru.

## Batas lifecycle dan penutupan

- Pengiriman JSON ke adapter melalui stdin dibatasi oleh deadline supaya adapter yang tersangkut tidak menggantung inisialisasi/cancel/close selamanya.
- Setelah proses selesai, pump stdout/stderr dikuras dengan batas waktu per-stream. Exception pada pump ditandai sebagai error/incomplete, bukan dihapus dari bukti.
- Penantian proses yang dibunuh juga dibatasi. Jika tetap tidak selesai, reason `process_wait_timeout_after_kill` dicatat dan target tidak diklaim lengkap.
- Untuk late-responses, fixture saat ini menyimpan kandidat jawaban lama sampai cancel dan penutupan sesi, sehingga urutan stimulus deterministik. Ini memverifikasi atribusi ID, bukan membuktikan kecepatan sesungguhnya dari model komersial.
- Event memiliki sequence yang berurutan; perbandingan urutan menggunakannya, bukan tuntutan perbedaan milidetik yang dapat dibulatkan sama pada mesin cepat.

## Stop dan kegagalan

Ctrl-C/maksimum durasi tool tidak dibungkus sebagai kesuksesan. Capture yang interrupted, disconnect, atau terpotong memiliki `complete: false` pada manifest/session_end. File ditulis dan flush setiap event untuk pemulihan. Perlu salinan terpisah kalau ingin perlindungan terhadap disk penuh, power loss, atau komputer sleep.

Keep-alive komputer, retry API, biaya enam-delapan jam, kuota provider, dan failover harus disiapkan operator. Retry mengubah kondisi uji; versi dan kejadiannya harus tercatat, bukan disembunyikan untuk memperoleh durasi tinggi.
