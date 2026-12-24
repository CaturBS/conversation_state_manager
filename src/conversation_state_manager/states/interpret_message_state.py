"""State ke-2: interpretasi pesan (subsistem Intent Clarification).

DRAF untuk ditest — dibuat 2026-12-10 dari diagram
``workspace/user/files/mermaid_subsistem_intent_clarification.md``.
Satu state untuk seluruh subsistem ini (bukan satu state per node),
supaya gampang ditest end-to-end; tiap node diagram jadi satu method
privat di dalam ``execute()``, jadi kalau nanti mau dipecah menjadi
state per node (``IntentClassificationState``,
``IntentClarificationState``, ``DialogueActState``, ...) tinggal
memindahkan method itu apa adanya — alasan pemecahan itu cuma satu:
kalau satu layanan gagal di tengah, yang diulang cuma node itu,
bukan seluruh subsistem dari INDO lagi (satu step = satu transaksi;
restart di tengah step mengulang step itu dari awal).

Alur (sesuai diagram)::

    current_message + conversation_context
        -> INTERPRET (rule-based context interpretation, HTTP terpisah)
           -- menghasilkan candidates: pending bot question +
           previous user information, dipakai LLM di langkah berikut
        -> INDO (Qwen Intent Classification, HTTP terpisah)
        -> CONF (intent jelas + confidence >= threshold?)
            Jelas      -> ACT (Dialogue Act Recognition, HTTP terpisah)
            Tidak jelas -> INTENT_CLARIFY (LLM Interpretasi Pesan)
                          -> ACT
        -> RESULT (Intent + Dialogue Act + Informasi Kontekstual)
        -> MERGE (gabung dengan feedback Diagram 2 dan 3, kalau ada)
        -> OUTPUT ke Diagram 2 dan 3 (state downstream, belum ada)

Aturan yang dipakai di sini, sama seperti state lain:

* Micro-service adalah HTTP API terpisah, dipanggil langsung dari
  state ini lewat package ``states.clients`` (satu file per
  service, fungsi biasa) — bukan disuntik, bukan lewat
  ExecutionContext. Package itu sengaja di dalam ``states`` supaya
  arah import tidak bolak-balik dengan package ``services`` di luar
  yang menjalankan state. Service yang belum ada file-nya membuat
  ``execute()`` raise — engine mengubahnya menjadi FAILED, bukan
  hasil karangan.
* Hasil tiap API langsung disimpan ke context apa adanya (generik,
  lihat ``_store``): ``rule_interpretation``,
  ``intent_classification``, ``intent_clarification`` (kalau
  dipanggil), ``dialogue_act`` — masing-masing berisi respons dict
  asli service itu, lengkap. State ini tidak menerjemahkan respons
  per layanan; satu-satunya field yang dibacanya adalah
  ``intent`` / ``confidence`` (alias ``"score"``) untuk keputusan
  CONF dan ``active_intent``, plus ``dialog_acts`` untuk RESULT.
  Kalau format respons asli ternyata beda, yang berubah cuma
  pembacaan dua-tiga field itu — tidak ada adaptor per layanan
  yang harus ditulis ulang.
* State hanya mengubah ``ExecutionContext.context`` di memori
  (lewat helper ``set_context_value``); yang menyimpan ke DB adalah
  execution service (``context_after``). Coordinator tidak menyentuh
  context.
* ``current_message`` dibaca dari ``ExecutionContext`` (diisi oleh
  ``AcceptMessageState`` / di-reload service dari kursor waiting
  record); state ini tidak pernah menulis ``current_message`` dan
  tidak mengubah ``context`` di luar yang didokumentasikan di
  ``context_operations``.
"""

import contextvars
from concurrent.futures import ThreadPoolExecutor
from typing import Any, ClassVar

from conversation_state_manager.engine import ExecutionContext
from conversation_state_manager.enums.execution_result import ExecutionResult
from conversation_state_manager.states import BaseState
from conversation_state_manager.states import helpers
from conversation_state_manager.states.base import StateOutcome
from conversation_state_manager.states.clients import (
    context_interpreter,
    intent_classification,
)


class InterpretMessageState(BaseState):
    state_id: ClassVar[str] = "interpret_message"
    name: ClassVar[str] = "Interpret Message"
    description: ClassVar[str] = (
        "Klasifikasi intent (Qwen), klarifikasi bila tidak jelas, "
        "dan dialogue act recognition, lalu tulis hasilnya ke context."
    )

    # ID state downstream (entry Diagram 2 dan 3). Selama None,
    # ``next()`` SUSPEND seperti pola AcceptMessageState: SUCCESS
    # dengan next_state=None akan COMPLETED dan percakapan tidak
    # akan pernah mencapai Diagram 2/3. Hasil interpretasi sudah
    # tersimpan di context, jadi saat downstream sudah ada dan
    # percakapan di-resume, state ini jalan ulang dari pesan yang
    # sama (current_message di-reload dari kursor) — panggilannya
    # ke micro-service bisa terulang (at-least-once), sama seperti
    # step lain yang diulang setelah restart.
    next_state_id: ClassVar[str | None] = "dialogue_act"

    # DIASUMSIKAN — belum dikonfirmasi user: confidence berapa yang
    # dianggap "cukup jelas" di CONF. Ganti angka ini begitu
    # threshold aslinya ada.
    CONFIDENCE_THRESHOLD: ClassVar[float] = 0.70

    possible_next_states: ClassVar[list[str]] = ["dialogue_act"]
    context_operations: ClassVar[list[dict[str, Any]]] = [
        {
            "path": "rule_interpretation",
            "operation": "set",
            "description": (
                "Hasil API rule-based context interpretation, apa adanya."
            ),
        },
        {
            "path": "intent_classification",
            "operation": "set",
            "description": "Hasil API Qwen Intent Classification, apa adanya.",
        },
        {
            "path": "intent_clarification",
            "operation": "set",
            "description": (
                "Hasil API LLM Interpretasi Pesan, apa adanya "
                "(hanya kalau CONF tidak jelas)."
            ),
        },
        {
            "path": "dialogue_act",
            "operation": "set",
            "description": (
                "Hasil API Dialogue Act Recognition, apa adanya."
            ),
        },
        {
            "path": "interpretation",
            "operation": "set",
            "description": (
                "Ringkasan hasil interpretasi: intent, confidence, "
                "status (CLEAR/CLARIFIED), dialog_acts, dan method "
                "tiap layanan."
            ),
        },
        {
            "path": "active_intent",
            "operation": "set",
            "description": "Intent aktif percakapan, dari hasil klasifikasi.",
        },
    ]

    def __init__(self) -> None:
        super().__init__()

    def execute(self, execution_context: ExecutionContext) -> Any:
        current_message = execution_context.current_message
        if not current_message:
            # Tidak ada pesan untuk diinterpretasi — sama seperti
            # AcceptMessageState saat tidak ada pesan baru: tunggu.
            return {"has_message": False}

        payload = self._build_payload(execution_context, current_message)

        # INTERPRET + INDO jalan paralel: context_interpreter
        # (rule-based, cari kandidat konteks) dan
        # intent_classification (Qwen) menerima payload yang sama
        # dan tidak saling menunggu. Hasil keduanya disimpan ke
        # context apa adanya (lihat _store). Candidates dari rule
        # tetap diteruskan ke langkah sesudahnya lewat payload.
        with ThreadPoolExecutor(max_workers=2) as pool:
            # copy_context supaya interceptor REST API ikut
            # terbawa ke thread pekerja.
            rule_future = pool.submit(
                contextvars.copy_context().run,
                context_interpreter.interpret,
                payload,
            )
            intent_future = pool.submit(
                contextvars.copy_context().run,
                intent_classification.classify,
                payload,
            )
            rule_response = rule_future.result()
            intent_response = intent_future.result()

        self._store(execution_context, "rule_interpretation", rule_response)
        payload = {
            **payload,
            "candidates": rule_response.get("candidates") or [],
        }
        self._store(
            execution_context, "intent_classification", intent_response
        )
        intent, confidence, method = self._read_intent(
            intent_response,
            message_id=current_message.get("message_id"),
        )

        # SEMENTARA (debug): gabungkan hasil interpretasi langsung
        # ke balasan chat supaya kelihatan di web chat. Ini memang
        # bukan tempatnya — balasan bot seharusnya ditulis state
        # downstream. Hapus blok ini begitu state itu ada.
        helpers.send_reply(
            execution_context,
            "[debug interpretasi]\n"
            f"intent: {intent} (confidence {confidence:.2f})\n"
            f"interpretation_status: "
            f"{rule_response.get('interpretation_status')}\n"
            f"candidates: {rule_response.get('candidates') or []}\n"
            f"detected_patterns: "
            f"{rule_response.get('detected_patterns') or []}",
        )

        status = "CLEAR"
        clarification_method = None
        if confidence < self.CONFIDENCE_THRESHOLD:
            # CONF: tidak jelas -> INTENT_CLARIFY (LLM) dulu, lalu
            # tetap lanjut ke ACT (bukan langsung SUSPEND).
            clarification_response = self._call_missing_service(
                "intent_clarification",
                {**payload, "classified_intent": intent},
            )
            self._store(
                execution_context,
                "intent_clarification",
                clarification_response,
            )
            intent, confidence, clarification_method = self._read_intent(
                clarification_response, intent, confidence
            )
            status = "CLARIFIED"

        # Dialogue act sekarang state tersendiri sesudah state ini
        # (DialogueActState), bukan langkah di dalam state ini.
        dialog_acts = []

        interpretation = {
            "intent": intent,
            "confidence": confidence,
            "status": status,
            "dialog_acts": dialog_acts,
            "method": method,
            "clarification_method": clarification_method,
        }

        # MERGE: gabungkan dengan feedback Diagram 2/3 kalau sudah
        # ada di context (key "feedback", ditulis oleh state Diagram
        # 2/3 di lain waktu). Hari ini belum ada yang menulisnya,
        # jadi langkah ini pass-through: hasil interpretasi dipakai
        # apa adanya. Kalau feedback membawa filled_slots yang
        # dikoreksi, pakai koreksi itu.
        feedback = execution_context.get_context_value("feedback", {})
        if isinstance(feedback, dict):
            interpretation["feedback"] = feedback
            corrected_slots = feedback.get("filled_slots")
            if isinstance(corrected_slots, dict):
                for slot, value in corrected_slots.items():
                    execution_context.set_context_value(
                        f"filled_slots.{slot}", value
                    )

        execution_context.set_context_value(
            "interpretation", interpretation
        )
        execution_context.set_context_value("active_intent", intent)

        return {
            "has_message": True,
            "interpretation": interpretation,
        }

    def next(
        self,
        execution_context: ExecutionContext,
    ) -> StateOutcome:
        if not result.get("has_message"):
            return {"status": ExecutionResult.SUSPEND, "next_state": None}

        if self.next_state_id is not None:
            return {
                "status": ExecutionResult.SUCCESS,
                "next_state": self.next_state_id,
            }

        # Downstream (Diagram 2/3) belum ada: SUSPEND, bukan
        # COMPLETED — lihat komentar di next_state_id.
        return {"status": ExecutionResult.SUSPEND, "next_state": None}

    # -- payload & adaptor ------------------------------------------------

    def _build_payload(self, execution_context, current_message) -> dict:
        """Bangun payload micro-service dari contoh LAND_USE_CHECK.

        Bentuknya sama seperti contoh yang user kirim 2026-12-09 dan
        2026-12-10: ``current_message`` + ``conversation_context``
        berisi ``active_intent`` / ``status`` / ``filled_slots`` /
        ``missing_slots`` / ``previous_messages`` /
        ``last_bot_question``. ``previous_messages`` diambil dari
        ``context`` kalau ada (di situlah pesan assistant / bot
        question tersimpan, karena tabel ``messages`` hanya menyimpan
        pesan user), kalau tidak ada dimuat dari repository -- pesan
        user sebelum pesan saat ini, urut ``seq``.
        """
        context = execution_context.context or {}
        previous_messages = context.get("previous_messages")
        if previous_messages is None:
            previous_messages = helpers.load_previous_messages(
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

    @staticmethod
    def _call_missing_service(name, payload) -> dict:
        """Service berikutnya yang file-nya belum ada.

        Begitu endpoint-nya siap, buat file-nya di
        ``states/clients/`` (pola context_interpreter.py) dan
        ganti panggilan ini dengan fungsi aslinya. Sampai saat itu
        step FAILED dengan pesan jelas, bukan hasil karangan.
        """
        raise RuntimeError(
            f"Service '{name}' belum ada di states/clients/."
        )

    @staticmethod
    def _store(execution_context, key, response) -> dict:
        """Simpan hasil API ke context apa adanya (generik).

        Tidak ada penerjemahan per layanan di sini: respons dict
        dari service langsung disimpan di ``context[key]``, supaya
        state downstream (dan siapa pun yang membaca context)
        melihat hasil asli service itu, lengkap dengan field-field
        yang state ini tidak kenal. Satu-satunya syarat: respons
        harus dict, kalau tidak ``execute()`` gagal daripada
        menyimpan sesuatu yang tidak bisa dibaca.
        """
        if not isinstance(response, dict):
            raise RuntimeError(
                f"Hasil service '{key}' harus berupa dict, "
                f"dapat {type(response).__name__}."
            )
        execution_context.set_context_value(key, response)
        return response

    @staticmethod
    def _read_intent(
        response,
        default_intent=None,
        default_confidence=None,
        message_id=None,
    ):
        """Baca intent/confidence dari respons klasifikasi/klarifikasi.

        Format intent_classification (dari method inference-nya)::

            {
                "request_id": ...,
                "status": "success",
                "results": [
                    {"message_id": ..., "intent": ...,
                     "confidence": 0.93}
                ],
            }

        Hasilnya berbentuk list karena inference-nya batch; yang
        diambil yang message_id-nya cocok dengan pesan saat ini,
        kalau tidak ada yang cocok diambil yang pertama. Format
        polos ``{"intent", "confidence"}`` (alias ``"score"``) juga
        diterima, untuk klarifikasi. Kalau tidak ada intent/
        confidence, dipakai nilai sebelumnya bila ada.
        """
        if response.get("status") not in (None, "success"):
            raise RuntimeError(
                f"Respons klasifikasi statusnya bukan success: "
                f"{response!r}."
            )

        item = response
        results = response.get("results")
        if isinstance(results, list) and results:
            item = results[0]
            for result in results:
                if str(result.get("message_id")) == str(message_id):
                    item = result
                    break

        intent = item.get("intent", default_intent)
        confidence = item.get(
            "confidence", item.get("score", default_confidence)
        )
        if intent is None or confidence is None:
            raise RuntimeError(
                "Respons klasifikasi/klarifikasi tidak punya "
                "'intent'/'confidence' (alias 'score'): "
                f"{response!r}."
            )
        return intent, float(confidence), response.get("method")
