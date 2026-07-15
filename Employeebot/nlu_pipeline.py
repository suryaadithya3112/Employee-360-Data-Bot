"""
nlu_pipeline.py — shared NLU pipeline consumed by both /chat and /graphrag.

Stages
------
1. QueryNormalizer  — abbreviation expansion + whitespace normalisation
2. extract_intent() — LLM intent + entity extraction (from query_router)
3. EntityResolver   — deterministic name resolution with confidence tiers
4. NLUResult        — typed result object with to_dict() for backward compat

Usage in api.py
---------------
    nlu_result = nlu.process(question)          # NLUResult
    intent     = nlu_result.to_dict()           # mirrors extract_intent() shape
    question_for_graphrag = nlu_result.rewritten_question
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass
from typing import Dict, List, Optional

from conversation_context import PERSONAL_PRONOUNS
from query_router import extract_intent


def _reject_unresolved_pronouns(employees: List[str]) -> None:
    """
    Raise ValueError if any extracted "employee" name is a literal bare pronoun.

    resolve_references() (conversation_context.py), which runs before this pipeline
    on every request, always substitutes a real name for a pronoun with an
    unambiguous antecedent, and short-circuits with a clarification response before
    NLU ever runs when the antecedent is ambiguous. So if a bare pronoun still
    reaches here as an "employee" name, there was no conversational antecedent at
    all — that must fail exactly like Phase 1/2's pre-Phase-3 cold-start behavior
    (a parse failure), never a literal "employee 'her' not found" lookup miss.
    """
    for e in employees:
        if e.strip().lower() in PERSONAL_PRONOUNS:
            raise ValueError(
                f"Unresolved pronoun {e!r} has no conversational antecedent in this session"
            )

# ---------------------------------------------------------------------------
# Confidence tiers
# ---------------------------------------------------------------------------

CONF_EXACT = 1.00     # perfect case-insensitive match
CONF_PARTIAL = 0.85   # single CONTAINS match
CONF_WORD = 0.80      # query is a complete word-token inside the full name
CONF_FUZZY = 0.72     # per-token difflib fuzzy match
CONF_THRESHOLD = 0.75 # minimum to be considered "confident" for auto-resolution


# ---------------------------------------------------------------------------
# EntityMatch
# ---------------------------------------------------------------------------

@dataclass
class EntityMatch:
    value: str           # resolved canonical name (or original when not resolved)
    confidence: float    # one of the CONF_ constants, or 0.0
    match_type: str      # "exact" | "partial" | "word" | "fuzzy" | "none"
    candidates: List[str]  # all matching canonical names (>1 → ambiguous)
    original: str        # raw name as typed by the user / extracted by LLM

    @property
    def is_confident(self) -> bool:
        return self.confidence >= CONF_THRESHOLD

    @property
    def is_ambiguous(self) -> bool:
        return len(self.candidates) > 1

    @property
    def is_unmatched(self) -> bool:
        return len(self.candidates) == 0


# ---------------------------------------------------------------------------
# NLUResult
# ---------------------------------------------------------------------------

@dataclass
class NLUResult:
    raw_question: str
    normalized_question: str
    rewritten_question: str           # canonical names substituted in — pass to GraphRAG
    intent: str
    intents: List[dict]               # sub-intents for multi_intent (already resolved)
    filters: dict
    employees: List[str]              # original names from LLM
    relationship: Optional[str]
    attribute: Optional[str]
    order: Optional[str]
    limit: Optional[int]
    resolved_employees: List[EntityMatch]
    ambiguous: Dict[str, List[str]]   # name → candidate list (when >1 match)
    suggestions: Dict[str, List[str]] # name → suggestion list (when 0 matches)
    extra: dict                       # intent-specific fields (agg_type, traversal, etc.)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _resolved_name_for(self, index: int) -> str:
        """
        Return the canonical name at position index, falling back to original.

        Auto-resolves any non-ambiguous, non-unmatched match regardless of the
        confidence tier — CONF_THRESHOLD is informational metadata (exposed via
        is_confident) but is not a hard gate on substitution.  Only truly
        ambiguous matches (>1 candidate) are left unresolved so the caller can
        show a "Did you mean?" prompt.
        """
        if index < len(self.resolved_employees):
            m = self.resolved_employees[index]
            if not m.is_ambiguous and not m.is_unmatched:
                return m.value
        return self.employees[index] if index < len(self.employees) else ""

    def _resolved_name_list(self) -> List[str]:
        """Return canonical employee names; ambiguous matches expand to ALL candidates."""
        names: List[str] = []
        for m in self.resolved_employees:
            if m.is_ambiguous:
                names.extend(m.candidates)
            elif not m.is_unmatched:
                names.append(m.value)
            else:
                names.append(m.original)
        return names

    # ------------------------------------------------------------------
    # Backward-compat dict — mirrors extract_intent() output shape
    # ------------------------------------------------------------------

    def to_dict(self) -> dict:
        """
        Return a dict matching the extract_intent() output shape so existing
        api.py dispatch code works unchanged.  Employee names are already
        substituted with their canonical forms wherever a confident,
        unambiguous match was found.
        """
        intent = self.intent
        d: dict = {"intent": intent}

        if intent == "employee_profile":
            names = self._resolved_name_list()
            d["employees"] = names
            d["employee"] = names[0] if names else (self.employees[0] if self.employees else "")
            return d

        if intent == "employee_relationship":
            d["employees"] = self._resolved_name_list()
            d["relationship"] = self.relationship or ""
            if self.extra.get("project"):
                d["project"] = self.extra["project"]
            return d

        if intent in ("employee_search", "count_query"):
            d["filters"] = self.filters
            d["all_employees"] = self.extra.get("all_employees", False)
            return d

        if intent == "attribute_search":
            d["filters"] = self.filters
            d["attribute"] = self.attribute
            return d

        if intent == "experience_rank":
            d["filters"] = self.filters
            d["order"] = self.order or "desc"
            d["limit"] = self.limit
            d["metric"] = self.extra.get("metric", "experience")
            return d

        if intent == "comparison":
            subject_type = self.extra.get("subject_type", "employee")
            d["subject_type"] = subject_type
            d["aspect"] = self.extra.get("aspect", "full")
            if subject_type == "employee":
                d["subjects"] = self._resolved_name_list()
            else:
                d["subjects"] = self.extra.get("subjects") or self.extra.get("subjects_raw", [])
            return d

        if intent == "skill_comparison":
            d.update(self.extra)   # skills_and, skills_or, skills_not, base_filters
            return d

        if intent == "aggregation":
            d.update(self.extra)   # aggregation_type, extremum, limit, order, [skill]
            return d

        if intent == "graph_traversal":
            d["traversal_type"] = self.extra.get("traversal_type", "")
            d["employee"] = self._resolved_name_for(0) or (self.employees[0] if self.employees else "")
            if "employee2" in self.extra:
                d["employee2"] = self.extra["employee2"]
            return d

        if intent == "multi_intent":
            d["intents"] = self.intents   # already resolved
            return d

        return d


# ---------------------------------------------------------------------------
# QueryNormalizer
# ---------------------------------------------------------------------------

class QueryNormalizer:
    """Expand common abbreviations and normalize whitespace."""

    _ABBREVS = [
        (r"\bwho's\b",            "who is"),
        (r"\bwhos\b",             "who is"),
        (r"\bwho\s+iz\b",         "who is"),
        (r"\biz\b",               "is"),      # colloquial spelling of "is"
        (r"\bcurr\s+proj\b",      "current project"),
        (r"\bdept\b",             "department"),
        (r"\breporting\s+mgr\b",  "reporting manager"),
        (r"\bmgr\b",              "manager"),
    ]

    def __init__(self):
        self._compiled = [
            (re.compile(p, re.IGNORECASE), r) for p, r in self._ABBREVS
        ]

    def normalize(self, question: str) -> str:
        q = question.strip()
        for pattern, repl in self._compiled:
            q = pattern.sub(repl, q)
        return re.sub(r"\s{2,}", " ", q).strip()


# ---------------------------------------------------------------------------
# EntityResolver
# ---------------------------------------------------------------------------

class EntityResolver:
    """
    Resolve a raw name string to a canonical Employee Full Name.

    Resolution order (same tiers as neo4j_service.resolve_employee_name, but
    returns a typed EntityMatch instead of Optional[str]):
      1. Exact case-insensitive match     → CONF_EXACT
      2. CONTAINS single match            → CONF_PARTIAL
      3. Word-token exact inside full name → CONF_WORD
      4. Per-token difflib fuzzy ≥ 0.72   → CONF_FUZZY
      5. No match                         → confidence 0.0, candidates []

    When CONTAINS returns >1 result and none is a unique word-token match,
    ALL candidates are returned (is_ambiguous == True) so the caller can
    show "Did you mean?" instead of guessing.
    """

    def __init__(self, db):
        self._db = db
        self._names_cache: Optional[List[str]] = None
        self._dept_cache:  Optional[List[str]] = None
        self._loc_cache:   Optional[List[str]] = None
        self._mgr_cache:   Optional[List[str]] = None
        self._role_cache:  Optional[List[str]] = None
        self._proj_cache:  Optional[List[str]] = None

    def _all_names(self) -> List[str]:
        if self._names_cache is None:
            self._names_cache = self._db._get_all_employee_names()
        return self._names_cache

    def _departments(self) -> List[str]:
        if self._dept_cache is None:
            self._dept_cache = self._db.get_all_departments()
        return self._dept_cache

    def _locations(self) -> List[str]:
        if self._loc_cache is None:
            self._loc_cache = self._db.get_all_locations()
        return self._loc_cache

    def _managers(self) -> List[str]:
        if self._mgr_cache is None:
            self._mgr_cache = self._db.get_all_managers()
        return self._mgr_cache

    def _roles(self) -> List[str]:
        if self._role_cache is None:
            self._role_cache = self._db.get_all_roles()
        return self._role_cache

    def _projects(self) -> List[str]:
        if self._proj_cache is None:
            self._proj_cache = self._db.get_all_projects()
        return self._proj_cache

    def resolve_employee(self, query: str) -> EntityMatch:
        query = query.strip()
        if not query:
            return EntityMatch("", 0.0, "none", [], query)

        q_lower = query.lower()

        # 1. Exact match
        try:
            with self._db.driver.session() as s:
                rec = s.run(
                    "MATCH (e:Employee) WHERE toLower(e.`Full Name`) = toLower($n) "
                    "RETURN e.`Full Name` AS name LIMIT 1",
                    n=query,
                ).single()
                if rec and rec["name"]:
                    return EntityMatch(rec["name"], CONF_EXACT, "exact", [rec["name"]], query)
        except Exception:
            pass

        # 2. CONTAINS partial
        try:
            with self._db.driver.session() as s:
                rows = list(s.run(
                    "MATCH (e:Employee) WHERE toLower(e.`Full Name`) CONTAINS toLower($n) "
                    "RETURN e.`Full Name` AS name ORDER BY e.`Full Name`",
                    n=query,
                ))
                matches = [r["name"] for r in rows if r["name"]]
                if len(matches) == 1:
                    return EntityMatch(matches[0], CONF_PARTIAL, "partial", matches, query)
                if len(matches) > 1:
                    word_exact = [m for m in matches if q_lower in [t.lower() for t in m.split()]]
                    if len(word_exact) == 1:
                        return EntityMatch(word_exact[0], CONF_WORD, "word", word_exact, query)
                    # Ambiguous — keep all (or the word-level subset if non-empty)
                    candidates = word_exact if word_exact else matches
                    return EntityMatch(query, 0.0, "none", candidates, query)
        except Exception:
            pass

        # 3. Fuzzy — full-name match first (handles multi-word typos like
        #    "P Siva Krshna" → "P Siva Krishna"), then per-token match
        #    (handles single-word typos like "chandna" → "Chandana J").
        best_score, best_name = 0.0, None
        for name in self._all_names():
            full_score = difflib.SequenceMatcher(None, q_lower, name.lower()).ratio()
            if full_score > best_score:
                best_score, best_name = full_score, name
            for token in name.split():
                tok_score = difflib.SequenceMatcher(None, q_lower, token.lower()).ratio()
                if tok_score > best_score:
                    best_score, best_name = tok_score, name
        if best_score >= CONF_FUZZY and best_name:
            return EntityMatch(best_name, CONF_FUZZY, "fuzzy", [best_name], query)

        return EntityMatch(query, 0.0, "none", [], query)

    # ------------------------------------------------------------------
    # Filter-value resolution (department, location, manager, role, project)
    # ------------------------------------------------------------------

    _DEPT_TYPES = ["department", "dept", "team", "group", "business unit", "unit"]
    _LOC_TYPES  = ["location", "office", "city", "site"]
    _ROLE_TYPES = ["role", "job title", "title", "designation", "position"]
    _PROJECT_TYPES = ["project", "current project"]

    def _strip_type_word(self, value: str, type_words: List[str]) -> str:
        """Strip a trailing entity-type word (fuzzy-matched) from a filter value."""
        words = value.split()
        if not words:
            return value
        last = words[-1].lower()
        for tw in type_words:
            if difflib.SequenceMatcher(None, last, tw.lower()).ratio() >= 0.75:
                return " ".join(words[:-1]).strip() or value
        return value

    def resolve_filter_value(self, filter_key: str, value: str) -> str:
        """
        Resolve a filter value (department / location / manager / role / project) to
        its canonical catalog form.

        Strategy:
          1. Strip trailing entity-type word ("aib departmnt" → "aib")
          2. Exact match (case-insensitive)
          3. Bidirectional CONTAINS (value in catalog OR catalog in value)
          4. First-token membership match
        Returns the original value unchanged when no confident match is found.
        """
        if filter_key == "department":
            catalog = self._departments()
            cleaned = self._strip_type_word(value, self._DEPT_TYPES)
        elif filter_key == "location":
            catalog = self._locations()
            cleaned = self._strip_type_word(value, self._LOC_TYPES)
        elif filter_key == "manager":
            catalog = self._managers()
            cleaned = value
        elif filter_key == "role":
            catalog = self._roles()
            cleaned = self._strip_type_word(value, self._ROLE_TYPES)
        elif filter_key == "project":
            catalog = self._projects()
            cleaned = self._strip_type_word(value, self._PROJECT_TYPES)
        else:
            return value  # skill, previous_project — pass through

        if not catalog:
            return value

        v = cleaned.lower()

        # 1. Exact
        for c in catalog:
            if c.lower() == v:
                return c

        # 2. Bidirectional CONTAINS
        bidir = [c for c in catalog if v in c.lower() or c.lower() in v]
        if len(bidir) == 1:
            return bidir[0]

        # 3. First-token match across all catalog names
        first_tok = v.split()[0] if v else ""
        if first_tok:
            ft_matches = [c for c in catalog if first_tok in [t.lower() for t in c.split()]]
            if len(ft_matches) == 1:
                return ft_matches[0]
            if ft_matches:
                bidir2 = [c for c in ft_matches if v in c.lower() or c.lower() in v]
                if len(bidir2) == 1:
                    return bidir2[0]

        return value  # no confident match

    def suggest_employees(self, query: str, n: int = 5) -> List[str]:
        """Top-N employee name suggestions for an unmatched query."""
        q_lower = query.lower()
        scored = []
        for name in self._all_names():
            best = max(
                (difflib.SequenceMatcher(None, q_lower, t.lower()).ratio() for t in name.split()),
                default=0.0,
            )
            scored.append((best, name))
        scored.sort(reverse=True)
        return [name for score, name in scored[:n] if score >= 0.5]


# ---------------------------------------------------------------------------
# NLUPipeline
# ---------------------------------------------------------------------------

class NLUPipeline:
    """
    Shared NLU pipeline.  Single entry point for both /chat and /graphrag:

        nlu_result = nlu.process(question)
    """

    def __init__(self, db):
        self._normalizer = QueryNormalizer()
        self._resolver = EntityResolver(db)

    def process(self, question: str) -> NLUResult:
        raw = question
        normalized = self._normalizer.normalize(question)

        # LLM intent extraction (may raise ValueError — propagated to caller)
        intent_dict = extract_intent(normalized)
        intent = intent_dict["intent"]

        if intent == "multi_intent":
            return self._process_multi(raw, normalized, intent_dict)

        employees = self._employees_from(intent_dict)
        _reject_unresolved_pronouns(employees)
        resolved = [self._resolver.resolve_employee(e) for e in employees]

        ambiguous: Dict[str, List[str]] = {}
        suggestions: Dict[str, List[str]] = {}
        for m in resolved:
            if m.is_ambiguous:
                ambiguous[m.original] = m.candidates
            elif m.is_unmatched:
                suggestions[m.original] = self._resolver.suggest_employees(m.original)

        rewritten = self._rewrite(normalized, employees, resolved)
        extra = self._build_extra(intent_dict)
        raw_filters = intent_dict.get("filters") or {}
        filters = self._resolve_filters(intent_dict)
        # Also substitute canonical filter values in the question text so GraphRAG
        # receives "AiB & Automation" instead of "AiB", etc.
        rewritten = self._rewrite_filter_values(rewritten, raw_filters, filters)

        # comparison: employee subjects are already resolved above via _employees_from
        # (subject_type == "employee" returns them into `employees`, same machinery as
        # employee_relationship). department/manager subjects have no such hook, so
        # canonicalize them here the same way filter values are canonicalized.
        if intent == "comparison" and intent_dict.get("subject_type") in ("department", "manager"):
            subj_type = intent_dict["subject_type"]
            raw_subjects = intent_dict.get("subjects", [])
            canonical_subjects = [self._resolver.resolve_filter_value(subj_type, s) for s in raw_subjects]
            extra["subjects"] = canonical_subjects
            for raw_s, canon_s in zip(raw_subjects, canonical_subjects):
                if canon_s.lower() != raw_s.lower():
                    rewritten = re.sub(re.escape(raw_s), canon_s, rewritten, count=1, flags=re.IGNORECASE)

        return NLUResult(
            raw_question=raw,
            normalized_question=normalized,
            rewritten_question=rewritten,
            intent=intent,
            intents=[],
            filters=filters,
            employees=employees,
            relationship=intent_dict.get("relationship"),
            attribute=intent_dict.get("attribute"),
            order=intent_dict.get("order"),
            limit=intent_dict.get("limit"),
            resolved_employees=resolved,
            ambiguous=ambiguous,
            suggestions=suggestions,
            extra=extra,
        )

    # ------------------------------------------------------------------
    # Multi-intent path
    # ------------------------------------------------------------------

    def _process_multi(self, raw: str, normalized: str, intent_dict: dict) -> NLUResult:
        all_employees: List[str] = []
        all_resolved: List[EntityMatch] = []
        resolved_intents: List[dict] = []
        ambiguous: Dict[str, List[str]] = {}
        suggestions: Dict[str, List[str]] = {}
        all_raw_filters: Dict[str, str] = {}
        all_canonical_filters: Dict[str, str] = {}

        for sub in intent_dict.get("intents", []):
            sub_emps = self._employees_from(sub)
            _reject_unresolved_pronouns(sub_emps)
            sub_resolved = [self._resolver.resolve_employee(e) for e in sub_emps]
            all_employees.extend(sub_emps)
            all_resolved.extend(sub_resolved)

            # Resolve filter values for this sub-intent and collect raw→canonical pairs
            sub_raw_filters = sub.get("filters") or {}
            sub_canonical_filters = self._resolve_filters(sub)
            all_raw_filters.update(sub_raw_filters)
            all_canonical_filters.update(sub_canonical_filters)

            # Build resolved copy of the sub-intent dict
            resolved_sub = dict(sub)
            if sub_canonical_filters:
                resolved_sub["filters"] = sub_canonical_filters

            sub_intent = sub.get("intent", "")
            if sub_intent == "employee_relationship":
                resolved_sub["employees"] = [
                    m.value if (not m.is_ambiguous and not m.is_unmatched) else e
                    for e, m in zip(sub_emps, sub_resolved)
                ]
            elif sub_intent == "employee_profile":
                if sub_emps and sub_resolved:
                    m = sub_resolved[0]
                    if not m.is_ambiguous and not m.is_unmatched:
                        resolved_sub["employee"] = m.value

            for m in sub_resolved:
                if m.is_ambiguous:
                    ambiguous[m.original] = m.candidates
                elif m.is_unmatched:
                    suggestions[m.original] = self._resolver.suggest_employees(m.original)

            resolved_intents.append(resolved_sub)

        rewritten = self._rewrite(normalized, all_employees, all_resolved)
        rewritten = self._rewrite_filter_values(rewritten, all_raw_filters, all_canonical_filters)

        return NLUResult(
            raw_question=raw,
            normalized_question=normalized,
            rewritten_question=rewritten,
            intent="multi_intent",
            intents=resolved_intents,
            filters={},
            employees=all_employees,
            relationship=None,
            attribute=None,
            order=None,
            limit=None,
            resolved_employees=all_resolved,
            ambiguous=ambiguous,
            suggestions=suggestions,
            extra={},
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _employees_from(intent_dict: dict) -> List[str]:
        """Extract the list of raw employee names from an intent dict."""
        intent = intent_dict.get("intent", "")
        if intent == "employee_profile":
            e = intent_dict.get("employee", "").strip()
            return [e] if e else []
        if intent == "employee_relationship":
            return [e for e in intent_dict.get("employees", []) if e]
        if intent == "graph_traversal":
            e = intent_dict.get("employee", "").strip()
            return [e] if e else []
        if intent == "comparison" and intent_dict.get("subject_type") == "employee":
            return [s for s in intent_dict.get("subjects", []) if s]
        return []

    @staticmethod
    def _build_extra(intent_dict: dict) -> dict:
        """Collect intent-specific fields not shared across all intents."""
        intent = intent_dict.get("intent", "")
        if intent in ("employee_search", "count_query"):
            return {"all_employees": intent_dict.get("all_employees", False)}
        if intent == "skill_comparison":
            return {
                "skills_and": intent_dict.get("skills_and", []),
                "skills_or": intent_dict.get("skills_or", []),
                "skills_not": intent_dict.get("skills_not", []),
                "base_filters": intent_dict.get("base_filters", {}),
            }
        if intent == "aggregation":
            extra: dict = {
                "aggregation_type": intent_dict.get("aggregation_type", ""),
                "extremum": intent_dict.get("extremum", False),
                "limit": intent_dict.get("limit", 10),
                "order": intent_dict.get("order", "desc"),
                "list_all": intent_dict.get("list_all", False),
            }
            if "skill" in intent_dict:
                extra["skill"] = intent_dict["skill"]
            return extra
        if intent == "experience_rank":
            return {"metric": intent_dict.get("metric", "experience")}
        if intent == "comparison":
            return {
                "subject_type": intent_dict.get("subject_type", "employee"),
                "aspect": intent_dict.get("aspect", "full"),
                "subjects_raw": intent_dict.get("subjects", []),
            }
        if intent == "graph_traversal":
            extra = {"traversal_type": intent_dict.get("traversal_type", "")}
            if "employee2" in intent_dict:
                extra["employee2"] = intent_dict["employee2"]
            return extra
        if intent == "employee_relationship" and "project" in intent_dict:
            return {"project": intent_dict["project"]}
        return {}

    _CANONICALIZABLE_FILTER_KEYS = ("department", "location", "manager", "role", "project")

    def _resolve_filters(self, intent_dict: dict) -> dict:
        """
        Resolve department/location/manager/role/project filter values to canonical
        catalog names — including their Phase 2 "not_"-prefixed (negation) and
        list-valued (OR-within-a-dimension) variants, e.g. not_location: "hyd" ->
        "Hyderabad", or department: ["aib", "data & analytics"] -> each item resolved
        independently, order preserved.
        """
        raw = intent_dict.get("filters") or {}
        if not raw:
            return {}
        out = dict(raw)
        for full_key, value in raw.items():
            base_key = full_key[4:] if full_key.startswith("not_") else full_key
            if base_key not in self._CANONICALIZABLE_FILTER_KEYS or not value:
                continue
            if isinstance(value, list):
                out[full_key] = [self._resolver.resolve_filter_value(base_key, str(v)) for v in value]
            else:
                out[full_key] = self._resolver.resolve_filter_value(base_key, str(value))
        return out

    @staticmethod
    def _rewrite_filter_values(question: str, raw_filters: dict, canonical_filters: dict) -> str:
        """
        Replace raw filter values (department/location/manager/role/project, including
        their Phase 2 not_-prefixed / list-valued variants) with their canonical catalog
        forms in the question text, e.g. "AiB department" -> "AiB & Automation department",
        "hyd" -> "Hyderabad", each item of a list value substituted independently.

        Filter keys the resolver doesn't canonicalize (skill, previous_project, ...) come
        back from `_resolve_filters` unchanged, so `canonical_str == raw_str` there and the
        text is left untouched.
        """
        rewritten = question
        for key, raw_value in raw_filters.items():
            canonical_value = canonical_filters.get(key)
            if not raw_value or not canonical_value:
                continue
            raw_items = raw_value if isinstance(raw_value, list) else [raw_value]
            canonical_items = canonical_value if isinstance(canonical_value, list) else [canonical_value]
            for raw_item, canonical_item in zip(raw_items, canonical_items):
                rewritten = NLUPipeline._rewrite_one_filter_value(rewritten, raw_item, canonical_item)
        return rewritten

    @staticmethod
    def _substitute_once(text: str, old: str, new: str, word_boundary: bool) -> str:
        """
        Shared single-occurrence, case-insensitive substring replace underlying both
        _rewrite() (employee names) and _rewrite_one_filter_value() (filter values).

        word_boundary is a deliberate per-caller choice, not a shared default: filter
        values use \\b so a short abbreviation like "hyd" can't match inside an
        unrelated longer word, while employee-name rewriting has never used \\b (kept
        as-is here to exactly preserve that already-validated Phase 1 behavior).
        """
        pattern = r"\b" + re.escape(old) + r"\b" if word_boundary else re.escape(old)
        return re.sub(pattern, new, text, count=1, flags=re.IGNORECASE)

    @staticmethod
    def _rewrite_one_filter_value(rewritten: str, raw_value, canonical_value) -> str:
        raw_str = str(raw_value).strip()
        canonical_str = str(canonical_value).strip()
        if not raw_str or canonical_str.lower() == raw_str.lower():
            return rewritten
        return NLUPipeline._substitute_once(rewritten, raw_str, canonical_str, word_boundary=True)

    @staticmethod
    def _rewrite(question: str, employees: List[str], resolved: List[EntityMatch]) -> str:
        """
        Replace raw employee names with canonical forms in the question text.

        Deduplicates by original name (case-insensitive) — multi_intent sub-questions
        that share the same referent (e.g. "Chandana" appearing in two sub-intents built
        from "Who is Chandana and what project is she working on?") would otherwise be
        substituted twice, and the second re.sub would match the canonical name's own
        substring (e.g. "Chandana" inside "Chandana J") and wrongly append the suffix
        again, producing "Chandana J J".
        """
        rewritten = question
        seen: set = set()
        for original, match in zip(employees, resolved):
            key = original.lower()
            if key in seen:
                continue
            seen.add(key)
            if not match.is_ambiguous and not match.is_unmatched and match.value != original:
                rewritten = NLUPipeline._substitute_once(rewritten, original, match.value, word_boundary=False)
        return rewritten
