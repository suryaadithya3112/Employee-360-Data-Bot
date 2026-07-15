# TEST_CASES.md

## Employee Information Bot -- Complete End-to-End Manual Test Cases

Generated strictly from static analysis of the implemented backend (`nlu_pipeline.py`, `query_router.py`, `neo4j_service.py`, `conversation_context.py`, `api.py`, `graphrag_chat.py`, `graphrag_service.py`, `llm_service.py`). No source code was modified to produce this document.

**Real entities confirmed live in the current dataset** (used throughout these test cases for realism -- re-verify before each test run, since the underlying Neo4j data can change): Employees -- `Chandana J`, `Ora Vaibhav`, `P Siva Krishna`, `Shivani Mahapatra`. Manager -- `Anil Kumar Reddy Aduri`. Departments (6 confirmed) -- `AiB & Automation`, `Data & Analytics`, `Delivery`, `Modern Workplace`, `Testing`, `UI`. Location (1 confirmed) -- `Hyderabad`. Projects -- `Bench` (current), `FAB AIDA` (previous), `Suntory-SunnyBot` (current). Skills seen in prior test runs -- `Python`, `React`, `SQL`, `JavaScript`, `Java`, `Spring`, `Hibernate`, `Angular`, `Generative AI`, `Power Apps`, `Power BI`, `Microsoft Copilot`, `.NET`, `Node.js`, `Machine Learning`, `Azure`.

**Data-dependent test cases**: A few cases below (marked explicitly) reference values like `Bench-India`, `Fresher Training`, or `Not Applicable` that were **not** confirmed present in the live dataset during static analysis. These are included because the user requested them as edge-case patterns and because `neo4j_service.py` explicitly documents that such near-duplicate values are **never** normalized or merged. Run `GET /rank/project` and `GET /rank/previous_project` first to see the actual live values before executing those specific cases, and skip/adjust them if the values don't exist in your dataset.

**Total test cases in this document: 372**

For the flat, fillable tracking table (Test ID / Actual Result / Status / Remarks), see `TEST_EXECUTION_SHEET.md`, which mirrors every test case below 1:1 by Test ID.

---

## Table of Contents

- [Employee Profile](#employee-profile)
- [Employee Search](#employee-search)
- [Employee Relationship](#employee-relationship)
- [Department](#department)
- [Manager](#manager)
- [Location](#location)
- [Skills](#skills)
- [Current Project](#current-project)
- [Previous Project](#previous-project)
- [Project Role](#project-role)
- [Work Email](#work-email)
- [Aggregation](#aggregation)
- [Ranking](#ranking)
- [Count Queries](#count-queries)
- [Comparison](#comparison)
- [Graph Traversal](#graph-traversal)
- [Conversation Context -- Flow 1 -- Classic profile drill-down](#conversation-context-flow-1-classic-profile-drill-down)
- [Conversation Context -- Flow 2 -- Manager-chain pronoun](#conversation-context-flow-2-manager-chain-pronoun)
- [Conversation Context -- Flow 3 -- Place-like 'there' idiom](#conversation-context-flow-3-place-like-there-idiom)
- [Conversation Context -- Flow 4 -- Bare attribute continuation](#conversation-context-flow-4-bare-attribute-continuation)
- [Conversation Context -- Flow 5 -- Local antecedent guard (should NOT use prior context)](#conversation-context-flow-5-local-antecedent-guard-should-not-use-prior-context)
- [Conversation Context -- Flow 6 -- Ambiguous reference short-circuit](#conversation-context-flow-6-ambiguous-reference-short-circuit)
- [Pronoun Resolution](#pronoun-resolution)
- [Session Context](#session-context)
- [GraphRAG](#graphrag)
- [Multi-hop Queries](#multi-hop-queries)
- [Multi-intent Queries](#multi-intent-queries)
- [Error Handling](#error-handling)
- [Boundary Cases](#boundary-cases)
- [Project Name Matching](#project-name-matching)
- [Current Project Ranking](#current-project-ranking)
- [Previous Project Ranking](#previous-project-ranking)
- [Edge Cases](#edge-cases)
- [API - /chat](#api-chat)
- [API - /graphrag](#api-graphrag)

---

## Employee Profile

### EP-001

- **Query / Request:** `Who is Chandana J?`
- **Expected Intent:** `employee_profile`
- **Expected Behaviour:** 200 OK. success=true, intent=employee_profile, employee='Chandana J', answer=free-text profile summary (role, department, manager, location, project, skills).

### EP-002

- **Query / Request:** `Tell me about Chandana J`
- **Expected Intent:** `employee_profile`
- **Expected Behaviour:** Same as EP-001 -- 'tell me about' is a documented synonym trigger for employee_profile.

### EP-003

- **Query / Request:** `Give me a summary of Ora Vaibhav`
- **Expected Intent:** `employee_profile`
- **Expected Behaviour:** 200 OK, full profile for Ora Vaibhav via 'summary' synonym.

### EP-004

- **Query / Request:** `Describe P Siva Krishna`
- **Expected Intent:** `employee_profile`
- **Expected Behaviour:** 200 OK, full profile via 'describe' synonym.

### EP-005

- **Query / Request:** `What is Shivani Mahapatra's profile?`
- **Expected Intent:** `employee_profile`
- **Expected Behaviour:** 200 OK, full profile via explicit 'profile' keyword.

### EP-006

- **Query / Request:** `Who is chandana`
- **Expected Intent:** `employee_profile`
- **Expected Behaviour:** Partial first-name-only match resolves via EntityResolver CONTAINS tier (confidence=partial) to 'Chandana J' if unique; answer reflects canonical resolved name.

### EP-007

- **Query / Request:** `who is ora vaibhav`
- **Expected Intent:** `employee_profile`
- **Expected Behaviour:** Lower-case query normalized; exact case-insensitive match still resolves correctly.

### EP-008

- **Query / Request:** `Details of Chandana J`
- **Expected Intent:** `employee_profile`
- **Expected Behaviour:** 200 OK via 'details' synonym trigger.

### EP-009

- **Query / Request:** `Who is P Siva Krshna?`
- **Expected Intent:** `employee_profile`
- **Expected Behaviour:** Single-character typo ('Krshna' vs 'Krishna') resolved via fuzzy match (difflib ratio >= 0.72, per-token fallback) to 'P Siva Krishna'.

### EP-010

- **Query / Request:** `Who is Chandana J and what is her role?`
- **Expected Intent:** `multi_intent`
- **Expected Behaviour:** LLM should split into employee_profile + employee_relationship(role) OR treat as single profile question depending on prompt heuristics -- verify manually which sub-intents are returned in results[].

### EP-011

- **Query / Request:** `Who is Xyzabc Notreal?`
- **Expected Intent:** `employee_profile`
- **Expected Behaviour:** 404 Not Found. detail = hint ('Did you mean ...?') if any fuzzy candidate scores acceptably, else "Employee 'Xyzabc Notreal' not found".

### EP-012

- **Query / Request:** `Who is Chnadana J?`
- **Expected Intent:** `employee_profile`
- **Expected Behaviour:** Transposition typo resolved via fuzzy match to 'Chandana J' (ratio likely >= 0.72).

---

## Employee Search

### ES-001

- **Query / Request:** `Who works in AiB & Automation?`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** 200 OK. filters={department:'AiB & Automation'}, employees=[...] list of names.

### ES-002

- **Query / Request:** `List employees in Data & Analytics`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** 200 OK. filters={department:'Data & Analytics'}.

### ES-003

- **Query / Request:** `Who knows Python?`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** 200 OK. filters={skill:'Python'}, results=[] concise cards (skill-filter path uses get_employees_by_skill_details).

### ES-004

- **Query / Request:** `Who is in Hyderabad?`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** 200 OK. filters={location:'Hyderabad'}.

### ES-005

- **Query / Request:** `Who reports to Anil Kumar Reddy Aduri?`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** 200 OK. filters={manager:'Anil Kumar Reddy Aduri'} -- NEVER routed to graph_traversal per explicit disambiguation rule.

### ES-006

- **Query / Request:** `Direct reports of Anil Kumar Reddy Aduri`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** Same as ES-005 -- 'direct reports of' is a documented manager-filter synonym, always employee_search.

### ES-007

- **Query / Request:** `Who works on Bench?`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** 200 OK. filters={project:'Bench'}, results=[] concise cards (project-filter path uses get_employees_by_project_details). Matching uses CONTAINS 'bench', case-insensitive.

### ES-008

- **Query / Request:** `Who previously worked on FAB AIDA?`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** 200 OK. filters={previous_project:'FAB AIDA'} -- must NOT be captured as 'project' (current).

### ES-009

- **Query / Request:** `Who in AiB & Automation knows React?`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** 200 OK. filters={department:'AiB & Automation', skill:'React'} -- two dimensions AND'd.

### ES-010

- **Query / Request:** `Who in AiB & Automation knows React and works on Bench?`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** 200 OK. filters={department:'AiB & Automation', skill:'React', project:'Bench'} -- 3-way AND.

### ES-011

- **Query / Request:** `Who works in Hyderabad or is on Bench?`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** Verify whether cross-dimension OR is supported -- per spec, OR is only within one dimension (array value); a cross-dimension 'or' phrasing may be misclassified. Flag actual routing.

### ES-012

- **Query / Request:** `Employees in Hyderabad and Bangalore`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** 200 OK. filters={location:['Hyderabad','Bangalore']} -- array = OR within the location dimension. Bangalore is not a live location value; expect 0 or partial matches (only Hyderabad hits).

### ES-013

- **Query / Request:** `Employees not in AiB & Automation`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** 200 OK. filters={not_department:'AiB & Automation'} -- Phase 2 negation filter.

### ES-014

- **Query / Request:** `Employees who don't know Angular`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** 200 OK. filters={not_skill:'Angular'}.

### ES-015

- **Query / Request:** `List all employees`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** 200 OK. filters={}, all_employees=true -- routes to get_all_employees_with_ids(), no criteria.

### ES-016

- **Query / Request:** `Employees sorted alphabetically`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** 200 OK. all_employees=true (explicitly NOT experience_rank per spec -- no ranking metric implied).

### ES-017

- **Query / Request:** `Employees with more than one project`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** 200 OK. filters={min_project_count:2} -- Phase 2 relationship-count filter.

### ES-018

- **Query / Request:** `Employees with no current project`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** 200 OK. filters={max_project_count:0}.

### ES-019

- **Query / Request:** `Employees with exactly 2 skills`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** 200 OK. filters={min_skill_count:2, max_skill_count:2}.

### ES-020

- **Query / Request:** `Employees with allocation between 50 and 75 percent`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** 200 OK. filters={min_allocation:50, max_allocation:75}.

---

## Employee Relationship

### ERL-001

- **Query / Request:** `Who is Chandana J's manager?`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** 200 OK. employees=['Chandana J'], relationship='manager', answer=text naming the manager (reads Manager.Reporting To via REPORTS_TO).

### ERL-002

- **Query / Request:** `Which department does Chandana J belong to?`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** 200 OK. relationship='department'.

### ERL-003

- **Query / Request:** `What skills does Ora Vaibhav have?`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** 200 OK. relationship='skill', answer lists Primary/Secondary/Trained skills.

### ERL-004

- **Query / Request:** `Which project is Chandana J working on?`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** 200 OK. relationship='project', current_projects=[...] (list, since WORKS_ON can be multiple).

### ERL-005

- **Query / Request:** `What previous projects has Chandana J worked on?`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** 200 OK. relationship='previous_projects', projects=[...] with Client/Role/Start/End details.

### ERL-006

- **Query / Request:** `What role did Chandana J have on FAB AIDA?`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** 200 OK. relationship='project_role', project='FAB AIDA' REQUIRED (validation raises ValueError if the project name is missing) -- reads PreviousProject.Role for that one project, never falls back to Job Title.

### ERL-007

- **Query / Request:** `What is Chandana J's job title?`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** 200 OK. relationship='role' (designation/title/position all alias to 'role') -- reads Employee.Job Title. Must NOT be confused with project_role.

### ERL-008

- **Query / Request:** `What is Chandana J's work email?`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** 200 OK. relationship='work_email' -- 'email'/'work email'/'official email' are all synonyms, ALWAYS reads Employee.Work Email, never the bare Email fallback property.

### ERL-009

- **Query / Request:** `Who is P Siva Krishna's PM?`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** 200 OK. relationship='project_pm' -- reads r.PM off the WORKS_ON relationship. Must be distinguished from relationship='manager'.

### ERL-010

- **Query / Request:** `Who is the project manager of Shivani Mahapatra?`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** Same as ERL-009 via 'project manager' synonym -- still project_pm, NOT manager.

### ERL-011

- **Query / Request:** `What is Chandana J's allocation?`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** 200 OK. relationship='allocation' -- reads Allocation % off WORKS_ON.

### ERL-012

- **Query / Request:** `What is Chandana J's total experience?`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** 200 OK. relationship='total_experience'.

### ERL-013

- **Query / Request:** `What is Chandana J's internal experience?`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** 200 OK. relationship='internal_experience'.

### ERL-014

- **Query / Request:** `What is the project number for Chandana J's current project?`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** 200 OK. relationship='project_number'.

### ERL-015

- **Query / Request:** `Who is Chandana J's lead?`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** relationship normalized from alias 'lead' -> 'manager'. Must resolve identically to ERL-001.

### ERL-016

- **Query / Request:** `What are the roles of Chandana J, Ora Vaibhav and P Siva Krishna?`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** 200 OK. employees=['Chandana J','Ora Vaibhav','P Siva Krishna'] (multi-named array), relationship='role', answer covers all three.

### ERL-017

- **Query / Request:** `What role did Chandana J have on a project she never worked on?`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** 200 OK but project_matched=False in the underlying data (_get_employee_project_role fuzzy fallback also fails) -- answer should state the project wasn't found among her previous projects and may list available_projects, NOT silently substitute Job Title.

---

## Department

### DEP-001

- **Query / Request:** `GET /department/AiB%20%26%20Automation`
- **Expected Intent:** `N/A (direct REST endpoint)`
- **Expected Behaviour:** 200 OK. {department:'AiB & Automation', employees:[...]} -- no 404 even if list is empty.

### DEP-002

- **Query / Request:** `Who works in Data & Analytics?`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** 200 OK. filters={department:'Data & Analytics'}.

### DEP-003

- **Query / Request:** `Which department does Ora Vaibhav belong to?`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** 200 OK. relationship='department', reverse-direction lookup for one named employee.

### DEP-004

- **Query / Request:** `Who works in HR?`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** 200 OK but count=0 -- 'HR' is not a live department value in this dataset (confirmed live set: AiB & Automation, Data & Analytics, Delivery, Modern Workplace, Testing, UI). Friendly zero-result message, not an error.

### DEP-005

- **Query / Request:** `Team members in AiB & Automation`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** 200 OK. filters={department:'AiB & Automation'} -- 'team members IN <department>' is department-collective phrasing (regression-tested in TEST_PLAN.md item #131), must NOT be routed to graph_traversal.

### DEP-006

- **Query / Request:** `All employees in AiB & Automation`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** 200 OK via _COLLECTIVE_DEPT_PATTERN fallback if LLM misclassifies -- filters={department:'AiB & Automation'}.

### DEP-007

- **Query / Request:** `How many departments are there?`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** aggregation_type likely rank_departments or a count-style breakdown -- verify exact shape; expect 6 confirmed live departments if 'all' breakdown requested.

### DEP-008

- **Query / Request:** `Compare AiB & Automation and Data & Analytics`
- **Expected Intent:** `comparison`
- **Expected Behaviour:** 200 OK. subject_type='department', subjects=['AiB & Automation','Data & Analytics'], data=[headcount + top-3 role breakdown per department].

---

## Manager

### MGR-001

- **Query / Request:** `GET /manager/Anil%20Kumar%20Reddy%20Aduri`
- **Expected Intent:** `N/A (direct REST endpoint)`
- **Expected Behaviour:** 200 OK. {manager:'Anil Kumar Reddy Aduri', employees:[...]}.

### MGR-002

- **Query / Request:** `Who is Chandana J's manager?`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** See ERL-001.

### MGR-003

- **Query / Request:** `Who reports to Anil Kumar Reddy Aduri?`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** See ES-005 -- always employee_search, never graph_traversal (managers may not exist as Employee nodes).

### MGR-004

- **Query / Request:** `Show Anil Kumar Reddy Aduri's team`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** 200 OK. filters={manager:'Anil Kumar Reddy Aduri'} via 'X's team' synonym.

### MGR-005

- **Query / Request:** `Who else reports to Chandana J's manager?`
- **Expected Intent:** `graph_traversal or 2-step relationship`
- **Expected Behaviour:** Requires resolving Chandana J's manager first, then listing peers -- exercises 'report(s) to him/her' pronoun-adjacent phrasing AND/OR same_manager traversal semantics; verify actual routing.

### MGR-006

- **Query / Request:** `How many employees report to Anil Kumar Reddy Aduri?`
- **Expected Intent:** `count_query`
- **Expected Behaviour:** 200 OK. filters={manager:'Anil Kumar Reddy Aduri'}, count=N.

### MGR-007

- **Query / Request:** `Which manager has the most employees?`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** aggregation_type='rank_managers', extremum=true (superlative phrasing 'the most') -- returns ALL managers tied at the max headcount, not an arbitrary single row.

### MGR-008

- **Query / Request:** `Compare Anil Kumar Reddy Aduri's team with another manager's team`
- **Expected Intent:** `comparison`
- **Expected Behaviour:** subject_type='manager' requires 2 concrete manager names -- a vague 'another manager' will likely fail validation (raises, since subjects needs >=2 real names) or fall through to GraphRAG. Verify actual behavior for this deliberately underspecified case.

---

## Location

### LOC-001

- **Query / Request:** `Who is in Hyderabad?`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** 200 OK. filters={location:'Hyderabad'} -- the only confirmed live location value in this dataset.

### LOC-002

- **Query / Request:** `Which employees are located in Bangalore?`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** 200 OK, count=0 -- Bangalore is not a live location value here; friendly zero-result, not an error.

### LOC-003

- **Query / Request:** `Where is Chandana J located?`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** 200 OK. relationship='location'.

### LOC-004

- **Query / Request:** `Count of employees in Hyderabad`
- **Expected Intent:** `count_query`
- **Expected Behaviour:** 200 OK. filters={location:'Hyderabad'}, count=N.

### LOC-005

- **Query / Request:** `Who in Hyderabad knows React?`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** 200 OK. filters={location:'Hyderabad', skill:'React'}.

### LOC-006

- **Query / Request:** `Who in Hyderabad reports to Anil Kumar Reddy Aduri?`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** 3-way disambiguation example (Location+Manager) confirmed present in GraphRAG few-shot set; via /chat expect filters={location:'Hyderabad', manager:'Anil Kumar Reddy Aduri'}.

### LOC-007

- **Query / Request:** `Find Hyderabad employees with Python or Generative AI skills`
- **Expected Intent:** `employee_search or skill_comparison`
- **Expected Behaviour:** location filter combined with an OR-group skill filter -- verify whether router treats this as filters={location:'Hyderabad', skill:['Python','Generative AI']} (employee_search) or routes through skill_comparison's skills_or.

---

## Skills

### SKL-001

- **Query / Request:** `Who knows Python?`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** 200 OK. filters={skill:'Python'} -- OR across Primary/Secondary/Trained Skill properties.

### SKL-002

- **Query / Request:** `What skills does Ora Vaibhav have?`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** 200 OK. relationship='skill', answer sectioned by Primary/Secondary/Trained (empty/NA-only categories skipped in GraphRAG formatting).

### SKL-003

- **Query / Request:** `Who knows React and Python?`
- **Expected Intent:** `skill_comparison`
- **Expected Behaviour:** 200 OK. skills_and=['React','Python'] -- two-skill AND (separate MATCH per skill).

### SKL-004

- **Query / Request:** `Who knows Python or React?`
- **Expected Intent:** `skill_comparison`
- **Expected Behaviour:** 200 OK. skills_or=['Python','React'].

### SKL-005

- **Query / Request:** `Who knows Python but not Angular?`
- **Expected Intent:** `skill_comparison`
- **Expected Behaviour:** 200 OK. skills_and or skills_or=['Python'], skills_not=['Angular'] -- NOT EXISTS subquery for Angular.

### SKL-006

- **Query / Request:** `Who knows Python, SQL, and JavaScript?`
- **Expected Intent:** `skill_comparison`
- **Expected Behaviour:** 200 OK. skills_and=['Python','SQL','JavaScript'] -- three-skill AND.

### SKL-007

- **Query / Request:** `Who knows Java or Spring but not Hibernate?`
- **Expected Intent:** `skill_comparison`
- **Expected Behaviour:** 200 OK. skills_or=['Java','Spring'], skills_not=['Hibernate'].

### SKL-008

- **Query / Request:** `Who has Microsoft Copilot as a trained skill?`
- **Expected Intent:** `skill_comparison or attribute_search`
- **Expected Behaviour:** Restricted to the Trained Skill property only (not Primary/Secondary) -- verify exact filter shape used to express the property restriction.

### SKL-009

- **Query / Request:** `Who has Python as a primary or secondary skill?`
- **Expected Intent:** `skill_comparison or attribute_search`
- **Expected Behaviour:** Restricted to Primary+Secondary only, excluding Trained Skill.

### SKL-010

- **Query / Request:** `Who works in AiB & Automation and knows Python?`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** 200 OK. filters={department:'AiB & Automation', skill:'Python'} -- Department+Skill combo.

### SKL-011

- **Query / Request:** `How many employees know Python?`
- **Expected Intent:** `count_query`
- **Expected Behaviour:** 200 OK. filters={skill:'Python'}, count=N.

### SKL-012

- **Query / Request:** `Which skill has the most employees?`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** aggregation_type='rank_skills', extremum=true -- skill ranking requires UNWIND-splitting comma-composite Primary/Secondary/Trained strings with case-insensitive dedup and ignore-value filtering ('NA','N/A','null','none','-').

### SKL-013

- **Query / Request:** `Top 5 skills by employee count`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** aggregation_type='rank_skills', limit=5, order=desc, extremum=false (explicit 'top 5' overrides extremum).

### SKL-014

- **Query / Request:** `Who knows Generative AI?`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** 200 OK. filters={skill:'Generative AI'} -- multi-word skill name must be captured verbatim, not truncated to 'Generative'.

### SKL-015

- **Query / Request:** `Employees with more than one skill`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** 200 OK. filters={min_skill_count:2}.

---

## Current Project

### CURP-001

- **Query / Request:** `Who works on Bench?`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** See ES-007. CONTAINS-based match on Current Project (case-insensitive).

### CURP-002

- **Query / Request:** `Which project is Chandana J working on?`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** relationship='project' -- current_projects=[...] list (an employee can have multiple concurrent WORKS_ON edges).

### CURP-003

- **Query / Request:** `GET /project/Bench`
- **Expected Intent:** `N/A (direct REST endpoint)`
- **Expected Behaviour:** 200 OK. {project:'Bench', employees:[...]}.

### CURP-004

- **Query / Request:** `Who is part of the Bench project?`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** Same semantics as CURP-001 via a documented 'part of' phrasing variant.

### CURP-005

- **Query / Request:** `What projects exist currently?`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** aggregation_type='list_current_projects' -- plain alphabetical distinct list, NO counts, NO limit (zero ranking/count language in the question).

### CURP-006

- **Query / Request:** `List all current projects`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** Same as CURP-004 -- explicit 'all' still yields list_current_projects (no ranking language present).

### CURP-007

- **Query / Request:** `Current project employee count for each project`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** aggregation_type='current_project_employee_counts' -- every distinct CurrentProject name + its own count, unranked, unlimited, alphabetical (count language present, no ranking language).

### CURP-008

- **Query / Request:** `Who is on Bench and knows React?`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** filters={project:'Bench', skill:'React'}.

### CURP-009

- **Query / Request:** `How many employees are on Bench?`
- **Expected Intent:** `count_query`
- **Expected Behaviour:** filters={project:'Bench'}, count=N.

### CURP-010

- **Query / Request:** `List employees working on the same project as Chandana J`
- **Expected Intent:** `graph_traversal`
- **Expected Behaviour:** traversal_type='coworkers_project', employee='Chandana J' -- self-join on shared CurrentProject node, excludes Chandana J herself from results.

---

## Previous Project

### PREVP-001

- **Query / Request:** `What previous projects has Chandana J worked on?`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** relationship='previous_projects' -- list with Client/Role/Start Date/End Date/Billable-NonBillable/Comments per entry.

### PREVP-002

- **Query / Request:** `Which employees previously worked on FAB AIDA?`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** filters={previous_project:'FAB AIDA'}.

### PREVP-003

- **Query / Request:** `Who worked on FAB AIDA in the past?`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** Same as PREVP-002 -- regex safety net _PREVIOUS_PROJECT_PATTERN catches 'in the past' phrasing even if the LLM initially mis-tags it as current 'project'.

### PREVP-004

- **Query / Request:** `What role did Chandana J have on FAB AIDA?`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** See ERL-006 -- relationship='project_role', requires project field.

### PREVP-005

- **Query / Request:** `List all previous projects`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** aggregation_type='list_previous_projects' -- plain alphabetical distinct list of PreviousProject.Project Name, no counts/limit.

### PREVP-006

- **Query / Request:** `Previous project employee counts`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** aggregation_type='previous_project_employee_counts' -- every distinct previous project + its own count, unranked/unlimited.

### PREVP-007

- **Query / Request:** `Top 5 previous projects by employee count`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** aggregation_type='rank_previous_projects', limit=5, order=desc (explicit top-N overrides the default None/'all' limit for previous-project ranking).

### PREVP-008

- **Query / Request:** `Which previous project had the most employees?`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** aggregation_type='rank_previous_projects', extremum=true.

### PREVP-009

- **Query / Request:** `Who used to work on FAB AIDA?`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** filters={previous_project:'FAB AIDA'} via 'used to work on' trigger phrase.

### PREVP-010

- **Query / Request:** `GET /rank/previous_project?limit=10`
- **Expected Intent:** `N/A (direct REST endpoint)`
- **Expected Behaviour:** 200 OK. {success:true, dimension:'previous_project', limit:10, rankings:[...]} -- confirms /rank/{dimension} supports the previous_project dimension per TEST_PLAN.md correction note.

---

## Project Role

### PROLE-001

- **Query / Request:** `What role did Chandana J have on FAB AIDA?`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** relationship='project_role', project='FAB AIDA' required. Reads PreviousProject.Role for that ONE project only.

### PROLE-002

- **Query / Request:** `What was Chandana J's role in FAB AIDA?`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** Same semantics, alternate phrasing ('role in' vs 'role on').

### PROLE-003

- **Query / Request:** `What role did Chandana J play on Suntory-SunnyBot?`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** If Chandana J never worked on Suntory-SunnyBot: project_matched=False, fuzzy fallback (threshold >=0.72) attempted against her own previous project names only, then available_projects surfaced -- must NOT silently return her Job Title instead.

### PROLE-004

- **Query / Request:** `What role did Chandana J have?`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** No project named -> must resolve to relationship='role' (Job Title), NOT project_role (project_role requires an explicit project per validation).

### PROLE-005

- **Query / Request:** `What was P Siva Krishna's role on FAB AIDA (misspelled as 'Fab Aida')?`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** Case-insensitive exact match first; if still unmatched, fuzzy fallback (threshold >=0.72) against P Siva Krishna's own PreviousProject names.

### PROLE-006

- **Query / Request:** `What role did Chandana J have on Zzz-Nonexistent-Project?`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** project_matched=False (real project never worked on) -- answer must state the project doesn't match any of her previous projects and may list available_projects.

---

## Work Email

### EMAIL-001

- **Query / Request:** `What is Chandana J's work email?`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** relationship='work_email' -- reads Employee.Work Email (never .Email fallback in the GraphRAG Cypher path; the programmatic path uses Work Email with Email as fallback only if Work Email is missing).

### EMAIL-002

- **Query / Request:** `What is Chandana J's email?`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** Bare 'email' is a synonym -> still relationship='work_email'.

### EMAIL-003

- **Query / Request:** `What is Ora Vaibhav's official email?`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** 'official email' synonym -> relationship='work_email'.

### EMAIL-004

- **Query / Request:** `Give me the work emails of Chandana J and Ora Vaibhav`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** employees=['Chandana J','Ora Vaibhav'] (multi-named array), relationship='work_email'.

### EMAIL-005

- **Query / Request:** `What is Chandana J's work mail address?`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** 'work mail address' alias -> normalized to work_email per _validate_intent alias table.

---

## Aggregation

### AGG-001

- **Query / Request:** `Which department has the most employees?`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** aggregation_type='rank_departments', extremum=true -- ALL departments tied at the max headcount returned (not an arbitrary single winner).

### AGG-002

- **Query / Request:** `Top 5 departments by employee count`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** aggregation_type='rank_departments', limit=5, order=desc, extremum=false (explicit 'top 5' language present).

### AGG-003

- **Query / Request:** `Which manager has the fewest direct reports?`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** aggregation_type='rank_managers', order=asc, extremum=true ('fewest' triggers ascending).

### AGG-004

- **Query / Request:** `Rank skills by employee count`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** aggregation_type='rank_skills', order=desc, limit=10 default (no explicit N given).

### AGG-005

- **Query / Request:** `Count employees in each department`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** aggregation_type='rank_departments', all=true -- full per-value breakdown, limit ignored when all=true.

### AGG-006

- **Query / Request:** `Which location has the most employees?`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** aggregation_type='rank_locations', extremum=true -- with only 'Hyderabad' as a live location value, expect a single-row tie result.

### AGG-007

- **Query / Request:** `Bottom 5 roles by employee count`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** aggregation_type='rank_roles', order=asc, limit=5.

### AGG-008

- **Query / Request:** `How many projects have employees who know Python?`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** aggregation_type='count_projects_by_skill', skill='Python' -- counts distinct CurrentProjects with >=1 employee having that skill.

### AGG-009

- **Query / Request:** `What are all the current projects?`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** aggregation_type='list_current_projects' -- see CURP-005.

### AGG-010

- **Query / Request:** `What are all the previous projects?`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** aggregation_type='list_previous_projects' -- see PREVP-005.

### AGG-011

- **Query / Request:** `Show current project employee counts`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** aggregation_type='current_project_employee_counts'.

### AGG-012

- **Query / Request:** `Show previous project employee counts`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** aggregation_type='previous_project_employee_counts'.

### AGG-013

- **Query / Request:** `Top 20 current projects by headcount`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** aggregation_type='rank_projects', limit=20, order=desc -- explicit top-N drives the deterministic _project_ranking_limit() helper.

### AGG-014

- **Query / Request:** `Rank all previous projects`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** aggregation_type='rank_previous_projects', limit=None (default 'all' behavior when no explicit N and 'all'/no-limit ranking language used for project dimensions specifically).

### AGG-015

- **Query / Request:** `List all previous projects and their employee count`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** Collapse-guard case: if the LLM splits this into two aggregation sub-intents (list_previous_projects + rank_previous_projects/employee_counts), the router collapses them into ONE previous_project_employee_counts intent (never returned as multi_intent for this specific same-project-kind pairing).

### AGG-016

- **Query / Request:** `Show me the biggest department`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** aggregation_type='rank_departments', extremum=true ('biggest' is an extremum synonym).

### AGG-017

- **Query / Request:** `Which department has the smallest headcount?`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** aggregation_type='rank_departments', order=asc, extremum=true.

### AGG-018

- **Query / Request:** `Order departments by employee count`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** aggregation_type='rank_departments' -- explicit 'order by' is a ranking signal, NOT extremum, default limit likely applies unless 'all' is also present.

---

## Ranking

### RANK-001

- **Query / Request:** `Who has the most experience?`
- **Expected Intent:** `experience_rank`
- **Expected Behaviour:** metric='experience' (default), order=desc, limit=1 (singular 'employee' phrasing implied by 'who' + no plural -> _infer_default_rank_limit()). Verify: singular 'who' framing should still infer limit=1 unless plural context.

### RANK-002

- **Query / Request:** `Top 5 most experienced employees`
- **Expected Intent:** `experience_rank`
- **Expected Behaviour:** metric='experience', order=desc, limit=5 (explicit number wins deterministically).

### RANK-003

- **Query / Request:** `Bottom 5 least experienced employees`
- **Expected Intent:** `experience_rank`
- **Expected Behaviour:** metric='experience', order=asc, limit=5.

### RANK-004

- **Query / Request:** `Who is the most junior employee?`
- **Expected Intent:** `experience_rank`
- **Expected Behaviour:** order=asc ('junior-most' contains substring 'most' but ASC keyword pattern is checked BEFORE DESC pattern specifically to catch this), limit=1.

### RANK-005

- **Query / Request:** `Who has the most skills?`
- **Expected Intent:** `experience_rank`
- **Expected Behaviour:** metric='skill_count', order=desc -- ranked in Python (not pure Cypher) since dedup logic is required.

### RANK-006

- **Query / Request:** `Who is working on the most projects?`
- **Expected Intent:** `experience_rank`
- **Expected Behaviour:** metric='project_count', order=desc.

### RANK-007

- **Query / Request:** `Who has the highest allocation?`
- **Expected Intent:** `experience_rank`
- **Expected Behaviour:** metric='allocation', order=desc.

### RANK-008

- **Query / Request:** `Rank employees by experience in AiB & Automation`
- **Expected Intent:** `experience_rank`
- **Expected Behaviour:** filters={department:'AiB & Automation'} + metric='experience' -- filters compose with ranking.

### RANK-009

- **Query / Request:** `Top 1 most experienced employee`
- **Expected Intent:** `experience_rank`
- **Expected Behaviour:** limit=1 explicit.

### RANK-010

- **Query / Request:** `Top 20 employees by experience`
- **Expected Intent:** `experience_rank`
- **Expected Behaviour:** limit=20.

### RANK-011

- **Query / Request:** `Employees with the newest joining seniority`
- **Expected Intent:** `experience_rank`
- **Expected Behaviour:** order=asc ('newest' is an ASC keyword synonym for least experience).

### RANK-012

- **Query / Request:** `Senior-most employee in Hyderabad`
- **Expected Intent:** `experience_rank`
- **Expected Behaviour:** filters={location:'Hyderabad'}, order=desc, limit=1 ('senior-most' is a DESC keyword).

### RANK-013

- **Query / Request:** `Who has more than 10 years of experience?`
- **Expected Intent:** `experience_rank or employee_search`
- **Expected Behaviour:** Likely filters={min_experience:10} via employee_search/attribute_search rather than experience_rank (no ranking/superlative language, just a numeric threshold) -- verify actual routing.

### RANK-014

- **Query / Request:** `Rank employees by experience, ascending`
- **Expected Intent:** `experience_rank`
- **Expected Behaviour:** order=asc (explicit 'ascending' keyword).

### RANK-015

- **Query / Request:** `Employees sorted alphabetically`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** Explicitly NOT experience_rank (no rankable metric) -- routes to employee_search, all_employees=true. (Duplicate of ES-016, included here to test ranking-section boundary awareness.)

---

## Count Queries

### CNT-001

- **Query / Request:** `How many employees are there in total?`
- **Expected Intent:** `count_query`
- **Expected Behaviour:** filters={}, all_employees likely true, count=N (total headcount).

### CNT-002

- **Query / Request:** `How many employees work in AiB & Automation?`
- **Expected Intent:** `count_query`
- **Expected Behaviour:** filters={department:'AiB & Automation'}, count=N.

### CNT-003

- **Query / Request:** `How many employees know Python?`
- **Expected Intent:** `count_query`
- **Expected Behaviour:** filters={skill:'Python'}, count=N.

### CNT-004

- **Query / Request:** `How many employees are on Bench?`
- **Expected Intent:** `count_query`
- **Expected Behaviour:** filters={project:'Bench'}, count=N.

### CNT-005

- **Query / Request:** `How many employees report to Anil Kumar Reddy Aduri?`
- **Expected Intent:** `count_query`
- **Expected Behaviour:** filters={manager:'Anil Kumar Reddy Aduri'}, count=N.

### CNT-006

- **Query / Request:** `How many employees are in Hyderabad and know React?`
- **Expected Intent:** `count_query`
- **Expected Behaviour:** filters={location:'Hyderabad', skill:'React'}, count=N -- multi-filter AND count.

### CNT-007

- **Query / Request:** `How many departments are there?`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** Likely aggregation (count_by dimension) rather than count_query, since 'departments' is the counted entity type, not employees -- verify actual routing (count_query counts EMPLOYEES matching filters, not distinct dimension values).

### CNT-008

- **Query / Request:** `How many projects have employees who know Python?`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** aggregation_type='count_projects_by_skill' -- distinguish from CNT-003 (which counts employees, not projects).

### CNT-009

- **Query / Request:** `Count of employees in Hyderabad`
- **Expected Intent:** `count_query`
- **Expected Behaviour:** filters={location:'Hyderabad'}, count=N (imperative 'count of X' phrasing, not a 'how many' question).

### CNT-010

- **Query / Request:** `How many employees have no current project?`
- **Expected Intent:** `count_query`
- **Expected Behaviour:** filters={max_project_count:0}, count=N.

---

## Comparison

### CMP-001

- **Query / Request:** `Compare Chandana J and Ora Vaibhav`
- **Expected Intent:** `comparison`
- **Expected Behaviour:** subject_type='employee', aspect='full' (default), subjects=['Chandana J','Ora Vaibhav'], data=[full side-by-side profile per employee].

### CMP-002

- **Query / Request:** `Compare the allocation of Chandana J and Ora Vaibhav`
- **Expected Intent:** `comparison`
- **Expected Behaviour:** aspect='allocation' -- narrowed comparison.

### CMP-003

- **Query / Request:** `Compare the projects of Chandana J and Ora Vaibhav`
- **Expected Intent:** `comparison`
- **Expected Behaviour:** aspect='project'.

### CMP-004

- **Query / Request:** `Compare the skills of Chandana J and Ora Vaibhav`
- **Expected Intent:** `comparison`
- **Expected Behaviour:** aspect='skills'.

### CMP-005

- **Query / Request:** `Compare the experience of Chandana J and Ora Vaibhav`
- **Expected Intent:** `comparison`
- **Expected Behaviour:** aspect='experience'.

### CMP-006

- **Query / Request:** `Compare the departments of Chandana J and Ora Vaibhav`
- **Expected Intent:** `comparison`
- **Expected Behaviour:** aspect='department'.

### CMP-007

- **Query / Request:** `Compare the managers of Chandana J and Ora Vaibhav`
- **Expected Intent:** `comparison`
- **Expected Behaviour:** aspect='manager'.

### CMP-008

- **Query / Request:** `Compare the roles of Chandana J and Ora Vaibhav`
- **Expected Intent:** `comparison`
- **Expected Behaviour:** aspect='role'.

### CMP-009

- **Query / Request:** `Compare AiB & Automation and Data & Analytics departments`
- **Expected Intent:** `comparison`
- **Expected Behaviour:** subject_type='department', subjects=['AiB & Automation','Data & Analytics'] -- headcount + top-3 role breakdown via _build_group_comparison().

### CMP-010

- **Query / Request:** `Compare Chandana J, Ora Vaibhav and P Siva Krishna`
- **Expected Intent:** `comparison`
- **Expected Behaviour:** subjects has 3 names -- validation only requires >=2, so 3-way comparison should succeed.

### CMP-011

- **Query / Request:** `Compare departments`
- **Expected Intent:** `employee_search or error`
- **Expected Behaviour:** No concrete names given -- per spec this is NOT a valid comparison (requires >=2 concrete names); expect fallback to whatever intent best fits literally, or a GraphRAG fallback, NOT a comparison intent with fabricated subjects.

### CMP-012

- **Query / Request:** `Now compare him with Alice`
- **Expected Intent:** `comparison`
- **Expected Behaviour:** Only valid mid-conversation with a prior antecedent for 'him' -- see Conversation Context flows. 'Alice' is not a known employee in this dataset; if no such employee exists, expect a 404-adjacent 'not found' handling for that subject even though the pronoun resolves fine.

---

## Graph Traversal

### TRAV-001

- **Query / Request:** `Who are Chandana J's coworkers on the same project?`
- **Expected Intent:** `graph_traversal`
- **Expected Behaviour:** traversal_type='coworkers_project', employee='Chandana J'.

### TRAV-002

- **Query / Request:** `Who works with Chandana J?`
- **Expected Intent:** `graph_traversal`
- **Expected Behaviour:** Same semantics as TRAV-001 via peer/coworker phrasing.

### TRAV-003

- **Query / Request:** `List employees working on the same project as Chandana J`
- **Expected Intent:** `graph_traversal`
- **Expected Behaviour:** traversal_type='coworkers_project'.

### TRAV-004

- **Query / Request:** `Team members of Chandana J`
- **Expected Intent:** `graph_traversal`
- **Expected Behaviour:** traversal_type='coworkers_project' -- CRITICAL disambiguation: 'team members OF <a named PERSON>' = coworker/peer framing = graph_traversal (regression-tested bug fix, TEST_PLAN.md #131). Contrast with DEP-005 ('team members IN <department>' = employee_search).

### TRAV-005

- **Query / Request:** `Who has the same manager as Chandana J?`
- **Expected Intent:** `graph_traversal`
- **Expected Behaviour:** traversal_type='same_manager', employee='Chandana J'.

### TRAV-006

- **Query / Request:** `Who shares skills with Chandana J?`
- **Expected Intent:** `graph_traversal`
- **Expected Behaviour:** traversal_type='shared_skills', employee='Chandana J'.

### TRAV-007

- **Query / Request:** `What projects do Chandana J and Ora Vaibhav work on together?`
- **Expected Intent:** `graph_traversal`
- **Expected Behaviour:** traversal_type='connecting_projects', employee='Chandana J', employee2='Ora Vaibhav' -- validation raises ValueError if employee2 is missing.

### TRAV-008

- **Query / Request:** `What connects Chandana J and Ora Vaibhav?`
- **Expected Intent:** `graph_traversal`
- **Expected Behaviour:** Same as TRAV-007 via alternate 'what connects' phrasing.

### TRAV-009

- **Query / Request:** `Show employees with similar skills to Chandana J`
- **Expected Intent:** `graphrag (not a router traversal_type)`
- **Expected Behaviour:** NOT one of the 4 _VALID_TRAVERSAL_TYPES (coworkers_project/same_manager/shared_skills/connecting_projects) in query_router.py -- this ranked skill-similarity pattern is a GraphRAG-only capability (Text2Cypher few-shot example), so via /chat this likely falls through to the GraphRAG fallback path rather than a native graph_traversal intent. Verify actual routing via /chat AND confirm it works correctly via /graphrag.

### TRAV-010

- **Query / Request:** `Who shares the most skills with Chandana J?`
- **Expected Intent:** `graphrag`
- **Expected Behaviour:** Ranked-similarity-with-cutoff pattern -- GraphRAG-only (max(shared_skill_count), ties included), not a native router intent. Test via /graphrag.

---

## Conversation Context -- Flow 1 -- Classic profile drill-down

### CTX-F1-01

- **Query / Request:** `Who is Chandana J?`
- **Expected Intent:** `employee_profile`
- **Expected Behaviour:** Context updates: employees=['Chandana J'] plus enrichment (her manager/department/location/project auto-added to context).
- **Notes:** Use a single fixed session_id for this entire flow (e.g. session_id=ctx-flow-1), issued in order.

### CTX-F1-02

- **Query / Request:** `What is her department?`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** 'her' resolves to Chandana J via last-employee pronoun rule; relationship='department'.
- **Notes:** Use a single fixed session_id for this entire flow (e.g. session_id=ctx-flow-1), issued in order.

### CTX-F1-03

- **Query / Request:** `Who is her manager?`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** 'her' still resolves to Chandana J; relationship='manager'; context now also remembers this manager as 'last manager mentioned'.
- **Notes:** Use a single fixed session_id for this entire flow (e.g. session_id=ctx-flow-1), issued in order.

### CTX-F1-04

- **Query / Request:** `Where does she work?`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** 'she' resolves to Chandana J; relationship='location'.
- **Notes:** Use a single fixed session_id for this entire flow (e.g. session_id=ctx-flow-1), issued in order.

### CTX-F1-05

- **Query / Request:** `What is her email?`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** relationship='work_email'.
- **Notes:** Use a single fixed session_id for this entire flow (e.g. session_id=ctx-flow-1), issued in order.

### CTX-F1-06

- **Query / Request:** `Now compare her with Ora Vaibhav`
- **Expected Intent:** `comparison`
- **Expected Behaviour:** 'her' resolves to Chandana J; subjects=['Chandana J','Ora Vaibhav'], aspect='full'.
- **Notes:** Use a single fixed session_id for this entire flow (e.g. session_id=ctx-flow-1), issued in order.

---

## Conversation Context -- Flow 2 -- Manager-chain pronoun

### CTX-F2-01

- **Query / Request:** `Who is Chandana J's manager?`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** Context remembers manager as last-manager-mentioned.
- **Notes:** Use a single fixed session_id for this entire flow (e.g. session_id=ctx-flow-2), issued in order.

### CTX-F2-02

- **Query / Request:** `How many report to him?`
- **Expected Intent:** `employee_search or count_query`
- **Expected Behaviour:** 'report to him' resolves against the LAST MANAGER mentioned (not last employee) -- deliberately distinct pronoun category. Verify it does NOT incorrectly resolve to Chandana J.
- **Notes:** Use a single fixed session_id for this entire flow (e.g. session_id=ctx-flow-2), issued in order.

---

## Conversation Context -- Flow 3 -- Place-like 'there' idiom

### CTX-F3-01

- **Query / Request:** `Who works on Bench?`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** Context remembers project='Bench' as last place-like mention.
- **Notes:** Use a single fixed session_id for this entire flow (e.g. session_id=ctx-flow-3), issued in order.

### CTX-F3-02

- **Query / Request:** `How many are there?`
- **Expected Intent:** `count_query`
- **Expected Behaviour:** 'there' idiom resolves against the last place-like mention (project > department > location precedence) -> effectively 'how many are on Bench?'.
- **Notes:** Use a single fixed session_id for this entire flow (e.g. session_id=ctx-flow-3), issued in order.

---

## Conversation Context -- Flow 4 -- Bare attribute continuation

### CTX-F4-01

- **Query / Request:** `Who is P Siva Krishna?`
- **Expected Intent:** `employee_profile`
- **Expected Behaviour:** Establishes P Siva Krishna as last employee.
- **Notes:** Use a single fixed session_id for this entire flow (e.g. session_id=ctx-flow-4), issued in order.

### CTX-F4-02

- **Query / Request:** `Show allocations.`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** Bare attribute-continuation phrase resolved via exact-phrase dict lookup (Step 0) to 'What is P Siva Krishna's allocation?' with NO explicit subject in the raw text.
- **Notes:** Use a single fixed session_id for this entire flow (e.g. session_id=ctx-flow-4), issued in order.

---

## Conversation Context -- Flow 5 -- Local antecedent guard (should NOT use prior context)

### CTX-F5-01

- **Query / Request:** `Who is Chandana J?`
- **Expected Intent:** `employee_profile`
- **Expected Behaviour:** Establishes Chandana J as last employee.
- **Notes:** Use a single fixed session_id for this entire flow (e.g. session_id=ctx-flow-5), issued in order.

### CTX-F5-02

- **Query / Request:** `Shivani Mahapatra's manager and all her projects?`
- **Expected Intent:** `multi_intent or employee_relationship`
- **Expected Behaviour:** 'her' here has a LOCAL antecedent (Shivani Mahapatra, a 2+ capitalized-word proper name earlier in the SAME question) -- must resolve to Shivani Mahapatra, NOT Chandana J from prior turns. This is the _LOCAL_ANTECEDENT_PATTERN guard.
- **Notes:** Use a single fixed session_id for this entire flow (e.g. session_id=ctx-flow-5), issued in order.

---

## Conversation Context -- Flow 6 -- Ambiguous reference short-circuit

### CTX-F6-01

- **Query / Request:** `Compare Chandana J and Ora Vaibhav`
- **Expected Intent:** `comparison`
- **Expected Behaviour:** Both become context antecedents in the same turn's employees list (length 2).
- **Notes:** Use a single fixed session_id for this entire flow (e.g. session_id=ctx-flow-6), issued in order.

### CTX-F6-02

- **Query / Request:** `What is her department?`
- **Expected Intent:** `clarification_needed`
- **Expected Behaviour:** 'her' now has 2 equally-recent candidates in the last qualifying turn -> ambiguous=True short-circuit BEFORE reaching NLU. Response: {success:false, intent:'clarification_needed', candidates:[...]} on /chat; on /graphrag: {success:true, answer:<clarification text>} (asymmetric success flag -- verify both endpoints).
- **Notes:** Use a single fixed session_id for this entire flow (e.g. session_id=ctx-flow-6), issued in order.

---

## Pronoun Resolution

### PRON-001

- **Query / Request:** `What is her department?`
- **Expected Intent:** `graphrag (fallback)`
- **Expected Behaviour:** COLD START, no prior turn in this session: resolve_references() is a no-op (ctx.is_empty()); the bare pronoun 'her' reaches NLU, _reject_unresolved_pronouns() raises ValueError; /chat catches this and delegates to GraphRAG rather than a raw 422 -- expect intent='graphrag' in the response, answer likely stating it cannot determine who 'her' refers to.

### PRON-002

- **Query / Request:** `Who reports to him?`
- **Expected Intent:** `graphrag (fallback)`
- **Expected Behaviour:** Same cold-start pattern as PRON-001 for 'him'.

### PRON-003

- **Query / Request:** `What is their allocation?`
- **Expected Intent:** `graphrag (fallback)`
- **Expected Behaviour:** Cold-start 'their' with no antecedent.

### PRON-004

- **Query / Request:** `What is his role?`
- **Expected Intent:** `employee_relationship (after context)`
- **Expected Behaviour:** Run this ONLY after a prior turn in the same session establishes a male-referenced employee as last-mentioned; verify 'his' -> '<name>'s' possessive substitution.

### PRON-005

- **Query / Request:** `How many report to them?`
- **Expected Intent:** `graphrag (fallback) or employee_search`
- **Expected Behaviour:** Cold-start 'them' -- verify same fallback pattern as PRON-001 applies to 'report(s) to them' phrasing too (not just him/her).

### PRON-006

- **Query / Request:** `What is that employee's department?`
- **Expected Intent:** `graphrag (fallback) / employee_relationship (with context)`
- **Expected Behaviour:** 'that employee' demonstrative resolves to last employee if context exists, else same cold-start fallback as PRON-001.

### PRON-007

- **Query / Request:** `What is that manager's team?`
- **Expected Intent:** `graphrag (fallback) / employee_search (with context)`
- **Expected Behaviour:** 'that manager' demonstrative resolves to last manager mentioned if any.

### PRON-008

- **Query / Request:** `What is that project's headcount?`
- **Expected Intent:** `graphrag (fallback) / count_query (with context)`
- **Expected Behaviour:** 'that project' demonstrative resolves to last project mentioned if any.

### PRON-009

- **Query / Request:** `There, who works there?`
- **Expected Intent:** `graphrag (fallback) / employee_search (with context)`
- **Expected Behaviour:** 'there' resolved to 'at <project>' or 'in <department/location>' depending on last place-like mention.

### PRON-010

- **Query / Request:** `Show her allocations.`
- **Expected Intent:** `graphrag (fallback) / employee_relationship (with context)`
- **Expected Behaviour:** Combination of a possessive pronoun AND a bare attribute continuation phrase in one question.

---

## Session Context

### SESS-001

- **Query / Request:** `Turn 1 (session_id=sess-A): Who is Chandana J?  ->  Turn 2 (session_id=sess-B): What is her department?`
- **Expected Intent:** `graphrag (fallback) on turn 2`
- **Expected Behaviour:** Different session_id on turn 2 means a brand-new, empty ConversationContext -- 'her' has NO antecedent in sess-B even though sess-A just discussed Chandana J. Must behave identically to a pure cold start (see PRON-001), NOT leak context across sessions.

### SESS-002

- **Query / Request:** `Turn 1 (session_id=sess-C): Who is Chandana J?  ->  POST /context/reset?session_id=sess-C  ->  Turn 2 (session_id=sess-C): What is her department?`
- **Expected Intent:** `graphrag (fallback) on turn 2`
- **Expected Behaviour:** Explicit reset pops sess-C's context entirely; the next .get() creates a fresh empty context -- turn 2's 'her' must be unresolved despite sharing the same session_id as turn 1.

### SESS-003

- **Query / Request:** `POST /context/reset?session_id=nonexistent-session-xyz`
- **Expected Intent:** `N/A (direct REST endpoint)`
- **Expected Behaviour:** 200 OK regardless -- reset uses dict.pop(session_id, None), so resetting a session that was never created must NOT error.

### SESS-004

- **Query / Request:** `Turn 1 (session_id=default, omitted): Who is Chandana J?  ->  Turn 2 (session_id=default, omitted): What is her department?`
- **Expected Intent:** `employee_relationship on turn 2`
- **Expected Behaviour:** Omitting session_id on both calls implicitly reuses the shared 'default' session -- context DOES carry over turn-to-turn when session_id is simply never specified.

### SESS-005

- **Query / Request:** `Shared context across endpoints: Turn 1 on /chat (session_id=sess-D): Who is Chandana J?  ->  Turn 2 on /graphrag (session_id=sess-D): What projects is she working on?`
- **Expected Intent:** `graphrag with rewritten question`
- **Expected Behaviour:** /chat and /graphrag share the SAME process-wide context_manager singleton -- a session started on /chat must be visible to /graphrag under the same session_id; the internal rewritten question should read 'What projects is Chandana J working on?'.

### SESS-006

- **Query / Request:** `Idle timeout: establish context, wait > 30 minutes (or verify via code reading only, not live wait, per TTL=_SESSION_TTL_SECONDS=1800), then reuse the same session_id with a pronoun.`
- **Expected Intent:** `graphrag (fallback)`
- **Expected Behaviour:** TTL is enforced lazily on next .get() access, not via background sweep -- after 30+ minutes idle, the session is dropped and recreated fresh; a pronoun sent after expiry must behave as cold-start. NOTE: this test requires either an actual 30-min wait or code-level verification only -- mark as long-running/optional in execution.

### SESS-007

- **Query / Request:** `9th turn in one session (session_id=sess-E) referencing the entity established in turn 1`
- **Expected Intent:** `graphrag (fallback) likely`
- **Expected Behaviour:** The rolling context window is deque(maxlen=8) -- turn 9 silently evicts turn 1's data. If turn 1 established the only mention of an entity and turns 2-9 never re-mention it, by turn 9 (which is itself being appended) turn 1 may already be evicted; a pronoun expecting turn-1's entity may then fail to resolve. Construct 9 sequential turns and verify eviction behavior at turn 9/10.

---

## GraphRAG

### GRAG-001

- **Query / Request:** `Who works in AiB & Automation?`
- **Expected Intent:** `graphrag`
- **Expected Behaviour:** 200 OK. {success:true, question:..., answer:<plain sentence + dash-bulleted names>}. Exercises the department few-shot example directly.

### GRAG-002

- **Query / Request:** `What is Chandana J's role?`
- **Expected Intent:** `graphrag`
- **Expected Behaviour:** Plain-property few-shot example -- single conversational sentence answer, no bullets (single record).

### GRAG-003

- **Query / Request:** `who is chandana j's manager`
- **Expected Intent:** `graphrag`
- **Expected Behaviour:** Lowercase, no punctuation -- grammar/lowercase tolerance few-shot example.

### GRAG-004

- **Query / Request:** `Who reports to Anil Kumar Reddy Aduri?`
- **Expected Intent:** `graphrag`
- **Expected Behaviour:** Reverse-direction manager lookup.

### GRAG-005

- **Query / Request:** `what skills does ora vaibhav have`
- **Expected Intent:** `graphrag`
- **Expected Behaviour:** Full skill profile -- answer should have headed sections (Primary/Secondary/Trained Skills), empty/NA-only categories skipped.

### GRAG-006

- **Query / Request:** `Who knows Python and React?`
- **Expected Intent:** `graphrag`
- **Expected Behaviour:** Two-skill AND via Cypher, not the router's skill_comparison -- verify GraphRAG path independently produces the correct intersection.

### GRAG-007

- **Query / Request:** `Who knows Java or Spring but not Hibernate?`
- **Expected Intent:** `graphrag`
- **Expected Behaviour:** OR-group + NOT combination few-shot example.

### GRAG-008

- **Query / Request:** `Who has Python, SQL, and JavaScript?`
- **Expected Intent:** `graphrag`
- **Expected Behaviour:** Three-skill AND.

### GRAG-009

- **Query / Request:** `Who works in AiB & Automation and knows Python?`
- **Expected Intent:** `graphrag`
- **Expected Behaviour:** Department+Skill combo.

### GRAG-010

- **Query / Request:** `Find Hyderabad employees with Python or Generative AI`
- **Expected Intent:** `graphrag`
- **Expected Behaviour:** Location+Skill-OR combo.

### GRAG-011

- **Query / Request:** `Which employees are in Hyderabad?`
- **Expected Intent:** `graphrag`
- **Expected Behaviour:** Location alone (LOCATED_IN).

### GRAG-012

- **Query / Request:** `Who works on Bench?`
- **Expected Intent:** `graphrag`
- **Expected Behaviour:** Current project / Bench lookup -- CONTAINS 'bench' match, would also match hypothetical future names like 'Internal Bench Pool' or 'Bench-India' if such a value existed live.

### GRAG-013

- **Query / Request:** `What previous projects has Chandana J worked on?`
- **Expected Intent:** `graphrag`
- **Expected Behaviour:** Previous project lookup.

### GRAG-014

- **Query / Request:** `Which employees previously worked on FAB AIDA?`
- **Expected Intent:** `graphrag`
- **Expected Behaviour:** Reverse-direction previous-project lookup.

### GRAG-015

- **Query / Request:** `Tell me about Chandana J`
- **Expected Intent:** `graphrag`
- **Expected Behaviour:** Full profile via multi-relationship OPTIONAL MATCH.

### GRAG-016

- **Query / Request:** `How many employees know Python?`
- **Expected Intent:** `graphrag`
- **Expected Behaviour:** COUNT(DISTINCT e) by skill.

### GRAG-017

- **Query / Request:** `What is Chandana J's work email?`
- **Expected Intent:** `graphrag`
- **Expected Behaviour:** Always maps to Employee.Work Email (never .Email) in the GraphRAG Cypher path.

### GRAG-018

- **Query / Request:** `Who is P Siva Krishna's PM?`
- **Expected Intent:** `graphrag`
- **Expected Behaviour:** PM lookup, reads r.PM off WORKS_ON.

### GRAG-019

- **Query / Request:** `Show PMs on Bench`
- **Expected Intent:** `graphrag`
- **Expected Behaviour:** PM lookup by project.

### GRAG-020

- **Query / Request:** `Who is Unallocated?`
- **Expected Intent:** `graphrag`
- **Expected Behaviour:** Allocation-status-only query -- numeric threshold parsed via toInteger(replace(...,'%','')).

### GRAG-021

- **Query / Request:** `Which employees have allocation greater than 75%?`
- **Expected Intent:** `graphrag`
- **Expected Behaviour:** Numeric allocation threshold example.

### GRAG-022

- **Query / Request:** `List employees working on the same project as Chandana J`
- **Expected Intent:** `graphrag`
- **Expected Behaviour:** Coworkers-on-same-project self-join.

### GRAG-023

- **Query / Request:** `Which employees under Anil Kumar Reddy Aduri know Python?`
- **Expected Intent:** `graphrag`
- **Expected Behaviour:** Manager+Skill combo.

### GRAG-024

- **Query / Request:** `Show employees with similar skills to Chandana J`
- **Expected Intent:** `graphrag`
- **Expected Behaviour:** Ranked skill-similarity family (GraphRAG-only capability, not a router traversal_type) -- ORDER BY shared_skill_count DESC.

### GRAG-025

- **Query / Request:** `Who shares the most skills with Chandana J?`
- **Expected Intent:** `graphrag`
- **Expected Behaviour:** Narrowed to max(shared_skill_count) with ties included.

### GRAG-026

- **Query / Request:** `Who has at least 3 skills in common with Chandana J?`
- **Expected Intent:** `graphrag`
- **Expected Behaviour:** Explicit WHERE shared_skill_count >= 3 cutoff.

### GRAG-027

- **Query / Request:** `Find Software Engineers with Generative AI skills`
- **Expected Intent:** `graphrag`
- **Expected Behaviour:** Job Title+Skill combo (exact equality on Job Title).

### GRAG-028

- **Query / Request:** `Who in Hyderabad reports to Anil Kumar Reddy Aduri?`
- **Expected Intent:** `graphrag`
- **Expected Behaviour:** 3-hop multi-way combo: Location+Manager.

### GRAG-029

- **Query / Request:** `Who in AiB & Automation has worked on project FAB AIDA?`
- **Expected Intent:** `graphrag`
- **Expected Behaviour:** 3-hop multi-way combo: Department+WorkedOn.

### GRAG-030

- **Query / Request:** `What is Chandana J's bench start date?`
- **Expected Intent:** `graphrag`
- **Expected Behaviour:** Negative example -- this property doesn't exist; expect a literal 'note' explaining unavailability surfaced verbatim, NOT a fabricated date and NOT a query against PreviousProject.Start Date.

### GRAG-031

- **Query / Request:** `Tell me about Chandana`
- **Expected Intent:** `graphrag`
- **Expected Behaviour:** Partial/first-name-only CONTAINS fallback, full profile.

### GRAG-032

- **Query / Request:** `Who is Shivani manager`
- **Expected Intent:** `graphrag`
- **Expected Behaviour:** Partial name + manager, ungrammatical phrasing (missing possessive 's).

### GRAG-033

- **Query / Request:** `whos reporting manager of siva`
- **Expected Intent:** `graphrag`
- **Expected Behaviour:** Lowercase + grammar-tolerant + partial name (word-order-inverted) -- stress test for the CONTAINS fallback and synonym mapping together.

### GRAG-034

- **Query / Request:** ``
- **Expected Intent:** `N/A - empty question`
- **Expected Behaviour:** Empty query -> graphrag_service.ask_graphrag() returns 'Please ask a non-empty question.' WITHOUT an LLM call. NOTE: /graphrag endpoint itself enforces Query(min_length=1) via FastAPI/Pydantic, so a truly empty string will 422 BEFORE reaching ask_graphrag() -- verify which layer actually intercepts this (endpoint validation vs. service-level guard) since both exist.

### GRAG-035

- **Query / Request:** `asdkfjaslkdfj random gibberish not related to anything`
- **Expected Intent:** `graphrag`
- **Expected Behaviour:** Off-schema/nonsensical question -- no dedicated handling beyond the system instruction to 'say so plainly instead of guessing'; verify the answer does not hallucinate an employee or fact.

---

## Multi-hop Queries

### MHOP-001

- **Query / Request:** `Find employees who report to the manager of Chandana J`
- **Expected Intent:** `graph_traversal or multi_intent`
- **Expected Behaviour:** Requires resolving Chandana J's manager first, then all direct reports of that manager (effectively 'same_manager' traversal from Chandana J's perspective) -- verify whether this routes to traversal_type='same_manager' or needs a two-step multi_intent breakdown.

### MHOP-002

- **Query / Request:** `Find employees in the same department as Chandana J`
- **Expected Intent:** `employee_search (2-step) or graph_traversal`
- **Expected Behaviour:** No native 'same_department' traversal_type exists in _VALID_TRAVERSAL_TYPES (only coworkers_project/same_manager/shared_skills/connecting_projects) -- verify actual behavior: likely requires the client/LLM to resolve her department first then filter, or falls to GraphRAG.

### MHOP-003

- **Query / Request:** `Find employees with the same current project as Chandana J`
- **Expected Intent:** `graph_traversal`
- **Expected Behaviour:** traversal_type='coworkers_project' -- directly supported, see TRAV-001/TRAV-003.

### MHOP-004

- **Query / Request:** `Find employees with the same previous project as Chandana J`
- **Expected Intent:** `NOT SUPPORTED as a native traversal`
- **Expected Behaviour:** IMPORTANT GAP identified in code analysis: neo4j_service.py has NO find_employees_same_previous_project peer-traversal method -- only 'who worked on named project X' lookup exists (get_employees_by_previous_project), not 'find peers who share MY previous project'. Expect this to fail natively via /chat (likely falls to GraphRAG fallback) -- explicitly verify whether GraphRAG's Text2Cypher can still answer it ad hoc even without a dedicated method.

### MHOP-005

- **Query / Request:** `Who in AiB & Automation knows React, works on Bench and is in Hyderabad?`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** 4-dimension AND (department+skill+project+location) -- confirmed supported composable filter chain per TEST_PLAN.md item #85 (already regression-tested live).

### MHOP-006

- **Query / Request:** `React developers in AiB & Automation under Anil Kumar Reddy Aduri on Bench`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** department+skill+manager+project 4-way combo, different phrasing structure (adjective-style 'React developers' -> skill filter, not role filter).

### MHOP-007

- **Query / Request:** `Who in AiB & Automation reports to Anil Kumar Reddy Aduri?`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** Department+Manager combo.

### MHOP-008

- **Query / Request:** `Who in Hyderabad has worked on FAB AIDA and knows Python?`
- **Expected Intent:** `employee_search or graphrag`
- **Expected Behaviour:** 3-way combo: Location+WorkedOn(previous_project)+Skill -- one of the confirmed GraphRAG multi-hop few-shot patterns; verify router (/chat) handles it with the same correctness as /graphrag.

### MHOP-009

- **Query / Request:** `What connects Chandana J and Ora Vaibhav?`
- **Expected Intent:** `graph_traversal`
- **Expected Behaviour:** traversal_type='connecting_projects' -- see TRAV-008.

### MHOP-010

- **Query / Request:** `Who else reports to Chandana J's manager?`
- **Expected Intent:** `multi_intent or graph_traversal`
- **Expected Behaviour:** 2-hop: Chandana J -> her manager -> that manager's other reports (excluding Chandana J). Verify actual routing/exclusion behavior.

### MHOP-011

- **Query / Request:** `Find employees who work with Chandana J and also know React`
- **Expected Intent:** `graph_traversal or multi_intent`
- **Expected Behaviour:** Combines coworkers_project traversal with an additional skill filter on the result set -- verify whether this is supported as a single intent or requires multiple turns.

### MHOP-012

- **Query / Request:** `Who in AiB & Automation knows Python and React but not Angular?`
- **Expected Intent:** `skill_comparison`
- **Expected Behaviour:** Department filter + skill AND + skill NOT, combined -- regression-tested live per TEST_PLAN.md #161 (complex OR/AND/NOT inside multi-hop filter combination).

### MHOP-013

- **Query / Request:** `Who works in AiB & Automation and knows React or Python?`
- **Expected Intent:** `employee_search or skill_comparison`
- **Expected Behaviour:** Complex OR inside multi-hop (department AND (skillA OR skillB)) -- per TEST_PLAN.md #165, confirmed regression-tested live; verify exact filter shape used.

### MHOP-014

- **Query / Request:** `Show employees with similar skills to Chandana J who are also in Hyderabad`
- **Expected Intent:** `graphrag (likely)`
- **Expected Behaviour:** Combines the GraphRAG-only ranked-similarity pattern with an additional location constraint -- not a native router capability; verify via /graphrag only.

### MHOP-015

- **Query / Request:** `Which employees under Anil Kumar Reddy Aduri know Python?`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** Manager+Skill combo (2 phrasings exist in GraphRAG examples; verify router /chat handles the equivalent 'who reports to Anil Kumar Reddy Aduri and knows Python?' identically).

---

## Multi-intent Queries

### MINT-001

- **Query / Request:** `Who is Chandana J and who is her manager?`
- **Expected Intent:** `multi_intent`
- **Expected Behaviour:** intents=[employee_profile(Chandana J), employee_relationship(Chandana J, manager)] -- 2 distinct sub-intents, each independently validated; each result appears in results[].

### MINT-002

- **Query / Request:** `Show Chandana J's profile and her current project`
- **Expected Intent:** `multi_intent`
- **Expected Behaviour:** intents=[employee_profile, employee_relationship(project)].

### MINT-003

- **Query / Request:** `Show all previous projects and the employee count`
- **Expected Intent:** `aggregation (collapsed, NOT multi_intent)`
- **Expected Behaviour:** IMPORTANT: per the collapse guard, if the LLM splits this into list_previous_projects + rank_previous_projects/employee_counts (same project-kind), the router collapses to a SINGLE previous_project_employee_counts aggregation intent -- must NOT surface as multi_intent for this specific phrasing.

### MINT-004

- **Query / Request:** `Top 5 current projects and employees in Bench`
- **Expected Intent:** `multi_intent`
- **Expected Behaviour:** intents=[aggregation(rank_projects, limit=5), employee_search(filters={project:'Bench'})] -- genuinely MIXED sub-intent types (aggregation + search) must NOT be collapsed (collapse guard only applies to same-kind project aggregations).

### MINT-005

- **Query / Request:** `Who reports to Anil Kumar Reddy Aduri and what are their skills?`
- **Expected Intent:** `multi_intent or employee_search+attribute overlay`
- **Expected Behaviour:** Verify whether this becomes multi_intent[employee_search, attribute_search] or a single employee_search with an attribute add-on -- report actual shape.

### MINT-006

- **Query / Request:** `What is Chandana J's department and who is her manager?`
- **Expected Intent:** `multi_intent`
- **Expected Behaviour:** intents=[employee_relationship(department), employee_relationship(manager)] for the same employee.

### MINT-007

- **Query / Request:** `How many employees are in AiB & Automation and who is the department's most senior employee?`
- **Expected Intent:** `multi_intent`
- **Expected Behaviour:** intents=[count_query, experience_rank] -- mixed count + ranking for the same department filter.

### MINT-008

- **Query / Request:** `Which department has the most employees and which skill is most common?`
- **Expected Intent:** `multi_intent`
- **Expected Behaviour:** intents=[aggregation(rank_departments, extremum), aggregation(rank_skills, extremum)] -- two independent aggregation dimensions, must NOT be collapsed (different dimension kinds).

### MINT-009

- **Query / Request:** `Compare Chandana J and Ora Vaibhav and tell me who has more experience`
- **Expected Intent:** `multi_intent or comparison(aspect=experience)`
- **Expected Behaviour:** Verify whether this resolves as a single comparison(aspect='experience') or splits into comparison + experience_rank sub-intents.

### MINT-010

- **Query / Request:** `Who is P Siva Krishna, what is his role, and what is his email?`
- **Expected Intent:** `multi_intent`
- **Expected Behaviour:** 3 sub-intents: employee_profile + employee_relationship(role) + employee_relationship(work_email) -- verify all 3 survive validation and appear in results[].

### MINT-011

- **Query / Request:** `List all current projects and all previous projects`
- **Expected Intent:** `multi_intent`
- **Expected Behaviour:** intents=[aggregation(list_current_projects), aggregation(list_previous_projects)] -- different project KINDS (current vs previous), must NOT be collapsed together (collapse guard only applies within the SAME kind).

### MINT-012

- **Query / Request:** `One sub-intent invalid: Show Zzz-Fake-Employee's profile and Chandana J's manager`
- **Expected Intent:** `multi_intent (partial failure)`
- **Expected Behaviour:** If one sub-intent fails validation/resolution (fake employee not found) while the other succeeds, expect the FAILING sub-result to carry an inline {'intent':..., 'error':...} while Chandana J's manager sub-result still returns normally -- overall request still 200 OK, never fails wholesale for one bad sub-intent.

---

## Error Handling

### ERR-001

- **Query / Request:** `Who is Xyzabc Notarealperson?`
- **Expected Intent:** `employee_profile`
- **Expected Behaviour:** 404 Not Found. detail = fuzzy-match hint if any candidate scores acceptably close, else "Employee 'Xyzabc Notarealperson' not found".

### ERR-002

- **Query / Request:** `GET /chat?question=ab`
- **Expected Intent:** `N/A -- FastAPI validation`
- **Expected Behaviour:** 422 Unprocessable Entity -- question fails min_length=3 Pydantic constraint before any app code runs.

### ERR-003

- **Query / Request:** `GET /graphrag?question=`
- **Expected Intent:** `N/A -- FastAPI validation`
- **Expected Behaviour:** 422 Unprocessable Entity -- empty question fails min_length=1 on /graphrag (stricter than needed to trigger the internal 'Please ask a non-empty question.' guard, which is effectively unreachable via HTTP given this validation).

### ERR-004

- **Query / Request:** `What role did Chandana J have on Nonexistent Project Z?`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** 200 OK but project_matched=False in underlying data -- answer states the project isn't among her previous projects; must NOT silently substitute Job Title or 404.

### ERR-005

- **Query / Request:** `GET /rank/nonexistent_dimension`
- **Expected Intent:** `N/A -- direct REST endpoint`
- **Expected Behaviour:** 422 Unprocessable Entity -- db.rank_dimension raises ValueError for unknown dimension, re-raised as HTTPException(422).

### ERR-006

- **Query / Request:** `GET /rank/department?limit=0`
- **Expected Intent:** `N/A -- direct REST endpoint`
- **Expected Behaviour:** 422 Unprocessable Entity -- FastAPI's own Query(ge=1, le=50) constraint rejects limit=0 automatically (not custom app logic).

### ERR-007

- **Query / Request:** `GET /rank/department?limit=51`
- **Expected Intent:** `N/A -- direct REST endpoint`
- **Expected Behaviour:** 422 Unprocessable Entity -- exceeds le=50 constraint.

### ERR-008

- **Query / Request:** `What projects do Chandana J and Zzz-Fake-Person work on together?`
- **Expected Intent:** `graph_traversal`
- **Expected Behaviour:** traversal_type='connecting_projects' with one valid + one invalid employee2 -- verify actual error behavior: likely 404 'Employee(s) not found' since employee2 doesn't resolve, OR an empty connecting-projects result if the invalid name is silently treated as no-match.

### ERR-009

- **Query / Request:** `Compare Chandana J and Zzz-Fake-Person`
- **Expected Intent:** `comparison`
- **Expected Behaviour:** One of two subjects doesn't resolve -- verify whether 'missing' field in the comparison response lists the unresolved subject while 'data' still contains Chandana J's side, or whether the whole request 404s.

### ERR-010

- **Query / Request:** `A completely nonsensical question with no relation to any employee, project, or department whatsoever, just random words strung together for testing purposes only zzz qqq xkcd`
- **Expected Intent:** `graphrag (fallback)`
- **Expected Behaviour:** NLU likely raises ValueError (no recognizable intent) -> /chat delegates to GraphRAG -> intent='graphrag', answer should state it cannot find relevant information, NOT crash or 500.

### ERR-011

- **Query / Request:** `GET /department/Zzz-Nonexistent-Department`
- **Expected Intent:** `N/A -- direct REST endpoint`
- **Expected Behaviour:** 200 OK (NOT 404) -- {department:'Zzz-Nonexistent-Department', employees:[]}. Direct dimension-lookup endpoints return empty lists rather than 404 for unknown values.

### ERR-012

- **Query / Request:** `What role did Chandana J have on FAB AIDA? (simulate Azure OpenAI outage)`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** If the underlying Azure OpenAI call fails (503 from llm_service.py): /chat's employee_profile/relationship-adjacent paths surface HTTPException(503, 'AI service is temporarily unavailable') to the client; /graphrag would instead convert the same failure into a 500 JSONResponse via its outer catch-all. This is an infra-fault-injection test -- exercise only if a controlled way to simulate the outage is available; otherwise mark as untestable in this environment and note it.

### ERR-013

- **Query / Request:** `Show me team members of AiB & Automation who also report to a fake nonexistent manager XyzManager123`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** filters={department:'AiB & Automation', manager:'XyzManager123'} -- unresolved filter VALUE (as opposed to an unresolved employee NAME) should NOT 404; expect count=0 with a friendly empty-result message, consistent with DEP-004/LOC-002 zero-result handling.

---

## Boundary Cases

### BND-001

- **Query / Request:** `GET /chat?question=abc`
- **Expected Intent:** `N/A`
- **Expected Behaviour:** 200/expected -- exactly 3 characters, the minimum allowed length; must NOT 422.

### BND-002

- **Query / Request:** `GET /chat?question=ab`
- **Expected Intent:** `N/A`
- **Expected Behaviour:** 422 -- exactly 2 characters, one below the minimum; must fail validation.

### BND-003

- **Query / Request:** `A 500-character-exactly question padded with repeated relevant words about Chandana J's department manager project skills experience allocation location role email previous projects current projects work email allocation percentage total experience internal experience client project number reporting manager job title designation position...`
- **Expected Intent:** `varies`
- **Expected Behaviour:** Exactly at the max_length=500 boundary for /chat -- must succeed (not 422). Construct the literal string to be precisely 500 chars before running.

### BND-004

- **Query / Request:** `A 501-character question (one character over the /chat limit)`
- **Expected Intent:** `N/A`
- **Expected Behaviour:** 422 -- exceeds max_length=500.

### BND-005

- **Query / Request:** `GET /rank/department?limit=1`
- **Expected Intent:** `N/A`
- **Expected Behaviour:** 200 -- exactly at the lower Query bound (ge=1).

### BND-006

- **Query / Request:** `GET /rank/department?limit=50`
- **Expected Intent:** `N/A`
- **Expected Behaviour:** 200 -- exactly at the upper Query bound (le=50).

### BND-007

- **Query / Request:** `Top 0 departments by employee count`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** Semantically odd 'top 0' phrasing -- verify whether limit=0 is passed through literally (returning zero rankings) or is coerced/rejected somewhere in the pipeline.

### BND-008

- **Query / Request:** `Top 9999 current projects by headcount`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** Enormous explicit N -- limit should just pass through to Cypher's LIMIT clause (no server-side cap observed in the analysis); verify no timeout/performance issue and that the result set is simply every current project (bounded naturally by data size).

### BND-009

- **Query / Request:** `Who knows ?`
- **Expected Intent:** `employee_search or graphrag fallback`
- **Expected Behaviour:** Skill filter value effectively empty/whitespace after 'knows' -- verify the router doesn't crash on an empty extracted filter value; likely falls to GraphRAG or returns a clarification-style response.

### BND-010

- **Query / Request:** `Employees with exactly 0 skills`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** filters={min_skill_count:0, max_skill_count:0} -- boundary of the relationship-count filter family; verify 0 is handled distinctly from 'no filter provided'.

### BND-011

- **Query / Request:** `Employees with allocation exactly 100%`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** filters={min_allocation:100, max_allocation:100} -- upper boundary of percentage range.

### BND-012

- **Query / Request:** `Employees with allocation exactly 0%`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** filters={min_allocation:0, max_allocation:0} -- lower boundary; distinguish from max_project_count:0 ('no project') semantics -- 0% allocation with a project assigned is a different case worth confirming.

---

## Project Name Matching

### PNM-001

- **Query / Request:** `Who works on Bench?`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** Exact-lowercased CONTAINS 'bench' match against Current Project.

### PNM-002

- **Query / Request:** `Who works on bench?`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** Lowercase input -- case-insensitivity confirmed (toLower on both sides).

### PNM-003

- **Query / Request:** `Who works on BENCH?`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** All-uppercase input -- same case-insensitivity guarantee.

### PNM-004

- **Query / Request:** `Who works on Benc?`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** Truncated/misspelled project name -- verify fuzzy/partial matching behavior for PROJECT names specifically (EntityResolver.resolve_filter_value covers department/location/manager/role/project via bidirectional CONTAINS + first-token match, but explicitly passes skill/previous_project through unchanged -- confirm 'project' is in the resolved set and behaves as documented).

### PNM-005

- **Query / Request:** `Who works on Fab Aida?`
- **Expected Intent:** `employee_search or GraphRAG`
- **Expected Behaviour:** Different casing of a real previous-project name (FAB AIDA) supplied as a CURRENT project filter -- verify whether this correctly resolves as previous_project via context, or is misrouted since 'Fab Aida' as typed doesn't literally say 'previously'.

### PNM-006

- **Query / Request:** `Who is part of the Bench-India project?`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** DATA-DEPENDENT: only meaningful if 'Bench-India' exists as a distinct CurrentProject value in the live dataset. Per neo4j_service.py's documented behavior, dimension values are NEVER normalized/merged/deduplicated beyond exact string equality -- 'Bench' and 'Bench-India' must remain fully separate entities if both exist. Run GET /rank/project (or /project/Bench vs /project/Bench-India) first to confirm live values before asserting pass/fail.

### PNM-007

- **Query / Request:** `Who is part of the Bench India project (no hyphen)?`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** DATA-DEPENDENT variant of PNM-006 testing a spacing/punctuation variant ('Bench India' vs 'Bench-India') -- same non-merge guarantee should apply if this exact string exists as its own value; otherwise expect 0 results distinct from Bench/Bench-India.

### PNM-008

- **Query / Request:** `Who is working on Fresher Training?`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** DATA-DEPENDENT: 'Fresher Training' is not confirmed present in the live dataset from static analysis alone. Verify actual live values via GET /rank/project before running; if present, confirm it is treated as a fully distinct value from any 'Not Applicable' placeholder (which per _SKILL_IGNORE_VALUES analysis is only special-cased for SKILL fields as 'na'/'n/a'/'null'/'none'/'-' -- the literal phrase 'Not Applicable' as a PROJECT value would NOT be auto-filtered anywhere in the analyzed code).

---

## Current Project Ranking

### CPR-001

- **Query / Request:** `Top 1 current project by headcount`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** aggregation_type='rank_projects', limit=1, order=desc.

### CPR-002

- **Query / Request:** `Top 5 current projects by headcount`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** limit=5, order=desc.

### CPR-003

- **Query / Request:** `Top 20 current projects by headcount`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** limit=20, order=desc -- likely returns every current project if fewer than 20 distinct values exist in this dataset.

### CPR-004

- **Query / Request:** `Bottom 5 current projects by headcount`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** limit=5, order=asc.

### CPR-005

- **Query / Request:** `Rank all current projects by headcount`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** limit=None ('all', no explicit N + ranking language present without a specific top/bottom count) -- default-to-all behavior specific to project dimensions (unlike department/manager/skill/location/role which default limit=10).

### CPR-006

- **Query / Request:** `Which current project has the most employees?`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** extremum=true -- ALL projects tied at the max headcount.

### CPR-007

- **Query / Request:** `Which current project has the fewest employees?`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** extremum=true, order=asc.

### CPR-008

- **Query / Request:** `Current project employee counts, no ranking`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** aggregation_type='current_project_employee_counts' -- bare count language, zero ranking signal -- must NOT be routed to rank_projects.

---

## Previous Project Ranking

### PPR-001

- **Query / Request:** `Top 1 previous project by headcount`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** limit=1, order=desc.

### PPR-002

- **Query / Request:** `Top 5 previous projects by headcount`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** limit=5, order=desc.

### PPR-003

- **Query / Request:** `Top 20 previous projects by headcount`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** limit=20, order=desc.

### PPR-004

- **Query / Request:** `Bottom 5 previous projects by headcount`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** limit=5, order=asc.

### PPR-005

- **Query / Request:** `Rank all previous projects by headcount`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** limit=None ('all' default behavior for previous-project dimension, same as current-project ranking).

### PPR-006

- **Query / Request:** `Which previous project had the most employees?`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** extremum=true.

### PPR-007

- **Query / Request:** `Which previous project had the fewest employees?`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** extremum=true, order=asc.

### PPR-008

- **Query / Request:** `Previous project employee counts, no ranking`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** aggregation_type='previous_project_employee_counts' -- bare count language, must NOT route to rank_previous_projects.

---

## Edge Cases

### EDGE-001

- **Query / Request:** `Who is Zzzabc Qqrandom?`
- **Expected Intent:** `employee_profile`
- **Expected Behaviour:** Unknown employee -- 404, no crash, no fabricated profile.

### EDGE-002

- **Query / Request:** `Who works on Zzz-Totally-Fake-Project-9000?`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** Unknown project -- 200 OK, count=0, friendly message, NOT an error.

### EDGE-003

- **Query / Request:** `Who is Chnadana J?`
- **Expected Intent:** `employee_profile`
- **Expected Behaviour:** Misspelled employee (transposition) -- fuzzy resolution should still succeed (ratio >= 0.72).

### EDGE-004

- **Query / Request:** `Who is Chadnana Jay?`
- **Expected Intent:** `employee_profile`
- **Expected Behaviour:** Heavier misspelling with an added token -- verify whether fuzzy score still clears the 0.72 threshold or falls back to 'not found'/suggestions.

### EDGE-005

- **Query / Request:** `Who works on Fabb Aidaa?`
- **Expected Intent:** `employee_search or graphrag`
- **Expected Behaviour:** Misspelled project name -- verify project-name fuzzy/partial resolution behavior (see PNM-004).

### EDGE-006

- **Query / Request:** `What is her department?`
- **Expected Intent:** `graphrag (fallback)`
- **Expected Behaviour:** Pronoun with absolutely no context (cold session) -- see PRON-001.

### EDGE-007

- **Query / Request:** `Who is Chandana?`
- **Expected Intent:** `employee_profile`
- **Expected Behaviour:** Multiple-similar-names risk: if more than one employee's full name contains 'Chandana' as a token, expect is_ambiguous=True with a 'Did you mean?' candidate list rather than a silent wrong match; if only 'Chandana J' matches, expect a clean partial-match resolution. Verify actual live-data outcome.

### EDGE-008

- **Query / Request:** `Who is Siva?`
- **Expected Intent:** `employee_profile`
- **Expected Behaviour:** Same ambiguity risk as EDGE-007 for a common short name fragment ('P Siva Krishna' vs any other 'Siva*' employee) -- verify actual candidate count in live data.

### EDGE-009

- **Query / Request:** `Who is part of the Bench-India project?`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** See PNM-006 -- data-dependent near-duplicate-value test; Bench and Bench-India (if both exist) must never be merged/conflated by any fuzzy logic.

### EDGE-010

- **Query / Request:** `Who is working on Fresher Training versus Not Applicable?`
- **Expected Intent:** `employee_search or graphrag`
- **Expected Behaviour:** Data-dependent compound edge case pairing two potentially-placeholder-like project values -- verify these are NOT collapsed into one bucket and that 'Not Applicable' (if literally present as a project value) is treated as real data, not silently filtered (unlike the SKILL ignore-list which DOES filter 'na'/'n/a'/'null'/'none'/'-' but not the full phrase 'not applicable').

### EDGE-011

- **Query / Request:** `Top 1 department by employee count`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** Smallest meaningful Top-N -- limit=1.

### EDGE-012

- **Query / Request:** `Top 5 departments by employee count`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** limit=5.

### EDGE-013

- **Query / Request:** `Top 20 departments by employee count`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** Given only 6 confirmed live departments, 'top 20' should just return all 6 (limit exceeds available distinct values) -- verify no error, no padding with fake rows.

### EDGE-014

- **Query / Request:** `Bottom 5 skills by employee count`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** order=asc, limit=5.

### EDGE-015

- **Query / Request:** `List all current projects`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** aggregation_type='list_current_projects', unlimited.

### EDGE-016

- **Query / Request:** `List all previous projects`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** aggregation_type='list_previous_projects', unlimited.

### EDGE-017

- **Query / Request:** `Could you please tell me, if you don't mind, who exactly is currently employed in the AiB & Automation department and additionally happens to possess working knowledge of the React JavaScript library, and also, separately, whether any of them are presently allocated to the Bench project at this point in time?`
- **Expected Intent:** `employee_search or multi_intent`
- **Expected Behaviour:** Very long, verbose, multiply-nested natural-language question -- verify the filter extraction (department+skill+project) still succeeds cleanly despite heavy conversational padding, and that no predicate-stripping regex accidentally truncates a real filter value.

### EDGE-018

- **Query / Request:** `yo who dis chandana j work for`
- **Expected Intent:** `employee_relationship or graphrag`
- **Expected Behaviour:** Highly informal/slang phrasing -- verify graceful handling ('work for' likely maps to manager or department) rather than a crash or nonsensical GraphRAG answer.

### EDGE-019

- **Query / Request:** `CHANDANA J MANAGER??`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** All-caps with trailing punctuation noise -- case-insensitivity and normalization should still route correctly.

### EDGE-020

- **Query / Request:** `whos the mgr of chandana j`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** Abbreviation ('whos', 'mgr') -- exercises QueryNormalizer's regex expansions (who's/whos -> who is; mgr -> manager) before intent extraction.

### EDGE-021

- **Query / Request:** `curr proj of chandana j`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** Abbreviation 'curr proj' -> 'current project' expansion.

### EDGE-022

- **Query / Request:** `chandana j dept`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** Abbreviation 'dept' -> 'department' expansion.

### EDGE-023

- **Query / Request:** `Who   is    Chandana   J  ?`
- **Expected Intent:** `employee_profile`
- **Expected Behaviour:** Excess internal whitespace -- QueryNormalizer collapses multiple whitespace; must resolve identically to EP-001.

### EDGE-024

- **Query / Request:** `Who is chandana j's reporting mgr`
- **Expected Intent:** `employee_relationship`
- **Expected Behaviour:** 'reporting mgr' -> 'reporting manager' expansion, relationship='manager'.

### EDGE-025

- **Query / Request:** `React developers`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** '<Skill> developers' NEVER maps to a role/job-title filter -- always filters={skill:'React'}, never filters={role:'React developer'}.

### EDGE-026

- **Query / Request:** `Python programmers in Hyderabad`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** Same skill-not-role rule combined with a location filter -- filters={skill:'Python', location:'Hyderabad'}.

### EDGE-027

- **Query / Request:** `All Python developers`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** Combination of the skill-developer rule with an 'all' qualifier -- verify all_employees is NOT set true here (a skill filter IS present, so this must remain a genuine filtered search, not a request for every employee).

---

## API - /chat

### API-CHAT-001

- **Query / Request:** `GET /chat?question=Who%20is%20Chandana%20J%3F`
- **Expected Intent:** `employee_profile`
- **Expected Behaviour:** Status 200. Body: {success:true, intent:'employee_profile', message:..., employee:'Chandana J', answer:'<free text>'}.

### API-CHAT-002

- **Query / Request:** `GET /chat?question=Who%20knows%20Python%3F&profiles=true`
- **Expected Intent:** `employee_search`
- **Expected Behaviour:** Status 200. Body includes both employees[] and profiles[] (full profile per employee) since profiles=true was passed.

### API-CHAT-003

- **Query / Request:** `GET /chat?question=Who%20is%20Chandana%20J%3F&session_id=demo-session-1`
- **Expected Intent:** `employee_profile`
- **Expected Behaviour:** Status 200, and this call also seeds demo-session-1's conversation context for subsequent pronoun-resolution calls.

### API-CHAT-004

- **Query / Request:** `GET /chat?question=ab`
- **Expected Intent:** `N/A - validation`
- **Expected Behaviour:** Status 422 -- question below min_length=3.

### API-CHAT-005

- **Query / Request:** `GET /chat?question=Who%20is%20Zzzabc%20Qqrandom%3F`
- **Expected Intent:** `employee_profile`
- **Expected Behaviour:** Status 404 -- {detail:"Employee 'Zzzabc Qqrandom' not found"} or a Did-you-mean hint.

### API-CHAT-006

- **Query / Request:** `GET /chat?question=Compare%20Chandana%20J%20and%20Ora%20Vaibhav`
- **Expected Intent:** `comparison`
- **Expected Behaviour:** Status 200. Body: {success:true, intent:'comparison', subject_type:'employee', aspect:'full', subjects:['Chandana J','Ora Vaibhav'], missing:[], data:[...], answer:...}.

### API-CHAT-007

- **Query / Request:** `GET /chat?question=Who%20are%20Chandana%20J%27s%20coworkers%20on%20the%20same%20project%3F`
- **Expected Intent:** `graph_traversal`
- **Expected Behaviour:** Status 200. Body: {success:true, intent:'graph_traversal', traversal_type:'coworkers_project', employee:'Chandana J', related:[...], count:N}.

### API-CHAT-008

- **Query / Request:** `GET /chat?question=Which%20department%20has%20the%20most%20employees%3F`
- **Expected Intent:** `aggregation`
- **Expected Behaviour:** Status 200. Body: {success:true, intent:'aggregation', aggregation_type:'rank_departments', limit:..., rankings:[...]}.

### API-CHAT-009

- **Query / Request:** `GET /chat?question=asdkjhasdkjh%20random%20gibberish`
- **Expected Intent:** `graphrag (fallback)`
- **Expected Behaviour:** Status 200 -- {success:true, intent:'graphrag', message:'Answered via GraphRAG (question did not match a known structured intent).', question:..., answer:...}. NOT a 422 for unclassifiable questions, contrary to the endpoint's own outdated docstring.

### API-CHAT-010

- **Query / Request:** `POST /context/reset?session_id=demo-session-1`
- **Expected Intent:** `N/A`
- **Expected Behaviour:** Status 200 -- {success:true, message:"Conversation context reset for session 'demo-session-1'."}.

---

## API - /graphrag

### API-GRAG-001

- **Query / Request:** `GET /graphrag?question=Who%20is%20Chandana%20J%3F`
- **Expected Intent:** `graphrag`
- **Expected Behaviour:** Status 200. Body: {success:true, question:'Who is Chandana J?', answer:'<plain text profile summary>'}.

### API-GRAG-002

- **Query / Request:** `GET /graphrag?question=`
- **Expected Intent:** `N/A - validation`
- **Expected Behaviour:** Status 422 -- fails Query(min_length=1) before reaching app code.

### API-GRAG-003

- **Query / Request:** `GET /graphrag?question=Who%20is%20Chandana%20J%3F&session_id=demo-session-2`
- **Expected Intent:** `graphrag`
- **Expected Behaviour:** Status 200, seeds demo-session-2 context for a later follow-up call.

### API-GRAG-004

- **Query / Request:** `GET /graphrag?question=What%20projects%20is%20she%20working%20on%3F&session_id=demo-session-2`
- **Expected Intent:** `graphrag`
- **Expected Behaviour:** Status 200. Internally rewritten (via resolve_references) from 'she' to 'Chandana J' before Text2Cypher; answer should correctly reference Chandana J's current project(s), proving cross-turn pronoun resolution works end-to-end through /graphrag specifically.

### API-GRAG-005

- **Query / Request:** `GET /graphrag?question=What%20is%20Chandana%20J%27s%20bench%20start%20date%3F`
- **Expected Intent:** `graphrag`
- **Expected Behaviour:** Status 200. Answer should state this property doesn't exist (the dedicated negative-example 'note' path), not fabricate a date.

### API-GRAG-006

- **Query / Request:** `GET /graphrag?question=asdkjhasdkjh%20totally%20unrelated%20nonsense`
- **Expected Intent:** `graphrag`
- **Expected Behaviour:** Status 200 -- {success:true, question:..., answer:'I couldn't find an answer to that question in the employee graph.'} (Neo4jGraphRagError path) OR a plain 'no relevant info' generation-layer answer; must NOT 500.

### API-GRAG-007

- **Query / Request:** `GET /graphrag?question=Who%20is%20Chandana%20J%3F&session_id=sess-ambiguous  (after seeding 2 employees via a prior comparison)`
- **Expected Intent:** `graphrag`
- **Expected Behaviour:** If a prior turn in this session left an ambiguous antecedent, expect Status 200 with {success:true, question:..., answer:<clarification text>} -- note success:true even though nothing was actually resolved (asymmetric vs. /chat's success:false for the equivalent case).

### API-GRAG-008

- **Query / Request:** `GET /graphrag?question=Who%20works%20on%20Bench%3F%20%28simulate%20Neo4j%20connectivity%20failure%29`
- **Expected Intent:** `N/A - infra fault`
- **Expected Behaviour:** If the Neo4j driver / schema fetch fails: Status 500, JSONResponse {success:false, question:..., error:'<exception string>'} via the endpoint's outer catch-all -- the ONLY endpoint in the whole API with an explicit top-level 500 handler. Exercise only if a controlled way to simulate the outage is available; otherwise mark untestable and note it.

---
