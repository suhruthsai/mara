"""Build the paper collection for one topic.

Europe PMC finds the papers. PubMed supplies abstracts and subject tags, and PubMed Central the full text, in batches.

    python -m backend.corpus.build asthma

Papers already collected are kept as they are. To collect more, raise the quotas in the topic file and run it again.
"""
import asyncio
import html
import json
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter

import aiohttp

from ..config import DATA_DIR, load_papers, load_topic, papers_path
from .evidence import sample_size, study_type

API = "https://www.ebi.ac.uk/europepmc/webservices/rest/"
EFETCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"  # PubMed and PubMed Central
BATCH = 20
DETAILS_BATCH = 150
CHUNK_WORDS = 160
# Sections that report findings. Methods and background are left out to keep search focused.
KEEP_SECTIONS = re.compile(r"result|finding|discussion|conclusion|efficacy|safety|summary|adverse|outcome", re.I)
SKIP_TITLE = re.compile(r"protocol|rationale and design|study design|\bmice\b|\bmouse\b|\brats?\b|murine|animal model|in vitro|erratum|correction|retract", re.I)
ANIMALS = re.compile(r"\b(mice|mouse|murine|rats?|horses?|equine|canine|dogs?|guinea pigs?|rabbits?|cats|feline)\b", re.I)
PEOPLE = re.compile(r"\b(patients?|participants?|children|adults?|adolescents?|volunteers?|women|men|people|individuals)\b", re.I)
STRONG = '(PUB_TYPE:"meta-analysis" OR PUB_TYPE:"systematic review" OR PUB_TYPE:"randomized controlled trial")'


def clean(text: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text or "")).split())


def split_words(text: str, size: int = CHUNK_WORDS) -> list[str]:
    """Split into passages of about `size` words without cutting a sentence in half."""
    passages, current, count = [], [], 0
    for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z])", text):
        words = len(sentence.split())
        if current and count + words > size:
            passages.append(" ".join(current))
            current, count = [], 0
        current.append(sentence)
        count += words
    if current:
        passages.append(" ".join(current))
    return passages


def sections_from_article(article: ET.Element) -> list[tuple[str, str]]:
    sections = []
    for sec in article.findall("./body/sec"):
        name = clean("".join(sec.find("title").itertext())) if sec.find("title") is not None else ""
        if not KEEP_SECTIONS.search(name):
            continue
        for parent in sec.iter():
            if parent.tag in ("table-wrap", "fig"):
                for child in list(parent):
                    parent.remove(child)
        paragraphs = [clean("".join(p.itertext())) for p in sec.iter("p")]
        text = " ".join(p for p in paragraphs if len(p.split()) > 8)
        # numbered references such as [12, 13] are noise here
        text = re.sub(r"\s*\[\s*\d+(?:\s*[,\u2013-]\s*\d+)*\s*\]", "", text)
        if text:
            sections.append((name[:60], text))
    return sections


def articles_by_id(xml: str) -> dict[str, ET.Element]:
    found = {}
    for article in ET.fromstring(xml).iter("article"):
        for tag in article.findall("./front/article-meta/article-id"):
            if tag.get("pub-id-type") in ("pmc", "pmcid") and tag.text:
                found["PMC" + tag.text.strip().removeprefix("PMC")] = article
    return found


async def get(session, url, params=None, as_json=False):
    for attempt in range(3):
        try:
            async with session.get(url, params=params) as r:
                if r.status == 200:
                    return await (r.json() if as_json else r.text())
                if r.status == 404:
                    return None
        except (aiohttp.ClientError, asyncio.TimeoutError):
            pass
        await asyncio.sleep(1.5 * (attempt + 1))
    return None


def details_by_pmid(xml: str) -> dict[str, dict]:
    """Abstract, subject tags and publication types, in the shape Europe PMC uses."""
    found = {}
    for a in ET.fromstring(xml).iter("PubmedArticle"):
        found[a.findtext("./MedlineCitation/PMID")] = {
            "abstractText": " ".join(clean("".join(t.itertext())) for t in a.findall(".//Article/Abstract/AbstractText")),
            "meshHeadingList": {"meshHeading": [{"descriptorName": m.text} for m in a.findall(".//MeshHeading/DescriptorName")]},
            "pubTypeList": {"pubType": [t.text for t in a.findall(".//PublicationTypeList/PublicationType")]},
        }
    return found


async def add_details(session, papers: list[dict]) -> None:
    """Adds PubMed's details to each paper. A paper without an abstract is dropped later by usable()."""
    ids = sorted({p["pmid"] for p in papers if p.get("pmid")})
    details = {}
    for i in range(0, len(ids), DETAILS_BATCH):
        xml = await get(session, EFETCH, {"db": "pubmed", "retmode": "xml", "id": ",".join(ids[i:i + DETAILS_BATCH])})
        if not xml:
            raise RuntimeError("PubMed did not answer. Nothing was changed, so run this again.")
        details.update(details_by_pmid(xml))
        print(f"details for {min(i + DETAILS_BATCH, len(ids))}/{len(ids)} papers", flush=True)
    for p in papers:
        listed = [t.strip() for t in p.get("pubType", "").split(";")]
        p.update(details.get(p.get("pmid"), {}))
        p.setdefault("pubTypeList", {"pubType": []})["pubType"] += listed


async def candidates(session, topic, group, gate):
    """Most-cited strong studies, recent strong studies, then other well-cited papers."""
    base = f"{topic['base_query']} AND {group['query']}"
    searches = [
        (f"{base} AND {STRONG}", "CITED desc"),
        (f"{base} AND {STRONG} AND PUB_YEAR:[2021 TO 2026]", "CITED desc"),
        (base, "CITED desc"),
    ]
    async def page(q, s):
        async with gate:  # the short record is enough here; full records are slow to download
            return await get(session, API + "search", {"query": q, "format": "json", "resultType": "lite",
                                                       "pageSize": min(1000, group["quota"] * 3), "sort": s}, as_json=True)

    pages = await asyncio.gather(*(page(q, s) for q, s in searches))
    if not all(pages):
        raise RuntimeError(f"Europe PMC search failed for {group['name']}")
    print(f"searched: {group['name']}", flush=True)
    return [p["resultList"]["result"] for p in pages]


def animal_only(p) -> bool:
    terms = {m.get("descriptorName") for m in (p.get("meshHeadingList") or {}).get("meshHeading", [])}
    if "Animals" in terms and "Humans" not in terms:
        return True
    # newer papers often have no subject tags yet, so read the words too
    if ANIMALS.search(p["title"]):
        return True
    if "Randomized Controlled Trial" in (p.get("pubTypeList") or {}).get("pubType", []):
        return False  # a trial in people that also had an animal part
    return len(ANIMALS.findall(p["abstractText"])) > len(PEOPLE.findall(p["abstractText"]))


def usable(p) -> bool:
    types = " ".join((p.get("pubTypeList") or {}).get("pubType", [])).lower()
    return bool(p.get("pmcid") and p.get("abstractText")) and not animal_only(p) and not SKIP_TITLE.search(p["title"]) and not re.search(
        r"retract|erratum|correction|protocol|preprint", types)


async def build(topic, existing=()):
    """Returns only the new papers. `existing` ones count towards the quotas."""
    timeout = aiohttp.ClientTimeout(total=120)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        gate = asyncio.Semaphore(3)
        lists = await asyncio.gather(*(candidates(session, topic, g, gate) for g in topic["groups"]))
        await add_details(session, [p for group in lists for papers in group for p in papers])
        chosen, seen = [], {r["id"] for r in existing}
        already = Counter(r["group"] for r in existing)
        for group, (cited, recent, rest) in zip(topic["groups"], lists):
            quota = group["quota"]
            taken = already[group["name"]]
            # 50% most-cited strong studies, 30% recent strong studies, the rest any design
            for papers, limit in ((cited, quota // 2), (recent, quota * 8 // 10), (rest, quota)):
                for p in papers:
                    if taken >= limit:
                        break
                    if usable(p) and p["pmcid"] not in seen:
                        seen.add(p["pmcid"])
                        chosen.append((group["name"], p))
                        taken += 1

        ids = [p["pmcid"] for _, p in chosen]
        batches = [ids[i:i + BATCH] for i in range(0, len(ids), BATCH)]

        async def full_texts(n, batch):
            await asyncio.sleep(n * 0.5)  # stay under PubMed Central's 3 requests a second
            async with gate:
                xml = await get(session, EFETCH, {"db": "pmc", "id": ",".join(i[3:] for i in batch)})
            print(f"full text batch {n + 1}/{len(batches)}: {'ok' if xml else 'FAILED'}", flush=True)
            return articles_by_id(xml) if xml else None

        articles, failed = {}, set()
        for batch, found in zip(batches, await asyncio.gather(*(full_texts(n, b) for n, b in enumerate(batches)))):
            articles.update(found or {})
            failed.update(batch if found is None else [])
        if failed:  # left out, so the next run tries them again
            print(f"{len(failed)} papers skipped because their full text could not be downloaded. Run this again to add them.")
            chosen = [(g, p) for g, p in chosen if p["pmcid"] not in failed]

    records = []
    for group, p in chosen:
        abstract, title = clean(p["abstractText"]), clean(p["title"]).rstrip(".")
        article = articles.get(p["pmcid"])
        sections = sections_from_article(article) if article is not None else []
        passages = [{"section": "Abstract", "text": t} for t in split_words(abstract)]
        for name, text in sections:
            passages += [{"section": name, "text": t} for t in split_words(text) if len(t.split()) >= 25]
        for i, passage in enumerate(passages):
            passage["id"] = f"{p['pmcid']}-{i}"
        kind = study_type(title, abstract, (p.get("pubTypeList") or {}).get("pubType", []))
        records.append({
            "id": p["pmcid"], "title": title, "authors": p.get("authorString", ""),
            "year": int(p["pubYear"]),
            "journal": p.get("journalTitle", ""),
            "url": f"https://europepmc.org/article/PMC/{p['pmcid']}", "doi": p.get("doi", ""),
            "license": "cc by", "cited_by": p.get("citedByCount", 0), "group": group,
            "study_type": kind, # reviews count studies as well as people, so a pattern cannot read them reliably
            "sample_size": None if kind == "Systematic review" else sample_size(abstract),
            "has_full_text": bool(sections), "abstract": abstract, "passages": passages,
        })
    return records


def main():
    topic = load_topic(*sys.argv[1:2])
    existing = load_papers(topic["id"]) if papers_path(topic["id"]).exists() else []
    added = asyncio.run(build(topic, existing))
    records = existing + added
    print(f"{len(existing)} papers kept, {len(added)} added")
    DATA_DIR.mkdir(exist_ok=True)
    with papers_path(topic["id"]).open("w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"{len(records)} papers, {sum(len(r['passages']) for r in records)} passages, "
          f"{sum(r['has_full_text'] for r in records)} with full text")
    print("By group:", dict(Counter(r["group"] for r in records)))
    print("By study type:", dict(Counter(r["study_type"] for r in records)))
    print("Licenses:", dict(Counter(r["license"] for r in records)))


if __name__ == "__main__":
    main()
