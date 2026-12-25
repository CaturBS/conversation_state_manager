"""Jawaban template DEMO untuk jalur umum.

State sementara untuk demo: menjawab action jalur umum
(GREETING, OUT_OF_SCOPE, UNCLEAR, CANCEL_REQUEST) dengan
template Markdown yang diberi penanda demo, supaya tidak
dikira jawaban produksi. Nanti diganti state jawaban
sungguhan per action.

CANCEL_REQUEST di sini hanya menjawab; membersihkan tugas
aktif adalah pekerjaan cancel_handler tersendiri nanti.
"""

from typing import ClassVar

from conversation_state_manager.engine.execution_context import (
    ExecutionContext,
)
from conversation_state_manager.enums.execution_result import (
    ExecutionResult,
)
from conversation_state_manager.states import helpers
from conversation_state_manager.states.base import BaseState, StateOutcome

TEMPLATE = {
    "GREETING": (
        "**[demo]** Halo, selamat datang di layanan Dinas Tata "
        "Ruang Kota Medan. Ada yang bisa saya bantu?"
    ),
    "OUT_OF_SCOPE": (
        "**[demo]** Maaf, permintaan itu di luar layanan tata "
        "ruang. Saya bisa membantu pemeriksaan penggunaan lahan, "
        "informasi zona, kelas jalan, dan status permohonan."
    ),
    "UNCLEAR": (
        "**[demo]** Maaf, saya belum paham maksud Anda. Bisa "
        "dijelaskan lagi, atau sebutkan layanan yang Anda "
        "butuhkan?"
    ),
    "CLOSING": (
        "**[demo]** Sama-sama, terima kasih kembali. "
        "Silakan hubungi kami lagi kalau ada kebutuhan "
        "perizinan bangunan di Kota Medan."
    ),
    "CANCEL_REQUEST": (
        "**[demo]** Baik, permintaan Anda saya batalkan. "
        "Silakan mulai lagi kapan pun."
    ),
}

TEMPLATE_UMUM = (
    "**[demo]** Terima kasih, pesan Anda sudah saya terima."
)


class GeneralReplyDemoState(BaseState):
    state_id: ClassVar[str] = "general_reply_demo"
    name: ClassVar[str] = "General Reply (Demo)"
    description: ClassVar[str] = (
        "Demo template replies for general actions."
    )
    possible_next_states: ClassVar[list[str]] = ["accept_message"]
    parent: ClassVar[str | None] = "reply"
    is_interface: ClassVar[bool] = True

    def execute(self, execution_context: ExecutionContext) -> None:
        context = execution_context.context or {}
        action = (context.get("dialogue_act") or {}).get("action")
        special_topic = context.get(
            "special_topic"
        ) or helpers.detect_special_topic(
            (execution_context.current_message or {}).get("text")
        )
        teks = helpers.SPECIAL_TOPIC_REPLY.get(
            special_topic, TEMPLATE.get(action, TEMPLATE_UMUM)
        )
        # Reply penutup: menutup stream, bagian debug sebelumnya
        # sudah terkirim dengan close=False.
        helpers.send_reply(
            execution_context,
            teks
            + helpers.take_pending_question_note(
                execution_context
            ),
        )

    def next(
        self,
        execution_context: ExecutionContext,
    ) -> StateOutcome:
        return {
            "status": ExecutionResult.SUCCESS,
            "next_state": "accept_message",
        }
