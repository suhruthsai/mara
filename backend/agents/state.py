from typing import Any, TypedDict

from pydantic import BaseModel, Field

MAX_EXTRA_SEARCHES = 1   # each extra search costs one AI request
TOP_PASSAGES = 8


class State(TypedDict, total=False):
    question: str
    topic_id: str
    in_scope: bool
    queries: list[str]
    passages: list[dict[str, Any]]    # evidence kept so far, best first
    evidence: dict[str, Any]          # the Critic's verdict
    extra_searches: int
    findings: list[dict[str, Any]]
    disagreements: list[dict[str, Any]]
    draft: list[dict[str, Any]]
    answer: list[dict[str, Any]]      # sentences that passed the Verifier
    removed: list[dict[str, Any]]     # sentences the Verifier rejected
    outcome: str                      # answered | not_enough_evidence | out_of_scope
    message: str


# What each AI agent must return. Groq enforces these shapes.
class SearchPlan(BaseModel):
    in_scope: bool = Field(description="True only if the question is about the topic")
    queries: list[str] = Field(description="1 to 3 short search queries using medical terms")


class NewQuery(BaseModel):
    query: str


class Finding(BaseModel):
    text: str
    sources: list[int]


class Side(BaseModel):
    claim: str
    sources: list[int]


class Disagreement(BaseModel):
    topic: str
    side_a: Side
    side_b: Side
    possible_reason: str


class Synthesis(BaseModel):
    can_answer: bool = Field(description="False if the passages do not answer the question")
    findings: list[Finding]
    disagreements: list[Disagreement]


class Sentence(BaseModel):
    text: str
    sources: list[int]


class Draft(BaseModel):
    sentences: list[Sentence]


class Check(BaseModel):
    sentence: int
    verdict: str = Field(description="supported, partly or unsupported",
                         json_schema_extra={"enum": ["supported", "partly", "unsupported"]})
    evidence: list[str] = Field(description="Ids of 1 to 3 source sentences that best support it, such as 2.4")
    reason: str


class Checks(BaseModel):
    checks: list[Check]
