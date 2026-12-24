# Folder `states/` — Panduan State

Folder ini berisi state-state conversation. Satu state = satu langkah
pengolahan pesan. File di sini:

| File | Isi |
|---|---|
| `base.py` | Kontrak semua state (`BaseState`) |
| `accept_message_state.py` | State awal: menerima pesan berikutnya |
| `interpret_message_state.py` | Interpretasi pesan (rule, Qwen, LLM, dialogue act) |
| `clients/` | Pemanggilan API eksternal untuk state (satu file per API) |
| `helpers.py` | Helper akses data state (cursor, pesan) memakai session step |

## Di mana state mengubah context?

**Di dalam `execute()`, lewat `ExecutionContext`, dan hanya di memori.**

```python
def execute(self, execution_context):
    execution_context.set_context_value("active_intent", "tanya_zona")
    execution_context.set_context_value("filled_slots.location", "Medan Johor")
    execution_context.delete_context_value("missing_slots")
```

- Helper yang tersedia: `get_context_value`, `set_context_value`,
  `delete_context_value`, `remove_context_list_value` — semuanya memakai
  path bertitik, misalnya `"filled_slots.location"`.
- State **tidak menulis context ke database**. Yang menyimpan adalah
  `ConversationExecutionService` setelah step selesai: ia mengambil
  `context_after` dari `ExecutionContext` dan menulisnya ke
  `ConversationState.context` plus history, dalam satu transaksi.
- Kalau `execute()` gagal (exception), semua perubahan context di step itu
  dibuang — database tetap memegang versi sebelum step.
- Micro-services juga tidak menulis context. Mereka hanya mengembalikan
  hasil; state yang memutuskan hasil itu dimasukkan ke context atau tidak,
  dan dalam bentuk apa. Contoh: `InterpretMessageState` menyimpan respons
  mentah tiap service apa adanya (`rule_interpretation`,
  `intent_classification`, dst) plus ringkasan `interpretation` dan
  `active_intent`.

Soal database: `ExecutionContext` membawa `session` transaksi step
ini. Akses data state lewat helper di `helpers.py` (cursor, pesan),
yang memakai session itu — jangan membuat session sendiri, nanti
transaksinya terpisah dari hasil step. Context sendiri jangan ditulis
langsung ke database; biarkan execution service yang menyimpannya.

## `context` vs `current_message`

| | `context` | `current_message` |
|---|---|---|
| Isi | Ingatan durable conversation (JSONB) | Pesan yang sedang diproses |
| Umur | Bertahan antar-step dan antar-restart | Satu step saja |
| Disimpan ke DB | Ya, oleh execution service | Tidak pernah |
| Diisi oleh | State, lewat helper di atas | `AcceptMessageState`; untuk state downstream di-reload execution service dari cursor |

Bentuk `current_message` adalah dict polos:
`{"message_id", "conversation_id", "sender", "text"}`.

## Kontrak state (`BaseState`)

Instance state bersifat **sekali pakai**: engine membuat `state_class()`
tanpa argumen, menjalankan satu step, lalu membuang instance-nya.
Jangan simpan data durable di `self` — yang harus bertahan masuk
`context` atau waiting record.

Urutan lifecycle dalam satu step:

```
on_enter → validate → execute → next → on_exit
                        │
                        └─ exception → on_error, step dianggap FAILED
```

- `execute(execution_context)` — kerja utama state, termasuk mengubah
  context. Nilai kembaliannya diteruskan apa adanya ke `next()`.
- `next(execution_context, result)` — menentukan hasil:
  `{"status": ExecutionResult.SUCCESS, "next_state": "<state_id>"}`
  untuk lanjut, atau `SUSPEND` / `FAILED` dengan `next_state: None`.
  `SUSPEND` artinya conversation menunggu pesan berikutnya (WAITING).
- `on_enter` — inisialisasi, misalnya memulihkan cursor dari waiting
  record lalu menghapus record itu (seperti `AcceptMessageState`).
- `validate`, `on_exit`, `on_error` — opsional, default-nya tidak
  melakukan apa-apa.

Metadata class yang perlu diisi tiap state:

- `state_id`, `name`, `description` — identitas state.
- `is_initial` — `True` hanya untuk satu state awal
  (`AcceptMessageState`); coordinator memakainya untuk conversation baru.
- `possible_next_states`, `context_operations` — metadata visualisasi;
  dipakai diagram di Flutter viewer. Isi sejujur-jujurnya supaya diagram
  tidak menyesatkan.

## State yang ada sekarang

**`AcceptMessageState`** (`accept_message`, initial)
Memuat pesan pertama setelah cursor ke `current_message` (termasuk
`timestamp`). Tidak mengubah context. Tidak ada pesan baru → `SUSPEND`.
Ada pesan → `SUCCESS` ke `interpret_message`
(`next_state_id = "interpret_message"`, disambung 2026-12-15).

**`InterpretMessageState`** (`interpret_message`)
Satu state untuk seluruh subsistem interpretasi: rule → Qwen → cek
confidence (di bawah 0,70 lanjut klarifikasi LLM) → dialogue act.
Service eksternal dipanggil langsung dari state lewat package
`states/clients/` (satu file per service, fungsi biasa) — sengaja di
dalam `states` supaya arah import tidak bolak-balik dengan package
`services` di luar. Hasil mentah tiap service disimpan ke context apa
adanya. Langkah INTERPRET dan INDO sudah punya client asli dan jalan
paralel dengan payload yang sama
(`states/clients/context_interpreter.py` ke
`POST http://localhost:18100/api/v1/interpreter/` dan
`states/clients/intent_classification.py` ke
`POST http://localhost:18101/api/v1/inference`); dua service lain belum ada
endpoint-nya, jadi step ini saat ini akan FAILED di
`intent_clarification`/`dialogue_act` — dan karena step gagal membuang perubahan
context, hasil interpreter pun tidak ikut tersimpan sampai langkah
berikutnya ada.

## Menambah state baru

1. Buat file baru di folder ini, turunan `BaseState`, isi metadata,
   implementasikan `execute()` dan `next()`.
2. Daftarkan di `engine/registry_setup.py`.
3. Sambungkan dari state sebelumnya lewat `next_state` yang dikembalikan
   `next()` state itu (dan perbarui `possible_next_states`-nya).
4. Ingat: satu step = satu transaksi. Kerja yang gagal di tengah akan
   diulang dari awal step, termasuk panggilan eksternal — buat
   panggilan itu aman diulang (idempotent) sebisa mungkin.
