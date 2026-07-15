# Employee Information Bot

## Project Overview

The Employee Information Bot is a FastAPI backend that answers natural-language questions about
employees, departments, managers, skills, and projects, grounded in a **Neo4j Aura** graph
database and phrased by **Azure OpenAI**. It combines a deterministic, intent-driven structured
pipeline with a **GraphRAG** (Text2Cypher) fallback so that both well-defined and open-ended
questions get a data-grounded answer.

This README is the entry point for the project.

## Objectives

- Answer natural-language HR/organizational questions (who reports to whom, who has a given
  skill, department headcounts, project staffing, etc.) directly from a live graph database.
- Provide a single public conversational endpoint (`/chat`) that maintains multi-turn context,
  while still exposing narrower REST endpoints for direct, structured lookups.
- Fall back gracefully to LLM-generated Cypher (GraphRAG) for questions that don't match a known,
  well-defined intent, instead of failing outright.
- Keep the system read-only and auditable — no endpoint writes to the graph.

## Key Features

- **Conversational `/chat` endpoint** with session-based multi-turn context (pronoun/reference
  resolution, e.g. "her", "that manager").
- **11 structured intents** (employee lookup, department/manager/skill/project queries, rankings,
  comparisons, etc.) resolved via a shared NLU pipeline and answered with deterministic Cypher.
- **GraphRAG fallback** (`neo4j_graphrag`'s `Text2CypherRetriever` + `GraphRAG`) for questions
  outside the structured intent set, plus a dedicated `/graphrag` endpoint for direct use.
- **Fuzzy entity resolution** (exact → contains → word-token → fuzzy match) for employee,
  department, manager, skill, and project names.
- **Typed configuration** via `pydantic-settings`, validated at startup — the process refuses to
  start with missing credentials rather than failing on first request.

## Technology Stack

| Layer | Technology |
|---|---|
| Language | Python 3.14 (compatible with 3.10+) |
| Web framework | FastAPI |
| ASGI server | Uvicorn |
| Graph database | Neo4j Aura |
| GraphRAG framework | `neo4j-graphrag` (Text2Cypher, GraphRAG) |
| LLM | Azure OpenAI (`gpt-4.1-mini`, unified `v1` endpoint) |
| Configuration | Pydantic Settings |

## Folder Structure

```
Employeebot/
├── api.py                     # FastAPI app, all endpoints, request dispatch
├── config.py                  # Typed settings loaded from .env
├── neo4j_service.py           # Read-only Cypher layer for the structured pipeline
├── nlu_pipeline.py            # Entity resolution, query normalization
├── query_router.py            # Intent classification and dispatch
├── llm_service.py             # LLM-based answer phrasing for the structured pipeline
├── graphrag_service.py        # GraphRAG pipeline construction (lazy singleton)
├── graphrag_chat.py           # Standalone GraphRAG CLI / prompt & example definitions
├── conversation_context.py    # Session store, 30-minute TTL, reference resolution
├── main.py                    # Standalone CLI for direct Neo4j queries (no LLM)
├── requirements.txt           # Pinned dependencies
├── .env.example                # Template for required environment variables
├── run_tests.py, test_*.py    # Legacy/developer test utilities (not part of production)
└── *.md                        # Documentation set (see below)
```

## Prerequisites

- Python 3.10+ (developed against 3.14.5).
- A Neo4j Aura instance already populated with the employee graph.
- An Azure OpenAI / Azure AI Foundry resource with a chat-completion deployment, on the unified
  `v1` endpoint.

## Installation

```bash
python -m venv venv
venv\Scripts\activate        # Windows
source venv/bin/activate     # macOS/Linux

pip install -r requirements.txt

cp .env.example .env         # then fill in real credentials
```

## Environment Variables

| Variable | Required |
|---|---|
| `NEO4J_URI` | Yes |
| `NEO4J_USERNAME` | Yes |
| `NEO4J_PASSWORD` | Yes |
| `AZURE_OPENAI_API_KEY` | Yes |
| `AZURE_OPENAI_ENDPOINT` | Yes |
| `AZURE_OPENAI_DEPLOYMENT` | Yes |
| `AZURE_OPENAI_API_VERSION` | No (read but never sent) |

## Running the Backend

```bash
uvicorn api:app --port 8000
```

Interactive API docs (Swagger UI): `http://localhost:8000/docs`.

## Public API (`/chat`)

`/chat` is the primary public endpoint: a conversational interface that accepts a natural-language
question (plus an optional session identifier for multi-turn context) and returns a phrased
answer. Internally it runs the question through the shared NLU pipeline and query router; if the
question matches one of the 11 structured intents it is answered deterministically via
`neo4j_service.py`, otherwise it falls back to the GraphRAG pipeline. This lets one endpoint serve
both precise, well-defined questions and open-ended ones without the caller needing to know which
path will handle it.

## High-Level Architecture

```
Client --> FastAPI (/chat) --> Conversation Context --> NLU Pipeline --> Query Router
                                                                          |
                                        +---------------------------------+
                                        |                                 |
                              Structured Retrieval                 GraphRAG Fallback
                              (Neo4j Service)                      (Text2Cypher Retriever)
                                        |                                 |
                                        +---------------> Neo4j Aura <----+
                                                              |
                                                       Azure OpenAI
```

## Documentation Included

| Document | Purpose |
|---|---|
| `FINAL_TESTING_REPORT.md`, `BUG_FIX_SUMMARY.md`, `TEST_CASES.md`, `TEST_EXECUTION_SHEET.md` | Testing evidence |

This file (`README.md`) stays in Markdown as the project's entry point and is not converted to
any other format.

## Deployment Overview

The application is a single stateless-ish FastAPI process (conversation memory is in-process) run
with Uvicorn behind a reverse proxy for TLS. It has no built-in authentication and open CORS by
default — both should be restricted before any non-trusted deployment. All data lives in Neo4j
Aura; there is no local database or write path in this codebase.

## Author / Internship Information

Developed as part of an internship project at Acuvate Software Private Limited.
