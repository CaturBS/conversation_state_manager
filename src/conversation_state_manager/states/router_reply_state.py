"""State sementara penutup jalur yang state tujuannya belum ada.

Sub-router melempar ke sini jalur yang jawaban sungguhannya belum
dibuat: intent perlu klarifikasi, REQUIREMENTS_INFO, pertanyaan
pengetahuan/status, dan intent yang tidak butuh slot. State ini
menutup giliran dengan satu balasan fallback berbahasa Indonesia
untuk user. Context terakhir tidak dikirim ke chat; viewer yang
menampilkannya lewat event reply_sent saat reply terkirim.

Nanti state jawaban sungguhan (knowledge_answer, status_answer,
clarify_intent, dan seterusnya) menggantikan jalur-jalur ini satu
per satu, dan state ini menyusut sampai hilang.
"""

from typing import Any, ClassVar

from conversation_state_manager.engine.execution_context import (
    ExecutionContext,
)
from conversation_state_manager.enums.execution_result import (
    ExecutionResult,
)
from conversation_state_manager.states import helpers
from conversation_state_manager.states.base import BaseState, StateOutcome


class RouterReplyState(BaseState):
    state_id: ClassVar[str] = "router_reply"
    name: ClassVar[str] = "Router Reply (sementara)"
    description: ClassVar[str] = (
        "Close unbuilt routes with a debug context dump plus a "
        "user-facing fallback reply."
    )
    possible_next_states: ClassVar[list[str]] = ["accept_message"]
    parent: ClassVar[str | None] = "reply"

    def execute(self, execution_context: ExecutionContext) -> None:
        current_message = execution_context.current_message or {}
        context = execution_context.context or {}

        reply = self._fallback_text(
            context, current_message.get("text")
        )
        # Pertanyaan sampingan di tengah rangkuman pending:
        # ingatkan tugas yang masih menunggu konfirmasi,
        # supaya user tahu rangkumannya tidak hilang.
        if (
            (context.get("last_bot_question") or {}).get("type")
            == "confirmation"
            and context.get("active_intent")
        ):
            reply += (
                "\n\nRangkuman permintaan Anda sebelumnya masih "
                "menunggu konfirmasi. Jawab ya untuk melanjutkan, "
                "atau sebutkan yang perlu diubah."
            )
        helpers.send_reply(
            execution_context,
            reply
            + helpers.take_pending_question_note(
                execution_context
            ),
        )

    def _fallback_text(self, context, text=None) -> str:
        interpretation = context.get("interpretation") or {}
        intent = interpretation.get("intent")
        status = interpretation.get("status")
        action = (context.get("dialogue_act") or {}).get("action")

        special_topic = context.get(
            "special_topic"
        ) or helpers.detect_special_topic(text)
        if special_topic in helpers.SPECIAL_TOPIC_REPLY:
            return helpers.SPECIAL_TOPIC_REPLY[special_topic]
        if status == "NEEDS_CLARIFICATION":
            return (
                "Maaf, saya belum yakin maksud pesan Anda. "
                "Bisa dijelaskan lagi? Misalnya sebutkan "
                "layanan yang Anda butuhkan: pemeriksaan "
                "penggunaan lahan, informasi zona, kelas "
                "jalan, atau status permohonan."
            )
        if intent == "REQUIREMENTS_INFO":
            import re as _re
            place = _re.search(
                r"\b((?:jalan|jl\.?|gang)\s+"
                r"[A-Za-z][A-Za-z ]*?)(?:,|\?|\s+untuk\b|$)",
                text or "",
                _re.IGNORECASE,
            )
            context_note = ""
            if place:
                context_note = (
                    f" Lokasi yang Anda sebutkan, "
                    f"{place.group(1).strip().title()}, "
                    "saya catat untuk pemeriksaan penggunaan "
                    "lahannya."
                )
            return (
                "**[demo]** Untuk persyaratan umum pengajuan "
                "izin mendirikan bangunan di Kota Medan, "
                "siapkan identitas pemohon, bukti kepemilikan "
                "atau penguasaan tanah, dan gambar rencana "
                "bangunan. Ketentuan rincinya mengikuti "
                "peraturan yang berlaku dan lokasi bangunan. "
                "Kalau Anda sebutkan lokasi dan rencana "
                "bangunannya, saya bantu periksa penggunaan "
                "lahannya dulu. Jawaban persyaratan yang "
                "resmi dan rinci nantinya berasal dari engine "
                "berdasarkan dokumen resmi; jawaban ini masih "
                "keterangan umum sementara."
                + context_note
            )
        if action in ("ASK_KNOWLEDGE", "ASK_STATUS"):
            return (
                "**[demo]** Maaf, pertanyaan itu belum bisa "
                "saya jawab langsung di sini. Saya bisa "
                "membantu pemeriksaan penggunaan lahan, "
                "informasi zona, kelas jalan, dan status "
                "permohonan — sebutkan saja lokasi, nama "
                "jalan, atau nomor permohonannya."
            )
        return (
            "Terima kasih, pesan Anda sudah saya terima. "
            "Ada lagi yang bisa saya bantu?"
        )

    def next(
        self,
        execution_context: ExecutionContext,
    ) -> StateOutcome:
        # Kembali ke accept_message: di sana, kalau belum ada pesan
        # baru, conversation SUSPEND menunggu di state awal; pesan
        # berikutnya langsung diterima dan giliran baru berjalan.
        # Tanpa ini conversation berhenti di sini selamanya dan
        # pesan kedua tidak pernah diproses.
        return {
            "status": ExecutionResult.SUCCESS,
            "next_state": "accept_message",
        }
