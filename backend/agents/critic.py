"""Critic: grades the evidence with plain rules, so it is free, instant and repeatable."""
from ..corpus.evidence import GRADES

LABELS = {4: "Strong", 3: "Good", 2: "Moderate", 1: "Limited"}


def grade_passage(passage: dict, paper: dict) -> dict:
    return {
        **passage,
        "title": paper["title"], "year": paper["year"], "journal": paper["journal"], "url": paper["url"],
        "authors": paper["authors"], "study_type": paper["study_type"], "sample_size": paper["sample_size"],
        "grade": GRADES[paper["study_type"]], "grade_label": LABELS[GRADES[paper["study_type"]]],
    }


def judge(passages: list[dict]) -> dict:
    """Enough evidence = at least 3 papers, one of them a trial or systematic review."""
    papers = {p["paper_id"]: p for p in passages}
    strong = sum(p["grade"] >= 3 for p in papers.values())
    problems = []
    if len(papers) < 3:
        problems.append(f"only {len(papers)} paper(s) found")
    if strong < 1:
        problems.append("no randomized trial or systematic review")
    return {"papers": len(papers), "strong_papers": strong, "enough": not problems, "problems": problems}
