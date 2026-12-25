"""BM25 keyword search. Finds exact terms, such as drug names, that meaning-based search can blur."""
import math
import re
from collections import Counter, defaultdict

STOP = set("a an and are as at be been but by can do does for from had has have how in into is it its may of on or "
           "than that the their there these this to was were what when which who why will with would".split())


def tokenize(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", text.lower())
    tokens = []
    for w in words:
        if w in STOP:
            continue
        # light plural handling: inhibitors -> inhibitor
        tokens.append(w[:-1] if len(w) > 4 and w.endswith("s") and not w.endswith(("ss", "is", "us")) else w)
        if "-" in w:
            tokens += [p for p in w.split("-") if len(p) > 2 and p not in STOP]
    return tokens


class BM25:
    def __init__(self, texts: list[str], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.lengths = []
        self.postings = defaultdict(list)
        for i, text in enumerate(texts):
            counts = Counter(tokenize(text))
            self.lengths.append(sum(counts.values()))
            for word, n in counts.items():
                self.postings[word].append((i, n))
        self.size = len(texts)
        self.average = sum(self.lengths) / max(self.size, 1)

    def search(self, query: str, limit: int) -> list[int]:
        scores = defaultdict(float)
        for word in set(tokenize(query)):
            hits = self.postings.get(word, [])
            idf = math.log(1 + (self.size - len(hits) + 0.5) / (len(hits) + 0.5))
            for i, n in hits:
                norm = self.k1 * (1 - self.b + self.b * self.lengths[i] / self.average)
                scores[i] += idf * n * (self.k1 + 1) / (n + norm)
        return sorted(scores, key=lambda i: (-scores[i], i))[:limit]
