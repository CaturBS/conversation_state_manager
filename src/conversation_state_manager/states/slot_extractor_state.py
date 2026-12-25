"""Slot extractor: ambil nilai slot lewat service ekstraksi.

Satu state satu panggilan REST ke slot-extraction (Qwen).
Nilai yang ditemukan digabung ke filled_slots; slot yang tidak
disebut user tetap kosong dan tercatat di missing_slots, bukan
kegagalan. Nilai lama ditimpa bila action giliran ini
CORRECT_INFORMATION atau NEW_REQUEST.
"""

import re
from typing import ClassVar

from conversation_state_manager.engine.execution_context import (
    ExecutionContext,
)
from conversation_state_manager.enums.execution_result import (
    ExecutionResult,
)
from conversation_state_manager.states import helpers
from conversation_state_manager.states.base import BaseState, StateOutcome
from conversation_state_manager.states.clients import slot_extraction
from conversation_state_manager.states.slot_subrouter_state import (
    SLOT_WAJIB,
)


class SlotExtractorState(BaseState):
    state_id: ClassVar[str] = "slot_extractor"
    name: ClassVar[str] = "Slot Extractor"
    description: ClassVar[str] = (
        "Extract slot values for the active intent via the "
        "slot-extraction service."
    )
    possible_next_states: ClassVar[list[str]] = [
        "slot_question",
        "task_confirm",
    ]
    parent: ClassVar[str | None] = "slot_filling"
    is_interface: ClassVar[bool] = True

    def execute(self, execution_context: ExecutionContext) -> None:
        context = execution_context.context or {}
        intent = context.get("active_intent")
        filled = dict(context.get("filled_slots") or {})
        action = (context.get("dialogue_act") or {}).get("action")

        result = slot_extraction.extract(
            helpers.build_payload(execution_context)
        )
        found = result.get("slots") or {}
        # Nilai lokasi/nama jalan dari extractor kadang rakus:
        # kata percakapan di ekor ikut masuk ("jalan mariendal
        # cemana", "Jalan Pasar II dan sekalian tanya",
        # "Jalan Gatot Subroto in"). Potong ekornya dan rapikan
        # kapitalisasi ("Jalan sutomo" -> "Jalan Sutomo"),
        # termasuk nilai lama yang sudah terlanjur kotor.
        for slot in ("location", "road_name"):
            if found.get(slot):
                found[slot] = self._clean_place_value(found[slot])
            if filled.get(slot):
                filled[slot] = self._clean_place_value(filled[slot])
        # Nomor permohonan yang tidak mengandung angka bukan
        # nomor: extractor kadang mengarangnya dari kata user
        # ("izin awak", "ke petugas manusia? ..."). Nilai
        # seperti itu dibuang supaya bot bertanya nomornya,
        # bukan merangkum karangan. Nomor pendek dan nomor
        # ber-spasi tetap diterima selama ada angkanya.
        for source in (found, filled):
            number = source.get("application_number")
            if number and not any(
                char.isdigit() for char in str(number)
            ):
                del source["application_number"]

        # Kata sapaan bukan kegiatan: extractor kadang
        # mengembalikan "bang" sebagai activity_type pada
        # giliran pengayaan ("luasnya 20x30 meter bang"),
        # lalu koreksi-dalam-praktik menimpa kegiatan lama
        # yang benar. Nilai yang isinya hanya sapaan dibuang.
        found_activity = found.get("activity_type")
        if found_activity and all(
            word in {
                "bang", "kak", "pak", "bu", "mas", "mbak",
                "om", "tante", "bapak", "ibu", "saudara",
            }
            for word in str(found_activity).lower().split()
        ):
            del found["activity_type"]

        for source in (found, filled):
            location = source.get("location")
            if location:
                cleaned = re.sub(
                    r"^(rumah|tanah|lahan|tempat)\s+"
                    r"(saya|kami|ku|awak)\s*,?\s*",
                    "",
                    str(location),
                    flags=re.IGNORECASE,
                ).strip(" ,")
                if cleaned:
                    source["location"] = cleaned
                else:
                    # "Rumah Saya" saja bukan lokasi.
                    del source["location"]

        if filled.get("location") and re.fullmatch(
            r"(?:nomor|nomer|no\.?)\s*\d+[A-Za-z]?",
            str(found.get("location") or "").strip(),
            re.IGNORECASE,
        ):
            # "Lokasinya nomor 88" sesudah jalan disebut:
            # nomor rumah menempel ke jalan lama, bukan
            # menimpanya.
            found["location"] = (
                f"{filled['location']} {found['location']}"
            )
        activity_before = filled.get("activity_type")
        pending_confirmation = (
            (context.get("last_bot_question") or {}).get("type")
            == "confirmation"
        )
        for slot, value in found.items():
            # Saat rangkuman menunggu konfirmasi, nilai slot
            # berbeda yang disebut user adalah koreksi pada
            # praktiknya ("kegiatannya barbershop bang",
            # melengkapi nomor "lengkapnya 777"), walaupun
            # action terbaca ADD_INFORMATION. Tanpa ini
            # rangkuman basi: slot debug berubah, tampilan
            # tetap nilai lama.
            correction_in_effect = (
                pending_confirmation
                and slot in (
                    "activity_type", "application_number",
                    "location",
                )
                and slot in filled
                and str(value).lower() != str(filled[slot]).lower()
            )
            if (
                slot not in filled
                or correction_in_effect
                or action in (
                    "CORRECT_INFORMATION",
                    "NEW_REQUEST",
                )
            ):
                # Permintaan baru membawa nilai baru: timpa
                # nilai lama, kecuali lokasi yang sama disebut
                # lebih singkat dari yang sudah tersimpan.
                if (
                    slot == "location"
                    and slot in filled
                    and action != "CORRECT_INFORMATION"
                    and not correction_in_effect
                    and not self._is_location_replacement(
                        filled[slot], value
                    )
                    and value.lower() in filled[slot].lower()
                ):
                    continue
                filled[slot] = value
            elif slot == "location" and action in (
                "ADD_INFORMATION",
                "ANSWER_QUESTION",
            ):
                existing = filled[slot]
                if self._is_location_replacement(existing, value):
                    # Nama jalannya berbeda (atau pilihan satu
                    # dari dua lokasi yang disebut sebelumnya):
                    # ini penggantian lokasi, bukan detail
                    # tambahan. Nilai lama dibuang, bukan
                    # ditempel, supaya rangkuman tidak basi.
                    filled[slot] = value
                elif existing.lower() in value.lower():
                    # Nilai baru lebih lengkap dari yang lama
                    # (mis. jalan yang sama plus nomornya).
                    filled[slot] = value
                elif value.lower() not in existing.lower():
                    # Detail lokasi yang menyusul (kelurahan,
                    # kecamatan, jalan, nomor) digabungkan
                    # dengan koma, bukan dibuang/ditimpa.
                    filled[slot] = f"{existing}, {value}"

        if intent == "ROAD_CLASS_CHECK" and "road_name" not in filled:
            # Cadangan nama jalan: ekstraksi Qwen kadang
            # melewatkan road_name tergantung frasa ("kelas dan
            # fungsi Jalan X", fragmen jawaban), sehingga
            # slot_question berulang tanpa ujung. Hanya jalan
            # bila extractor kosong, tidak pernah menimpa nilai.
            road_name = self._road_name_fallback(
                execution_context, context
            )
            if road_name:
                filled["road_name"] = road_name

        activity_value = filled.get("activity_type")
        if activity_value and "," in str(activity_value):
            parts = [
                part.strip()
                for part in str(activity_value).split(",")
                if part.strip()
            ]
            kept = []
            for part in parts:
                words = set(part.lower().split())
                if any(
                    words <= set(other.lower().split())
                    or set(other.lower().split()) <= words
                    for other in kept
                ):
                    # Pengulangan kegiatan yang sama
                    # ("pengelasan dirumah, usaha pengelasan
                    # dirumah saya"): simpan yang terpanjang.
                    kept = [
                        other
                        for other in kept
                        if not (
                            set(other.lower().split()) <= words
                        )
                    ]
                    if not any(
                        words <= set(other.lower().split())
                        for other in kept
                    ):
                        kept.append(part)
                else:
                    kept.append(part)
            filled["activity_type"] = ", ".join(kept)

        if "activity_type" in filled:
            # Prompt extractor mengambil kata kegiatannya saja,
            # jadi detail yang disebut user ("ruko dua lantai",
            # "gudang pupuk", luas tanah, jenis usaha) hilang
            # dari rangkuman. Detail itu dipertahankan di sini
            # dari kalimat user sendiri, bukan dikarang.
            filled["activity_type"] = self._keep_activity_detail(
                filled["activity_type"],
                found.get("activity_type"),
                activity_before,
                action,
                (execution_context.current_message or {}).get(
                    "text"
                )
                or "",
            )

        if intent == "ROAD_CLASS_CHECK" and filled.get(
            "location"
        ):
            # Kelas jalan tidak butuh slot lokasi; extractor
            # mengisinya dengan potongan kalimat ("Jalan Untuk
            # Jalan Thamrin Di Kota Medan"). Buang supaya
            # context bersih, road_name yang dipakai.
            del filled["location"]
        if "location" not in filled and context.get(
            "pending_location"
        ):
            filled["location"] = context["pending_location"]
            execution_context.set_context_value(
                "pending_location", None
            )
        if intent == "ROAD_CLASS_CHECK" and filled.get(
            "road_name"
        ):
            # "Gang Kenanga di Jalan Karya Jaya": jalan
            # induknya jangan dibuang dari nama jalan.
            message = (
                (execution_context.current_message or {}).get(
                    "text"
                )
                or ""
            )
            parent = re.search(
                r"\bdi\s+(jalan\s+[A-Za-z][A-Za-z ]*?)"
                r"\s*[.!?]*$",
                message.strip(),
                re.IGNORECASE,
            )
            if parent and parent.group(1).lower() not in str(
                filled["road_name"]
            ).lower():
                filled["road_name"] = (
                    f"{filled['road_name']}, "
                    f"{parent.group(1).strip().title()}"
                )

        missing = [
            slot
            for slot in SLOT_WAJIB.get(intent, [])
            if slot not in filled
        ]
        execution_context.set_context_value("filled_slots", filled)
        execution_context.set_context_value("missing_slots", missing)
        execution_context.set_context_value(
            "slot_extraction",
            {
                "status": "EXTRACTED",
                "found": found,
                "confidence": result.get("confidence"),
                "missing_slots": missing,
            },
        )
        self._missing = missing

    def _street_names(self, value):
        """Nama jalan yang disebut dalam nilai lokasi."""
        tokens = [
            token.strip(".,;:!?()\"'").lower()
            for token in value.split()
        ]
        stop = {
            "atau", "dan", "medan", "kelurahan", "kecamatan",
            "gang", "nomor", "nomer", "di", "jalan", "jl",
        }
        names = set()
        index = 0
        while index < len(tokens):
            if tokens[index] in ("jalan", "jl"):
                name = []
                index += 1
                while index < len(tokens) and tokens[index] not in stop:
                    name.append(tokens[index])
                    index += 1
                if name:
                    names.add(" ".join(name))
            else:
                index += 1
        return names

    def _is_location_replacement(self, existing, value):
        existing_streets = self._street_names(existing)
        new_streets = self._street_names(value)
        # Penggantian hanya bila dua-duanya menyebut jalan
        # dan jalannya tidak sama persis: koreksi ke jalan
        # lain, atau memilih satu dari dua jalan yang tadi
        # disebut sekaligus. Detail tanpa nama jalan
        # (kelurahan/kecamatan/nomor) adalah tambahan.
        return bool(
            existing_streets
            and new_streets
            and existing_streets != new_streets
        )

    def _clean_place_value(self, value):
        # "Jalan Untuk Jalan Thamrin Di Kota Medan": awalan
        # percakapan dan ekor kota bukan nama jalan.
        value = re.sub(
            r"^jalan\s+untuk\s+jalan\s+", "Jalan ",
            str(value), flags=re.IGNORECASE,
        )
        value = re.sub(
            r"\s+di\s+kota\s+medan\s*$", "",
            value, flags=re.IGNORECASE,
        )
        tokens = value.split()
        lowered = [
            token.strip(".,;:!?()\"'").lower() for token in tokens
        ]
        # Kata percakapan yang tidak pernah jadi bagian nama
        # jalan/wilayah: nilai dipotong sebelum kata ini.
        strong_stop = {
            "cemana", "gimana", "bagaimana", "sekalian",
            "urusannya", "urusan", "tanya", "nanya", "in",
            "at", "bang", "kak", "dong", "sih", "apa",
            "bisa", "boleh", "gak", "nggak", "tidak",
            "juga", "ya", "please", "tolong", "kelasnya",
            "kelas", "itu",
        }
        # Minimal satu kata nama sesudah awalan wilayah
        # ("Jalan", "Kelurahan", ...) harus tersisa.
        minimum = (
            2
            if lowered
            and lowered[0]
            in ("jalan", "jl", "kelurahan", "kecamatan", "gang")
            else 1
        )
        for index in range(minimum, len(tokens)):
            if lowered[index] in strong_stop:
                tokens = tokens[:index]
                lowered = lowered[:index]
                break
        # Kata penghubung yang menggantung di ekor sesudah
        # pemotongan ("Jalan Pasar II dan") ikut dibuang.
        weak_tail = {
            "dan", "atau", "di", "ke", "untuk", "yang",
            "kelas", "jalannya",
        }
        while len(tokens) > minimum and lowered[-1] in weak_tail:
            tokens.pop()
            lowered.pop()

        cleaned = []
        for token in tokens:
            suffix = ""
            while token and token[-1] in ",;":
                suffix = token[-1] + suffix
                token = token[:-1]
            if (
                not token
                or token.lower() in ("atau", "dan", "di", "ke")
                or any(char.isdigit() for char in token)
                or re.fullmatch(r"[IVX]+", token)
                or (token.isupper() and len(token) <= 4)
            ):
                cleaned.append(token + suffix)
            else:
                cleaned.append(
                    token[:1].upper() + token[1:] + suffix
                )
        return " ".join(cleaned)

    def _road_name_fallback(self, execution_context, context):
        text = (execution_context.current_message or {}).get(
            "text"
        ) or ""
        match = re.search(
            r"\b(?:jalan|jl)\.?\s+"
            r"([A-Za-z][A-Za-z.'-]*(?:\s+[A-Za-z][A-Za-z.'-]*)*)",
            text,
            re.IGNORECASE,
        )
        if match:
            # Potong kata sesudah nama jalan, misalnya
            # "jalan sutomo medan itu kelas jalannya apa".
            words = []
            for word in match.group(1).split():
                if word.lower().strip(".") in (
                    "medan",
                    "di",
                    "itu",
                    "apa",
                    "kelas",
                    "fungsi",
                    "jalannya",
                    "bang",
                    "kak",
                    "cemana",
                    "gimana",
                    "sekalian",
                    "dan",
                    "tanya",
                    "urusannya",
                    "in",
                    "at",
                ):
                    break
                words.append(word.strip("."))
            if words:
                return self._clean_place_value(
                    "Jalan " + " ".join(words)
                )

        # Fragmen jawaban pertanyaan road_name tanpa kata
        # "jalan", misalnya user menjawab "Ngumban Surbakti".
        question = context.get("last_bot_question") or {}
        answer = text.strip(" .?!")
        if (
            question.get("slot") == "road_name"
            and answer
            and len(answer.split()) <= 5
            and "?" not in text
        ):
            return self._clean_place_value(answer)
        return None

    def _keep_activity_detail(
        self, value, found_value, activity_before, action, text
    ):
        # Kata penjelas tepat sesudah kata kegiatan, hanya
        # bila nilai kegiatan baru terisi/dikoreksi giliran
        # ini: "ruko dua lantai", "gudang pupuk",
        # "bengkel motor", "hotel bintang tiga".
        just_set = found_value and (
            activity_before is None
            or action in ("CORRECT_INFORMATION", "NEW_REQUEST")
            or found_value.lower()
            not in (activity_before or "").lower()
        )
        if just_set:
            match = re.search(
                r"\b" + re.escape(found_value) + r"\b",
                text,
                re.IGNORECASE,
            )
            if match:
                stop_words = {
                    "di", "ke", "dari", "untuk", "dengan",
                    "yang", "dan", "atau", "sebesar", "luas",
                    "seluas", "luasnya",
                    "bang", "kak", "pak", "bu", "itu", "ini",
                    "apa", "bisa", "boleh", "gimana",
                    "bagaimana", "ya", "dong", "sih", "juga",
                    "ada", "mau", "ingin", "rencana",
                    "rencananya", "nanti", "kalau", "jika",
                    "apakah", "mohon", "tolong", "saya",
                    "kami", "kita", "anda", "tersebut",
                    "dekat", "sebelah", "depan", "belakang",
                    "samping", "pinggir", "sekitar", "arah",
                    "menuju", "jalan", "jl", "kelurahan",
                    "kecamatan", "gang", "gg", "medan",
                    "saja", "aja", "dulu", "lagi", "kok",
                    "lah", "kan", "tuh", "nih", "deh",
                }
                qualifier = []
                rest = text[match.end() :]
                for word in rest.split():
                    word = word.strip(".,;:!?()\"'")
                    if (
                        not word
                        or len(qualifier) >= 3
                        or word.lower() in stop_words
                        or not re.fullmatch(
                            r"[A-Za-z][A-Za-z.'-]*|\d+", word
                        )
                    ):
                        break
                    qualifier.append(word)
                detail = " ".join(qualifier)
                if detail and detail.lower() not in value.lower():
                    value = f"{value} {detail}"

        # Detail lain yang disebut user di pesan ini, juga
        # bila menyusul di giliran berikutnya: luas tanah
        # dan jenis usaha. Ditambahkan dengan koma, tidak
        # pernah diduplikasi.
        number_words = (
            r"(?:satu|dua|tiga|empat|lima|enam|tujuh|delapan|"
            r"sembilan|sepuluh|sebelas|belas|puluh|ratus|ribu|"
            r"seratus|seribu|sejuta|"
            r"juta|setengah|seperempat|koma)"
        )
        patterns = [
            r"(?:luas(?:nya)?|seluas)\s+"
            r"(?:(?:tanah|lahan|bangunan)(?:nya)?\s+)?"
            r"[\d][\d.,]*\s*"
            r"(?:meter persegi|m2|m²|hektar|ha)\b",
            # Luas dengan angka ejaan: "luas tanah seribu dua
            # ratus meter persegi" dulu hilang dari rangkuman
            # karena polanya hanya menerima angka digit.
            r"(?:luas(?:nya)?|seluas)\s+"
            r"(?:(?:tanah|lahan|bangunan)(?:nya)?\s+)?"
            + number_words
            + r"(?:\s+"
            + number_words
            + r"){0,7}\s+"
            r"(?:meter persegi|m2|m²|hektar|ha)\b",
            r"usaha\s+[A-Za-z][A-Za-z ]*?"
            r"(?=[.,;!?]|$|\s+(?:di|yang|dengan|untuk|bang|kak)\b)",
            # Detail ukuran/jumlah yang dulu hilang dari
            # rangkuman: dimensi, lebar depan, KDB/KLB,
            # parkir, unit/kamar, tinggi, are, basement,
            # rooftop, luas rentang/pecahan.
            r"(?:ukuran(?:nya)?|dimensi)\s+\d+[\d.,]*\s*"
            r"(?:x|kali)\s*\d+[\d.,]*\s*(?:meter|m)?\b",
            r"\d+[\d.,]*\s*(?:x|kali)\s*\d+[\d.,]*\s*meter\b",
            r"lebar\s+depan(?:nya)?\s+\d+[\d.,]*\s*meter\b",
            r"\b(?:kdb|klb)\s+\d+[\d.,]*\s*(?:persen|%)?\b",
            r"parkir(?:an)?\s+(?:untuk\s+)?\d+\s*"
            r"(?:mobil|motor|kendaraan)\b",
            r"\d+\s*(?:unit|kamar)\b",
            r"tinggi(?:nya)?\s+(?:bangunan\s+)?\d+[\d.,]*\s*"
            r"meter\b",
            r"\d+[\d.,]*\s*are\b",
            r"(?:setengah|seperempat)\s+hektar\b",
            r"(?:luas(?:nya)?\s+)?(?:sekitar\s+)?"
            r"\d+[\d.,]*\s*-\s*\d+[\d.,]*\s*"
            r"(?:meter persegi|m2|m²)\b",
            r"\bbasement\b",
            r"\brooftop\b",
        ]
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if not match:
                continue
            detail = " ".join(match.group(0).split())
            if len(detail.split()) > 12:
                continue
            if detail.lower() not in value.lower():
                value = f"{value}, {detail}"
        return value

    def next(
        self,
        execution_context: ExecutionContext,
    ) -> StateOutcome:
        return {
            "status": ExecutionResult.SUCCESS,
            "next_state": (
                "slot_question" if self._missing else "task_confirm"
            ),
        }
