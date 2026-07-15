import json
import logging
import re
from typing import List, Optional

from openai import OpenAI
from config import settings

logger = logging.getLogger(__name__)

_client = OpenAI(
    api_key=settings.azure_openai_api_key,
    base_url=settings.azure_openai_endpoint,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_VALID_INTENTS = {
    "employee_search", "employee_profile", "employee_relationship", "count_query",
    "skill_comparison", "aggregation", "graph_traversal",
    "attribute_search", "experience_rank", "comparison",
    "multi_intent",   # compound question → two or more distinct intents in one query
}
_VALID_FILTER_KEYS = {
    "department", "manager", "skill", "project", "previous_project", "role", "location",
    "min_experience", "max_experience",
    # Phase 2 — relationship-count / allocation filters (see neo4j_service.py
    # _RELATIONSHIP_COUNT_FILTER_KEYS for how these are applied).
    "min_project_count", "max_project_count", "ne_project_count",
    "min_skill_count", "max_skill_count", "ne_skill_count",
    "min_allocation", "max_allocation", "ne_allocation",
    # Phase 2 — NOT-within-a-dimension (see _build_filter_clauses in neo4j_service.py).
    # Each mirrors its positive counterpart above and accepts the same value shape
    # (a single string, or a list for "not any of these").
    "not_department", "not_manager", "not_skill", "not_project",
    "not_previous_project", "not_role", "not_location",
}
_NUMERIC_FILTER_KEYS = {
    "min_experience", "max_experience",
    "min_project_count", "max_project_count", "ne_project_count",
    "min_skill_count", "max_skill_count", "ne_skill_count",
    "min_allocation", "max_allocation", "ne_allocation",
}
_VALID_RELATIONSHIPS = {
    "manager", "department", "skill", "project", "location", "role", "project_role",
    "total_experience", "internal_experience", "experience", "previous_projects",
    "project_pm", "project_number", "allocation", "client", "work_email",
}
# Attributes returnable by attribute_search — one concise field (or pair) per matched employee.
_VALID_ATTRIBUTES = {
    "role", "skills", "manager", "department", "location", "project",
    "previous_projects", "total_experience", "internal_experience", "experience",
    "project_pm", "project_number", "allocation", "client",
}
_VALID_AGGREGATION_TYPES = {
    "rank_departments", "rank_managers", "rank_skills", "rank_projects", "rank_locations",
    "rank_previous_projects", "rank_roles", "count_projects_by_skill",
    # Plain LIST (no ranking, no employee count, no default limit) — every DISTINCT
    # project name exactly once. Separate from rank_projects/rank_previous_projects,
    # which rank by employee headcount and default to a Top-10 slice.
    "list_current_projects", "list_previous_projects",
    # EVERY distinct project name PAIRED WITH ITS OWN employee count — no LIMIT, no
    # ranking/Top-N truncation. Separate from both list_* (names only, no counts)
    # and rank_* (Top-N, LIMIT applies) — see the project LIST/RANK/COUNTS guard below.
    "previous_project_employee_counts", "current_project_employee_counts",
}
_VALID_TRAVERSAL_TYPES = {
    "coworkers_project", "same_manager", "shared_skills", "connecting_projects", "same_department",
}
# experience_rank "metric" — what to rank/sort employees by. "experience" is the
# original Phase 1 behaviour and remains the default, so any pre-Phase-2 caller
# that never sends "metric" is completely unaffected.
_VALID_RANK_METRICS = {"experience", "skill_count", "project_count", "allocation"}
# comparison "subject_type" — what kind of thing is being compared.
_VALID_COMPARISON_SUBJECT_TYPES = {"employee", "department", "manager"}
# comparison "aspect" — narrows an employee comparison to one dimension instead of
# a full side-by-side profile. "full" (default) compares everything.
_VALID_COMPARISON_ASPECTS = {
    "full", "allocation", "project", "skills", "experience", "department", "manager", "role",
}

# ---------------------------------------------------------------------------
# Prompt
# ---------------------------------------------------------------------------

# NOTE: Every category has multi-word and special-character examples so the LLM
# learns to extract names verbatim. Removing or shortening examples causes truncation
# (e.g. "AiB" instead of "AiB & Automation").
_EXTRACTION_PROMPT = """\
You are an intent extractor for an employee directory system.
Analyze the question and return a JSON object.

INTENTS:
- employee_search       : find employees matching one or more criteria (returns just the employee names)
- employee_profile      : get full information about a specific named employee
- employee_relationship : ask about one specific attribute of one or more NAMED employees
- attribute_search      : ask for ONE specific attribute of a GROUP of employees matched by filters
                           (e.g. "roles of employees in AiB & Automation", "skills of Software Engineers")
- experience_rank       : rank/sort employees by experience, skill count, project count, or allocation —
                           or find the most/least/highest/top/bottom employee(s) by any of those metrics
- count_query           : count employees matching criteria
- skill_comparison      : find employees based on combinations of skills using AND / OR / NOT logic
- aggregation           : rank, or give the full count breakdown of, dimension nodes (departments, managers,
                           skills, projects, locations, roles) by employee headcount
- graph_traversal       : find related employees through a graph relationship
- comparison            : compare two or more NAMED employees, departments, or managers side by side

FILTERS for employee_search / count_query / skill_comparison / attribute_search / experience_rank (base_filters):
  department, manager, skill, project, previous_project, role, location,
  min_experience, max_experience,
  min_project_count, max_project_count, ne_project_count,
  min_skill_count, max_skill_count, ne_skill_count,
  min_allocation, max_allocation, ne_allocation

  Relationship-COUNT and allocation filters (Phase 2) — for questions about HOW MANY
  projects/skills an employee has, or their allocation percentage, not a specific
  project/skill/department name:
    "more than one project" / "multiple projects" / "allocated to multiple projects"
      -> min_project_count: 2
    "no current project" / "not assigned to any project" / "unassigned" / "no project"
      -> max_project_count: 0
    "exactly N projects" -> min_project_count: N, max_project_count: N
    "not working on N projects" -> ne_project_count: N
    "multiple skills" / "more than one skill" -> min_skill_count: 2
    "allocation greater than N%" / "allocation over N%" / "allocation more than N%" -> min_allocation: N
    "allocation less than N%" / "allocation under N%" -> max_allocation: N
    "allocation of exactly N%" / "allocation equal to N%" -> min_allocation: N, max_allocation: N
    "allocation not equal to N%" -> ne_allocation: N
    "allocation between N and M%" -> min_allocation: N, max_allocation: M
  These combine with any other filter in the same dict exactly like min_experience/
  max_experience does (AND semantics) — e.g. "Employees in Hyderabad with allocation
  greater than 50%" -> filters={{"location":"Hyderabad","min_allocation":50}}.

  OR within ONE dimension (department, location, manager, role, project, previous_project,
  skill) — give that key a JSON ARRAY of values instead of a single string:
    "Employees in Hyderabad or Bangalore" -> filters={{"location":["Hyderabad","Bangalore"]}}
    "Employees in AiB & Automation or Data & Analytics" ->
      filters={{"department":["AiB & Automation","Data & Analytics"]}}
    "Employees who know Java or C++" -> use skill_comparison (skills_or), NOT this — this
      array form is only for a single non-skill dimension having multiple acceptable values,
      or for skill together with OTHER filters where skill itself only needs one OR group.
  Never mix OR values from two different dimensions into one array — each key's array is
  OR'd only against itself; two different filter keys in the same dict are still AND'd.

  NOT for ONE dimension — prefix the key with "not_" (not_department, not_manager, not_skill,
  not_project, not_previous_project, not_role, not_location). Value can be a single string or
  an array (excludes anyone matching ANY value in the array):
    "Employees not in Hyderabad" -> filters={{"not_location":"Hyderabad"}}
    "Employees not managed by Kavali Archana" -> filters={{"not_manager":"Kavali Archana"}}
    "Employees not in AiB & Automation or Data & Analytics" ->
      filters={{"not_department":["AiB & Automation","Data & Analytics"]}}
    "Who knows React but not Angular?" -> still skill_comparison (skills_and/skills_not) —
      use not_skill only when the question has NO other AND/OR skill logic, just a single
      plain "not X" on a dimension alongside other normal filters.
    "Employees not assigned to any project" -> still max_project_count:0 (see above), NOT
      not_project — not_project means "worked on a DIFFERENT project", not "no project at all".

  "all_employees" (boolean, employee_search / count_query only, default false) — set true
  ONLY when the question gives NO criteria at all and clearly means every employee
  (e.g. "employees sorted alphabetically", "list all employees", "show every employee").
  When true, "filters" must be an empty object {{}}. Never set this for a question that
  names ANY department/skill/project/manager/location/role/experience/count/allocation
  criterion — those always go in "filters" as normal and "all_employees" stays false/omitted.

  IMPORTANT — project vs previous_project:
  - "project"          : the employee's CURRENT project (works on / is working on / is on Bench, etc.)
  - "previous_project"  : a PAST project the employee worked on before, NOT their current one.
    Trigger words: "previously worked on", "worked on in the past", "past project",
    "previous project", "used to work on", "former project", "has worked on" (past tense),
    or simply bare simple-past "worked on" (vs. present "works on"/"is working on" = current).
  Never put a previous/past project under the "project" key.

  min_experience / max_experience : a NUMBER of years, used ALONGSIDE any other filter
  (e.g. skill) in the SAME filters dict — never drop the other filters when one of these
  is present, and never drop this when another filter is present.
    - "more than N years (of) experience", "over N years", "N+ years" -> min_experience: N
    - "less than N years (of) experience", "under N years" -> max_experience: N
    - "at least N years" -> min_experience: N    "at most N years" -> max_experience: N
  Example: "employees with more than 8 years experience who know Azure" must produce
  filters={{"skill":"Azure","min_experience":8}} — BOTH keys together, not just one.

RELATIONSHIPS for employee_relationship:
  manager, department, skill, project, location, role,
  total_experience, internal_experience, experience (= both total_experience AND internal_experience),
  previous_projects (PAST projects, from the PreviousProject/WORKED_ON graph — NOT "project"),
  project_role (the Role property on ONE SPECIFIC PreviousProject node — e.g. "Developer",
      "Technical Lead", "QA", "Business Analyst" — NOT the employee's Job Title. Always
      accompanied by "project":"<project name verbatim>" in the same JSON object.),
  project_pm (the PM field on the WORKS_ON relationship, NOT the CurrentProject node),
  project_number (the Project Number on the employee's current project),
  allocation (the Allocation % on the employee's current project),
  client (the Client from the employee's PREVIOUS projects),
  work_email (Employee.`Work Email` — the employee's official email address)

  "email" / "work email" / "official email" are ALL synonyms for the SAME thing →
  ALWAYS relationship="work_email" (reads Employee.`Work Email`; Employee.`Email` is
  never read directly through this relationship — the database layer falls back to it
  only when Work Email itself is unavailable).
  Examples:
    "What is Neha Pallod's work email?" -> relationship="work_email"
    "What is Neha Pallod's email?" -> relationship="work_email"
    "Show Neha's email." -> relationship="work_email"
    "Give me Neha's work email." -> relationship="work_email"
    "What is her official email?" -> relationship="work_email"

  CRITICAL DISTINCTION — manager vs PM:
    "manager" / "reporting manager" / "reports to" / "who does X report to" →
        ALWAYS use relationship="manager" (reads Manager.`Reporting To` via REPORTS_TO)
    "PM" / "project manager" →
        ALWAYS use relationship="project_pm" (reads r.PM from the WORKS_ON relationship)
  These are two completely different questions. NEVER mix them up.

  CRITICAL DISTINCTION — role (Employee.`Job Title`) vs project_role (PreviousProject.`Role`):
    These live on DIFFERENT nodes and are NEVER interchangeable. Never infer one from the
    other, and never substitute Job Title when a project role is requested.
    - "job title" / "designation" / "position" / "title" / plain "role" with NO project
      named in the question → relationship="role" (reads Employee.`Job Title`).
    - "role" / "project role" / "what role did X have/perform" / "worked as what" —
      WHEN a SPECIFIC (previous) project is also named in the SAME question →
      relationship="project_role", and you MUST also set "project":"<project name verbatim>"
      (reads PreviousProject.`Role` for that one project — e.g. "Developer", "Technical
      Lead", "QA", "Business Analyst"). Without a named project, never use project_role.
    Examples:
      "What is Kuttubuddin's job title?" -> relationship="role" (no project field)
      "What is Kuttubuddin's designation?" -> relationship="role" (no project field)
      "What is the role of Kuttubuddin in FAB Aura Backlog T&M?" ->
          relationship="project_role", "project":"FAB Aura Backlog T&M"
      "What role did Kuttubuddin have in FAB Aura Backlog T&M?" ->
          relationship="project_role", "project":"FAB Aura Backlog T&M"
      "Show Kuttubuddin's role in his previous project FAB Aura Backlog T&M." ->
          relationship="project_role", "project":"FAB Aura Backlog T&M"

  SYNONYMS for project relationships — use EXACTLY these canonical names:
    "reporting manager" / "reporting_manager" / "manager" → manager
    "pm" / "project manager" → project_pm
    "allocation %" / "allocation percentage" → allocation
    "project no" / "project number" → project_number
    "customer" → client
    "email" / "work email" / "official email" → work_email

  "employee" may be a single name (string) or, when the question asks about
  MORE THAN ONE named employee (e.g. "give me the roles of X, Y and Z"),
  a JSON array of verbatim names — one entry per employee.

  Use "experience" (generic, returns BOTH) unless the question specifically says
  "total experience" (-> total_experience) or "internal experience" (-> internal_experience).

SYNONYMS — treat these as referring to the exact same thing:
  - "employees" = people = staff = workers = team members = associates
  - "department" = team = business unit
  - "role" = job title = designation — ONLY when no specific previous project is named in
    the same question. When a specific previous project IS named alongside "role", see the
    "role vs project_role" distinction above instead — do not treat them as synonyms there.
  - "experience" = years of experience = total experience (unless "internal" is specified)
  - "details" / "profile" / "summary" / "describe" / "what does X do" all mean employee_profile

  "<Skill> developer(s)/engineer(s)/programmer(s)" means an employee with that SKILL —
  it is NEVER a job title/role filter. "Python developers" -> filters={{"skill":"Python"}},
  NOT role:"Python developer" (no such Job Title exists in this graph). Applies to any
  skill name in that slot: "React developers" -> skill:"React", "Azure developers" ->
  skill:"Azure", "SQL developers" -> skill:"SQL", etc.

CRITICAL RULE — "team members of/in X": X is a DEPARTMENT vs a NAMED PERSON:
  - "team members in/of <department name>" (e.g. "team members in AiB & Automation") = employee_search.
  - "team members of <a specific person's name>" (e.g. "Team members of Chandana J") means that
    PERSON's coworkers/peers -> graph_traversal, traversal_type "coworkers_project".
  - If unsure whether X is a department or a person, a capitalized multi-word proper name with
    no department-like wording is a PERSON -> graph_traversal, never a department filter.

CRITICAL RULE — "team members UNDER X" / "direct reports of X" / "X's team" means MANAGER, not coworkers:
  - Wording that frames X as the person's MANAGER — "team members under X", "direct reports of X",
    "who reports to X", "X's team" (NOT "team members OF X" — that phrasing stays the peer/coworker
    rule above), "people managed by X", "X's direct reports", "who is on X's team", "employees
    reporting to X" — ALL mean employee_search with filters={{"manager": X}} (the REPORTS_TO
    relationship), exactly like the already-correct "Who reports to X?" pattern.
  - NEVER route this phrasing to graph_traversal/coworkers_project. In this graph, a manager is
    very often NOT also an Employee node — they only exist as a `Reporting To` value on a Manager
    node — so any traversal_type that requires MATCHing the named person as an Employee (e.g.
    coworkers_project, same_manager) silently returns zero rows for a pure manager name, even when
    that manager has real direct reports. The manager filter has no such requirement and is the
    only correct path here.
  - Distinguish from "team members OF X" (peer/coworker rule above) by the preposition: "under",
    "reporting to", "managed by", "direct reports of" => manager filter. Plain "of"/"in" with no
    manager framing => the peer/coworker rule still applies.

ATTRIBUTES for attribute_search (the field(s) to return per matched employee):
  role, skills, manager, department, location, project, previous_projects,
  total_experience, internal_experience, experience (= both total_experience AND internal_experience),
  project_pm (PM from the WORKS_ON relationship, NOT the CurrentProject node),
  project_number (Project Number from current project node),
  allocation (Allocation % from the WORKS_ON relationship, NOT the CurrentProject node),
  client (Client from previous projects)

  CRITICAL DISTINCTION — manager vs project_pm:
    "reporting manager" / "manager" → use attribute="manager" (reads Manager.`Reporting To` via REPORTS_TO)
    "PM" / "project manager" → use attribute="project_pm" (reads r.PM from the WORKS_ON relationship)

  SYNONYMS for attribute names (use the canonical form listed above):
    "reporting manager" → manager
    "pm" / "project manager" → project_pm
    "allocation percentage" / "allocation %" → allocation
    "project no" / "project number" → project_number
    "customer" → client

  "attribute" is normally ONE string (e.g. "role"). If the question asks for MORE THAN
  ONE of these fields at once (e.g. "display their departments, locations, and projects"),
  set "attribute" to a JSON ARRAY of the requested field names instead, e.g.
  ["department","location","project"] — one entry per field asked for, using the exact
  field names above (plural wording in the question still maps to the singular field name:
  "departments" -> "department", "locations" -> "location", "projects" -> "project").

CRITICAL RULE — employee_search vs attribute_search vs employee_relationship vs experience_rank:
- employee_relationship : the question names ONE OR MORE SPECIFIC PEOPLE and asks about an attribute of theirs.
- attribute_search      : the question asks for ONE OR MORE attributes (role/skills/manager/location/project/
                           previous_projects/experience) of a GROUP of employees identified by filters
                           (department, skill, role, manager, location, project). NOT a full profile.
- employee_search       : the question just asks WHO matches some filters — no specific attribute requested.
- experience_rank       : the question asks to rank/sort/order by experience, or for the
                           most/least/top/bottom/senior-most/junior-most/newest experienced employee(s).
- Never classify "all employees in <department>" or "everyone in <department>" as employee_relationship —
  that is a GROUP, route it to attribute_search (if an attribute is requested) or employee_search.
- Only use employee_profile / "details" / "complete information" / "all information" requests for FULL profiles.
- "the project manager(s) of <named person>'s project(s)" / "PMs of all her/his/their projects" is
  employee_relationship with relationship="project_pm" for that NAMED person — even when "all" or a plural
  "projects" is used (relationship="project_pm" already returns one PM per current project when an employee
  has more than one). NEVER attribute_search here — attribute_search's filters dict only accepts a GROUP
  dimension (department/skill/role/manager/location/project), never a person's own name or a possessive
  pronoun ("her"/"his"/"their") referring back to a person already named earlier in the question — there is
  no "employee" filter key.

experience_rank fields:
  filters : same filter dict as above (may be empty — applies to all employees)
  order   : "desc" for most/top/highest/senior-most/maximum first,
            "asc" for least/bottom/lowest/junior-most/newest/minimum first
  limit   : integer if the question asks for a specific count (e.g. "top 5") or a single
            superlative employee (e.g. "the most experienced employee" → limit 1), else null
  metric  : what to rank BY — one of "experience" (default), "skill_count", "project_count",
            "allocation". Use "skill_count" for "who has the most skills?" / "top 5 employees
            by number of skills"; "project_count" for "who is working on the highest number of
            projects?" / "employees sorted by project count"; "allocation" for "employees sorted
            by allocation". Omit (or use "experience") for anything about years of experience —
            that is still the default and requires no "metric" field at all.
  "Employees sorted alphabetically" is NOT experience_rank — it has no metric to rank by, so
  classify it as employee_search (results are already name-ordered) with "all_employees":true
  (see FILTERS note below — employee_search normally requires a filter, "all_employees" is the
  explicit exception for a genuine "every employee, no criteria" request).

AGGREGATION TYPES:
  rank_departments, rank_managers, rank_skills, rank_projects, rank_locations,
  rank_previous_projects, rank_roles, count_projects_by_skill,
  list_current_projects, list_previous_projects,
  previous_project_employee_counts, current_project_employee_counts

  order (for rank_* types only — count_projects_by_skill and list_* have no order,
  they are always alphabetical):
    "desc" for largest/biggest/top/most/highest (default),
    "asc"  for smallest/least/fewest/lowest/bottom

  "all" (boolean, default false) — set true for a FULL count breakdown across every value of
  the dimension ("count employees in each department", "count employees by location/role/
  manager") rather than a top-N ranking. limit is ignored when "all" is true. Do NOT set "all"
  for questions with ranking/superlative language (top N, most, least, largest, smallest) —
  those want the existing ranked/extremum behavior instead.

  CRITICAL DISTINCTION — list_current_projects / list_previous_projects (a plain LIST of every
  distinct project name, NO employee count, NO ranking, NO default limit) vs rank_projects /
  rank_previous_projects (Top-N projects RANKED BY employee headcount, WITH counts):

  Use list_current_projects / list_previous_projects when the question just asks for the
  NAMES of projects, with no ranking/count/superlative language at all — "give the names of",
  "list", "show every/all", "what are the [current/previous] projects" and nothing else:
    "Give the names of all previous projects" -> list_previous_projects
    "List all previous projects" -> list_previous_projects
    "Show every previous project" -> list_previous_projects
    "Show all previous project names" -> list_previous_projects
    "What are all previous projects?" -> list_previous_projects
    "Give all current projects" -> list_current_projects
    "List current projects" -> list_current_projects
    "Show all current project names" -> list_current_projects
    "What are the current projects?" -> list_current_projects
    "Show currnt projects" -> list_current_projects

  Use rank_projects / rank_previous_projects ONLY when the question explicitly asks to
  RANK/SORT by employee count or names a ranking/superlative ("top", "most", "highest",
  "biggest", "by employee count/headcount", "which project has the most/fewest employees"):
    "Top previous projects" -> rank_previous_projects
    "Previous projects by employee count" -> rank_previous_projects
    "Which previous project has the most employees?" -> rank_previous_projects
    "Top current projects" -> rank_projects
    "Current projects by employee count" -> rank_projects
    "Which current project has the highest number of employees?" -> rank_projects
    "Which projects have the most employees?" -> rank_projects

  rank_projects / rank_previous_projects "limit": set it to the number ONLY when the
  question names an explicit count ("top 5", "top 20", "bottom 3") — that N becomes the
  exact number of projects returned. Use null when no explicit number is present at all,
  including bare "top"/"rank"/"by employee count" with no number — a null limit means
  EVERY project is returned, sorted by employee count. There is no default of 10:
    "Top 5 previous projects" -> rank_previous_projects, limit 5
    "Top 20 current projects" -> rank_projects, limit 20
    "Show top 15 projects by employee count" -> rank_projects, limit 15
    "Top previous projects" (no number) -> rank_previous_projects, limit null (all)
    "Previous projects by employee count" -> rank_previous_projects, limit null (all)
    "Rank all previous projects" -> rank_previous_projects, limit null (all)
    "Show current projects by employee count" -> rank_projects, limit null (all)

  A bare "list"/"show"/"give"/"what are" with NO ranking/count wording is ALWAYS the
  list_* type, even though the verb "list" is also used loosely in casual speech for
  rank_* questions elsewhere in this prompt — for previous/current PROJECTS specifically,
  the presence or absence of ranking/superlative/count language is what decides between
  list_* and rank_*, never the verb alone.

  CRITICAL DISTINCTION — previous_project_employee_counts / current_project_employee_counts
  (EVERY distinct project name PAIRED WITH ITS OWN employee count, NO LIMIT, NOT ranked or
  truncated, alphabetical) vs rank_projects/rank_previous_projects (sorted BY employee count,
  descending/ascending; limited to N only when an explicit "top N"/"bottom N" number is
  given, otherwise every project) vs list_current_projects/list_previous_projects (names
  only, NO counts at all):

  Use previous_project_employee_counts / current_project_employee_counts when the question
  asks for ALL/EVERY project's name together with a count of employees for each one, with NO
  ranking/superlative/"top N"/"BY employee count" language — it wants the full list AND the
  counts, not a sorted Top-N slice:
    "Give me all previous projects and the count of employees for each project." ->
      previous_project_employee_counts
    "List all previous projects with employee count." -> previous_project_employee_counts
    "Show every previous project with employee count." -> previous_project_employee_counts
    "List all current projects with employee count." -> current_project_employee_counts
    "Show every current project and employee count." -> current_project_employee_counts
    "Give me every current project along with its employee count." ->
      current_project_employee_counts

  This is always ONE single "aggregation" intent — NEVER split it into a multi_intent with a
  list_* sub-intent plus a rank_* sub-intent. "and the count of employees for each project" is
  part of the SAME single request as "all previous projects", not a second question.

  Still use rank_projects/rank_previous_projects (sorted by count, all projects unless an
  explicit "top N" is given) when the question asks to RANK/SORT by count or uses ranking/
  superlative language, even if it also mentions employee count — "top", "most", "highest",
  "largest", "biggest", "BY employee count", "BY headcount":
    "Previous projects by employee count" -> rank_previous_projects (all, no number given)
    "Top previous projects" -> rank_previous_projects (all, no number given)
    "Which previous project has the most employees?" -> rank_previous_projects

  Still use list_current_projects/list_previous_projects (names only) when the question asks
  only for the NAMES, with NO employee-count wording anywhere in it:
    "List all previous projects" -> list_previous_projects (no counts mentioned)

TRAVERSAL TYPES:
  coworkers_project, same_manager, shared_skills, connecting_projects, same_department

COMPARISON fields (intent "comparison" — compare 2+ NAMED things side by side):
  subject_type : "employee" (default), "department", or "manager" — what kind of thing is
                 being compared. Two department NAMES or two manager NAMES, never mixed with
                 employee names.
  subjects     : a JSON array of the verbatim names being compared — always 2 or more.
  aspect       : "full" (default — a complete side-by-side profile comparison) or one narrow
                 dimension: "allocation", "project", "skills", "experience", "department",
                 "manager", "role". Use a narrow aspect when the question asks to compare ONE
                 specific thing about named employees (e.g. "Compare the allocations of X and
                 Y" -> aspect "allocation"); use "full" for a general "Compare X and Y."

  "Compare Chandana and Shivani." / "Compare two employees." -> subject_type "employee",
  aspect "full". "Compare departments." / "Compare managers." with no names given is NOT
  answerable as a comparison (nothing to compare) — only emit "comparison" when at least 2
  concrete names are present in the question; otherwise treat it as its own intent normally
  (e.g. a plain aggregation/employee_search question) or fall back to whatever intent best
  fits the literal question.

CRITICAL RULE — Extract names VERBATIM from the question:
- Copy character-for-character, including & / - and ALL words.
- Names with & must be complete (e.g. "AiB & Automation", NEVER just "AiB").
- Do NOT shorten, paraphrase, or summarise any name.

CRITICAL RULE — STOP at the predicate, never include it in a filter value:
- A filter value (department/skill/project/role/manager/location) is a NOUN PHRASE only —
  it never includes the verb/predicate clause that comes after it in the question.
- Stop extraction BEFORE words such as: located, working, working on, based, having, with,
  whose, who have, who know, who are, who work on, assigned to, involved in,
  currently working on, currently located in.
- "employees in AiB & Automation located" → department is "AiB & Automation" (NOT "AiB & Automation located").
- "employees in AiB & Automation working on" → department is "AiB & Automation" (NOT "... working on").
- "employees in Modern Workplace who know React" → department is "Modern Workplace" (NOT "... who know React").

CRITICAL RULE — "all employees" / "everyone" / "employees in <group>" is NOT a person:
- Phrases like "all employees", "everyone", "every employee", or "employees in/of <department/skill/project>"
  refer to a GROUP, never a single named individual.
- Questions asking for an attribute (role, department, skill, location, etc.) of such a group
  must be classified as employee_search with the matching filter — NEVER as employee_relationship.
- employee_relationship is ONLY for one or more EXPLICITLY NAMED people (e.g. "Chandana J", "Navya and Ora Vaibhav").

Return ONLY a valid JSON object. No explanation. No markdown.

Examples:

"Who works in AiB & Automation?"
{{"intent":"employee_search","filters":{{"department":"AiB & Automation"}}}}

"Who knows React?"
{{"intent":"employee_search","filters":{{"skill":"React"}}}}

"Find Python developers."
{{"intent":"employee_search","filters":{{"skill":"Python"}}}}

"Show me all React developers."
{{"intent":"employee_search","filters":{{"skill":"React"}}}}

"List Azure developers in Modern Workplace."
{{"intent":"employee_search","filters":{{"skill":"Azure","department":"Modern Workplace"}}}}

"Who works on Bench?"
{{"intent":"employee_search","filters":{{"project":"Bench"}}}}

"Who previously worked on FAB AIDA?"
{{"intent":"employee_search","filters":{{"previous_project":"FAB AIDA"}}}}

"Who worked on FAB AIDA in the past?"
{{"intent":"employee_search","filters":{{"previous_project":"FAB AIDA"}}}}

"Which employees have FAB AIDA as a past project?"
{{"intent":"employee_search","filters":{{"previous_project":"FAB AIDA"}}}}

"Who has FAB AIDA as a previous project?"
{{"intent":"employee_search","filters":{{"previous_project":"FAB AIDA"}}}}

"Which employees worked on previous project FAB AIDA?"
{{"intent":"employee_search","filters":{{"previous_project":"FAB AIDA"}}}}

"List employees who worked on Intel-Ask Intel Bot"
{{"intent":"employee_search","filters":{{"previous_project":"Intel-Ask Intel Bot"}}}}

"Who reports to Anil Kumar Reddy Aduri?"
{{"intent":"employee_search","filters":{{"manager":"Anil Kumar Reddy Aduri"}}}}

"Show team members under Kavali Archana"
{{"intent":"employee_search","filters":{{"manager":"Kavali Archana"}}}}

"Who are the direct reports of Anil Kumar Reddy Aduri?"
{{"intent":"employee_search","filters":{{"manager":"Anil Kumar Reddy Aduri"}}}}

"Show me Kavali Archana's team."
{{"intent":"employee_search","filters":{{"manager":"Kavali Archana"}}}}

"What is Kavali Archana's team?"
{{"intent":"employee_search","filters":{{"manager":"Kavali Archana"}}}}

"Which employees are managed by Anil Kumar Reddy Aduri?"
{{"intent":"employee_search","filters":{{"manager":"Anil Kumar Reddy Aduri"}}}}

"Who knows React in Hyderabad?"
{{"intent":"employee_search","filters":{{"skill":"React","location":"Hyderabad"}}}}

"Who in AiB & Automation knows React?"
{{"intent":"employee_search","filters":{{"department":"AiB & Automation","skill":"React"}}}}

"Who in AiB & Automation works on Bench?"
{{"intent":"employee_search","filters":{{"department":"AiB & Automation","project":"Bench"}}}}

"Who reports to Anil Kumar Reddy Aduri and knows React?"
{{"intent":"employee_search","filters":{{"manager":"Anil Kumar Reddy Aduri","skill":"React"}}}}

"Who reports to Anil Kumar Reddy Aduri and works on Bench?"
{{"intent":"employee_search","filters":{{"manager":"Anil Kumar Reddy Aduri","project":"Bench"}}}}

"Who knows React and works on Bench?"
{{"intent":"employee_search","filters":{{"skill":"React","project":"Bench"}}}}

"Which Software Engineers know React?"
{{"intent":"employee_search","filters":{{"role":"Software Engineer","skill":"React"}}}}

"Which Software Engineers work on Bench?"
{{"intent":"employee_search","filters":{{"role":"Software Engineer","project":"Bench"}}}}

"Who in Hyderabad belongs to AiB & Automation?"
{{"intent":"employee_search","filters":{{"location":"Hyderabad","department":"AiB & Automation"}}}}

"Who in AiB & Automation knows React and works on Bench?"
{{"intent":"employee_search","filters":{{"department":"AiB & Automation","skill":"React","project":"Bench"}}}}

"Who in AiB & Automation knows React and reports to Anil Kumar Reddy Aduri?"
{{"intent":"employee_search","filters":{{"department":"AiB & Automation","skill":"React","manager":"Anil Kumar Reddy Aduri"}}}}

"Who knows React, works on Bench and reports to Anil Kumar Reddy Aduri?"
{{"intent":"employee_search","filters":{{"skill":"React","project":"Bench","manager":"Anil Kumar Reddy Aduri"}}}}

"Who in AiB & Automation knows React, works on Bench, reports to Anil Kumar Reddy Aduri and is located in Hyderabad?"
{{"intent":"employee_search","filters":{{"department":"AiB & Automation","skill":"React","project":"Bench","manager":"Anil Kumar Reddy Aduri","location":"Hyderabad"}}}}

"React developers in Hyderabad"
{{"intent":"employee_search","filters":{{"skill":"React","location":"Hyderabad"}}}}

"Python developers in AiB & Automation"
{{"intent":"employee_search","filters":{{"skill":"Python","department":"AiB & Automation"}}}}

"Employees under Anil Kumar Reddy Aduri who know React"
{{"intent":"employee_search","filters":{{"manager":"Anil Kumar Reddy Aduri","skill":"React"}}}}

"Tell me about Chandana J"
{{"intent":"employee_profile","employee":"Chandana J"}}

"Who is Chandana J?"
{{"intent":"employee_profile","employee":"Chandana J"}}

"Give me details of Chandana J"
{{"intent":"employee_profile","employee":"Chandana J"}}

"Show me Chandana J's profile"
{{"intent":"employee_profile","employee":"Chandana J"}}

"Describe Chandana J"
{{"intent":"employee_profile","employee":"Chandana J"}}

"Give me a summary of Chandana J"
{{"intent":"employee_profile","employee":"Chandana J"}}

"What does Chandana J do?"
{{"intent":"employee_profile","employee":"Chandana J"}}

"Who is Chandana J's manager?"
{{"intent":"employee_relationship","employee":"Chandana J","relationship":"manager"}}

"Who does Chandana J report to?"
{{"intent":"employee_relationship","employee":"Chandana J","relationship":"manager"}}

"Who is Shivani Mahapatra's manager in Suntory-SunnyBot?"
{{"intent":"employee_relationship","employee":"Shivani Mahapatra","relationship":"manager"}}

"Who does Shivani Mahapatra report to on the Bronx DA Office - ECAB Editing Assistant (UC-7) project?"
{{"intent":"employee_relationship","employee":"Shivani Mahapatra","relationship":"manager"}}

"Which department does Chandana J belong to?"
{{"intent":"employee_relationship","employee":"Chandana J","relationship":"department"}}

"Which team is Chandana J in?"
{{"intent":"employee_relationship","employee":"Chandana J","relationship":"department"}}

"What skills does Chandana J have?"
{{"intent":"employee_relationship","employee":"Chandana J","relationship":"skill"}}

"What technologies does Chandana J know?"
{{"intent":"employee_relationship","employee":"Chandana J","relationship":"skill"}}

"What is Chandana J's job title?"
{{"intent":"employee_relationship","employee":"Chandana J","relationship":"role"}}

"What does Chandana J work as?"
{{"intent":"employee_relationship","employee":"Chandana J","relationship":"role"}}

"What is Chandana J's experience?"
{{"intent":"employee_relationship","employee":"Chandana J","relationship":"experience"}}

"How many years of experience does Chandana J have?"
{{"intent":"employee_relationship","employee":"Chandana J","relationship":"experience"}}

"What is Chandana J's total experience?"
{{"intent":"employee_relationship","employee":"Chandana J","relationship":"total_experience"}}

"What is Chandana J's internal experience?"
{{"intent":"employee_relationship","employee":"Chandana J","relationship":"internal_experience"}}

"Compare experience of Navya and Chandana."
{{"intent":"employee_relationship","employee":["Navya","Chandana"],"relationship":"experience"}}

"Show previous projects of Chandana J."
{{"intent":"employee_relationship","employee":"Chandana J","relationship":"previous_projects"}}

"What previous projects did Kuttubuddin Baig G work on?"
{{"intent":"employee_relationship","employee":"Kuttubuddin Baig G","relationship":"previous_projects"}}

"Compare skills of Chandana J and Raghu Kumar."
{{"intent":"employee_relationship","employee":["Chandana J","Raghu Kumar"],"relationship":"skill"}}

"Which project is Chandana J working on?"
{{"intent":"employee_relationship","employee":"Chandana J","relationship":"project"}}

"Where is Chandana J located?"
{{"intent":"employee_relationship","employee":"Chandana J","relationship":"location"}}

"What role does Chandana J have?"
{{"intent":"employee_relationship","employee":"Chandana J","relationship":"role"}}

"What are the roles of Navya Gonuguntla, Nutulapati Venkata Sumalika and Ora Vaibhav?"
{{"intent":"employee_relationship","employee":["Navya Gonuguntla","Nutulapati Venkata Sumalika","Ora Vaibhav"],"relationship":"role"}}

"What is Kuttubuddin's job title?"
{{"intent":"employee_relationship","employee":"Kuttubuddin","relationship":"role"}}

"What is Kuttubuddin's designation?"
{{"intent":"employee_relationship","employee":"Kuttubuddin","relationship":"role"}}

"What position does Kuttubuddin hold?"
{{"intent":"employee_relationship","employee":"Kuttubuddin","relationship":"role"}}

"What is Kuttubuddin's title?"
{{"intent":"employee_relationship","employee":"Kuttubuddin","relationship":"role"}}

"What is the role of Kuttubuddin in FAB Aura Backlog T&M project?"
{{"intent":"employee_relationship","employee":"Kuttubuddin","relationship":"project_role","project":"FAB Aura Backlog T&M"}}

"What role did Kuttubuddin have in FAB Aura Backlog T&M?"
{{"intent":"employee_relationship","employee":"Kuttubuddin","relationship":"project_role","project":"FAB Aura Backlog T&M"}}

"What was Kuttubuddin's role in FAB Aura Backlog T&M?"
{{"intent":"employee_relationship","employee":"Kuttubuddin","relationship":"project_role","project":"FAB Aura Backlog T&M"}}

"Which role did Kuttubuddin perform in FAB Aura Backlog T&M?"
{{"intent":"employee_relationship","employee":"Kuttubuddin","relationship":"project_role","project":"FAB Aura Backlog T&M"}}

"Show Kuttubuddin's role in his previous project FAB Aura Backlog T&M."
{{"intent":"employee_relationship","employee":"Kuttubuddin","relationship":"project_role","project":"FAB Aura Backlog T&M"}}

"Kuttubuddin worked as what on the Suntory-SunnyBot project?"
{{"intent":"employee_relationship","employee":"Kuttubuddin","relationship":"project_role","project":"Suntory-SunnyBot"}}

"Who are the managers of Chandana J and Anil Kumar Reddy Aduri?"
{{"intent":"employee_relationship","employee":["Chandana J","Anil Kumar Reddy Aduri"],"relationship":"manager"}}

"What is Neha Pallod's work email?"
{{"intent":"employee_relationship","employee":"Neha Pallod","relationship":"work_email"}}

"What is Neha Pallod's email?"
{{"intent":"employee_relationship","employee":"Neha Pallod","relationship":"work_email"}}

"Show Neha's email."
{{"intent":"employee_relationship","employee":"Neha","relationship":"work_email"}}

"Give me Neha's work email."
{{"intent":"employee_relationship","employee":"Neha","relationship":"work_email"}}

"Give me the roles of all employees working in AiB & Automation department"
{{"intent":"employee_search","filters":{{"department":"AiB & Automation"}}}}

"List the roles of employees in Modern Workplace."
{{"intent":"attribute_search","filters":{{"department":"Modern Workplace"}},"attribute":"role"}}

"Show the job titles of everyone in Engineering."
{{"intent":"attribute_search","filters":{{"department":"Engineering"}},"attribute":"role"}}

"What are the roles of employees in Data & AI?"
{{"intent":"attribute_search","filters":{{"department":"Data & AI"}},"attribute":"role"}}

"Give me the roles of all employees working in AiB & Automation department"
{{"intent":"attribute_search","filters":{{"department":"AiB & Automation"}},"attribute":"role"}}

"Give me the designations of everyone in Data & AI."
{{"intent":"attribute_search","filters":{{"department":"Data & AI"}},"attribute":"role"}}

"List software engineers in Modern Workplace."
{{"intent":"employee_search","filters":{{"role":"Software Engineer","department":"Modern Workplace"}}}}

"Show roles of employees in Modern Workplace who know React."
{{"intent":"attribute_search","filters":{{"department":"Modern Workplace","skill":"React"}},"attribute":"role"}}

"List skills of employees in AiB & Automation."
{{"intent":"attribute_search","filters":{{"department":"AiB & Automation"}},"attribute":"skills"}}

"List primary skills of employees in Data & AI."
{{"intent":"attribute_search","filters":{{"department":"Data & AI"}},"attribute":"skills"}}

"Show technical skills of everyone in AiB."
{{"intent":"attribute_search","filters":{{"department":"AiB"}},"attribute":"skills"}}

"Skills of Software Engineers in Modern Workplace."
{{"intent":"attribute_search","filters":{{"role":"Software Engineer","department":"Modern Workplace"}},"attribute":"skills"}}

"Who are the managers of employees in AiB & Automation?"
{{"intent":"attribute_search","filters":{{"department":"AiB & Automation"}},"attribute":"manager"}}

"List managers for Engineering employees."
{{"intent":"attribute_search","filters":{{"department":"Engineering"}},"attribute":"manager"}}

"Managers of employees in Hyderabad."
{{"intent":"attribute_search","filters":{{"location":"Hyderabad"}},"attribute":"manager"}}

"Which managers have employees with Python skills?"
{{"intent":"attribute_search","filters":{{"skill":"Python"}},"attribute":"manager"}}

"Which departments contain employees with React skills?"
{{"intent":"attribute_search","filters":{{"skill":"React"}},"attribute":"department"}}

"Where are employees in AiB & Automation located?"
{{"intent":"attribute_search","filters":{{"department":"AiB & Automation"}},"attribute":"location"}}

"Show locations of employees in Modern Workplace."
{{"intent":"attribute_search","filters":{{"department":"Modern Workplace"}},"attribute":"location"}}

"What projects are employees in AiB & Automation working on?"
{{"intent":"attribute_search","filters":{{"department":"AiB & Automation"}},"attribute":"project"}}

"Projects of employees having Python skill."
{{"intent":"attribute_search","filters":{{"skill":"Python"}},"attribute":"project"}}

"Which projects have employees with Azure skills?"
{{"intent":"attribute_search","filters":{{"skill":"Azure"}},"attribute":"project"}}

"Show previous projects of employees in AiB & Automation."
{{"intent":"attribute_search","filters":{{"department":"AiB & Automation"}},"attribute":"previous_projects"}}

"Which projects have Engineering employees worked on before?"
{{"intent":"attribute_search","filters":{{"department":"Engineering"}},"attribute":"previous_projects"}}

"Find Python developers and display their departments, locations, and projects"
{{"intent":"attribute_search","filters":{{"skill":"Python"}},"attribute":["department","location","project"]}}

"Show React developers along with their department and location."
{{"intent":"attribute_search","filters":{{"skill":"React"}},"attribute":["department","location"]}}

"List Azure developers with their role, department, and manager."
{{"intent":"attribute_search","filters":{{"skill":"Azure"}},"attribute":["role","department","manager"]}}

"Show total experience of employees in AiB."
{{"intent":"attribute_search","filters":{{"department":"AiB"}},"attribute":"total_experience"}}

"Show internal experience of employees in Modern Workplace."
{{"intent":"attribute_search","filters":{{"department":"Modern Workplace"}},"attribute":"internal_experience"}}

"List experience of Engineering employees."
{{"intent":"attribute_search","filters":{{"department":"Engineering"}},"attribute":"experience"}}

"Who is the most experienced employee in AiB & Automation?"
{{"intent":"experience_rank","filters":{{"department":"AiB & Automation"}},"order":"desc","limit":1}}

"Show the most experienced employees in Modern Workplace."
{{"intent":"experience_rank","filters":{{"department":"Modern Workplace"}},"order":"desc","limit":null}}

"Top 5 experienced employees."
{{"intent":"experience_rank","filters":{{}},"order":"desc","limit":5}}

"Senior-most employees."
{{"intent":"experience_rank","filters":{{}},"order":"desc","limit":null}}

"Who is the least experienced employee?"
{{"intent":"experience_rank","filters":{{}},"order":"asc","limit":1}}

"Show least experienced employees in AiB."
{{"intent":"experience_rank","filters":{{"department":"AiB"}},"order":"asc","limit":null}}

"Bottom 5 by experience."
{{"intent":"experience_rank","filters":{{}},"order":"asc","limit":5}}

"Junior-most employees."
{{"intent":"experience_rank","filters":{{}},"order":"asc","limit":null}}

"Sort employees by experience."
{{"intent":"experience_rank","filters":{{}},"order":"desc","limit":null}}

"Sort by total experience ascending."
{{"intent":"experience_rank","filters":{{}},"order":"asc","limit":null}}

"Most experienced React developers."
{{"intent":"experience_rank","filters":{{"skill":"React"}},"order":"desc","limit":null}}

"Least experienced employees in Hyderabad."
{{"intent":"experience_rank","filters":{{"location":"Hyderabad"}},"order":"asc","limit":null}}

"Top experienced employees in AiB & Automation with Azure skills."
{{"intent":"experience_rank","filters":{{"department":"AiB & Automation","skill":"Azure"}},"order":"desc","limit":null}}

"Employees with Python skill ordered by experience."
{{"intent":"experience_rank","filters":{{"skill":"Python"}},"order":"desc","limit":null}}

"Show employees with more than 8 years experience who know Azure"
{{"intent":"employee_search","filters":{{"skill":"Azure","min_experience":8}}}}

"Who knows Python and has more than 5 years of experience?"
{{"intent":"employee_search","filters":{{"skill":"Python","min_experience":5}}}}

"Employees in AiB & Automation with less than 3 years experience."
{{"intent":"employee_search","filters":{{"department":"AiB & Automation","max_experience":3}}}}

"How many employees know React and have more than 8 years experience?"
{{"intent":"count_query","filters":{{"skill":"React","min_experience":8}}}}

"How many employees are in AiB & Automation?"
{{"intent":"count_query","filters":{{"department":"AiB & Automation"}}}}

"How many employees know React?"
{{"intent":"count_query","filters":{{"skill":"React"}}}}

"How many employees work on Bench?"
{{"intent":"count_query","filters":{{"project":"Bench"}}}}

"How many employees report to Anil Kumar Reddy Aduri?"
{{"intent":"count_query","filters":{{"manager":"Anil Kumar Reddy Aduri"}}}}

"Who knows Python and React?"
{{"intent":"skill_comparison","skills_and":["Python","React"],"skills_or":[],"skills_not":[],"base_filters":{{}}}}

"Who knows Python or Java?"
{{"intent":"skill_comparison","skills_and":[],"skills_or":["Python","Java"],"skills_not":[],"base_filters":{{}}}}

"Who knows React but not Angular?"
{{"intent":"skill_comparison","skills_and":["React"],"skills_or":[],"skills_not":["Angular"],"base_filters":{{}}}}

"Who in AiB & Automation knows Python and React but not Angular?"
{{"intent":"skill_comparison","skills_and":["Python","React"],"skills_or":[],"skills_not":["Angular"],"base_filters":{{"department":"AiB & Automation"}}}}

"Who knows Python or Java but not .NET?"
{{"intent":"skill_comparison","skills_and":[],"skills_or":["Python","Java"],"skills_not":[".NET"],"base_filters":{{}}}}

"Which department has the most employees?"
{{"intent":"aggregation","aggregation_type":"rank_departments","limit":10,"order":"desc"}}

"Largest department"
{{"intent":"aggregation","aggregation_type":"rank_departments","limit":1,"order":"desc"}}

"Smallest department"
{{"intent":"aggregation","aggregation_type":"rank_departments","limit":1,"order":"asc"}}

"Department with the fewest employees"
{{"intent":"aggregation","aggregation_type":"rank_departments","limit":1,"order":"asc"}}

"Top 5 departments by headcount"
{{"intent":"aggregation","aggregation_type":"rank_departments","limit":5,"order":"desc"}}

"What is Bench-India's headcount?"
{{"intent":"count_query","filters":{{"project":"Bench-India"}}}}

"Who are the top managers by team size?"
{{"intent":"aggregation","aggregation_type":"rank_managers","limit":10,"order":"desc"}}

"What are the most common skills?"
{{"intent":"aggregation","aggregation_type":"rank_skills","limit":10,"order":"desc"}}

"What is the least common skill?"
{{"intent":"aggregation","aggregation_type":"rank_skills","limit":1,"order":"asc"}}

"Which projects have the most employees?"
{{"intent":"aggregation","aggregation_type":"rank_projects","limit":null,"order":"desc"}}

"Smallest project"
{{"intent":"aggregation","aggregation_type":"rank_projects","limit":1,"order":"asc"}}

"Top 5 current projects by employee count"
{{"intent":"aggregation","aggregation_type":"rank_projects","limit":5,"order":"desc"}}

"Location with the fewest employees"
{{"intent":"aggregation","aggregation_type":"rank_locations","limit":1,"order":"asc"}}

"List previous projects"
{{"intent":"aggregation","aggregation_type":"list_previous_projects"}}

"Give me the list of previous projects"
{{"intent":"aggregation","aggregation_type":"list_previous_projects"}}

"Show all previous projects"
{{"intent":"aggregation","aggregation_type":"list_previous_projects"}}

"What are the previous projects?"
{{"intent":"aggregation","aggregation_type":"list_previous_projects"}}

"Give the names of all previous projects"
{{"intent":"aggregation","aggregation_type":"list_previous_projects"}}

"Show every previous project"
{{"intent":"aggregation","aggregation_type":"list_previous_projects"}}

"Show all previous project names"
{{"intent":"aggregation","aggregation_type":"list_previous_projects"}}

"Give all current projects"
{{"intent":"aggregation","aggregation_type":"list_current_projects"}}

"List current projects"
{{"intent":"aggregation","aggregation_type":"list_current_projects"}}

"Show all current project names"
{{"intent":"aggregation","aggregation_type":"list_current_projects"}}

"What are the current projects?"
{{"intent":"aggregation","aggregation_type":"list_current_projects"}}

"Give me all previous projects and the count of employees for each project."
{{"intent":"aggregation","aggregation_type":"previous_project_employee_counts"}}

"List all previous projects with employee count."
{{"intent":"aggregation","aggregation_type":"previous_project_employee_counts"}}

"Show every previous project with employee count."
{{"intent":"aggregation","aggregation_type":"previous_project_employee_counts"}}

"List all current projects with employee count."
{{"intent":"aggregation","aggregation_type":"current_project_employee_counts"}}

"Show every current project and employee count."
{{"intent":"aggregation","aggregation_type":"current_project_employee_counts"}}

"Top previous projects"
{{"intent":"aggregation","aggregation_type":"rank_previous_projects","limit":null,"order":"desc"}}

"Top 5 previous projects"
{{"intent":"aggregation","aggregation_type":"rank_previous_projects","limit":5,"order":"desc"}}

"Top 20 current projects"
{{"intent":"aggregation","aggregation_type":"rank_projects","limit":20,"order":"desc"}}

"Show top 15 projects by employee count"
{{"intent":"aggregation","aggregation_type":"rank_projects","limit":15,"order":"desc"}}

"Previous projects by employee count"
{{"intent":"aggregation","aggregation_type":"rank_previous_projects","limit":null,"order":"desc"}}

"Rank all previous projects"
{{"intent":"aggregation","aggregation_type":"rank_previous_projects","limit":null,"order":"desc"}}

"Which previous project has the most employees?"
{{"intent":"aggregation","aggregation_type":"rank_previous_projects","limit":null,"order":"desc"}}

"Top current projects"
{{"intent":"aggregation","aggregation_type":"rank_projects","limit":null,"order":"desc"}}

"Current projects by employee count"
{{"intent":"aggregation","aggregation_type":"rank_projects","limit":null,"order":"desc"}}

"Which current project has the highest number of employees?"
{{"intent":"aggregation","aggregation_type":"rank_projects","limit":null,"order":"desc"}}

"How many projects involve React developers?"
{{"intent":"aggregation","aggregation_type":"count_projects_by_skill","skill":"React"}}

"How many projects use Python?"
{{"intent":"aggregation","aggregation_type":"count_projects_by_skill","skill":"Python"}}

"Who are Chandana J's coworkers on the same project?"
{{"intent":"graph_traversal","traversal_type":"coworkers_project","employee":"Chandana J"}}

"Who has the same manager as Chandana J?"
{{"intent":"graph_traversal","traversal_type":"same_manager","employee":"Chandana J"}}

"Find employees in the same department as Chandana J"
{{"intent":"graph_traversal","traversal_type":"same_department","employee":"Chandana J"}}

"Who works in the same department as Chandana J?"
{{"intent":"graph_traversal","traversal_type":"same_department","employee":"Chandana J"}}

"Who shares skills with Chandana J?"
{{"intent":"graph_traversal","traversal_type":"shared_skills","employee":"Chandana J"}}

"Who works with Chandana J?"
{{"intent":"graph_traversal","traversal_type":"coworkers_project","employee":"Chandana J"}}

"Who works on the same project as Chandana J?"
{{"intent":"graph_traversal","traversal_type":"coworkers_project","employee":"Chandana J"}}

"Team members of Chandana J"
{{"intent":"graph_traversal","traversal_type":"coworkers_project","employee":"Chandana J"}}

"Team members under Chandana J"
{{"intent":"employee_search","filters":{{"manager":"Chandana J"}}}}

"What projects do Chandana J and Anil Kumar work on together?"
{{"intent":"graph_traversal","traversal_type":"connecting_projects","employee":"Chandana J","employee2":"Anil Kumar"}}

"What connects Chandana J and Anil Kumar?"
{{"intent":"graph_traversal","traversal_type":"connecting_projects","employee":"Chandana J","employee2":"Anil Kumar"}}

"Who is Shivani Mahapatra's reporting manager?"
{{"intent":"employee_relationship","employee":"Shivani Mahapatra","relationship":"manager"}}

"Who is the reporting manager of Shivani Mahapatra?"
{{"intent":"employee_relationship","employee":"Shivani Mahapatra","relationship":"manager"}}

"Who is P Siva Krishna's reporting manager?"
{{"intent":"employee_relationship","employee":"P Siva Krishna","relationship":"manager"}}

"Show reporting manager of Vineet Kumar."
{{"intent":"employee_relationship","employee":"Vineet Kumar","relationship":"manager"}}

"Who does Navya Gonuguntla report to?"
{{"intent":"employee_relationship","employee":"Navya Gonuguntla","relationship":"manager"}}

"Who is PM of Shivani Mahapatra's project?"
{{"intent":"employee_relationship","employee":"Shivani Mahapatra","relationship":"project_pm"}}

"Who is the project manager for Shivani Mahapatra?"
{{"intent":"employee_relationship","employee":"Shivani Mahapatra","relationship":"project_pm"}}

"Who is P Siva Krishna's PM?"
{{"intent":"employee_relationship","employee":"P Siva Krishna","relationship":"project_pm"}}

"Who is P Siva Krishna's project manager?"
{{"intent":"employee_relationship","employee":"P Siva Krishna","relationship":"project_pm"}}

"Who is Navya Gonuguntla's project manager?"
{{"intent":"employee_relationship","employee":"Navya Gonuguntla","relationship":"project_pm"}}

"Who is the PM of Ora Vaibhav?"
{{"intent":"employee_relationship","employee":"Ora Vaibhav","relationship":"project_pm"}}

"What is Shivani Mahapatra's allocation?"
{{"intent":"employee_relationship","employee":"Shivani Mahapatra","relationship":"allocation"}}

"What is Shivani Mahapatra's allocation percentage?"
{{"intent":"employee_relationship","employee":"Shivani Mahapatra","relationship":"allocation"}}

"What is Shivani Mahapatra's project number?"
{{"intent":"employee_relationship","employee":"Shivani Mahapatra","relationship":"project_number"}}

"What is the project number for Chandana J's current project?"
{{"intent":"employee_relationship","employee":"Chandana J","relationship":"project_number"}}

"Which client is Shivani Mahapatra working for?"
{{"intent":"employee_relationship","employee":"Shivani Mahapatra","relationship":"client"}}

"What clients has Chandana J worked with?"
{{"intent":"employee_relationship","employee":"Chandana J","relationship":"client"}}

"Show reporting managers of AiB & Automation employees."
{{"intent":"attribute_search","filters":{{"department":"AiB & Automation"}},"attribute":"manager"}}

"Show reporting managers of employees working on Suntory-SunnyBot."
{{"intent":"attribute_search","filters":{{"project":"Suntory-SunnyBot"}},"attribute":"manager"}}

"Show PMs of employees working on Bench."
{{"intent":"attribute_search","filters":{{"project":"Bench"}},"attribute":"project_pm"}}

"Show PMs on Suntory-SunnyBot."
{{"intent":"attribute_search","filters":{{"project":"Suntory-SunnyBot"}},"attribute":"project_pm"}}

"Show PMs on FAB AIDA."
{{"intent":"attribute_search","filters":{{"project":"FAB AIDA"}},"attribute":"project_pm"}}

"Show project managers on BFL Auto Lease."
{{"intent":"attribute_search","filters":{{"project":"BFL Auto Lease"}},"attribute":"project_pm"}}

"Show allocation percentages on Suntory-SunnyBot."
{{"intent":"attribute_search","filters":{{"project":"Suntory-SunnyBot"}},"attribute":"allocation"}}

"Show allocation percentages on BFL Auto Lease."
{{"intent":"attribute_search","filters":{{"project":"BFL Auto Lease"}},"attribute":"allocation"}}

"Who are the PMs for employees in AiB & Automation?"
{{"intent":"attribute_search","filters":{{"department":"AiB & Automation"}},"attribute":"project_pm"}}

"Show allocation percentages of employees working on Suntory-SunnyBot."
{{"intent":"attribute_search","filters":{{"project":"Suntory-SunnyBot"}},"attribute":"allocation"}}

"What is the allocation of Python developers?"
{{"intent":"attribute_search","filters":{{"skill":"Python"}},"attribute":"allocation"}}

"Show project numbers of Python developers."
{{"intent":"attribute_search","filters":{{"skill":"Python"}},"attribute":"project_number"}}

"Show clients of employees working on SunnyBot."
{{"intent":"attribute_search","filters":{{"project":"SunnyBot"}},"attribute":"client"}}

"Which clients do AiB & Automation employees work with?"
{{"intent":"attribute_search","filters":{{"department":"AiB & Automation"}},"attribute":"client"}}

PARTIAL / MISSPELLED NAMES — extract the name AS-IS from the question, even if it
appears partial (first name only) or contains a typo. The downstream system resolves
partial names to full canonical names automatically. Do NOT try to guess or complete
the name yourself — copy what the user typed.
  "chandna"  → employee: "chandna"
  "shivni"   → employee: "shivni"
  "P Siva"   → employee: "P Siva"
  "Chandana" → employee: "Chandana"

SYNONYM SUPPORT — treat these phrases as EXACTLY equivalent to the canonical term:
  "reporting manager" / "lead" / "supervisor" → relationship/attribute: "manager"
  "PM" / "project manager"                    → relationship/attribute: "project_pm"
  "current project" / "working on" / "active project" / "assigned project" → "project"
  "previous project" / "old project" / "historical project" / "earlier project" / "worked before" → "previous_projects"
  "department" / "team" / "business unit" / "group"  → filter/attribute: "department"
  "designation" / "title" / "position" / "role"      → attribute: "role"
  "allocation %" / "allocation percentage"            → "allocation"

MULTI-INTENT — when a SINGLE question asks for TWO DISTINCT pieces of information
(e.g. manager AND project of the same person, or who-reports-to AND their skills),
return a multi_intent wrapper instead of choosing only one:

  {{"intent":"multi_intent","intents":[<sub-intent-1>,<sub-intent-2>]}}

  Each sub-intent is a fully valid single-intent JSON (employee_relationship,
  employee_search, attribute_search, etc.). Use multi_intent ONLY when a single
  intent cannot capture the full question without losing part of it.
  Questions that ask for ONE kind of information — even about multiple people — are
  NOT multi-intent; use a plain single intent.

Multi-intent examples:

"Who is Shivani's manager and what project is she working on?"
{{"intent":"multi_intent","intents":[
  {{"intent":"employee_relationship","employee":"Shivani","relationship":"manager"}},
  {{"intent":"employee_relationship","employee":"Shivani","relationship":"project"}}
]}}

"Who is Chandana J's manager and what are her skills?"
{{"intent":"multi_intent","intents":[
  {{"intent":"employee_relationship","employee":"Chandana J","relationship":"manager"}},
  {{"intent":"employee_relationship","employee":"Chandana J","relationship":"skill"}}
]}}

"Who reports to Anil and what skills do they have?"
{{"intent":"multi_intent","intents":[
  {{"intent":"employee_search","filters":{{"manager":"Anil"}}}},
  {{"intent":"attribute_search","filters":{{"manager":"Anil"}},"attribute":"skills"}}
]}}

"Show employees in AIB department and their current projects"
{{"intent":"attribute_search","filters":{{"department":"AIB"}},"attribute":"project"}}

"Who is P Siva's PM and what is his allocation?"
{{"intent":"multi_intent","intents":[
  {{"intent":"employee_relationship","employee":"P Siva","relationship":"project_pm"}},
  {{"intent":"employee_relationship","employee":"P Siva","relationship":"allocation"}}
]}}

"Who is Shivani Mahapatra's reporting manager and who are the project managers of all her projects?"
{{"intent":"multi_intent","intents":[
  {{"intent":"employee_relationship","employee":"Shivani Mahapatra","relationship":"manager"}},
  {{"intent":"employee_relationship","employee":"Shivani Mahapatra","relationship":"project_pm"}}
]}}

Additional synonym examples (partial/misspelled names, synonyms for intents):

"Who is chandna manager"
{{"intent":"employee_relationship","employee":"chandna","relationship":"manager"}}

"Who is shivni"
{{"intent":"employee_profile","employee":"shivni"}}

"whos reporting manager of siva"
{{"intent":"employee_relationship","employee":"siva","relationship":"manager"}}

"show currnt projects"
{{"intent":"aggregation","aggregation_type":"list_current_projects"}}

"Who is Chandana's lead?"
{{"intent":"employee_relationship","employee":"Chandana","relationship":"manager"}}

"Who is Ora's supervisor?"
{{"intent":"employee_relationship","employee":"Ora","relationship":"manager"}}

"What team is Chandana J in?"
{{"intent":"employee_relationship","employee":"Chandana J","relationship":"department"}}

"What designation does Chandana J have?"
{{"intent":"employee_relationship","employee":"Chandana J","relationship":"role"}}

"What is Chandana J working on?"
{{"intent":"employee_relationship","employee":"Chandana J","relationship":"project"}}

"What active projects does Chandana J have?"
{{"intent":"employee_relationship","employee":"Chandana J","relationship":"project"}}

"What previous work has Chandana J done?"
{{"intent":"employee_relationship","employee":"Chandana J","relationship":"previous_projects"}}

"What older projects did Chandana J work on?"
{{"intent":"employee_relationship","employee":"Chandana J","relationship":"previous_projects"}}

"AiB & Automation department are working"
{{"intent":"employee_search","filters":{{"department":"AiB & Automation"}}}}

Phase 2 examples — relationship-count / allocation filters:

"Show employees working on more than one project."
{{"intent":"employee_search","filters":{{"min_project_count":2}}}}

"Which employees are allocated to multiple projects?"
{{"intent":"employee_search","filters":{{"min_project_count":2}}}}

"Show employees with multiple skills."
{{"intent":"employee_search","filters":{{"min_skill_count":2}}}}

"Which employees have no current project?"
{{"intent":"employee_search","filters":{{"max_project_count":0}}}}

"Employees not assigned to any project."
{{"intent":"employee_search","filters":{{"max_project_count":0}}}}

"Employees in Hyderabad with allocation greater than 50%."
{{"intent":"employee_search","filters":{{"location":"Hyderabad","min_allocation":50}}}}

"Employees with allocation less than 50%."
{{"intent":"employee_search","filters":{{"max_allocation":50}}}}

"Employees with allocation between 40 and 80 percent."
{{"intent":"employee_search","filters":{{"min_allocation":40,"max_allocation":80}}}}

"Employees in AiB & Automation working on SunnyBot."
{{"intent":"employee_search","filters":{{"department":"AiB & Automation","project":"SunnyBot"}}}}

"Employees under Kavali Archana with Python skills."
{{"intent":"employee_search","filters":{{"manager":"Kavali Archana","skill":"Python"}}}}

Phase 2 examples — OR / NOT within one dimension:

"Employees in Hyderabad or Bangalore."
{{"intent":"employee_search","filters":{{"location":["Hyderabad","Bangalore"]}}}}

"Employees in AiB & Automation or Data & Analytics with Python skills."
{{"intent":"employee_search","filters":{{"department":["AiB & Automation","Data & Analytics"],"skill":"Python"}}}}

"Employees not in Hyderabad."
{{"intent":"employee_search","filters":{{"not_location":"Hyderabad"}}}}

"Employees not managed by Kavali Archana."
{{"intent":"employee_search","filters":{{"not_manager":"Kavali Archana"}}}}

"Employees not in AiB & Automation or Data & Analytics."
{{"intent":"employee_search","filters":{{"not_department":["AiB & Automation","Data & Analytics"]}}}}

Phase 2 examples — count-by-dimension aggregation:

"Count employees in each department."
{{"intent":"aggregation","aggregation_type":"rank_departments","all":true}}

"Count employees by location."
{{"intent":"aggregation","aggregation_type":"rank_locations","all":true}}

"Count employees by role."
{{"intent":"aggregation","aggregation_type":"rank_roles","all":true}}

"Count employees by manager."
{{"intent":"aggregation","aggregation_type":"rank_managers","all":true}}

"Which department has the highest number of employees?"
{{"intent":"aggregation","aggregation_type":"rank_departments","order":"desc","limit":1}}

"Which manager has the largest team?"
{{"intent":"aggregation","aggregation_type":"rank_managers","order":"desc","limit":1}}

Phase 2 examples — ranking/sorting by a metric other than experience:

"Who has the most skills?"
{{"intent":"experience_rank","filters":{{}},"order":"desc","limit":1,"metric":"skill_count"}}

"Top 5 employees by number of skills."
{{"intent":"experience_rank","filters":{{}},"order":"desc","limit":5,"metric":"skill_count"}}

"Which employee is working on the highest number of projects?"
{{"intent":"experience_rank","filters":{{}},"order":"desc","limit":1,"metric":"project_count"}}

"Employees sorted by project count."
{{"intent":"experience_rank","filters":{{}},"order":"desc","limit":null,"metric":"project_count"}}

"Employees sorted by allocation."
{{"intent":"experience_rank","filters":{{}},"order":"desc","limit":null,"metric":"allocation"}}

"Employees sorted alphabetically."
{{"intent":"employee_search","filters":{{}},"all_employees":true}}

"How many employees are there in total?"
{{"intent":"count_query","filters":{{}},"all_employees":true}}

Phase 2 examples — comparison:

"Compare Chandana and Shivani."
{{"intent":"comparison","subject_type":"employee","subjects":["Chandana","Shivani"],"aspect":"full"}}

"Compare Chandana J and Shivani Mahapatra's allocations."
{{"intent":"comparison","subject_type":"employee","subjects":["Chandana J","Shivani Mahapatra"],"aspect":"allocation"}}

"Compare the current projects of Chandana J and Shivani Mahapatra."
{{"intent":"comparison","subject_type":"employee","subjects":["Chandana J","Shivani Mahapatra"],"aspect":"project"}}

"Compare the skills of Chandana J and Ora Vaibhav."
{{"intent":"comparison","subject_type":"employee","subjects":["Chandana J","Ora Vaibhav"],"aspect":"skills"}}

"Compare the experience of Chandana J and Ora Vaibhav."
{{"intent":"comparison","subject_type":"employee","subjects":["Chandana J","Ora Vaibhav"],"aspect":"experience"}}

"Compare the managers of Chandana J and Ora Vaibhav."
{{"intent":"comparison","subject_type":"employee","subjects":["Chandana J","Ora Vaibhav"],"aspect":"manager"}}

"Compare AiB & Automation and Data & Analytics departments."
{{"intent":"comparison","subject_type":"department","subjects":["AiB & Automation","Data & Analytics"],"aspect":"full"}}

"Compare Kavali Archana and Anil Kumar Reddy Aduri as managers."
{{"intent":"comparison","subject_type":"manager","subjects":["Kavali Archana","Anil Kumar Reddy Aduri"],"aspect":"full"}}

Question: "{question}"
"""

# ---------------------------------------------------------------------------
# Trailing-predicate cleanup — strips verb/predicate clauses the LLM sometimes
# sweeps into a filter value (e.g. "AiB & Automation located" -> "AiB & Automation")
# ---------------------------------------------------------------------------

# Longer/more specific phrases first so the alternation prefers them over their
# own shorter substrings (e.g. "working on" must win over bare "working").
_TRAILING_PREDICATE_PATTERN = re.compile(
    r"\b(?:"
    r"currently\s+working\s+on"
    r"|currently\s+located\s+in"
    r"|who\s+work\s+on"
    r"|who\s+have"
    r"|who\s+know"
    r"|who\s+are"
    r"|is\s+assigned\s+to"
    r"|is\s+on"
    r"|is\s+in"
    r"|working\s+on"
    r"|assigned\s+to"
    r"|involved\s+in"
    r"|located"
    r"|working"
    r"|worked"
    r"|based"
    r"|having"
    r"|with"
    r"|whose"
    r"|under"
    r"|have"
    r"|has"
    r"|who"
    r"|show"
    r"|list"
    r"|display"
    r"|where"
    r"|which"
    r"|previous"
    r"|current"
    r"|before"
    r"|after"
    r"|are"
    r")\b",
    re.IGNORECASE,
)


def _strip_trailing_predicate(value: str) -> str:
    """
    Cut a filter value at the first predicate/verb clause accidentally captured
    along with it (e.g. "Modern Workplace who know React" -> "Modern Workplace").
    Leaves the value unchanged if no trigger phrase is found, or if the trigger
    is at position 0 (so a value can't be stripped down to nothing).
    """
    m = _TRAILING_PREDICATE_PATTERN.search(value)
    if m and m.start() > 0:
        cleaned = value[: m.start()].strip()
        if cleaned:
            return cleaned
    return value


# ---------------------------------------------------------------------------
# Department name truncation fallback
# ---------------------------------------------------------------------------

# Pattern 1 — department appears BEFORE other predicates in the sentence
#   "Who in AiB & Automation knows React?"  →  "AiB & Automation"
#   "Who works in AiB & Automation and knows React?"  →  "AiB & Automation"
_DEPT_PATTERN_EARLY = re.compile(
    r"(?:who\s+(?:is\s+)?in|who\s+works?\s+in|employees?\s+(?:in|from|of)|people\s+in"
    r"|staff\s+in|workers\s+in|team\s+members\s+in|associates\s+in)\s+"
    r"(.+?)"
    r"(?:"
    r"\s+(?:knows?|works?\s+on|reports?\s+to|belongs?\s+to|located?\s+in|is\s+located"
    r"|located|working|based|having|with|whose|who\s+have|who\s+know|who\s+are|who\s+work\s+on"
    r"|assigned\s+to|involved\s+in)"
    r"|\s+and\s+(?:knows?|works?\s+on|reports?\s+to|belongs?\s+to|is\s+(?:in|located))"
    r"|[\?\.\!]|\s*$"
    r")",
    re.IGNORECASE,
)

# Pattern 2 — department appears at END after other predicates
#   "Who knows React and works in AiB & Automation?"  →  "AiB & Automation"
_DEPT_PATTERN_LATE = re.compile(
    r"works?\s+in\s+(.+?)"
    r"(?:"
    r"\s+and\s+(?:knows?|works?\s+on|reports?\s+to|belongs?\s+to|is\s+(?:in|located))"
    r"|\s+(?:located|working|based|having|with|whose|who\s+have|who\s+know|who\s+are|who\s+work\s+on"
    r"|assigned\s+to|involved\s+in)"
    r"|[\?\.\!]|\s*$"
    r")",
    re.IGNORECASE,
)

_TRAILING_NOISE = re.compile(
    r"\s+(?:right\s+now|at\s+the\s+moment|currently|today|please|now)\s*$",
    re.IGNORECASE,
)


def _extract_dept_from_question(question: str) -> Optional[str]:
    """
    Extract the department name directly from question text.
    Safety net: fires only when the LLM truncated a multi-word / special-char name.
    Returns None when no pattern matches.
    """
    for pattern in (_DEPT_PATTERN_EARLY, _DEPT_PATTERN_LATE):
        m = pattern.search(question)
        if m:
            val = m.group(1).strip()
            val = re.sub(r"^the\s+", "", val, flags=re.IGNORECASE).strip()
            val = _TRAILING_NOISE.sub("", val).strip()
            val = _strip_trailing_predicate(val)
            if val:
                return val
    return None


# Trigger phrases indicating a PAST project rather than the employee's current one.
# Safety net: fires only when the LLM mislabels a previous-project question as "project".
_PREVIOUS_PROJECT_PATTERN = re.compile(
    r"previously\s+work(?:ed)?\s+on"
    r"|work(?:ed)?\s+on\s+.+?\s+in\s+the\s+past"
    r"|past\s+project"
    r"|previous\s+project"
    r"|used\s+to\s+work\s+on"
    r"|worked\s+on\s+.+?\s+previously"
    r"|worked\s+on\s+before"
    # Bare simple-past "worked on" (as opposed to present "works on"/"working on")
    # implies a completed, no-longer-current assignment.
    r"|\bworked\s+on\b",
    re.IGNORECASE,
)


def _has_previous_project_intent(question: str) -> bool:
    """Detect phrasing that refers to a past/previous project, not the current one."""
    return bool(_PREVIOUS_PROJECT_PATTERN.search(question))


# ---------------------------------------------------------------------------
# "All employees in <department>" misclassification guard
# ---------------------------------------------------------------------------

# Matches the department name out of collective-attribute phrasings such as:
#   "...all employees working in AiB & Automation department"
#   "...employees in Modern Workplace."
#   "...everyone in Engineering."
#   "...employees in Data & AI?"
_COLLECTIVE_DEPT_PATTERN = re.compile(
    r"(?:all\s+employees|every\s+employee|everyone|employees|people|staff|workers|team\s+members|associates)"
    r"(?:\s+working)?\s+(?:in|of|from)\s+"
    r"(.+?)"
    r"(?:\s+department)?"
    r"[\?\.\!]?\s*$",
    re.IGNORECASE,
)

# Phrases that signal the question is about a GROUP of employees, not one named person.
_COLLECTIVE_EMPLOYEE_PATTERN = re.compile(
    r"\ball\s+employees\b|\beveryone\b|\bevery\s+employee\b"
    r"|\b(?:employees|people|staff|workers|team\s+members|associates)\s+(?:in|of|from|working\s+in)\b",
    re.IGNORECASE,
)


def _is_collective_employee_phrase(question: str) -> bool:
    """Detect phrasing that refers to a group of employees (e.g. 'all employees in X')."""
    return bool(_COLLECTIVE_EMPLOYEE_PATTERN.search(question))


def _extract_collective_dept_from_question(question: str) -> Optional[str]:
    """Extract the department name from a collective-attribute phrasing. Returns None if no match."""
    m = _COLLECTIVE_DEPT_PATTERN.search(question)
    if not m:
        return None
    val = m.group(1).strip()
    val = re.sub(r"^the\s+", "", val, flags=re.IGNORECASE).strip()
    val = _TRAILING_NOISE.sub("", val).strip()
    val = _strip_trailing_predicate(val)
    return val or None


# ---------------------------------------------------------------------------
# experience_rank correction guards
# ---------------------------------------------------------------------------

_TOP_N_PATTERN = re.compile(r"\btop\s+(\d+)\b", re.IGNORECASE)
_BOTTOM_N_PATTERN = re.compile(r"\bbottom\s+(\d+)\b", re.IGNORECASE)

_PLURAL_EMPLOYEES_PATTERN = re.compile(r"\bemployees\b", re.IGNORECASE)
_SINGULAR_EMPLOYEE_PATTERN = re.compile(r"\bemployee\b(?!s)", re.IGNORECASE)

_ASC_KEYWORDS_PATTERN = re.compile(
    r"\b(?:least|bottom|junior-most|junior|newest|minimum|lowest|ascending|smallest|fewest)\b",
    re.IGNORECASE,
)
_DESC_KEYWORDS_PATTERN = re.compile(
    r"\b(?:most|top|senior-most|highest|maximum|descending|largest|biggest)\b", re.IGNORECASE
)


def _infer_default_rank_limit(question: str) -> Optional[int]:
    """A singular '...employee' (not 'employees') phrasing implies a single result."""
    if _SINGULAR_EMPLOYEE_PATTERN.search(question) and not _PLURAL_EMPLOYEES_PATTERN.search(question):
        return 1
    return None


def _project_ranking_limit(question: str) -> Optional[int]:
    """
    Deterministic limit for rank_projects / rank_previous_projects: an explicit
    "top N" / "bottom N" in the question means exactly N, anything else means every
    project (no LIMIT at all) — never a default of 10. Single source of truth for
    this rule, called identically for the top-level aggregation intent and for each
    aggregation sub-intent inside a multi_intent question, so "top N" vs "all" never
    drifts between the two call sites.
    """
    m_top = _TOP_N_PATTERN.search(question)
    if m_top:
        return int(m_top.group(1))
    m_bottom = _BOTTOM_N_PATTERN.search(question)
    if m_bottom:
        return int(m_bottom.group(1))
    return None


# ---------------------------------------------------------------------------
# aggregation extremum guard
# ---------------------------------------------------------------------------

# Single-superlative phrasing ("which department has the most employees?",
# "department with the fewest employees", "largest department", "which skill
# is most common", singular "most/least common skill") asks for THE entity at
# the extremum — every entity tied at that count, not a fixed-size top-N slice.
# The bare-adjective/singular-"skill" branches exclude plural "skills" (\b won't
# match "skill" inside "skills") so the "most common skills" list idiom is untouched.
#
# The dimension-name placeholder allows ONE OR TWO words (`(?:\w+\s+){0,1}\w+`),
# not a single `\S+` token: "which department has..." (one word) and "which
# current/previous project has..." (two words) must both match — a bare `\S+`
# only ever bridges a single token, so two-word dimension names silently fell
# through to the rank-vs-list guard instead, which returns the full unranked
# list rather than the tied-at-the-max extremum. "had" is included alongside
# "has"/"have" since "previous project" naturally invites past-tense phrasing
# ("which previous project HAD the most employees?").
_AGG_EXTREMUM_PATTERN = re.compile(
    r"\bwhich\s+(?:\w+\s+){0,1}\w+\s+(?:has|have|had)\s+the\s+(?:most|fewest|least|highest|lowest|maximum|minimum)\b"
    r"|\bwhich\s+(?:\w+\s+){0,1}\w+\s+is\s+(?:the\s+)?(?:most|least)\s+common\b"
    r"|\b(?:\w+\s+){0,1}\w+\s+with\s+the\s+(?:most|fewest|least|highest|lowest|maximum|minimum)\b"
    r"|\b(?:most|least)\s+common\s+skill\b"
    r"|\b(?:largest|smallest|biggest)\s+(?!common\b)\S+",
    re.IGNORECASE,
)

# Explicit ranking signals always win — these want the existing top-N / full
# list behavior, never tie-aware extremum filtering.
_AGG_RANK_SIGNAL_PATTERN = re.compile(
    r"\btop\s+\d+\b|\bbottom\s+\d+\b|\brank(?:ed|ing)?\b|\border(?:ed)?\s+by\b"
    r"|\bsorted\s+by\b|\bshow\s+all\b|\ball\s+\w+\b",
    re.IGNORECASE,
)


def _is_aggregation_extremum_query(question: str) -> bool:
    """
    True when the question asks for THE single highest/lowest entity/entities
    (return every tie at that extremum), false for an explicit ranking/top-N/list.
    """
    if _AGG_RANK_SIGNAL_PATTERN.search(question):
        return False
    return bool(_AGG_EXTREMUM_PATTERN.search(question))


# ---------------------------------------------------------------------------
# Project LIST vs RANKING guard (PreviousProject / CurrentProject)
# ---------------------------------------------------------------------------

# Signals that a projects question wants a headcount RANKING, not a plain list of
# names — "top N", "most/fewest/highest/lowest employees", "BY employee count/
# headcount" (explicit sort-by-metric phrasing), "largest/smallest/biggest project",
# "ranked/ranking". Deliberately does NOT include bare "employee count"/"headcount"
# without a leading "by" — that's a request to see counts alongside a full list, not
# a request to rank/truncate by them (see _PROJECT_COUNT_SIGNAL_PATTERN below).
_PROJECT_RANK_SIGNAL_PATTERN = re.compile(
    r"\btop\b|\bbottom\b|\brank(?:ed|ing)?\b"
    r"|\b(?:most|fewest|least|highest|lowest|maximum|minimum)\s+(?:number\s+of\s+)?employees\b"
    r"|\bby\s+employee\s+count\b|\bby\s+headcount\b"
    r"|\b(?:largest|smallest|biggest)\s+project\b"
    r"|\bproject\s+with\s+the\s+(?:most|fewest|least|highest|lowest)\b"
    r"|\bhas\s+the\s+(?:most|fewest|least|highest|lowest)\s+(?:number\s+of\s+)?employees\b",
    re.IGNORECASE,
)

# Signals that a projects question wants EVERY project paired with its OWN employee
# count (no ranking/Top-N truncation) — "with employee count", "and the count of
# employees", "and employee count", "with headcount". Checked only after
# _PROJECT_RANK_SIGNAL_PATTERN has already failed to match, so an explicit "BY
# employee count" ranking phrase always wins the ambiguity (see the guard below).
_PROJECT_COUNT_SIGNAL_PATTERN = re.compile(
    r"\bemployee\s+counts?\b|\bcount\s+of\s+employees?\b|\bnumber\s+of\s+employees\b|\bheadcounts?\b",
    re.IGNORECASE,
)

_PROJECT_AGG_TYPES = {
    "rank_projects", "rank_previous_projects",
    "list_current_projects", "list_previous_projects",
    "previous_project_employee_counts", "current_project_employee_counts",
}

# Sub-groups used to decide whether a multi_intent split of two-or-more project
# aggregation sub-intents is actually ONE "list all + counts" request in disguise
# (see the multi_intent collapse guard below) — never mixes previous with current.
_PREVIOUS_PROJECT_AGG_TYPES = {
    "rank_previous_projects", "list_previous_projects", "previous_project_employee_counts",
}
_CURRENT_PROJECT_AGG_TYPES = {
    "rank_projects", "list_current_projects", "current_project_employee_counts",
}


def _wants_project_ranking(question: str) -> bool:
    """True when a projects question explicitly asks to rank/sort projects by employee count."""
    return bool(_PROJECT_RANK_SIGNAL_PATTERN.search(question))


def _wants_project_employee_counts(question: str) -> bool:
    """True when a projects question wants EVERY project paired with its own employee
    count (no ranking/Top-N language) — as opposed to a bare name-only list."""
    return bool(_PROJECT_COUNT_SIGNAL_PATTERN.search(question))


# ---------------------------------------------------------------------------
# JSON parsing helpers
# ---------------------------------------------------------------------------


def _parse_llm_json(raw: str) -> dict:
    """
    Parse a JSON object from the raw LLM output, handling common formatting issues
    (surrounding whitespace, markdown code fences, embedded text before/after).
    Raises ValueError if no valid JSON object can be extracted.
    """
    raw = raw.strip()

    # Try direct parse first (fastest path, also handles JSON mode output)
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        pass

    # Strip markdown code fences  ```json ... ```
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw, re.DOTALL)
    if fence_match:
        try:
            return json.loads(fence_match.group(1))
        except json.JSONDecodeError:
            pass

    # Find the first {...} block in the text
    brace_match = re.search(r"\{.*\}", raw, re.DOTALL)
    if brace_match:
        try:
            return json.loads(brace_match.group())
        except json.JSONDecodeError:
            pass

    raise ValueError(f"Could not extract valid JSON from LLM output: {raw!r}")



# Placeholder values the LLM sometimes emits for an unspecified/generic constraint
# (e.g. "report to a manager" -> manager: "*"), which would otherwise become a
# literal, never-matching filter instead of just not constraining that field.
_FILTER_PLACEHOLDER_VALUES = {"*", "any", "anyone", "a manager", "any manager", "someone", "some manager"}


def _clean_filters(raw_filters) -> dict:
    """
    Keep only recognised filter keys, strip whitespace, drop wildcard/placeholder
    values, and cut off any trailing predicate clause the LLM swept into the value
    along with the actual name (e.g. "AiB & Automation located" -> "AiB & Automation").
    Returns {} for anything that isn't a dict.

    min_experience/max_experience are numeric thresholds (years), not exact/contains
    string matches — they're parsed as floats here and skipped (not silently coerced
    to a string) if the LLM produced a non-numeric value.

    A filter value may also be a JSON array (Phase 2 "OR within one dimension", e.g.
    department: ["AiB & Automation", "Data & Analytics"]) — each item gets the same
    per-item cleaning as a scalar value would; an empty list (all items invalid) drops
    the key entirely, and a single-item list is kept as a list (the downstream Cypher
    builder treats a 1-item list identically to a scalar).
    """
    if not isinstance(raw_filters, dict):
        return {}

    def _clean_scalar(v) -> Optional[str]:
        val = _strip_trailing_predicate(str(v).strip())
        return val if val and val.lower() not in _FILTER_PLACEHOLDER_VALUES else None

    cleaned = {}
    for k, v in raw_filters.items():
        if k not in _VALID_FILTER_KEYS:
            continue
        if k in _NUMERIC_FILTER_KEYS:
            try:
                cleaned[k] = float(v)
            except (TypeError, ValueError):
                pass
            continue
        if isinstance(v, list):
            values = [c for c in (_clean_scalar(item) for item in v) if c]
            if values:
                cleaned[k] = values
            continue
        val = _clean_scalar(v)
        if val:
            cleaned[k] = val
    return cleaned


# Plural/loose wording the LLM might emit in an "attribute" list (e.g. "departments,
# locations, and projects") -> the canonical singular field name attribute_search expects.
_ATTRIBUTE_ALIASES = {
    "departments": "department",
    "locations": "location",
    "projects": "project",
    "roles": "role",
    "managers": "manager",
    "designations": "role",
    "designation": "role",
    "job_titles": "role",
    "job_title": "role",
    "title": "role",
    "position": "role",
    # Manager / reporting manager aliases — always routes to REPORTS_TO
    "reporting_manager": "manager",
    "lead": "manager",
    "supervisor": "manager",
    "head": "manager",
    # Synonym: team / business unit / group → department
    "team": "department",
    "business_unit": "department",
    "group": "department",
    # Synonym: active/assigned/working_on → project (current)
    "active_project": "project",
    "assigned_project": "project",
    "working_on": "project",
    "current_project": "project",
    # Synonym: previous / historical / old / earlier → previous_projects
    "old_project": "previous_projects",
    "historical_project": "previous_projects",
    "earlier_project": "previous_projects",
    "past_project": "previous_projects",
    # CurrentProject property aliases
    "project_manager": "project_pm",
    "pm": "project_pm",
    "allocation_percentage": "allocation",
    "allocation_%": "allocation",
    # PreviousProject property aliases
    "project_no": "project_number",
    "customer": "client",
    "clients": "client",
}


def _normalize_attribute(raw: str) -> str:
    attr = raw.strip().lower().replace(" ", "_")
    return _ATTRIBUTE_ALIASES.get(attr, attr)


def _validate_intent(data: dict) -> dict:
    """
    Validate and normalise the intent dict produced by the LLM.
    Returns a clean, typed dict.
    Raises ValueError for any structural or semantic violation.
    """
    intent = str(data.get("intent", "")).strip().lower()

    if intent not in _VALID_INTENTS:
        raise ValueError(f"Unknown intent {intent!r}. Must be one of: {sorted(_VALID_INTENTS)}")

    if intent in ("employee_search", "count_query"):
        raw_filters = data.get("filters", {})
        if not isinstance(raw_filters, dict):
            raise ValueError(f"'filters' must be a dict, got {type(raw_filters).__name__}")

        filters = _clean_filters(raw_filters)

        # "all_employees": true is a deliberate, explicit LLM signal for genuine
        # no-criteria requests ("employees sorted alphabetically", "list all
        # employees") — NOT a silent fallback for a failed/ambiguous extraction.
        # Without this flag, empty filters still raise exactly as in Phase 1, so a
        # malformed extraction keeps failing loudly (422) instead of surprising the
        # caller with a full company-wide dump.
        all_employees = bool(data.get("all_employees", False)) and not filters

        if not filters and not all_employees:
            raise ValueError(
                f"Intent '{intent}' requires at least one valid filter. "
                f"Valid keys: {sorted(_VALID_FILTER_KEYS)}"
            )

        return {"intent": intent, "filters": filters, "all_employees": all_employees}

    if intent == "employee_profile":
        employee = str(data.get("employee", "")).strip()
        if not employee:
            raise ValueError("'employee' field is required and must be non-empty for 'employee_profile'")
        return {"intent": intent, "employee": employee}

    if intent == "employee_relationship":
        raw_employee = data.get("employee", "")
        if isinstance(raw_employee, list):
            employees = [str(e).strip() for e in raw_employee if str(e).strip()]
        else:
            employee = str(raw_employee).strip()
            employees = [employee] if employee else []

        relationship = str(data.get("relationship", "")).strip().lower().replace(" ", "_")

        if not employees:
            raise ValueError("'employee' field is required for 'employee_relationship'")

        # Normalise aliases
        if relationship == "skills":
            relationship = "skill"
        elif relationship in ("years_of_experience", "experience_years"):
            relationship = "experience"
        elif relationship in (
            "previous_project", "previous_projects_history",
            "past_projects", "past_project",
            "old_project", "historical_project", "earlier_project",
        ):
            relationship = "previous_projects"
        elif relationship in (
            "reporting_manager", "lead", "supervisor",
            "head", "line_manager", "team_lead",
        ):
            # reporting manager / lead / supervisor always routes to REPORTS_TO
            relationship = "manager"
        elif relationship in ("pm", "project_manager"):
            relationship = "project_pm"
        elif relationship in ("allocation_percentage", "allocation_pct", "allocation_%"):
            relationship = "allocation"
        elif relationship in ("project_no",):
            relationship = "project_number"
        elif relationship == "customer":
            relationship = "client"
        elif relationship in (
            "email", "official_email", "work_mail", "official_mail", "mail",
            "email_address", "official_email_address", "work_email_address",
        ):
            relationship = "work_email"
        elif relationship in (
            "project_reporting_manager", "designation", "title", "position",
        ):
            # Legacy alias — CurrentProject.Reporting Manager no longer exists; use REPORTS_TO
            if relationship == "project_reporting_manager":
                relationship = "manager"
            else:
                relationship = "role"
        elif relationship in ("team", "business_unit", "group"):
            relationship = "department"
        elif relationship in ("active_project", "assigned_project", "working_on", "current_project"):
            relationship = "project"
        elif relationship in (
            "role_in_project", "project_specific_role", "previous_project_role",
            "role_in_previous_project", "previous_project_role_played",
        ):
            relationship = "project_role"

        if relationship not in _VALID_RELATIONSHIPS:
            raise ValueError(
                f"Unknown relationship {relationship!r}. "
                f"Must be one of: {sorted(_VALID_RELATIONSHIPS)}"
            )

        result = {"intent": intent, "employees": employees, "relationship": relationship}

        # project_role reads PreviousProject.`Role` for ONE specific named project — it is
        # a DIFFERENT graph property from Employee.`Job Title` (relationship="role") and
        # must never fall back to it. The project name is required to disambiguate which
        # of the employee's (possibly several) previous projects to read the Role from.
        if relationship == "project_role":
            project = str(data.get("project", "")).strip()
            if not project:
                raise ValueError(
                    "'project' field is required for relationship='project_role' "
                    "(the specific previous project to read the Role from)"
                )
            result["project"] = project

        return result

    if intent == "attribute_search":
        raw_filters = data.get("filters", {})
        if not isinstance(raw_filters, dict):
            raise ValueError(f"'filters' must be a dict, got {type(raw_filters).__name__}")

        filters = _clean_filters(raw_filters)
        if not filters:
            raise ValueError(
                f"Intent '{intent}' requires at least one valid filter. "
                f"Valid keys: {sorted(_VALID_FILTER_KEYS)}"
            )

        raw_attribute = data.get("attribute", "")

        if isinstance(raw_attribute, list):
            attributes = []
            for a in raw_attribute:
                attr = _normalize_attribute(str(a))
                if attr not in _VALID_ATTRIBUTES:
                    raise ValueError(
                        f"Unknown attribute {attr!r}. Must be one of: {sorted(_VALID_ATTRIBUTES)}"
                    )
                if attr not in attributes:
                    attributes.append(attr)
            if not attributes:
                raise ValueError("'attribute' list must contain at least one valid attribute")
            # A single-entry list behaves exactly like the plain-string case downstream.
            attribute = attributes[0] if len(attributes) == 1 else attributes
        else:
            attribute = _normalize_attribute(str(raw_attribute))
            if attribute not in _VALID_ATTRIBUTES:
                raise ValueError(
                    f"Unknown attribute {attribute!r}. Must be one of: {sorted(_VALID_ATTRIBUTES)}"
                )

        return {"intent": intent, "filters": filters, "attribute": attribute}

    if intent == "experience_rank":
        filters = _clean_filters(data.get("filters", {}))

        order = str(data.get("order", "desc")).strip().lower()
        if order not in ("asc", "desc"):
            order = "desc"

        raw_limit = data.get("limit", None)
        limit: Optional[int] = None
        if raw_limit is not None:
            try:
                parsed_limit = int(raw_limit)
                limit = parsed_limit if parsed_limit > 0 else None
            except (TypeError, ValueError):
                limit = None

        # Phase 2 — "metric" generalises this from "rank by experience" (the sole,
        # default Phase 1 behaviour) to "rank by skill_count/project_count/allocation"
        # too, e.g. "who has the most skills?", "top 5 by project count", "employees
        # sorted by allocation". Any caller that never sends "metric" is completely
        # unaffected — same default, same output shape.
        metric = str(data.get("metric", "experience")).strip().lower()
        if metric not in _VALID_RANK_METRICS:
            metric = "experience"

        return {"intent": intent, "filters": filters, "order": order, "limit": limit, "metric": metric}

    if intent == "skill_comparison":
        def _clean_skill_list(raw) -> List[str]:
            if not isinstance(raw, list):
                return []
            return [str(s).strip() for s in raw if str(s).strip()]

        skills_and = _clean_skill_list(data.get("skills_and", []))
        skills_or = _clean_skill_list(data.get("skills_or", []))
        skills_not = _clean_skill_list(data.get("skills_not", []))

        if not skills_and and not skills_or and not skills_not:
            raise ValueError("skill_comparison requires at least one of skills_and, skills_or, or skills_not")

        base_filters = _clean_filters(data.get("base_filters", {}))
        return {
            "intent": intent,
            "skills_and": skills_and,
            "skills_or": skills_or,
            "skills_not": skills_not,
            "base_filters": base_filters,
        }

    if intent == "aggregation":
        agg_type = str(data.get("aggregation_type", "")).strip().lower()
        if agg_type not in _VALID_AGGREGATION_TYPES:
            raise ValueError(
                f"Unknown aggregation_type {agg_type!r}. "
                f"Must be one of: {sorted(_VALID_AGGREGATION_TYPES)}"
            )
        # rank_projects / rank_previous_projects have no default Top-10 — an
        # unspecified limit means "every project, sorted by employee count," never
        # a silent truncation. Every other rank_* type keeps the existing default-10
        # behavior (unchanged, out of scope for this fix).
        _no_default_limit = agg_type in ("rank_projects", "rank_previous_projects")
        raw_limit = data.get("limit", None if _no_default_limit else 10)
        try:
            if raw_limit is None:
                limit = None if _no_default_limit else 10
            else:
                limit = int(raw_limit)
        except (TypeError, ValueError):
            limit = None if _no_default_limit else 10
        if limit is not None and (limit < 1 or limit > 50):
            limit = None if _no_default_limit else 10

        order = str(data.get("order", "desc")).strip().lower()
        if order not in ("asc", "desc"):
            order = "desc"

        # Phase 2 — "all": true means "give me the full breakdown" ("count employees
        # in each department", "count employees by location/role/manager") rather than
        # a top-N ranking. limit is ignored (forced high) when this is set.
        list_all = bool(data.get("all", False))

        # list_current_projects / list_previous_projects / previous_project_employee_counts /
        # current_project_employee_counts have no ranking/limit shape at all (see requirements
        # above) — always every distinct project, alphabetical, unbounded. Normalise away
        # whatever limit/order/all the LLM happened to emit so a caller never sees a stray
        # "limit": 10 on a plain list or a full employee-count breakdown.
        if agg_type in (
            "list_current_projects", "list_previous_projects",
            "previous_project_employee_counts", "current_project_employee_counts",
        ):
            limit = None
            order = "asc"
            list_all = False

        result: dict = {
            "intent": intent, "aggregation_type": agg_type, "limit": limit, "order": order,
            "list_all": list_all,
        }
        if agg_type == "count_projects_by_skill":
            skill = str(data.get("skill", "")).strip()
            if not skill:
                raise ValueError("aggregation_type 'count_projects_by_skill' requires 'skill' field")
            result["skill"] = skill
        return result

    if intent == "comparison":
        subject_type = str(data.get("subject_type", "employee")).strip().lower()
        if subject_type not in _VALID_COMPARISON_SUBJECT_TYPES:
            raise ValueError(
                f"Unknown comparison subject_type {subject_type!r}. "
                f"Must be one of: {sorted(_VALID_COMPARISON_SUBJECT_TYPES)}"
            )

        raw_subjects = data.get("subjects", [])
        if not isinstance(raw_subjects, list):
            raise ValueError("'subjects' must be a list")
        subjects = [str(s).strip() for s in raw_subjects if str(s).strip()]
        if len(subjects) < 2:
            raise ValueError("'comparison' requires at least 2 'subjects' to compare")

        aspect = str(data.get("aspect", "full")).strip().lower()
        if aspect not in _VALID_COMPARISON_ASPECTS:
            aspect = "full"

        return {"intent": intent, "subject_type": subject_type, "subjects": subjects, "aspect": aspect}

    if intent == "graph_traversal":
        traversal_type = str(data.get("traversal_type", "")).strip().lower()
        if traversal_type not in _VALID_TRAVERSAL_TYPES:
            raise ValueError(
                f"Unknown traversal_type {traversal_type!r}. "
                f"Must be one of: {sorted(_VALID_TRAVERSAL_TYPES)}"
            )
        employee = str(data.get("employee", "")).strip()
        if not employee:
            raise ValueError("'employee' field is required for graph_traversal")
        result = {"intent": intent, "traversal_type": traversal_type, "employee": employee}
        if traversal_type == "connecting_projects":
            employee2 = str(data.get("employee2", "")).strip()
            if not employee2:
                raise ValueError("'employee2' is required for traversal_type 'connecting_projects'")
            result["employee2"] = employee2
        return result

    if intent == "multi_intent":
        raw_intents = data.get("intents", [])
        if not isinstance(raw_intents, list):
            raise ValueError("'multi_intent' requires 'intents' list")
        # If the LLM produced only one sub-intent, unwrap it rather than erroring
        if len(raw_intents) == 1 and isinstance(raw_intents[0], dict):
            return _validate_intent(raw_intents[0])
        if len(raw_intents) < 2:
            raise ValueError("'multi_intent' requires 'intents' list with at least 2 sub-intents")
        # Validate each sub-intent independently. A single malformed clause — e.g. LLM
        # sampling variance on an ambiguous compound question producing an invalid filter
        # shape for just one clause — must not fail the WHOLE compound question when the
        # other clause(s) validated fine; drop only the broken one and keep going. Only
        # raise if every sub-intent turns out invalid (nothing left to answer at all).
        validated_intents = []
        for sub in raw_intents:
            if not isinstance(sub, dict):
                logger.warning("Dropping non-dict multi_intent sub-intent: %r", sub)
                continue
            try:
                validated_intents.append(_validate_intent(sub))
            except ValueError as e:
                logger.warning("Dropping invalid multi_intent sub-intent %r: %s", sub, e)
        if not validated_intents:
            raise ValueError("'multi_intent' produced no valid sub-intents")
        if len(validated_intents) == 1:
            return validated_intents[0]
        return {"intent": "multi_intent", "intents": validated_intents}

    # Should be unreachable given the intent check above
    raise ValueError(f"Unhandled intent: {intent!r}")


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def extract_intent(question: str) -> dict:
    """
    Use the LLM to classify a natural language question and extract its parameters.

    Returns a validated dict with one of these shapes:

        employee_search / count_query:
            {"intent": "...", "filters": {"department": "AiB & Automation", ...}}

        employee_profile:
            {"intent": "employee_profile", "employee": "Chandana J"}

        employee_relationship:
            {"intent": "employee_relationship", "employees": ["Chandana J"],
             "relationship": "manager"}

        attribute_search:
            {"intent": "attribute_search", "filters": {"department": "AiB & Automation"},
             "attribute": "role"}

        experience_rank:
            {"intent": "experience_rank", "filters": {}, "order": "desc", "limit": 5}

    For department filters, a regex fallback corrects LLM truncation of multi-word
    names (e.g. "AiB" → "AiB & Automation").

    Raises ValueError on any parse, validation, or service failure.
    """
    try:
        response = _client.chat.completions.create(
            model=settings.azure_openai_deployment,
            messages=[
                {
                    "role": "user",
                    "content": _EXTRACTION_PROMPT.format(question=question),
                }
            ],
            max_tokens=250,     # enough for the longest filter + attribute/order/limit JSON response
            temperature=0,      # deterministic — same question always routes identically
            response_format={"type": "json_object"},
        )

        raw = response.choices[0].message.content
        logger.debug("Intent extractor raw output: %r", raw)

        data = _parse_llm_json(raw)
        result = _validate_intent(data)

        # --- project LIST+COUNT multi_intent collapse guard ---
        # The LLM sometimes splits "list all previous projects AND the count of
        # employees for each" into two aggregation sub-intents inside a multi_intent
        # wrapper (e.g. list_previous_projects + rank_previous_projects), because the
        # question structurally *sounds* like two things. It is actually ONE request:
        # every project paired with its own count. Collapse back into a single
        # dedicated aggregation intent ONLY when every sub-intent is a project-
        # dimension aggregation for the SAME project kind (all previous, or all
        # current) — never touches a genuine multi-intent question (e.g. "list
        # previous projects and who is the top manager"), and never merges a
        # legitimate mixed previous+current compound into one answer.
        if result.get("intent") == "multi_intent":
            sub_intents = result.get("intents", [])
            agg_subs = [
                s for s in sub_intents
                if s.get("intent") == "aggregation" and s.get("aggregation_type") in _PROJECT_AGG_TYPES
            ]
            all_previous = bool(agg_subs) and all(
                s["aggregation_type"] in _PREVIOUS_PROJECT_AGG_TYPES for s in agg_subs
            )
            all_current = bool(agg_subs) and all(
                s["aggregation_type"] in _CURRENT_PROJECT_AGG_TYPES for s in agg_subs
            )
            if len(agg_subs) == len(sub_intents) and (all_previous or all_current):
                collapsed_type = (
                    "previous_project_employee_counts" if all_previous
                    else "current_project_employee_counts"
                )
                logger.debug(
                    "Collapsed multi_intent project aggregation split into a single %r for question %r",
                    collapsed_type, question,
                )
                result = {
                    "intent": "aggregation", "aggregation_type": collapsed_type,
                    "limit": None, "order": "asc", "list_all": False,
                }

        # --- multi_intent aggregation sub-intent limit guard ---
        # The project-ranking limit guard further below only ever inspects the
        # top-level "result" dict, so a rank_projects/rank_previous_projects
        # sub-intent inside a multi_intent question never passed through it and
        # fell back to whatever limit the LLM happened to guess (a stray Top-10
        # instead of "top N" vs "all"). Apply the exact same deterministic rule
        # here via the shared _project_ranking_limit() helper, so a project-ranking
        # sub-intent behaves identically whether it arrived alone or inside a
        # multi_intent — same helper, same question text, same result either way.
        if result.get("intent") == "multi_intent":
            for sub in result.get("intents", []):
                if sub.get("intent") == "aggregation" and sub.get("aggregation_type") in (
                    "rank_projects", "rank_previous_projects",
                ):
                    sub["limit"] = _project_ranking_limit(question)

        # --- "All employees in <department>" misclassification guard ---
        # The LLM occasionally treats a collective phrase ("all employees working in
        # AiB & Automation") as a single employee name under employee_relationship.
        # When the question clearly refers to a GROUP, reroute to employee_search
        # with the department filter extracted directly from the question text.
        if result.get("intent") == "employee_relationship" and _is_collective_employee_phrase(question):
            dept = _extract_collective_dept_from_question(question)
            if dept:
                logger.debug(
                    "Reclassified employee_relationship as employee_search "
                    "for collective phrase: %r -> department=%r",
                    question,
                    dept,
                )
                result = {"intent": "employee_search", "filters": {"department": dept}}

        # --- Department truncation guard ---
        # When the LLM extracts "AiB" instead of "AiB & Automation", the regex
        # fallback finds the full name and corrects it.
        if "filters" in result and isinstance(result["filters"].get("department"), str):
            llm_dept = result["filters"]["department"]
            regex_dept = _extract_dept_from_question(question)
            if (
                regex_dept
                and regex_dept.lower().startswith(llm_dept.lower())
                and len(regex_dept) > len(llm_dept)
            ):
                logger.debug(
                    "Department name restored by fallback: %r → %r",
                    llm_dept,
                    regex_dept,
                )
                result["filters"]["department"] = regex_dept

        # --- Previous-project misclassification guard ---
        # When the question clearly refers to a PAST project (e.g. "previously worked
        # on FAB AIDA") but the LLM filed it under "project" (current project), move it
        # to "previous_project" so it queries WORKED_ON/PreviousProject instead of
        # WORKS_ON/CurrentProject.
        if _has_previous_project_intent(question):
            for filters_key in ("filters", "base_filters"):
                filters = result.get(filters_key)
                if filters and "project" in filters and "previous_project" not in filters:
                    logger.debug(
                        "Reclassified 'project' as 'previous_project' based on question phrasing: %r",
                        question,
                    )
                    filters["previous_project"] = filters.pop("project")

        # --- experience_rank order/limit correction guard ---
        if result.get("intent") == "experience_rank":
            m_top = _TOP_N_PATTERN.search(question)
            m_bottom = _BOTTOM_N_PATTERN.search(question)
            if m_top:
                result["limit"] = int(m_top.group(1))
            elif m_bottom:
                result["limit"] = int(m_bottom.group(1))
            elif result.get("limit") is None:
                default_limit = _infer_default_rank_limit(question)
                if default_limit:
                    result["limit"] = default_limit

            # ASC checked first: compound terms like "junior-most" contain the
            # substring "most", which also satisfies the DESC pattern — ASC wins ties.
            if _ASC_KEYWORDS_PATTERN.search(question):
                result["order"] = "asc"
            elif _DESC_KEYWORDS_PATTERN.search(question):
                result["order"] = "desc"

        # --- aggregation order correction guard ---
        # Same ASC/DESC keyword detection as experience_rank (smallest/least/fewest/
        # lowest -> asc, largest/biggest/top/most -> desc), so "Smallest department"
        # doesn't silently fall back to the same descending ranking as "Largest department".
        # list_current_projects/list_previous_projects/previous_project_employee_counts/
        # current_project_employee_counts are excluded — they have no order/extremum
        # concept at all, always a plain alphabetical full list (with or without counts).
        agg_type_result = result.get("aggregation_type")
        if (
            result.get("intent") == "aggregation"
            and agg_type_result != "count_projects_by_skill"
            and agg_type_result not in (
                "list_current_projects", "list_previous_projects",
                "previous_project_employee_counts", "current_project_employee_counts",
            )
        ):
            if _ASC_KEYWORDS_PATTERN.search(question):
                result["order"] = "asc"
            elif _DESC_KEYWORDS_PATTERN.search(question):
                result["order"] = "desc"

            # --- aggregation extremum guard ---
            # "Which department has the most employees?" / "Department with the
            # fewest employees" / "Largest department" must return every entity
            # tied at the max/min — never a fixed top-N slice, even of size 1.
            result["extremum"] = _is_aggregation_extremum_query(question)

        # --- project LIST / RANKING / EMPLOYEE-COUNTS guard ---
        # The LLM sometimes files a bare "list all previous/current projects"
        # question — or a "list all ... WITH employee count" question — under the
        # ranking aggregation_type (rank_projects/rank_previous_projects), which
        # silently truncates to a Top-10-by-headcount slice instead of returning
        # every distinct project. Re-derive the correct aggregation_type purely from
        # the question's own ranking/count language, regardless of what the LLM
        # originally picked, whenever it already recognised this as a project-
        # dimension aggregation question (current or previous). Three mutually
        # exclusive shapes, checked in this priority order:
        #   1. Explicit ranking/superlative/"top N"/"BY employee count" language ->
        #      rank_* (Top-N, LIMIT applies — unchanged from Phase 1/2 behavior).
        #   2. Bare "employee count"/"count of employees"/"headcount" with NO
        #      ranking language -> *_employee_counts (every project + its own
        #      count, NO LIMIT).
        #   3. Neither -> list_* (names only, NO counts, NO LIMIT).
        if result.get("intent") == "aggregation" and agg_type_result in _PROJECT_AGG_TYPES:
            is_previous = (
                agg_type_result in _PREVIOUS_PROJECT_AGG_TYPES
                or _has_previous_project_intent(question)
            )
            if _wants_project_ranking(question):
                corrected = "rank_previous_projects" if is_previous else "rank_projects"
            elif _wants_project_employee_counts(question):
                corrected = (
                    "previous_project_employee_counts" if is_previous
                    else "current_project_employee_counts"
                )
            else:
                corrected = "list_previous_projects" if is_previous else "list_current_projects"

            if corrected != agg_type_result:
                logger.debug(
                    "Corrected aggregation_type by LIST/RANK/COUNTS phrasing guard: %r -> %r for question %r",
                    agg_type_result, corrected, question,
                )
                result["aggregation_type"] = corrected

            if corrected in (
                "list_current_projects", "list_previous_projects",
                "previous_project_employee_counts", "current_project_employee_counts",
            ):
                result["limit"] = None
                result["order"] = "asc"
                result["list_all"] = False
                result["extremum"] = False
            else:
                # rank_projects / rank_previous_projects: only cap the result set when
                # the question names an explicit "top N" / "bottom N" number. With no
                # explicit number, limit stays None so every project is returned,
                # sorted by employee count — never a silent Top-10 default.
                result["limit"] = _project_ranking_limit(question)
                if result.get("order") not in ("asc", "desc"):
                    result["order"] = "desc"
                # Recompute extremum using the now-finalized aggregation_type: the
                # earlier "aggregation extremum guard" above ran BEFORE this correction
                # and skips list_current_projects/list_previous_projects/
                # *_employee_counts (no extremum concept). If the LLM's ORIGINAL
                # classification was one of those excluded types for what is actually a
                # genuine superlative question (e.g. "Which previous project had the
                # most employees?" initially filed under list_previous_projects), the
                # guard above never got a chance to set extremum=True even though this
                # guard just corrected the type to rank_projects/rank_previous_projects.
                # _is_aggregation_extremum_query() already returns False on its own for
                # explicit "top N" phrasing, so recomputing here unconditionally is safe.
                result["extremum"] = _is_aggregation_extremum_query(question)

        logger.info(
            "Intent extracted  |  question=%r  |  intent=%s  |  params=%s",
            question,
            result.get("intent"),
            result.get("filters") or result.get("employee"),
        )

        return result

    except ValueError:
        raise
    except Exception as e:
        logger.error("Intent extraction call failed: %s", e)
        raise ValueError(f"Intent extraction failed due to service error: {e}")
