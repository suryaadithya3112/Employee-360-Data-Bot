# BUG_FIX_SUMMARY.md

## Employee Information Bot — P0 + P1 Test Phase Bug Fix Reports

All bugs below were found through live execution of the 218 P0 and 115 P1 test cases from
`TEST_CASES.md` against the running backend (real Neo4j Aura database, real Azure OpenAI
`gpt-4.1-mini` deployment — no mocks). Every fix followed the same workflow: root cause explained
and a proposed fix presented, user approval obtained, fix applied, then verified end-to-end
through the live server (including a clean process restart to eliminate any doubt about stale
code) plus a regression sweep of related, previously-passing behavior.

**17 bugs found, 17 fixed, 0 remaining open.** BUG-001 through BUG-012 were found during the P0
phase; BUG-013 through BUG-017 during the P1 phase. An additional **4 narrow, well-understood
limitations** were found during the P1 phase and deliberately left unfixed (documented as
DEFERRED-001 through DEFERRED-004 below and in `FINAL_TESTING_REPORT.md`'s Remaining Known
Issues) — none are crashes or data-correctness bugs, and each includes the reasoning for why it
was deferred rather than fixed in this pass.

---

## BUG-001 — `profiles=true` silently ignored for skill/project searches and skill_comparison

- **Test ID:** API-CHAT-002
- **Bug description:** The `profiles=true` query parameter on `/chat` was silently ignored for
  `employee_search` queries filtered by `skill` or `project`, and for all `skill_comparison`
  queries — contradicting the endpoint's own documented contract.
- **Root cause:** In `api.py`'s `chat()`, the `"skill" in filters` and `"project" in filters`
  branches of `employee_search` each returned early without ever checking `profiles`. The
  `skill_comparison` handler had the same gap.
- **Files modified:** `api.py`
- **Functions modified:** `chat()` — the `employee_search` skill/project branches, and the
  `skill_comparison` branch.
- **Summary of changes:** Each branch now conditionally attaches `resp["profiles"] =
  db.get_employee_profiles_batch([...])` when `profiles` is true, reusing the existing batch-load
  helper already used elsewhere.
- **Why the fix works:** Closes the exact gap — all three branches now honor the flag consistently.
- **Regression risk:** Very low — purely additive; `profiles=false` (default) unchanged everywhere.
- **Tests rerun:** API-CHAT-002, project-filter + profiles, skill_comparison + profiles, plus 4
  regression checks (default-false paths, generic employee_search, SKL-005, SKL-007) — all PASS.
- **Final status:** PASS

---

## BUG-002 — GraphRAG fabricates a project-name split on plural phrasing

- **Test ID:** API-GRAG-004
- **Bug description:** *"What projects is she working on?"* fabricated *"two projects: Customer 360
  Agent and Royalty Agent"* from a single `CurrentProject` value containing `&`
  (`"Customer 360 Agent & Royalty agent"`). Reproduced 100%.
- **Root cause investigation:** Multi-step — two initial fix attempts targeted GraphRAG's
  Text2Cypher/generation pipeline (`graphrag_chat.py`) and were proven ineffective against a
  verified-clean process, despite one technique (the library's `examples=` parameter) working when
  tested standalone. Tracing `api.py`'s `/graphrag` routing revealed the real cause: this question
  classifies as `employee_relationship`, which takes a "programmatic path" using
  `llm.generate_response()` from `llm_service.py` — a completely different code path than
  GraphRAG's own pipeline. `llm_service.py`'s system prompt had no instruction that a context field
  is one atomic value even if it contains `&`.
- **Files modified:** `llm_service.py` (the actual fix), `graphrag_service.py` (kept as verified
  defense-in-depth for the independent Text2Cypher path), `graphrag_chat.py` (docstring only —
  the two ineffective prompt edits were reverted).
- **Functions modified:** `llm_service.py`: `_SYSTEM_PROMPT`. `graphrag_service.py`: added
  `_ATOMIC_VALUE_EXAMPLE`, wired into `ask_graphrag()`.
- **Why the fix works:** Verified directly against the live Azure OpenAI deployment before and
  after the change — baseline reproduced the bug 3/3, fixed prompt corrected it 3/3.
- **Regression risk:** Low — additive prompt sentence; verified against 3 regression scenarios
  (multi-employee context, missing-info context, singular-phrasing sanity check).
- **Tests rerun:** API-GRAG-004 full flow, 3x direct repeat, BUG-001 regression, `/chat`
  employee_relationship, `/ask/{employee_name}` — all PASS.
- **Final status:** PASS
- **Process note:** Discovered `uvicorn --reload`'s file-watcher was unreliable in this OneDrive-
  synced project directory; switched to running without `--reload` and manually restarting after
  every subsequent source change for the remainder of the test session.

---

## BUG-003 — Unrequested `client` sub-intent fabricated for "current project" phrasing

- **Test ID:** ERL-014
- **Bug description:** *"What is the project number for Chandana J's current project?"* returned an
  unrequested extra `multi_intent` sub-intent for `client` (a previous-project-only, unrelated
  attribute). Reproduced 3/3.
- **Root cause:** `query_router.py` already has an explicit rule forbidding this kind of
  over-splitting, and a working example for the simpler phrasing "What is X's project number?" —
  but no example covered the "X's **current** project" qualifier specifically, and the LLM
  over-generalized it.
- **Files modified:** `query_router.py` (few-shot example data only).
- **Summary of changes:** Added one targeted example matching the exact failing phrasing.
- **Regression risk:** Very low — purely additive.
- **Tests rerun:** ERL-014 x3, 3 nearby examples, BUG-001/002 regressions — all PASS.
- **Final status:** PASS

---

## BUG-004 — Plural "employee counts" phrasing not recognized

- **Test ID:** PREVP-006
- **Bug description:** *"Previous project employee counts"* (plural) was classified as a plain list
  instead of per-project counts; confirmed to also affect the current-project analog.
- **Root cause:** `query_router.py`'s `_PROJECT_COUNT_SIGNAL_PATTERN` regex used `\bemployee\s+
  count\b`/`\bheadcount\b` — the trailing `\b` doesn't match when immediately followed by "s".
- **Files modified:** `query_router.py` (regex constant only).
- **Summary of changes:** Made "count"/"headcount" optionally plural (`counts?`/`headcounts?`).
- **Regression risk:** Very low — strict superset of the previous pattern.
- **Tests rerun:** PREVP-006, current-project analog, singular form, ranking-language non-collision,
  "headcount" singular, plain-list phrasing — all PASS.
- **Final status:** PASS

---

## BUG-005 — "Most junior" ranks descending instead of ascending

- **Test ID:** RANK-004
- **Bug description:** *"Who is the most junior employee?"* returned the same top result as "most
  experienced" — inverted direction.
- **Root cause:** `_ASC_KEYWORDS_PATTERN` only recognized the hyphenated `junior-most`, not the
  natural word order `most junior`, so the bare word "most" fell through to the DESC pattern.
- **Files modified:** `query_router.py` (regex constant only).
- **Summary of changes:** Added bare `junior` as an ASC keyword alternative.
- **Regression risk:** Very low — scoped to the already-classified `experience_rank` branch.
- **Tests rerun:** RANK-004 (now correctly ascending, 0.1-year employee), "senior-most" regression —
  PASS.
- **Final status:** PASS

---

## BUG-006 — Employees with no recorded experience rank as "most experienced"

- **Test ID:** RANK-001 / RANK-002
- **Bug description:** An employee with `total_experience: None` ranked #1 "most experienced".
- **Root cause:** `neo4j_service.py`'s `ORDER BY total_experience DESC` had no null-handling;
  Neo4j's Cypher treats `NULL` as the largest value by default, sorting nulls to the top in `DESC`.
- **Files modified:** `neo4j_service.py`.
- **Functions modified:** `get_employees_ranked_by_experience()`.
- **Summary of changes:** Added `e.\`Total Experience\` IS NOT NULL` to the `WHERE` clause.
- **Regression risk:** Very low — only removes rows with no meaningful value; verified top-5/
  bottom-5 and department-filtered rankings unchanged otherwise.
- **Tests rerun:** RANK-001, RANK-002, RANK-003, RANK-008 — all PASS.
- **Final status:** PASS

---

## BUG-007 — "How many employees in total?" falls to GraphRAG fallback

- **Test ID:** CNT-001
- **Bug description:** Criterion-less "how many employees total" questions (5 phrasings tested)
  never classified as `count_query`, falling to the GraphRAG safety net instead. The GraphRAG
  answer happened to be correct, but the structured path never fired.
- **Root cause:** `count_query` + `all_employees:true` is documented as supported, but the only
  worked example for this combination was for `employee_search`, never `count_query`.
- **Files modified:** `query_router.py` (few-shot example data only).
- **Summary of changes:** Added one `count_query` + `all_employees:true` example.
- **Regression risk:** Very low — purely additive.
- **Tests rerun:** 3 phrasing variants, `employee_search`/`all_employees` regression, filtered
  `count_query` regression — all PASS.
- **Final status:** PASS
- **Process note:** Discovered mid-investigation that standalone tests had been sharing a `default`
  session_id, causing unintended conversational-context leakage between unrelated tests. Not an
  application defect — switched to fresh, randomized session_ids for all subsequent standalone
  tests.

---

## BUG-008 — "There" idiom misclassifies a project referent as a location

- **Test ID:** CTX-F3-02
- **Bug description:** *"How many are there?"* (after "Who works on Bench-India?") correctly
  identified the project referent but produced `filters: {location: 'Bench-India'}` instead of
  `{project: 'Bench-India'}`, giving a misleading `count: 0`.
- **Root cause:** `conversation_context.py`'s idiom substitution used a bare preposition ("are **at**
  Bench-India") for the project case — "at \<place\>" reads as locative to the downstream classifier.
- **Files modified:** `conversation_context.py`.
- **Summary of changes:** Changed the project-case substitution to "are **working on** \<value\>",
  matching the codebase's established project-membership phrasing.
- **Regression risk:** Very low — one branch of one helper; department/location case untouched.
- **Tests rerun:** Full CTX-F3 flow (now matches CTX-F3-01's count), department/location regression
  — PASS.
- **Final status:** PASS

---

## BUG-009 — "What is X's team?" (interrogative) misroutes to department lookup

- **Test ID:** PRON-007
- **Bug description:** *"What is that manager's team?"* resolved to the manager's own department
  instead of his direct reports.
- **Root cause:** `query_router.py` already has an explicit rule that "X's team" means direct
  reports, with a working imperative example ("Show X's team"). No interrogative ("What is X's
  team?") counter-example existed, and the LLM defaulted to the far more common attribute-lookup
  pattern for that grammatical frame.
- **Files modified:** `query_router.py` (few-shot example data only).
- **Summary of changes:** Added the interrogative-frame example next to the existing imperative one.
- **Regression risk:** Very low — purely additive.
- **Tests rerun:** Direct isolated test, full PRON-007 flow, "Which team does X belong to?"
  regression, MGR-004 imperative regression — all PASS.
- **Final status:** PASS

---

## BUG-010 — "X's headcount" defaults to department even for a project name

- **Test ID:** PRON-008
- **Bug description:** *"What is that project's headcount?"* resolved to `department` instead of
  `project`, giving a misleading `count: 0`.
- **Root cause:** The only concrete "headcount" example in the whole prompt was department-scoped
  ("Top 5 departments by headcount"); with no project-scoped counter-example, the LLM defaulted
  every "X's headcount" question to department.
- **Files modified:** `query_router.py` (few-shot example data only).
- **Summary of changes:** Added a project-scoped "headcount" example.
- **Regression risk:** Very low — purely additive.
- **Tests rerun:** Direct isolated test, full PRON-008 flow, 2 department-headcount regressions —
  all PASS.
- **Final status:** PASS

---

## BUG-011 — GraphRAG denies previous-project data that exists

- **Test ID:** GRAG-013
- **Bug description:** *"What previous projects has Chandana J worked on?"* via `/graphrag` claimed
  no information existed, despite the data being present and retrievable.
- **Root cause:** Direct retrieval and direct full-pipeline tests both confirmed GraphRAG itself
  works correctly — the bug was in `api.py`'s `/graphrag` routing. This question classifies as
  `employee_relationship`/`previous_projects`, which used `db.get_context_text()` for its
  "programmatic path" context — a function that only ever includes current-project fields, never
  previous-project data. The already-existing `project_role` special-case in the same handler was
  built for exactly this class of problem but wasn't extended to cover `previous_projects`.
- **Files modified:** `api.py`.
- **Functions modified:** `graphrag()` route handler — extended the `project_role` special-case.
- **Summary of changes:** Generalized the condition to `relationship in ("project_role",
  "previous_projects")`, reusing the existing structured `db.get_employee_relationship()` +
  `_build_relationship_answer()` path for both.
- **Regression risk:** Very low — extends a proven pattern with already-tested methods.
- **Tests rerun:** GRAG-013 x3, GRAG-014, `project_role` regression, GRAG-030 regression, `/chat`
  ERL-005 regression — all PASS.
- **Final status:** PASS

---

## BUG-012 — GraphRAG cannot find or confirm unallocated employees

- **Test ID:** GRAG-020
- **Bug description:** *"Who is Unallocated?"* via `/graphrag` claimed no information existed,
  despite 88 employees genuinely having 0% allocation (verified via the router's own filter).
- **Root cause — two independent, stacked layers:**
  1. **Retrieval:** The existing Text2Cypher example required a `WORKS_ON` relationship to exist to
     check `Allocation % = 0`, so it could never find employees with no current project at all
     (0 records vs. the router's 88). Fixed with a `CALL () { ... UNION ... }` query covering both
     "no relationship" and "explicit 0%" cases — verified live to return the correct 88.
  2. **Generation:** Even after fixing retrieval (confirmed all 88 records reaching the generation
     step via `return_context=True`), the answer still denied the information — because the `RETURN`
     clause had no explicit status/label field for the LLM to point to as evidence, unlike every
     other working allocation example. Fixed by adding `'Unallocated' AS allocation_status` to the
     `RETURN` clause.
- **Files modified:** `graphrag_chat.py`.
- **Functions modified:** `build_retriever()` — the "unallocated" list and count examples.
- **Regression risk:** Low — scoped to two examples; verified 5 nearby allocation examples unaffected.
- **Tests rerun:** GRAG-020 x2 (now correct), 5 regression checks — all PASS.
- **Final status:** PASS for GRAG-020 as written.
- **Related, unfixed observations (out of GRAG-020's scope):**
  1. The count-phrasing variant ("How many employees are unallocated?") still fails live via
     `/graphrag` despite both retrieval and the full pipeline (tested directly) being correct — this
     is a separate router-level NLU misclassification (the same "programmatic path bypass" pattern
     as BUG-002/BUG-011), not a GraphRAG example problem. Would need its own investigation to fix.
  2. "Which employees are allocated less than 50%?" shows an unrelated quirk (confirmed pre-existing
     via `git diff`, not caused by this fix) — noted for awareness, not part of this fix's scope.

---

## BUG-013 — Real 503 crash on cross-dimension "or" questions (list-valued filters)

- **Test ID:** ES-011
- **Bug description:** "Who works in Hyderabad or is on Bench-India?" caused a genuine 503 crash
  (CypherSyntaxError: expected String but was List<String>), not a routing quirk.
- **Root cause:** get_employees_by_project_details() bound a filter value directly as a single
  Cypher string parameter with no list-normalization; a cross-dimension "or" question produces
  list-valued filters ({"project": ["Bench-India"]}), which crashed the query. Found the identical
  vulnerability in the sibling get_employees_by_skill_details() (explicitly documented as mirroring
  the project method) while investigating, including a second crash point.
- **Files modified:** neo4j_service.py.
- **Functions modified:** get_employees_by_project_details(), get_employees_by_skill_details().
- **Summary of changes:** Both methods now normalize their filter value the same way
  _build_filter_clauses() already does elsewhere, building an OR-condition across all values with
  individually-parameterized Cypher params.
- **Regression risk:** Low — only changes behavior for the previously-crashing list-valued case.
- **Tests rerun:** ES-011 x3 (no crash, 29 correct employees), 5 regression checks — all PASS.
- **Final status:** PASS

## BUG-014 — "Which project had the most employees?" returns the full unranked list

- **Test ID:** PREVP-008 / CPR-006
- **Bug description:** Both returned the entire unranked project list instead of just the
  project(s) tied at the maximum, unlike the working department/manager/skill/location analogs.
- **Root cause:** _AGG_EXTREMUM_PATTERN's regex used \S+ (a single token) for the dimension-name
  placeholder between "which" and "has"/"have" — works for one-word dimensions ("department") but
  fails for two-word dimensions ("current project"/"previous project"). A first hypothesis
  (ordering bug) was tested, found insufficient on its own, and kept as a valid secondary defensive
  fix; the actual fix was the regex correction.
- **Files modified:** query_router.py (regex constants only).
- **Summary of changes:** Changed the three \S+ placeholders to (?:\w+\s+){0,1}\w+ (one or two
  words), and added "had" alongside "has"/"have" in the verb alternation.
- **Regression risk:** Very low — verified against 8 regression scenarios, all unchanged.
- **Tests rerun:** PREVP-008, CPR-006, PPR-007 (tie-aware), 8 regression checks — all PASS.
- **Final status:** PASS

## BUG-015 — "Compare the skills/experience/managers of X and Y" misroutes

- **Test ID:** CMP-004 / CMP-005 / CMP-007
- **Bug description:** All three routed to employee_relationship (flat list, no comparison
  framing) instead of comparison, even though comparison's own code already fully supports these
  three aspects — the analogous allocation/project/department/role aspects worked.
- **Root cause:** Missing few-shot examples — the LLM had zero worked examples for aspect="skills",
  "experience", or the narrowed employee-level "manager", so it fell back to the more common
  employee_relationship pattern.
- **Files modified:** query_router.py (few-shot example data only).
- **Summary of changes:** Added 3 examples matching the existing convention.
- **Regression risk:** Very low — purely additive.
- **Tests rerun:** CMP-004/005/007 (now correct), CMP-001/002/009 regressions — all PASS.
- **Final status:** PASS

## BUG-016 — "Who shares skills with X?" structurally broken for ~98% of employees

- **Test ID:** TRAV-006
- **Bug description:** Returned 0 results despite Chandana J having common skills shared by dozens
  of other employees.
- **Root cause:** find_employees_shared_skills() matched via shared Skill-node identity, but 175 of
  178 Skill nodes (98%, verified directly against the database) are private, per-employee nodes —
  the same-node pattern could only ever find the rare ~4 accidentally-shared nodes.
- **Files modified:** neo4j_service.py.
- **Functions modified:** find_employees_shared_skills() (full rewrite).
- **Summary of changes:** Rewrote to match by skill VALUE (lowercased, comma-split token) instead of
  node identity — the same tokenization approach already proven correct in rank_dimension()'s
  skill-ranking branch. Also deduped the final shared-skills list per row.
- **Why the fix works:** Verified directly against the live database before applying — 136 genuine
  results in 0.26s (vs. the broken 0).
- **Regression risk:** Low — full rewrite of one method, but verified correct and performant before
  touching the source; other traversal types confirmed unaffected.
- **Tests rerun:** TRAV-006 x2, 4 regression checks, 1 new-employee spot-check — all PASS.
- **Final status:** PASS

## BUG-017 — "Same department as X" answers with the wrong dimension (same manager)

- **Test ID:** MHOP-002
- **Bug description:** Silently answered with "same manager" results instead of "same department" —
  a wrong dimension, not a graceful fallback, with no indication of the mismatch.
- **Root cause:** No same_department traversal type existed; the LLM force-fit "same department"
  into the semantically-closest existing option (same_manager).
- **Decision:** Implemented the full fix (genuine same_department support) rather than a minimal
  "route to fallback" fix, since this is an expected capability and the existing same_manager
  implementation was directly mirrorable at low risk.
- **Files modified:** neo4j_service.py, query_router.py, api.py.
- **Summary of changes:** Added find_employees_same_department() (direct mirror of
  find_employees_same_manager()), registered same_department as a 5th valid traversal type with 2
  routing examples, and wired it into api.py's traversal dispatch and message builder.
- **Regression risk:** Low — new method and new branches only; verified via 7 regression checks
  covering all 4 pre-existing traversal types plus related disambiguation rules.
- **Tests rerun:** MHOP-002 (2 phrasings), 7 regression checks — all PASS.
- **Final status:** PASS

---

## Deferred Findings (documented, not fixed)

These were investigated to a clear root cause but deliberately left unfixed in this pass — none
are crashes or data-correctness bugs, and each is either a narrow edge case, a larger-scope
capability request, or a self-constructed test phrasing unlikely to reflect real usage.

- **DEFERRED-001** (TRAV-010 / GRAG-025): "Who shares the most skills with X?" via /graphrag gives
  a vague answer because the router's programmatic-path shortcut (fixed for correctness by BUG-016)
  still returns an unranked list with no per-person shared-skill count, so the LLM can't identify
  "the most." The native GraphRAG Text2Cypher pipeline already handles this correctly when not
  intercepted by the router shortcut.
- **DEFERRED-002** (MHOP-011): "Find employees who work with X and also know Y" drops the skill
  filter, returning all coworkers rather than the filtered subset — correct-but-incomplete, not
  wrong. Would need a general "traversal + filter" composition capability across all 5 traversal
  types.
- **DEFERRED-003** (CPR-008 / PPR-008): "...employee counts, no ranking" still routes to the
  ranking shape because the regex only detects the presence of the word "ranking," not its
  negation. A self-constructed test phrasing unlikely to reflect real user language; the underlying
  capability works correctly for realistic phrasings (e.g. CURP-007).
- **DEFERRED-004** (PRON-002): "Who reports to him?" (cold start) returns a technically graceful
  but confusingly-worded zero-result, because the pronoun-rejection safety net only checks the
  primary "employee" field, not filter values like "manager" that a bare pronoun can also land in.
