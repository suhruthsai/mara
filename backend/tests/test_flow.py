"""Runs the full agent graph and the API with a simulated AI model and a small fake paper index."""
import pytest
from fastapi.testclient import TestClient

from backend import llm
from backend.agents import graph as g
from backend.agents.state import Checks, Draft, NewQuery, SearchPlan, Synthesis
from backend.api import main

TEXT = "Metformin reduced HbA1c by 1.1% compared with placebo in this study."


class FakeIndex:
    def __init__(self, n=4, kind="Randomized trial"):
        self.papers = {f"P{i}": {"title": f"Paper {i}", "year": 2020, "journal": "J", "url": "u", "authors": "A",
                                 "study_type": kind, "sample_size": 10} for i in range(n)}
        self.searches = 0

    def search(self, queries, limit):
        self.searches += 1
        return [{"id": f"{p}-0", "paper_id": p, "section": "Results", "text": TEXT, "similarity": .8} for p in self.papers]


@pytest.fixture
def world(monkeypatch):
    calls = []
    replies = {
        SearchPlan: {"in_scope": True, "queries": ["metformin"]},
        NewQuery: {"query": "biguanide"},
        Synthesis: {"can_answer": True, "findings": [{"text": "HbA1c fell 1.1%", "sources": [1]}], "disagreements": [
            {"topic": "t", "side_a": {"claim": "a", "sources": [1]}, "side_b": {"claim": "b", "sources": [99]},
             "possible_reason": "r"}]},
        Draft: {"sentences": [{"text": "Metformin lowered HbA1c by 1.1%.", "sources": [1]},
                              {"text": "It lowered HbA1c by 9%.", "sources": [1]}]},
        Checks: {"checks": [{"sentence": n, "verdict": "supported", "evidence": ["1.1"], "reason": "ok"} for n in (1, 2)]},
    }

    async def ask(system, user, schema, **_):
        calls.append(schema)
        reply = replies[schema]
        if isinstance(reply, Exception):
            raise reply
        return schema.model_validate(reply)

    index, opened = FakeIndex(), []
    monkeypatch.setattr(llm, "ask", ask)
    monkeypatch.setattr(g, "get_index", lambda topic_id: opened.append(topic_id) or index)

    class World:
        pass
    w = World()
    w.calls, w.replies, w.index, w.opened = calls, replies, index, opened
    w.use = lambda i: monkeypatch.setattr(g, "get_index", lambda topic_id: i)
    return w


def ask_ws(question="Does metformin lower HbA1c?", origin="http://localhost:3000", **extra):
    events = []
    with TestClient(main.app).websocket_connect("/ws/ask", headers={"origin": origin}) as ws:
        ws.send_json({"question": question, **extra})
        while True:
            events.append(ws.receive_json())
            if events[-1]["type"] in ("result", "error"):
                return events


def test_good_question_uses_four_ai_calls_and_drops_the_invented_number(world):
    events = ask_ws()
    result = events[-1]
    assert result["outcome"] == "answered"
    assert [s["text"] for s in result["answer"]] == ["Metformin lowered HbA1c by 1.1%."]
    assert "9" in result["removed"][0]["reason"]
    assert len(world.calls) == 4
    assert result["disagreements"] == []  # one side had no real source
    started = [e["agent"] for e in events if e["type"] == "started"]
    assert started == ["search", "critic", "reflection", "synthesis", "writer", "verifier"]


@pytest.mark.parametrize("a, b, shown", [
    ([1], [2], (["P0-0"], ["P1-0"])),          # two different papers
    ([1], [1], None),                          # the same passage
    ([1], [3], None),                          # two passages of the same paper
    ([1], [3, 2], None),                       # one side has no paper of its own
    ([1, 2], [2, 4], (["P0-0"], ["P2-0"])),    # the shared paper is left out
])
def test_a_paper_cannot_disagree_with_itself(world, a, b, shown):
    index = FakeIndex()
    passages = index.search([], 8)
    passages.insert(2, {**passages[0], "id": "P0-1"})  # order: P0-0, P1-0, P0-1, P2-0, P3-0
    index.search = lambda queries, limit: passages
    world.use(index)
    world.replies[Synthesis]["disagreements"] = [
        {"topic": "t", "side_a": {"claim": "a", "sources": a}, "side_b": {"claim": "b", "sources": b}, "possible_reason": "r"}]
    found = [(d["side_a"]["sources"], d["side_b"]["sources"]) for d in ask_ws()[-1]["disagreements"]]
    assert found == ([shown] if shown else [])


def test_off_topic_question_stops_after_one_call(world):
    world.replies[SearchPlan] = {"in_scope": False, "queries": []}
    assert ask_ws("What is the best treatment for asthma?")[-1]["outcome"] == "out_of_scope"
    assert len(world.calls) == 1


@pytest.mark.parametrize("index", [FakeIndex(0), FakeIndex(2), FakeIndex(5, "Narrative review")])
def test_weak_evidence_searches_once_more_then_refuses(world, index):
    world.use(index)
    result = ask_ws()[-1]
    assert result["outcome"] == "not_enough_evidence" and not result["answer"]
    assert index.searches == 2 and world.calls == [SearchPlan, NewQuery]


def test_refuses_when_passages_do_not_answer(world):
    world.replies[Synthesis] = {"can_answer": False, "findings": [], "disagreements": []}
    assert ask_ws()[-1]["outcome"] == "not_enough_evidence"


def test_refuses_when_nothing_passes_verification(world):
    world.replies[Checks] = {"checks": []}
    result = ask_ws()[-1]
    assert result["outcome"] == "not_enough_evidence" and len(result["removed"]) == 2


@pytest.mark.parametrize("question", ["", "hi", "x" * 301])
def test_question_length_is_limited(world, question):
    assert ask_ws(question)[-1]["type"] == "error" and not world.calls


def test_other_websites_cannot_connect(world):
    with pytest.raises(Exception):
        ask_ws(origin="https://evil.example")
    assert not world.calls


def test_internal_errors_are_not_shown(world):
    world.replies[SearchPlan] = RuntimeError("secret detail")
    assert "secret" not in ask_ws()[-1]["message"]
    world.replies[SearchPlan] = llm.LLMError("Friendly message")
    assert ask_ws()[-1]["message"] == "Friendly message"


def test_each_topic_searches_its_own_papers(world):
    ask_ws(topic="asthma")
    ask_ws()
    assert world.opened == ["asthma", "type2_diabetes"]


def test_out_of_scope_message_names_the_chosen_topic(world):
    world.replies[SearchPlan] = {"in_scope": False, "queries": []}
    assert "asthma" in ask_ws(topic="asthma")[-1]["message"]


@pytest.mark.parametrize("topic", ["cancer", "../.env", "", None, ["asthma"]])
def test_unknown_topics_are_refused(world, topic):
    assert ask_ws(topic=topic)[-1]["type"] == "error" and not world.calls


def test_api_refuses_unknown_topics():
    client = TestClient(main.app)
    assert [t["id"] for t in client.get("/topics").json()] == ["type2_diabetes", "asthma"]
    assert client.get("/papers", params={"topic": "../../.env"}).status_code == 404
    assert client.get("/evaluation", params={"topic": "cancer"}).status_code == 404


def test_a_bare_topic_gets_questions_and_uses_no_ai(world):
    result = ask_ws("type 2 diabetes")[-1]
    assert result["outcome"] == "topic_only" and len(result["suggestions"]) == 3
    assert not world.calls and result["usage"]["calls"] == 0
