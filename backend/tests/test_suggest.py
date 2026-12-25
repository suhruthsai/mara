"""Topic-only input gets question ideas, real questions never do, and saved examples match their paper."""
import json

import pytest

from backend.config import ROOT, load_example, load_papers, load_topic
from backend.suggest import suggest

TOPICS = ["type2_diabetes", "asthma"]


def questions(topic_id):
    files = sorted((ROOT / "topics").glob(f"{topic_id}_questions*.json"))
    return [q for f in files for q in json.loads(f.read_text(encoding="utf-8"))]


@pytest.mark.parametrize("topic, text", [
    ("type2_diabetes", t) for t in ("type 2 diabetes", "Type 2 Diabetes?", "diabetes", "T2DM treatment", "metformin",
                                    "research papers about diabetes", "insulin for type 2 diabetes", "Ozempic", "diet", "SGLT2 inhibitors")
] + [("asthma", t) for t in ("asthma", "Asthma treatment", "inhalers", "omalizumab", "breathing exercises", "steroid tablets")])
def test_a_bare_topic_gets_suggestions(topic, text):
    assert suggest(text, load_topic(topic))


@pytest.mark.parametrize("topic", TOPICS)
def test_real_questions_are_never_stopped(topic):
    extra = load_topic(topic)["examples"] + ["type 1 diabetes", "gestational diabetes", "metformin kidney safety", "lung cancer",
                                             "What is asthma?", "metformin versus insulin"]
    assert [q for q in [q["question"] for q in questions(topic)] + extra if suggest(q, load_topic(topic))] == []


@pytest.mark.parametrize("topic", TOPICS)
def test_suggested_questions_are_ones_the_papers_can_answer(topic):
    known = {q["question"] for q in questions(topic) if (q.get("kind") or q.get("type")) == "answerable"}
    offered = {q for s in load_topic(topic)["suggestions"] for q in s["questions"]}
    assert offered <= known
    assert not [q for q in offered if suggest(q, load_topic(topic))]


@pytest.mark.parametrize("topic", TOPICS)
def test_the_saved_example_matches_a_real_paper(topic):
    example = load_example(topic)
    passage, sentence = example["passage"], example["sentence"]
    paper = next(p for p in load_papers(topic) if p["id"] == passage["paper_id"])
    assert (paper["title"], paper["year"]) == (passage["title"], passage["year"])
    assert sentence["verdict"] == "supported"
    for quote in sentence["quotes"]:
        assert quote["source"] == passage["id"] and quote["text"] in passage["text"]
        assert quote["text"] in " ".join(json.dumps(paper, ensure_ascii=False).split())
