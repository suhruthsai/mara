"""Check that every stored paper is real: compare it with the live PubMed Central and Europe PMC records.

    python -m backend.corpus.verify asthma
"""
import asyncio
import re
import sys

import aiohttp

from ..config import TOPIC_ID, load_papers
from .build import API, clean, get

SUMMARY = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
BATCH = 50


def same_text(a: str, b: str) -> bool:
    """Ignore markup, spacing and punctuation, which the two databases write differently."""
    a, b = (re.sub(r"[\W_]", "", clean(clean(t))).lower() for t in (a, b))
    return a == b


def problems(paper: dict, pmc: dict | None, epmc: dict | None) -> list[str]:
    found = []
    if not pmc or not pmc.get("title"):
        found.append("not found in PubMed Central")
    else:
        if not same_text(paper["title"], pmc["title"]):
            found.append(f"title differs: {pmc['title']}")
        dates = " ".join(str(pmc.get(k, "")) for k in ("pubdate", "epubdate", "printpubdate"))
        if str(paper["year"]) not in dates:
            found.append(f"year differs: {dates.strip()}")
    if not epmc:
        found.append("not found in Europe PMC")
    else:
        types = (epmc.get("pubTypeList") or {}).get("pubType", [])
        notices = [c.get("type", "") for c in (epmc.get("commentCorrectionList") or {}).get("commentCorrection", [])]
        found += sorted({f"warning notice: {n}" for n in types + notices if re.search(r"retract|concern", n, re.I)})
    return found


async def live_records(session, ids: list[str]) -> tuple[dict, dict]:
    pmc, epmc = {}, {}
    for i in range(0, len(ids), BATCH):
        batch = ids[i:i + BATCH]
        summary, search, _ = await asyncio.gather(
            get(session, SUMMARY, {"db": "pmc", "id": ",".join(x[3:] for x in batch), "retmode": "json"}, as_json=True),
            get(session, API + "search", {"query": " OR ".join(f"PMCID:{x}" for x in batch), "format": "json",
                                          "resultType": "core", "pageSize": 100}, as_json=True),
            asyncio.sleep(0.5),  # stay under PubMed Central's 3 requests a second
        )
        if not summary or not search or "result" not in summary:
            raise RuntimeError("A database did not answer, so nothing was checked. Try again later.")
        pmc |= {"PMC" + k: v for k, v in summary["result"].items() if k != "uids"}
        epmc |= {r["pmcid"]: r for r in search["resultList"]["result"] if r.get("pmcid")}
    return pmc, epmc


async def verify(papers: list[dict]) -> dict[str, list[str]]:
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=60)) as session:
        pmc, epmc = await live_records(session, [p["id"] for p in papers])
    return {p["id"]: found for p in papers if (found := problems(p, pmc.get(p["id"]), epmc.get(p["id"])))}


def main(topic_id: str = TOPIC_ID):
    papers = load_papers(topic_id)
    try:
        bad = asyncio.run(verify(papers))
    except RuntimeError as e:
        sys.exit(str(e))
    titles = {p["id"]: p["title"] for p in papers}
    for paper_id, found in bad.items():
        print(f"{paper_id} {titles[paper_id]}\n    " + "\n    ".join(found))
    print(f"{topic_id}: {len(papers) - len(bad)} of {len(papers)} papers match PubMed Central "
          "by ID, title and year, with no retraction or concern notice.")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main(*sys.argv[1:2])
