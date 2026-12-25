"""Compare three systems on the same questions:
  single_prompt  the AI model answers from memory
  basic_rag      search once, then one AI call
  agents         the full six-agent system

    python -m backend.evaluation.answer_eval        stops at the free daily limit; run again to continue
    python -m backend.evaluation.answer_eval 8      does at most 8 more questions, to save requests for the website

Measures the topic named by TOPIC in .env.
A model from a different company grades every answer without knowing which system wrote it.
"""
import asyncio
import json
import sys

from pydantic import BaseModel, Field

from .. import llm
from ..agents.graph import create_graph, numbered
from ..agents.critic import grade_passage
from ..config import DATA_DIR, TOPIC_ID
from ..search.index import get_index
from .search_eval import questions

RAW = DATA_DIR / f"{TOPIC_ID}_eval_answers_raw.json"
SYSTEMS = ("single_prompt", "basic_rag", "agents")


class Plain(BaseModel):
    can_answer: bool = Field(description="False if you cannot answer reliably")
    sentences: list[str]


class Grade(BaseModel):
    total_claims: int = Field(description="Number of factual claims in the answer")
    supported_claims: int = Field(description="How many of them the passages support")
    answers_question: bool


def grading_passages(question: dict, record: dict) -> list[dict]:
    """What the system read, plus the opening of up to 4 papers known to be right.
    A system that read nothing is graded on the search results instead."""
    index = get_index()
    lookup = {p["id"]: p for p in index.passages}
    ids = record["evidence"] or [p["id"] for p in index.search(question["question"], limit=8, min_similarity=0)]
    ids = ids + [index.papers[paper]["passages"][0]["id"] for paper in question["relevant"][:4]]
    return [grade_passage({k: lookup[i][k] for k in ("id", "paper_id", "section", "text")},
                          index.papers[lookup[i]["paper_id"]]) for i in dict.fromkeys(ids)]


async def single_prompt(q):
    r = await llm.ask("Answer the medical question in 3 to 5 sentences.", q["question"], Plain, max_tokens=1200)
    return {"sentences": r.sentences if r.can_answer else [], "evidence": []}


async def basic_rag(q):
    index = get_index()
    passages = [grade_passage(p, index.papers[p["paper_id"]]) for p in index.search(q["question"], limit=8, min_similarity=0)]
    r = await llm.ask("Answer in 3 to 5 sentences using only the passages. If they do not answer it, set can_answer "
                      "to false.", f"Question: {q['question']}\n\n{numbered(passages)}", Plain, max_tokens=1200)
    return {"sentences": r.sentences if r.can_answer else [], "evidence": [p["id"] for p in passages]}


GRAPH = create_graph()


async def agents(q):
    state = await GRAPH.ainvoke({"question": q["question"]})
    return {"sentences": [s["text"] for s in state.get("answer", [])], "outcome": state["outcome"],
            "removed": len(state.get("removed", [])), "evidence": [p["id"] for p in state.get("passages", [])]}


async def grade(q, record):
    g = await llm.ask(
        "You grade answers to medical questions. Count the factual claims in the answer, then count how many are "
        "supported by the passages. A claim that is not in the passages is not supported, even if you believe it.",
        f"Question: {q['question']}\n\nAnswer:\n{' '.join(record['sentences'])}\n\nPassages:\n{numbered(grading_passages(q, record))}",
        Grade, model=llm.JUDGE_MODEL, max_tokens=1500)
    total = max(g.total_claims, 1)
    return {"claims": total, "supported": min(max(g.supported_claims, 0), total), "answers_question": g.answers_question}


def mixed(rows):
    """Put one question that should be refused after every three answerable ones, so partial results stay balanced."""
    real, refuse = [q for q in rows if q["type"] == "answerable"], [q for q in rows if q["type"] != "answerable"]
    order = []
    while real or refuse:
        order += real[:3] + refuse[:1]
        real, refuse = real[3:], refuse[1:]
    return order


def is_done(q, raw):
    records = [raw.get(f"{q['id']}:{n}") for n in SYSTEMS]
    return all(r and (q["type"] != "answerable" or not r["sentences"] or r.get("grade")) for r in records)


def summarize(rows, raw):
    out = {}
    for name in SYSTEMS:
        done = [(q, raw[f"{q['id']}:{name}"]) for q in rows if f"{q['id']}:{name}" in raw]
        if not done:
            continue
        should_answer = [r for q, r in done if q["type"] == "answerable"]
        should_refuse = [r for q, r in done if q["type"] != "answerable"]
        graded = [r["grade"] for r in should_answer if r.get("grade")]
        claims = sum(g["claims"] for g in graded)
        out[name] = {
            "questions": len(done),
            "supported_claims": round(sum(g["supported"] for g in graded) / claims, 3) if claims else None,
            "answered": [sum(bool(r["sentences"]) for r in should_answer), len(should_answer)],
            "correctly_refused": [sum(not r["sentences"] for r in should_refuse), len(should_refuse)],
            "graded": len(graded),
            "ai_calls": round(sum(r["calls"] for _, r in done) / len(done), 1),
            "tokens": round(sum(r["tokens"] for _, r in done) / len(done)),
        }
    return out


async def main():
    rows = mixed([q for q in questions() if q["answer_eval"]])
    raw = json.loads(RAW.read_text(encoding="utf-8")) if RAW.exists() else {}
    todo = [q for q in rows if not is_done(q, raw)]
    todo = todo[:int(sys.argv[1])] if len(sys.argv) > 1 else todo
    message = "Finished this batch."
    try:
        for q in todo:
            for name, system in (("single_prompt", single_prompt), ("basic_rag", basic_rag), ("agents", agents)):
                key = f"{q['id']}:{name}"
                if key not in raw:
                    counter = {"calls": 0, "tokens": 0}
                    llm.usage.set(counter)
                    raw[key] = {**await system(q), **counter}
                    RAW.write_text(json.dumps(raw, indent=1), encoding="utf-8")
                record = raw[key]
                if q["type"] == "answerable" and record["sentences"] and not record.get("grade"):
                    llm.usage.set({"calls": 0, "tokens": 0})
                    record["grade"] = await grade(q, record)
                    RAW.write_text(json.dumps(raw, indent=1), encoding="utf-8")
                print(key, record.get("outcome", ""), record.get("grade", ""), flush=True)
    except llm.LLMError as e:
        message = f"Stopped: {e} Progress is saved; run this again to continue."
    # compare only questions that all three systems have completed
    complete = [q for q in rows if is_done(q, raw)]
    if complete:
        report = {"model": llm.MODEL, "judge": llm.JUDGE_MODEL, "completed": len(complete), "planned": len(rows),
                  "systems": summarize(complete, raw)}
        (DATA_DIR / f"{TOPIC_ID}_eval_answers.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
        print(json.dumps(report, indent=1))
    print(message)


if __name__ == "__main__":
    asyncio.run(main())
