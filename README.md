# MARA: Medical Research Assistant

MARA answers questions about treating **type 2 diabetes** and **asthma** using 2,000 open-access research papers. It checks every sentence of an answer against its source, shows you the exact words behind it, and declines to answer when the evidence is weak.

> A research tool, not medical advice.

![MARA home page: a question box, and an example sentence next to the highlighted text that supports it](docs/home.jpg)

## Why it is different

AI tools can sound confident while citing papers that do not support the claim. MARA is built around three habits:

- **Check.** Every sentence must be supported by a passage. Unsupported sentences are removed, and the app tells you how many.
- **Refuse.** Questions outside the topic, or without enough evidence, do not get an answer.
- **Measure.** Search quality is tested on a fixed set of questions, and the results are below.

## How it works

```mermaid
flowchart TD
    Q([Question]) --> S[Search]
    S --> C[Critic]
    C --> R{Reflection:<br/>enough evidence?}
    R -- "no, search once more" --> S
    R -- "still no" --> N([Declines to answer])
    R -- yes --> Y[Synthesis]
    Y --> W[Writer]
    W --> V[Verifier]
    V --> A([Answer with sources])
```

| Agent | Job | Uses an AI model? |
|---|---|---|
| Search | Checks the question is on topic, plans search terms, and runs keyword and meaning search | Yes |
| Critic | Grades each paper by study design | No, plain rules |
| Reflection | Needs 3 papers, at least 1 of them a trial or systematic review. If not, it searches once more, then declines | Only to reword the search |
| Synthesis | Combines the findings and lists real disagreements between papers | Yes |
| Writer | Writes 3 to 5 sentences, each with its sources | Yes |
| Verifier | The model judges each sentence and points to source sentences. Code then fetches the exact text and checks that the numbers match | Yes, and code has the last word |

A normal question uses four AI requests.

**Search** combines BM25 keyword search with vector search, merged by rank (reciprocal rank fusion). Each topic also has a list of medical synonyms, so "irregular heartbeat" also finds "atrial fibrillation".

## The papers

| Topic | Papers | Searchable passages |
|---|---|---|
| Type 2 diabetes | 1,500 | 26,237 |
| Asthma | 500 | 8,179 |

A script finds, filters and grades the papers. It picks trials and systematic reviews first, and filters out retracted papers, study protocols and animal-only studies. On 25 December 2026, all 2,000 papers matched their PubMed Central record by ID, title and year.

## Results

How often search finds a right paper in its top 8 passages:

| Search method | Diabetes, 42 questions | Diabetes, 20 in everyday words | Asthma, 25 questions |
|---|---|---|---|
| Keyword only | 76% | 50% | 48% |
| Meaning only | 98% | 55% | 76% |
| Both combined | 98% | 60% | 80% |
| **Both, with medical synonyms** | **100%** | **95%** | **96%** |

With synonyms, search finds 77%, 63% and 72% of all the right papers for these three question sets.

**Read these as a first check.** They measure search, not answer accuracy. The questions, synonyms and answer key were made with an AI assistant. Right papers were chosen by title, some of them after seeing search results, and no medical expert has reviewed them.

A test comparing the six agents with simpler systems is included, but has not been run on the current papers. Whether six agents beat a simpler design is still an open question.

## Built with

- **Backend:** Python, FastAPI, LangGraph, ChromaDB, `all-MiniLM-L6-v2` embeddings (run locally)
- **AI model:** `openai/gpt-oss-120b` on Groq's free plan
- **Frontend:** Next.js 16, React 19, TypeScript, Tailwind CSS 4

## Run it

You need Python 3.11+, Node 20.9+ and a free [Groq key](https://console.groq.com/keys). The commands are for Windows PowerShell.

**1. Backend**

```powershell
git clone https://github.com/suhruthsai/mara.git
cd mara
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.lock.txt
```

Create a file named `.env` in the `mara` folder with your key. Git ignores this file, so your key stays on your computer.

```
GROQ_API_KEY=your-key-here
```

Build the search index once. The papers are already in the repository.

```powershell
.venv\Scripts\python -m backend.search.index            # diabetes, about 30 minutes
.venv\Scripts\python -m backend.search.index asthma     # asthma, about 8 minutes
```

Start the server:

```powershell
.venv\Scripts\python -m uvicorn backend.api.main:app --port 8000
```

**2. Website**, in a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:3000. The backend only accepts the website on port 3000. To use another port, set `ALLOWED_ORIGINS` in `.env`.

On macOS or Linux, use `.venv/bin/python` instead.

## Test and measure

```powershell
.venv\Scripts\python -m pytest -q                          # 92 tests with a simulated AI, no key needed
.venv\Scripts\python -m backend.evaluation.search_eval     # search quality, no key needed
.venv\Scripts\python -m backend.corpus.verify              # compare stored papers with PubMed Central
.venv\Scripts\python -m backend.evaluation.answer_eval     # compare agents with simpler systems, needs a key
```

Add `asthma` to the second or third command to check that topic. The last one stops at the free daily limit. Run it again to continue.

## Project structure

```
backend/
  agents/       the six agents and how they connect
  api/          web server
  corpus/       collects, grades and verifies papers
  search/       keyword search, vector search and synonyms
  evaluation/   search and answer tests
  tests/        automated tests
data/           the papers and the latest search results
frontend/       the website
topics/         settings, synonyms and test questions for each topic
```

## Add another topic

1. Add `topics/<id>.json` with the search settings and synonyms, and `topics/<id>_questions.json` with test questions.
2. Run `python -m backend.corpus.build <id>`, then `python -m backend.search.index <id>`.
3. Restart the backend. The topic appears in the website's menu.

To collect more papers for a topic, raise its quotas in the topic file and repeat steps 2 and 3.

## Known limits

- Each topic is a selection of papers, not the whole field.
- Study design is only a rough guide to quality.
- A quote can be real and still not fully support a sentence. That part relies on the AI model's judgement.
- Claims in the "Papers disagree" box are not checked by the Verifier.
- Tables and figures are not read. Sample sizes are read from abstracts by pattern matching, so they are approximate.

## Data and credit

Papers are found with [Europe PMC](https://europepmc.org). Abstracts come from [PubMed](https://pubmed.ncbi.nlm.nih.gov) and full text from [PubMed Central](https://pmc.ncbi.nlm.nih.gov). The papers are open access under CC BY licences and belong to their authors. Their text is split into passages here, and each paper keeps its title, authors and a link to the original.
