"""State sementara pengganti router: isi reply = dump context.

Router asli belum ada. Sementara itu state ini yang menutup giliran:
ia menulis balasan berisi current_message dan conversation_context
dalam format Markdown, lalu SUSPEND menunggu pesan berikut.

Kenapa Markdown: reply di sistem ini bertipe TEXT. HTML butuh
renderer di sisi chat dan rawan masalah escaping; RTF tidak
dirender di web chat maupun WhatsApp. Markdown terbaca rapi
sebagai teks mentah, dan kalau frontend chat nanti merendernya,
blok JSON-nya tampil sebagai code block.

Nanti router asli tinggal menggantikan state ini: baca context,
tentukan state tujuan, teruskan ke sana — bukan SUSPEND di sini.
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
        "Temporary router stand-in: reply with current message "
        "and conversation context as Markdown."
    )
    possible_next_states: ClassVar[list[str]] = ["accept_message"]
    parent: ClassVar[str | None] = "reply"

    def execute(self, execution_context: ExecutionContext) -> None:
        current_message = execution_context.current_message or {}
        context = execution_context.context or {}

        reply_text = (
            "## Current message\n\n"
            f"{current_message.get('text', '')}\n\n"
            "## Conversation context\n\n"
            "```json\n"
            f"{json.dumps(context, indent=2, ensure_ascii=False, default=str)}\n"
            "```"
        )
        helpers.send_reply(execution_context, reply_text)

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
