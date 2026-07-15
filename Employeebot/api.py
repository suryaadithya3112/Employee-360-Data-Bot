import logging
from contextlib import asynccontextmanager
from typing import Any, List, Optional, Tuple, Union

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from neo4j_service import Neo4jService, _RELATIONSHIP_COUNT_FILTER_KEYS
from llm_service import LLMService
from nlu_pipeline import NLUPipeline
from graphrag_service import ask_graphrag
from conversation_context import context_manager, resolve_references

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
)
logger = logging.getLogger(__name__)

db = Neo4jService()
llm = LLMService()
nlu = NLUPipeline(db)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Employee Information Bot API starting up")
    yield
    logger.info("Shutting down — releasing Neo4j connection pool")
    db.close()


app = FastAPI(
    title="Employee Information Bot",
    description=(
        "Natural language employee directory powered by **Neo4j Aura** and "
        "**Azure OpenAI GPT-4.1 Mini**.\n\n"
        "Use `/chat` for free-text questions or the direct lookup endpoints for "
        "structured queries.\n\n"
        "**Supported question types:**\n"
        "- Single-hop: *Who works in AiB & Automation?*\n"
        "- Multi-hop: *Who in AiB & Automation knows React and works on Bench?*\n"
        "- Relationship: *Who is Chandana J's manager?*\n"
        "- Attribute (group): *List the roles of employees in AiB & Automation*\n"
        "- Experience ranking: *Who is the most experienced employee in Engineering?*\n"
        "- Count: *How many employees know React?*\n"
        "- Profile: *Tell me about Chandana J*\n"
        "- Skill logic: *Who knows Python and React but not Angular?*\n"
        "- Aggregation: *Which department has the most employees?*\n"
        "- Graph traversal: *Who are Chandana J's coworkers on the same project?*"
    ),
    version="3.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Natural language answer builders (programmatic — no LLM call needed)
# ---------------------------------------------------------------------------


def _describe_filter(key: str, value: Any) -> str:
    """Render one filter key/value pair as a natural-language phrase (e.g. "more than 3 years experience")."""
    if key == "min_experience":
        return f"more than {value:g} years experience"
    if key == "max_experience":
        return f"less than {value:g} years experience"
    if key == "min_project_count":
        return "more than one project" if value == 2 else f"at least {value:g} projects"
    if key == "max_project_count":
        return "no current project" if value == 0 else f"at most {value:g} projects"
    if key == "ne_project_count":
        return f"not exactly {value:g} projects"
    if key == "min_skill_count":
        return "more than one skill" if value == 2 else f"at least {value:g} skills"
    if key == "max_skill_count":
        return f"at most {value:g} skills"
    if key == "ne_skill_count":
        return f"not exactly {value:g} skills"
    if key == "min_allocation":
        return f"allocation of at least {value:g}%"
    if key == "max_allocation":
        return f"allocation of at most {value:g}%"
    if key == "ne_allocation":
        return f"allocation not equal to {value:g}%"
    return f"{key} '{value}'"


def _describe_filters(filters: dict) -> str:
    """Join every filter's natural-language phrase (from _describe_filter) with commas."""
    if not filters:
        return ""
    return ", ".join(_describe_filter(k, v) for k, v in filters.items())


def _did_you_mean(nlu_result) -> Optional[str]:
    """
    Build a 'Did you mean?' hint for unmatched names, or None.

    Ambiguous names (multiple CONTAINS hits) are intentionally excluded here —
    those are handled by expanding to all candidates and returning data for all
    of them, not by returning an error.
    """
    parts = []
    for name, suggestions in nlu_result.suggestions.items():
        if suggestions:
            parts.append(f"No employee matched '{name}'. Did you mean: {', '.join(suggestions)}?")
        else:
            parts.append(f"No employee found matching '{name}'.")
    return " ".join(parts) if parts else None


def _build_search_message(filters: dict, count: int) -> str:
    """Build the summary message for a plain filtered employee search/count."""
    s = "s" if count != 1 else ""
    if not filters:
        return f"Found {count} employee{s} in total." if count else "No employees found."
    filter_desc = _describe_filters(filters)
    if count == 0:
        return f"No employees found matching {filter_desc}."
    return f"Found {count} employee{s} matching {filter_desc}."


def _build_skill_comparison_message(
    skills_and: List[str],
    skills_or: List[str],
    skills_not: List[str],
    base_filters: dict,
    count: int,
) -> str:
    parts = []
    if skills_and:
        parts.append("know " + " AND ".join(skills_and))
    if skills_or:
        parts.append("know " + " OR ".join(skills_or))
    if skills_not:
        parts.append("do NOT know " + " or ".join(skills_not))
    if base_filters:
        parts.append("in " + ", ".join(f"{k} '{v}'" for k, v in base_filters.items()))
    criteria = " and ".join(parts) if parts else "the given criteria"
    if count == 0:
        return f"No employees found who {criteria}."
    s = "s" if count != 1 else ""
    return f"Found {count} employee{s} who {criteria}."


def _build_aggregation_message(agg_type: str, limit: Optional[int], payload: Any, order: str = "desc") -> str:
    """Build the summary message for an aggregation response (rankings, count, or list)."""
    if agg_type == "count_projects_by_skill":
        c = payload
        return f"Found {c} project{'s' if c != 1 else ''} involving employees with the requested skill."

    if agg_type in ("rank_projects", "rank_previous_projects"):
        kind = "previous" if agg_type == "rank_previous_projects" else "current"
        label = f"{kind} projects"
        if not payload:
            return f"No {label} found."
        if limit is None:
            return f"Employee count for all {label}."
        direction_word = "Bottom" if order == "asc" else "Top"
        return f"{direction_word} {limit} {label} by employee count."

    dimension = agg_type.replace("rank_", "")  # e.g. "departments", "skills"
    if not payload:
        return f"No {dimension} data found."
    direction_word = "Bottom" if order == "asc" else "Top"
    return f"{direction_word} {limit} {dimension} by employee count."


def _build_project_list_message(agg_type: str, names: list) -> str:
    """Message for list_current_projects / list_previous_projects — a plain count
    of distinct names, never a Top-N/ranked phrasing (there is no ranking here)."""
    kind = "previous" if agg_type == "list_previous_projects" else "current"
    n = len(names)
    if not n:
        return f"No {kind} projects found."
    return f"Found {n} distinct {kind} project{'s' if n != 1 else ''}."


def _build_project_employee_counts_message(agg_type: str, rows: list) -> str:
    """Message for previous_project_employee_counts / current_project_employee_counts —
    a plain count of distinct projects (each carrying its own employee_count), never a
    Top-N/ranked phrasing — every project is always included, there is no LIMIT here."""
    kind = "previous" if agg_type == "previous_project_employee_counts" else "current"
    n = len(rows)
    if not n:
        return f"No {kind} projects found."
    return f"Found {n} distinct {kind} project{'s' if n != 1 else ''} with employee counts."


def _build_group_count_message(dimension: str, rows: list) -> str:
    """dimension is singular (e.g. "department"), as already computed in the aggregation handler."""
    if not rows:
        return f"No {dimension} data found."
    total = sum(r["count"] for r in rows)
    n = len(rows)
    return f"Employee count by {dimension} ({n} {dimension}{'s' if n != 1 else ''}, {total} employees total)."


def _build_extremum_message(dimension: str, order: str, rows: list) -> str:
    """dimension is singular (e.g. "department"), as already computed in the aggregation handler."""
    if not rows:
        return f"No {dimension} data found."
    count = rows[0]["count"]
    n = len(rows)
    superlative = "fewest" if order == "asc" else "most"
    plural = "s" if n != 1 else ""
    tie = " tied" if n > 1 else ""
    return f"Found {n} {dimension}{plural}{tie} with the {superlative} employees ({count})."


# Maps an attribute_search "attribute" value to the matching key in a profile dict
# returned by db.get_employee_profiles_batch(). "previous_projects", "experience",
# "client", and new CurrentProject properties are handled separately.
_ATTRIBUTE_PROFILE_FIELD = {
    "role": "role",
    "manager": "manager",
    "department": "department",
    "location": "location",
    "project": "projects",  # profile dict stores this as a list — an employee can have >1 concurrent project
    "skills": "skills",
    "total_experience": "total_experience",
    "internal_experience": "internal_experience",
}

# Maps CurrentProject attribute names to the key inside each project_details entry.
# CurrentProject.`Reporting Manager` has been removed from the graph schema — use
# attribute="manager" (via REPORTS_TO) for reporting-manager questions.
_PROJECT_DETAIL_ATTRIBUTE_FIELD = {
    "project_pm": "pm",
    "project_number": "project_number",
    "allocation": "allocation_pct",
}


def _extract_attribute_field(
    attribute: str, employee_ids: List[str], project_filter: Optional[str] = None
) -> dict:
    """
    Return {employee_id: row} for ONE attribute, row carrying employee/employee_id plus that field.

    project_filter: when set, restricts project_details to only the matching project name.
    Used so project-filtered PM/allocation queries return ONLY the matched project's data.
    """
    if attribute == "previous_projects":
        rows = db.get_employees_previous_projects_batch_by_ids(employee_ids)
        return {
            r["employee_id"]: {
                "employee": r["employee"],
                "employee_id": r["employee_id"],
                "previous_projects": r["previous_projects"],
                "previous_project_details": r["previous_project_details"],
            }
            for r in rows
        }

    if attribute == "client":
        rows = db.get_employees_previous_projects_batch_by_ids(employee_ids)
        return {
            r["employee_id"]: {
                "employee": r["employee"],
                "employee_id": r["employee_id"],
                "client": [d["client"] for d in r["previous_project_details"] if d.get("client")],
            }
            for r in rows
        }

    profiles = db.get_employee_profiles_batch(employee_ids)

    if attribute == "experience":
        return {
            p["employee_id"]: {
                "employee": p["employee"],
                "employee_id": p["employee_id"],
                "total_experience": p["total_experience"],
                "internal_experience": p["internal_experience"],
            }
            for p in profiles
        }

    if attribute in _PROJECT_DETAIL_ATTRIBUTE_FIELD:
        detail_key = _PROJECT_DETAIL_ATTRIBUTE_FIELD[attribute]
        result = {}
        for p in profiles:
            details = p["project_details"]
            if project_filter:
                details = [d for d in details if d.get("project_name", "").lower() == project_filter.lower()]
            result[p["employee_id"]] = {
                "employee": p["employee"],
                "employee_id": p["employee_id"],
                attribute: [d[detail_key] for d in details if d.get(detail_key)],
            }
        return result

    field = _ATTRIBUTE_PROFILE_FIELD[attribute]
    return {
        p["employee_id"]: {"employee": p["employee"], "employee_id": p["employee_id"], attribute: p[field]}
        for p in profiles
    }


def _build_attribute_results(
    attribute: Union[str, List[str]], employee_ids: List[str], filters: Optional[dict] = None
) -> List[dict]:
    """
    Fetch the requested attribute(s) (plus employee name) for each matched employee.

    `attribute` is either a single field name or a list of field names.
    `filters` is passed through so project-filtered PM/allocation queries restrict
    results to only the matching project (Rule 4 and Rule 7).
    """
    project_filter = (filters or {}).get("project")

    if isinstance(attribute, list):
        merged: dict = {}
        order: List[str] = []
        for attr in attribute:
            for emp_id, row in _extract_attribute_field(attr, employee_ids, project_filter=project_filter).items():
                if emp_id not in merged:
                    merged[emp_id] = {"employee": row["employee"], "employee_id": emp_id}
                    order.append(emp_id)
                merged[emp_id].update(
                    {k: v for k, v in row.items() if k not in ("employee", "employee_id")}
                )
        return [merged[emp_id] for emp_id in order]

    return list(_extract_attribute_field(attribute, employee_ids, project_filter=project_filter).values())


def _profile_question_for_llm(question: str) -> str:
    """
    Append an explicit instruction to always surface Work Email when generating a
    full employee_profile answer — used by BOTH /chat and /graphrag so the hint is
    never duplicated between them.

    employee_profile is the only caller: the LLM otherwise summarizes get_context_text's
    full profile selectively (observed to drop the email field in ~half of live runs
    given the 300-token budget), and this field is a hard requirement of the profile
    answer, unlike the free-form summarization of every other field. Scoped to the
    question text (not the shared system prompt in llm_service.py) so narrow
    employee_relationship answers (e.g. "who is X's manager") — which reuse the exact
    same full-context LLM call in /graphrag — are never forced to mention email too.
    """
    return (
        f"{question}\n\n"
        "(Always state the employee's Work Email in your answer as part of the profile "
        "— or note that it is not available — even if you would otherwise omit it.)"
    )


def _build_relationship_answer(relationship: str, results: List[dict], missing: List[str]) -> str:
    if relationship == "project_role":
        # PreviousProject.Role — deliberately never falls back to Employee.Job Title, even
        # when the named project can't be matched or the Role property is empty/missing.
        lines = []
        for r in results:
            emp = r["employee"]
            proj = r.get("project_name")
            if not r.get("project_matched", False):
                available = r.get("available_projects") or []
                if proj:
                    msg = f"{emp}: No previous project matching '{proj}' was found in the knowledge graph."
                else:
                    msg = f"{emp}: No project was specified."
                if available:
                    msg += f" {emp}'s previous projects: {', '.join(available)}."
                lines.append(msg)
            elif not r.get("value"):
                lines.append(f"{emp}: Role is not available in the knowledge graph for the '{proj}' project.")
            else:
                lines.append(f"{emp}: {r['value']} (role on '{proj}')")
        lines += [f"{name}: Employee not found" for name in missing]
        return "\n".join(lines)

    def _fmt(value: Any) -> str:
        if value is None:
            return "Not available"
        if isinstance(value, dict):
            return ", ".join(f"{k.replace('_', ' ').title()}: {v}" for k, v in value.items())
        if isinstance(value, list):
            if not value:
                return "None"
            if isinstance(value[0], dict):
                # Multi-project response (PM or allocation)
                parts = []
                for item in value:
                    proj = item.get("project_name", "Unknown Project")
                    proj_num = item.get("project_number", "")
                    if "allocation" in item:
                        seg = f"Project: {proj} | Number: {proj_num} | Allocation: {item['allocation']}"
                        if item.get("billable"):
                            seg += f" | Billable: {item['billable']}"
                        if item.get("non_billable"):
                            seg += f" | Non-Billable: {item['non_billable']}"
                        if item.get("pm"):
                            seg += f" | PM: {item['pm']}"
                        parts.append(seg)
                    elif "pm" in item:
                        parts.append(f"Project: {proj} | Number: {proj_num} | PM: {item['pm']}")
                    else:
                        parts.append(str(item))
                return "\n  ".join(parts) if parts else "None"
            return ", ".join(str(v) for v in value)
        return str(value)

    lines = [f"{r['employee']}: {_fmt(r['value'])}" for r in results]
    lines += [f"{name}: Employee not found" for name in missing]
    return "\n".join(lines)


def _build_traversal_message(traversal_type: str, result: dict) -> str:
    """Build the summary message for a graph_traversal response."""
    count = result["count"]

    if traversal_type == "coworkers_project":
        emp = result["employee"]
        if count == 0:
            return f"No coworkers found on shared projects with {emp}."
        return f"Found {count} coworker{'s' if count != 1 else ''} of {emp} on shared projects."

    if traversal_type == "same_manager":
        emp = result["employee"]
        if count == 0:
            return f"No peers found sharing the same manager as {emp}."
        return f"Found {count} employee{'s' if count != 1 else ''} sharing the same manager as {emp}."

    if traversal_type == "same_department":
        emp = result["employee"]
        if count == 0:
            return f"No peers found in the same department as {emp}."
        return f"Found {count} employee{'s' if count != 1 else ''} in the same department as {emp}."

    if traversal_type == "shared_skills":
        emp = result["employee"]
        if count == 0:
            return f"No employees found sharing skills with {emp}."
        return f"Found {count} employee{'s' if count != 1 else ''} sharing skills with {emp}."

    if traversal_type == "connecting_projects":
        e1, e2 = result["employee1"], result["employee2"]
        if count == 0:
            return f"{e1} and {e2} do not share any common projects."
        return f"Found {count} project{'s' if count != 1 else ''} connecting {e1} and {e2}."

    return "Graph traversal completed."


# ---------------------------------------------------------------------------
# Phase 2 — comparison() shared builder, used by BOTH /chat and /graphrag so
# neither endpoint duplicates this logic (per the shared-pipeline architecture).
# ---------------------------------------------------------------------------


def _fmt_allocation(project_details: List[dict]) -> str:
    """Render an employee's current project(s) and allocation % as a single display string."""
    if not project_details:
        return "no current project"
    parts = [
        f"{d.get('project_name', 'Unknown')} ({d.get('allocation_pct') or 'n/a'})"
        for d in project_details
    ]
    return ", ".join(parts)


def _build_employee_comparison(subjects: List[str], aspect: str) -> dict:
    """Build the comparison result dict (data rows + text summary) for 2+ named employees."""
    profiles = db.get_employee_profiles_batch_by_names(subjects)
    by_name = {p["employee"].lower(): p for p in profiles}
    # Preserve the caller's subject order (and de-dupe an accidental repeat) rather
    # than the batch query's own ORDER BY employee.
    rows, missing, seen = [], [], set()
    for name in subjects:
        key = name.lower()
        if key in seen:
            continue
        seen.add(key)
        p = by_name.get(key)
        if p is None:
            missing.append(name)
        else:
            rows.append(p)

    if len(rows) < 2:
        summary = (
            f"Could not compare — {', '.join(missing)} not found."
            if missing else "At least 2 employees are needed to compare."
        )
        return {"subject_type": "employee", "aspect": aspect, "data": [], "missing": missing, "summary": summary}

    lines = []
    for p in rows:
        if aspect == "full":
            lines.append(
                f"{p['employee']}: {p['role'] or 'Unknown role'} in {p['department'] or 'Unknown department'}, "
                f"{p['location'] or 'Unknown location'}, reports to {p['manager'] or 'Unknown manager'}, "
                f"{p['total_experience'] or 0} yrs total experience, "
                f"skills: {', '.join(p['skills']) or 'none listed'}, "
                f"current project(s): {_fmt_allocation(p['project_details'])}."
            )
        elif aspect == "allocation":
            lines.append(f"{p['employee']}: {_fmt_allocation(p['project_details'])}.")
        elif aspect == "project":
            lines.append(f"{p['employee']}: {', '.join(p['projects']) or 'no current project'}.")
        elif aspect == "skills":
            lines.append(f"{p['employee']}: {', '.join(p['skills']) or 'no skills listed'}.")
        elif aspect == "experience":
            lines.append(
                f"{p['employee']}: {p['total_experience'] or 0} yrs total, "
                f"{p['internal_experience'] or 0} yrs internal."
            )
        else:  # department / manager / role
            lines.append(f"{p['employee']}: {p.get(aspect) or 'Not available'}.")

    if missing:
        lines.extend(f"{name}: Employee not found." for name in missing)

    data = [
        {
            "employee": p["employee"], "department": p["department"], "role": p["role"],
            "manager": p["manager"], "location": p["location"], "skills": p["skills"],
            "projects": p["projects"], "project_details": p["project_details"],
            "total_experience": p["total_experience"], "internal_experience": p["internal_experience"],
        }
        for p in rows
    ]
    return {"subject_type": "employee", "aspect": aspect, "data": data, "missing": missing, "summary": "\n".join(lines)}


def _build_group_comparison(subject_type: str, subjects: List[str]) -> dict:
    """subject_type is "department" or "manager" — compare headcount + role mix."""
    rows = []
    for name in subjects:
        emp_rows = db.search_employees_with_ids({subject_type: name})
        role_counts: dict = {}
        if emp_rows:
            for p in db.get_employee_profiles_batch([r["employee_id"] for r in emp_rows]):
                if p["role"]:
                    role_counts[p["role"]] = role_counts.get(p["role"], 0) + 1
        rows.append({subject_type: name, "headcount": len(emp_rows), "role_breakdown": role_counts})

    lines = []
    for r in rows:
        top_roles = sorted(r["role_breakdown"].items(), key=lambda kv: -kv[1])[:3]
        roles_desc = ", ".join(f"{role} ({n})" for role, n in top_roles) if top_roles else "no role data"
        lines.append(f"{r[subject_type]}: {r['headcount']} employee(s) — top roles: {roles_desc}.")
    if len(rows) >= 2:
        larger = max(rows, key=lambda r: r["headcount"])
        lines.append(f"{larger[subject_type]} has the larger headcount.")

    return {"subject_type": subject_type, "aspect": "full", "data": rows, "missing": [], "summary": "\n".join(lines)}


def _dispatch_traversal(traversal_type: str, employee_name: str, employee2: str = "") -> Optional[dict]:
    """
    Single entry point mapping a traversal_type to its db.find_* call — called
    identically by /chat's main graph_traversal handler, its multi_intent sub-handler,
    and /graphrag's programmatic path, so this four-way branch is never duplicated
    across three call sites. Returns None for an unrecognised traversal_type; each
    caller decides what that means for itself (422, a zero-count fallback, or falling
    through to Text2Cypher).
    """
    if traversal_type == "coworkers_project":
        return db.find_coworkers_on_project(employee_name)
    if traversal_type == "same_manager":
        return db.find_employees_same_manager(employee_name)
    if traversal_type == "same_department":
        return db.find_employees_same_department(employee_name)
    if traversal_type == "shared_skills":
        return db.find_employees_shared_skills(employee_name)
    if traversal_type == "connecting_projects":
        return db.find_connecting_projects(employee_name, employee2)
    return None


def _build_comparison_result(intent: dict) -> dict:
    """Single entry point for the "comparison" intent — called identically by /chat
    and /graphrag so the comparison logic is never duplicated between them."""
    subject_type = intent["subject_type"]
    subjects = intent["subjects"]
    if subject_type == "employee":
        return _build_employee_comparison(subjects, intent.get("aspect", "full"))
    return _build_group_comparison(subject_type, subjects)


def _get_dimension_rankings(agg_type: str, order: str, limit, list_all: bool, extremum: bool) -> Tuple[str, list]:
    """
    Single entry point for the aggregation_type -> dimension + rankings dispatch
    (the new Phase 2 "list_all" full breakdown, "extremum" tie-aware superlative, or
    the original Phase 1 top-N) — called identically by /chat and /graphrag so this
    three-way branch is never duplicated between them.

    Does not handle "count_projects_by_skill": that aggregation_type has no
    dimension/rankings shape at all, and each caller already builds a very different
    response around it (structured JSON vs a one-line LLM context string), so there's
    nothing in common worth sharing there.
    """
    dimension = agg_type.replace("rank_", "").rstrip("s")
    if list_all:
        rankings = sorted(db.rank_dimension(dimension, limit=200, order=order), key=lambda r: r["label"] or "")
    elif extremum:
        rankings = db.rank_dimension_extremum(dimension, order=order)
    else:
        rankings = db.rank_dimension(dimension, limit, order=order)
    return dimension, rankings


def _get_project_list(agg_type: str) -> Tuple[str, list]:
    """
    Single entry point for list_current_projects / list_previous_projects — called
    identically by /chat and /graphrag, mirroring _get_dimension_rankings above.

    Returns (dimension, names): every DISTINCT stored project name, sorted
    alphabetically, with NO employee count and NO limit — the plain-LIST
    counterpart to rank_projects/rank_previous_projects.
    """
    dimension = "previous_project" if agg_type == "list_previous_projects" else "project"
    names = db.list_dimension_values(dimension)
    return dimension, names


def _get_project_employee_counts(agg_type: str) -> List[dict]:
    """
    Single entry point for previous_project_employee_counts / current_project_employee_counts
    — called identically by /chat and /graphrag, mirroring _get_project_list above.

    Returns every DISTINCT stored project name paired with its own DISTINCT employee
    count, sorted alphabetically, with NO limit — the "list + counts" counterpart to
    both rank_projects/rank_previous_projects (Top-N, LIMIT applies) and
    list_current_projects/list_previous_projects (names only, no counts).
    """
    if agg_type == "previous_project_employee_counts":
        return db.get_previous_project_employee_counts()
    return db.get_current_project_employee_counts()


def _update_conversation_context(ctx, intent_type: str, intent: dict, employees_override: Optional[List[str]] = None) -> None:
    """
    Single entry point for updating the shared Phase 3 conversation context after
    a successful answer — called identically by /chat and /graphrag (mirroring
    _dispatch_traversal / _get_dimension_rankings / _rank_employees_by_metric
    above) so context bookkeeping is never duplicated between the two endpoints.

    Only intended to run on a SUCCESSFUL branch (never on a 404/422 path) —
    callers place this right before returning, not at the top of the dispatcher.

    employees_override: for employee_profile/employee_relationship, pass only the
    names that actually resolved to real data (skips over ones that 404'd), so a
    misspelled/not-found name never becomes a pronoun antecedent.
    """
    employees: List[str] = []
    managers: List[str] = []
    projects: List[str] = []
    departments: List[str] = []
    locations: List[str] = []

    if intent_type in ("employee_profile", "employee_relationship"):
        employees = employees_override if employees_override is not None else (
            intent.get("employees") or ([intent["employee"]] if intent.get("employee") else [])
        )
    elif intent_type == "graph_traversal":
        employees = [n for n in (intent.get("employee"), intent.get("employee2")) if n]
    elif intent_type == "comparison" and intent.get("subject_type") == "employee":
        employees = intent.get("subjects", [])

    # Enrich with the employee's manager/department/location/current-project —
    # regardless of which specific relationship was asked, so a later "her
    # manager"/"her department"/"that project" all have something to resolve to.
    for name in employees[:3]:
        prof = db.get_employee_context(name)
        if prof:
            if prof.get("manager"):
                managers.append(prof["manager"])
            if prof.get("department"):
                departments.append(prof["department"])
            if prof.get("location"):
                locations.append(prof["location"])
            if prof.get("project"):
                projects.append(prof["project"])

    if intent_type in ("employee_search", "count_query", "attribute_search"):
        filters = intent.get("filters", {})
        if isinstance(filters.get("department"), str):
            departments.append(filters["department"])
        if isinstance(filters.get("location"), str):
            locations.append(filters["location"])
        if isinstance(filters.get("manager"), str):
            managers.append(filters["manager"])
        if isinstance(filters.get("project"), str):
            projects.append(filters["project"])

    if intent_type == "comparison":
        subj_type = intent.get("subject_type")
        subjects = intent.get("subjects", [])
        if subj_type == "department":
            departments.extend(subjects)
        elif subj_type == "manager":
            managers.extend(subjects)

    ctx.update(
        employees=employees, managers=managers, projects=projects,
        departments=departments, locations=locations,
    )


def _rank_employees_by_metric(filters: dict, metric: str, order: str, limit) -> Tuple[list, str]:
    """
    Single entry point for experience_rank's db dispatch — called identically by
    /chat and /graphrag so the metric == "experience" vs other-metric branch is
    never duplicated between them.

    Returns (results, metric_key), where metric_key is the field name holding the
    ranked value in each result row ("total_experience" for the "experience" metric,
    the metric name itself for skill_count/project_count/allocation).
    """
    if metric == "experience":
        return db.get_employees_ranked_by_experience(filters, order=order, limit=limit), "total_experience"
    return db.get_employees_ranked_by_metric(filters, metric, order=order, limit=limit), metric


# ---------------------------------------------------------------------------
# General
# ---------------------------------------------------------------------------


@app.get("/", tags=["General"], summary="API root")
def home():
    return {"message": "Employee Information Bot API", "status": "ok"}


@app.post(
    "/context/reset",
    tags=["Chat"],
    summary="Reset conversation context (Phase 3)",
)
def reset_context(
    session_id: str = Query("default", description="Session identifier to reset"),
):
    """
    Clear the rolling follow-up context (recently mentioned employees, managers,
    projects, departments, locations) remembered for one `session_id`. Purely
    additive — does not change /chat or /graphrag's request/response contract.
    After this call, pronoun/referring-phrase follow-ups in that session behave
    exactly like a brand-new conversation until new turns rebuild context.
    """
    context_manager.reset(session_id)
    return {"success": True, "message": f"Conversation context reset for session '{session_id}'."}


@app.get("/health", tags=["General"], summary="Health check")
def health():
    return {"status": "healthy"}


# ---------------------------------------------------------------------------
# Employee
# ---------------------------------------------------------------------------


@app.get(
    "/employee/{employee_name}",
    tags=["Employees"],
    summary="Get employee profile",
    responses={
        200: {
            "description": (
                "Full structured employee profile. `employee_id` is sourced from the "
                "Neo4j `Employee Number` property."
            ),
            "content": {
                "application/json": {
                    "example": {
                        "employee": "Chandana J",
                        "employee_id": "ACUVA1852",
                        "department": "AiB & Automation",
                        "manager": "Anil Kumar Reddy Aduri",
                        "role": "Software Engineer",
                        "location": "Hyderabad",
                        "project": "Bench",
                        "total_experience": 1.9,
                        "internal_experience": 1.9,
                        "skills": ["Python", "React", "SQL"],
                    }
                }
            },
        },
        404: {"description": "Employee not found."},
    },
)
def get_employee(employee_name: str):
    """
    Return the full structured profile for one employee by exact name match.

    Includes `employee_id` (Neo4j `Employee Number`) alongside the existing
    `employee`, `department`, `manager`, `role`, `location`, `project`,
    `total_experience`, `internal_experience`, and `skills` fields.
    """
    context = db.get_employee_context(employee_name)

    if not context:
        raise HTTPException(
            status_code=404,
            detail=f"Employee '{employee_name}' not found",
        )

    return context


@app.get("/ask/{employee_name}", tags=["Employees"], summary="AI summary for an employee")
def ask_employee(employee_name: str):
    context = db.get_context_text(employee_name)

    if not context:
        raise HTTPException(
            status_code=404,
            detail=f"Employee '{employee_name}' not found",
        )

    answer = llm.generate_response(f"Tell me about {employee_name}", context)
    return {"answer": answer}


# ---------------------------------------------------------------------------
# Chat — generic multi-intent, multi-hop endpoint
# ---------------------------------------------------------------------------


@app.get(
    "/chat",
    tags=["Chat"],
    summary="Natural language chat",
    responses={
        200: {
            "description": (
                "Response shape depends on the detected intent (see table below). "
                "Wherever an employee object is returned — `attribute_search` results, "
                "batch `profiles` (employee_search/skill_comparison with ?profiles=true), "
                "`experience_rank` results, and `graph_traversal` `related` entries — it "
                "includes `employee_id` (Neo4j `Employee Number`) alongside the existing "
                "fields. `employee_search`/`skill_comparison`'s plain `employees` name list "
                "and `employee_relationship`'s `answer` text are unaffected."
            ),
            "content": {
                "application/json": {
                    "examples": {
                        "employee_profile": {
                            "summary": "employee_profile — free-text answer (no structured employee_id field)",
                            "value": {
                                "success": True,
                                "intent": "employee_profile",
                                "message": "Profile retrieved for Chandana J.",
                                "employee": "Chandana J",
                                "answer": "Chandana J is a Software Engineer in the AiB & Automation department...",
                            },
                        },
                        "attribute_search": {
                            "summary": "attribute_search — includes employee_id per result",
                            "value": {
                                "success": True,
                                "intent": "attribute_search",
                                "message": "Role retrieved for 1 employees matching department 'AiB & Automation'.",
                                "count": 1,
                                "filters": {"department": "AiB & Automation"},
                                "attribute": "role",
                                "results": [
                                    {
                                        "employee": "Chandana J",
                                        "employee_id": "ACUVA1852",
                                        "role": "Software Engineer",
                                    }
                                ],
                            },
                        },
                    }
                }
            },
        },
        404: {"description": "Named employee not found."},
        422: {"description": "Question could not be understood."},
    },
)
def chat(
    question: str = Query(
        ...,
        min_length=3,
        max_length=500,
        description=(
            "Natural language question. Supports single-hop, multi-hop, relationship, "
            "count, profile, skill logic, aggregation, and graph traversal queries."
        ),
    ),
    profiles: bool = Query(
        False,
        description=(
            "When true, include full employee profiles in search results "
            "(batch-loaded — no N+1 queries). Applies to employee_search and skill_comparison."
        ),
    ),
    session_id: str = Query(
        "default",
        description=(
            "Phase 3 — optional conversation session identifier. Follow-up questions "
            "using pronouns ('her', 'him', 'that manager', 'there', ...) are resolved "
            "against entities remembered from prior turns in the SAME session_id. "
            "Omit it (or reuse 'default') for a single ongoing conversation; existing "
            "callers that never pass it are unaffected — a session with no prior turns "
            "behaves exactly as it did before Phase 3."
        ),
    ),
):
    """
    Natural language chat endpoint powered by Azure OpenAI intent extraction.

    | Intent | Example | Includes `employee_id`? |
    |---|---|---|
    | `employee_search` | *Who in AiB & Automation knows React and works on Bench?* | only in `profiles` (see below) |
    | `employee_profile` | *Tell me about Chandana J* | no (free-text `answer`) |
    | `employee_relationship` | *Who is Chandana J's manager?* | no (free-text `answer`) |
    | `attribute_search` | *List the roles of employees in AiB & Automation* | yes, per result |
    | `experience_rank` | *Who is the most experienced employee in Engineering?* | yes, per result |
    | `count_query` | *How many employees know React?* | n/a (no employee list) |
    | `skill_comparison` | *Who knows Python and React but not Angular?* | only in `profiles` (see below) |
    | `aggregation` | *Which department has the most employees?* | n/a (dimension labels, not employees) |
    | `graph_traversal` | *Who are Chandana J's coworkers on the same project?* | yes, per `related` entry |

    Add `?profiles=true` to any `employee_search`/`skill_comparison` request to get full
    employee profiles batch-loaded under the `profiles` key — each profile includes
    `employee_id` (Neo4j `Employee Number`) alongside `employee`, `department`, `manager`,
    `role`, `location`, `projects` (a list — an employee can have more than one concurrent
    project), `total_experience`, `internal_experience`, and `skills`.

    **Phase 3 — follow-up questions**: pass the same `session_id` across calls and use
    pronouns/referring phrases ("her", "him", "that manager", "there", ...) to refer to
    entities from earlier turns. If a reference could mean more than one recently
    mentioned entity, the response is `{"success": false, "intent": "clarification_needed", ...}`
    instead of guessing.
    """
    ctx = context_manager.get(session_id)
    resolution = resolve_references(question, ctx)
    if resolution.ambiguous:
        return {
            "success": False,
            "intent": "clarification_needed",
            "message": resolution.clarification,
            "candidates": resolution.candidates,
        }

    try:
        nlu_result = nlu.process(resolution.question)
    except ValueError as e:
        # The structured NLU pipeline could not classify this question into any of
        # its known intents (query_router._VALID_INTENTS — the same set /chat's
        # dispatch below handles exhaustively). Rather than failing with a 422,
        # delegate to the existing GraphRAG pipeline (ask_graphrag — Text2Cypher +
        # Azure OpenAI over the same Neo4j graph) so /chat can still answer.
        # Purely additive: every documented structured-intent response above is
        # unaffected, this branch previously only ever produced a 422 error.
        logger.info("NLU could not classify %r (%s) — delegating to GraphRAG", question, e)
        answer = ask_graphrag(question, rewritten_question=resolution.question)
        return {
            "success": True,
            "intent": "graphrag",
            "message": "Answered via GraphRAG (question did not match a known structured intent).",
            "question": question,
            "answer": answer,
        }

    hint = _did_you_mean(nlu_result)

    intent = nlu_result.to_dict()
    intent_type = intent["intent"]
    logger.info("Dispatching  |  intent=%s  |  question=%r", intent_type, question)

    # Employee profile — full AI-generated summary
    # Supports multiple employees when a partial name matches more than one person.
    if intent_type == "employee_profile":
        employee_names = intent.get("employees") or ([intent["employee"]] if intent.get("employee") else [])
        employee_profiles = []
        for name in employee_names:
            context = db.get_context_text(name)
            if context:
                answer = llm.generate_response(_profile_question_for_llm(resolution.question), context)
                employee_profiles.append({"employee": name, "answer": answer})

        if not employee_profiles:
            detail = hint or f"Employee '{employee_names[0] if employee_names else '?'}' not found"
            raise HTTPException(status_code=404, detail=detail)

        _update_conversation_context(
            ctx, intent_type, intent, employees_override=[p["employee"] for p in employee_profiles]
        )

        if len(employee_profiles) == 1:
            return {
                "success": True,
                "intent": intent_type,
                "message": f"Profile retrieved for {employee_profiles[0]['employee']}.",
                "employee": employee_profiles[0]["employee"],
                "answer": employee_profiles[0]["answer"],
            }
        return {
            "success": True,
            "intent": intent_type,
            "message": f"Profiles retrieved for {len(employee_profiles)} employees matching the query.",
            "employees": [p["employee"] for p in employee_profiles],
            "profiles": employee_profiles,
        }

    # Employee relationship — specific attribute(s), read directly from the graph
    if intent_type == "employee_relationship":
        employee_names = intent["employees"]
        relationship = intent["relationship"]
        project_name = intent.get("project")

        results = []
        missing = []
        for name in employee_names:
            data = db.get_employee_relationship(name, relationship, project_name=project_name)
            if data is None:
                missing.append(name)
            else:
                results.append(data)

        if not results:
            detail = hint or f"Employee(s) not found: {', '.join(missing)}"
            raise HTTPException(status_code=404, detail=detail)

        answer = _build_relationship_answer(relationship, results, missing)
        resp: dict = {
            "success": True,
            "intent": intent_type,
            "message": f"{relationship.capitalize()} retrieved for {len(results)} employee(s).",
            "employees": employee_names,
            "relationship": relationship,
            "answer": answer,
        }
        # For previous_projects, also surface the full detail records (including Comments).
        if relationship == "previous_projects":
            resp["details"] = [
                {"employee": r["employee"], "previous_project_details": r.get("previous_project_details", [])}
                for r in results
            ]
        # For project, surface the full structured list (all projects with details).
        if relationship == "project":
            resp["current_projects"] = [
                {
                    "employee": r["employee"],
                    "employee_id": r.get("employee_id"),
                    "projects": r.get("current_projects", []),
                }
                for r in results
            ]
        # For project_pm — return structured list with project_name, project_number, pm per project.
        if relationship == "project_pm":
            resp["projects"] = [
                {
                    "employee": r["employee"],
                    "employee_id": r.get("employee_id"),
                    "projects": r.get("projects", []),
                }
                for r in results
            ]
        # For allocation — return structured list with project_name, project_number, allocation per project.
        if relationship == "allocation":
            resp["projects"] = [
                {
                    "employee": r["employee"],
                    "employee_id": r.get("employee_id"),
                    "projects": r.get("projects", []),
                }
                for r in results
            ]
        # For project_role — surface the resolved project name and match status per employee
        # (PreviousProject.Role, never Employee.Job Title — see _get_employee_project_role).
        if relationship == "project_role":
            resp["project"] = project_name
            resp["projects"] = [
                {
                    "employee": r["employee"],
                    "project_name": r.get("project_name"),
                    "project_matched": r.get("project_matched", False),
                    "role": r.get("value"),
                }
                for r in results
            ]
        _update_conversation_context(ctx, intent_type, intent, employees_override=[r["employee"] for r in results])
        return resp

    # Employee search — single or multi-hop
    if intent_type == "employee_search":
        filters = intent["filters"]

        # Skill search ("Who knows Python?") — concise per-employee summary cards,
        # deduped by employee_id, with only the matched skill (not the full skill list).
        if "skill" in filters:
            results = db.get_employees_by_skill_details(filters)
            count = len(results)
            resp = {
                "success": True,
                "intent": intent_type,
                "message": _build_search_message(filters, count),
                "count": count,
                "filters": filters,
                "results": results,
            }
            if profiles and results:
                resp["profiles"] = db.get_employee_profiles_batch([r["employee_id"] for r in results])
            _update_conversation_context(ctx, intent_type, intent)
            return resp

        # Project search ("Who works on Suntory-SunnyBot?") — same concise card shape
        # as skill search (employee_id, employee_name, role, department only).
        if "project" in filters:
            results = db.get_employees_by_project_details(filters)
            count = len(results)
            resp = {
                "success": True,
                "intent": intent_type,
                "message": _build_search_message(filters, count),
                "count": count,
                "filters": filters,
                "results": results,
            }
            if profiles and results:
                resp["profiles"] = db.get_employee_profiles_batch([r["employee_id"] for r in results])
            _update_conversation_context(ctx, intent_type, intent)
            return resp

        rows = db.search_employees_with_ids(filters)
        employees = [r["employee"] for r in rows]
        count = len(employees)
        resp: dict = {
            "success": True,
            "intent": intent_type,
            "message": _build_search_message(filters, count),
            "count": count,
            "filters": filters,
            "employees": employees,
        }
        if profiles and rows:
            resp["profiles"] = db.get_employee_profiles_batch([r["employee_id"] for r in rows])
        _update_conversation_context(ctx, intent_type, intent)
        return resp

    # Attribute search — one OR MORE attributes for a group of employees (concise, no full profiles)
    if intent_type == "attribute_search":
        filters = intent["filters"]
        attribute = intent["attribute"]
        rows = db.search_employees_with_ids(filters)
        count = len(rows)
        results = _build_attribute_results(attribute, [r["employee_id"] for r in rows], filters=filters) if rows else []
        attr_list = attribute if isinstance(attribute, list) else [attribute]
        label = ", ".join(a.replace("_", " ").capitalize() for a in attr_list)
        filter_desc = _describe_filters(filters)
        _update_conversation_context(ctx, intent_type, intent)
        return {
            "success": True,
            "intent": intent_type,
            "message": (
                f"No employees found matching {filter_desc}."
                if count == 0
                else f"{label} retrieved for {count} employee{'s' if count != 1 else ''} matching {filter_desc}."
            ),
            "count": count,
            "filters": filters,
            "attribute": attribute,
            "results": results,
        }

    # Experience/metric ranking — most/least experienced (or, Phase 2, highest/lowest
    # skill count, project count, or allocation), or a general sort by any of those.
    if intent_type == "experience_rank":
        filters = intent["filters"]
        order = intent["order"]
        limit = intent["limit"]
        metric = intent.get("metric", "experience")
        results, _ = _rank_employees_by_metric(filters, metric, order, limit)
        count = len(results)
        direction_word = "least" if order == "asc" else "most"
        metric_label = {
            "experience": "experience", "skill_count": "number of skills",
            "project_count": "number of projects", "allocation": "allocation",
        }[metric]
        return {
            "success": True,
            "intent": intent_type,
            "message": f"Found {count} employee{'s' if count != 1 else ''} ranked by {metric_label} ({direction_word} first).",
            "count": count,
            "filters": filters,
            "order": order,
            "limit": limit,
            "metric": metric,
            "results": results,
        }

    # Count query — numeric result only
    if intent_type == "count_query":
        filters = intent["filters"]
        count = db.count_employees(filters)
        _update_conversation_context(ctx, intent_type, intent)
        return {
            "success": True,
            "intent": intent_type,
            "message": _build_search_message(filters, count),
            "count": count,
            "filters": filters,
        }

    # Skill comparison — AND / OR / NOT boolean logic
    if intent_type == "skill_comparison":
        skills_and = intent["skills_and"]
        skills_or = intent["skills_or"]
        skills_not = intent["skills_not"]
        base_filters = intent["base_filters"]
        rows = db.search_employees_skill_boolean_with_ids(skills_and, skills_or, skills_not, base_filters)
        employees = [r["employee"] for r in rows]
        count = len(employees)
        resp = {
            "success": True,
            "intent": intent_type,
            "message": _build_skill_comparison_message(skills_and, skills_or, skills_not, base_filters, count),
            "count": count,
            "skills_and": skills_and,
            "skills_or": skills_or,
            "skills_not": skills_not,
            "base_filters": base_filters,
            "employees": employees,
            # Concise summary cards (employee_id, employee_name, role, department) — same
            # shape as plain skill search, never the full profile (skills/location/manager).
            "results": db.get_employee_summary_cards_by_ids([r["employee_id"] for r in rows]) if rows else [],
        }
        if profiles and rows:
            resp["profiles"] = db.get_employee_profiles_batch([r["employee_id"] for r in rows])
        return resp

    # Aggregation — rankings and extended counts
    if intent_type == "aggregation":
        agg_type = intent["aggregation_type"]
        limit = intent["limit"]

        if agg_type == "count_projects_by_skill":
            skill = intent["skill"]
            count = db.count_projects_by_skill(skill)
            return {
                "success": True,
                "intent": intent_type,
                "message": _build_aggregation_message(agg_type, limit, count),
                "aggregation_type": agg_type,
                "skill": skill,
                "count": count,
            }

        if agg_type in ("list_current_projects", "list_previous_projects"):
            _, names = _get_project_list(agg_type)
            return {
                "success": True,
                "intent": intent_type,
                "message": _build_project_list_message(agg_type, names),
                "aggregation_type": agg_type,
                "count": len(names),
                "projects": names,
            }

        if agg_type in ("previous_project_employee_counts", "current_project_employee_counts"):
            rows = _get_project_employee_counts(agg_type)
            return {
                "success": True,
                "intent": intent_type,
                "message": _build_project_employee_counts_message(agg_type, rows),
                "aggregation_type": agg_type,
                "count": len(rows),
                "projects": rows,
            }

        order = intent.get("order", "desc")
        list_all = intent.get("list_all", False)
        extremum = intent.get("extremum", False)
        dimension, rankings = _get_dimension_rankings(agg_type, order, limit, list_all, extremum)

        # Phase 2 — "count employees in each department/by location/role/manager": the
        # full breakdown across every value of the dimension, alphabetical by label
        # rather than a top-N/ranked list.
        if list_all:
            return {
                "success": True,
                "intent": intent_type,
                "message": _build_group_count_message(dimension, rankings),
                "aggregation_type": agg_type,
                "count_by": dimension,
                "rankings": rankings,
            }

        if extremum:
            return {
                "success": True,
                "intent": intent_type,
                "message": _build_extremum_message(dimension, order, rankings),
                "aggregation_type": agg_type,
                "limit": len(rankings),
                "rankings": rankings,
            }

        result: dict = {
            "success": True,
            "intent": intent_type,
            "message": _build_aggregation_message(agg_type, limit, rankings, order),
            "aggregation_type": agg_type,
            "rankings": rankings,
        }
        if agg_type in ("rank_projects", "rank_previous_projects"):
            # No hardcoded Top-10: "limit" only appears when the user explicitly
            # asked for a top-N count. No explicit number -> every project, no
            # limit field in the response at all.
            if limit is not None:
                result["requested_limit"] = limit
        else:
            result["limit"] = limit
        return result

    # Graph traversal
    if intent_type == "graph_traversal":
        traversal_type = intent["traversal_type"]
        employee_name = intent["employee"]

        result = _dispatch_traversal(traversal_type, employee_name, intent.get("employee2", ""))
        if result is None:
            raise HTTPException(status_code=422, detail=f"Unsupported traversal_type: '{traversal_type}'")

        _update_conversation_context(ctx, intent_type, intent)
        return {
            "success": True,
            "intent": intent_type,
            "message": _build_traversal_message(traversal_type, result),
            **result,
        }

    # Comparison — 2+ named employees/departments/managers side by side
    if intent_type == "comparison":
        result = _build_comparison_result(intent)
        _update_conversation_context(ctx, intent_type, intent)
        return {
            "success": True,
            "intent": intent_type,
            "subject_type": result["subject_type"],
            "aspect": result["aspect"],
            "subjects": intent["subjects"],
            "missing": result["missing"],
            "data": result["data"],
            "answer": result["summary"],
        }

    # Multi-intent — process each sub-intent and combine results
    if intent_type == "multi_intent":
        sub_results = []
        for sub_intent in intent["intents"]:
            sub_type = sub_intent["intent"]
            try:
                if sub_type == "employee_relationship":
                    sub_names = sub_intent["employees"]   # already resolved by NLU pipeline
                    relationship = sub_intent["relationship"]
                    sub_project_name = sub_intent.get("project")
                    results = []
                    missing = []
                    for name in sub_names:
                        data = db.get_employee_relationship(name, relationship, project_name=sub_project_name)
                        if data is None:
                            missing.append(name)
                        else:
                            results.append(data)
                    answer = _build_relationship_answer(relationship, results, missing)
                    sub_results.append({
                        "intent": sub_type,
                        "relationship": relationship,
                        "employees": sub_names,
                        "answer": answer,
                    })
                    if results:
                        _update_conversation_context(
                            ctx, "employee_relationship", sub_intent,
                            employees_override=[r["employee"] for r in results],
                        )

                elif sub_type == "employee_search":
                    filters = sub_intent["filters"]
                    if "project" in filters:
                        rows = db.get_employees_by_project_details(filters)
                    elif "skill" in filters:
                        rows = db.get_employees_by_skill_details(filters)
                    else:
                        rows = db.search_employees_with_ids(filters)
                    sub_results.append({
                        "intent": sub_type,
                        "filters": filters,
                        "count": len(rows),
                        "results": rows,
                    })
                    _update_conversation_context(ctx, "employee_search", sub_intent)

                elif sub_type == "attribute_search":
                    filters = sub_intent["filters"]
                    attribute = sub_intent["attribute"]
                    rows = db.search_employees_with_ids(filters)
                    attr_rows = _build_attribute_results(
                        attribute, [r["employee_id"] for r in rows], filters=filters
                    ) if rows else []
                    sub_results.append({
                        "intent": sub_type,
                        "filters": filters,
                        "attribute": attribute,
                        "count": len(rows),
                        "results": attr_rows,
                    })
                    _update_conversation_context(ctx, "attribute_search", sub_intent)

                elif sub_type == "employee_profile":
                    emp_name = sub_intent.get("employee", "")
                    if not emp_name:
                        emps = sub_intent.get("employees", [])
                        emp_name = emps[0] if emps else ""
                    if emp_name:
                        context = db.get_context_text(emp_name)
                        if context:
                            answer = llm.generate_response(_profile_question_for_llm(resolution.question), context)
                            sub_results.append({
                                "intent": sub_type,
                                "employee": emp_name,
                                "answer": answer,
                            })
                            _update_conversation_context(
                                ctx, "employee_profile", sub_intent, employees_override=[emp_name]
                            )
                        else:
                            sub_results.append({
                                "intent": sub_type,
                                "employee": emp_name,
                                "error": f"No data found for '{emp_name}'",
                            })
                    else:
                        sub_results.append({"intent": sub_type, "error": "No employee specified"})

                elif sub_type == "count_query":
                    filters = sub_intent.get("filters", {})
                    count = db.count_employees(filters)
                    sub_results.append({
                        "intent": sub_type,
                        "filters": filters,
                        "count": count,
                        "message": _build_search_message(filters, count),
                    })

                elif sub_type == "experience_rank":
                    filters = sub_intent.get("filters", {})
                    order = sub_intent.get("order", "desc")
                    limit = sub_intent.get("limit")
                    results = db.get_employees_ranked_by_experience(filters, order=order, limit=limit)
                    direction_word = "least" if order == "asc" else "most"
                    sub_results.append({
                        "intent": sub_type,
                        "filters": filters,
                        "order": order,
                        "limit": limit,
                        "count": len(results),
                        "message": f"Found {len(results)} employee{'s' if len(results) != 1 else ''} ranked by experience ({direction_word} first).",
                        "results": results,
                    })

                elif sub_type == "skill_comparison":
                    skills_and = sub_intent.get("skills_and", [])
                    skills_or = sub_intent.get("skills_or", [])
                    skills_not = sub_intent.get("skills_not", [])
                    base_filters = sub_intent.get("base_filters", {})
                    rows = db.search_employees_skill_boolean_with_ids(
                        skills_and, skills_or, skills_not, base_filters
                    )
                    sub_results.append({
                        "intent": sub_type,
                        "skills_and": skills_and,
                        "skills_or": skills_or,
                        "skills_not": skills_not,
                        "base_filters": base_filters,
                        "count": len(rows),
                        "message": _build_skill_comparison_message(
                            skills_and, skills_or, skills_not, base_filters, len(rows)
                        ),
                        "results": rows,
                    })

                elif sub_type == "aggregation":
                    agg_type = sub_intent.get("aggregation_type", "")
                    limit = sub_intent.get("limit", 10)
                    order = sub_intent.get("order", "desc")
                    if agg_type == "count_projects_by_skill":
                        skill = sub_intent.get("skill", "")
                        count = db.count_projects_by_skill(skill)
                        sub_results.append({
                            "intent": sub_type,
                            "aggregation_type": agg_type,
                            "skill": skill,
                            "count": count,
                            "message": _build_aggregation_message(agg_type, limit, count),
                        })
                    elif agg_type in ("list_current_projects", "list_previous_projects"):
                        _, names = _get_project_list(agg_type)
                        sub_results.append({
                            "intent": sub_type,
                            "aggregation_type": agg_type,
                            "projects": names,
                            "message": _build_project_list_message(agg_type, names),
                        })
                    elif agg_type in ("previous_project_employee_counts", "current_project_employee_counts"):
                        rows = _get_project_employee_counts(agg_type)
                        sub_results.append({
                            "intent": sub_type,
                            "aggregation_type": agg_type,
                            "projects": rows,
                            "message": _build_project_employee_counts_message(agg_type, rows),
                        })
                    else:
                        list_all = sub_intent.get("list_all", False)
                        extremum = sub_intent.get("extremum", False)
                        dimension, rankings = _get_dimension_rankings(agg_type, order, limit, list_all, extremum)
                        message = (
                            _build_group_count_message(dimension, rankings) if list_all
                            else _build_extremum_message(dimension, order, rankings) if extremum
                            else _build_aggregation_message(agg_type, limit, rankings, order)
                        )
                        sub_result = {
                            "intent": sub_type,
                            "aggregation_type": agg_type,
                            "rankings": rankings,
                            "message": message,
                        }
                        if (
                            agg_type in ("rank_projects", "rank_previous_projects")
                            and not list_all and not extremum and limit is not None
                        ):
                            sub_result["requested_limit"] = limit
                        sub_results.append(sub_result)

                elif sub_type == "graph_traversal":
                    traversal_type = sub_intent.get("traversal_type", "")
                    employee_name = sub_intent.get("employee", "")
                    result = _dispatch_traversal(traversal_type, employee_name, sub_intent.get("employee2", ""))
                    if result is None:
                        result = {"count": 0}
                    sub_results.append({
                        "intent": sub_type,
                        "traversal_type": traversal_type,
                        "message": _build_traversal_message(traversal_type, result),
                        **result,
                    })
                    _update_conversation_context(ctx, "graph_traversal", sub_intent)

                else:
                    sub_results.append({"intent": sub_type, "note": "sub-intent type not supported in multi_intent"})

            except Exception as exc:
                logger.warning("Multi-intent sub-intent %r failed: %s", sub_type, exc)
                sub_results.append({"intent": sub_type, "error": str(exc)})

        return {
            "success": True,
            "intent": intent_type,
            "message": f"Combined response for {len(sub_results)} intent(s).",
            "results": sub_results,
        }

    # Should be unreachable — extract_intent validates the intent type
    raise HTTPException(status_code=422, detail=f"Unsupported intent: '{intent_type}'")


# ---------------------------------------------------------------------------
# GraphRAG — read-only natural language Q&A over the employee graph
# ---------------------------------------------------------------------------


@app.get("/graphrag", tags=["GraphRAG"], summary="GraphRAG natural language Q&A")
def graphrag(
    question: str = Query(..., min_length=1, description="Natural language question"),
    session_id: str = Query(
        "default",
        description=(
            "Phase 3 — optional conversation session identifier, same semantics as /chat's "
            "session_id. Follow-up questions ('her', 'him', 'that manager', 'there', ...) are "
            "resolved against entities remembered from prior turns in the same session before "
            "GraphRAG ever sees the question — e.g. after 'Who is Chandana?', GraphRAG "
            "internally receives 'What projects is Chandana J working on?' for a follow-up "
            "'What projects is she working on?'."
        ),
    ),
):
    conv_ctx = context_manager.get(session_id)
    resolution = resolve_references(question, conv_ctx)
    if resolution.ambiguous:
        return {"success": True, "question": question, "answer": resolution.clarification}
    question_for_nlu = resolution.question

    try:
        nlu_result = None
        rewritten = question_for_nlu
        try:
            nlu_result = nlu.process(question_for_nlu)
            rewritten = nlu_result.rewritten_question
        except Exception as nlu_err:
            logger.warning("NLU pipeline failed for graphrag %r: %s", question, nlu_err)

        # project_role (PreviousProject.Role for one specific named project) and
        # previous_projects are both handled BEFORE the generic employee_relationship
        # branch below: that branch builds context from db.get_context_text(), which only
        # includes CURRENT-project fields (Project, Project Number, Allocation, PM) and
        # never any PreviousProject data at all — so the LLM would truthfully (but
        # incorrectly, from the user's perspective) report no previous-project
        # information exists, even when it does. Reuses the exact same
        # db.get_employee_relationship()/_build_relationship_answer() /chat uses, so the
        # retrieval logic itself is never duplicated between the two endpoints.
        if (
            nlu_result is not None
            and nlu_result.intent == "employee_relationship"
            and nlu_result.relationship in ("project_role", "previous_projects")
        ):
            relationship = nlu_result.relationship
            employee_names = nlu_result._resolved_name_list()
            project_name = nlu_result.extra.get("project")
            if employee_names:
                results = []
                missing = []
                for name in employee_names:
                    data = db.get_employee_relationship(name, relationship, project_name=project_name)
                    if data is None:
                        missing.append(name)
                    else:
                        results.append(data)
                if results:
                    context = _build_relationship_answer(relationship, results, missing)
                    answer = llm.generate_response(rewritten, context)
                    _update_conversation_context(
                        conv_ctx, "employee_relationship",
                        {"employees": employee_names, "relationship": relationship, "project": project_name},
                        employees_override=[r["employee"] for r in results],
                    )
                    return {"success": True, "question": question, "answer": answer}

        # For employee-specific intents (profile, relationship, multi_intent), fetch
        # complete graph context programmatically so every field — manager, skills,
        # projects, allocation, PM, location — is reliably present in the answer,
        # without depending on Text2Cypher to generate the correct multi-hop Cypher.
        if nlu_result is not None and nlu_result.intent in (
            "employee_profile", "employee_relationship", "multi_intent"
        ):
            employee_names = nlu_result._resolved_name_list()
            if employee_names:
                contexts = []
                for emp_name in employee_names:
                    emp_ctx_text = db.get_context_text(emp_name)
                    if emp_ctx_text:
                        contexts.append(emp_ctx_text)
                if contexts:
                    combined_context = "\n\n---\n\n".join(contexts)
                    llm_question = (
                        _profile_question_for_llm(rewritten)
                        if nlu_result.intent == "employee_profile"
                        else rewritten
                    )
                    answer = llm.generate_response(llm_question, combined_context)
                    _update_conversation_context(
                        conv_ctx, "employee_profile", {"employees": employee_names},
                        employees_override=employee_names,
                    )
                    return {"success": True, "question": question, "answer": answer}

        # attribute_search ("roles of employees in AiB & Automation", etc.) also goes
        # through the programmatic path — Text2Cypher reliably handles a plain filtered
        # search ("Show employees in X") but not the join+projection needed to return a
        # specific field per matched employee, so it falls back to "no information found"
        # even with a fully canonical department/location/etc. name.
        if nlu_result is not None and nlu_result.intent == "attribute_search":
            filters = nlu_result.filters or {}
            attribute = nlu_result.attribute
            if filters and attribute:
                rows = db.search_employees_with_ids(filters)
                if rows:
                    results = _build_attribute_results(
                        attribute, [r["employee_id"] for r in rows], filters=filters
                    )
                    context_lines = [
                        ", ".join(f"{k}: {v}" for k, v in r.items() if k != "employee_id")
                        for r in results
                    ]
                    if context_lines:
                        answer = llm.generate_response(rewritten, "\n".join(context_lines))
                        _update_conversation_context(conv_ctx, "attribute_search", nlu_result.to_dict())
                        return {"success": True, "question": question, "answer": answer}

        # Phase 2 — employee_search/count_query only switch to the programmatic path
        # when a Phase 2 filter shape is present: relationship-count/allocation keys
        # (min_project_count, max_skill_count, min_allocation, etc. — Text2Cypher has
        # no way to reproduce the comma-split skill counting or per-project allocation
        # summing these need, see _passes_relationship_count_filters in
        # neo4j_service.py), a "not_"-prefixed negation key, or a list value (OR
        # within one dimension) — Text2Cypher was found unreliable for negation/OR
        # phrasing too during validation (e.g. "not managed by X" silently answered
        # "the context does not provide any information about managers"). A plain
        # employee_search/count_query with only "old" filter keys is left exactly as
        # it was in Phase 1 — still Text2Cypher, no behavior change there.
        if nlu_result is not None and nlu_result.intent in ("employee_search", "count_query"):
            filters = nlu_result.filters or {}
            needs_programmatic = any(
                k in _RELATIONSHIP_COUNT_FILTER_KEYS or k.startswith("not_") or isinstance(v, list)
                for k, v in filters.items()
            )
            if needs_programmatic:
                if nlu_result.intent == "count_query":
                    count = db.count_employees(filters)
                    context = f"{count} employee(s) match the given criteria."
                else:
                    rows = db.search_employees_with_ids(filters)
                    names = [r["employee"] for r in rows]
                    context = (
                        f"{len(names)} employee(s) match the given criteria: " + ", ".join(names)
                        if names else "No employees match the given criteria."
                    )
                answer = llm.generate_response(rewritten, context)
                _update_conversation_context(conv_ctx, nlu_result.intent, nlu_result.to_dict())
                return {"success": True, "question": question, "answer": answer}

        # graph_traversal (coworkers/same-manager/shared-skills/connecting-projects) —
        # found broken via Text2Cypher during Phase 2 validation (100% reproducible
        # "context does not contain any information" for e.g. "Chandana J's coworkers
        # on the same project", even though /chat's programmatic path answers it fine).
        # Pre-existing Phase 1 gap, not caused by any Phase 2 change — fixed the same
        # way attribute_search was in Phase 1: reuse /chat's own db calls instead of
        # depending on Text2Cypher to invent the right multi-hop Cypher.
        if nlu_result is not None and nlu_result.intent == "graph_traversal":
            d = nlu_result.to_dict()
            traversal_type = d["traversal_type"]
            employee_name = d["employee"]
            result = _dispatch_traversal(traversal_type, employee_name, d.get("employee2", ""))

            if result is not None:
                summary = _build_traversal_message(traversal_type, result)
                if traversal_type == "connecting_projects":
                    detail = ", ".join(result.get("projects", []))
                else:
                    detail = ", ".join(r["employee"] for r in result.get("related", []))
                context = f"{summary} {detail}".strip()
                answer = llm.generate_response(rewritten, context)
                _update_conversation_context(conv_ctx, "graph_traversal", d)
                return {"success": True, "question": question, "answer": answer}

        # Phase 2 — experience_rank (including the new skill_count/project_count/
        # allocation metrics) is a brand-new capability for /graphrag (Phase 1 never
        # routed this intent programmatically here), so it goes straight to the same
        # db calls /chat uses — no Text2Cypher dependency to introduce in the first place.
        if nlu_result is not None and nlu_result.intent == "experience_rank":
            d = nlu_result.to_dict()
            filters, order, limit = d["filters"], d["order"], d["limit"]
            metric = d.get("metric", "experience")
            results, metric_key = _rank_employees_by_metric(filters, metric, order, limit)
            context = (
                "\n".join(f"{r['employee']} ({r.get('role') or 'Unknown role'}): {r.get(metric_key)}" for r in results)
                if results else "No employees found."
            )
            answer = llm.generate_response(rewritten, context)
            return {"success": True, "question": question, "answer": answer}

        # Phase 2 — aggregation (ranked, extremum, and the new "count by dimension"
        # list_all mode) — likewise a brand-new /graphrag capability, so it's
        # programmatic from the start.
        if nlu_result is not None and nlu_result.intent == "aggregation":
            d = nlu_result.to_dict()
            agg_type = d["aggregation_type"]
            if agg_type == "count_projects_by_skill":
                count = db.count_projects_by_skill(d["skill"])
                context = f"{count} project(s) involve employees with that skill."
            elif agg_type in ("list_current_projects", "list_previous_projects"):
                _, names = _get_project_list(agg_type)
                context = "\n".join(names) if names else "No data found."
            elif agg_type in ("previous_project_employee_counts", "current_project_employee_counts"):
                rows = _get_project_employee_counts(agg_type)
                context = (
                    "\n".join(f"{r['project']}: {r['employee_count']} employees" for r in rows)
                    if rows else "No data found."
                )
            else:
                order = d.get("order", "desc")
                _, rankings = _get_dimension_rankings(
                    agg_type, order, d.get("limit", 10), d.get("list_all", False), d.get("extremum", False)
                )
                context = (
                    "\n".join(f"{r['label']}: {r['count']} employees" for r in rankings)
                    if rankings else "No data found."
                )
            answer = llm.generate_response(rewritten, context)
            return {"success": True, "question": question, "answer": answer}

        # Phase 2 — comparison: reuses the exact same _build_comparison_result() /chat
        # uses, so the comparison logic itself is never duplicated between endpoints.
        if nlu_result is not None and nlu_result.intent == "comparison":
            d = nlu_result.to_dict()
            result = _build_comparison_result(d)
            answer = llm.generate_response(rewritten, result["summary"])
            _update_conversation_context(conv_ctx, "comparison", d)
            return {"success": True, "question": question, "answer": answer}

        # Fallback: use GraphRAG Text2Cypher for search, aggregation, traversal,
        # and any employee query where context could not be loaded programmatically.
        answer = ask_graphrag(question, rewritten_question=rewritten)
        if nlu_result is not None:
            _update_conversation_context(conv_ctx, nlu_result.intent, nlu_result.to_dict())
        return {"success": True, "question": question, "answer": answer}
    except Exception as e:
        logger.error("GraphRAG endpoint failed for %r: %s", question, e)
        return JSONResponse(
            status_code=500,
            content={"success": False, "question": question, "error": str(e)},
        )


# ---------------------------------------------------------------------------
# Aggregation endpoint
# ---------------------------------------------------------------------------


@app.get("/rank/{dimension}", tags=["Analytics"], summary="Rank a dimension by employee count")
def rank_dimension(
    dimension: str,
    limit: int = Query(10, ge=1, le=50, description="Maximum number of results to return"),
):
    """
    Rank nodes of a given dimension by employee headcount.

    **dimension** must be one of: `department`, `manager`, `skill`, `project`, `location`

    Returns a ranked list with label and employee count, sorted descending.
    """
    try:
        rankings = db.rank_dimension(dimension, limit)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return {
        "success": True,
        "dimension": dimension,
        "limit": limit,
        "message": f"Top {limit} {dimension}s by employee count.",
        "rankings": rankings,
    }


# ---------------------------------------------------------------------------
# Direct lookups (unchanged — backward compatible)
# ---------------------------------------------------------------------------


@app.get("/department/{department_name}", tags=["Lookups"], summary="Employees by department")
def get_department_employees(department_name: str):
    employees = db.get_employees_by_department(department_name)
    return {"department": department_name, "employees": employees}


@app.get("/manager/{manager_name}", tags=["Lookups"], summary="Employees by manager")
def get_manager_employees(manager_name: str):
    employees = db.get_employees_by_manager(manager_name)
    return {"manager": manager_name, "employees": employees}


@app.get("/skill/{skill_name}", tags=["Lookups"], summary="Employees by skill")
def get_skill_employees(skill_name: str):
    employees = db.get_employees_by_skill(skill_name)
    return {"skill": skill_name, "employees": employees}


@app.get("/project/{project_name}", tags=["Lookups"], summary="Employees by project")
def get_project_employees(project_name: str):
    employees = db.get_employees_by_project(project_name)
    return {"project": project_name, "employees": employees}
