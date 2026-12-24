# Bagan State Manager

Arsitektur `conversation-state-manager` dan sekitarnya, per 13 Desember 2026.
Nomor pada panah mengikuti urutan alur satu pesan. Kotak putus-putus = belum selesai.

```mermaid
flowchart LR
    Browser["Browser / User<br/>web chat"]
    ChatBackend["Chat Backend<br/>FastAPI · port 8001<br/>env mamba: fastapi<br/>counter chat_id (SQLite)"]

    subgraph SM["Conversation State Manager — FastAPI · port 8000<br/>env mamba: conversation-state-manager"]
        API["API Routers<br/>POST /messages · GET /replies/{token}<br/>step · history<br/>debug + viewer API hanya saat DEBUG_ENDPOINTS=1"]
        Ingestion["Message Ingestion<br/>idempotent: conversation_id + chat_id<br/>buat reply stream"]
        Coordinator["Execution Coordinator<br/>async: notify + scan periodik<br/>watermark last_seen_seq<br/>advisory lock per conversation"]
        Execution["Execution Service<br/>satu transaksi per step<br/>simpan context + history"]
        States["States (StateEngine)<br/>AcceptMessage (initial)<br/>→ InterpretMessage<br/>downstream: belum di-wire"]
        ReplyStore["ReplyStore<br/>tulis balasan bot ke stream<br/>belum ada state yang menulis"]
        Static["Static /viewer<br/>build Flutter Web (WASM)<br/>satu origin, tanpa CORS"]
    end

    DB[("PostgreSQL<br/>messages (seq global)<br/>conversation_states (context JSONB)<br/>conversation_waiting_states (cursor)<br/>conversation_history<br/>reply_streams · reply_messages<br/>coordinator_workers")]

    Micro["Micro-services HTTP<br/>Rule Interpretation<br/>Qwen Intent<br/>LLM Clarification<br/>Dialogue Act<br/>client asli belum di-wire"]
    Viewer["Developer<br/>Flutter Viewer<br/>polling 2 detik<br/>step · scan · kirim tes"]

    Browser -->|"1. kirim pesan"| ChatBackend
    ChatBackend -->|"2. POST /messages<br/>{conversation_id, chat_id, content}"| API
    API -->|"3. simpan pesan + reply stream<br/>balik: reply_path"| Ingestion
    Ingestion -->|"4. notify()"| Coordinator
    Coordinator -->|"5. execute_step berulang<br/>s.d. WAITING/COMPLETED/FAILED"| Execution
    Execution -->|"6. jalankan state"| States
    States -.->|"7. interpretasi (HTTP)"| Micro
    Execution -->|"8. context + history"| DB
    Ingestion --> DB
    States -.->|"9. tulis balasan"| ReplyStore
    ReplyStore --> DB
    ChatBackend -.->|"10. polling GET /replies/{token}"| API
    Viewer -->|"11. polling + aksi"| Static
    Viewer --> API

    classDef belum stroke:#d97706,stroke-dasharray:5 4,fill:#fffbeb;
    class Micro,ReplyStore belum;
```

## Alur satu pesan

1. **User kirim pesan** dari web chat ke chat backend.
2. **Chat backend memberi `chat_id`** (counter per conversation) lalu `POST /messages {conversation_id, chat_id, content}` ke state manager.
3. **Ingestion menyimpan pesan + reply stream** secara idempotent (retry dengan `chat_id` sama diabaikan, isi beda ditolak 409), lalu mengembalikan `reply_path`.
4. **`coordinator.notify()`** membangunkan coordinator; scan periodik jadi pengaman kalau notify terlewat atau worker lain yang menerima pesan.
5. **Coordinator memindai pesan baru** berdasarkan `seq` global dan watermark `last_seen_seq`, membuat baris conversation bila belum ada, mengklaim conversation dengan advisory lock, lalu menjalankan `execute_step` berulang sampai WAITING / COMPLETED / FAILED.
6. **Execution service menjalankan satu step state** dalam satu transaksi: AcceptMessage memuat `current_message`, InterpretMessage mengolahnya.
7. **InterpretMessage memanggil micro-services** (rule, Qwen, LLM klarifikasi, dialogue act) dan menyimpan hasil mentahnya ke context. Client HTTP aslinya belum di-wire.
8. **Context dan history disimpan** ke PostgreSQL setiap step; kegagalan membuang perubahan context sebagian tapi tetap mencatat status FAILED.
9. **Balasan bot ditulis lewat ReplyStore** — tahap ini belum ada state yang melakukannya, jadi balasan masih PENDING.
10. **Chat backend polling `GET /replies/{token}`** sampai balasan siap, lalu meneruskannya ke browser.
11. **Flutter viewer** (disajikan dari `/viewer`, hanya saat `DEBUG_ENDPOINTS=1`) polling API viewer dan bisa step, trigger scan, serta kirim pesan tes dengan `chat_id` manual.
