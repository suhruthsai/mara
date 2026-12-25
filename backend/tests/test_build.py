"""Collecting more papers keeps the old ones, fills the quotas and never adds a paper without its text."""
import asyncio

import pytest

from backend.corpus import build as b

TOPIC = {"base_query": "x", "groups": [{"name": "G", "quota": 4, "query": "y"}]}
PUBMED = """<PubmedArticleSet>{}</PubmedArticleSet>"""
RECORD = """<PubmedArticle><MedlineCitation><PMID>{n}</PMID><Article><Abstract><AbstractText Label="AIM">Patients &lt;b&gt;took</AbstractText>
<AbstractText>a medicine.</AbstractText></Abstract><PublicationTypeList><PublicationType>{kind}</PublicationType></PublicationTypeList></Article>
<MeshHeadingList><MeshHeading><DescriptorName>{mesh}</DescriptorName></MeshHeading></MeshHeadingList></MedlineCitation></PubmedArticle>"""


def fake_get(full_text_works=True):
    async def get(session, url, params=None, as_json=False):
        if as_json:
            return {"resultList": {"result": [{"pmcid": f"PMC{n}", "pmid": str(n), "title": f"Paper {n}", "pubYear": "2020",
                                               "pubType": "journal article"} for n in range(1, 8)]}}
        if params["db"] == "pubmed":
            kinds = {"2": "Retracted Publication"}
            mesh = {"3": "Animals"}
            return PUBMED.format("".join(RECORD.format(n=n, kind=kinds.get(n, "Randomized Controlled Trial"), mesh=mesh.get(n, "Humans"))
                                         for n in params["id"].split(",")))
        return "<set/>" if full_text_works else None
    return get


@pytest.mark.parametrize("works, expected", [(True, ["PMC4", "PMC5", "PMC6"]), (False, [])])
def test_adding_papers(monkeypatch, works, expected):
    monkeypatch.setattr(b, "get", fake_get(works))
    added = asyncio.run(b.build(TOPIC, [{"id": "PMC1", "group": "G"}]))
    # 1 is already there, 2 is retracted, 3 is an animal study, and the quota of 4 leaves room for three
    assert [r["id"] for r in added] == expected
    assert all(r["abstract"] == "Patients took a medicine." and r["study_type"] == "Randomized trial" for r in added)
