"""Measure search quality. Needs no AI key.

    python -m backend.evaluation.search_eval asthma
"""
import json
import sys
from functools import lru_cache

from ..config import DATA_DIR, ROOT, TOPIC_ID
from ..search.index import MIN_SIMILARITY, get_index


# name in the report: (search mode, use synonyms)
METHODS = {"keyword": ("keyword", False), "semantic": ("semantic", False),
           "hybrid": ("hybrid", False), "hybrid_synonyms": ("hybrid", True)}


def questions(topic_id: str = TOPIC_ID, suffix: str = "") -> list[dict]:
    path = ROOT / "topics" / f"{topic_id}_questions{suffix}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def score(results: list[dict], relevant: set[str]) -> dict:
    papers = list(dict.fromkeys(r["paper_id"] for r in results))
    ranks = [i for i, p in enumerate(papers, 1) if p in relevant]
    return {"found": bool(ranks), "first_rank": 1 / ranks[0] if ranks else 0.0,
            "recall": len(ranks) / min(len(relevant), len(papers) or 1)}


def measure(index, rows: list[dict], method: str) -> dict:
    mode, synonyms = METHODS[method]
    scores = [score(index.search(q["question"], limit=8, mode=mode, synonyms=synonyms), set(q["relevant"])) for q in rows]
    average = lambda key: round(sum(s[key] for s in scores) / len(scores), 3)  # noqa: E731
    return {"hit_rate": average("found"), "mrr": average("first_rank"), "recall": average("recall"),
            "missed": [q["question"] for q, s in zip(rows, scores) if not s["found"]]}


def main(topic_id: str = TOPIC_ID):
    index, rows = get_index(topic_id), questions(topic_id)
    embed_one = lru_cache(maxsize=None)(lambda text: index_embed([text])[0])
    index_embed, index.embed = index.embed, lambda texts: [embed_one(t) for t in texts]

    real = [q for q in rows if q["type"] == "answerable"]
    new = questions(topic_id, "_new")  # written before the synonyms, in everyday words and brand names
    report = {"questions": len(real), "min_similarity": MIN_SIMILARITY, "modes": {},
              "new_questions": {"questions": len(new), "modes": {}}}
    for method in METHODS:
        report["modes"][method] = measure(index, real, method)
        print(method, report["modes"][method], flush=True)
        if new:
            report["new_questions"]["modes"][method] = measure(index, new, method)
            print("   new questions:", report["new_questions"]["modes"][method], flush=True)

    # how well does the relevance cut-off separate real questions from off-topic ones?
    top = {q["id"]: (index.search(q["question"], limit=1, min_similarity=0) or [{"similarity": 0}])[0]["similarity"] for q in rows}
    for kind in ("answerable", "not_in_papers", "off_topic"):
        values = sorted(top[q["id"]] for q in rows if q["type"] == kind)
        report[f"similarity_{kind}"] = [values[0], values[len(values) // 2], values[-1]]
        print(kind, "similarity lowest / middle / highest:", report[f"similarity_{kind}"])
    kept = [len(index.search(q["question"], limit=8)) for q in real]
    print("passages kept per real question (lowest):", min(kept))
    (DATA_DIR / f"{topic_id}_eval_search.json").write_text(json.dumps(report, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main(*sys.argv[1:2])
