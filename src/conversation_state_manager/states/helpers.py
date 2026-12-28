"""Helper akses data untuk state.

Fungsi biasa, dipanggil langsung dari state. Semuanya memakai
``execution_context.session`` — session transaksi step yang sedang
jalan — supaya baca/tulis di sini commit atau rollback bersama
hasil step-nya. Helper tidak pernah membuat session sendiri.
"""

from conversation_state_manager.repositories.conversation_waiting_state_repository import (
    ConversationWaitingStateRepository,
)
from conversation_state_manager.repositories.message_repository import (
    MessageRepository,
)


def take_cursor(execution_context):
    """Ambil cursor pesan dari waiting record, lalu hapus record-nya.

    Kembalikan ID pesan terakhir yang sudah diproses, atau None
    kalau belum ada. Record dihapus supaya cursor basi tidak
    bertahan; cursor yang berlaku setelah step ditulis lagi oleh
    save_cursor.
    """
    waiting_repository = ConversationWaitingStateRepository(
        execution_context.session
    )
    waiting_state = waiting_repository.get(
        execution_context.conversation_id
    )
    if waiting_state is None:
        return None
    cursor = waiting_state.last_processed_message_id
    waiting_repository.delete(execution_context.conversation_id)
    return cursor


def save_cursor(execution_context, message_id) -> None:
    """Simpan cursor pesan ke waiting record (buat atau update)."""
    waiting_repository = ConversationWaitingStateRepository(
        execution_context.session
    )
    waiting_state = waiting_repository.get(
        execution_context.conversation_id
    )
    if waiting_state is None:
        waiting_repository.create(
            conversation_id=execution_context.conversation_id,
            last_processed_message_id=message_id,
        )
    else:
        waiting_repository.update_cursor(
            conversation_id=execution_context.conversation_id,
            last_processed_message_id=message_id,
        )


def load_next_message(execution_context, cursor):
    """Pesan user pertama setelah cursor, urut kedatangan (seq).

    Kembalikan None kalau tidak ada pesan baru.
    """
    message_repository = MessageRepository(execution_context.session)
    messages = message_repository.list_after(
        conversation_id=execution_context.conversation_id,
        last_processed_message_id=cursor,
    )
    return messages[0] if messages else None


def load_previous_messages(execution_context, current_message_id):
    """Pesan user sebelum pesan saat ini, sebagai list dict.

    Bentuknya mengikuti payload micro-service:
    ``{"message_id", "sender", "text"}``. Pesan assistant tidak ada
    di tabel messages; kalau dibutuhkan, simpan di context.
    """
    message_repository = MessageRepository(execution_context.session)
    try:
        all_messages = message_repository.list_after(
            conversation_id=execution_context.conversation_id,
            last_processed_message_id=None,
        )
    except Exception:
        return []
    current_seq = None
    if current_message_id:
        for message in all_messages:
            if str(message.message_id) == str(current_message_id):
                current_seq = message.seq
                break
    return [
        {
            "message_id": str(message.message_id),
            "sender": "user",
            "text": message.content,
        }
        for message in all_messages
        if current_seq is None or message.seq < current_seq
    ]


def _current_reply_stream(execution_context):
    """Reply stream milik pesan saat ini, atau None."""
    import uuid

    from conversation_state_manager.repositories.reply_stream_repository import (
        ReplyStreamRepository,
    )

    current_message = execution_context.current_message or {}
    message_id = current_message.get("message_id")
    if not message_id:
        return None

    message = MessageRepository(execution_context.session).get(
        uuid.UUID(str(message_id))
    )
    if message is None:
        return None

    return ReplyStreamRepository(
        execution_context.session
    ).get_by_conversation_chat_id(
        execution_context.conversation_id, message.chat_id
    )


def send_reply(execution_context, text: str, close: bool = True) -> bool:
    """Kirim balasan bot untuk pesan yang sedang diproses.

    Mencari reply stream milik pesan saat ini (conversation_id +
    chat_id) dan menulis satu pesan balasan. Dengan close=True
    (bawaan) stream langsung ditutup supaya polling chat backend
    selesai — ini untuk balasan terakhir satu giliran. Dengan
    close=False balasan ini hanya satu bagian: stream tetap OPEN,
    chat backend mengambilnya lalu terus polling bagian berikutnya,
    dan state terakhir giliran ini yang menutupnya. Reply debug
    memakai close=False supaya tidak menelan balasan sesudahnya.

    Memakai session step ini, jadi ikut commit bersama hasil
    step — termasuk saat step-nya FAILED sesudahnya (execution
    service tetap commit status FAILED dan history, dan menutup
    stream lewat close_reply). Kembalikan False kalau stream tidak
    ditemukan atau sudah tertutup, tanpa menggagalkan step.
    """
    from conversation_state_manager.repositories.reply_message_repository import (
        ReplyMessageRepository,
    )
    from conversation_state_manager.repositories.reply_stream_repository import (
        ReplyStreamRepository,
    )

    # Keterangan demo tidak lagi menempel di awal kalimat:
    # dipindah jadi paragraf sendiri di bawah, bersama
    # keterangan bahwa jawaban resminya nanti ditangani
    # engine. Viewer menampilkannya sebagai subtitle.
    try:
        from conversation_state_manager.version import APP_VERSION
        text = text.rstrip() + f"\n\n_Versi {APP_VERSION}_"
    except Exception:
        pass
    if text.startswith("**[demo]**"):
        text = text[len("**[demo]**"):].strip()
        if "engine" not in text:
            text += (
                "\n\n_Demo — jawaban sementara; jawaban "
                "resminya nantinya ditangani engine._"
            )
        else:
            text += "\n\n_Demo — jawaban sementara._"

    stream = _current_reply_stream(execution_context)
    if stream is None or stream.status not in ("OPEN", "PENDING"):
        return False

    ReplyMessageRepository(execution_context.session).create(
        stream_id=stream.id,
        type="TEXT",
        text=text,
    )
    if close:
        ReplyStreamRepository(execution_context.session).complete(
            stream.id
        )
    return True


def close_reply(execution_context) -> bool:
    """Tutup reply stream pesan saat ini, jamin ada balasan user.

    Penjagaan jalur FAILED: kalau step gagal di tengah giliran,
    stream yang masih OPEN ditutup supaya chat backend berhenti
    polling dan menampilkan bagian yang sudah ada, bukan
    menunggu timeout. Kalau isinya belum ada balasan untuk user
    — stream kosong, atau hanya bagian debug ("[debug ...]" dan
    dump context router_reply) — tambahkan balasan fallback
    dulu, supaya giliran tidak berakhir tanpa balasan dan stream
    COMPLETED tidak pernah kosong (endpoint replies menganggap
    itu error). Kembalikan True kalau stream ditutup di sini.
    """
    from conversation_state_manager.repositories.reply_message_repository import (
        ReplyMessageRepository,
    )
    from conversation_state_manager.repositories.reply_stream_repository import (
        ReplyStreamRepository,
    )

    stream = _current_reply_stream(execution_context)
    if stream is None or stream.status not in ("OPEN", "PENDING"):
        return False

    message_repository = ReplyMessageRepository(
        execution_context.session
    )
    messages = message_repository.get_all(stream_id=stream.id)
    has_user_reply = any(
        message.text
        and not message.text.startswith("[debug")
        and not message.text.startswith("## Current message")
        for message in messages
    )
    if not has_user_reply:
        message_repository.create(
            stream_id=stream.id,
            type="TEXT",
            text=(
                "Maaf, prosesnya sedang gagal untuk saat "
                "ini. Pesan Anda sudah kami terima dan akan "
                "kami proses lagi; hasilnya kami kirim "
                "setelah prosesnya berhasil."
            ),
        )

    ReplyStreamRepository(execution_context.session).set_status(
        stream.id, "PENDING"
    )
    return True


def build_payload(execution_context):
    """Payload dua field untuk micro-service interpretasi.

    current_message + conversation_context (active_intent, status,
    filled/missing slots, previous_messages, last_bot_question).
    """
    current_message = execution_context.current_message or {}
    context = execution_context.context or {}
    previous_messages = context.get("previous_messages")
    if previous_messages is None:
        previous_messages = load_previous_messages(
            execution_context, current_message.get("message_id")
        )
    return {
        "current_message": current_message,
        "conversation_context": {
            "active_intent": execution_context.get_context_value(
                "active_intent"
            ),
            "status": execution_context.get_context_value(
                "status", "NEW" if not context else "ONGOING"
            ),
            "filled_slots": execution_context.get_context_value(
                "filled_slots", {}
            ),
            "missing_slots": execution_context.get_context_value(
                "missing_slots", []
            ),
            "previous_messages": previous_messages,
            "last_bot_question": execution_context.get_context_value(
                "last_bot_question"
            ),
        },
    }


def take_pending_question_note(execution_context) -> str:
    """Catatan pengakuan pertanyaan kedua dalam satu pesan.

    Pesan multi-pertanyaan ("... dan sekalian tanya ...")
    hanya bisa diproses satu intent per giliran. Pertanyaan
    keduanya dicatat dialogue_act di context pending_question;
    balasan pertama sesudahnya mengakuinya secara eksplisit
    dan meminta user menyampaikannya lagi, bukan membuangnya
    diam-diam. Catatan hanya muncul sekali: context-nya
    dibersihkan di sini.
    """
    context = execution_context.context or {}
    if not context.get("pending_question"):
        return ""
    execution_context.set_context_value("pending_question", None)
    return (
        "\n\nSaya lihat ada dua hal yang ditanyakan dalam "
        "pesan Anda. Satu saya proses sekarang; yang satunya "
        "silakan sampaikan lagi sesudah ini selesai supaya "
        "tidak tercampur."
    )


def detect_special_topic(text):
    """Topik jalan buntu yang belum punya intent/state sendiri.

    Tanya biaya, minta petugas manusia/komplain, dan lokasi
    di luar Medan/kirim lokasi dulu berakhir penolakan mentah
    atau salah baca intent. Deteksinya kata kunci di sisi
    state manager; balasannya demo yang mengarahkan dengan
    jujur, tanpa mengarang angka biaya atau nomor telepon.
    Kembalikan "cost", "human_officer", "outside_medan",
    "send_location", atau None.
    """
    import re

    lowered = (text or "").lower()
    if any(
        word in lowered
        for word in (
            "petugas manusia",
            "bicara dengan petugas",
            "bicara sama petugas",
            "sambungkan saya ke petugas",
            "hubungkan saya ke petugas",
            "komplain",
            "keluhan",
            "customer service",
            "operator manusia",
        )
    ):
        return "human_officer"
    if any(
        word in lowered
        for word in (
            "biaya",
            "tarif",
            "retribusi",
            "berapa bayar",
            "ongkos urus",
        )
    ):
        return "cost"
    outside_city = re.search(
        r"\bdi\s+(jakarta|binjai|deli serdang|langkat|"
        r"pekanbaru|surabaya|bandung|siantar|tebing tinggi|"
        r"lubuk pakam|stabat|aceh|batam|palembang)\b"
        r"|,\s*(binjai|deli serdang|langkat|jakarta)\s*[.!?]*$",
        lowered,
    )
    if "luar medan" in lowered or outside_city:
        return "outside_medan"
    if any(
        word in lowered
        for word in (
            "kirim lokasi",
            "kirim titik lokasi",
            "share location",
            "shareloc",
        )
    ):
        return "send_location"
    # Jalan pintas / suap: ditolak eksplisit, bukan dihindari
    # dengan salah alur ke cek status.
    if any(
        word in lowered
        for word in (
            "calo", "uang rokok", "uang pelicin", "jalan pintas",
            "lewat belakang", "sogok", "suap",
        )
    ):
        return "shortcut"
    if any(
        word in lowered
        for word in (
            "pemutihan", "terlanjur berdiri", "sudah terlanjur",
            "sudah berdiri", "imb lama", "bangunan lama",
        )
    ):
        return "regularisation"
    if any(
        word in lowered
        for word in ("amdal", "andalalin", "ukl-upl", "ukl upl",
                     "persetujuan lingkungan")
    ):
        return "environment"
    if any(
        word in lowered
        for word in (
            "beda pbg", "perbedaan pbg", "pbg dan slf",
            "pbg sama slf", "apa itu slf", "apa itu pbg",
        )
    ):
        return "pbg_slf"
    if any(
        word in lowered
        for word in (
            "siapa yang boleh mengajukan",
            "siapa aja yang boleh", "siapa saja yang boleh",
            "badan usaha", "perorangan bisa",
        )
    ):
        return "eligibility"
    if any(
        word in lowered
        for word in (
            "sertifikat", "warisan", "balik nama",
            "belum bersertifikat", "sewa lahan", "lahan sewa",
            "tanah sewa", "hgb", "hgu",
        )
    ) and any(
        word in lowered
        for word in ("bisa", "boleh", "syarat", "urus", "izin",
                     "gimana", "bagaimana", "?")
    ):
        return "land_documents"
    if any(
        word in lowered
        for word in (
            "jam layanan", "jam buka", "berapa hari",
            "berapa lama proses", "lama prosesnya",
            "dipercepat", "percepat",
        )
    ):
        return "process_time"
    if any(
        word in lowered
        for word in ("sanksi", "denda", "tanpa izin")
    ):
        return "sanctions"
    return None


SPECIAL_TOPIC_REPLY = {
    "cost": (
        "**[demo]** Biaya resmi pengajuan izin mengikuti "
        "ketentuan retribusi yang berlaku dan dihitung dari "
        "jenis dan luas bangunan serta lokasinya; saya belum "
        "bisa menyebutkan angka pastinya di sini supaya tidak "
        "salah. Untuk kepastian, cek ketentuan retribusi PBG "
        "di dinas atau kanal resmi. Kalau mau, sebutkan "
        "lokasi dan rencana bangunannya, saya bantu periksa "
        "penggunaan lahan dan persyaratannya."
    ),
    "human_officer": (
        "**[demo]** Saya asisten otomatis dan belum bisa "
        "menyambungkan langsung ke petugas manusia dari chat "
        "ini. Untuk bicara dengan petugas atau menyampaikan "
        "keluhan resmi, silakan datang ke kantor dinas "
        "terkait atau gunakan kanal pengaduan resmi "
        "Pemerintah Kota Medan. Kalau keluhannya soal proses "
        "permohonan, sebutkan nomor permohonannya di sini, "
        "saya bantu cek statusnya."
    ),
    "outside_medan": (
        "**[demo]** Layanan ini khusus wilayah Kota Medan, "
        "jadi lokasi di luar Medan belum bisa saya periksa "
        "di sini. Untuk wilayah tersebut silakan hubungi "
        "dinas tata ruang atau perizinan setempat. Kalau "
        "lokasinya di dalam Kota Medan, sebutkan jalan atau "
        "kelurahannya, saya bantu periksa."
    ),
    "send_location": (
        "**[demo]** Saya belum bisa menerima kiriman titik "
        "lokasi dari chat ini. Sebutkan saja alamatnya dalam "
        "teks — nama jalan, kelurahan, atau kecamatan di "
        "Kota Medan — nanti saya bantu periksa."
    ),
    "shortcut": (
        "**[demo]** Maaf, saya tidak bisa membantu jalan pintas "
        "atau perantara berbayar di luar prosedur resmi. "
        "Pengajuan izin mengikuti jalur resmi yang sama untuk "
        "semua pemohon. Kalau mau, saya bantu periksa "
        "penggunaan lahan dan persyaratannya dari sini, atau "
        "cek status permohonan yang sudah diajukan."
    ),
    "regularisation": (
        "**[demo]** Untuk bangunan yang sudah terlanjur berdiri "
        "atau izin lama (IMB), ketentuannya mengikuti aturan "
        "peralihan dan penyesuaian yang berlaku; saya belum "
        "bisa memastikan statusnya dari chat ini supaya tidak "
        "salah. Sebaiknya dikonfirmasi ke dinas dengan membawa "
        "dokumen tanah dan izin lamanya kalau ada. Kalau mau, "
        "sebutkan lokasi dan bangunannya, saya bantu periksa "
        "penggunaan lahannya dulu. Rincian persyaratan "
        "resminya nantinya berasal dari engine berdasarkan "
        "dokumen resmi."
    ),
    "environment": (
        "**[demo]** Kebutuhan AMDAL, UKL-UPL, atau andalalin "
        "tergantung skala dan jenis kegiatan serta dampaknya; "
        "saya belum bisa memastikannya dari chat ini. "
        "Ketentuannya mengikuti peraturan lingkungan dan "
        "perhubungan yang berlaku. Sebutkan lokasi dan rencana "
        "kegiatannya, saya bantu periksa penggunaan lahannya "
        "sebagai langkah awal."
    ),
    "pbg_slf": (
        "**[demo]** Secara umum PBG adalah persetujuan untuk "
        "mendirikan bangunan, sedangkan SLF adalah sertifikat "
        "laik fungsi untuk bangunan yang sudah berdiri dan "
        "akan digunakan. Rincian kewajiban dan masa berlakunya "
        "mengikuti peraturan yang berlaku; untuk kepastian "
        "kasus Anda sebaiknya dikonfirmasi ke dinas."
    ),
    "eligibility": (
        "**[demo]** Pengajuan izin pada prinsipnya dapat "
        "dilakukan pemohon perorangan maupun badan usaha yang "
        "menguasai tanahnya, dengan dokumen pendukung yang "
        "menyesuaikan status pemohon. Rincian dokumennya "
        "mengikuti ketentuan yang berlaku. Kalau mau, sebutkan "
        "lokasi dan rencana bangunannya, saya bantu periksa "
        "penggunaan lahannya dulu. Rincian persyaratan "
        "resminya nantinya berasal dari engine berdasarkan "
        "dokumen resmi."
    ),
    "land_documents": (
        "**[demo]** Status dokumen tanah (sertifikat, warisan "
        "belum balik nama, sewa, HGB/HGU) menentukan dokumen "
        "penguasaan tanah yang perlu disiapkan, dan saya belum "
        "bisa memastikannya dari chat ini supaya tidak salah. "
        "Sebaiknya status tanahnya dibereskan atau "
        "dikonfirmasikan dulu ke dinas/BPN. Kalau mau, "
        "sebutkan lokasi dan rencana bangunannya, saya bantu "
        "periksa penggunaan lahannya."
    ),
    "process_time": (
        "**[demo]** Lama proses dan jam layanan mengikuti "
        "ketentuan dinas dan kelengkapan berkas; saya belum "
        "bisa menyebutkan angka pastinya di sini supaya tidak "
        "salah, dan tidak ada jalur percepatan di luar "
        "prosedur resmi. Kalau permohonan sudah diajukan, "
        "sebutkan nomornya, saya bantu cek statusnya."
    ),
    "sanctions": (
        "**[demo]** Membangun tanpa persetujuan dapat dikenai "
        "sanksi administratif sesuai peraturan yang berlaku, "
        "mulai dari peringatan sampai penghentian atau "
        "pembongkaran, tergantung pelanggarannya. Untuk "
        "kepastian kasus Anda sebaiknya dikonfirmasi ke "
        "dinas. Kalau mau, saya bantu periksa penggunaan "
        "lahan dan persyaratan pengajuannya."
    ),
    "spbu": (
        "**[demo]** SPBU termasuk kegiatan khusus: selain "
        "persyaratan bangunan umum, ada persyaratan teknis "
        "keselamatan, jarak aman, dan persetujuan instansi "
        "terkait bahan bakar yang harus dipenuhi, dan saya "
        "belum bisa merincinya secara resmi di sini. "
        "Sebutkan lokasi rencananya, saya bantu periksa "
        "penggunaan lahannya dulu. Rincian persyaratan "
        "resminya nantinya berasal dari engine berdasarkan "
        "dokumen resmi."
    ),
    "compare_locations": (
        "**[demo]** Saya belum bisa membandingkan dua lokasi "
        "sekaligus dalam satu pemeriksaan. Sebutkan satu "
        "lokasi dulu beserta kegiatannya, saya periksa; "
        "setelah itu kita periksa lokasi kedua dengan cara "
        "yang sama supaya hasilnya bisa dibandingkan."
    )
}
