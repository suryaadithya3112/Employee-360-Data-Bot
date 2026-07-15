"""
conversation_context.py — shared Conversation Context Manager (Phase 3).

Sits BEFORE the shared NLU pipeline. A raw question is passed through
`resolve_references()` first: pronouns and referring phrases ("her", "him",
"that manager", "there", ...) are rewritten to the canonical entity names
remembered from recent turns. The REWRITTEN question is then handed to
`NLUPipeline.process()` completely unchanged — query_router.py and
nlu_pipeline.py require zero modifications for Phase 3.

    ctx = context_manager.get(session_id)
    resolution = resolve_references(question, ctx)
    if resolution.ambiguous:
        ... ask for clarification, do not call nlu.process() ...
    nlu_result = nlu.process(resolution.question)
    ...
    _update_conversation_context(ctx, intent_type, intent)   # in api.py

In-memory only, per-process. Never persisted, never written to Neo4j. Each
session keeps a short rolling history (last _MAX_TURNS turns) and is dropped
after _SESSION_TTL_SECONDS of inactivity. Both endpoints stay stateless from
the caller's point of view when no `session_id` is supplied or no prior turns
exist — resolve_references() is then a no-op and behaviour matches Phase 2
exactly (see api.py's `session_id` default of "default").
"""

from __future__ import annotations

import re
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Deque, Dict, List, Optional

_MAX_TURNS = 8
_SESSION_TTL_SECONDS = 30 * 60  # 30 minutes idle -> context is dropped


# ---------------------------------------------------------------------------
# Turn / ConversationContext
# ---------------------------------------------------------------------------


@dataclass
class Turn:
    employees: List[str] = field(default_factory=list)
    managers: List[str] = field(default_factory=list)
    projects: List[str] = field(default_factory=list)
    departments: List[str] = field(default_factory=list)
    locations: List[str] = field(default_factory=list)
    timestamp: float = field(default_factory=time.time)


class ConversationContext:
    """Rolling per-session memory of recently-mentioned entities."""

    def __init__(self):
        self._turns: Deque[Turn] = deque(maxlen=_MAX_TURNS)
        self.last_active: float = time.time()

    def touch(self) -> None:
        self.last_active = time.time()

    def update(
        self,
        *,
        employees: Optional[List[str]] = None,
        managers: Optional[List[str]] = None,
        projects: Optional[List[str]] = None,
        departments: Optional[List[str]] = None,
        locations: Optional[List[str]] = None,
    ) -> None:
        turn = Turn(
            employees=list(dict.fromkeys(e for e in (employees or []) if e)),
            managers=list(dict.fromkeys(m for m in (managers or []) if m)),
            projects=list(dict.fromkeys(p for p in (projects or []) if p)),
            departments=list(dict.fromkeys(d for d in (departments or []) if d)),
            locations=list(dict.fromkeys(l for l in (locations or []) if l)),
        )
        if any([turn.employees, turn.managers, turn.projects, turn.departments, turn.locations]):
            self._turns.append(turn)
        self.touch()

    def reset(self) -> None:
        self._turns.clear()
        self.touch()

    def is_empty(self) -> bool:
        return len(self._turns) == 0

    def last_turn_with(self, category: str) -> Optional[Turn]:
        """Most recent turn (scanning backwards) whose `category` list is non-empty."""
        for turn in reversed(self._turns):
            if getattr(turn, category):
                return turn
        return None

    def last_place_reference(self) -> Optional[tuple]:
        """
        Most recent "place-like" mention for resolving "there" — checked turn by
        turn (most recent first); within a turn, project > department > location,
        since a project mention is usually the most specific antecedent.

        Returns (category, values) or None.
        """
        for turn in reversed(self._turns):
            if turn.projects:
                return "project", turn.projects
            if turn.departments:
                return "department", turn.departments
            if turn.locations:
                return "location", turn.locations
        return None


class ContextManager:
    """Registry of ConversationContext instances keyed by session_id, with idle expiry."""

    def __init__(self, ttl_seconds: int = _SESSION_TTL_SECONDS):
        self._sessions: Dict[str, ConversationContext] = {}
        self._ttl = ttl_seconds
        self._lock = threading.Lock()

    def get(self, session_id: str) -> ConversationContext:
        with self._lock:
            ctx = self._sessions.get(session_id)
            if ctx is not None and (time.time() - ctx.last_active) > self._ttl:
                del self._sessions[session_id]
                ctx = None
            if ctx is None:
                ctx = ConversationContext()
                self._sessions[session_id] = ctx
            return ctx

    def reset(self, session_id: str) -> None:
        with self._lock:
            self._sessions.pop(session_id, None)


# Process-wide singleton — imported by api.py for BOTH /chat and /graphrag.
context_manager = ContextManager()


# ---------------------------------------------------------------------------
# Reference resolution
# ---------------------------------------------------------------------------


@dataclass
class ResolutionResult:
    question: str
    was_resolved: bool = False
    ambiguous: bool = False
    clarification: Optional[str] = None
    candidates: List[str] = field(default_factory=list)


_POSSESSIVE_NEXT_WORD_BLACKLIST = {
    "with", "and", "to", "from", "for", "than", "as", "in", "on", "at",
    "is", "was", "does", "do", "did", "has", "have",
}
_BARE_REF_NEXT_WORD_BLACKLIST = {"of", "in", "for", "at", "from", "under", "under's"}

_BARE_ATTRIBUTE_CONTINUATIONS = {
    "show allocations": "What is {name}'s allocation?",
    "show allocation": "What is {name}'s allocation?",
    "show her allocation": "What is {name}'s allocation?",
    "show project numbers": "What is {name}'s project number?",
    "show project number": "What is {name}'s project number?",
    "which client": "Which client did {name} work for?",
    "show previous projects": "Show {name}'s previous projects.",
    "show previous project": "Show {name}'s previous projects.",
    "show skills": "What are {name}'s skills?",
    "show projects": "What projects is {name} working on?",
    "show project pms": "Who is the pm for {name}'s project?",
    "show project pm": "Who is the pm for {name}'s project?",
    "show roles": "What is {name}'s role?",
}

# A run of 2+ capitalized words ("Shivani Mahapatra") appearing earlier in the
# SAME question is treated as a local, in-sentence antecedent — e.g. "Shivani
# Mahapatra's reporting manager and ... all HER projects?" already names its
# own subject and must not be overridden by an unrelated employee from
# conversation history. This existing intra-sentence coreference is something
# the LLM extractor already handles correctly on its own (proven by the Phase
# 1/2 regression suite), so any reference with a local antecedent is simply
# left untouched here rather than resolved against `ctx`.
_LOCAL_ANTECEDENT_PATTERN = re.compile(r"\b[A-Z][a-zA-Z'.]+(?:\s+[A-Z][a-zA-Z'.]+)+\b")


def _has_local_antecedent_before(text: str, pos: int) -> bool:
    return bool(_LOCAL_ANTECEDENT_PATTERN.search(text[:pos]))


# Exported so nlu_pipeline.py can recognize the same tokens: if one of these ever reaches
# the LLM extractor as a literal "employee" name, it means resolve_references() left it
# unsubstituted because there was no conversational antecedent for it (a real antecedent
# is always substituted in-place; a genuinely ambiguous one short-circuits before NLU ever
# runs — see resolve_references() below) — that must fail exactly like Phase 1/2's
# pre-Phase-3 cold-start behavior (a parse failure), never a literal "employee 'her' not
# found" lookup miss.
PERSONAL_PRONOUNS = {"he", "she", "they", "him", "her", "them", "his", "their"}

_REPORT_TO_PATTERN = re.compile(r"\breport(?:s|ing)?\s+to\s+(him|her|them)\b", re.IGNORECASE)
_HOW_MANY_ARE_THERE_PATTERN = re.compile(r"\bhow\s+many\s+are\s+there\b", re.IGNORECASE)
_BARE_MANAGER_PATTERN = re.compile(r"\bthe\s+manager\b", re.IGNORECASE)
_BARE_PROJECT_PATTERN = re.compile(r"\bthe\s+project\b", re.IGNORECASE)

_TOKEN_PATTERN = re.compile(
    # NOTE: deliberately NOT matching "the same employee/manager/project" — that
    # phrasing already has an established, unrelated meaning in this system's
    # existing questions ("Chandana J's coworkers on the SAME PROJECT" means
    # "the same project AS Chandana J", not a backward conversational
    # reference), and treating it as a context backreference here would
    # regress that Phase 1 graph_traversal phrasing. Only "that"/"this" —
    # true demonstrative pronouns — are treated as backreferences.
    r"\bthat\s+employee\b|\bthis\s+employee\b"
    r"|\bthat\s+manager\b"
    r"|\bthat\s+project\b"
    r"|\bthere\b"
    r"|\b(?:" + "|".join(PERSONAL_PRONOUNS) + r")\b",
    re.IGNORECASE,
)


def _next_word(text: str, pos: int) -> str:
    m = re.match(r"\s*([A-Za-z']+)", text[pos:])
    return m.group(1).lower() if m else ""


def resolve_references(question: str, ctx: Optional[ConversationContext]) -> ResolutionResult:
    """
    Rewrite pronouns / referring phrases in `question` using entities remembered
    in `ctx`. No-op (question returned unchanged) when ctx is None/empty or no
    referring expression is found — this is what keeps both endpoints stateless
    and backward-compatible when no conversation history exists.

    Only resolves a reference when exactly one candidate exists for it. When a
    reference could point at more than one recently-mentioned entity (e.g. "her"
    right after a two-employee comparison), resolution stops and `ambiguous`
    is set so the caller can ask the user to clarify instead of guessing.
    """
    if ctx is None or ctx.is_empty():
        return ResolutionResult(question=question)

    ambiguous_hits: List[dict] = []
    text = question

    # --- Step 0: bare topic-continuation questions with NO pronoun and NO
    # subject at all ("Show allocations.", "Which client?") — these only make
    # sense as "the last employee's <topic>", but there is no referring word
    # for the generic passes below to latch onto, so they're matched against a
    # small fixed set of exact phrasings (mirroring the Phase 3 spec's own
    # worked examples) and rewritten into a normal, fully-subject-bearing
    # question before anything else runs.
    normalized_bare = re.sub(r"[.?!]+$", "", text.strip().lower())
    normalized_bare = re.sub(r"\s+", " ", normalized_bare)
    template = _BARE_ATTRIBUTE_CONTINUATIONS.get(normalized_bare)
    if template is not None:
        name = _resolve_last(ctx, "employees", "employee", ambiguous_hits)
        if ambiguous_hits:
            return _ambiguous_result(question, ambiguous_hits)
        if name:
            text = template.format(name=name)

    # --- Step 1: "report(s)/reporting to him/her/them" -> resolve against the
    # last MANAGER mentioned, not the last employee (a targeted fix for the
    # common "Who is her manager? ... How many employees report to him?" flow,
    # where a generic employee-pronoun mapping would resolve to the wrong person).
    def _report_to_repl(m: re.Match) -> str:
        if _has_local_antecedent_before(text, m.start()):
            return m.group(0)
        value = _resolve_last(ctx, "managers", "manager", ambiguous_hits)
        return f"report to {value}" if value else m.group(0)

    text = _REPORT_TO_PATTERN.sub(_report_to_repl, text)
    if ambiguous_hits:
        return _ambiguous_result(question, ambiguous_hits)

    # --- Step 2: "how many are there?" idiom -> "how many employees are
    # in/at <place>?" (a bare "there" substitution alone would drop the
    # "employees" noun, which risks the LLM extractor missing the count intent).
    place = ctx.last_place_reference()

    def _how_many_repl(m: re.Match) -> str:
        if place is None:
            return m.group(0)
        category, values = place
        if len(values) > 1:
            ambiguous_hits.append({
                "message": f"Multiple {category}s were mentioned ({', '.join(values)}) — which one did you mean?",
                "candidates": values,
            })
            return m.group(0)
        if category == "project":
            # "are at <project>" reads as a locative construction to the downstream
            # intent extractor, biasing it toward a location filter instead of a
            # project filter — "working on" matches the phrasing the rest of the
            # codebase's own few-shot examples consistently use for project membership.
            return f"how many employees are working on {values[0]}"
        return f"how many employees are in {values[0]}"

    text = _HOW_MANY_ARE_THERE_PATTERN.sub(_how_many_repl, text)
    if ambiguous_hits:
        return _ambiguous_result(question, ambiguous_hits)

    # --- Step 3: bare "the manager" / "the project" -> only when NOT followed
    # by a qualifier ("of", "in", "for", ...), which signals the sentence
    # already names its own subject and isn't a backward reference at all
    # (e.g. "Who is the manager of AiB?" must NOT be touched).
    def _bare_manager_repl(m: re.Match) -> str:
        if _next_word(text, m.end()) in _BARE_REF_NEXT_WORD_BLACKLIST:
            return m.group(0)
        if _has_local_antecedent_before(text, m.start()):
            return m.group(0)
        value = _resolve_last(ctx, "managers", "manager", ambiguous_hits)
        return value if value else m.group(0)

    text = _BARE_MANAGER_PATTERN.sub(_bare_manager_repl, text)
    if ambiguous_hits:
        return _ambiguous_result(question, ambiguous_hits)

    def _bare_project_repl(m: re.Match) -> str:
        if _next_word(text, m.end()) in _BARE_REF_NEXT_WORD_BLACKLIST:
            return m.group(0)
        if _has_local_antecedent_before(text, m.start()):
            return m.group(0)
        value = _resolve_last(ctx, "projects", "project", ambiguous_hits)
        return value if value else m.group(0)

    text = _BARE_PROJECT_PATTERN.sub(_bare_project_repl, text)
    if ambiguous_hits:
        return _ambiguous_result(question, ambiguous_hits)

    # --- Step 4: generic pronouns / demonstrative phrases / "there".
    def _generic_repl(m: re.Match) -> str:
        token = m.group(0)
        norm = re.sub(r"\s+", " ", token.lower())

        if _has_local_antecedent_before(text, m.start()):
            return token

        if norm in ("that employee", "this employee"):
            value = _resolve_last(ctx, "employees", "employee", ambiguous_hits)
            return value if value else token
        if norm == "that manager":
            value = _resolve_last(ctx, "managers", "manager", ambiguous_hits)
            return value if value else token
        if norm == "that project":
            value = _resolve_last(ctx, "projects", "project", ambiguous_hits)
            return value if value else token
        if norm == "there":
            if place is None:
                return token
            category, values = place
            if len(values) > 1:
                ambiguous_hits.append({
                    "message": f"Multiple {category}s were mentioned ({', '.join(values)}) — which one did you mean?",
                    "candidates": values,
                })
                return token
            prep = "at" if category == "project" else "in"
            return f"{prep} {values[0]}"

        # Personal pronouns — resolved against the "employees" category.
        if norm in ("him", "them"):
            value = _resolve_last(ctx, "employees", "employee", ambiguous_hits)
            return value if value else token
        if norm in ("his", "their"):
            value = _resolve_last(ctx, "employees", "employee", ambiguous_hits)
            return f"{value}'s" if value else token
        if norm == "her":
            value = _resolve_last(ctx, "employees", "employee", ambiguous_hits)
            if not value:
                return token
            nxt = _next_word(text, m.end())
            possessive = nxt not in _POSSESSIVE_NEXT_WORD_BLACKLIST
            return f"{value}'s" if possessive else value
        # he / she / they — subject pronouns
        value = _resolve_last(ctx, "employees", "employee", ambiguous_hits)
        return value if value else token

    text = _TOKEN_PATTERN.sub(_generic_repl, text)
    if ambiguous_hits:
        return _ambiguous_result(question, ambiguous_hits)

    return ResolutionResult(question=text, was_resolved=(text != question))


def _resolve_last(ctx: ConversationContext, category: str, singular_label: str, ambiguous_hits: List[dict]) -> Optional[str]:
    turn = ctx.last_turn_with(category)
    if turn is None:
        return None
    values = getattr(turn, category)
    if len(values) == 1:
        return values[0]
    ambiguous_hits.append({
        "message": f"That's ambiguous — {', '.join(values)} were both mentioned recently. Which {singular_label} did you mean?",
        "candidates": values,
    })
    return None


def _ambiguous_result(original_question: str, ambiguous_hits: List[dict]) -> ResolutionResult:
    hit = ambiguous_hits[0]
    return ResolutionResult(
        question=original_question,
        ambiguous=True,
        clarification=hit["message"],
        candidates=hit["candidates"],
    )
