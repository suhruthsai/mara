"""Verifier: checks each sentence against all the evidence found, and corrects citations. Code has the last word, not the model."""
import re

NUMBER = re.compile(r"\d+(?:\.\d+)?")


def normal(text: str) -> str:
    text = text.lower().replace("\u00b7", ".")
    text = re.sub(r"[\u2010-\u2015\u2212]", "-", text)
    text = re.sub(r"(?<=\d)[,\u2009\u202f\u00a0](?=\d{3}\b)", "", text)  # 1,451 -> 1451
    return " ".join(re.sub(r"[^\w.%<>=+-]", " ", text).split()).strip(" .")


def sentences_of(text: str) -> list[str]:
    return [t for t in re.split(r"(?<=[.!?])\s+(?=[A-Z])", text) if t]


def labelled(passages: list[dict]) -> str:
    """Give every source sentence an id. The model points to ids, so it can never alter or invent a quote."""
    return "\n\n".join(
        f"[{i}] {p['title']} ({p['study_type']}, {p['year']})\n"
        + "\n".join(f"{i}.{n} {text}" for n, text in enumerate(sentences_of(p["text"]), 1))
        for i, p in enumerate(passages, 1)
    )


def find_quotes(ids: list[str], passages: list[dict]) -> list[dict]:
    """Turn ids such as 2.4 into the exact source text. Ids that do not exist are ignored."""
    quotes = []
    for item in dict.fromkeys(ids):
        match = re.fullmatch(r"\[?(\d+)\.(\d+)\]?", item.strip())
        if not match:
            continue
        source, n = int(match[1]), int(match[2])
        if not 1 <= source <= len(passages):
            continue
        texts = sentences_of(passages[source - 1]["text"])
        if 1 <= n <= len(texts):
            quotes.append({"source": passages[source - 1]["id"], "text": texts[n - 1]})
    return quotes


def missing_numbers(sentence: str, passages: list[dict]) -> list[str]:
    """Numbers in the sentence that appear in none of its sources."""
    # digits inside names such as GLP-1, SGLT2 or "type 2" are not results
    plain = re.sub(r"\b[a-z]+-?\d+[a-z]*\b|\btype [12]\b", " ", normal(sentence))
    sources = " ".join(normal(p["title"] + " " + p["text"]) for p in passages)
    available = {float(n) for n in NUMBER.findall(sources)}
    return [n for n in NUMBER.findall(plain) if float(n) not in available]


def apply_checks(draft: list[dict], checks: list[dict], passages: list[dict]) -> tuple[list[dict], list[dict]]:
    by_sentence = {c["sentence"]: c for c in checks}
    kept, removed = [], []
    for i, sentence in enumerate(draft, 1):
        check = by_sentence.get(i)
        quotes = find_quotes(check["evidence"], passages) if check else []
        # The final citations are the passages that hold the supporting sentences, not the ones the Writer guessed.
        sources = list(dict.fromkeys(q["source"] for q in quotes))
        numbers = missing_numbers(sentence["text"], [p for p in passages if p["id"] in sources])
        if not check:
            verdict, reason = "unsupported", "This sentence was not checked."
        elif check["verdict"] == "unsupported":
            verdict, reason = "unsupported", check["reason"]
        elif not quotes:
            verdict, reason = "unsupported", "No supporting sentence was found in the papers."
        elif numbers:
            verdict, reason = "unsupported", f"These numbers are not in the source: {', '.join(numbers)}."
        else:
            verdict, reason = check["verdict"], check["reason"]
        (removed if verdict == "unsupported" else kept).append(
            {"text": sentence["text"], "verdict": verdict, "reason": reason, "sources": sources, "quotes": quotes})
    return kept, removed
