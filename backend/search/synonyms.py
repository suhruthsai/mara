"""Turns everyday words into the medical words papers use, such as "irregular heartbeat" into "atrial fibrillation"."""
import re


class Synonyms:
    def __init__(self, table: dict[str, str]):
        """Keys are patterns for everyday wording. Values are the medical words to add."""
        self.rules = [(re.compile(rf"\b(?:{pattern})\b", re.IGNORECASE), words) for pattern, words in table.items()]

    def expand(self, query: str) -> str | None:
        """The query with medical words added, or None if there is nothing to add."""
        have = set(re.findall(r"[a-z0-9-]+", query.lower()))
        extra = []
        for pattern, words in self.rules:
            if pattern.search(query):
                extra += [w for w in words.split() if w.lower() not in have]
                have.update(words.lower().split())
        return f"{query} {' '.join(extra)}" if extra else None
