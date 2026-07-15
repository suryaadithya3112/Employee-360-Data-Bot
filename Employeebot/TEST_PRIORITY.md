# TEST_PRIORITY.md

## Employee Information Bot -- Test Case Execution Priority

Classifies every test case in `TEST_CASES.md` (372 total, unchanged) into P0/P1/P2 execution priority for the pre-deployment test pass. This is documentation and analysis only -- `TEST_CASES.md` and `TEST_EXECUTION_SHEET.md` were not modified, no tests were executed, and no source code was touched.

**Priority definitions** (as specified by the reviewer):
- **P0 -- Critical**: mandatory before deployment. Failure of any P0 test means the bot is NOT ready.
- **P1 -- Important**: frequently used functionality that should pass before handover but is not deployment-blocking.
- **P2 -- Nice to Have**: rare edge cases, stress tests, uncommon wording, low-frequency scenarios.

**Totals: P0 = 218, P1 = 115, P2 = 39, Grand Total = 372**

---

## Priority Classification Table

| Test ID | Category | Priority | Reason |
|---|---|---|---|
| EP-001 | Employee Profile | P0 | Core employee-lookup capability -- fundamental to the bot's primary purpose; must work before deployment. |
| EP-002 | Employee Profile | P0 | Core employee-lookup capability -- fundamental to the bot's primary purpose; must work before deployment. |
| EP-003 | Employee Profile | P0 | Core employee-lookup capability -- fundamental to the bot's primary purpose; must work before deployment. |
| EP-004 | Employee Profile | P0 | Core employee-lookup capability -- fundamental to the bot's primary purpose; must work before deployment. |
| EP-005 | Employee Profile | P0 | Core employee-lookup capability -- fundamental to the bot's primary purpose; must work before deployment. |
| EP-006 | Employee Profile | P1 | Partial-name / lowercase-input matching -- alternate-phrasing robustness variation of the EP-001 golden path, not the primary happy path itself. |
| EP-007 | Employee Profile | P1 | Partial-name / lowercase-input matching -- alternate-phrasing robustness variation of the EP-001 golden path, not the primary happy path itself. |
| EP-008 | Employee Profile | P0 | Core employee-lookup capability -- fundamental to the bot's primary purpose; must work before deployment. |
| EP-009 | Employee Profile | P1 | Fuzzy typo-resolution check -- robustness/alternate-input variation, not the core happy path. |
| EP-010 | Employee Profile | P1 | Overlaps with Multi-intent Queries (MINT-001 already covers 'who + relationship' splitting) -- secondary confirmation, not the primary multi-intent test. |
| EP-011 | Employee Profile | P0 | Core employee-lookup capability -- fundamental to the bot's primary purpose; must work before deployment. |
| EP-012 | Employee Profile | P1 | Fuzzy typo-resolution check -- robustness/alternate-input variation, not the core happy path. |
| ES-001 | Employee Search | P0 | Core filtered-search capability -- the most common query shape end-users will issue. |
| ES-002 | Employee Search | P0 | Core filtered-search capability -- the most common query shape end-users will issue. |
| ES-003 | Employee Search | P0 | Core filtered-search capability -- the most common query shape end-users will issue. |
| ES-004 | Employee Search | P0 | Core filtered-search capability -- the most common query shape end-users will issue. |
| ES-005 | Employee Search | P0 | Core filtered-search capability -- the most common query shape end-users will issue. |
| ES-006 | Employee Search | P0 | Core filtered-search capability -- the most common query shape end-users will issue. |
| ES-007 | Employee Search | P0 | Core filtered-search capability -- the most common query shape end-users will issue. |
| ES-008 | Employee Search | P0 | Core filtered-search capability -- the most common query shape end-users will issue. |
| ES-009 | Employee Search | P0 | Core filtered-search capability -- the most common query shape end-users will issue. |
| ES-010 | Employee Search | P0 | Core filtered-search capability -- the most common query shape end-users will issue. |
| ES-011 | Employee Search | P1 | Explicitly flagged in the test itself as an uncertain/unverified routing case (cross-dimension OR) -- exploratory, not a documented golden-path capability. |
| ES-012 | Employee Search | P1 | Array-valued OR-within-one-dimension -- functional variation of the core single-value filter path. |
| ES-013 | Employee Search | P1 | Phase 2 negation filter (not_department / not_skill) -- important but a less-frequently-used advanced capability. |
| ES-014 | Employee Search | P1 | Phase 2 negation filter (not_department / not_skill) -- important but a less-frequently-used advanced capability. |
| ES-015 | Employee Search | P0 | Core filtered-search capability -- the most common query shape end-users will issue. |
| ES-016 | Employee Search | P0 | Core filtered-search capability -- the most common query shape end-users will issue. |
| ES-017 | Employee Search | P1 | Phase 2 relationship-count / allocation-range filter -- advanced, infrequently used capability. |
| ES-018 | Employee Search | P1 | Phase 2 relationship-count / allocation-range filter -- advanced, infrequently used capability. |
| ES-019 | Employee Search | P1 | Phase 2 relationship-count / allocation-range filter -- advanced, infrequently used capability. |
| ES-020 | Employee Search | P1 | Phase 2 relationship-count / allocation-range filter -- advanced, infrequently used capability. |
| ERL-001 | Employee Relationship | P0 | Core single-attribute lookup capability -- a fundamental, frequently used query type. |
| ERL-002 | Employee Relationship | P0 | Core single-attribute lookup capability -- a fundamental, frequently used query type. |
| ERL-003 | Employee Relationship | P0 | Core single-attribute lookup capability -- a fundamental, frequently used query type. |
| ERL-004 | Employee Relationship | P0 | Core single-attribute lookup capability -- a fundamental, frequently used query type. |
| ERL-005 | Employee Relationship | P0 | Core single-attribute lookup capability -- a fundamental, frequently used query type. |
| ERL-006 | Employee Relationship | P0 | Core single-attribute lookup capability -- a fundamental, frequently used query type. |
| ERL-007 | Employee Relationship | P0 | Core single-attribute lookup capability -- a fundamental, frequently used query type. |
| ERL-008 | Employee Relationship | P0 | Core single-attribute lookup capability -- a fundamental, frequently used query type. |
| ERL-009 | Employee Relationship | P0 | Core single-attribute lookup capability -- a fundamental, frequently used query type. |
| ERL-010 | Employee Relationship | P0 | Core single-attribute lookup capability -- a fundamental, frequently used query type. |
| ERL-011 | Employee Relationship | P0 | Core single-attribute lookup capability -- a fundamental, frequently used query type. |
| ERL-012 | Employee Relationship | P0 | Core single-attribute lookup capability -- a fundamental, frequently used query type. |
| ERL-013 | Employee Relationship | P0 | Core single-attribute lookup capability -- a fundamental, frequently used query type. |
| ERL-014 | Employee Relationship | P0 | Core single-attribute lookup capability -- a fundamental, frequently used query type. |
| ERL-015 | Employee Relationship | P1 | Alias/synonym normalization test ('lead' -> manager) -- variation of the core ERL-001 golden path. |
| ERL-016 | Employee Relationship | P1 | Multi-named array variation of the core relationship lookup -- secondary shape check. |
| ERL-017 | Employee Relationship | P1 | Edge-case behavior when the employee never worked on the named project -- robustness/negative-path check, not the primary happy path. |
| DEP-001 | Department | P0 | Core organizational-attribute capability -- department is a primary employee dimension. |
| DEP-002 | Department | P0 | Core organizational-attribute capability -- department is a primary employee dimension. |
| DEP-003 | Department | P0 | Core organizational-attribute capability -- department is a primary employee dimension. |
| DEP-004 | Department | P1 | Zero-result handling for a non-existent department value -- robustness check, not the core department-lookup golden path. |
| DEP-005 | Department | P0 | Core organizational-attribute capability -- department is a primary employee dimension. |
| DEP-006 | Department | P0 | Core organizational-attribute capability -- department is a primary employee dimension. |
| DEP-007 | Department | P1 | Ambiguous aggregation-shape verification ('how many departments') -- exploratory routing check. |
| DEP-008 | Department | P1 | Exercises the Comparison capability (P1 category) rather than core Department lookup. |
| MGR-001 | Manager | P0 | Core organizational-attribute capability -- manager/reporting-line is a primary employee dimension. |
| MGR-002 | Manager | P0 | Core organizational-attribute capability -- manager/reporting-line is a primary employee dimension. |
| MGR-003 | Manager | P0 | Core organizational-attribute capability -- manager/reporting-line is a primary employee dimension. |
| MGR-004 | Manager | P0 | Core organizational-attribute capability -- manager/reporting-line is a primary employee dimension. |
| MGR-005 | Manager | P1 | Uncertain/ambiguous routing (2-step manager-then-peers) -- exploratory, not a confirmed single documented intent path. |
| MGR-006 | Manager | P0 | Core organizational-attribute capability -- manager/reporting-line is a primary employee dimension. |
| MGR-007 | Manager | P0 | Core organizational-attribute capability -- manager/reporting-line is a primary employee dimension. |
| MGR-008 | Manager | P2 | Deliberately vague/underspecified comparison subject ('another manager') -- a negative-input edge case, not a realistic core query. |
| LOC-001 | Location | P0 | Core employee-attribute capability -- treated at the same tier as Department/Skills. |
| LOC-002 | Location | P0 | Core employee-attribute capability -- treated at the same tier as Department/Skills. |
| LOC-003 | Location | P0 | Core employee-attribute capability -- treated at the same tier as Department/Skills. |
| LOC-004 | Location | P0 | Core employee-attribute capability -- treated at the same tier as Department/Skills. |
| LOC-005 | Location | P0 | Core employee-attribute capability -- treated at the same tier as Department/Skills. |
| LOC-006 | Location | P0 | Core employee-attribute capability -- treated at the same tier as Department/Skills. |
| LOC-007 | Location | P1 | Combines an OR-group skill filter with a location filter -- uncertain routing-shape verification, a variation rather than the core single-filter path. |
| SKL-001 | Skills | P0 | Core employee-attribute capability, explicitly named as P0 in the prioritization spec. |
| SKL-002 | Skills | P0 | Core employee-attribute capability, explicitly named as P0 in the prioritization spec. |
| SKL-003 | Skills | P0 | Core employee-attribute capability, explicitly named as P0 in the prioritization spec. |
| SKL-004 | Skills | P0 | Core employee-attribute capability, explicitly named as P0 in the prioritization spec. |
| SKL-005 | Skills | P0 | Core employee-attribute capability, explicitly named as P0 in the prioritization spec. |
| SKL-006 | Skills | P0 | Core employee-attribute capability, explicitly named as P0 in the prioritization spec. |
| SKL-007 | Skills | P0 | Core employee-attribute capability, explicitly named as P0 in the prioritization spec. |
| SKL-008 | Skills | P1 | Skill-property-restricted matching (Trained-only / Primary+Secondary-only) -- advanced/uncertain filter-shape variation. |
| SKL-009 | Skills | P1 | Skill-property-restricted matching (Trained-only / Primary+Secondary-only) -- advanced/uncertain filter-shape variation. |
| SKL-010 | Skills | P0 | Core employee-attribute capability, explicitly named as P0 in the prioritization spec. |
| SKL-011 | Skills | P0 | Core employee-attribute capability, explicitly named as P0 in the prioritization spec. |
| SKL-012 | Skills | P0 | Core employee-attribute capability, explicitly named as P0 in the prioritization spec. |
| SKL-013 | Skills | P0 | Core employee-attribute capability, explicitly named as P0 in the prioritization spec. |
| SKL-014 | Skills | P1 | Multi-word skill name verbatim-capture check -- specific robustness check rather than the core skill-filter golden path. |
| SKL-015 | Skills | P1 | Phase 2 relationship-count filter (min_skill_count) -- advanced/infrequent capability. |
| CURP-001 | Current Project | P0 | Core project-attribute capability, explicitly named as P0 in the prioritization spec. |
| CURP-002 | Current Project | P0 | Core project-attribute capability, explicitly named as P0 in the prioritization spec. |
| CURP-003 | Current Project | P0 | Core project-attribute capability, explicitly named as P0 in the prioritization spec. |
| CURP-004 | Current Project | P0 | Core project-attribute capability, explicitly named as P0 in the prioritization spec. |
| CURP-005 | Current Project | P0 | Core project-attribute capability, explicitly named as P0 in the prioritization spec. |
| CURP-006 | Current Project | P0 | Core project-attribute capability, explicitly named as P0 in the prioritization spec. |
| CURP-007 | Current Project | P0 | Core project-attribute capability, explicitly named as P0 in the prioritization spec. |
| CURP-008 | Current Project | P0 | Core project-attribute capability, explicitly named as P0 in the prioritization spec. |
| CURP-009 | Current Project | P0 | Core project-attribute capability, explicitly named as P0 in the prioritization spec. |
| CURP-010 | Current Project | P1 | Exercises the Graph Traversal capability (P1 category; duplicate of TRAV-003) rather than core Current Project lookup. |
| PREVP-001 | Previous Project | P0 | Core project-attribute capability, explicitly named as P0 in the prioritization spec. |
| PREVP-002 | Previous Project | P0 | Core project-attribute capability, explicitly named as P0 in the prioritization spec. |
| PREVP-003 | Previous Project | P1 | Alternate-phrasing regression-safety-net check ('in the past' / 'used to work on') -- robustness variation of the core PREVP-002 golden path. |
| PREVP-004 | Previous Project | P0 | Core project-attribute capability, explicitly named as P0 in the prioritization spec. |
| PREVP-005 | Previous Project | P0 | Core project-attribute capability, explicitly named as P0 in the prioritization spec. |
| PREVP-006 | Previous Project | P0 | Core project-attribute capability, explicitly named as P0 in the prioritization spec. |
| PREVP-007 | Previous Project | P1 | Ranking-variation (Top-N / extremum) -- matches the explicit P1 'different ranking variations' guidance. |
| PREVP-008 | Previous Project | P1 | Ranking-variation (Top-N / extremum) -- matches the explicit P1 'different ranking variations' guidance. |
| PREVP-009 | Previous Project | P1 | Alternate-phrasing regression-safety-net check ('in the past' / 'used to work on') -- robustness variation of the core PREVP-002 golden path. |
| PREVP-010 | Previous Project | P0 | Core project-attribute capability, explicitly named as P0 in the prioritization spec. |
| PROLE-001 | Project Role | P0 | Distinct core relationship type (project-specific role) with its own validation rules -- must be correct before deployment. |
| PROLE-002 | Project Role | P0 | Distinct core relationship type (project-specific role) with its own validation rules -- must be correct before deployment. |
| PROLE-003 | Project Role | P1 | Not-worked-on-this-project / fuzzy-fallback edge case -- robustness/negative-path check. |
| PROLE-004 | Project Role | P0 | Distinct core relationship type (project-specific role) with its own validation rules -- must be correct before deployment. |
| PROLE-005 | Project Role | P1 | Misspelled project name fuzzy-match -- robustness variation. |
| PROLE-006 | Project Role | P1 | Not-worked-on-this-project / fuzzy-fallback edge case -- robustness/negative-path check. |
| EMAIL-001 | Work Email | P0 | Core employee-attribute capability, explicitly named as P0 in the prioritization spec. |
| EMAIL-002 | Work Email | P0 | Core employee-attribute capability, explicitly named as P0 in the prioritization spec. |
| EMAIL-003 | Work Email | P1 | Synonym/alias phrasing variation ('official email' / 'work mail address') of the core EMAIL-001 golden path. |
| EMAIL-004 | Work Email | P1 | Multi-named array variation -- secondary shape check. |
| EMAIL-005 | Work Email | P1 | Synonym/alias phrasing variation ('official email' / 'work mail address') of the core EMAIL-001 golden path. |
| AGG-001 | Aggregation | P0 | Core analytics capability, explicitly named as P0 in the prioritization spec. |
| AGG-002 | Aggregation | P0 | Core analytics capability, explicitly named as P0 in the prioritization spec. |
| AGG-003 | Aggregation | P0 | Core analytics capability, explicitly named as P0 in the prioritization spec. |
| AGG-004 | Aggregation | P0 | Core analytics capability, explicitly named as P0 in the prioritization spec. |
| AGG-005 | Aggregation | P0 | Core analytics capability, explicitly named as P0 in the prioritization spec. |
| AGG-006 | Aggregation | P0 | Core analytics capability, explicitly named as P0 in the prioritization spec. |
| AGG-007 | Aggregation | P0 | Core analytics capability, explicitly named as P0 in the prioritization spec. |
| AGG-008 | Aggregation | P0 | Core analytics capability, explicitly named as P0 in the prioritization spec. |
| AGG-009 | Aggregation | P0 | Core analytics capability, explicitly named as P0 in the prioritization spec. |
| AGG-010 | Aggregation | P0 | Core analytics capability, explicitly named as P0 in the prioritization spec. |
| AGG-011 | Aggregation | P0 | Core analytics capability, explicitly named as P0 in the prioritization spec. |
| AGG-012 | Aggregation | P0 | Core analytics capability, explicitly named as P0 in the prioritization spec. |
| AGG-013 | Aggregation | P1 | Ranking-variation (Top 20 / rank-all) -- matches the explicit P1 'different ranking variations' guidance. |
| AGG-014 | Aggregation | P1 | Ranking-variation (Top 20 / rank-all) -- matches the explicit P1 'different ranking variations' guidance. |
| AGG-015 | Aggregation | P0 | Core analytics capability, explicitly named as P0 in the prioritization spec. |
| AGG-016 | Aggregation | P0 | Core analytics capability, explicitly named as P0 in the prioritization spec. |
| AGG-017 | Aggregation | P0 | Core analytics capability, explicitly named as P0 in the prioritization spec. |
| AGG-018 | Aggregation | P1 | Ranking-signal-language nuance ('order by' vs. extremum) -- a phrasing variation rather than a distinct core capability. |
| RANK-001 | Ranking | P0 | Core experience-ranking capability, explicitly named as P0 in the prioritization spec. |
| RANK-002 | Ranking | P0 | Core experience-ranking capability, explicitly named as P0 in the prioritization spec. |
| RANK-003 | Ranking | P0 | Core experience-ranking capability, explicitly named as P0 in the prioritization spec. |
| RANK-004 | Ranking | P0 | Core experience-ranking capability, explicitly named as P0 in the prioritization spec. |
| RANK-005 | Ranking | P0 | Core experience-ranking capability, explicitly named as P0 in the prioritization spec. |
| RANK-006 | Ranking | P0 | Core experience-ranking capability, explicitly named as P0 in the prioritization spec. |
| RANK-007 | Ranking | P0 | Core experience-ranking capability, explicitly named as P0 in the prioritization spec. |
| RANK-008 | Ranking | P0 | Core experience-ranking capability, explicitly named as P0 in the prioritization spec. |
| RANK-009 | Ranking | P1 | Top-N variation (limit=1 / limit=20) -- matches the explicit P1 'different ranking variations' guidance. |
| RANK-010 | Ranking | P1 | Top-N variation (limit=1 / limit=20) -- matches the explicit P1 'different ranking variations' guidance. |
| RANK-011 | Ranking | P1 | Ascending/descending keyword-synonym phrasing variation. |
| RANK-012 | Ranking | P1 | Ascending/descending keyword-synonym phrasing variation. |
| RANK-013 | Ranking | P1 | Ambiguous routing verification (numeric threshold vs. ranking language) -- exploratory. |
| RANK-014 | Ranking | P1 | Ascending/descending keyword-synonym phrasing variation. |
| RANK-015 | Ranking | P0 | Core experience-ranking capability, explicitly named as P0 in the prioritization spec. |
| CNT-001 | Count Queries | P0 | Core counting capability -- a very common query shape, functionally adjacent to Aggregation (P0). |
| CNT-002 | Count Queries | P0 | Core counting capability -- a very common query shape, functionally adjacent to Aggregation (P0). |
| CNT-003 | Count Queries | P0 | Core counting capability -- a very common query shape, functionally adjacent to Aggregation (P0). |
| CNT-004 | Count Queries | P0 | Core counting capability -- a very common query shape, functionally adjacent to Aggregation (P0). |
| CNT-005 | Count Queries | P0 | Core counting capability -- a very common query shape, functionally adjacent to Aggregation (P0). |
| CNT-006 | Count Queries | P0 | Core counting capability -- a very common query shape, functionally adjacent to Aggregation (P0). |
| CNT-007 | Count Queries | P1 | Ambiguous routing verification ('how many departments') -- exploratory; unclear whether this is count_query or aggregation. |
| CNT-008 | Count Queries | P0 | Core counting capability -- a very common query shape, functionally adjacent to Aggregation (P0). |
| CNT-009 | Count Queries | P0 | Core counting capability -- a very common query shape, functionally adjacent to Aggregation (P0). |
| CNT-010 | Count Queries | P0 | Core counting capability -- a very common query shape, functionally adjacent to Aggregation (P0). |
| CMP-001 | Comparison | P1 | Explicitly named as a P1 (important, non-blocking) capability in the prioritization spec. |
| CMP-002 | Comparison | P1 | Explicitly named as a P1 (important, non-blocking) capability in the prioritization spec. |
| CMP-003 | Comparison | P1 | Explicitly named as a P1 (important, non-blocking) capability in the prioritization spec. |
| CMP-004 | Comparison | P1 | Explicitly named as a P1 (important, non-blocking) capability in the prioritization spec. |
| CMP-005 | Comparison | P1 | Explicitly named as a P1 (important, non-blocking) capability in the prioritization spec. |
| CMP-006 | Comparison | P1 | Explicitly named as a P1 (important, non-blocking) capability in the prioritization spec. |
| CMP-007 | Comparison | P1 | Explicitly named as a P1 (important, non-blocking) capability in the prioritization spec. |
| CMP-008 | Comparison | P1 | Explicitly named as a P1 (important, non-blocking) capability in the prioritization spec. |
| CMP-009 | Comparison | P1 | Explicitly named as a P1 (important, non-blocking) capability in the prioritization spec. |
| CMP-010 | Comparison | P2 | 3-way comparison -- an uncommon variation beyond the standard 2-subject case. |
| CMP-011 | Comparison | P2 | Deliberately invalid/vague input (no concrete names) -- negative/robustness edge case. |
| CMP-012 | Comparison | P2 | Requires a non-existent employee ('Alice') plus prior conversational context -- a compound edge case that substantially duplicates CTX-F1-06. |
| TRAV-001 | Graph Traversal | P1 | Explicitly named as a P1 (important, non-blocking) capability in the prioritization spec. |
| TRAV-002 | Graph Traversal | P1 | Explicitly named as a P1 (important, non-blocking) capability in the prioritization spec. |
| TRAV-003 | Graph Traversal | P1 | Explicitly named as a P1 (important, non-blocking) capability in the prioritization spec. |
| TRAV-004 | Graph Traversal | P1 | Explicitly named as a P1 (important, non-blocking) capability in the prioritization spec. |
| TRAV-005 | Graph Traversal | P1 | Explicitly named as a P1 (important, non-blocking) capability in the prioritization spec. |
| TRAV-006 | Graph Traversal | P1 | Explicitly named as a P1 (important, non-blocking) capability in the prioritization spec. |
| TRAV-007 | Graph Traversal | P1 | Explicitly named as a P1 (important, non-blocking) capability in the prioritization spec. |
| TRAV-008 | Graph Traversal | P1 | Explicitly named as a P1 (important, non-blocking) capability in the prioritization spec. |
| TRAV-009 | Graph Traversal | P1 | GraphRAG-only capability with no native router traversal_type -- verifies fallback behavior for a plausible user query, not a confirmed router-native capability. |
| TRAV-010 | Graph Traversal | P1 | GraphRAG-only capability with no native router traversal_type -- verifies fallback behavior for a plausible user query, not a confirmed router-native capability. |
| CTX-F1-01 | Conversation Context -- Flow 1 -- Classic profile drill-down | P0 | Core conversation-context scenario, explicitly named as P0 in the prioritization spec -- validates a distinct pronoun/context resolution rule that, if broken, causes silently wrong answers. |
| CTX-F1-02 | Conversation Context -- Flow 1 -- Classic profile drill-down | P0 | Core conversation-context scenario, explicitly named as P0 in the prioritization spec -- validates a distinct pronoun/context resolution rule that, if broken, causes silently wrong answers. |
| CTX-F1-03 | Conversation Context -- Flow 1 -- Classic profile drill-down | P0 | Core conversation-context scenario, explicitly named as P0 in the prioritization spec -- validates a distinct pronoun/context resolution rule that, if broken, causes silently wrong answers. |
| CTX-F1-04 | Conversation Context -- Flow 1 -- Classic profile drill-down | P0 | Core conversation-context scenario, explicitly named as P0 in the prioritization spec -- validates a distinct pronoun/context resolution rule that, if broken, causes silently wrong answers. |
| CTX-F1-05 | Conversation Context -- Flow 1 -- Classic profile drill-down | P0 | Core conversation-context scenario, explicitly named as P0 in the prioritization spec -- validates a distinct pronoun/context resolution rule that, if broken, causes silently wrong answers. |
| CTX-F1-06 | Conversation Context -- Flow 1 -- Classic profile drill-down | P0 | Core conversation-context scenario, explicitly named as P0 in the prioritization spec -- validates a distinct pronoun/context resolution rule that, if broken, causes silently wrong answers. |
| CTX-F2-01 | Conversation Context -- Flow 2 -- Manager-chain pronoun | P0 | Core conversation-context scenario, explicitly named as P0 in the prioritization spec -- validates a distinct pronoun/context resolution rule that, if broken, causes silently wrong answers. |
| CTX-F2-02 | Conversation Context -- Flow 2 -- Manager-chain pronoun | P0 | Core conversation-context scenario, explicitly named as P0 in the prioritization spec -- validates a distinct pronoun/context resolution rule that, if broken, causes silently wrong answers. |
| CTX-F3-01 | Conversation Context -- Flow 3 -- Place-like 'there' idiom | P0 | Core conversation-context scenario, explicitly named as P0 in the prioritization spec -- validates a distinct pronoun/context resolution rule that, if broken, causes silently wrong answers. |
| CTX-F3-02 | Conversation Context -- Flow 3 -- Place-like 'there' idiom | P0 | Core conversation-context scenario, explicitly named as P0 in the prioritization spec -- validates a distinct pronoun/context resolution rule that, if broken, causes silently wrong answers. |
| CTX-F4-01 | Conversation Context -- Flow 4 -- Bare attribute continuation | P0 | Core conversation-context scenario, explicitly named as P0 in the prioritization spec -- validates a distinct pronoun/context resolution rule that, if broken, causes silently wrong answers. |
| CTX-F4-02 | Conversation Context -- Flow 4 -- Bare attribute continuation | P0 | Core conversation-context scenario, explicitly named as P0 in the prioritization spec -- validates a distinct pronoun/context resolution rule that, if broken, causes silently wrong answers. |
| CTX-F5-01 | Conversation Context -- Flow 5 -- Local antecedent guard (should NOT use prior context) | P0 | Core conversation-context scenario, explicitly named as P0 in the prioritization spec -- validates a distinct pronoun/context resolution rule that, if broken, causes silently wrong answers. |
| CTX-F5-02 | Conversation Context -- Flow 5 -- Local antecedent guard (should NOT use prior context) | P0 | Core conversation-context scenario, explicitly named as P0 in the prioritization spec -- validates a distinct pronoun/context resolution rule that, if broken, causes silently wrong answers. |
| CTX-F6-01 | Conversation Context -- Flow 6 -- Ambiguous reference short-circuit | P0 | Core conversation-context scenario, explicitly named as P0 in the prioritization spec -- validates a distinct pronoun/context resolution rule that, if broken, causes silently wrong answers. |
| CTX-F6-02 | Conversation Context -- Flow 6 -- Ambiguous reference short-circuit | P0 | Core conversation-context scenario, explicitly named as P0 in the prioritization spec -- validates a distinct pronoun/context resolution rule that, if broken, causes silently wrong answers. |
| PRON-001 | Pronoun Resolution | P0 | Core pronoun/demonstrative resolution capability, explicitly named as P0 in the prioritization spec -- underpins every multi-turn conversation. |
| PRON-002 | Pronoun Resolution | P1 | Functionally redundant with PRON-001 -- both exercise the identical cold-start fallback code path, differing only in the pronoun token used ('him' vs 'her'), which the code does not distinguish in this path. |
| PRON-003 | Pronoun Resolution | P1 | Functionally redundant with PRON-001 -- same cold-start fallback code path, different pronoun token ('their' / 'them'). |
| PRON-004 | Pronoun Resolution | P0 | Core pronoun/demonstrative resolution capability, explicitly named as P0 in the prioritization spec -- underpins every multi-turn conversation. |
| PRON-005 | Pronoun Resolution | P1 | Functionally redundant with PRON-001 -- same cold-start fallback code path, different pronoun token ('their' / 'them'). |
| PRON-006 | Pronoun Resolution | P0 | Core pronoun/demonstrative resolution capability, explicitly named as P0 in the prioritization spec -- underpins every multi-turn conversation. |
| PRON-007 | Pronoun Resolution | P0 | Core pronoun/demonstrative resolution capability, explicitly named as P0 in the prioritization spec -- underpins every multi-turn conversation. |
| PRON-008 | Pronoun Resolution | P0 | Core pronoun/demonstrative resolution capability, explicitly named as P0 in the prioritization spec -- underpins every multi-turn conversation. |
| PRON-009 | Pronoun Resolution | P0 | Core pronoun/demonstrative resolution capability, explicitly named as P0 in the prioritization spec -- underpins every multi-turn conversation. |
| PRON-010 | Pronoun Resolution | P0 | Core pronoun/demonstrative resolution capability, explicitly named as P0 in the prioritization spec -- underpins every multi-turn conversation. |
| SESS-001 | Session Context | P0 | Cross-session context isolation -- critical correctness; leaking another session's entities into a new session would be a serious data-integrity bug. |
| SESS-002 | Session Context | P0 | Explicit context reset correctness -- core, documented API behavior (/context/reset) that must work reliably before handover. |
| SESS-003 | Session Context | P1 | Idempotent reset-on-nonexistent-session -- minor robustness check. |
| SESS-004 | Session Context | P0 | Default-session context continuity -- baseline behavior underpinning all conversation-context flows when session_id is omitted. |
| SESS-005 | Session Context | P0 | Cross-endpoint (/chat + /graphrag) shared-context correctness -- critical; a mismatch here would silently break follow-up questions for a whole class of users. |
| SESS-006 | Session Context | P2 | 30+ minute idle-timeout wait -- long-running / impractical for a manual test pass; low likelihood of regression. |
| SESS-007 | Session Context | P2 | 8-turn rolling-window eviction boundary -- rare conversational depth, boundary/robustness test. |
| GRAG-001 | GraphRAG | P0 | Core fallback/general-purpose answering path, explicitly named as P0 in the prioritization spec. |
| GRAG-002 | GraphRAG | P0 | Core fallback/general-purpose answering path, explicitly named as P0 in the prioritization spec. |
| GRAG-003 | GraphRAG | P0 | Core fallback/general-purpose answering path, explicitly named as P0 in the prioritization spec. |
| GRAG-004 | GraphRAG | P0 | Core fallback/general-purpose answering path, explicitly named as P0 in the prioritization spec. |
| GRAG-005 | GraphRAG | P0 | Core fallback/general-purpose answering path, explicitly named as P0 in the prioritization spec. |
| GRAG-006 | GraphRAG | P0 | Core fallback/general-purpose answering path, explicitly named as P0 in the prioritization spec. |
| GRAG-007 | GraphRAG | P0 | Core fallback/general-purpose answering path, explicitly named as P0 in the prioritization spec. |
| GRAG-008 | GraphRAG | P0 | Core fallback/general-purpose answering path, explicitly named as P0 in the prioritization spec. |
| GRAG-009 | GraphRAG | P0 | Core fallback/general-purpose answering path, explicitly named as P0 in the prioritization spec. |
| GRAG-010 | GraphRAG | P0 | Core fallback/general-purpose answering path, explicitly named as P0 in the prioritization spec. |
| GRAG-011 | GraphRAG | P0 | Core fallback/general-purpose answering path, explicitly named as P0 in the prioritization spec. |
| GRAG-012 | GraphRAG | P0 | Core fallback/general-purpose answering path, explicitly named as P0 in the prioritization spec. |
| GRAG-013 | GraphRAG | P0 | Core fallback/general-purpose answering path, explicitly named as P0 in the prioritization spec. |
| GRAG-014 | GraphRAG | P0 | Core fallback/general-purpose answering path, explicitly named as P0 in the prioritization spec. |
| GRAG-015 | GraphRAG | P0 | Core fallback/general-purpose answering path, explicitly named as P0 in the prioritization spec. |
| GRAG-016 | GraphRAG | P0 | Core fallback/general-purpose answering path, explicitly named as P0 in the prioritization spec. |
| GRAG-017 | GraphRAG | P0 | Core fallback/general-purpose answering path, explicitly named as P0 in the prioritization spec. |
| GRAG-018 | GraphRAG | P0 | Core fallback/general-purpose answering path, explicitly named as P0 in the prioritization spec. |
| GRAG-019 | GraphRAG | P0 | Core fallback/general-purpose answering path, explicitly named as P0 in the prioritization spec. |
| GRAG-020 | GraphRAG | P0 | Core fallback/general-purpose answering path, explicitly named as P0 in the prioritization spec. |
| GRAG-021 | GraphRAG | P0 | Core fallback/general-purpose answering path, explicitly named as P0 in the prioritization spec. |
| GRAG-022 | GraphRAG | P0 | Core fallback/general-purpose answering path, explicitly named as P0 in the prioritization spec. |
| GRAG-023 | GraphRAG | P0 | Core fallback/general-purpose answering path, explicitly named as P0 in the prioritization spec. |
| GRAG-024 | GraphRAG | P1 | Ranked skill-similarity family -- an advanced/uncommon GraphRAG pattern, a variation beyond the core lookup patterns. |
| GRAG-025 | GraphRAG | P1 | Ranked skill-similarity family -- an advanced/uncommon GraphRAG pattern, a variation beyond the core lookup patterns. |
| GRAG-026 | GraphRAG | P1 | Ranked skill-similarity family -- an advanced/uncommon GraphRAG pattern, a variation beyond the core lookup patterns. |
| GRAG-027 | GraphRAG | P0 | Core fallback/general-purpose answering path, explicitly named as P0 in the prioritization spec. |
| GRAG-028 | GraphRAG | P0 | Core fallback/general-purpose answering path, explicitly named as P0 in the prioritization spec. |
| GRAG-029 | GraphRAG | P0 | Core fallback/general-purpose answering path, explicitly named as P0 in the prioritization spec. |
| GRAG-030 | GraphRAG | P0 | Core fallback/general-purpose answering path, explicitly named as P0 in the prioritization spec. |
| GRAG-031 | GraphRAG | P1 | Partial-name / ungrammatical / grammar-tolerant phrasing -- alternate-phrasing robustness variation. |
| GRAG-032 | GraphRAG | P1 | Partial-name / ungrammatical / grammar-tolerant phrasing -- alternate-phrasing robustness variation. |
| GRAG-033 | GraphRAG | P1 | Partial-name / ungrammatical / grammar-tolerant phrasing -- alternate-phrasing robustness variation. |
| GRAG-034 | GraphRAG | P1 | Empty-question layering nuance (endpoint validation vs. service-level guard) -- a validation-boundary detail rather than a core lookup capability. |
| GRAG-035 | GraphRAG | P1 | Off-schema gibberish handling -- important robustness check but not a core documented lookup pattern. |
| MHOP-001 | Multi-hop Queries | P0 | Core multi-dimension query capability, explicitly named as P0 in the prioritization spec. |
| MHOP-002 | Multi-hop Queries | P1 | Verifies behavior for a capability with NO confirmed native traversal_type ('same department') -- gap/fallback verification rather than a confirmed core capability. |
| MHOP-003 | Multi-hop Queries | P0 | Core multi-dimension query capability, explicitly named as P0 in the prioritization spec. |
| MHOP-004 | Multi-hop Queries | P1 | Explicitly identified code gap -- no native 'same previous project' peer-traversal method exists; important to document actual fallback behavior but not a documented, deployment-blocking capability. |
| MHOP-005 | Multi-hop Queries | P0 | Core multi-dimension query capability, explicitly named as P0 in the prioritization spec. |
| MHOP-006 | Multi-hop Queries | P0 | Core multi-dimension query capability, explicitly named as P0 in the prioritization spec. |
| MHOP-007 | Multi-hop Queries | P0 | Core multi-dimension query capability, explicitly named as P0 in the prioritization spec. |
| MHOP-008 | Multi-hop Queries | P1 | Router-vs-GraphRAG parity check for a 3-way combo -- comparative/exploratory rather than a single documented capability. |
| MHOP-009 | Multi-hop Queries | P0 | Core multi-dimension query capability, explicitly named as P0 in the prioritization spec. |
| MHOP-010 | Multi-hop Queries | P1 | Uncertain routing/support verification for a compound traversal pattern -- exploratory. |
| MHOP-011 | Multi-hop Queries | P1 | Uncertain routing/support verification for a compound traversal pattern -- exploratory. |
| MHOP-012 | Multi-hop Queries | P0 | Core multi-dimension query capability, explicitly named as P0 in the prioritization spec. |
| MHOP-013 | Multi-hop Queries | P0 | Core multi-dimension query capability, explicitly named as P0 in the prioritization spec. |
| MHOP-014 | Multi-hop Queries | P2 | GraphRAG-only combo (ranked similarity + location) -- exploratory/uncommon, not a router-native or confirmed core capability. |
| MHOP-015 | Multi-hop Queries | P0 | Core multi-dimension query capability, explicitly named as P0 in the prioritization spec. |
| MINT-001 | Multi-intent Queries | P0 | Core compound-question capability, explicitly named as P0 in the prioritization spec. |
| MINT-002 | Multi-intent Queries | P0 | Core compound-question capability, explicitly named as P0 in the prioritization spec. |
| MINT-003 | Multi-intent Queries | P0 | Core compound-question capability, explicitly named as P0 in the prioritization spec. |
| MINT-004 | Multi-intent Queries | P0 | Core compound-question capability, explicitly named as P0 in the prioritization spec. |
| MINT-005 | Multi-intent Queries | P1 | Uncertain sub-intent-shape verification -- exploratory rather than a confirmed documented pattern. |
| MINT-006 | Multi-intent Queries | P0 | Core compound-question capability, explicitly named as P0 in the prioritization spec. |
| MINT-007 | Multi-intent Queries | P0 | Core compound-question capability, explicitly named as P0 in the prioritization spec. |
| MINT-008 | Multi-intent Queries | P0 | Core compound-question capability, explicitly named as P0 in the prioritization spec. |
| MINT-009 | Multi-intent Queries | P1 | Uncertain sub-intent-shape verification -- exploratory rather than a confirmed documented pattern. |
| MINT-010 | Multi-intent Queries | P0 | Core compound-question capability, explicitly named as P0 in the prioritization spec. |
| MINT-011 | Multi-intent Queries | P0 | Core compound-question capability, explicitly named as P0 in the prioritization spec. |
| MINT-012 | Multi-intent Queries | P0 | Core compound-question capability, explicitly named as P0 in the prioritization spec. |
| ERR-001 | Error Handling | P0 | Core reliability/correctness capability, explicitly named as P0 in the prioritization spec. |
| ERR-002 | Error Handling | P0 | Core reliability/correctness capability, explicitly named as P0 in the prioritization spec. |
| ERR-003 | Error Handling | P0 | Core reliability/correctness capability, explicitly named as P0 in the prioritization spec. |
| ERR-004 | Error Handling | P0 | Core reliability/correctness capability, explicitly named as P0 in the prioritization spec. |
| ERR-005 | Error Handling | P0 | Core reliability/correctness capability, explicitly named as P0 in the prioritization spec. |
| ERR-006 | Error Handling | P0 | Core reliability/correctness capability, explicitly named as P0 in the prioritization spec. |
| ERR-007 | Error Handling | P0 | Core reliability/correctness capability, explicitly named as P0 in the prioritization spec. |
| ERR-008 | Error Handling | P0 | Core reliability/correctness capability, explicitly named as P0 in the prioritization spec. |
| ERR-009 | Error Handling | P0 | Core reliability/correctness capability, explicitly named as P0 in the prioritization spec. |
| ERR-010 | Error Handling | P0 | Core reliability/correctness capability, explicitly named as P0 in the prioritization spec. |
| ERR-011 | Error Handling | P0 | Core reliability/correctness capability, explicitly named as P0 in the prioritization spec. |
| ERR-012 | Error Handling | P2 | Requires artificially inducing an Azure OpenAI outage -- infra-fault-injection test, optional/impractical without special tooling (per the test's own note). |
| ERR-013 | Error Handling | P0 | Core reliability/correctness capability, explicitly named as P0 in the prioritization spec. |
| BND-001 | Boundary Cases | P1 | API min/max question-length contract boundary -- cheap, high-value check of a hard Pydantic constraint affecting every request. |
| BND-002 | Boundary Cases | P1 | API min/max question-length contract boundary -- cheap, high-value check of a hard Pydantic constraint affecting every request. |
| BND-003 | Boundary Cases | P2 | Explicitly named as a P2 (nice-to-have) category in the prioritization spec. |
| BND-004 | Boundary Cases | P1 | API min/max question-length contract boundary -- cheap, high-value check of a hard Pydantic constraint affecting every request. |
| BND-005 | Boundary Cases | P1 | /rank/{dimension} limit lower/upper-bound contract check -- cheap, high-value. |
| BND-006 | Boundary Cases | P1 | /rank/{dimension} limit lower/upper-bound contract check -- cheap, high-value. |
| BND-007 | Boundary Cases | P2 | Explicitly named as a P2 (nice-to-have) category in the prioritization spec. |
| BND-008 | Boundary Cases | P2 | Explicitly named as a P2 (nice-to-have) category in the prioritization spec. |
| BND-009 | Boundary Cases | P2 | Explicitly named as a P2 (nice-to-have) category in the prioritization spec. |
| BND-010 | Boundary Cases | P2 | Explicitly named as a P2 (nice-to-have) category in the prioritization spec. |
| BND-011 | Boundary Cases | P2 | Explicitly named as a P2 (nice-to-have) category in the prioritization spec. |
| BND-012 | Boundary Cases | P2 | Explicitly named as a P2 (nice-to-have) category in the prioritization spec. |
| PNM-001 | Project Name Matching | P0 | Baseline case-(in)sensitivity-of-matching correctness -- a fundamental guarantee affecting every project-name query, not a rare variation. |
| PNM-002 | Project Name Matching | P0 | Baseline case-(in)sensitivity-of-matching correctness -- a fundamental guarantee affecting every project-name query, not a rare variation. |
| PNM-003 | Project Name Matching | P0 | Baseline case-(in)sensitivity-of-matching correctness -- a fundamental guarantee affecting every project-name query, not a rare variation. |
| PNM-004 | Project Name Matching | P1 | Truncated/misspelled or cross-casing project-name matching -- robustness variation. |
| PNM-005 | Project Name Matching | P1 | Truncated/misspelled or cross-casing project-name matching -- robustness variation. |
| PNM-006 | Project Name Matching | P2 | Data-dependent -- this value was NOT confirmed present in the live dataset during static analysis; skip or adjust before running. |
| PNM-007 | Project Name Matching | P2 | Data-dependent -- this value was NOT confirmed present in the live dataset during static analysis; skip or adjust before running. |
| PNM-008 | Project Name Matching | P2 | Data-dependent -- this value was NOT confirmed present in the live dataset during static analysis; skip or adjust before running. |
| CPR-001 | Current Project Ranking | P1 | Ranking-variation category -- matches the explicit P1 'different ranking variations' guidance. |
| CPR-002 | Current Project Ranking | P1 | Ranking-variation category -- matches the explicit P1 'different ranking variations' guidance. |
| CPR-003 | Current Project Ranking | P1 | Ranking-variation category -- matches the explicit P1 'different ranking variations' guidance. |
| CPR-004 | Current Project Ranking | P1 | Ranking-variation category -- matches the explicit P1 'different ranking variations' guidance. |
| CPR-005 | Current Project Ranking | P1 | Ranking-variation category -- matches the explicit P1 'different ranking variations' guidance. |
| CPR-006 | Current Project Ranking | P1 | Ranking-variation category -- matches the explicit P1 'different ranking variations' guidance. |
| CPR-007 | Current Project Ranking | P1 | Ranking-variation category -- matches the explicit P1 'different ranking variations' guidance. |
| CPR-008 | Current Project Ranking | P1 | Ranking-variation category -- matches the explicit P1 'different ranking variations' guidance. |
| PPR-001 | Previous Project Ranking | P1 | Ranking-variation category -- matches the explicit P1 'different ranking variations' guidance. |
| PPR-002 | Previous Project Ranking | P1 | Ranking-variation category -- matches the explicit P1 'different ranking variations' guidance. |
| PPR-003 | Previous Project Ranking | P1 | Ranking-variation category -- matches the explicit P1 'different ranking variations' guidance. |
| PPR-004 | Previous Project Ranking | P1 | Ranking-variation category -- matches the explicit P1 'different ranking variations' guidance. |
| PPR-005 | Previous Project Ranking | P1 | Ranking-variation category -- matches the explicit P1 'different ranking variations' guidance. |
| PPR-006 | Previous Project Ranking | P1 | Ranking-variation category -- matches the explicit P1 'different ranking variations' guidance. |
| PPR-007 | Previous Project Ranking | P1 | Ranking-variation category -- matches the explicit P1 'different ranking variations' guidance. |
| PPR-008 | Previous Project Ranking | P1 | Ranking-variation category -- matches the explicit P1 'different ranking variations' guidance. |
| EDGE-001 | Edge Cases | P2 | Exact-text duplicate of a higher-priority test elsewhere in the suite -- already covered; see TEST_REVIEW_REPORT.md duplicate list. |
| EDGE-002 | Edge Cases | P1 | Unknown-project zero-result handling -- not otherwise covered by a project-specific test elsewhere in the suite, worth confirming before handover. |
| EDGE-003 | Edge Cases | P2 | Exact-text duplicate of a higher-priority test elsewhere in the suite -- already covered; see TEST_REVIEW_REPORT.md duplicate list. |
| EDGE-004 | Edge Cases | P2 | Explicitly named as a P2 (nice-to-have) category in the prioritization spec. |
| EDGE-005 | Edge Cases | P2 | Explicitly named as a P2 (nice-to-have) category in the prioritization spec. |
| EDGE-006 | Edge Cases | P2 | Exact-text duplicate of a higher-priority test elsewhere in the suite -- already covered; see TEST_REVIEW_REPORT.md duplicate list. |
| EDGE-007 | Edge Cases | P1 | Ambiguous common-name ('Chandana' / 'Siva') 'Did-you-mean' handling -- realistic UX correctness relevant to real usage, not merely a rare edge case. |
| EDGE-008 | Edge Cases | P1 | Ambiguous common-name ('Chandana' / 'Siva') 'Did-you-mean' handling -- realistic UX correctness relevant to real usage, not merely a rare edge case. |
| EDGE-009 | Edge Cases | P2 | Exact-text duplicate of a higher-priority test elsewhere in the suite -- already covered; see TEST_REVIEW_REPORT.md duplicate list. |
| EDGE-010 | Edge Cases | P2 | Explicitly named as a P2 (nice-to-have) category in the prioritization spec. |
| EDGE-011 | Edge Cases | P2 | Explicitly named as a P2 (nice-to-have) category in the prioritization spec. |
| EDGE-012 | Edge Cases | P2 | Exact-text duplicate of a higher-priority test elsewhere in the suite -- already covered; see TEST_REVIEW_REPORT.md duplicate list. |
| EDGE-013 | Edge Cases | P1 | 'Top N exceeds available distinct values' behavior -- a genuinely useful robustness check not covered elsewhere in the suite. |
| EDGE-014 | Edge Cases | P2 | Explicitly named as a P2 (nice-to-have) category in the prioritization spec. |
| EDGE-015 | Edge Cases | P2 | Exact-text duplicate of a higher-priority test elsewhere in the suite -- already covered; see TEST_REVIEW_REPORT.md duplicate list. |
| EDGE-016 | Edge Cases | P2 | Exact-text duplicate of a higher-priority test elsewhere in the suite -- already covered; see TEST_REVIEW_REPORT.md duplicate list. |
| EDGE-017 | Edge Cases | P2 | Explicitly named as a P2 (nice-to-have) category in the prioritization spec. |
| EDGE-018 | Edge Cases | P2 | Explicitly named as a P2 (nice-to-have) category in the prioritization spec. |
| EDGE-019 | Edge Cases | P2 | Explicitly named as a P2 (nice-to-have) category in the prioritization spec. |
| EDGE-020 | Edge Cases | P2 | Explicitly named as a P2 (nice-to-have) category in the prioritization spec. |
| EDGE-021 | Edge Cases | P2 | Explicitly named as a P2 (nice-to-have) category in the prioritization spec. |
| EDGE-022 | Edge Cases | P2 | Explicitly named as a P2 (nice-to-have) category in the prioritization spec. |
| EDGE-023 | Edge Cases | P2 | Explicitly named as a P2 (nice-to-have) category in the prioritization spec. |
| EDGE-024 | Edge Cases | P2 | Explicitly named as a P2 (nice-to-have) category in the prioritization spec. |
| EDGE-025 | Edge Cases | P1 | Skill-vs-role disambiguation rule ('<Skill> developers' never maps to a role filter) -- a documented, explicit correctness rule; getting this wrong would misclassify very common real-world phrasings, not just rare wording. |
| EDGE-026 | Edge Cases | P1 | Skill-vs-role disambiguation rule ('<Skill> developers' never maps to a role filter) -- a documented, explicit correctness rule; getting this wrong would misclassify very common real-world phrasings, not just rare wording. |
| EDGE-027 | Edge Cases | P1 | Skill-vs-role disambiguation rule ('<Skill> developers' never maps to a role filter) -- a documented, explicit correctness rule; getting this wrong would misclassify very common real-world phrasings, not just rare wording. |
| API-CHAT-001 | API - /chat | P0 | Core API contract verification, explicitly named as P0 ('API responses') in the prioritization spec. |
| API-CHAT-002 | API - /chat | P0 | Core API contract verification, explicitly named as P0 ('API responses') in the prioritization spec. |
| API-CHAT-003 | API - /chat | P0 | Core API contract verification, explicitly named as P0 ('API responses') in the prioritization spec. |
| API-CHAT-004 | API - /chat | P0 | Core API contract verification, explicitly named as P0 ('API responses') in the prioritization spec. |
| API-CHAT-005 | API - /chat | P0 | Core API contract verification, explicitly named as P0 ('API responses') in the prioritization spec. |
| API-CHAT-006 | API - /chat | P0 | Core API contract verification, explicitly named as P0 ('API responses') in the prioritization spec. |
| API-CHAT-007 | API - /chat | P0 | Core API contract verification, explicitly named as P0 ('API responses') in the prioritization spec. |
| API-CHAT-008 | API - /chat | P0 | Core API contract verification, explicitly named as P0 ('API responses') in the prioritization spec. |
| API-CHAT-009 | API - /chat | P0 | Core API contract verification, explicitly named as P0 ('API responses') in the prioritization spec. |
| API-CHAT-010 | API - /chat | P0 | Core API contract verification, explicitly named as P0 ('API responses') in the prioritization spec. |
| API-GRAG-001 | API - /graphrag | P0 | Core API contract verification, explicitly named as P0 ('API responses') in the prioritization spec. |
| API-GRAG-002 | API - /graphrag | P0 | Core API contract verification, explicitly named as P0 ('API responses') in the prioritization spec. |
| API-GRAG-003 | API - /graphrag | P0 | Core API contract verification, explicitly named as P0 ('API responses') in the prioritization spec. |
| API-GRAG-004 | API - /graphrag | P0 | Core API contract verification, explicitly named as P0 ('API responses') in the prioritization spec. |
| API-GRAG-005 | API - /graphrag | P0 | Core API contract verification, explicitly named as P0 ('API responses') in the prioritization spec. |
| API-GRAG-006 | API - /graphrag | P0 | Core API contract verification, explicitly named as P0 ('API responses') in the prioritization spec. |
| API-GRAG-007 | API - /graphrag | P1 | Session/ambiguity nuance already substantively covered by CTX-F6-02 -- secondary endpoint-specific confirmation of the asymmetric success-flag behavior. |
| API-GRAG-008 | API - /graphrag | P2 | Requires simulating a Neo4j connectivity failure -- infra-fault-injection test, optional/impractical without special tooling. |

---

## Priority Totals

1. **Total P0 (Critical) tests: 218**
2. **Total P1 (Important) tests: 115**
3. **Total P2 (Nice to Have) tests: 39**

### Breakdown by category

| Category | P0 | P1 | P2 | Total |
|---|---|---|---|---|
| Employee Profile | 7 | 5 | 0 | 12 |
| Employee Search | 12 | 8 | 0 | 20 |
| Employee Relationship | 14 | 3 | 0 | 17 |
| Department | 5 | 3 | 0 | 8 |
| Manager | 6 | 1 | 1 | 8 |
| Location | 6 | 1 | 0 | 7 |
| Skills | 11 | 4 | 0 | 15 |
| Current Project | 9 | 1 | 0 | 10 |
| Previous Project | 6 | 4 | 0 | 10 |
| Project Role | 3 | 3 | 0 | 6 |
| Work Email | 2 | 3 | 0 | 5 |
| Aggregation | 15 | 3 | 0 | 18 |
| Ranking | 9 | 6 | 0 | 15 |
| Count Queries | 9 | 1 | 0 | 10 |
| Comparison | 0 | 9 | 3 | 12 |
| Graph Traversal | 0 | 10 | 0 | 10 |
| Conversation Context -- Flow 1 -- Classic profile drill-down | 6 | 0 | 0 | 6 |
| Conversation Context -- Flow 2 -- Manager-chain pronoun | 2 | 0 | 0 | 2 |
| Conversation Context -- Flow 3 -- Place-like 'there' idiom | 2 | 0 | 0 | 2 |
| Conversation Context -- Flow 4 -- Bare attribute continuation | 2 | 0 | 0 | 2 |
| Conversation Context -- Flow 5 -- Local antecedent guard (should NOT use prior context) | 2 | 0 | 0 | 2 |
| Conversation Context -- Flow 6 -- Ambiguous reference short-circuit | 2 | 0 | 0 | 2 |
| Pronoun Resolution | 7 | 3 | 0 | 10 |
| Session Context | 4 | 1 | 2 | 7 |
| GraphRAG | 27 | 8 | 0 | 35 |
| Multi-hop Queries | 9 | 5 | 1 | 15 |
| Multi-intent Queries | 10 | 2 | 0 | 12 |
| Error Handling | 12 | 0 | 1 | 13 |
| Boundary Cases | 0 | 5 | 7 | 12 |
| Project Name Matching | 3 | 2 | 3 | 8 |
| Current Project Ranking | 0 | 8 | 0 | 8 |
| Previous Project Ranking | 0 | 8 | 0 | 8 |
| Edge Cases | 0 | 7 | 20 | 27 |
| API - /chat | 10 | 0 | 0 | 10 |
| API - /graphrag | 6 | 1 | 1 | 8 |

---

## Execution Plan

### Phase 1 -- Execute all P0 tests first

Run all **218 P0 tests**. These cover every core intent (employee_profile, employee_search, employee_relationship, count_query, skill_comparison, aggregation, graph_traversal's project-role edge cases, attribute_search, experience_rank), the full Conversation Context flow set, Pronoun Resolution core cases, Multi-hop and Multi-intent core patterns, GraphRAG core few-shot coverage, Error Handling, critical Session Context isolation/sharing behavior, baseline Project Name case-sensitivity, and both API endpoint contracts. **Any P0 failure blocks deployment** -- stop and triage before proceeding to Phase 2, since a P0 regression may also invalidate downstream P1/P2 results that depend on the same code path.

### Phase 2 -- Execute all P1 tests

Run all **115 P1 tests**. These cover alternate natural-language phrasings, ranking/Top-N variations, Comparison queries, Graph Traversal, Session Context auxiliary behavior, Project Name fuzzy-matching, and additional aggregation/GraphRAG variations. A P1 failure should be logged and triaged but does not, by itself, block sign-off -- assess severity and decide with the team whether it must be fixed before handover or can ship as a known limitation.

### Phase 3 -- Execute all P2 tests if time permits

Run the remaining **39 P2 tests** if schedule allows. These are rare edge cases, boundary/robustness tests, uncommon phrasing, and a handful of data-dependent or infra-fault-injection cases that may be unrunnable in this environment. Treat failures here as backlog items, not blockers.

---

## Summary

- **Total test cases:** 372
- **P0 count:** 218
- **P1 count:** 115
- **P2 count:** 39

### Estimated execution time per phase

Estimates assume one tester manually issuing each request, reading the response, and recording Pass/Fail/Remarks in `TEST_EXECUTION_SHEET.md` -- roughly 1.5-2.5 minutes per simple single-call test, and 3-5 minutes per multi-turn Conversation Context/Session Context flow (each turn plus verifying context state).

| Phase | Test Count | Est. Time per Test | Est. Phase Duration |
|---|---|---|---|
| Phase 1 (P0) | 218 | ~2 min (single-call) / ~4 min (context flow/turn) | ~476 min (~7.9 hrs) |
| Phase 2 (P1) | 115 | ~2 min (single-call) / ~4 min (context flow/turn) | ~232 min (~3.9 hrs) |
| Phase 3 (P2) | 39 | ~2 min (single-call) / ~4 min (context flow/turn) | ~82 min (~1.4 hrs) |
| **Total** | **372** |  | **~790 min (~13.2 hrs)** |

These are rough manual-testing estimates for a single tester working sequentially; actual time will vary with familiarity with the tool, whether responses are validated field-by-field or spot-checked, and whether multiple testers parallelize across categories. Sessions-based tests (Conversation Context, Session Context) cannot be parallelized within their own flow (turns must run in order) but different flows can run in parallel across testers.

### Recommended execution order

1. **Phase 1 (P0) first, in this internal order:**
   - API contract sanity (`API - /chat`, `API - /graphrag`) -- confirms the server is reachable and basic response shapes are correct before investing time in deeper tests.
   - Core single-entity lookups (`Employee Profile`, `Employee Relationship`, `Department`, `Manager`, `Location`, `Skills`, `Current Project`, `Previous Project`, `Project Role`, `Work Email`) -- these are building blocks other tests assume work.
   - `Employee Search`, `Count Queries`, `Aggregation`, `Ranking` -- filtered/aggregate queries built on the same filter engine.
   - `Conversation Context` (all 6 flows) and `Pronoun Resolution` -- multi-turn correctness, run only after single-turn lookups are confirmed working (a context bug is unverifiable if the underlying lookup itself is broken).
   - `Multi-hop Queries` and `Multi-intent Queries` -- compose the already-verified single-intent building blocks.
   - `GraphRAG` -- independent fallback path, can run in parallel with the router-based tests above by a second tester.
   - `Error Handling` -- run last within Phase 1 since it deliberately probes failure paths across features already confirmed working.
2. **Phase 2 (P1) next:** `Comparison`, `Graph Traversal`, ranking/phrasing variations, `Session Context` auxiliary cases, `Project Name Matching` fuzzy cases.
3. **Phase 3 (P2) last, and only if time permits:** `Boundary Cases`, `Edge Cases`, plus the P2-demoted infra-fault-injection and data-dependent items called out in `TEST_REVIEW_REPORT.md`.
4. Before starting, run `GET /rank/project` and `GET /rank/previous_project` once to confirm the current live dataset values -- this validates the assumption behind every test using `Chandana J`, `Ora Vaibhav`, `P Siva Krishna`, `Shivani Mahapatra`, `Anil Kumar Reddy Aduri`, `AiB & Automation`, `Bench`, `FAB AIDA`, and `Hyderabad`, and flags upfront whether the data-dependent P2 cases (`Bench-India`, `Fresher Training`) are even runnable.
