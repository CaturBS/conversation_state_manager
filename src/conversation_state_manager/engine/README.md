# Folder `engine/` — Mesin State

Folder ini mesinnya, bukan isinya. State-state-nya sendiri ada di
`../states/` (lihat README di sana). File di sini:

| File | Isi |
|---|---|
| `execution_context.py` | `ExecutionContext` — meja kerja satu step |
| `state_engine.py` | `StateEngine` — menjalankan satu state, menerapkan hasil transisinya |
| `state_registry.py` | `StateRegistry` — daftar state yang terdaftar |
| `registry_setup.py` | `create_state_registry()` — state mana saja yang didaftarkan |
| `state_result.py` | `StateResult` — dataclass hasil step; saat ini belum dipakai di mana pun (hasil step masih dict dari `next()`) |

## `ExecutionContext` — dibuat kapan, umurnya berapa

**Dibuat baru setiap step, mati di akhir step itu juga.** Yang membuat
adalah `ConversationExecutionService` (di `../services/`), bukan state
dan bukan coordinator. Isinya saat lahir:

- `context` — di-load dari `ConversationState.context` di database.
  Ini ingatan durable conversation; state mengubahnya di memori lewat
  helper `get/set/delete_context_value` dan
  `remove_context_list_value` (path bertitik, mis.
  `"filled_slots.location"`).
- `current_message` — pesan yang sedang diproses, dict polos
  `{"message_id", "conversation_id", "sender", "text"}`. Diisi
  `AcceptMessageState`; untuk state downstream di-reload execution
  service dari cursor waiting record. **Tidak pernah disimpan** ke
  database sebagai bagian dari `context`.
- `services` — client micro-services (rule, Qwen, dll), diakses state
  lewat kunci, mis. `execution_context.services["interpretation"]`.
- `repositories`, `conversation_id`, `request_id`, `reply_stream_id`.

Di akhir step objeknya dibuang. Yang bertahan antar-step dan
antar-restart hanya yang sudah disimpan execution service ke database
(`context_after` + history). Konsekuensinya: state tidak bisa
menyimpan apa pun di `ExecutionContext` untuk step berikutnya — semua
yang mau diingat harus masuk `context` (atau waiting record).

## `StateEngine` — menjalankan satu state

Satu `step()` = satu state dijalankan sekali:

```
on_enter → validate → execute → next → on_exit
                        │
                        └─ exception / FAILED → on_error, error dilempar ulang
```

- Instance state dibuat tanpa argumen (`state_class()`) dan sekali
  pakai; engine mengambil class-nya dari registry berdasarkan
  `current_state_id`.
- Engine memeriksa kontrak hasil `next()`: harus dict berisi `status`
  dan `next_state`; `SUCCESS` boleh menunjuk state terdaftar lain
  (atau `None` = conversation COMPLETED); `SUSPEND`/`FAILED` wajib
  `next_state=None`.
- `SUSPEND` → status WAITING, state saat ini dipertahankan supaya bisa
  lanjut setelah pesan baru datang. `FAILED` (termasuk exception dari
  state) → status FAILED dan error dilempar ulang, supaya execution
  service bisa membuang perubahan context sebagian lalu mencatat
  kegagalannya.
- `play(max_steps=100)` menjalankan step berulang sampai WAITING /
  COMPLETED / FAILED. Di jalur production, yang mengulang adalah
  coordinator lewat `execute_step()` per step (satu transaksi per
  step), bukan `play()`.

Engine tidak menyentuh database sama sekali. Menyimpan context,
status, dan history adalah tugas `ConversationExecutionService`.

## `StateRegistry` + `registry_setup.py`

Registry memetakan `state_id` → class state. `register()` menolak
`state_id` kosong, duplikat, atau class yang bukan turunan
`BaseState`. Tepat satu state harus `is_initial = True`
(`AcceptMessageState`); coordinator memakai `get_initial_state_id()`
untuk membuat baris conversation baru tanpa meng-hardcode id-nya.

Menambah state baru: buat class-nya di `../states/`, lalu daftarkan
satu baris di `create_state_registry()` di `registry_setup.py`.
Saat ini terdaftar dua: `AcceptMessageState` dan
`InterpretMessageState` (yang kedua belum dijalankan di production —
`AcceptMessageState.next_state_id` masih `None` sampai client HTTP
micro-services-nya ada).
