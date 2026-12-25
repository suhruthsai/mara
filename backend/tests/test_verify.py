import pytest

from backend.corpus.verify import problems

PAPER = {"title": "Effect of GLP-1 & insulin", "year": 2020}
PMC = {"title": "Effect of <i>GLP-1</i> &amp; insulin.", "pubdate": "2020 May"}
EPMC = {"pubTypeList": {"pubType": ["Journal Article"]}}


def test_matching_paper_has_no_problems():
    assert problems(PAPER, PMC, EPMC) == []


@pytest.mark.parametrize("pmc, epmc, expected", [
    (None, EPMC, "not found in PubMed"),
    ({"error": "cannot get document summary"}, EPMC, "not found in PubMed"),
    (PMC, None, "not found in Europe PMC"),
    (PMC | {"title": "Another paper"}, EPMC, "title differs"),
    (PMC | {"pubdate": "2011 Jan"}, EPMC, "year differs"),
    (PMC, {"pubTypeList": {"pubType": ["Retracted Publication"]}}, "warning notice"),
    (PMC, {"commentCorrectionList": {"commentCorrection": [{"type": "Expression of concern in"}]}}, "warning notice"),
])
def test_each_problem_is_reported(pmc, epmc, expected):
    assert expected in " ".join(problems(PAPER, pmc, epmc))
