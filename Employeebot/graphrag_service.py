"""
graphrag_service.py - reusable GraphRAG service for the Employee Information Bot backend.

Phase 2: wraps the GraphRAG pipeline already built and verified in graphrag_chat.py
(Phase 1) behind a single function, ask_graphrag(question), so the rest of the
backend - or any future caller, e.g. an AcuBuddy integration - can get a grounded
natural-language answer without knowing anything about Neo4j, Text2CypherRetriever,
or GraphRAG internals.

Reuses load_config/build_driver/build_llm/build_retriever/build_rag from
graphrag_chat.py directly (no duplicated configuration/Cypher-example logic).
Does NOT modify the Neo4j schema, and does NOT create embeddings or vector
indexes - same constraints as graphrag_chat.py, inherited automatically since
this module builds the pipeline the exact same way.

The Neo4j driver, Azure OpenAI client, Text2CypherRetriever, and GraphRAG
pipeline are created exactly once (lazily, on the first call to ask_graphrag)
and reused for every subsequent call - see _get_rag().
"""

import logging

from graphrag_chat import build_driver, build_llm, build_rag, build_retriever, load_config
from neo4j_graphrag.exceptions import Neo4jGraphRagError

logger = logging.getLogger(__name__)

# Singleton state, populated on first use by _get_rag(). Kept as module-level
# globals (not a class) since there is and only ever needs to be one pipeline
# per process - matches the lazy-singleton pattern already used by api.py's
# own `db`/`llm` globals.
_driver = None
_rag = None

# Fixes a reproduced hallucination: a plural-framed question about a single
# field value containing '&' (e.g. "What projects is X working on?" against
# a CurrentProject value of "Customer 360 Agent & Royalty agent") caused the
# generation LLM to fabricate a split into two projects that do not exist,
# 100% reproducible at temperature=0. Confirmed NOT a retrieval/Cypher issue
# (retriever.search() always returns the single correct record) and NOT
# fixable via graphrag_chat.py's build_rag() system_instructions (two
# attempts there - appended, then rewritten and front-loaded - both left the
# deterministic output unchanged). GraphRAG.search()'s separate `examples`
# parameter (a distinct RagTemplate.DEFAULT_TEMPLATE slot from
# system_instructions) reliably fixes it instead - see ask_graphrag() below.
_ATOMIC_VALUE_EXAMPLE = (
    "Question: What projects is an employee working on?\n"
    "Context: <Record employee='Jane Doe' current_project='Alpha Team & Beta Group'>\n"
    "Correct answer: Jane Doe is working on the Alpha Team & Beta Group project.\n"
    "Incorrect answer (never do this): Jane Doe is working on two projects: "
    "Alpha Team and Beta Group.\n"
    "The current_project value is ONE literal field value even though it "
    "contains '&' - never split it into a list of separate projects just "
    "because the question uses plural phrasing."
)


def _get_rag():
    """
    Lazily build (once) and return the singleton GraphRAG pipeline.

    Lazy rather than eager so simply importing this module has no side effects
    (no Neo4j connection, no Azure OpenAI client construction) until
    ask_graphrag() is actually called for the first time. This makes the
    module safe to import from anywhere - including the FastAPI app - without
    affecting startup time or behavior unless GraphRAG is actually used.
    """
    global _driver, _rag
    if _rag is None:
        config = load_config()
        _driver = build_driver(config)
        llm = build_llm(config)
        retriever = build_retriever(_driver, llm)
        _rag = build_rag(retriever, llm)
        logger.info("GraphRAG pipeline initialised (Neo4j + Azure OpenAI connected)")
    return _rag


def ask_graphrag(question: str, rewritten_question: str = None) -> str:
    """
    Answer a natural-language question grounded in the Neo4j employee graph.

    When `rewritten_question` is provided (canonical names substituted in by the
    NLU pipeline) it is used as the query text instead of the raw question — this
    ensures partial/misspelled names are resolved before the Text2Cypher retriever
    generates Cypher.

    Returns only the final answer string (never the Cypher or raw context -
    callers that need those should use the retriever/rag objects directly).

    Never raises for "expected" failure modes (no matching data, the LLM
    generating bad Cypher, etc.) - those are caught and turned into a plain
    string instead, so callers such as a FastAPI endpoint don't need to know
    anything about neo4j_graphrag's exception hierarchy.
    """
    query = (rewritten_question or question or "").strip()
    if not query:
        return "Please ask a non-empty question."

    try:
        rag = _get_rag()
        result = rag.search(query_text=query, examples=_ATOMIC_VALUE_EXAMPLE, return_context=False)
        return result.answer
    except Neo4jGraphRagError as e:
        logger.warning("GraphRAG could not answer %r: %s", question, e)
        return "I couldn't find an answer to that question in the employee graph."
    except Exception as e:
        logger.error("Unexpected error answering %r: %s", question, e)
        return "An unexpected error occurred while answering that question."


def close_graphrag() -> None:
    """
    Release the Neo4j driver opened by _get_rag(), if one was ever created.

    Not called automatically anywhere in this module - intended for an
    application's own shutdown hook (e.g. a FastAPI lifespan handler), should
    this service later be wired into one. Safe to call even if ask_graphrag()
    was never invoked (no-op in that case).
    """
    global _driver, _rag
    if _driver is not None:
        _driver.close()
        logger.info("GraphRAG Neo4j connection closed")
    _driver = None
    _rag = None
