"""Hybrid search: keyword (BM25) and meaning (ChromaDB vectors), merged with reciprocal rank fusion.

    python -m backend.search.index asthma      builds the vector index once
"""
import sys
from collections import defaultdict
from functools import lru_cache
from threading import Lock

import chromadb
import numpy as np
from chromadb.config import Settings
from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2

from ..config import CHROMA_DIR, TOPIC_ID, load_papers, load_topic
from .bm25 import BM25
from .synonyms import Synonyms

POOL = 40       # candidates taken from each search method
RRF_K = 60      # standard constant: stops rank 1 from dominating
PER_PAPER = 2   # so one long paper cannot fill the results
MIN_SIMILARITY = 0.35  # passages less similar to the question than this are treated as off topic


def collection(topic_id: str):
    client = chromadb.PersistentClient(path=str(CHROMA_DIR), settings=Settings(anonymized_telemetry=False))
    return client.get_or_create_collection(topic_id, configuration={"hnsw": {"space": "cosine"}})


def search_text(paper: dict, passage: dict) -> str:
    """The title gives a passage the context it loses when cut out of the paper."""
    return f"{paper['title']}. {passage['text']}"


class Index:
    def __init__(self, topic_id: str = TOPIC_ID):
        self.papers = {p["id"]: p for p in load_papers(topic_id)}
        self.passages = [
            {**passage, "paper_id": paper["id"], "search_text": search_text(paper, passage)}
            for paper in self.papers.values() for passage in paper["passages"]
        ]
        self.position = {p["id"]: i for i, p in enumerate(self.passages)}
        self.bm25 = BM25([p["search_text"] for p in self.passages])
        self.synonyms = Synonyms(load_topic(topic_id).get("synonyms", {}))
        self.vectors = collection(topic_id)
        self.embed = ONNXMiniLM_L6_V2()  # runs locally; Chroma's default wrapper reloads this model on every call

    def embed_all(self, batch: int = 256):
        have = set(self.vectors.get(include=[])["ids"])
        todo = [p for p in self.passages if p["id"] not in have]
        for i in range(0, len(todo), batch):
            part = todo[i:i + batch]
            self.vectors.add(ids=[p["id"] for p in part], documents=[p["search_text"] for p in part])
            print(f"embedded {i + len(part)} of {len(todo)}", flush=True)
        stale = list(have - set(self.position))
        for i in range(0, len(stale), 1000):
            self.vectors.delete(ids=stale[i:i + 1000])

    def keyword(self, query: str, limit: int = POOL) -> list[int]:
        return self.bm25.search(query, limit)

    def semantic(self, embedding, limit: int = POOL) -> list[int]:
        ids = self.vectors.query(query_embeddings=[embedding], n_results=limit, include=[])["ids"][0]
        return [self.position[i] for i in ids if i in self.position]

    def similarities(self, embedding, positions: list[int]) -> dict[int, float]:
        rows = self.vectors.get(ids=[self.passages[i]["id"] for i in positions], include=["embeddings"])
        matrix, query = np.array(rows["embeddings"]), np.array(embedding)
        values = matrix @ query / (np.linalg.norm(matrix, axis=1) * np.linalg.norm(query))
        return {self.position[i]: float(v) for i, v in zip(rows["ids"], values)}

    def search(self, queries: str | list[str], limit: int = 8, mode: str = "hybrid",
               min_similarity: float = MIN_SIMILARITY, synonyms: bool = True) -> list[dict]:
        """The first query is the user's question. Relevance is measured against it, in its own or medical wording."""
        queries = [queries] if isinstance(queries, str) else list(dict.fromkeys(queries))
        if synonyms:  # searched as well as the original wording, so a poor synonym cannot replace it
            medical = self.synonyms.expand(queries[0])
            queries += [q for q in map(self.synonyms.expand, queries) if q and q not in queries]
        else:
            medical = None
        embeddings = self.embed(queries)
        scores = defaultdict(float)
        for query, embedding in zip(queries, embeddings):
            rankings = []
            if mode in ("hybrid", "keyword"):
                rankings.append(self.keyword(query))
            if mode in ("hybrid", "semantic"):
                rankings.append(self.semantic(embedding))
            for ranking in rankings:
                for rank, i in enumerate(ranking):
                    scores[i] += 1 / (RRF_K + rank + 1)
        if not scores:
            return []

        similarity = self.similarities(embeddings[0], list(scores))
        if medical:  # "Mounjaro" is not similar to a passage about tirzepatide until it is translated
            translated = self.similarities(embeddings[queries.index(medical)], list(scores))
            similarity = {i: max(value, translated[i]) for i, value in similarity.items()}
        results, per_paper = [], defaultdict(int)
        for i in sorted(scores, key=lambda i: (-scores[i], i)):
            passage = self.passages[i]
            if similarity[i] < min_similarity or per_paper[passage["paper_id"]] >= PER_PAPER:
                continue
            per_paper[passage["paper_id"]] += 1
            results.append({"id": passage["id"], "paper_id": passage["paper_id"], "section": passage["section"],
                            "text": passage["text"], "similarity": round(similarity[i], 3)})
            if len(results) == limit:
                break
        return results


@lru_cache(maxsize=None)
def load_index(topic_id: str) -> Index:
    return Index(topic_id)


loading = Lock()


def get_index(topic_id: str = TOPIC_ID) -> Index:
    with loading:  # so a question asked during start-up waits instead of loading everything twice
        return load_index(topic_id)


if __name__ == "__main__":
    index = Index(*sys.argv[1:2])
    index.embed_all()
    print(f"{index.vectors.count()} passages indexed from {len(index.papers)} papers")
