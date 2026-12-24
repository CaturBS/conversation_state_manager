# Diagram ConversationExecutionService

Satu panggilan `execute_step()` = menjalankan **satu state, satu kali, dalam satu transaksi**.
Coordinator yang memanggilnya berulang sampai conversation WAITING / COMPLETED / FAILED.
Service ini tidak tahu isi pesan dan tidak memutuskan apa-apa — dia wasit sekaligus pencatat:
menyiapkan meja kerja (`ExecutionContext`), menjalankan state, lalu menyimpan hasilnya.

```mermaid
flowchart TD
    A["Dipanggil coordinator<br/>(atau API step manual)"] --> B["Buka transaksi<br/>kunci baris conversation<br/>(get_for_update)"]
    B --> C{"Conversation layak jalan?<br/>ada · status belum terminal<br/>current_state terisi ·<br/>WAITING punya cursor"}
    C -->|"tidak"| X["Error, tidak ada yang berubah"]
    C -->|"ya"| D["Buat ExecutionContext baru<br/>context dari database<br/>current_message di-reload dari cursor<br/>+ services + repositories"]
    D --> E["StateEngine.step()<br/>jalankan state saat ini sekali<br/>on_enter → execute → next"]
    E --> F{"Hasil state?"}
    F -->|"SUCCESS"| G["Simpan context_after<br/>pindah ke next state<br/>status: RUNNING"]
    F -->|"SUSPEND"| H["Simpan context_after<br/>pastikan waiting record ada<br/>status: WAITING"]
    F -->|"FAILED / exception"| I["Context dikembalikan<br/>ke sebelum step<br/>(perubahan sebagian dibuang)<br/>status: FAILED"]
    G --> J["Tulis history<br/>context_before → context_after<br/>hasil, state, waktu"]
    H --> J
    I --> J
    J --> K["Commit transaksi"]
    K --> L["Kembalikan ringkasan<br/>state, status, version, history_id"]
    K -.->|"kalau tadi gagal:<br/>error dilempar ulang<br/>setelah FAILED tersimpan"| M["Coordinator mencatat<br/>kegagalan di log"]
```

## Penjelasan sederhana

1. **Kunci dulu.** Baris conversation dikunci selama transaksi, jadi dua pemanggil tidak bisa menjalankan conversation yang sama bersamaan.
2. **Cek kelayakan.** Conversation harus ada, statusnya belum COMPLETED/FAILED, `current_state_id` terisi, dan kalau WAITING harus punya waiting record (cursor). Gagal cek = error, tidak ada yang diubah.
3. **Siapkan meja kerja.** `ExecutionContext` baru dibuat: context di-load dari database, `current_message` di-reload dari cursor untuk state downstream, plus services (client micro-services) dan repositories.
4. **Jalankan satu state.** StateEngine menjalankan state saat ini sekali saja. State bebas mengubah context di memori; database belum disentuh.
5. **Simpan sesuai hasil.** SUCCESS: context baru disimpan dan pindah state. SUSPEND: context disimpan, conversation menunggu pesan berikutnya. FAILED: perubahan context dibuang, kembali ke versi sebelum step.
6. **Catat dan commit.** Apa pun hasilnya, satu baris history ditulis (context sebelum → sesudah, hasil, waktu), lalu transaksi di-commit. Kalau state-nya gagal, error baru dilempar ulang ke coordinator *setelah* status FAILED dan history tersimpan — jadi kegagalannya tidak hilang.
