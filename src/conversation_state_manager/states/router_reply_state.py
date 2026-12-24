"""State sementara penutup jalur yang state tujuannya belum ada.

Sub-router melempar ke sini jalur yang jawaban sungguhannya belum
dibuat: intent perlu klarifikasi, REQUIREMENTS_INFO, pertanyaan
pengetahuan/status, dan intent yang tidak butuh slot. State ini
menutup giliran dengan dua bagian reply: dump current_message dan
conversation_context sebagai bagian debug (close=False), lalu
balasan fallback berbahasa Indonesia untuk user yang menutup
stream. Dump saja tidak cukup: di chat user gilirannya terlihat
tanpa balasan sama sekali.

Kenapa Markdown: reply di sistem ini bertipe TEXT. HTML butuh
renderer di sisi chat dan rawan masalah escaping; RTF tidak
dirender di web chat maupun WhatsApp. Markdown terbaca rapi
sebagai teks mentah, dan kalau frontend chat nanti merendernya,
blok JSON-nya tampil sebagai code block.

Nanti state jawaban sungguhan (knowledge_answer, status_answer,
clarify_intent, dan seterusnya) menggantikan jalur-jalur ini satu
per satu, dan state ini menyusut sampai hilang.
"""

import json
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

        debug_text = (
            "[debug context]\n## Current message\n\n"
            f"{current_message.get('text', '')}\n\n"
            "## Conversation context\n\n"
            "```json\n"
            f"{json.dumps(context, indent=2, ensure_ascii=False, default=str)}\n"
            "```"
        )
        # Bagian debug dulu, stream belum ditutup; balasan untuk
        # user sesudahnya yang menutup giliran ini.
        helpers.send_reply(
            execution_context, debug_text, close=False
        )
        helpers.send_reply(
            execution_context,
            self._fallback_text(
                context, current_message.get("text")
            )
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
            return (
                "**[demo]** Untuk persyaratan umum pengajuan "
                "izin mendirikan bangunan di Kota Medan, "
                "siapkan identitas pemohon, bukti kepemilikan "
                "atau penguasaan tanah, dan gambar rencana "
                "bangunan. Ketentuan rincinya mengikuti "
                "peraturan yang berlaku dan lokasi bangunan. "
                "Kalau Anda sebutkan lokasi dan rencana "
                "bangunannya, saya bantu periksa penggunaan "
                "lahannya dulu."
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
