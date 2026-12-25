"""Spots when someone types only a topic, such as "type 2 diabetes", and offers real questions instead.

Plain code, so it is instant and uses no AI requests.
"""
import re

FILLER = r"\b(?:treatments?|treating|therap(?:y|ies)|medicines?|medications?|drugs?|research|stud(?:y|ies)|papers?|articles?|information|info|about|for|in|on|of|and|the|with)\b"


def suggest(text: str, topic: dict) -> list[str]:
    """Questions to offer, or an empty list if the text already asks something specific."""
    rest = re.sub(r"[^\w\s-]", " ", text.lower())
    rest = re.sub(rf"\b(?:{topic['topic_words']})\b", " ", rest)
    rest = " ".join(re.sub(FILLER, " ", rest).split())
    for s in topic["suggestions"]:
        if re.fullmatch(s["when"], rest):
            return s["questions"]
    return []
