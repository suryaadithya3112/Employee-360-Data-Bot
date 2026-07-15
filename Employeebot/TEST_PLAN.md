# Employee Information Bot — Test Plan

All tests use `GET /chat?question=<url-encoded-question>` unless another endpoint is noted.

---

## Test Run Results (2026-06-19)

Full run against the live FastAPI server, real Neo4j Aura database, and real Azure OpenAI
(gpt-4.1-mini) deployment — no mocks. Bracketed placeholders (`[Manager Name]`, `[Project Name]`,
`[Employee Name]`, `[Employee Name 1/2]`) were substituted with real entities from the dataset:
`Anil Kumar Reddy Aduri`, `Bench`, `Chandana J`, and `Chandana J` / `Ora Vaibhav` respectively.

- **186 / 187 questions executed** (#170, "empty skill_comparison", has no constructible
  natural-language trigger via `/chat` — not a bot failure, just untestable through this endpoint).
- **Zero crashes (HTTP 500) across all 186 requests.**
- **Before fixes: 183 / 186 correct (98.4%). After fixes: 186 / 186 correct.**
- Many single/multi-hop questions reference departments, locations, and roles that don't exist
  in this dataset (`HR`, `Sales`, `Finance`, `Engineering`, `Bangalore`, `Mumbai`, `Architects`,
  etc.). These correctly return `count: 0` with a friendly message — that is **correct behavior**,
  not a failure, and is noted inline below rather than flagged as a defect.

### Bugs found and fixed (all in `query_router.py`)

| Item # | Question | Bug | Fix |
|---|---|---|---|
| #58 | `Who in Sales is on [Project Name]?` | `department` filter captured as `"Sales is on Bench"` (project clause swallowed into department, project filter lost) | Added `is\s+on` / `is\s+in` / `is\s+assigned\s+to` to the trailing-predicate stripper |
| #60 | `Employees in Engineering under [Manager Name]` | `department` filter captured as `"Engineering under Anil Kumar Reddy Aduri"` (manager clause swallowed) | Added `under` to the trailing-predicate stripper |
| #131 | `Team members of [Employee Name]` | Misrouted to `employee_search` with `department: "Chandana J"` instead of `graph_traversal` (coworkers) | Added a disambiguation rule + example: "team members of/in `<department>`" = `employee_search`, but "team members of `<a named person>`" = that person's coworkers (`graph_traversal`) |

All three re-verified live post-fix, plus a regression sweep confirming `employee_search`,
`graph_traversal`, `employee_profile`, and `aggregation` (including the legitimate "Team members
in AiB & Automation" department-collective phrasing) were unaffected.

### Response Schema Reference — corrections

The schema table below (as originally written) does not match the current implementation. See
the **updated** table after the corrections noted there: `employee_search`, `count_query`,
`skill_comparison`, `aggregation`, and `graph_traversal` return a plain-string `message` field,
**not** `answer` (only `employee_profile` and `employee_relationship` return `answer`).
`employee_relationship` returns `employees` (a list, to support multi-named queries like "roles of
A and B"), not a singular `employee`. The table was also missing the `attribute_search` and
`experience_rank` intents entirely, and the analytics endpoints additionally support a
`previous_project` dimension (`/rank/previous_project`, `rank_previous_projects` aggregation type)
not listed below.

---

## Single-hop Employee Search (50 questions)

### Department filter
1. `Who works in AiB & Automation?`
2. `Who is in the Engineering department?`
3. `List employees in HR`
4. `Show me people in Sales`
5. `Who belongs to the Finance team?`
6. `Which employees are in AiB & Automation?`
7. `People in Operations`
8. `Staff in Marketing`
9. `Who works in QA?`
10. `Employees in the Support department`

### Skill filter
11. `Who knows React?`
12. `Who has Python skills?`
13. `Who knows Java?`
14. `Which employees know .NET?`
15. `Who has Angular experience?`
16. `Who knows SQL?`
17. `Who has Node.js skills?`
18. `Who knows Power BI?`
19. `Which employees have Azure skills?`
20. `Who knows Machine Learning?`

### Manager filter
21. `Who reports to Anil Kumar Reddy Aduri?`
22. `Who is managed by [Manager Name]?`
23. `Employees under [Manager Name]`
24. `Who reports to [Manager Name]?`
25. `Direct reports of [Manager Name]`

### Project filter
26. `Who works on Bench?`
27. `Which employees are on the Bench project?`
28. `Who is assigned to [Project Name]?`
29. `People working on [Project Name]`
30. `Employees on the [Project Name] project`

### Role filter
31. `Who are the Software Engineers?`
32. `List all Senior Developers`
33. `Who are the QA Engineers?`
34. `Which employees are Architects?`
35. `Who are the Project Managers?`

### Location filter
36. `Who is in Hyderabad?`
37. `Employees in Bangalore`
38. `Who works from Mumbai?`
39. `People located in Chennai`
40. `Staff in Delhi`

### Count queries
41. `How many employees are in AiB & Automation?`
42. `How many employees know React?`
43. `How many employees work on Bench?`
44. `How many people report to [Manager Name]?`
45. `Count of employees in Hyderabad`

### Profile and relationship
46. `Tell me about Chandana J`
47. `Who is Chandana J?`
48. `Who is Chandana J's manager?`
49. `Which department does Chandana J belong to?`
50. `What skills does Chandana J have?`

---

## Multi-hop Employee Search (50 questions)

### 2-hop: department + skill
51. `Who in AiB & Automation knows React?`
52. `Who in Engineering knows Python?`
53. `AiB & Automation employees with Java skills`
54. `Employees in HR who know Excel`
55. `Who in Finance knows Power BI?`

### 2-hop: department + project
56. `Who in AiB & Automation works on Bench?`
57. `Engineering employees on [Project Name]`
58. `Who in Sales is on [Project Name]?` — ❌→✅ found a department-filter pollution bug here, fixed (see Test Run Results)

### 2-hop: department + manager
59. `Who in AiB & Automation reports to Anil Kumar Reddy Aduri?`
60. `Employees in Engineering under [Manager Name]` — ❌→✅ found a department-filter pollution bug here, fixed (see Test Run Results)

### 2-hop: skill + location
61. `Who knows React in Hyderabad?`
62. `Python developers in Bangalore`
63. `Who knows Java in Mumbai?`
64. `SQL experts in Chennai`

### 2-hop: skill + project
65. `Who knows React and works on Bench?`
66. `Python developers on [Project Name]`
67. `Who knows Java and is on [Project Name]?`

### 2-hop: manager + skill
68. `Who reports to Anil Kumar Reddy Aduri and knows React?`
69. `[Manager Name]'s team members who know Python`

### 2-hop: manager + project
70. `Who reports to Anil Kumar Reddy Aduri and works on Bench?`
71. `People under [Manager Name] on [Project Name]`

### 2-hop: role + skill
72. `Which Software Engineers know React?`
73. `Senior Developers who know Python`
74. `QA Engineers with Selenium skills`

### 3-hop: department + skill + project
75. `Who in AiB & Automation knows React and works on Bench?`
76. `Engineering employees who know Python and are on [Project Name]`
77. `Who in AiB & Automation knows Java and is on [Project Name]?`

### 3-hop: department + skill + location
78. `Who in AiB & Automation knows React and is in Hyderabad?`
79. `Employees in Engineering who know Python in Bangalore`

### 3-hop: department + skill + manager
80. `Who in AiB & Automation knows React and reports to Anil Kumar Reddy Aduri?`
81. `Engineering employees who know Python under [Manager Name]`

### 4-hop
82. `Who in AiB & Automation knows React, works on Bench and is in Hyderabad?`
83. `Who in Engineering knows Python, is on [Project Name], and reports to [Manager Name]?`
84. `React developers in AiB & Automation under [Manager Name] on [Project Name]`

### 5-hop
85. `Who in AiB & Automation knows React, works on Bench, reports to Anil Kumar Reddy Aduri and is located in Hyderabad?`

### Multi-hop count queries
86. `How many employees in AiB & Automation know React?`
87. `How many React developers are in Hyderabad?`
88. `How many employees in Engineering work on Bench?`
89. `Count of Python developers under [Manager Name]`
90. `How many employees in AiB & Automation know React and work on Bench?`

### Relationship queries (multi-attribute)
91. `Which project is Chandana J working on?`
92. `Where is Chandana J located?`
93. `What role does Chandana J have?`
94. `Who does Chandana J report to?`
95. `What is [Employee Name]'s department?`
96. `What skills does [Employee Name] have?`
97. `Tell me everything about [Employee Name]`
98. `Give me a summary of [Employee Name]`
99. `What does [Employee Name] do?`
100. `Profile of [Employee Name]`

---

## Aggregation Queries (25 questions)

### Department rankings  — also testable via `GET /rank/department?limit=N`
101. `Which department has the most employees?`
102. `Top 5 departments by headcount`
103. `Rank departments by team size`
104. `Which is the largest department?`
105. `Department with the fewest employees`

### Manager rankings — also testable via `GET /rank/manager?limit=N`
106. `Who are the top managers by team size?`
107. `Which manager has the most direct reports?`
108. `Top 5 managers by headcount`
109. `Rank managers by team size`
110. `Who manages the largest team?`

### Skill rankings — also testable via `GET /rank/skill?limit=10`
111. `What are the most common skills?`
112. `Which skill is most popular?`
113. `Top 10 skills in the company`
114. `Most used technologies`
115. `Rank skills by number of employees`

### Project rankings — also testable via `GET /rank/project?limit=10`
116. `Which projects have the most employees?`
117. `Largest projects by headcount`
118. `Top 5 projects`
119. `Rank projects by team size`
120. `Which project has the biggest team?`

### Location rankings — also testable via `GET /rank/location?limit=10`
121. `Which city has the most employees?`
122. `Top locations by headcount`
123. `Rank offices by employee count`

### Extended count: projects by skill
124. `How many projects involve React developers?`
125. `How many projects use Python?`
126. `How many projects have Java developers?`

---

## Graph Traversal Queries (25 questions)

### Coworkers on same project
127. `Who are Chandana J's coworkers on the same project?`
128. `Who works with Chandana J?`
129. `Find colleagues of [Employee Name] on their project`
130. `Who else is on [Employee Name]'s project?`
131. `Team members of [Employee Name]` — ❌→✅ found an intent misrouting bug here, fixed (see Test Run Results)

### Same manager
132. `Who has the same manager as Chandana J?`
133. `Who else reports to Chandana J's manager?`
134. `Peers of [Employee Name] under the same manager`
135. `Who shares a manager with [Employee Name]?`
136. `Colleagues of [Employee Name] under the same reporting line`

### Shared skills
137. `Who shares skills with Chandana J?`
138. `Who has similar skills to [Employee Name]?`
139. `Find employees with overlapping skills with [Employee Name]`
140. `Who else knows the same things as [Employee Name]?`
141. `Similar skill profile to [Employee Name]`

### Connecting projects (two employees)
142. `What projects do Chandana J and [Employee Name] work on together?`
143. `Do [Employee Name 1] and [Employee Name 2] share a project?`
144. `Common projects between [Employee Name 1] and [Employee Name 2]`
145. `What connects [Employee Name 1] and [Employee Name 2]?`
146. `Projects linking [Employee Name 1] and [Employee Name 2]`

---

## Skill Boolean Logic Queries (via `skill_comparison` intent)

### AND skills
147. `Who knows Python and React?`
148. `Who knows Java and Spring Boot?`
149. `Employees who know both Python and Machine Learning`
150. `Who has both React and Angular skills?`
151. `Who knows SQL and Python?`

### OR skills
152. `Who knows Python or Java?`
153. `Who has React or Angular experience?`
154. `Employees with Python or R skills`
155. `Who knows Node.js or Django?`

### NOT skills
156. `Who knows React but not Angular?`
157. `Python developers who don't know Java`
158. `Who knows JavaScript but not TypeScript?`

### Combined AND + NOT
159. `Who knows Python and React but not Angular?`
160. `Who knows Java and Spring but not Hibernate?`

### With base filters
161. `Who in AiB & Automation knows Python and React but not Angular?`
162. `React developers in Hyderabad who don't know Angular`

---

## Edge Cases

163. `?` — too short (expect 422)
164. `Who?` — ambiguous (expect 422 or fallback)
165. `Who works in AiB & Automation and knows React or Python?` — complex OR inside multi-hop
166. Profile of non-existent employee (expect 404)
167. `GET /rank/unknown_dimension` — invalid dimension (expect 422)
168. `GET /rank/department?limit=0` — invalid limit (expect 422)
169. `GET /chat?question=Who+knows+React?&profiles=true` — search with profile enrichment
170. Empty skill_comparison (no skills at all) — expect 422 — *not constructible via `/chat`; the underlying validation (`_validate_intent` raises if `skills_and`/`skills_or`/`skills_not` are all empty) was confirmed by code review, not a live test*

---

## Direct Lookup Endpoints (backward compatibility)

171. `GET /department/AiB%20%26%20Automation`
172. `GET /department/Engineering`
173. `GET /manager/Anil%20Kumar%20Reddy%20Aduri`
174. `GET /skill/React`
175. `GET /skill/Python`
176. `GET /project/Bench`
177. `GET /employee/Chandana%20J`
178. `GET /ask/Chandana%20J`
179. `GET /`
180. `GET /health`

---

## New Analytics Endpoint

181. `GET /rank/department`
182. `GET /rank/department?limit=5`
183. `GET /rank/manager`
184. `GET /rank/skill`
185. `GET /rank/project`
186. `GET /rank/location`
187. `GET /rank/skill?limit=20`

---

## Response Schema Reference

> Corrected 2026-06-19 to match the current implementation — see "Test Run Results" above for what
> was wrong with the original version of this table.

| Intent | Response Fields |
|---|---|
| `employee_search` | `intent`, `message`, `filters`, `employees[]`, `count`, `profiles[]` (optional, `?profiles=true`) |
| `employee_profile` | `intent`, `message`, `employee`, `answer` |
| `employee_relationship` | `intent`, `message`, `employees[]` (list — supports multi-named queries), `relationship`, `answer` |
| `attribute_search` | `intent`, `message`, `filters`, `attribute`, `count`, `results[]` (each with `employee_id`) |
| `experience_rank` | `intent`, `message`, `filters`, `order`, `limit`, `count`, `results[]` (each with `employee_id`) |
| `count_query` | `intent`, `message`, `filters`, `count` |
| `skill_comparison` | `intent`, `message`, `skills_and`, `skills_or`, `skills_not`, `base_filters`, `employees[]`, `count`, `profiles[]` (optional) |
| `aggregation` | `intent`, `message`, `aggregation_type`, `limit`/`skill`, `rankings[]`/`count` |
| `graph_traversal` | `intent`, `message`, `traversal_type`, `employee`, traversal-specific fields (`related[]`, `count`, etc.) |

Only `employee_profile` and `employee_relationship` return a free-text `answer` field; every other
intent returns a plain-string `message` plus structured fields. `rank_previous_projects` /
`previous_project` (PreviousProject/`WORKED_ON` graph) is also a supported `aggregation_type` /
dimension, in addition to department, manager, skill, project, and location.

`list_current_projects` / `list_previous_projects` are a separate `aggregation_type` pair for a
plain "list all projects" question (no ranking/count language) — response shape is
`intent`, `message`, `aggregation_type`, `count`, `projects[]` (every DISTINCT stored project
name, alphabetical, no employee counts, no default limit). `rank_projects` /
`rank_previous_projects` remain the Top-N-by-headcount ranking for explicit ranking/superlative
wording ("top", "most/fewest employees", "by employee count") — response shape unchanged
(`limit`, `rankings[]` with `label`/`count`).

### List vs. rank — previous/current projects (35 questions)
127. `Give the names of all previous projects` → `list_previous_projects`
128. `List all previous projects` → `list_previous_projects`
129. `Show every previous project` → `list_previous_projects`
130. `Show all previous project names` → `list_previous_projects`
131. `What are all previous projects?` → `list_previous_projects`
132. `Give all current projects` → `list_current_projects`
133. `List all current projects` → `list_current_projects`
134. `Show all current project names` → `list_current_projects`
135. `What are the current projects?` → `list_current_projects`
136. `Top previous projects` → `rank_previous_projects`
137. `Previous projects by employee count` → `rank_previous_projects`
138. `Which previous project has the most employees?` → `rank_previous_projects`
139. `Top current projects` → `rank_projects`
140. `Current projects by employee count` → `rank_projects`
141. `Which current project has the highest number of employees?` → `rank_projects`
