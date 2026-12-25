"""Grade a study by its design. Plain rules, no LLM: the same paper always gets the same grade."""
import re

GRADES = {
    "Systematic review": 4,
    "Randomized trial": 3,
    "Observational study": 2,
    "Narrative review": 1,
    "Other": 1,
}


def study_type(title: str, abstract: str, pub_types: list[str]) -> str:
    types = " | ".join(pub_types).lower()
    head = title.lower()
    text = f"{head} {abstract.lower()}"
    if "meta-analysis" in types or "systematic review" in types or re.search(r"meta-analys|systematic review", head):
        return "Systematic review"
    if "randomized controlled trial" in types or re.search(r"randomi[sz]ed", head):
        return "Randomized trial"
    if "review" in types or re.search(r"\breview\b|\boverview\b|consensus|guideline", head):
        return "Narrative review"
    if "observational study" in types or re.search(
        r"cohort|cross-sectional|case-control|retrospective|real-world|registry|observational", text
    ):
        return "Observational study"
    if re.search(r"\brandomi[sz]ed\b.{0,80}\b(to|trial|controlled)\b", abstract.lower()):
        return "Randomized trial"
    return "Other"


def sample_size(abstract: str) -> int | None:
    """Largest participant count stated in the abstract. A rough guide, so the UI labels it approximate."""
    number = r"(\d{1,3}(?:[,\u2009\u00a0 ]\d{3})+|\d{2,7})"
    people = r"(?:[a-z0-9-]+\s+){0,4}?(?:patients|participants|subjects|individuals|adults|people)"
    found = re.findall(rf"\b{number}\s+{people}\b", abstract, re.IGNORECASE)
    found += re.findall(rf"\bn\s*=\s*{number}", abstract, re.IGNORECASE)
    sizes = [int(re.sub(r"\D", "", n)) for n in found]
    return max(sizes) if sizes else None
