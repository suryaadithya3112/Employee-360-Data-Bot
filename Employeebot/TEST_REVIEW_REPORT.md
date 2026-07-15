# TEST_REVIEW_REPORT.md

## Employee Information Bot -- Test Suite Quality Review

Reviews the 372 test cases in `TEST_CASES.md` for duplication, unsupported capabilities, dataset dependency, and safe-to-skip candidates ahead of the final pre-deployment execution pass. This is documentation and analysis only -- `TEST_CASES.md`, `TEST_EXECUTION_SHEET.md`, and `TEST_PRIORITY.md` were not modified, no tests were executed, and no source code was touched. No test case was deleted; everything below is a recommendation for the human tester to apply at their discretion during execution.

---

## 1. Duplicate / Redundant Test Cases

Detected by normalizing every non-REST test question (lowercased, trailing punctuation stripped, whitespace collapsed) and grouping exact matches. **41 groups** share normalized text with at least one other test case. Each group was then split into three kinds:

- **True duplicates** -- identical question, identical casing, same effective code path (both via `/chat`, neither part of a required conversation-flow setup turn). These add no incremental coverage; recommend running only the kept ID.
- **Legitimate overlaps** -- same wording but a different, load-bearing purpose: a required setup turn inside a Conversation Context flow, or the same question verified independently against `/graphrag` (or the `/chat` API-contract section) instead of the router. These are **not** recommended for skipping.
- **Case variants** -- same wording except for capitalization (e.g. `Bench` vs `bench` vs `BENCH`), deliberately testing case-insensitive matching. **Not** recommended for skipping.

### 1a. True duplicates (28 groups, 30 skippable IDs)

| Keep (canonical) | Skip (redundant) | Question |
|---|---|---|
| EP-012 (P1, Employee Profile) | EDGE-003 (P2, Edge Cases) | Who is Chnadana J? |
| SKL-001 (P0, Skills) | ES-003 (P0, Employee Search) | Who knows Python? |
| LOC-001 (P0, Location) | ES-004 (P0, Employee Search) | Who is in Hyderabad? |
| MGR-003 (P0, Manager) | ES-005 (P0, Employee Search) | Who reports to Anil Kumar Reddy Aduri? |
| CURP-001 (P0, Current Project) | ES-007 (P0, Employee Search), PNM-001 (P0, Project Name Matching) | Who works on Bench? |
| ES-016 (P0, Employee Search) | RANK-015 (P0, Ranking) | Employees sorted alphabetically |
| ERL-001 (P0, Employee Relationship) | MGR-002 (P0, Manager) | Who is Chandana J's manager? |
| SKL-002 (P0, Skills) | ERL-003 (P0, Employee Relationship) | What skills does Ora Vaibhav have? |
| CURP-002 (P0, Current Project) | ERL-004 (P0, Employee Relationship) | Which project is Chandana J working on? |
| ERL-005 (P0, Employee Relationship) | PREVP-001 (P0, Previous Project) | What previous projects has Chandana J worked on? |
| PROLE-001 (P0, Project Role) | ERL-006 (P0, Employee Relationship), PREVP-004 (P0, Previous Project) | What role did Chandana J have on FAB AIDA? |
| EMAIL-001 (P0, Work Email) | ERL-008 (P0, Employee Relationship) | What is Chandana J's work email? |
| CNT-007 (P1, Count Queries) | DEP-007 (P1, Department) | How many departments are there? |
| MHOP-010 (P1, Multi-hop Queries) | MGR-005 (P1, Manager) | Who else reports to Chandana J's manager? |
| CNT-005 (P0, Count Queries) | MGR-006 (P0, Manager) | How many employees report to Anil Kumar Reddy Aduri? |
| CNT-009 (P0, Count Queries) | LOC-004 (P0, Location) | Count of employees in Hyderabad |
| CNT-003 (P0, Count Queries) | SKL-011 (P0, Skills) | How many employees know Python? |
| CURP-006 (P0, Current Project) | EDGE-015 (P2, Edge Cases) | List all current projects |
| CNT-004 (P0, Count Queries) | CURP-009 (P0, Current Project) | How many employees are on Bench? |
| TRAV-003 (P1, Graph Traversal) | CURP-010 (P1, Current Project) | List employees working on the same project as Chandana J |
| PREVP-005 (P0, Previous Project) | EDGE-016 (P2, Edge Cases) | List all previous projects |
| PREVP-008 (P1, Previous Project) | PPR-006 (P1, Previous Project Ranking) | Which previous project had the most employees? |
| AGG-002 (P0, Aggregation) | EDGE-012 (P2, Edge Cases) | Top 5 departments by employee count |
| CNT-008 (P0, Count Queries) | AGG-008 (P0, Aggregation) | How many projects have employees who know Python? |
| AGG-013 (P1, Aggregation) | CPR-003 (P1, Current Project Ranking) | Top 20 current projects by headcount |
| MHOP-009 (P0, Multi-hop Queries) | TRAV-008 (P1, Graph Traversal) | What connects Chandana J and Ora Vaibhav? |
| PRON-001 (P0, Pronoun Resolution) | EDGE-006 (P2, Edge Cases) | What is her department? |
| EDGE-009 (P2, Edge Cases) | PNM-006 (P2, Project Name Matching) | Who is part of the Bench-India project? |

The 'keep' choice always prefers the higher-priority copy first (a P0 duplicate is always kept over a P1/P2 one, even if the P1/P2 copy lives in a more topically specific section), then the most topically specific category, then ID order.

### 1b. Legitimate cross-endpoint overlaps (not skippable)

These share wording with a router-path (`/chat`) test but independently verify the **GraphRAG** path (`/graphrag` or the `GraphRAG` category) or the **API contract** sections -- keep both, since a router-only pass would leave the GraphRAG/Text2Cypher path and the documented API response shape unverified.

| All IDs sharing this wording | Endpoint-specific ID(s) to keep regardless | Question |
|---|---|---|
| EP-002, GRAG-015 | GRAG-015 | Tell me about Chandana J |
| ES-001, GRAG-001 | GRAG-001 | Who works in AiB & Automation? |
| ES-005, MGR-003, GRAG-004 | GRAG-004 | Who reports to Anil Kumar Reddy Aduri? |
| ES-007, CURP-001, CTX-F3-01, GRAG-012, PNM-001, PNM-002, PNM-003 | GRAG-012 | Who works on Bench? |
| ERL-001, MGR-002, CTX-F2-01, GRAG-003 | GRAG-003 | Who is Chandana J's manager? |
| ERL-003, SKL-002, GRAG-005 | GRAG-005 | What skills does Ora Vaibhav have? |
| ERL-005, PREVP-001, GRAG-013 | GRAG-013 | What previous projects has Chandana J worked on? |
| ERL-008, EMAIL-001, GRAG-017 | GRAG-017 | What is Chandana J's work email? |
| ERL-009, GRAG-018 | GRAG-018 | Who is P Siva Krishna's PM? |
| LOC-006, GRAG-028 | GRAG-028 | Who in Hyderabad reports to Anil Kumar Reddy Aduri? |
| SKL-007, GRAG-007 | GRAG-007 | Who knows Java or Spring but not Hibernate? |
| SKL-010, GRAG-009 | GRAG-009 | Who works in AiB & Automation and knows Python? |
| SKL-011, CNT-003, GRAG-016 | GRAG-016 | How many employees know Python? |
| CURP-010, TRAV-003, GRAG-022 | GRAG-022 | List employees working on the same project as Chandana J |
| PREVP-002, GRAG-014 | GRAG-014 | Which employees previously worked on FAB AIDA? |
| TRAV-009, GRAG-024 | GRAG-024 | Show employees with similar skills to Chandana J |
| TRAV-010, GRAG-025 | GRAG-025 | Who shares the most skills with Chandana J? |
| GRAG-023, MHOP-015 | GRAG-023 | Which employees under Anil Kumar Reddy Aduri know Python? |

### 1c. Legitimate conversation-flow overlaps (not skippable)

These share wording with a standalone test but are a **required setup turn** inside a multi-turn Conversation Context flow (`CTX-F*`) -- the flow cannot be executed without issuing this exact turn in sequence, so it is not redundant even though the same question appears standalone elsewhere.

| All IDs sharing this wording | Flow-turn ID(s) to keep regardless | Question |
|---|---|---|
| EP-001, CTX-F1-01, CTX-F5-01 | CTX-F1-01, CTX-F5-01 | Who is Chandana J? |
| ES-007, CURP-001, CTX-F3-01, GRAG-012, PNM-001, PNM-002, PNM-003 | CTX-F3-01 | Who works on Bench? |
| ERL-001, MGR-002, CTX-F2-01, GRAG-003 | CTX-F2-01 | Who is Chandana J's manager? |
| CMP-001, CTX-F6-01 | CTX-F6-01 | Compare Chandana J and Ora Vaibhav |
| CTX-F1-02, CTX-F6-02, PRON-001, EDGE-006 | CTX-F1-02, CTX-F6-02 | What is her department? |

### 1d. Case-variant families (not skippable)

| IDs (each a distinct casing) | Normalized question |
|---|---|
| EDGE-007, EP-006 | who is chandana |
| CURP-001, ES-007, PNM-001, PNM-002, PNM-003 | who works on bench |

Additionally, two pairs are **near-duplicates worth a mention but not recommended for skipping**, because their expected behaviour differs even though the question text is similar:
- `EP-006` ("Who is chandana") assumes the partial match resolves cleanly; `EDGE-007` (same question) explicitly tests the *ambiguous* 'Did-you-mean' branch. Keep both -- they exercise different outcomes of the same lookup depending on live data (how many employees contain 'Chandana' as a token).
- `ERL-006` / `PREVP-004` / `PROLE-001` are true text duplicates (see 1a above) but note that `PROLE-003`/`PROLE-006` and `ERL-017` are *not* duplicates of these -- they test the negative case (project never worked on), a distinct code path.

---

## 2. Unsupported / Not-Yet-Implemented Test Cases

These test cases deliberately probe a capability that the static code analysis could **not** confirm is implemented as a distinct, native code path. They are still valuable to run -- the correct outcome is verifying *graceful fallback* (usually to GraphRAG, or to a generic 'not supported this way' answer), not a 200 with the exact structured shape the question implies. Do not treat a fallback response as a failure; treat a crash, 500, or fabricated/incorrect answer as one.

| Test ID | Question | Why it's unsupported as a *native* capability |
|---|---|---|
| MHOP-004 | Find employees with the same previous project as Chandana J | `neo4j_service.py` has no `find_employees_same_previous_project` peer-traversal method -- only 'who worked on named project X' lookups exist. No router intent covers this. |
| MHOP-002 | Find employees in the same department as Chandana J | `_VALID_TRAVERSAL_TYPES` only contains coworkers_project / same_manager / shared_skills / connecting_projects -- there is no native 'same_department' traversal type. |
| TRAV-009 | Show employees with similar skills to Chandana J | Ranked skill-similarity is a GraphRAG-only Text2Cypher few-shot pattern; it is not one of the router's 4 valid `traversal_type` values, so `/chat` cannot natively serve it as `graph_traversal`. |
| TRAV-010 | Who shares the most skills with Chandana J? | Same gap as TRAV-009 -- ranked-similarity-with-cutoff exists only in the GraphRAG few-shot examples, not the router. |
| MHOP-014 | Show employees with similar skills to Chandana J who are also in Hyderabad | Compounds the TRAV-009/010 gap with an additional filter -- confirmed GraphRAG-only, no router equivalent at all. |
| CMP-011 | Compare departments | The `comparison` intent requires >=2 concrete subject names per `_validate_intent` -- a bare 'compare departments' with no names cannot become a valid comparison intent by design (this is intentional input validation, not a missing feature). |

Two further cases are **untestable without special infrastructure** rather than unsupported -- they require deliberately breaking a downstream dependency:

| Test ID | Question | Requirement |
|---|---|---|
| ERR-012 | What role did Chandana J have on FAB AIDA? (simulate Azure OpenAI outage) | Requires forcing the Azure OpenAI call to fail (e.g. revoke the key temporarily, point at an invalid endpoint) to observe the 503 path in `llm_service.py`. |
| API-GRAG-008 | GET /graphrag?question=... (simulate Neo4j connectivity failure) | Requires forcing the Neo4j driver/schema fetch to fail to observe `/graphrag`'s unique top-level 500 catch-all. |

---

## 3. Dataset-Dependent Test Cases

Nearly every functional test case in this suite references specific live entities (`Chandana J`, `Ora Vaibhav`, `P Siva Krishna`, `Shivani Mahapatra`, `Anil Kumar Reddy Aduri`, `AiB & Automation`, `Data & Analytics`, `FAB AIDA`, `Bench`, `Hyderabad`, and skills such as `Python`/`React`) because these were the entities **confirmed present** in the live dataset at the time `TEST_CASES.md` was generated. If the underlying Neo4j dataset is replaced, refreshed, or anonymized before the test pass, essentially the whole suite (all P0/P1 functional categories) would need these names substituted for equivalents that exist in the new dataset. That is a general caveat covering the bulk of the suite, not a per-test defect.

Two narrower risk tiers are worth calling out specifically:

### 3a. HIGH RISK -- values not confirmed live at all (verify before running)

These reference values that static analysis could **not** confirm exist in the current dataset. Run `GET /rank/project` and `GET /rank/previous_project` first; skip or substitute a real value if these don't exist.

| Test ID | Question | Value in question |
|---|---|---|
| PNM-006 | Who is part of the Bench-India project? | `Bench-India` |
| PNM-007 | Who is part of the Bench India project (no hyphen)? | `Bench India` |
| PNM-008 | Who is working on Fresher Training? | `Fresher Training` |
| EDGE-009 | Who is part of the Bench-India project? | `Bench-India` (duplicate of PNM-006) |
| EDGE-010 | Who is working on Fresher Training versus Not Applicable? | `Fresher Training` / `Not Applicable` |

### 3b. MEDIUM RISK -- confirmed live now, but hardcoded (would need substitution if the dataset changes)

Approximately 280+ of the 372 test cases fall in this tier -- any test using one of the named employees, the named manager, a department name, `Bench`/`FAB AIDA`, or `Hyderabad`. Rather than listing all of them individually, the categories most densely populated with hardcoded live entities are: `Employee Profile`, `Employee Relationship`, `Manager`, `Department`, `Skills`, `Current/Previous Project`, `Project Role`, `Work Email`, `Comparison`, `Graph Traversal`, `GraphRAG`, `Multi-hop Queries`, and most `Conversation Context` flows. If the dataset changes, re-run the same `GET /rank/*` discovery step and do a find-and-replace of entity names across `TEST_CASES.md`/`TEST_EXECUTION_SHEET.md` (out of scope for this review -- flagged here only as a maintenance note).

### 3c. INTENTIONALLY FAKE -- do NOT 'fix' these even if the dataset changes

These deliberately reference an entity that should **not** exist, to test 404 / zero-result / not-found handling. Substituting a real name would defeat their purpose.

| Test ID(s) | Fake value used |
|---|---|
| EP-011, ERR-001, EDGE-001 | `Xyzabc Notreal` / `Xyzabc Qqrandom` / `Zzzabc Qqrandom` (unknown employee) |
| ERR-008, ERR-009, MINT-012, CMP-012 | `Zzz-Fake-Person` / `Alice` (unknown employee used as a second subject) |
| EDGE-002, ERR-010 | `Zzz-Totally-Fake-Project-9000` / nonsense question (unknown project / off-schema) |
| DEP-004, ERR-011 | `HR` / `Zzz-Nonexistent-Department` (unknown department) |
| LOC-002 | `Bangalore` (unknown location in this dataset) |
| ERR-013 | `XyzManager123` (unknown manager, used as a filter value not a name lookup) |
| PROLE-006, ERR-004 | `Zzz-Nonexistent-Project` / `Nonexistent Project Z` (unknown project as a project_role target) |
| ERR-005 | `nonexistent_dimension` (invalid /rank/{dimension} path param) |
| GRAG-035, ERR-010 | Gibberish/off-schema question text |

---

## 4. Recommended Test Cases to Skip (without reducing confidence)

Combining the true duplicates (section 1a) with the P2 infra-fault-injection and long-running cases, the following can be safely skipped in a time-constrained pass **without reducing confidence** in the bot, because their intended coverage is already exercised by another test case that remains in the suite:

### 4a. Skip -- true duplicates (30 IDs)

`AGG-008`, `CPR-003`, `CURP-009`, `CURP-010`, `DEP-007`, `EDGE-003`, `EDGE-006`, `EDGE-012`, `EDGE-015`, `EDGE-016`, `ERL-003`, `ERL-004`, `ERL-006`, `ERL-008`, `ES-003`, `ES-004`, `ES-005`, `ES-007`, `LOC-004`, `MGR-002`, `MGR-005`, `MGR-006`, `PNM-001`, `PNM-006`, `PPR-006`, `PREVP-001`, `PREVP-004`, `RANK-015`, `SKL-011`, `TRAV-008`

### 4b. Skip -- optional/impractical without special setup (2 IDs)

`ERR-012`, `API-GRAG-008` -- both require deliberately breaking a downstream dependency (Azure OpenAI / Neo4j connectivity). Skip unless a controlled fault-injection environment is available; their absence does not reduce confidence in normal-path readiness.

### 4c. Skip -- long-running / low regression likelihood (1 ID)

`SESS-006` (30+ minute idle-timeout wait) -- the TTL logic (`_SESSION_TTL_SECONDS = 1800`, lazily enforced on next access) is simple and stable; a live 30-minute wait is expensive for a manual pass and can reasonably be deferred to a future automated regression suite instead.

### 4d. Skip -- data-dependent, unconfirmed values (4 additional IDs, conditional)

`PNM-007`, `PNM-008`, `EDGE-009`, `EDGE-010` -- skip **only if** `GET /rank/project` / `GET /rank/previous_project` confirms these values do not exist in the live dataset. If they do exist, run them (they are not otherwise redundant). Note: `PNM-006` is not re-listed here -- it is already covered by section 4a (it is the duplicate-skip of `EDGE-009`). If `Bench-India` is confirmed absent from the live dataset, the entire `EDGE-009`/`PNM-006` pair is skippable, not just `PNM-006`.

**Total recommended-skip candidates: up to 37 of 372 (10%)** (33 unconditional from 4a-4c, plus up to 4 more conditional from 4d), leaving a lean, non-redundant suite of **as few as 335 test cases** that still covers every intent, aggregation type, relationship type, traversal type, comparison type, multi-intent pattern, conversation-context flow, and API contract identified in the original codebase analysis.

---

## 5. Final Recommended Test Suite for Production Readiness

This is not a new document -- it is a filter to apply to `TEST_EXECUTION_SHEET.md`: **run everything except** the IDs listed in section 4. In priority terms:

- **Mandatory (P0) core suite: 200 tests** (of 218 total P0) -- run all of these; this is the minimum bar for declaring the bot deployment-ready. Zero tolerance for failures here without an explicit, documented risk acceptance.
- **Recommended (P1) suite: 109 tests** (of 115 total P1) -- run if the schedule allows before handover; triage any failures with the team.
- **Optional (P2) suite: 30 tests** (of 39 total P2; as low as 26 if the 4 conditionally-skippable data-dependent cases from 4d are confirmed absent from the live dataset) -- run opportunistically; failures are backlog items.

### Suggested minimum-viable production-readiness gate

If time is extremely constrained, the smallest defensible gate before deployment is:

1. **All P0 tests** (see `TEST_PRIORITY.md`), minus the true-duplicate P0 copies identified in section 4a of this report.
2. At minimum, the P0-critical subset of `Session Context` (`SESS-001`, `SESS-002`, `SESS-004`, `SESS-005`) -- these guard against cross-session data leakage, which would be a serious production incident if broken, not merely a UX bug.
3. At minimum, one representative test per `GraphRAG` few-shot family (department, skill AND/OR/NOT, manager, project, previous project, PM, allocation, profile, count, work email, the bench-start-date negative example) even if full P0 GraphRAG coverage cannot be completed -- this is the fallback path for every unclassified question and a silent regression here degrades the whole bot's perceived quality.
4. Both `API - /chat` and `API - /graphrag` contract sections in full -- cheap to run and catch structural regressions (wrong status code, wrong response shape) that would otherwise surface as confusing failures across many other tests.

P1 and P2 suites should still be executed before final handover documentation is published, even if not before an initial internal deployment -- they cover realistic everyday phrasing variety (Comparison, Graph Traversal, ranking variations) that end users will actually type, even though a single missed case there is not, by itself, a reason to delay deployment.
