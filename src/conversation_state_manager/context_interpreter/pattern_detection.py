
import re


# ============================================================
# TEXT NORMALIZATION AND OFFSET MAPPING
# ============================================================

def _normalize_with_offset_map(text: str):
    """
    Membuat temporary text lowercase dan pemetaan offset
    kembali ke teks asli.

    Setiap karakter hasil lowercase menyimpan posisi karakter
    asalnya.

    Returns:
        normalized_text
        original_starts
        original_ends
    """

    normalized_parts = []
    original_starts = []
    original_ends = []

    for index, char in enumerate(text):
        lowered = char.lower()

        normalized_parts.append(lowered)

        for _ in lowered:
            original_starts.append(index)
            original_ends.append(index + 1)

    return (
        "".join(normalized_parts),
        original_starts,
        original_ends,
    )


# ============================================================
# WORD AND PHRASE MATCHING
# ============================================================

def _compile_exact_pattern(expression: str, match_type: str):
    """
    Membuat regex untuk WORD atau PHRASE.
    """

    words = expression.split()

    if match_type == "WORD":

        if len(words) != 1:
            raise ValueError(
                f"Pattern WORD harus terdiri dari satu kata: {expression}"
            )

        body = re.escape(words[0].lower())

    elif match_type == "PHRASE":

        if len(words) < 2:
            raise ValueError(
                f"Pattern PHRASE harus terdiri dari minimal dua kata: {expression}"
            )

        body = r"\s+".join(
            re.escape(word.lower())
            for word in words
        )

    else:
        raise ValueError(
            f"Match type tidak didukung: {match_type}"
        )

    # Lookahead memungkinkan overlapping patterns.
    # \w menggunakan karakter kata Unicode.
    regex = rf"(?=(?<!\w)({body})(?!\w))"

    return re.compile(regex)


# ============================================================
# CONSTRUCTION MATCHING
# ============================================================

def _find_word_occurrences(text: str, word: str):
    """
    Menemukan seluruh posisi kemunculan satu kata utuh.
    """

    regex = re.compile(
        rf"(?<!\w){re.escape(word)}(?!\w)"
    )

    return [
        (match.start(), match.end())
        for match in regex.finditer(text)
    ]


def _find_construction_matches(text: str, expression: str):
    format_regex = (
        r"(\w+)\s*(\.\.\.)\s*([,;:]?)\s*(\w+)\s*(\.\.\.)"
    )

    format_match = re.fullmatch(format_regex, expression)

    if not format_match:
        raise ValueError(
            f"Format CONSTRUCTION tidak valid: {expression}"
        )

    word1, _, delimiter, word2, _ = format_match.groups()
    construction_regex = (
        rf"\b{re.escape(word1)}\b"
        rf"[^\r\n]*?"
        rf"\b{re.escape(word2)}\b"
        rf"[^,;.!?\r\n]*"
    )

    regex = re.compile(construction_regex)

    return [
        (match.start(), match.end())
        for match in regex.finditer(text)
    ]


# ============================================================
# PATTERN DETECTOR
# ============================================================

class PatternDetector:

    def __init__(self, dictionary_manager):
        self._dictionary_manager = dictionary_manager

    def detect(self, original_text: str) -> list[dict]:

        if not isinstance(original_text, str):
            raise TypeError(
                "Pesan harus berupa string."
            )

        if not original_text:
            return []

        (
            normalized_text,
            original_starts,
            original_ends,
        ) = _normalize_with_offset_map(original_text)

        dictionary = self._dictionary_manager.get_dictionary()

        detected_patterns = []

        for category_code, patterns in dictionary.items():

            for pattern in patterns:

                pattern_id = pattern["id"]
                expression = pattern["expression"]
                match_type = pattern["match_type"]

                if match_type in ("WORD", "PHRASE"):

                    regex = _compile_exact_pattern(
                        expression,
                        match_type,
                    )

                    normalized_matches = (
                        regex.finditer(normalized_text)
                    )

                    for match in normalized_matches:

                        normalized_start = match.start(1)
                        normalized_end = match.end(1)

                        original_start = original_starts[
                            normalized_start
                        ]

                        original_end = original_ends[
                            normalized_end - 1
                        ]

                        detected_patterns.append({
                            "pattern_id": pattern_id,
                            "category": category_code,
                            "expression": expression,
                            "match_type": match_type,
                            "matched_text": original_text[
                                original_start:original_end
                            ],
                            "start": original_start,
                            "end": original_end,
                        })

                elif match_type == "CONSTRUCTION":

                    matches = _find_construction_matches(
                        normalized_text,
                        expression,
                    )

                    for normalized_start, normalized_end in matches:

                        original_start = original_starts[
                            normalized_start
                        ]

                        original_end = original_ends[
                            normalized_end - 1
                        ]

                        detected_patterns.append({
                            "pattern_id": pattern_id,
                            "category": category_code,
                            "expression": expression,
                            "match_type": match_type,
                            "matched_text": original_text[
                                original_start:original_end
                            ],
                            "start": original_start,
                            "end": original_end,
                        })

                else:
                    raise ValueError(
                        f"Match type tidak dikenal: {match_type}"
                    )

        # Urutkan berdasarkan posisi pada teks asli.
        detected_patterns.sort(
            key=lambda item: (
                item["start"],
                item["end"],
                item["pattern_id"],
                item["category"],
            )
        )

        return detected_patterns
