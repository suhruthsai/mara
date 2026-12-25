import json
import os
from collections import Counter
from contextlib import asynccontextmanager
from threading import Thread

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from .. import llm
from ..agents.graph import create_graph
from ..config import DATA_DIR, TOPIC_ID, available_topics, load_example, load_topic, papers_path
from ..corpus.evidence import GRADES
from ..search.index import get_index
from ..suggest import suggest

ORIGINS = os.getenv("ALLOWED_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",")
MAX_QUESTION = 300


@asynccontextmanager
async def lifespan(_):
    """Loads the papers in the background at start-up, so the first question does not wait for it."""
    Thread(target=lambda: [get_index(t) for t in available_topics()], daemon=True).start()
    yield


app = FastAPI(title="MARA", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=ORIGINS, allow_methods=["GET"], allow_headers=["*"])
graph = create_graph()


def check_topic(topic_id: str) -> str:
    """The id becomes part of a file name, so only ids of real topics are accepted."""
    if topic_id not in available_topics():
        raise HTTPException(404, "Unknown topic")
    return topic_id


@app.get("/health")
def health():
    return {"status": "ok", "has_key": bool(os.getenv("GROQ_API_KEY"))}


@app.get("/topics")
def topics():
    rows = []
    for topic_id in available_topics():
        with papers_path(topic_id).open(encoding="utf-8") as f:
            count = sum(1 for _ in f)
        rows.append({"papers": count, "example": load_example(topic_id)} | {k: load_topic(topic_id)[k] for k in ("id", "condition", "placeholder", "examples")})
    return rows


@app.get("/papers")
def papers(topic: str = TOPIC_ID):
    index = get_index(check_topic(topic))
    rows = [{k: p[k] for k in ("id", "title", "authors", "year", "journal", "url", "group", "study_type",
                               "sample_size", "cited_by", "has_full_text")} | {"grade": GRADES[p["study_type"]]}
            for p in index.papers.values()]
    return {"papers": rows, "passages": len(index.passages),
            "study_types": Counter(r["study_type"] for r in rows), "groups": Counter(r["group"] for r in rows)}


@app.get("/evaluation")
def evaluation(topic: str = TOPIC_ID):
    check_topic(topic)

    def read(name):
        path = DATA_DIR / name
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    return {"search": read(f"{topic}_eval_search.json"), "answers": read(f"{topic}_eval_answers.json")}


@app.websocket("/ws/ask")
async def ask(websocket: WebSocket):
    # CORS does not protect WebSockets, so check the origin here
    if websocket.headers.get("origin") not in ORIGINS:
        await websocket.close(code=1008)
        return
    await websocket.accept()
    try:
        try:
            data = await websocket.receive_json()
            question, topic_id = str(data["question"]).strip(), data.get("topic", TOPIC_ID)
        except (ValueError, KeyError, TypeError, AttributeError):
            question, topic_id = "", TOPIC_ID
        if topic_id not in available_topics():
            await websocket.send_json({"type": "error", "message": "Unknown topic."})
            return
        if not 5 <= len(question) <= MAX_QUESTION:
            await websocket.send_json({"type": "error", "message": f"Ask a question of 5 to {MAX_QUESTION} characters."})
            return
        counter = {"calls": 0, "tokens": 0}
        if ideas := suggest(question, load_topic(topic_id)):
            await websocket.send_json({"type": "result", "question": question, "outcome": "topic_only", "usage": counter,
                                       "message": "That is a topic, and MARA answers questions. Pick one, or write your own.",
                                       "suggestions": ideas})
            return
        llm.usage.set(counter)
        state = {"question": question, "topic_id": topic_id}
        async for event in graph.astream(state, stream_mode="tasks"):
            if "input" in event:
                await websocket.send_json({"type": "started", "agent": event["name"]})
            else:
                state.update(event.get("result") or {})
                await websocket.send_json({"type": "finished", "agent": event["name"]})
        await websocket.send_json({"type": "result", "usage": counter, **{k: state.get(k) for k in (
            "question", "outcome", "message", "answer", "removed", "disagreements", "passages", "evidence", "queries")}})
    except WebSocketDisconnect:
        return
    except llm.LLMError as e:
        await websocket.send_json({"type": "error", "message": str(e)})
    except Exception as e:
        print(f"Unexpected error: {e!r}")
        await websocket.send_json({"type": "error", "message": "Something went wrong. Please try again."})
    finally:
        try:
            await websocket.close()
        except RuntimeError:
            pass
