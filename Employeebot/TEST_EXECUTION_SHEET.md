# TEST_EXECUTION_SHEET.md

## Employee Information Bot -- Manual Test Execution Tracking Sheet

Mirrors all 372 test cases in `TEST_CASES.md` 1:1 by Test ID. `Actual Result`, `Status`, and `Remarks` are intentionally left blank for manual completion during test execution. Suggested `Status` values: `Pass`, `Fail`, `Blocked`, `Not Run`, `N/A (data-dependent)`.

### Employee Profile

| Test ID | Category | Question / Request | Expected Intent | Expected Behaviour | Actual Result | Status | Remarks |
|---|---|---|---|---|---|---|---|
| EP-001 | Employee Profile | Who is Chandana J? | employee_profile | 200 OK. success=true, intent=employee_profile, employee='Chandana J', answer=free-text profile summary (role, department, manager, location, project, skills). |  |  |  |
| EP-002 | Employee Profile | Tell me about Chandana J | employee_profile | Same as EP-001 -- 'tell me about' is a documented synonym trigger for employee_profile. |  |  |  |
| EP-003 | Employee Profile | Give me a summary of Ora Vaibhav | employee_profile | 200 OK, full profile for Ora Vaibhav via 'summary' synonym. |  |  |  |
| EP-004 | Employee Profile | Describe P Siva Krishna | employee_profile | 200 OK, full profile via 'describe' synonym. |  |  |  |
| EP-005 | Employee Profile | What is Shivani Mahapatra's profile? | employee_profile | 200 OK, full profile via explicit 'profile' keyword. |  |  |  |
| EP-006 | Employee Profile | Who is chandana | employee_profile | Partial first-name-only match resolves via EntityResolver CONTAINS tier (confidence=partial) to 'Chandana J' if unique; answer reflects canonical resolved name. |  |  |  |
| EP-007 | Employee Profile | who is ora vaibhav | employee_profile | Lower-case query normalized; exact case-insensitive match still resolves correctly. |  |  |  |
| EP-008 | Employee Profile | Details of Chandana J | employee_profile | 200 OK via 'details' synonym trigger. |  |  |  |
| EP-009 | Employee Profile | Who is P Siva Krshna? | employee_profile | Single-character typo ('Krshna' vs 'Krishna') resolved via fuzzy match (difflib ratio >= 0.72, per-token fallback) to 'P Siva Krishna'. |  |  |  |
| EP-010 | Employee Profile | Who is Chandana J and what is her role? | multi_intent | LLM should split into employee_profile + employee_relationship(role) OR treat as single profile question depending on prompt heuristics -- verify manually which sub-intents are returned in results[]. |  |  |  |
| EP-011 | Employee Profile | Who is Xyzabc Notreal? | employee_profile | 404 Not Found. detail = hint ('Did you mean ...?') if any fuzzy candidate scores acceptably, else "Employee 'Xyzabc Notreal' not found". |  |  |  |
| EP-012 | Employee Profile | Who is Chnadana J? | employee_profile | Transposition typo resolved via fuzzy match to 'Chandana J' (ratio likely >= 0.72). |  |  |  |

### Employee Search

| Test ID | Category | Question / Request | Expected Intent | Expected Behaviour | Actual Result | Status | Remarks |
|---|---|---|---|---|---|---|---|
| ES-001 | Employee Search | Who works in AiB & Automation? | employee_search | 200 OK. filters={department:'AiB & Automation'}, employees=[...] list of names. |  |  |  |
| ES-002 | Employee Search | List employees in Data & Analytics | employee_search | 200 OK. filters={department:'Data & Analytics'}. |  |  |  |
| ES-003 | Employee Search | Who knows Python? | employee_search | 200 OK. filters={skill:'Python'}, results=[] concise cards (skill-filter path uses get_employees_by_skill_details). |  |  |  |
| ES-004 | Employee Search | Who is in Hyderabad? | employee_search | 200 OK. filters={location:'Hyderabad'}. |  |  |  |
| ES-005 | Employee Search | Who reports to Anil Kumar Reddy Aduri? | employee_search | 200 OK. filters={manager:'Anil Kumar Reddy Aduri'} -- NEVER routed to graph_traversal per explicit disambiguation rule. |  |  |  |
| ES-006 | Employee Search | Direct reports of Anil Kumar Reddy Aduri | employee_search | Same as ES-005 -- 'direct reports of' is a documented manager-filter synonym, always employee_search. |  |  |  |
| ES-007 | Employee Search | Who works on Bench? | employee_search | 200 OK. filters={project:'Bench'}, results=[] concise cards (project-filter path uses get_employees_by_project_details). Matching uses CONTAINS 'bench', case-insensitive. |  |  |  |
| ES-008 | Employee Search | Who previously worked on FAB AIDA? | employee_search | 200 OK. filters={previous_project:'FAB AIDA'} -- must NOT be captured as 'project' (current). |  |  |  |
| ES-009 | Employee Search | Who in AiB & Automation knows React? | employee_search | 200 OK. filters={department:'AiB & Automation', skill:'React'} -- two dimensions AND'd. |  |  |  |
| ES-010 | Employee Search | Who in AiB & Automation knows React and works on Bench? | employee_search | 200 OK. filters={department:'AiB & Automation', skill:'React', project:'Bench'} -- 3-way AND. |  |  |  |
| ES-011 | Employee Search | Who works in Hyderabad or is on Bench? | employee_search | Verify whether cross-dimension OR is supported -- per spec, OR is only within one dimension (array value); a cross-dimension 'or' phrasing may be misclassified. Flag actual routing. |  |  |  |
| ES-012 | Employee Search | Employees in Hyderabad and Bangalore | employee_search | 200 OK. filters={location:['Hyderabad','Bangalore']} -- array = OR within the location dimension. Bangalore is not a live location value; expect 0 or partial matches (only Hyderabad hits). |  |  |  |
| ES-013 | Employee Search | Employees not in AiB & Automation | employee_search | 200 OK. filters={not_department:'AiB & Automation'} -- Phase 2 negation filter. |  |  |  |
| ES-014 | Employee Search | Employees who don't know Angular | employee_search | 200 OK. filters={not_skill:'Angular'}. |  |  |  |
| ES-015 | Employee Search | List all employees | employee_search | 200 OK. filters={}, all_employees=true -- routes to get_all_employees_with_ids(), no criteria. |  |  |  |
| ES-016 | Employee Search | Employees sorted alphabetically | employee_search | 200 OK. all_employees=true (explicitly NOT experience_rank per spec -- no ranking metric implied). |  |  |  |
| ES-017 | Employee Search | Employees with more than one project | employee_search | 200 OK. filters={min_project_count:2} -- Phase 2 relationship-count filter. |  |  |  |
| ES-018 | Employee Search | Employees with no current project | employee_search | 200 OK. filters={max_project_count:0}. |  |  |  |
| ES-019 | Employee Search | Employees with exactly 2 skills | employee_search | 200 OK. filters={min_skill_count:2, max_skill_count:2}. |  |  |  |
| ES-020 | Employee Search | Employees with allocation between 50 and 75 percent | employee_search | 200 OK. filters={min_allocation:50, max_allocation:75}. |  |  |  |

### Employee Relationship

| Test ID | Category | Question / Request | Expected Intent | Expected Behaviour | Actual Result | Status | Remarks |
|---|---|---|---|---|---|---|---|
| ERL-001 | Employee Relationship | Who is Chandana J's manager? | employee_relationship | 200 OK. employees=['Chandana J'], relationship='manager', answer=text naming the manager (reads Manager.Reporting To via REPORTS_TO). |  |  |  |
| ERL-002 | Employee Relationship | Which department does Chandana J belong to? | employee_relationship | 200 OK. relationship='department'. |  |  |  |
| ERL-003 | Employee Relationship | What skills does Ora Vaibhav have? | employee_relationship | 200 OK. relationship='skill', answer lists Primary/Secondary/Trained skills. |  |  |  |
| ERL-004 | Employee Relationship | Which project is Chandana J working on? | employee_relationship | 200 OK. relationship='project', current_projects=[...] (list, since WORKS_ON can be multiple). |  |  |  |
| ERL-005 | Employee Relationship | What previous projects has Chandana J worked on? | employee_relationship | 200 OK. relationship='previous_projects', projects=[...] with Client/Role/Start/End details. |  |  |  |
| ERL-006 | Employee Relationship | What role did Chandana J have on FAB AIDA? | employee_relationship | 200 OK. relationship='project_role', project='FAB AIDA' REQUIRED (validation raises ValueError if the project name is missing) -- reads PreviousProject.Role for that one project, never falls back to Job Title. |  |  |  |
| ERL-007 | Employee Relationship | What is Chandana J's job title? | employee_relationship | 200 OK. relationship='role' (designation/title/position all alias to 'role') -- reads Employee.Job Title. Must NOT be confused with project_role. |  |  |  |
| ERL-008 | Employee Relationship | What is Chandana J's work email? | employee_relationship | 200 OK. relationship='work_email' -- 'email'/'work email'/'official email' are all synonyms, ALWAYS reads Employee.Work Email, never the bare Email fallback property. |  |  |  |
| ERL-009 | Employee Relationship | Who is P Siva Krishna's PM? | employee_relationship | 200 OK. relationship='project_pm' -- reads r.PM off the WORKS_ON relationship. Must be distinguished from relationship='manager'. |  |  |  |
| ERL-010 | Employee Relationship | Who is the project manager of Shivani Mahapatra? | employee_relationship | Same as ERL-009 via 'project manager' synonym -- still project_pm, NOT manager. |  |  |  |
| ERL-011 | Employee Relationship | What is Chandana J's allocation? | employee_relationship | 200 OK. relationship='allocation' -- reads Allocation % off WORKS_ON. |  |  |  |
| ERL-012 | Employee Relationship | What is Chandana J's total experience? | employee_relationship | 200 OK. relationship='total_experience'. |  |  |  |
| ERL-013 | Employee Relationship | What is Chandana J's internal experience? | employee_relationship | 200 OK. relationship='internal_experience'. |  |  |  |
| ERL-014 | Employee Relationship | What is the project number for Chandana J's current project? | employee_relationship | 200 OK. relationship='project_number'. |  |  |  |
| ERL-015 | Employee Relationship | Who is Chandana J's lead? | employee_relationship | relationship normalized from alias 'lead' -> 'manager'. Must resolve identically to ERL-001. |  |  |  |
| ERL-016 | Employee Relationship | What are the roles of Chandana J, Ora Vaibhav and P Siva Krishna? | employee_relationship | 200 OK. employees=['Chandana J','Ora Vaibhav','P Siva Krishna'] (multi-named array), relationship='role', answer covers all three. |  |  |  |
| ERL-017 | Employee Relationship | What role did Chandana J have on a project she never worked on? | employee_relationship | 200 OK but project_matched=False in the underlying data (_get_employee_project_role fuzzy fallback also fails) -- answer should state the project wasn't found among her previous projects and may list available_projects, NOT silently substitute Job Title. |  |  |  |

### Department

| Test ID | Category | Question / Request | Expected Intent | Expected Behaviour | Actual Result | Status | Remarks |
|---|---|---|---|---|---|---|---|
| DEP-001 | Department | GET /department/AiB%20%26%20Automation | N/A (direct REST endpoint) | 200 OK. {department:'AiB & Automation', employees:[...]} -- no 404 even if list is empty. |  |  |  |
| DEP-002 | Department | Who works in Data & Analytics? | employee_search | 200 OK. filters={department:'Data & Analytics'}. |  |  |  |
| DEP-003 | Department | Which department does Ora Vaibhav belong to? | employee_relationship | 200 OK. relationship='department', reverse-direction lookup for one named employee. |  |  |  |
| DEP-004 | Department | Who works in HR? | employee_search | 200 OK but count=0 -- 'HR' is not a live department value in this dataset (confirmed live set: AiB & Automation, Data & Analytics, Delivery, Modern Workplace, Testing, UI). Friendly zero-result message, not an error. |  |  |  |
| DEP-005 | Department | Team members in AiB & Automation | employee_search | 200 OK. filters={department:'AiB & Automation'} -- 'team members IN <department>' is department-collective phrasing (regression-tested in TEST_PLAN.md item #131), must NOT be routed to graph_traversal. |  |  |  |
| DEP-006 | Department | All employees in AiB & Automation | employee_search | 200 OK via _COLLECTIVE_DEPT_PATTERN fallback if LLM misclassifies -- filters={department:'AiB & Automation'}. |  |  |  |
| DEP-007 | Department | How many departments are there? | aggregation | aggregation_type likely rank_departments or a count-style breakdown -- verify exact shape; expect 6 confirmed live departments if 'all' breakdown requested. |  |  |  |
| DEP-008 | Department | Compare AiB & Automation and Data & Analytics | comparison | 200 OK. subject_type='department', subjects=['AiB & Automation','Data & Analytics'], data=[headcount + top-3 role breakdown per department]. |  |  |  |

### Manager

| Test ID | Category | Question / Request | Expected Intent | Expected Behaviour | Actual Result | Status | Remarks |
|---|---|---|---|---|---|---|---|
| MGR-001 | Manager | GET /manager/Anil%20Kumar%20Reddy%20Aduri | N/A (direct REST endpoint) | 200 OK. {manager:'Anil Kumar Reddy Aduri', employees:[...]}. |  |  |  |
| MGR-002 | Manager | Who is Chandana J's manager? | employee_relationship | See ERL-001. |  |  |  |
| MGR-003 | Manager | Who reports to Anil Kumar Reddy Aduri? | employee_search | See ES-005 -- always employee_search, never graph_traversal (managers may not exist as Employee nodes). |  |  |  |
| MGR-004 | Manager | Show Anil Kumar Reddy Aduri's team | employee_search | 200 OK. filters={manager:'Anil Kumar Reddy Aduri'} via 'X's team' synonym. |  |  |  |
| MGR-005 | Manager | Who else reports to Chandana J's manager? | graph_traversal or 2-step relationship | Requires resolving Chandana J's manager first, then listing peers -- exercises 'report(s) to him/her' pronoun-adjacent phrasing AND/OR same_manager traversal semantics; verify actual routing. |  |  |  |
| MGR-006 | Manager | How many employees report to Anil Kumar Reddy Aduri? | count_query | 200 OK. filters={manager:'Anil Kumar Reddy Aduri'}, count=N. |  |  |  |
| MGR-007 | Manager | Which manager has the most employees? | aggregation | aggregation_type='rank_managers', extremum=true (superlative phrasing 'the most') -- returns ALL managers tied at the max headcount, not an arbitrary single row. |  |  |  |
| MGR-008 | Manager | Compare Anil Kumar Reddy Aduri's team with another manager's team | comparison | subject_type='manager' requires 2 concrete manager names -- a vague 'another manager' will likely fail validation (raises, since subjects needs >=2 real names) or fall through to GraphRAG. Verify actual behavior for this deliberately underspecified case. |  |  |  |

### Location

| Test ID | Category | Question / Request | Expected Intent | Expected Behaviour | Actual Result | Status | Remarks |
|---|---|---|---|---|---|---|---|
| LOC-001 | Location | Who is in Hyderabad? | employee_search | 200 OK. filters={location:'Hyderabad'} -- the only confirmed live location value in this dataset. |  |  |  |
| LOC-002 | Location | Which employees are located in Bangalore? | employee_search | 200 OK, count=0 -- Bangalore is not a live location value here; friendly zero-result, not an error. |  |  |  |
| LOC-003 | Location | Where is Chandana J located? | employee_relationship | 200 OK. relationship='location'. |  |  |  |
| LOC-004 | Location | Count of employees in Hyderabad | count_query | 200 OK. filters={location:'Hyderabad'}, count=N. |  |  |  |
| LOC-005 | Location | Who in Hyderabad knows React? | employee_search | 200 OK. filters={location:'Hyderabad', skill:'React'}. |  |  |  |
| LOC-006 | Location | Who in Hyderabad reports to Anil Kumar Reddy Aduri? | employee_search | 3-way disambiguation example (Location+Manager) confirmed present in GraphRAG few-shot set; via /chat expect filters={location:'Hyderabad', manager:'Anil Kumar Reddy Aduri'}. |  |  |  |
| LOC-007 | Location | Find Hyderabad employees with Python or Generative AI skills | employee_search or skill_comparison | location filter combined with an OR-group skill filter -- verify whether router treats this as filters={location:'Hyderabad', skill:['Python','Generative AI']} (employee_search) or routes through skill_comparison's skills_or. |  |  |  |

### Skills

| Test ID | Category | Question / Request | Expected Intent | Expected Behaviour | Actual Result | Status | Remarks |
|---|---|---|---|---|---|---|---|
| SKL-001 | Skills | Who knows Python? | employee_search | 200 OK. filters={skill:'Python'} -- OR across Primary/Secondary/Trained Skill properties. |  |  |  |
| SKL-002 | Skills | What skills does Ora Vaibhav have? | employee_relationship | 200 OK. relationship='skill', answer sectioned by Primary/Secondary/Trained (empty/NA-only categories skipped in GraphRAG formatting). |  |  |  |
| SKL-003 | Skills | Who knows React and Python? | skill_comparison | 200 OK. skills_and=['React','Python'] -- two-skill AND (separate MATCH per skill). |  |  |  |
| SKL-004 | Skills | Who knows Python or React? | skill_comparison | 200 OK. skills_or=['Python','React']. |  |  |  |
| SKL-005 | Skills | Who knows Python but not Angular? | skill_comparison | 200 OK. skills_and or skills_or=['Python'], skills_not=['Angular'] -- NOT EXISTS subquery for Angular. |  |  |  |
| SKL-006 | Skills | Who knows Python, SQL, and JavaScript? | skill_comparison | 200 OK. skills_and=['Python','SQL','JavaScript'] -- three-skill AND. |  |  |  |
| SKL-007 | Skills | Who knows Java or Spring but not Hibernate? | skill_comparison | 200 OK. skills_or=['Java','Spring'], skills_not=['Hibernate']. |  |  |  |
| SKL-008 | Skills | Who has Microsoft Copilot as a trained skill? | skill_comparison or attribute_search | Restricted to the Trained Skill property only (not Primary/Secondary) -- verify exact filter shape used to express the property restriction. |  |  |  |
| SKL-009 | Skills | Who has Python as a primary or secondary skill? | skill_comparison or attribute_search | Restricted to Primary+Secondary only, excluding Trained Skill. |  |  |  |
| SKL-010 | Skills | Who works in AiB & Automation and knows Python? | employee_search | 200 OK. filters={department:'AiB & Automation', skill:'Python'} -- Department+Skill combo. |  |  |  |
| SKL-011 | Skills | How many employees know Python? | count_query | 200 OK. filters={skill:'Python'}, count=N. |  |  |  |
| SKL-012 | Skills | Which skill has the most employees? | aggregation | aggregation_type='rank_skills', extremum=true -- skill ranking requires UNWIND-splitting comma-composite Primary/Secondary/Trained strings with case-insensitive dedup and ignore-value filtering ('NA','N/A','null','none','-'). |  |  |  |
| SKL-013 | Skills | Top 5 skills by employee count | aggregation | aggregation_type='rank_skills', limit=5, order=desc, extremum=false (explicit 'top 5' overrides extremum). |  |  |  |
| SKL-014 | Skills | Who knows Generative AI? | employee_search | 200 OK. filters={skill:'Generative AI'} -- multi-word skill name must be captured verbatim, not truncated to 'Generative'. |  |  |  |
| SKL-015 | Skills | Employees with more than one skill | employee_search | 200 OK. filters={min_skill_count:2}. |  |  |  |

### Current Project

| Test ID | Category | Question / Request | Expected Intent | Expected Behaviour | Actual Result | Status | Remarks |
|---|---|---|---|---|---|---|---|
| CURP-001 | Current Project | Who works on Bench? | employee_search | See ES-007. CONTAINS-based match on Current Project (case-insensitive). |  |  |  |
| CURP-002 | Current Project | Which project is Chandana J working on? | employee_relationship | relationship='project' -- current_projects=[...] list (an employee can have multiple concurrent WORKS_ON edges). |  |  |  |
| CURP-003 | Current Project | GET /project/Bench | N/A (direct REST endpoint) | 200 OK. {project:'Bench', employees:[...]}. |  |  |  |
| CURP-004 | Current Project | Who is part of the Bench project? | employee_search | Same semantics as CURP-001 via a documented 'part of' phrasing variant. |  |  |  |
| CURP-005 | Current Project | What projects exist currently? | aggregation | aggregation_type='list_current_projects' -- plain alphabetical distinct list, NO counts, NO limit (zero ranking/count language in the question). |  |  |  |
| CURP-006 | Current Project | List all current projects | aggregation | Same as CURP-004 -- explicit 'all' still yields list_current_projects (no ranking language present). |  |  |  |
| CURP-007 | Current Project | Current project employee count for each project | aggregation | aggregation_type='current_project_employee_counts' -- every distinct CurrentProject name + its own count, unranked, unlimited, alphabetical (count language present, no ranking language). |  |  |  |
| CURP-008 | Current Project | Who is on Bench and knows React? | employee_search | filters={project:'Bench', skill:'React'}. |  |  |  |
| CURP-009 | Current Project | How many employees are on Bench? | count_query | filters={project:'Bench'}, count=N. |  |  |  |
| CURP-010 | Current Project | List employees working on the same project as Chandana J | graph_traversal | traversal_type='coworkers_project', employee='Chandana J' -- self-join on shared CurrentProject node, excludes Chandana J herself from results. |  |  |  |

### Previous Project

| Test ID | Category | Question / Request | Expected Intent | Expected Behaviour | Actual Result | Status | Remarks |
|---|---|---|---|---|---|---|---|
| PREVP-001 | Previous Project | What previous projects has Chandana J worked on? | employee_relationship | relationship='previous_projects' -- list with Client/Role/Start Date/End Date/Billable-NonBillable/Comments per entry. |  |  |  |
| PREVP-002 | Previous Project | Which employees previously worked on FAB AIDA? | employee_search | filters={previous_project:'FAB AIDA'}. |  |  |  |
| PREVP-003 | Previous Project | Who worked on FAB AIDA in the past? | employee_search | Same as PREVP-002 -- regex safety net _PREVIOUS_PROJECT_PATTERN catches 'in the past' phrasing even if the LLM initially mis-tags it as current 'project'. |  |  |  |
| PREVP-004 | Previous Project | What role did Chandana J have on FAB AIDA? | employee_relationship | See ERL-006 -- relationship='project_role', requires project field. |  |  |  |
| PREVP-005 | Previous Project | List all previous projects | aggregation | aggregation_type='list_previous_projects' -- plain alphabetical distinct list of PreviousProject.Project Name, no counts/limit. |  |  |  |
| PREVP-006 | Previous Project | Previous project employee counts | aggregation | aggregation_type='previous_project_employee_counts' -- every distinct previous project + its own count, unranked/unlimited. |  |  |  |
| PREVP-007 | Previous Project | Top 5 previous projects by employee count | aggregation | aggregation_type='rank_previous_projects', limit=5, order=desc (explicit top-N overrides the default None/'all' limit for previous-project ranking). |  |  |  |
| PREVP-008 | Previous Project | Which previous project had the most employees? | aggregation | aggregation_type='rank_previous_projects', extremum=true. |  |  |  |
| PREVP-009 | Previous Project | Who used to work on FAB AIDA? | employee_search | filters={previous_project:'FAB AIDA'} via 'used to work on' trigger phrase. |  |  |  |
| PREVP-010 | Previous Project | GET /rank/previous_project?limit=10 | N/A (direct REST endpoint) | 200 OK. {success:true, dimension:'previous_project', limit:10, rankings:[...]} -- confirms /rank/{dimension} supports the previous_project dimension per TEST_PLAN.md correction note. |  |  |  |

### Project Role

| Test ID | Category | Question / Request | Expected Intent | Expected Behaviour | Actual Result | Status | Remarks |
|---|---|---|---|---|---|---|---|
| PROLE-001 | Project Role | What role did Chandana J have on FAB AIDA? | employee_relationship | relationship='project_role', project='FAB AIDA' required. Reads PreviousProject.Role for that ONE project only. |  |  |  |
| PROLE-002 | Project Role | What was Chandana J's role in FAB AIDA? | employee_relationship | Same semantics, alternate phrasing ('role in' vs 'role on'). |  |  |  |
| PROLE-003 | Project Role | What role did Chandana J play on Suntory-SunnyBot? | employee_relationship | If Chandana J never worked on Suntory-SunnyBot: project_matched=False, fuzzy fallback (threshold >=0.72) attempted against her own previous project names only, then available_projects surfaced -- must NOT silently return her Job Title instead. |  |  |  |
| PROLE-004 | Project Role | What role did Chandana J have? | employee_relationship | No project named -> must resolve to relationship='role' (Job Title), NOT project_role (project_role requires an explicit project per validation). |  |  |  |
| PROLE-005 | Project Role | What was P Siva Krishna's role on FAB AIDA (misspelled as 'Fab Aida')? | employee_relationship | Case-insensitive exact match first; if still unmatched, fuzzy fallback (threshold >=0.72) against P Siva Krishna's own PreviousProject names. |  |  |  |
| PROLE-006 | Project Role | What role did Chandana J have on Zzz-Nonexistent-Project? | employee_relationship | project_matched=False (real project never worked on) -- answer must state the project doesn't match any of her previous projects and may list available_projects. |  |  |  |

### Work Email

| Test ID | Category | Question / Request | Expected Intent | Expected Behaviour | Actual Result | Status | Remarks |
|---|---|---|---|---|---|---|---|
| EMAIL-001 | Work Email | What is Chandana J's work email? | employee_relationship | relationship='work_email' -- reads Employee.Work Email (never .Email fallback in the GraphRAG Cypher path; the programmatic path uses Work Email with Email as fallback only if Work Email is missing). |  |  |  |
| EMAIL-002 | Work Email | What is Chandana J's email? | employee_relationship | Bare 'email' is a synonym -> still relationship='work_email'. |  |  |  |
| EMAIL-003 | Work Email | What is Ora Vaibhav's official email? | employee_relationship | 'official email' synonym -> relationship='work_email'. |  |  |  |
| EMAIL-004 | Work Email | Give me the work emails of Chandana J and Ora Vaibhav | employee_relationship | employees=['Chandana J','Ora Vaibhav'] (multi-named array), relationship='work_email'. |  |  |  |
| EMAIL-005 | Work Email | What is Chandana J's work mail address? | employee_relationship | 'work mail address' alias -> normalized to work_email per _validate_intent alias table. |  |  |  |

### Aggregation

| Test ID | Category | Question / Request | Expected Intent | Expected Behaviour | Actual Result | Status | Remarks |
|---|---|---|---|---|---|---|---|
| AGG-001 | Aggregation | Which department has the most employees? | aggregation | aggregation_type='rank_departments', extremum=true -- ALL departments tied at the max headcount returned (not an arbitrary single winner). |  |  |  |
| AGG-002 | Aggregation | Top 5 departments by employee count | aggregation | aggregation_type='rank_departments', limit=5, order=desc, extremum=false (explicit 'top 5' language present). |  |  |  |
| AGG-003 | Aggregation | Which manager has the fewest direct reports? | aggregation | aggregation_type='rank_managers', order=asc, extremum=true ('fewest' triggers ascending). |  |  |  |
| AGG-004 | Aggregation | Rank skills by employee count | aggregation | aggregation_type='rank_skills', order=desc, limit=10 default (no explicit N given). |  |  |  |
| AGG-005 | Aggregation | Count employees in each department | aggregation | aggregation_type='rank_departments', all=true -- full per-value breakdown, limit ignored when all=true. |  |  |  |
| AGG-006 | Aggregation | Which location has the most employees? | aggregation | aggregation_type='rank_locations', extremum=true -- with only 'Hyderabad' as a live location value, expect a single-row tie result. |  |  |  |
| AGG-007 | Aggregation | Bottom 5 roles by employee count | aggregation | aggregation_type='rank_roles', order=asc, limit=5. |  |  |  |
| AGG-008 | Aggregation | How many projects have employees who know Python? | aggregation | aggregation_type='count_projects_by_skill', skill='Python' -- counts distinct CurrentProjects with >=1 employee having that skill. |  |  |  |
| AGG-009 | Aggregation | What are all the current projects? | aggregation | aggregation_type='list_current_projects' -- see CURP-005. |  |  |  |
| AGG-010 | Aggregation | What are all the previous projects? | aggregation | aggregation_type='list_previous_projects' -- see PREVP-005. |  |  |  |
| AGG-011 | Aggregation | Show current project employee counts | aggregation | aggregation_type='current_project_employee_counts'. |  |  |  |
| AGG-012 | Aggregation | Show previous project employee counts | aggregation | aggregation_type='previous_project_employee_counts'. |  |  |  |
| AGG-013 | Aggregation | Top 20 current projects by headcount | aggregation | aggregation_type='rank_projects', limit=20, order=desc -- explicit top-N drives the deterministic _project_ranking_limit() helper. |  |  |  |
| AGG-014 | Aggregation | Rank all previous projects | aggregation | aggregation_type='rank_previous_projects', limit=None (default 'all' behavior when no explicit N and 'all'/no-limit ranking language used for project dimensions specifically). |  |  |  |
| AGG-015 | Aggregation | List all previous projects and their employee count | aggregation | Collapse-guard case: if the LLM splits this into two aggregation sub-intents (list_previous_projects + rank_previous_projects/employee_counts), the router collapses them into ONE previous_project_employee_counts intent (never returned as multi_intent for this specific same-project-kind pairing). |  |  |  |
| AGG-016 | Aggregation | Show me the biggest department | aggregation | aggregation_type='rank_departments', extremum=true ('biggest' is an extremum synonym). |  |  |  |
| AGG-017 | Aggregation | Which department has the smallest headcount? | aggregation | aggregation_type='rank_departments', order=asc, extremum=true. |  |  |  |
| AGG-018 | Aggregation | Order departments by employee count | aggregation | aggregation_type='rank_departments' -- explicit 'order by' is a ranking signal, NOT extremum, default limit likely applies unless 'all' is also present. |  |  |  |

### Ranking

| Test ID | Category | Question / Request | Expected Intent | Expected Behaviour | Actual Result | Status | Remarks |
|---|---|---|---|---|---|---|---|
| RANK-001 | Ranking | Who has the most experience? | experience_rank | metric='experience' (default), order=desc, limit=1 (singular 'employee' phrasing implied by 'who' + no plural -> _infer_default_rank_limit()). Verify: singular 'who' framing should still infer limit=1 unless plural context. |  |  |  |
| RANK-002 | Ranking | Top 5 most experienced employees | experience_rank | metric='experience', order=desc, limit=5 (explicit number wins deterministically). |  |  |  |
| RANK-003 | Ranking | Bottom 5 least experienced employees | experience_rank | metric='experience', order=asc, limit=5. |  |  |  |
| RANK-004 | Ranking | Who is the most junior employee? | experience_rank | order=asc ('junior-most' contains substring 'most' but ASC keyword pattern is checked BEFORE DESC pattern specifically to catch this), limit=1. |  |  |  |
| RANK-005 | Ranking | Who has the most skills? | experience_rank | metric='skill_count', order=desc -- ranked in Python (not pure Cypher) since dedup logic is required. |  |  |  |
| RANK-006 | Ranking | Who is working on the most projects? | experience_rank | metric='project_count', order=desc. |  |  |  |
| RANK-007 | Ranking | Who has the highest allocation? | experience_rank | metric='allocation', order=desc. |  |  |  |
| RANK-008 | Ranking | Rank employees by experience in AiB & Automation | experience_rank | filters={department:'AiB & Automation'} + metric='experience' -- filters compose with ranking. |  |  |  |
| RANK-009 | Ranking | Top 1 most experienced employee | experience_rank | limit=1 explicit. |  |  |  |
| RANK-010 | Ranking | Top 20 employees by experience | experience_rank | limit=20. |  |  |  |
| RANK-011 | Ranking | Employees with the newest joining seniority | experience_rank | order=asc ('newest' is an ASC keyword synonym for least experience). |  |  |  |
| RANK-012 | Ranking | Senior-most employee in Hyderabad | experience_rank | filters={location:'Hyderabad'}, order=desc, limit=1 ('senior-most' is a DESC keyword). |  |  |  |
| RANK-013 | Ranking | Who has more than 10 years of experience? | experience_rank or employee_search | Likely filters={min_experience:10} via employee_search/attribute_search rather than experience_rank (no ranking/superlative language, just a numeric threshold) -- verify actual routing. |  |  |  |
| RANK-014 | Ranking | Rank employees by experience, ascending | experience_rank | order=asc (explicit 'ascending' keyword). |  |  |  |
| RANK-015 | Ranking | Employees sorted alphabetically | employee_search | Explicitly NOT experience_rank (no rankable metric) -- routes to employee_search, all_employees=true. (Duplicate of ES-016, included here to test ranking-section boundary awareness.) |  |  |  |

### Count Queries

| Test ID | Category | Question / Request | Expected Intent | Expected Behaviour | Actual Result | Status | Remarks |
|---|---|---|---|---|---|---|---|
| CNT-001 | Count Queries | How many employees are there in total? | count_query | filters={}, all_employees likely true, count=N (total headcount). |  |  |  |
| CNT-002 | Count Queries | How many employees work in AiB & Automation? | count_query | filters={department:'AiB & Automation'}, count=N. |  |  |  |
| CNT-003 | Count Queries | How many employees know Python? | count_query | filters={skill:'Python'}, count=N. |  |  |  |
| CNT-004 | Count Queries | How many employees are on Bench? | count_query | filters={project:'Bench'}, count=N. |  |  |  |
| CNT-005 | Count Queries | How many employees report to Anil Kumar Reddy Aduri? | count_query | filters={manager:'Anil Kumar Reddy Aduri'}, count=N. |  |  |  |
| CNT-006 | Count Queries | How many employees are in Hyderabad and know React? | count_query | filters={location:'Hyderabad', skill:'React'}, count=N -- multi-filter AND count. |  |  |  |
| CNT-007 | Count Queries | How many departments are there? | aggregation | Likely aggregation (count_by dimension) rather than count_query, since 'departments' is the counted entity type, not employees -- verify actual routing (count_query counts EMPLOYEES matching filters, not distinct dimension values). |  |  |  |
| CNT-008 | Count Queries | How many projects have employees who know Python? | aggregation | aggregation_type='count_projects_by_skill' -- distinguish from CNT-003 (which counts employees, not projects). |  |  |  |
| CNT-009 | Count Queries | Count of employees in Hyderabad | count_query | filters={location:'Hyderabad'}, count=N (imperative 'count of X' phrasing, not a 'how many' question). |  |  |  |
| CNT-010 | Count Queries | How many employees have no current project? | count_query | filters={max_project_count:0}, count=N. |  |  |  |

### Comparison

| Test ID | Category | Question / Request | Expected Intent | Expected Behaviour | Actual Result | Status | Remarks |
|---|---|---|---|---|---|---|---|
| CMP-001 | Comparison | Compare Chandana J and Ora Vaibhav | comparison | subject_type='employee', aspect='full' (default), subjects=['Chandana J','Ora Vaibhav'], data=[full side-by-side profile per employee]. |  |  |  |
| CMP-002 | Comparison | Compare the allocation of Chandana J and Ora Vaibhav | comparison | aspect='allocation' -- narrowed comparison. |  |  |  |
| CMP-003 | Comparison | Compare the projects of Chandana J and Ora Vaibhav | comparison | aspect='project'. |  |  |  |
| CMP-004 | Comparison | Compare the skills of Chandana J and Ora Vaibhav | comparison | aspect='skills'. |  |  |  |
| CMP-005 | Comparison | Compare the experience of Chandana J and Ora Vaibhav | comparison | aspect='experience'. |  |  |  |
| CMP-006 | Comparison | Compare the departments of Chandana J and Ora Vaibhav | comparison | aspect='department'. |  |  |  |
| CMP-007 | Comparison | Compare the managers of Chandana J and Ora Vaibhav | comparison | aspect='manager'. |  |  |  |
| CMP-008 | Comparison | Compare the roles of Chandana J and Ora Vaibhav | comparison | aspect='role'. |  |  |  |
| CMP-009 | Comparison | Compare AiB & Automation and Data & Analytics departments | comparison | subject_type='department', subjects=['AiB & Automation','Data & Analytics'] -- headcount + top-3 role breakdown via _build_group_comparison(). |  |  |  |
| CMP-010 | Comparison | Compare Chandana J, Ora Vaibhav and P Siva Krishna | comparison | subjects has 3 names -- validation only requires >=2, so 3-way comparison should succeed. |  |  |  |
| CMP-011 | Comparison | Compare departments | employee_search or error | No concrete names given -- per spec this is NOT a valid comparison (requires >=2 concrete names); expect fallback to whatever intent best fits literally, or a GraphRAG fallback, NOT a comparison intent with fabricated subjects. |  |  |  |
| CMP-012 | Comparison | Now compare him with Alice | comparison | Only valid mid-conversation with a prior antecedent for 'him' -- see Conversation Context flows. 'Alice' is not a known employee in this dataset; if no such employee exists, expect a 404-adjacent 'not found' handling for that subject even though the pronoun resolves fine. |  |  |  |

### Graph Traversal

| Test ID | Category | Question / Request | Expected Intent | Expected Behaviour | Actual Result | Status | Remarks |
|---|---|---|---|---|---|---|---|
| TRAV-001 | Graph Traversal | Who are Chandana J's coworkers on the same project? | graph_traversal | traversal_type='coworkers_project', employee='Chandana J'. |  |  |  |
| TRAV-002 | Graph Traversal | Who works with Chandana J? | graph_traversal | Same semantics as TRAV-001 via peer/coworker phrasing. |  |  |  |
| TRAV-003 | Graph Traversal | List employees working on the same project as Chandana J | graph_traversal | traversal_type='coworkers_project'. |  |  |  |
| TRAV-004 | Graph Traversal | Team members of Chandana J | graph_traversal | traversal_type='coworkers_project' -- CRITICAL disambiguation: 'team members OF <a named PERSON>' = coworker/peer framing = graph_traversal (regression-tested bug fix, TEST_PLAN.md #131). Contrast with DEP-005 ('team members IN <department>' = employee_search). |  |  |  |
| TRAV-005 | Graph Traversal | Who has the same manager as Chandana J? | graph_traversal | traversal_type='same_manager', employee='Chandana J'. |  |  |  |
| TRAV-006 | Graph Traversal | Who shares skills with Chandana J? | graph_traversal | traversal_type='shared_skills', employee='Chandana J'. |  |  |  |
| TRAV-007 | Graph Traversal | What projects do Chandana J and Ora Vaibhav work on together? | graph_traversal | traversal_type='connecting_projects', employee='Chandana J', employee2='Ora Vaibhav' -- validation raises ValueError if employee2 is missing. |  |  |  |
| TRAV-008 | Graph Traversal | What connects Chandana J and Ora Vaibhav? | graph_traversal | Same as TRAV-007 via alternate 'what connects' phrasing. |  |  |  |
| TRAV-009 | Graph Traversal | Show employees with similar skills to Chandana J | graphrag (not a router traversal_type) | NOT one of the 4 _VALID_TRAVERSAL_TYPES (coworkers_project/same_manager/shared_skills/connecting_projects) in query_router.py -- this ranked skill-similarity pattern is a GraphRAG-only capability (Text2Cypher few-shot example), so via /chat this likely falls through to the GraphRAG fallback path rather than a native graph_traversal intent. Verify actual routing via /chat AND confirm it works correctly via /graphrag. |  |  |  |
| TRAV-010 | Graph Traversal | Who shares the most skills with Chandana J? | graphrag | Ranked-similarity-with-cutoff pattern -- GraphRAG-only (max(shared_skill_count), ties included), not a native router intent. Test via /graphrag. |  |  |  |

### Conversation Context -- Flow 1 -- Classic profile drill-down

| Test ID | Category | Question / Request | Expected Intent | Expected Behaviour | Actual Result | Status | Remarks |
|---|---|---|---|---|---|---|---|
| CTX-F1-01 | Conversation Context -- Flow 1 -- Classic profile drill-down | Who is Chandana J? | employee_profile | Context updates: employees=['Chandana J'] plus enrichment (her manager/department/location/project auto-added to context). |  |  |  |
| CTX-F1-02 | Conversation Context -- Flow 1 -- Classic profile drill-down | What is her department? | employee_relationship | 'her' resolves to Chandana J via last-employee pronoun rule; relationship='department'. |  |  |  |
| CTX-F1-03 | Conversation Context -- Flow 1 -- Classic profile drill-down | Who is her manager? | employee_relationship | 'her' still resolves to Chandana J; relationship='manager'; context now also remembers this manager as 'last manager mentioned'. |  |  |  |
| CTX-F1-04 | Conversation Context -- Flow 1 -- Classic profile drill-down | Where does she work? | employee_relationship | 'she' resolves to Chandana J; relationship='location'. |  |  |  |
| CTX-F1-05 | Conversation Context -- Flow 1 -- Classic profile drill-down | What is her email? | employee_relationship | relationship='work_email'. |  |  |  |
| CTX-F1-06 | Conversation Context -- Flow 1 -- Classic profile drill-down | Now compare her with Ora Vaibhav | comparison | 'her' resolves to Chandana J; subjects=['Chandana J','Ora Vaibhav'], aspect='full'. |  |  |  |

### Conversation Context -- Flow 2 -- Manager-chain pronoun

| Test ID | Category | Question / Request | Expected Intent | Expected Behaviour | Actual Result | Status | Remarks |
|---|---|---|---|---|---|---|---|
| CTX-F2-01 | Conversation Context -- Flow 2 -- Manager-chain pronoun | Who is Chandana J's manager? | employee_relationship | Context remembers manager as last-manager-mentioned. |  |  |  |
| CTX-F2-02 | Conversation Context -- Flow 2 -- Manager-chain pronoun | How many report to him? | employee_search or count_query | 'report to him' resolves against the LAST MANAGER mentioned (not last employee) -- deliberately distinct pronoun category. Verify it does NOT incorrectly resolve to Chandana J. |  |  |  |

### Conversation Context -- Flow 3 -- Place-like 'there' idiom

| Test ID | Category | Question / Request | Expected Intent | Expected Behaviour | Actual Result | Status | Remarks |
|---|---|---|---|---|---|---|---|
| CTX-F3-01 | Conversation Context -- Flow 3 -- Place-like 'there' idiom | Who works on Bench? | employee_search | Context remembers project='Bench' as last place-like mention. |  |  |  |
| CTX-F3-02 | Conversation Context -- Flow 3 -- Place-like 'there' idiom | How many are there? | count_query | 'there' idiom resolves against the last place-like mention (project > department > location precedence) -> effectively 'how many are on Bench?'. |  |  |  |

### Conversation Context -- Flow 4 -- Bare attribute continuation

| Test ID | Category | Question / Request | Expected Intent | Expected Behaviour | Actual Result | Status | Remarks |
|---|---|---|---|---|---|---|---|
| CTX-F4-01 | Conversation Context -- Flow 4 -- Bare attribute continuation | Who is P Siva Krishna? | employee_profile | Establishes P Siva Krishna as last employee. |  |  |  |
| CTX-F4-02 | Conversation Context -- Flow 4 -- Bare attribute continuation | Show allocations. | employee_relationship | Bare attribute-continuation phrase resolved via exact-phrase dict lookup (Step 0) to 'What is P Siva Krishna's allocation?' with NO explicit subject in the raw text. |  |  |  |

### Conversation Context -- Flow 5 -- Local antecedent guard (should NOT use prior context)

| Test ID | Category | Question / Request | Expected Intent | Expected Behaviour | Actual Result | Status | Remarks |
|---|---|---|---|---|---|---|---|
| CTX-F5-01 | Conversation Context -- Flow 5 -- Local antecedent guard (should NOT use prior context) | Who is Chandana J? | employee_profile | Establishes Chandana J as last employee. |  |  |  |
| CTX-F5-02 | Conversation Context -- Flow 5 -- Local antecedent guard (should NOT use prior context) | Shivani Mahapatra's manager and all her projects? | multi_intent or employee_relationship | 'her' here has a LOCAL antecedent (Shivani Mahapatra, a 2+ capitalized-word proper name earlier in the SAME question) -- must resolve to Shivani Mahapatra, NOT Chandana J from prior turns. This is the _LOCAL_ANTECEDENT_PATTERN guard. |  |  |  |

### Conversation Context -- Flow 6 -- Ambiguous reference short-circuit

| Test ID | Category | Question / Request | Expected Intent | Expected Behaviour | Actual Result | Status | Remarks |
|---|---|---|---|---|---|---|---|
| CTX-F6-01 | Conversation Context -- Flow 6 -- Ambiguous reference short-circuit | Compare Chandana J and Ora Vaibhav | comparison | Both become context antecedents in the same turn's employees list (length 2). |  |  |  |
| CTX-F6-02 | Conversation Context -- Flow 6 -- Ambiguous reference short-circuit | What is her department? | clarification_needed | 'her' now has 2 equally-recent candidates in the last qualifying turn -> ambiguous=True short-circuit BEFORE reaching NLU. Response: {success:false, intent:'clarification_needed', candidates:[...]} on /chat; on /graphrag: {success:true, answer:<clarification text>} (asymmetric success flag -- verify both endpoints). |  |  |  |

### Pronoun Resolution

| Test ID | Category | Question / Request | Expected Intent | Expected Behaviour | Actual Result | Status | Remarks |
|---|---|---|---|---|---|---|---|
| PRON-001 | Pronoun Resolution | What is her department? | graphrag (fallback) | COLD START, no prior turn in this session: resolve_references() is a no-op (ctx.is_empty()); the bare pronoun 'her' reaches NLU, _reject_unresolved_pronouns() raises ValueError; /chat catches this and delegates to GraphRAG rather than a raw 422 -- expect intent='graphrag' in the response, answer likely stating it cannot determine who 'her' refers to. |  |  |  |
| PRON-002 | Pronoun Resolution | Who reports to him? | graphrag (fallback) | Same cold-start pattern as PRON-001 for 'him'. |  |  |  |
| PRON-003 | Pronoun Resolution | What is their allocation? | graphrag (fallback) | Cold-start 'their' with no antecedent. |  |  |  |
| PRON-004 | Pronoun Resolution | What is his role? | employee_relationship (after context) | Run this ONLY after a prior turn in the same session establishes a male-referenced employee as last-mentioned; verify 'his' -> '<name>'s' possessive substitution. |  |  |  |
| PRON-005 | Pronoun Resolution | How many report to them? | graphrag (fallback) or employee_search | Cold-start 'them' -- verify same fallback pattern as PRON-001 applies to 'report(s) to them' phrasing too (not just him/her). |  |  |  |
| PRON-006 | Pronoun Resolution | What is that employee's department? | graphrag (fallback) / employee_relationship (with context) | 'that employee' demonstrative resolves to last employee if context exists, else same cold-start fallback as PRON-001. |  |  |  |
| PRON-007 | Pronoun Resolution | What is that manager's team? | graphrag (fallback) / employee_search (with context) | 'that manager' demonstrative resolves to last manager mentioned if any. |  |  |  |
| PRON-008 | Pronoun Resolution | What is that project's headcount? | graphrag (fallback) / count_query (with context) | 'that project' demonstrative resolves to last project mentioned if any. |  |  |  |
| PRON-009 | Pronoun Resolution | There, who works there? | graphrag (fallback) / employee_search (with context) | 'there' resolved to 'at <project>' or 'in <department/location>' depending on last place-like mention. |  |  |  |
| PRON-010 | Pronoun Resolution | Show her allocations. | graphrag (fallback) / employee_relationship (with context) | Combination of a possessive pronoun AND a bare attribute continuation phrase in one question. |  |  |  |

### Session Context

| Test ID | Category | Question / Request | Expected Intent | Expected Behaviour | Actual Result | Status | Remarks |
|---|---|---|---|---|---|---|---|
| SESS-001 | Session Context | Turn 1 (session_id=sess-A): Who is Chandana J?  ->  Turn 2 (session_id=sess-B): What is her department? | graphrag (fallback) on turn 2 | Different session_id on turn 2 means a brand-new, empty ConversationContext -- 'her' has NO antecedent in sess-B even though sess-A just discussed Chandana J. Must behave identically to a pure cold start (see PRON-001), NOT leak context across sessions. |  |  |  |
| SESS-002 | Session Context | Turn 1 (session_id=sess-C): Who is Chandana J?  ->  POST /context/reset?session_id=sess-C  ->  Turn 2 (session_id=sess-C): What is her department? | graphrag (fallback) on turn 2 | Explicit reset pops sess-C's context entirely; the next .get() creates a fresh empty context -- turn 2's 'her' must be unresolved despite sharing the same session_id as turn 1. |  |  |  |
| SESS-003 | Session Context | POST /context/reset?session_id=nonexistent-session-xyz | N/A (direct REST endpoint) | 200 OK regardless -- reset uses dict.pop(session_id, None), so resetting a session that was never created must NOT error. |  |  |  |
| SESS-004 | Session Context | Turn 1 (session_id=default, omitted): Who is Chandana J?  ->  Turn 2 (session_id=default, omitted): What is her department? | employee_relationship on turn 2 | Omitting session_id on both calls implicitly reuses the shared 'default' session -- context DOES carry over turn-to-turn when session_id is simply never specified. |  |  |  |
| SESS-005 | Session Context | Shared context across endpoints: Turn 1 on /chat (session_id=sess-D): Who is Chandana J?  ->  Turn 2 on /graphrag (session_id=sess-D): What projects is she working on? | graphrag with rewritten question | /chat and /graphrag share the SAME process-wide context_manager singleton -- a session started on /chat must be visible to /graphrag under the same session_id; the internal rewritten question should read 'What projects is Chandana J working on?'. |  |  |  |
| SESS-006 | Session Context | Idle timeout: establish context, wait > 30 minutes (or verify via code reading only, not live wait, per TTL=_SESSION_TTL_SECONDS=1800), then reuse the same session_id with a pronoun. | graphrag (fallback) | TTL is enforced lazily on next .get() access, not via background sweep -- after 30+ minutes idle, the session is dropped and recreated fresh; a pronoun sent after expiry must behave as cold-start. NOTE: this test requires either an actual 30-min wait or code-level verification only -- mark as long-running/optional in execution. |  |  |  |
| SESS-007 | Session Context | 9th turn in one session (session_id=sess-E) referencing the entity established in turn 1 | graphrag (fallback) likely | The rolling context window is deque(maxlen=8) -- turn 9 silently evicts turn 1's data. If turn 1 established the only mention of an entity and turns 2-9 never re-mention it, by turn 9 (which is itself being appended) turn 1 may already be evicted; a pronoun expecting turn-1's entity may then fail to resolve. Construct 9 sequential turns and verify eviction behavior at turn 9/10. |  |  |  |

### GraphRAG

| Test ID | Category | Question / Request | Expected Intent | Expected Behaviour | Actual Result | Status | Remarks |
|---|---|---|---|---|---|---|---|
| GRAG-001 | GraphRAG | Who works in AiB & Automation? | graphrag | 200 OK. {success:true, question:..., answer:<plain sentence + dash-bulleted names>}. Exercises the department few-shot example directly. |  |  |  |
| GRAG-002 | GraphRAG | What is Chandana J's role? | graphrag | Plain-property few-shot example -- single conversational sentence answer, no bullets (single record). |  |  |  |
| GRAG-003 | GraphRAG | who is chandana j's manager | graphrag | Lowercase, no punctuation -- grammar/lowercase tolerance few-shot example. |  |  |  |
| GRAG-004 | GraphRAG | Who reports to Anil Kumar Reddy Aduri? | graphrag | Reverse-direction manager lookup. |  |  |  |
| GRAG-005 | GraphRAG | what skills does ora vaibhav have | graphrag | Full skill profile -- answer should have headed sections (Primary/Secondary/Trained Skills), empty/NA-only categories skipped. |  |  |  |
| GRAG-006 | GraphRAG | Who knows Python and React? | graphrag | Two-skill AND via Cypher, not the router's skill_comparison -- verify GraphRAG path independently produces the correct intersection. |  |  |  |
| GRAG-007 | GraphRAG | Who knows Java or Spring but not Hibernate? | graphrag | OR-group + NOT combination few-shot example. |  |  |  |
| GRAG-008 | GraphRAG | Who has Python, SQL, and JavaScript? | graphrag | Three-skill AND. |  |  |  |
| GRAG-009 | GraphRAG | Who works in AiB & Automation and knows Python? | graphrag | Department+Skill combo. |  |  |  |
| GRAG-010 | GraphRAG | Find Hyderabad employees with Python or Generative AI | graphrag | Location+Skill-OR combo. |  |  |  |
| GRAG-011 | GraphRAG | Which employees are in Hyderabad? | graphrag | Location alone (LOCATED_IN). |  |  |  |
| GRAG-012 | GraphRAG | Who works on Bench? | graphrag | Current project / Bench lookup -- CONTAINS 'bench' match, would also match hypothetical future names like 'Internal Bench Pool' or 'Bench-India' if such a value existed live. |  |  |  |
| GRAG-013 | GraphRAG | What previous projects has Chandana J worked on? | graphrag | Previous project lookup. |  |  |  |
| GRAG-014 | GraphRAG | Which employees previously worked on FAB AIDA? | graphrag | Reverse-direction previous-project lookup. |  |  |  |
| GRAG-015 | GraphRAG | Tell me about Chandana J | graphrag | Full profile via multi-relationship OPTIONAL MATCH. |  |  |  |
| GRAG-016 | GraphRAG | How many employees know Python? | graphrag | COUNT(DISTINCT e) by skill. |  |  |  |
| GRAG-017 | GraphRAG | What is Chandana J's work email? | graphrag | Always maps to Employee.Work Email (never .Email) in the GraphRAG Cypher path. |  |  |  |
| GRAG-018 | GraphRAG | Who is P Siva Krishna's PM? | graphrag | PM lookup, reads r.PM off WORKS_ON. |  |  |  |
| GRAG-019 | GraphRAG | Show PMs on Bench | graphrag | PM lookup by project. |  |  |  |
| GRAG-020 | GraphRAG | Who is Unallocated? | graphrag | Allocation-status-only query -- numeric threshold parsed via toInteger(replace(...,'%','')). |  |  |  |
| GRAG-021 | GraphRAG | Which employees have allocation greater than 75%? | graphrag | Numeric allocation threshold example. |  |  |  |
| GRAG-022 | GraphRAG | List employees working on the same project as Chandana J | graphrag | Coworkers-on-same-project self-join. |  |  |  |
| GRAG-023 | GraphRAG | Which employees under Anil Kumar Reddy Aduri know Python? | graphrag | Manager+Skill combo. |  |  |  |
| GRAG-024 | GraphRAG | Show employees with similar skills to Chandana J | graphrag | Ranked skill-similarity family (GraphRAG-only capability, not a router traversal_type) -- ORDER BY shared_skill_count DESC. |  |  |  |
| GRAG-025 | GraphRAG | Who shares the most skills with Chandana J? | graphrag | Narrowed to max(shared_skill_count) with ties included. |  |  |  |
| GRAG-026 | GraphRAG | Who has at least 3 skills in common with Chandana J? | graphrag | Explicit WHERE shared_skill_count >= 3 cutoff. |  |  |  |
| GRAG-027 | GraphRAG | Find Software Engineers with Generative AI skills | graphrag | Job Title+Skill combo (exact equality on Job Title). |  |  |  |
| GRAG-028 | GraphRAG | Who in Hyderabad reports to Anil Kumar Reddy Aduri? | graphrag | 3-hop multi-way combo: Location+Manager. |  |  |  |
| GRAG-029 | GraphRAG | Who in AiB & Automation has worked on project FAB AIDA? | graphrag | 3-hop multi-way combo: Department+WorkedOn. |  |  |  |
| GRAG-030 | GraphRAG | What is Chandana J's bench start date? | graphrag | Negative example -- this property doesn't exist; expect a literal 'note' explaining unavailability surfaced verbatim, NOT a fabricated date and NOT a query against PreviousProject.Start Date. |  |  |  |
| GRAG-031 | GraphRAG | Tell me about Chandana | graphrag | Partial/first-name-only CONTAINS fallback, full profile. |  |  |  |
| GRAG-032 | GraphRAG | Who is Shivani manager | graphrag | Partial name + manager, ungrammatical phrasing (missing possessive 's). |  |  |  |
| GRAG-033 | GraphRAG | whos reporting manager of siva | graphrag | Lowercase + grammar-tolerant + partial name (word-order-inverted) -- stress test for the CONTAINS fallback and synonym mapping together. |  |  |  |
| GRAG-034 | GraphRAG |  | N/A - empty question | Empty query -> graphrag_service.ask_graphrag() returns 'Please ask a non-empty question.' WITHOUT an LLM call. NOTE: /graphrag endpoint itself enforces Query(min_length=1) via FastAPI/Pydantic, so a truly empty string will 422 BEFORE reaching ask_graphrag() -- verify which layer actually intercepts this (endpoint validation vs. service-level guard) since both exist. |  |  |  |
| GRAG-035 | GraphRAG | asdkfjaslkdfj random gibberish not related to anything | graphrag | Off-schema/nonsensical question -- no dedicated handling beyond the system instruction to 'say so plainly instead of guessing'; verify the answer does not hallucinate an employee or fact. |  |  |  |

### Multi-hop Queries

| Test ID | Category | Question / Request | Expected Intent | Expected Behaviour | Actual Result | Status | Remarks |
|---|---|---|---|---|---|---|---|
| MHOP-001 | Multi-hop Queries | Find employees who report to the manager of Chandana J | graph_traversal or multi_intent | Requires resolving Chandana J's manager first, then all direct reports of that manager (effectively 'same_manager' traversal from Chandana J's perspective) -- verify whether this routes to traversal_type='same_manager' or needs a two-step multi_intent breakdown. |  |  |  |
| MHOP-002 | Multi-hop Queries | Find employees in the same department as Chandana J | employee_search (2-step) or graph_traversal | No native 'same_department' traversal_type exists in _VALID_TRAVERSAL_TYPES (only coworkers_project/same_manager/shared_skills/connecting_projects) -- verify actual behavior: likely requires the client/LLM to resolve her department first then filter, or falls to GraphRAG. |  |  |  |
| MHOP-003 | Multi-hop Queries | Find employees with the same current project as Chandana J | graph_traversal | traversal_type='coworkers_project' -- directly supported, see TRAV-001/TRAV-003. |  |  |  |
| MHOP-004 | Multi-hop Queries | Find employees with the same previous project as Chandana J | NOT SUPPORTED as a native traversal | IMPORTANT GAP identified in code analysis: neo4j_service.py has NO find_employees_same_previous_project peer-traversal method -- only 'who worked on named project X' lookup exists (get_employees_by_previous_project), not 'find peers who share MY previous project'. Expect this to fail natively via /chat (likely falls to GraphRAG fallback) -- explicitly verify whether GraphRAG's Text2Cypher can still answer it ad hoc even without a dedicated method. |  |  |  |
| MHOP-005 | Multi-hop Queries | Who in AiB & Automation knows React, works on Bench and is in Hyderabad? | employee_search | 4-dimension AND (department+skill+project+location) -- confirmed supported composable filter chain per TEST_PLAN.md item #85 (already regression-tested live). |  |  |  |
| MHOP-006 | Multi-hop Queries | React developers in AiB & Automation under Anil Kumar Reddy Aduri on Bench | employee_search | department+skill+manager+project 4-way combo, different phrasing structure (adjective-style 'React developers' -> skill filter, not role filter). |  |  |  |
| MHOP-007 | Multi-hop Queries | Who in AiB & Automation reports to Anil Kumar Reddy Aduri? | employee_search | Department+Manager combo. |  |  |  |
| MHOP-008 | Multi-hop Queries | Who in Hyderabad has worked on FAB AIDA and knows Python? | employee_search or graphrag | 3-way combo: Location+WorkedOn(previous_project)+Skill -- one of the confirmed GraphRAG multi-hop few-shot patterns; verify router (/chat) handles it with the same correctness as /graphrag. |  |  |  |
| MHOP-009 | Multi-hop Queries | What connects Chandana J and Ora Vaibhav? | graph_traversal | traversal_type='connecting_projects' -- see TRAV-008. |  |  |  |
| MHOP-010 | Multi-hop Queries | Who else reports to Chandana J's manager? | multi_intent or graph_traversal | 2-hop: Chandana J -> her manager -> that manager's other reports (excluding Chandana J). Verify actual routing/exclusion behavior. |  |  |  |
| MHOP-011 | Multi-hop Queries | Find employees who work with Chandana J and also know React | graph_traversal or multi_intent | Combines coworkers_project traversal with an additional skill filter on the result set -- verify whether this is supported as a single intent or requires multiple turns. |  |  |  |
| MHOP-012 | Multi-hop Queries | Who in AiB & Automation knows Python and React but not Angular? | skill_comparison | Department filter + skill AND + skill NOT, combined -- regression-tested live per TEST_PLAN.md #161 (complex OR/AND/NOT inside multi-hop filter combination). |  |  |  |
| MHOP-013 | Multi-hop Queries | Who works in AiB & Automation and knows React or Python? | employee_search or skill_comparison | Complex OR inside multi-hop (department AND (skillA OR skillB)) -- per TEST_PLAN.md #165, confirmed regression-tested live; verify exact filter shape used. |  |  |  |
| MHOP-014 | Multi-hop Queries | Show employees with similar skills to Chandana J who are also in Hyderabad | graphrag (likely) | Combines the GraphRAG-only ranked-similarity pattern with an additional location constraint -- not a native router capability; verify via /graphrag only. |  |  |  |
| MHOP-015 | Multi-hop Queries | Which employees under Anil Kumar Reddy Aduri know Python? | employee_search | Manager+Skill combo (2 phrasings exist in GraphRAG examples; verify router /chat handles the equivalent 'who reports to Anil Kumar Reddy Aduri and knows Python?' identically). |  |  |  |

### Multi-intent Queries

| Test ID | Category | Question / Request | Expected Intent | Expected Behaviour | Actual Result | Status | Remarks |
|---|---|---|---|---|---|---|---|
| MINT-001 | Multi-intent Queries | Who is Chandana J and who is her manager? | multi_intent | intents=[employee_profile(Chandana J), employee_relationship(Chandana J, manager)] -- 2 distinct sub-intents, each independently validated; each result appears in results[]. |  |  |  |
| MINT-002 | Multi-intent Queries | Show Chandana J's profile and her current project | multi_intent | intents=[employee_profile, employee_relationship(project)]. |  |  |  |
| MINT-003 | Multi-intent Queries | Show all previous projects and the employee count | aggregation (collapsed, NOT multi_intent) | IMPORTANT: per the collapse guard, if the LLM splits this into list_previous_projects + rank_previous_projects/employee_counts (same project-kind), the router collapses to a SINGLE previous_project_employee_counts aggregation intent -- must NOT surface as multi_intent for this specific phrasing. |  |  |  |
| MINT-004 | Multi-intent Queries | Top 5 current projects and employees in Bench | multi_intent | intents=[aggregation(rank_projects, limit=5), employee_search(filters={project:'Bench'})] -- genuinely MIXED sub-intent types (aggregation + search) must NOT be collapsed (collapse guard only applies to same-kind project aggregations). |  |  |  |
| MINT-005 | Multi-intent Queries | Who reports to Anil Kumar Reddy Aduri and what are their skills? | multi_intent or employee_search+attribute overlay | Verify whether this becomes multi_intent[employee_search, attribute_search] or a single employee_search with an attribute add-on -- report actual shape. |  |  |  |
| MINT-006 | Multi-intent Queries | What is Chandana J's department and who is her manager? | multi_intent | intents=[employee_relationship(department), employee_relationship(manager)] for the same employee. |  |  |  |
| MINT-007 | Multi-intent Queries | How many employees are in AiB & Automation and who is the department's most senior employee? | multi_intent | intents=[count_query, experience_rank] -- mixed count + ranking for the same department filter. |  |  |  |
| MINT-008 | Multi-intent Queries | Which department has the most employees and which skill is most common? | multi_intent | intents=[aggregation(rank_departments, extremum), aggregation(rank_skills, extremum)] -- two independent aggregation dimensions, must NOT be collapsed (different dimension kinds). |  |  |  |
| MINT-009 | Multi-intent Queries | Compare Chandana J and Ora Vaibhav and tell me who has more experience | multi_intent or comparison(aspect=experience) | Verify whether this resolves as a single comparison(aspect='experience') or splits into comparison + experience_rank sub-intents. |  |  |  |
| MINT-010 | Multi-intent Queries | Who is P Siva Krishna, what is his role, and what is his email? | multi_intent | 3 sub-intents: employee_profile + employee_relationship(role) + employee_relationship(work_email) -- verify all 3 survive validation and appear in results[]. |  |  |  |
| MINT-011 | Multi-intent Queries | List all current projects and all previous projects | multi_intent | intents=[aggregation(list_current_projects), aggregation(list_previous_projects)] -- different project KINDS (current vs previous), must NOT be collapsed together (collapse guard only applies within the SAME kind). |  |  |  |
| MINT-012 | Multi-intent Queries | One sub-intent invalid: Show Zzz-Fake-Employee's profile and Chandana J's manager | multi_intent (partial failure) | If one sub-intent fails validation/resolution (fake employee not found) while the other succeeds, expect the FAILING sub-result to carry an inline {'intent':..., 'error':...} while Chandana J's manager sub-result still returns normally -- overall request still 200 OK, never fails wholesale for one bad sub-intent. |  |  |  |

### Error Handling

| Test ID | Category | Question / Request | Expected Intent | Expected Behaviour | Actual Result | Status | Remarks |
|---|---|---|---|---|---|---|---|
| ERR-001 | Error Handling | Who is Xyzabc Notarealperson? | employee_profile | 404 Not Found. detail = fuzzy-match hint if any candidate scores acceptably close, else "Employee 'Xyzabc Notarealperson' not found". |  |  |  |
| ERR-002 | Error Handling | GET /chat?question=ab | N/A -- FastAPI validation | 422 Unprocessable Entity -- question fails min_length=3 Pydantic constraint before any app code runs. |  |  |  |
| ERR-003 | Error Handling | GET /graphrag?question= | N/A -- FastAPI validation | 422 Unprocessable Entity -- empty question fails min_length=1 on /graphrag (stricter than needed to trigger the internal 'Please ask a non-empty question.' guard, which is effectively unreachable via HTTP given this validation). |  |  |  |
| ERR-004 | Error Handling | What role did Chandana J have on Nonexistent Project Z? | employee_relationship | 200 OK but project_matched=False in underlying data -- answer states the project isn't among her previous projects; must NOT silently substitute Job Title or 404. |  |  |  |
| ERR-005 | Error Handling | GET /rank/nonexistent_dimension | N/A -- direct REST endpoint | 422 Unprocessable Entity -- db.rank_dimension raises ValueError for unknown dimension, re-raised as HTTPException(422). |  |  |  |
| ERR-006 | Error Handling | GET /rank/department?limit=0 | N/A -- direct REST endpoint | 422 Unprocessable Entity -- FastAPI's own Query(ge=1, le=50) constraint rejects limit=0 automatically (not custom app logic). |  |  |  |
| ERR-007 | Error Handling | GET /rank/department?limit=51 | N/A -- direct REST endpoint | 422 Unprocessable Entity -- exceeds le=50 constraint. |  |  |  |
| ERR-008 | Error Handling | What projects do Chandana J and Zzz-Fake-Person work on together? | graph_traversal | traversal_type='connecting_projects' with one valid + one invalid employee2 -- verify actual error behavior: likely 404 'Employee(s) not found' since employee2 doesn't resolve, OR an empty connecting-projects result if the invalid name is silently treated as no-match. |  |  |  |
| ERR-009 | Error Handling | Compare Chandana J and Zzz-Fake-Person | comparison | One of two subjects doesn't resolve -- verify whether 'missing' field in the comparison response lists the unresolved subject while 'data' still contains Chandana J's side, or whether the whole request 404s. |  |  |  |
| ERR-010 | Error Handling | A completely nonsensical question with no relation to any employee, project, or department whatsoever, just random words strung together for testing purposes only zzz qqq xkcd | graphrag (fallback) | NLU likely raises ValueError (no recognizable intent) -> /chat delegates to GraphRAG -> intent='graphrag', answer should state it cannot find relevant information, NOT crash or 500. |  |  |  |
| ERR-011 | Error Handling | GET /department/Zzz-Nonexistent-Department | N/A -- direct REST endpoint | 200 OK (NOT 404) -- {department:'Zzz-Nonexistent-Department', employees:[]}. Direct dimension-lookup endpoints return empty lists rather than 404 for unknown values. |  |  |  |
| ERR-012 | Error Handling | What role did Chandana J have on FAB AIDA? (simulate Azure OpenAI outage) | employee_relationship | If the underlying Azure OpenAI call fails (503 from llm_service.py): /chat's employee_profile/relationship-adjacent paths surface HTTPException(503, 'AI service is temporarily unavailable') to the client; /graphrag would instead convert the same failure into a 500 JSONResponse via its outer catch-all. This is an infra-fault-injection test -- exercise only if a controlled way to simulate the outage is available; otherwise mark as untestable in this environment and note it. |  |  |  |
| ERR-013 | Error Handling | Show me team members of AiB & Automation who also report to a fake nonexistent manager XyzManager123 | employee_search | filters={department:'AiB & Automation', manager:'XyzManager123'} -- unresolved filter VALUE (as opposed to an unresolved employee NAME) should NOT 404; expect count=0 with a friendly empty-result message, consistent with DEP-004/LOC-002 zero-result handling. |  |  |  |

### Boundary Cases

| Test ID | Category | Question / Request | Expected Intent | Expected Behaviour | Actual Result | Status | Remarks |
|---|---|---|---|---|---|---|---|
| BND-001 | Boundary Cases | GET /chat?question=abc | N/A | 200/expected -- exactly 3 characters, the minimum allowed length; must NOT 422. |  |  |  |
| BND-002 | Boundary Cases | GET /chat?question=ab | N/A | 422 -- exactly 2 characters, one below the minimum; must fail validation. |  |  |  |
| BND-003 | Boundary Cases | A 500-character-exactly question padded with repeated relevant words about Chandana J's department manager project skills experience allocation location role email previous projects current projects work email allocation percentage total experience internal experience client project number reporting manager job title designation position... | varies | Exactly at the max_length=500 boundary for /chat -- must succeed (not 422). Construct the literal string to be precisely 500 chars before running. |  |  |  |
| BND-004 | Boundary Cases | A 501-character question (one character over the /chat limit) | N/A | 422 -- exceeds max_length=500. |  |  |  |
| BND-005 | Boundary Cases | GET /rank/department?limit=1 | N/A | 200 -- exactly at the lower Query bound (ge=1). |  |  |  |
| BND-006 | Boundary Cases | GET /rank/department?limit=50 | N/A | 200 -- exactly at the upper Query bound (le=50). |  |  |  |
| BND-007 | Boundary Cases | Top 0 departments by employee count | aggregation | Semantically odd 'top 0' phrasing -- verify whether limit=0 is passed through literally (returning zero rankings) or is coerced/rejected somewhere in the pipeline. |  |  |  |
| BND-008 | Boundary Cases | Top 9999 current projects by headcount | aggregation | Enormous explicit N -- limit should just pass through to Cypher's LIMIT clause (no server-side cap observed in the analysis); verify no timeout/performance issue and that the result set is simply every current project (bounded naturally by data size). |  |  |  |
| BND-009 | Boundary Cases | Who knows ? | employee_search or graphrag fallback | Skill filter value effectively empty/whitespace after 'knows' -- verify the router doesn't crash on an empty extracted filter value; likely falls to GraphRAG or returns a clarification-style response. |  |  |  |
| BND-010 | Boundary Cases | Employees with exactly 0 skills | employee_search | filters={min_skill_count:0, max_skill_count:0} -- boundary of the relationship-count filter family; verify 0 is handled distinctly from 'no filter provided'. |  |  |  |
| BND-011 | Boundary Cases | Employees with allocation exactly 100% | employee_search | filters={min_allocation:100, max_allocation:100} -- upper boundary of percentage range. |  |  |  |
| BND-012 | Boundary Cases | Employees with allocation exactly 0% | employee_search | filters={min_allocation:0, max_allocation:0} -- lower boundary; distinguish from max_project_count:0 ('no project') semantics -- 0% allocation with a project assigned is a different case worth confirming. |  |  |  |

### Project Name Matching

| Test ID | Category | Question / Request | Expected Intent | Expected Behaviour | Actual Result | Status | Remarks |
|---|---|---|---|---|---|---|---|
| PNM-001 | Project Name Matching | Who works on Bench? | employee_search | Exact-lowercased CONTAINS 'bench' match against Current Project. |  |  |  |
| PNM-002 | Project Name Matching | Who works on bench? | employee_search | Lowercase input -- case-insensitivity confirmed (toLower on both sides). |  |  |  |
| PNM-003 | Project Name Matching | Who works on BENCH? | employee_search | All-uppercase input -- same case-insensitivity guarantee. |  |  |  |
| PNM-004 | Project Name Matching | Who works on Benc? | employee_search | Truncated/misspelled project name -- verify fuzzy/partial matching behavior for PROJECT names specifically (EntityResolver.resolve_filter_value covers department/location/manager/role/project via bidirectional CONTAINS + first-token match, but explicitly passes skill/previous_project through unchanged -- confirm 'project' is in the resolved set and behaves as documented). |  |  |  |
| PNM-005 | Project Name Matching | Who works on Fab Aida? | employee_search or GraphRAG | Different casing of a real previous-project name (FAB AIDA) supplied as a CURRENT project filter -- verify whether this correctly resolves as previous_project via context, or is misrouted since 'Fab Aida' as typed doesn't literally say 'previously'. |  |  |  |
| PNM-006 | Project Name Matching | Who is part of the Bench-India project? | employee_search | DATA-DEPENDENT: only meaningful if 'Bench-India' exists as a distinct CurrentProject value in the live dataset. Per neo4j_service.py's documented behavior, dimension values are NEVER normalized/merged/deduplicated beyond exact string equality -- 'Bench' and 'Bench-India' must remain fully separate entities if both exist. Run GET /rank/project (or /project/Bench vs /project/Bench-India) first to confirm live values before asserting pass/fail. |  |  |  |
| PNM-007 | Project Name Matching | Who is part of the Bench India project (no hyphen)? | employee_search | DATA-DEPENDENT variant of PNM-006 testing a spacing/punctuation variant ('Bench India' vs 'Bench-India') -- same non-merge guarantee should apply if this exact string exists as its own value; otherwise expect 0 results distinct from Bench/Bench-India. |  |  |  |
| PNM-008 | Project Name Matching | Who is working on Fresher Training? | employee_search | DATA-DEPENDENT: 'Fresher Training' is not confirmed present in the live dataset from static analysis alone. Verify actual live values via GET /rank/project before running; if present, confirm it is treated as a fully distinct value from any 'Not Applicable' placeholder (which per _SKILL_IGNORE_VALUES analysis is only special-cased for SKILL fields as 'na'/'n/a'/'null'/'none'/'-' -- the literal phrase 'Not Applicable' as a PROJECT value would NOT be auto-filtered anywhere in the analyzed code). |  |  |  |

### Current Project Ranking

| Test ID | Category | Question / Request | Expected Intent | Expected Behaviour | Actual Result | Status | Remarks |
|---|---|---|---|---|---|---|---|
| CPR-001 | Current Project Ranking | Top 1 current project by headcount | aggregation | aggregation_type='rank_projects', limit=1, order=desc. |  |  |  |
| CPR-002 | Current Project Ranking | Top 5 current projects by headcount | aggregation | limit=5, order=desc. |  |  |  |
| CPR-003 | Current Project Ranking | Top 20 current projects by headcount | aggregation | limit=20, order=desc -- likely returns every current project if fewer than 20 distinct values exist in this dataset. |  |  |  |
| CPR-004 | Current Project Ranking | Bottom 5 current projects by headcount | aggregation | limit=5, order=asc. |  |  |  |
| CPR-005 | Current Project Ranking | Rank all current projects by headcount | aggregation | limit=None ('all', no explicit N + ranking language present without a specific top/bottom count) -- default-to-all behavior specific to project dimensions (unlike department/manager/skill/location/role which default limit=10). |  |  |  |
| CPR-006 | Current Project Ranking | Which current project has the most employees? | aggregation | extremum=true -- ALL projects tied at the max headcount. |  |  |  |
| CPR-007 | Current Project Ranking | Which current project has the fewest employees? | aggregation | extremum=true, order=asc. |  |  |  |
| CPR-008 | Current Project Ranking | Current project employee counts, no ranking | aggregation | aggregation_type='current_project_employee_counts' -- bare count language, zero ranking signal -- must NOT be routed to rank_projects. |  |  |  |

### Previous Project Ranking

| Test ID | Category | Question / Request | Expected Intent | Expected Behaviour | Actual Result | Status | Remarks |
|---|---|---|---|---|---|---|---|
| PPR-001 | Previous Project Ranking | Top 1 previous project by headcount | aggregation | limit=1, order=desc. |  |  |  |
| PPR-002 | Previous Project Ranking | Top 5 previous projects by headcount | aggregation | limit=5, order=desc. |  |  |  |
| PPR-003 | Previous Project Ranking | Top 20 previous projects by headcount | aggregation | limit=20, order=desc. |  |  |  |
| PPR-004 | Previous Project Ranking | Bottom 5 previous projects by headcount | aggregation | limit=5, order=asc. |  |  |  |
| PPR-005 | Previous Project Ranking | Rank all previous projects by headcount | aggregation | limit=None ('all' default behavior for previous-project dimension, same as current-project ranking). |  |  |  |
| PPR-006 | Previous Project Ranking | Which previous project had the most employees? | aggregation | extremum=true. |  |  |  |
| PPR-007 | Previous Project Ranking | Which previous project had the fewest employees? | aggregation | extremum=true, order=asc. |  |  |  |
| PPR-008 | Previous Project Ranking | Previous project employee counts, no ranking | aggregation | aggregation_type='previous_project_employee_counts' -- bare count language, must NOT route to rank_previous_projects. |  |  |  |

### Edge Cases

| Test ID | Category | Question / Request | Expected Intent | Expected Behaviour | Actual Result | Status | Remarks |
|---|---|---|---|---|---|---|---|
| EDGE-001 | Edge Cases | Who is Zzzabc Qqrandom? | employee_profile | Unknown employee -- 404, no crash, no fabricated profile. |  |  |  |
| EDGE-002 | Edge Cases | Who works on Zzz-Totally-Fake-Project-9000? | employee_search | Unknown project -- 200 OK, count=0, friendly message, NOT an error. |  |  |  |
| EDGE-003 | Edge Cases | Who is Chnadana J? | employee_profile | Misspelled employee (transposition) -- fuzzy resolution should still succeed (ratio >= 0.72). |  |  |  |
| EDGE-004 | Edge Cases | Who is Chadnana Jay? | employee_profile | Heavier misspelling with an added token -- verify whether fuzzy score still clears the 0.72 threshold or falls back to 'not found'/suggestions. |  |  |  |
| EDGE-005 | Edge Cases | Who works on Fabb Aidaa? | employee_search or graphrag | Misspelled project name -- verify project-name fuzzy/partial resolution behavior (see PNM-004). |  |  |  |
| EDGE-006 | Edge Cases | What is her department? | graphrag (fallback) | Pronoun with absolutely no context (cold session) -- see PRON-001. |  |  |  |
| EDGE-007 | Edge Cases | Who is Chandana? | employee_profile | Multiple-similar-names risk: if more than one employee's full name contains 'Chandana' as a token, expect is_ambiguous=True with a 'Did you mean?' candidate list rather than a silent wrong match; if only 'Chandana J' matches, expect a clean partial-match resolution. Verify actual live-data outcome. |  |  |  |
| EDGE-008 | Edge Cases | Who is Siva? | employee_profile | Same ambiguity risk as EDGE-007 for a common short name fragment ('P Siva Krishna' vs any other 'Siva*' employee) -- verify actual candidate count in live data. |  |  |  |
| EDGE-009 | Edge Cases | Who is part of the Bench-India project? | employee_search | See PNM-006 -- data-dependent near-duplicate-value test; Bench and Bench-India (if both exist) must never be merged/conflated by any fuzzy logic. |  |  |  |
| EDGE-010 | Edge Cases | Who is working on Fresher Training versus Not Applicable? | employee_search or graphrag | Data-dependent compound edge case pairing two potentially-placeholder-like project values -- verify these are NOT collapsed into one bucket and that 'Not Applicable' (if literally present as a project value) is treated as real data, not silently filtered (unlike the SKILL ignore-list which DOES filter 'na'/'n/a'/'null'/'none'/'-' but not the full phrase 'not applicable'). |  |  |  |
| EDGE-011 | Edge Cases | Top 1 department by employee count | aggregation | Smallest meaningful Top-N -- limit=1. |  |  |  |
| EDGE-012 | Edge Cases | Top 5 departments by employee count | aggregation | limit=5. |  |  |  |
| EDGE-013 | Edge Cases | Top 20 departments by employee count | aggregation | Given only 6 confirmed live departments, 'top 20' should just return all 6 (limit exceeds available distinct values) -- verify no error, no padding with fake rows. |  |  |  |
| EDGE-014 | Edge Cases | Bottom 5 skills by employee count | aggregation | order=asc, limit=5. |  |  |  |
| EDGE-015 | Edge Cases | List all current projects | aggregation | aggregation_type='list_current_projects', unlimited. |  |  |  |
| EDGE-016 | Edge Cases | List all previous projects | aggregation | aggregation_type='list_previous_projects', unlimited. |  |  |  |
| EDGE-017 | Edge Cases | Could you please tell me, if you don't mind, who exactly is currently employed in the AiB & Automation department and additionally happens to possess working knowledge of the React JavaScript library, and also, separately, whether any of them are presently allocated to the Bench project at this point in time? | employee_search or multi_intent | Very long, verbose, multiply-nested natural-language question -- verify the filter extraction (department+skill+project) still succeeds cleanly despite heavy conversational padding, and that no predicate-stripping regex accidentally truncates a real filter value. |  |  |  |
| EDGE-018 | Edge Cases | yo who dis chandana j work for | employee_relationship or graphrag | Highly informal/slang phrasing -- verify graceful handling ('work for' likely maps to manager or department) rather than a crash or nonsensical GraphRAG answer. |  |  |  |
| EDGE-019 | Edge Cases | CHANDANA J MANAGER?? | employee_relationship | All-caps with trailing punctuation noise -- case-insensitivity and normalization should still route correctly. |  |  |  |
| EDGE-020 | Edge Cases | whos the mgr of chandana j | employee_relationship | Abbreviation ('whos', 'mgr') -- exercises QueryNormalizer's regex expansions (who's/whos -> who is; mgr -> manager) before intent extraction. |  |  |  |
| EDGE-021 | Edge Cases | curr proj of chandana j | employee_relationship | Abbreviation 'curr proj' -> 'current project' expansion. |  |  |  |
| EDGE-022 | Edge Cases | chandana j dept | employee_relationship | Abbreviation 'dept' -> 'department' expansion. |  |  |  |
| EDGE-023 | Edge Cases | Who   is    Chandana   J  ? | employee_profile | Excess internal whitespace -- QueryNormalizer collapses multiple whitespace; must resolve identically to EP-001. |  |  |  |
| EDGE-024 | Edge Cases | Who is chandana j's reporting mgr | employee_relationship | 'reporting mgr' -> 'reporting manager' expansion, relationship='manager'. |  |  |  |
| EDGE-025 | Edge Cases | React developers | employee_search | '<Skill> developers' NEVER maps to a role/job-title filter -- always filters={skill:'React'}, never filters={role:'React developer'}. |  |  |  |
| EDGE-026 | Edge Cases | Python programmers in Hyderabad | employee_search | Same skill-not-role rule combined with a location filter -- filters={skill:'Python', location:'Hyderabad'}. |  |  |  |
| EDGE-027 | Edge Cases | All Python developers | employee_search | Combination of the skill-developer rule with an 'all' qualifier -- verify all_employees is NOT set true here (a skill filter IS present, so this must remain a genuine filtered search, not a request for every employee). |  |  |  |

### API - /chat

| Test ID | Category | Question / Request | Expected Intent | Expected Behaviour | Actual Result | Status | Remarks |
|---|---|---|---|---|---|---|---|
| API-CHAT-001 | API - /chat | GET /chat?question=Who%20is%20Chandana%20J%3F | employee_profile | Status 200. Body: {success:true, intent:'employee_profile', message:..., employee:'Chandana J', answer:'<free text>'}. |  |  |  |
| API-CHAT-002 | API - /chat | GET /chat?question=Who%20knows%20Python%3F&profiles=true | employee_search | Status 200. Body includes both employees[] and profiles[] (full profile per employee) since profiles=true was passed. |  |  |  |
| API-CHAT-003 | API - /chat | GET /chat?question=Who%20is%20Chandana%20J%3F&session_id=demo-session-1 | employee_profile | Status 200, and this call also seeds demo-session-1's conversation context for subsequent pronoun-resolution calls. |  |  |  |
| API-CHAT-004 | API - /chat | GET /chat?question=ab | N/A - validation | Status 422 -- question below min_length=3. |  |  |  |
| API-CHAT-005 | API - /chat | GET /chat?question=Who%20is%20Zzzabc%20Qqrandom%3F | employee_profile | Status 404 -- {detail:"Employee 'Zzzabc Qqrandom' not found"} or a Did-you-mean hint. |  |  |  |
| API-CHAT-006 | API - /chat | GET /chat?question=Compare%20Chandana%20J%20and%20Ora%20Vaibhav | comparison | Status 200. Body: {success:true, intent:'comparison', subject_type:'employee', aspect:'full', subjects:['Chandana J','Ora Vaibhav'], missing:[], data:[...], answer:...}. |  |  |  |
| API-CHAT-007 | API - /chat | GET /chat?question=Who%20are%20Chandana%20J%27s%20coworkers%20on%20the%20same%20project%3F | graph_traversal | Status 200. Body: {success:true, intent:'graph_traversal', traversal_type:'coworkers_project', employee:'Chandana J', related:[...], count:N}. |  |  |  |
| API-CHAT-008 | API - /chat | GET /chat?question=Which%20department%20has%20the%20most%20employees%3F | aggregation | Status 200. Body: {success:true, intent:'aggregation', aggregation_type:'rank_departments', limit:..., rankings:[...]}. |  |  |  |
| API-CHAT-009 | API - /chat | GET /chat?question=asdkjhasdkjh%20random%20gibberish | graphrag (fallback) | Status 200 -- {success:true, intent:'graphrag', message:'Answered via GraphRAG (question did not match a known structured intent).', question:..., answer:...}. NOT a 422 for unclassifiable questions, contrary to the endpoint's own outdated docstring. |  |  |  |
| API-CHAT-010 | API - /chat | POST /context/reset?session_id=demo-session-1 | N/A | Status 200 -- {success:true, message:"Conversation context reset for session 'demo-session-1'."}. |  |  |  |

### API - /graphrag

| Test ID | Category | Question / Request | Expected Intent | Expected Behaviour | Actual Result | Status | Remarks |
|---|---|---|---|---|---|---|---|
| API-GRAG-001 | API - /graphrag | GET /graphrag?question=Who%20is%20Chandana%20J%3F | graphrag | Status 200. Body: {success:true, question:'Who is Chandana J?', answer:'<plain text profile summary>'}. |  |  |  |
| API-GRAG-002 | API - /graphrag | GET /graphrag?question= | N/A - validation | Status 422 -- fails Query(min_length=1) before reaching app code. |  |  |  |
| API-GRAG-003 | API - /graphrag | GET /graphrag?question=Who%20is%20Chandana%20J%3F&session_id=demo-session-2 | graphrag | Status 200, seeds demo-session-2 context for a later follow-up call. |  |  |  |
| API-GRAG-004 | API - /graphrag | GET /graphrag?question=What%20projects%20is%20she%20working%20on%3F&session_id=demo-session-2 | graphrag | Status 200. Internally rewritten (via resolve_references) from 'she' to 'Chandana J' before Text2Cypher; answer should correctly reference Chandana J's current project(s), proving cross-turn pronoun resolution works end-to-end through /graphrag specifically. |  |  |  |
| API-GRAG-005 | API - /graphrag | GET /graphrag?question=What%20is%20Chandana%20J%27s%20bench%20start%20date%3F | graphrag | Status 200. Answer should state this property doesn't exist (the dedicated negative-example 'note' path), not fabricate a date. |  |  |  |
| API-GRAG-006 | API - /graphrag | GET /graphrag?question=asdkjhasdkjh%20totally%20unrelated%20nonsense | graphrag | Status 200 -- {success:true, question:..., answer:'I couldn't find an answer to that question in the employee graph.'} (Neo4jGraphRagError path) OR a plain 'no relevant info' generation-layer answer; must NOT 500. |  |  |  |
| API-GRAG-007 | API - /graphrag | GET /graphrag?question=Who%20is%20Chandana%20J%3F&session_id=sess-ambiguous  (after seeding 2 employees via a prior comparison) | graphrag | If a prior turn in this session left an ambiguous antecedent, expect Status 200 with {success:true, question:..., answer:<clarification text>} -- note success:true even though nothing was actually resolved (asymmetric vs. /chat's success:false for the equivalent case). |  |  |  |
| API-GRAG-008 | API - /graphrag | GET /graphrag?question=Who%20works%20on%20Bench%3F%20%28simulate%20Neo4j%20connectivity%20failure%29 | N/A - infra fault | If the Neo4j driver / schema fetch fails: Status 500, JSONResponse {success:false, question:..., error:'<exception string>'} via the endpoint's outer catch-all -- the ONLY endpoint in the whole API with an explicit top-level 500 handler. Exercise only if a controlled way to simulate the outage is available; otherwise mark untestable and note it. |  |  |  |
