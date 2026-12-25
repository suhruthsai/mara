"""All settings in one place. .env is loaded here first, before any other module reads it."""
import json
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

TOPIC_ID = os.getenv("TOPIC", "type2_diabetes")
DATA_DIR = ROOT / "data"
CHROMA_DIR = DATA_DIR / "chroma"


def load_topic(topic_id: str = TOPIC_ID) -> dict:
    return json.loads((ROOT / "topics" / f"{topic_id}.json").read_text(encoding="utf-8"))


def load_example(topic_id: str) -> dict | None:
    """A real answer saved earlier, shown on the home page. Not every topic has one."""
    path = ROOT / "topics" / f"{topic_id}_example.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def available_topics() -> list[str]:
    """Topics whose papers have been collected. The default topic comes first."""
    ids = [p.stem for p in (ROOT / "topics").glob("*.json") if papers_path(p.stem).exists()]
    return sorted(ids, key=lambda i: (i != TOPIC_ID, i))


def papers_path(topic_id: str = TOPIC_ID) -> Path:
    return DATA_DIR / f"{topic_id}_papers.jsonl"


def load_papers(topic_id: str = TOPIC_ID) -> list[dict]:
    with papers_path(topic_id).open(encoding="utf-8") as f:
        return [json.loads(line) for line in f]
