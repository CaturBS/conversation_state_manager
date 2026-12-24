import json
from pathlib import Path


class PatternDictionary:
    """Kamus pola dari file JSON per kategori di patterns/."""

    def __init__(self, patterns_dir=None):
        if patterns_dir is None:
            patterns_dir = Path(__file__).parent / "patterns"
        self._dictionary = {}
        pattern_id = 1
        for path in sorted(Path(patterns_dir).glob("*.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            patterns = []
            for pattern in data["patterns"]:
                patterns.append({
                    "id": pattern_id,
                    "expression": pattern["expression"],
                    "match_type": pattern["match_type"],
                })
                pattern_id += 1
            self._dictionary[data["category"]] = patterns

    def get_dictionary(self):
        return self._dictionary
