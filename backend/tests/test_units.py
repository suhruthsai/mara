import pytest

from backend.agents.critic import judge
from backend.agents.state import Checks, Synthesis
from backend.agents.verifier import apply_checks, find_quotes, labelled, missing_numbers
from backend.corpus.build import animal_only, split_words
from backend.corpus.evidence import sample_size, study_type
from backend.llm import strict_schema
from backend.config import load_topic
from backend.search.bm25 import BM25
from backend.search.index import Index
from backend.search.synonyms import Synonyms

SOURCE = {"id": "P1-0", "title": "Metformin trial", "study_type": "x", "year": 2020,
          "text": "Metformin reduced HbA1c by 1.1% compared with placebo in 451 patients. It was well tolerated."}
OTHER = {"id": "P2-0", "title": "Diet trial", "study_type": "x", "year": 2020,
         "text": "A low-carbohydrate diet led to weight loss at six months."}


def check(n=1, verdict="supported", evidence=("1.1",)):
    return {"sentence": n, "verdict": verdict, "evidence": list(evidence), "reason": "judged wrong"}


def draft(text="Metformin lowered HbA1c by 1.1%.", sources=(1,)):
    return [{"text": text, "sources": list(sources)}]


def test_supported_sentence_is_kept_with_its_quote_source():
    kept, removed = apply_checks(draft(), [check()], [SOURCE, OTHER])
    assert not removed
    assert kept[0]["quotes"] == [{"source": "P1-0", "text": SOURCE["text"].split(" It was")[0]}]


@pytest.mark.parametrize("sentence, checks, reason", [
    (draft(), [check(evidence=["1.9"])], "No supporting sentence"),
    (draft(), [check(verdict="unsupported")], "judged wrong"),
    (draft("Metformin lowered HbA1c by 2.5%."), [check()], "2.5"),
    (draft(), [], "not checked"),
    (draft(), [check(evidence=["2.1"])], "1.1"),  # the number is in paper 1, but the evidence points to paper 2
])
def test_model_approval_is_overruled(sentence, checks, reason):
    kept, removed = apply_checks(sentence, checks, [SOURCE, OTHER])
    assert not kept and reason in removed[0]["reason"]


def test_numbers_inside_names_are_not_treated_as_results():
    assert missing_numbers("GLP-1 drugs and SGLT2 inhibitors help in type 2 diabetes.", [OTHER]) == []
    assert missing_numbers("It helped 451 patients.", [SOURCE]) == []
    assert missing_numbers("It helped 1,451 patients.", [SOURCE]) != []


def test_wrong_citation_is_corrected():
    kept, _ = apply_checks(draft(sources=(2,)), [check()], [SOURCE, OTHER])
    assert kept[0]["sources"] == ["P1-0"]


def test_every_label_shown_to_the_model_leads_back_to_the_exact_sentence():
    shown = labelled([SOURCE, OTHER])
    for label, text in [("1.2", "It was well tolerated."), ("2.1", OTHER["text"])]:
        assert f"{label} {text}" in shown
        assert find_quotes([label], [SOURCE, OTHER])[0]["text"] == text


@pytest.mark.parametrize("bad", ["", "abc", "0.1", "1.0", "3.1", "-1.1", "1.99"])
def test_bad_sentence_ids_are_ignored(bad):
    assert find_quotes([bad], [SOURCE, OTHER]) == []


@pytest.mark.parametrize("title, abstract, types, expected", [
    ("X: a systematic review", "", [], "Systematic review"),
    ("X in adults", "", ["Randomized Controlled Trial"], "Randomized trial"),
    ("X in adults", "A retrospective cohort of patients", [], "Observational study"),
    ("X: an overview", "", ["review-article"], "Narrative review"),
    ("X", "", [], "Other"),
])
def test_study_type(title, abstract, types, expected):
    assert study_type(title, abstract, types) == expected


@pytest.mark.parametrize("title, abstract, expected", [
    ("Fluticasone in severe equine asthma", "Horses were treated.", True),
    ("Exercise and leukotrienes", "BALB/c mice were trained for four weeks.", True),
    ("Dexamethasone and memory", "Some patients forget things. Mice got dexamethasone. The mice improved.", True),
    ("Exercise and leukotrienes", "Earlier work used mice. We enrolled 40 patients.", False),
])
def test_animal_studies_are_found_without_subject_tags(title, abstract, expected):
    assert animal_only({"title": title, "abstractText": abstract}) is expected


def test_human_trial_with_an_animal_part_is_kept():
    paper = {"title": "Empagliflozin and heart fat", "abstractText": "Patients had scans. Mice were studied. The mice improved.",
             "pubTypeList": {"pubType": ["Randomized Controlled Trial"]}}
    assert animal_only(paper) is False


def test_sample_size():
    assert sample_size("We enrolled 1,234 adult patients; 600 participants finished.") == 1234
    assert sample_size("Patients improved in 2019.") is None


def test_critic_needs_three_papers_and_one_strong():
    p = [{"paper_id": i, "grade": g} for i, g in enumerate([4, 1, 1])]
    assert judge(p)["enough"]
    assert not judge(p[:2])["enough"]
    assert not judge(p[1:] + [{"paper_id": 9, "grade": 2}])["enough"]


def test_bm25_finds_exact_drug_name():
    index = BM25(["empagliflozin lowers heart failure risk", "diet and exercise", "metformin side effects"])
    assert index.search("empagliflozin", 3) == [0]


def test_synonyms_add_medical_words_and_match_whole_words_only():
    table = Synonyms({"irregular heartbeats?": "atrial fibrillation", "keto": "ketogenic"})
    assert table.expand("Can it stop an Irregular Heartbeat?") == "Can it stop an Irregular Heartbeat? atrial fibrillation"
    assert table.expand("ketones in blood") is None
    assert table.expand("keto and ketogenic diets") is None  # nothing new to add


def test_topic_synonyms_are_valid():
    table = Synonyms(load_topic("type2_diabetes")["synonyms"])
    assert "tirzepatide" in table.expand("Is Mounjaro safe?")
    assert table.expand("Who won the World Cup?") is None


def test_brand_name_question_survives_the_relevance_cutoff():
    """The passage only looks relevant once the brand name is translated."""
    index = Index.__new__(Index)
    index.synonyms = Synonyms({"mounjaro": "tirzepatide"})
    index.passages = [{"id": "P1-0", "paper_id": "P1", "section": "Results", "text": "Tirzepatide lowered weight."}]
    index.bm25 = BM25([index.passages[0]["text"]])
    index.embed = lambda texts: texts
    index.semantic = lambda text, limit=40: [0]
    index.similarities = lambda text, positions: {i: 0.6 if "tirzepatide" in text else 0.2 for i in positions}
    assert len(index.search("Is Mounjaro good?")) == 1
    assert index.search("Is Mounjaro good?", synonyms=False) == []


def test_passages_do_not_cut_sentences():
    text = " ".join(f"Sentence number {i} has exactly seven words." for i in range(50))
    assert all(p.endswith(".") for p in split_words(text, 40))


def test_schemas_meet_groq_strict_rules():
    def walk(node):
        if isinstance(node, dict):
            if node.get("type") == "object":
                assert node["additionalProperties"] is False and set(node["required"]) == set(node["properties"])
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)
    walk(strict_schema(Synthesis))
    walk(strict_schema(Checks))
