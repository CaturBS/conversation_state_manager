"""Contoh state pemanggil Slot Dictionary Service (port 18104).

CADANGAN, belum dipakai di flow. Nanti dipasang sebelum
slot_extractor: dictionary dicoba dulu, kandidat skor kuat
mengisi slot tanpa LLM; yang tidak dikenal diteruskan ke
extractor Qwen seperti sekarang.

Satu state, satu panggilan REST. Router tidak mengubah context;
state ini yang menulis kandidat ke context.
"""

import httpx

from ..base import BaseState

DICTIONARY_URL = "http://localhost:18104"
STRONG_SCORE = 0.6

# Kategori dictionary -> nama slot di context.
CATEGORY_TO_SLOT = {
    "street": "location",
    "kelurahan": "location",
    "kecamatan": "location",
    "activity": "activity_type",
}


class SlotDictionaryState(BaseState):
    state_id = "slot_dictionary"
    parent = "slot_filling"
    is_interface = True
    interface_to = "slot_dictionary_service"

    async def execute(self, execution_context):
        context = execution_context.context or {}
        filled = dict(context.get("filled_slots") or {})
        text = (
            (execution_context.current_message or {}).get("text")
            or ""
        )
        if not text:
            return

        # Satu panggilan REST untuk semua kategori.
        async with httpx.AsyncClient(timeout=5) as client:
            response = await client.get(
                f"{DICTIONARY_URL}/api/v1/dictionary/search",
                params={"q": text, "limit": 10},
            )
            response.raise_for_status()
            results = response.json().get("results", [])

        candidates = []
        for result in results:
            slot = CATEGORY_TO_SLOT.get(result["category"])
            if slot is None:
                continue
            candidates.append(
                {
                    "slot": slot,
                    "value": result["name"],
                    "category": result["category"],
                    "score": result["score"],
                }
            )
            # Kandidat kuat mengisi slot yang masih kosong;
            # slot terisi tidak ditimpa dictionary.
            if (
                result["score"] >= STRONG_SCORE
                and slot not in filled
            ):
                filled[slot] = result["name"]

        execution_context.set_context_value(
            "filled_slots", filled
        )
        execution_context.set_context_value(
            "dictionary_candidates", candidates
        )

    def next(self, execution_context):
        # Nanti: ke slot_extractor untuk slot yang belum
        # terisi dictionary, atau langsung task_confirm
        # bila semua slot wajib sudah terisi.
        return "slot_extractor"
