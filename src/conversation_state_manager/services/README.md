# Folder `services/` — Layanan di Sekitar State

Empat service, masing-masing satu peran. Yang memutuskan isi balasan
tetap state (di `../states/`); service di sini mengatur aliran dan
penyimpanan.

| File | Peran singkat |
|---|---|
| `message_ingestion_service.py` | Pintu masuk: simpan pesan + buat reply stream |
| `execution_coordinator_service.py` | Mandor: menemukan conversation yang perlu jalan, memanggilnya berulang |
| `conversation_execution_service.py` | Wasit + pencatat: menjalankan satu step dalam satu transaksi |
| `reply_store_service.py` | Gudang balasan: menulis dan membaca reply stream |

## Alur satu pesan melewati folder ini

```
POST /messages
  → MessageIngestionService   simpan pesan, buat reply stream, balas reply_path
  → coordinator.notify()      bangunkan mandor
  → ExecutionCoordinatorService
        scan pesan baru (seq), buat baris conversation kalau belum ada
        panggil execute_step() berulang sampai WAITING/COMPLETED/FAILED
  → ConversationExecutionService.execute_step()   (per step, satu transaksi)
        kunci baris → buat ExecutionContext → StateEngine.step()
        → simpan context_after + status + history → commit
  → ReplyStoreService         state penulis balasan menulis ke stream;
                              chat backend membaca lewat reply_path
```

## Masing-masing

**`MessageIngestionService`** — `accept_message()` menyimpan pesan dan
reply stream-nya dalam satu transaksi, lalu mengembalikan
`{"reply_path": "/replies/<token>"}`. Retry dengan
`conversation_id + chat_id` dan isi yang sama idempotent: mengembalikan
`reply_path` yang asli. `chat_id` sama tapi isi beda →
`MessageConflictError` (di API jadi 409 `MESSAGE_ID_CONFLICT`).
Urutan global pesan ditentukan kolom `seq` dari database, bukan
`chat_id` (yang reset per conversation).

**`ExecutionCoordinatorService`** — dispatcher, bukan pekerja: tidak
membaca isi pesan, tidak memutuskan balasan, tidak menyentuh context.
Dibangunkan `notify()` setelah pesan masuk, plus scan berkala sebagai
pengaman (pesan yang masuk ke worker lain tidak terlihat notify-nya).
Scan membaca pesan setelah watermark `last_seen_seq` (artinya *sudah
dilihat*, bukan sudah dieksekusi), mengelompokkan per conversation,
membuat baris `ConversationState` di state awal untuk conversation
yang belum punya baris, lalu menjalankan tiap conversation sampai
berhenti (maks. 100 step per pass). Conversation berbeda jalan
bersamaan; satu conversation selalu serial, dijaga advisory lock
Postgres per conversation. Timing-nya bisa diatur lewat env
`COORDINATOR_STARTUP_DELAY` / `COORDINATOR_POLL_INTERVAL` /
`COORDINATOR_DEBOUNCE` — untuk debug, matikan timer dan picu scan
manual lewat `POST /debug/coordinator/scan` (`DEBUG_ENDPOINTS=1`).

**`ConversationExecutionService`** — satu panggilan `execute_step()`
menjalankan **satu state, satu kali, dalam satu transaksi**: kunci
baris conversation, cek kelayakan (ada, belum terminal, state terisi,
WAITING punya cursor), buat `ExecutionContext` baru (context dari
database, `current_message` di-reload dari cursor untuk state
downstream, plus services dan repositories), jalankan lewat
`StateEngine`, lalu simpan hasilnya — SUCCESS pindah state, SUSPEND
jadi WAITING, FAILED membuang perubahan context sebagian — tulis
history, commit. Service inilah satu-satunya yang menyimpan context
ke database; state hanya mengubahnya di memori. Diagram lengkapnya
ada di `diagram-conversation-execution-service.md`.

**`ReplyStoreService`** — menulis balasan bot ke reply stream
(`send_message`, hanya saat stream `OPEN`), menutup stream
(`complete_stream`), dan membaca balasan untuk polling chat backend
(`get_replies` dengan cursor `after`/`next_cursor`; statusnya
`PENDING` selama belum ada pesan, `OPEN` kalau sudah ada tapi belum
selesai, `COMPLETED` setelah ditutup). Catatan jujur: belum ada state
yang menulis balasan, jadi untuk sekarang balasan tetap `PENDING`
sampai state penulisnya dibuat.
