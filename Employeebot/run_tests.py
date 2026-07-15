"""
Live integration tests for the Employee Information Bot API.
Requires the server to be running on http://localhost:8000.
Run with:  python run_tests.py
"""

import sys
import json
import urllib.parse
import urllib.request
from typing import Any

BASE = "http://localhost:8000"
PASS = 0
FAIL = 0
ERRORS: list[str] = []


def _get(path: str, params: dict | None = None) -> tuple[int, Any]:
    # Encode each path segment so spaces and & are safe in the URL path
    encoded_path = "/".join(
        urllib.parse.quote(seg, safe="") if i > 0 else seg
        for i, seg in enumerate(path.split("/"))
    )
    url = BASE + encoded_path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    try:
        with urllib.request.urlopen(url, timeout=15) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())
    except Exception as e:
        return 0, {"error": str(e)}


def check(name: str, code: int, body: Any, expect_status: int = 200, **field_checks):
    global PASS, FAIL
    ok = True
    reasons = []

    if code != expect_status:
        ok = False
        reasons.append(f"HTTP {code} != {expect_status}")

    for field, expected in field_checks.items():
        actual = body.get(field) if isinstance(body, dict) else None
        if callable(expected):
            if not expected(actual):
                ok = False
                reasons.append(f"'{field}' = {actual!r} failed check")
        elif actual != expected:
            ok = False
            reasons.append(f"'{field}': got {actual!r}, want {expected!r}")

    if ok:
        PASS += 1
        print(f"  PASS  {name}")
    else:
        FAIL += 1
        msg = f"  FAIL  {name}  --  {'; '.join(reasons)}"
        print(msg)
        ERRORS.append(msg)
        if isinstance(body, dict):
            snippet = json.dumps(body, indent=2)
            print(f"        body: {snippet[:400]}")


def check_no_500(name: str, code: int, body: Any):
    """Assert the response is anything except a 500."""
    global PASS, FAIL
    if code != 500 and code != 0:
        PASS += 1
        print(f"  PASS  {name}  (HTTP {code})")
    else:
        FAIL += 1
        msg = f"  FAIL  {name}  —  got HTTP {code}"
        print(msg)
        ERRORS.append(msg)
        if isinstance(body, dict):
            print(f"        body: {json.dumps(body)[:300]}")


def section(title: str):
    print(f"\n{'='*60}")
    print(f"  {title}")
    print("=" * 60)


# ---------------------------------------------------------------------------
# General
# ---------------------------------------------------------------------------
section("General endpoints")

s, b = _get("/")
check("GET /", s, b, message="Employee Information Bot API")

s, b = _get("/health")
check("GET /health", s, b, **{"status": "healthy"})


# ---------------------------------------------------------------------------
# Employee profile & relationship
# ---------------------------------------------------------------------------
section("Employee profile & relationship")

s, b = _get("/chat", {"question": "Tell me about Chandana J"})
check(
    "employee_profile — Tell me about Chandana J",
    s, b,
    success=True,
    intent="employee_profile",
    message=lambda v: isinstance(v, str) and "Chandana J" in v,
    employee="Chandana J",
    answer=lambda v: isinstance(v, str) and len(v) > 10,
)

s, b = _get("/chat", {"question": "Who is Chandana J's manager?"})
check(
    "employee_relationship — manager",
    s, b,
    success=True,
    intent="employee_relationship",
    message=lambda v: isinstance(v, str) and len(v) > 5,
    relationship="manager",
    answer=lambda v: isinstance(v, str) and len(v) > 5,
)

s, b = _get("/chat", {"question": "Which department does Chandana J belong to?"})
check(
    "employee_relationship — department",
    s, b,
    success=True,
    intent="employee_relationship",
    relationship="department",
)

s, b = _get("/chat", {"question": "What skills does Chandana J have?"})
check(
    "employee_relationship — skill",
    s, b,
    success=True,
    intent="employee_relationship",
    relationship="skill",
)

s, b = _get("/chat", {"question": "Where is Chandana J located?"})
check(
    "employee_relationship — location",
    s, b,
    success=True,
    intent="employee_relationship",
    relationship="location",
)

s, b = _get("/employee/Chandana J")
check(
    "GET /employee/Chandana J",
    s, b,
    employee="Chandana J",
)

s, b = _get("/ask/Chandana J")
check(
    "GET /ask/Chandana J",
    s, b,
    answer=lambda v: isinstance(v, str) and len(v) > 10,
)

s, b = _get("/employee/Nonexistent Person XYZ")
check("GET /employee/nonexistent -> 404", s, b, expect_status=404)


# ---------------------------------------------------------------------------
# Employee search — single hop
# ---------------------------------------------------------------------------
section("Employee search — single hop")

s, b = _get("/chat", {"question": "Who works in AiB & Automation?"})
check(
    "employee_search — department: AiB & Automation",
    s, b,
    success=True,
    intent="employee_search",
    message=lambda v: isinstance(v, str) and len(v) > 5,
    count=lambda v: isinstance(v, int) and v >= 0,
    filters=lambda v: isinstance(v, dict) and v.get("department", "").lower() == "aib & automation",
    employees=lambda v: isinstance(v, list),
)

s, b = _get("/chat", {"question": "Who knows React?"})
check(
    # skill-filtered employee_search returns concise per-employee "results" cards
    # (employee_id/employee_name/role/department/matched_skill), not a flat "employees"
    # name list — that shape is specific to the no-skill/no-project filter branch.
    "employee_search — skill: React",
    s, b,
    success=True,
    intent="employee_search",
    message=lambda v: isinstance(v, str) and len(v) > 5,
    count=lambda v: isinstance(v, int) and v >= 0,
    filters=lambda v: isinstance(v, dict) and "skill" in v,
    results=lambda v: isinstance(v, list),
)

s, b = _get("/chat", {"question": "Who works on Bench?"})
check(
    # project-filtered employee_search likewise returns "results" cards, not "employees".
    "employee_search — project: Bench",
    s, b,
    success=True,
    intent="employee_search",
    filters=lambda v: isinstance(v, dict) and "project" in v,
    results=lambda v: isinstance(v, list),
)

s, b = _get("/chat", {"question": "Who is in Hyderabad?"})
check(
    "employee_search — location: Hyderabad",
    s, b,
    success=True,
    intent="employee_search",
    filters=lambda v: isinstance(v, dict) and "location" in v,
)


# ---------------------------------------------------------------------------
# Employee search — multi hop
# ---------------------------------------------------------------------------
section("Employee search — multi hop")

s, b = _get("/chat", {"question": "Who in AiB & Automation knows React?"})
check(
    # Also skill-filtered -> "results" cards, same as the single-hop skill case above.
    "2-hop: department + skill",
    s, b,
    success=True,
    intent="employee_search",
    message=lambda v: isinstance(v, str) and len(v) > 5,
    filters=lambda v: isinstance(v, dict) and "department" in v and "skill" in v,
    results=lambda v: isinstance(v, list),
)

s, b = _get("/chat", {"question": "Who in AiB & Automation works on Bench?"})
check(
    "2-hop: department + project",
    s, b,
    success=True,
    intent="employee_search",
    filters=lambda v: isinstance(v, dict) and "department" in v and "project" in v,
)

s, b = _get("/chat", {"question": "Who knows React in Hyderabad?"})
check(
    "2-hop: skill + location",
    s, b,
    success=True,
    intent="employee_search",
    filters=lambda v: isinstance(v, dict) and "skill" in v and "location" in v,
)

s, b = _get("/chat", {"question": "Who in AiB & Automation knows React and works on Bench?"})
check(
    "3-hop: department + skill + project",
    s, b,
    success=True,
    intent="employee_search",
    filters=lambda v: isinstance(v, dict) and len(v) >= 3,
)


# ---------------------------------------------------------------------------
# Count queries
# ---------------------------------------------------------------------------
section("Count queries")

s, b = _get("/chat", {"question": "How many employees are in AiB & Automation?"})
check(
    "count_query — department",
    s, b,
    success=True,
    intent="count_query",
    message=lambda v: isinstance(v, str) and len(v) > 5,
    count=lambda v: isinstance(v, int) and v >= 0,
    filters=lambda v: isinstance(v, dict),
)

s, b = _get("/chat", {"question": "How many employees know React?"})
check(
    "count_query — skill",
    s, b,
    success=True,
    intent="count_query",
    count=lambda v: isinstance(v, int) and v >= 0,
)

s, b = _get("/chat", {"question": "How many employees work on Bench?"})
check(
    "count_query — project",
    s, b,
    success=True,
    intent="count_query",
    count=lambda v: isinstance(v, int) and v >= 0,
)


# ---------------------------------------------------------------------------
# Profiles enrichment
# ---------------------------------------------------------------------------
section("Employee search with profiles=true")

s, b = _get("/chat", {"question": "Who works in AiB & Automation?", "profiles": "true"})
check(
    # ?profiles=true is only honored on the plain filter branch (no skill/project key
    # in filters) — department is the one base filter that reaches it.
    "employee_search + profiles=true",
    s, b,
    success=True,
    intent="employee_search",
    employees=lambda v: isinstance(v, list),
    profiles=lambda v: isinstance(v, list) and all(
        isinstance(p, dict) and "employee" in p and "skills" in p for p in v
    ),
)


# ---------------------------------------------------------------------------
# Skill boolean
# ---------------------------------------------------------------------------
section("Skill boolean — AND / OR / NOT")

s, b = _get("/chat", {"question": "Who knows Python and React?"})
check(
    "skill_comparison — AND",
    s, b,
    success=True,
    intent="skill_comparison",
    message=lambda v: isinstance(v, str) and len(v) > 5,
    count=lambda v: isinstance(v, int) and v >= 0,
    skills_and=lambda v: isinstance(v, list) and len(v) >= 2,
    skills_or=lambda v: isinstance(v, list),
    skills_not=lambda v: isinstance(v, list),
    employees=lambda v: isinstance(v, list),
)

s, b = _get("/chat", {"question": "Who knows Python or Java?"})
check(
    "skill_comparison — OR",
    s, b,
    success=True,
    intent="skill_comparison",
    count=lambda v: isinstance(v, int) and v >= 0,
    skills_or=lambda v: isinstance(v, list) and len(v) >= 2,
    employees=lambda v: isinstance(v, list),
)

s, b = _get("/chat", {"question": "Who knows React but not Angular?"})
check(
    "skill_comparison — AND + NOT",
    s, b,
    success=True,
    intent="skill_comparison",
    count=lambda v: isinstance(v, int) and v >= 0,
    skills_not=lambda v: isinstance(v, list) and len(v) >= 1,
    employees=lambda v: isinstance(v, list),
)


# ---------------------------------------------------------------------------
# Aggregation
# ---------------------------------------------------------------------------
section("Aggregation — rankings & extended counts")

s, b = _get("/chat", {"question": "Which department has the most employees?"})
check(
    "aggregation — rank_departments",
    s, b,
    success=True,
    intent="aggregation",
    message=lambda v: isinstance(v, str) and len(v) > 5,
    aggregation_type="rank_departments",
    rankings=lambda v: isinstance(v, list) and len(v) > 0
        and "label" in v[0] and "count" in v[0],
)

s, b = _get("/chat", {"question": "What are the most common skills?"})
check(
    "aggregation — rank_skills",
    s, b,
    success=True,
    intent="aggregation",
    aggregation_type="rank_skills",
    rankings=lambda v: isinstance(v, list) and len(v) > 0,
)

s, b = _get("/chat", {"question": "Which projects have the most employees?"})
check(
    "aggregation — rank_projects",
    s, b,
    success=True,
    intent="aggregation",
    rankings=lambda v: isinstance(v, list),
)

s, b = _get("/chat", {"question": "How many projects involve React developers?"})
check(
    "aggregation — count_projects_by_skill",
    s, b,
    success=True,
    intent="aggregation",
    message=lambda v: isinstance(v, str) and len(v) > 5,
    aggregation_type="count_projects_by_skill",
    count=lambda v: isinstance(v, int) and v >= 0,
)

s, b = _get("/rank/department")
check(
    "GET /rank/department",
    s, b,
    success=True,
    message=lambda v: isinstance(v, str) and len(v) > 5,
    dimension="department",
    rankings=lambda v: isinstance(v, list) and len(v) > 0,
)

s, b = _get("/rank/department", {"limit": 3})
check(
    "GET /rank/department?limit=3",
    s, b,
    success=True,
    rankings=lambda v: isinstance(v, list) and len(v) <= 3,
)

s, b = _get("/rank/skill")
check(
    "GET /rank/skill",
    s, b,
    success=True,
    dimension="skill",
    rankings=lambda v: isinstance(v, list) and len(v) > 0,
)

s, b = _get("/rank/unknown_dimension")
check("GET /rank/unknown_dimension ->422", s, b, expect_status=422)


# ---------------------------------------------------------------------------
# Graph traversal
# ---------------------------------------------------------------------------
section("Graph traversal")

s, b = _get("/chat", {"question": "Who are Chandana J's coworkers on the same project?"})
check(
    "graph_traversal — coworkers_project",
    s, b,
    success=True,
    intent="graph_traversal",
    message=lambda v: isinstance(v, str) and len(v) > 5,
    traversal_type="coworkers_project",
    employee="Chandana J",
    count=lambda v: isinstance(v, int) and v >= 0,
)

s, b = _get("/chat", {"question": "Who has the same manager as Chandana J?"})
check(
    "graph_traversal — same_manager",
    s, b,
    success=True,
    intent="graph_traversal",
    message=lambda v: isinstance(v, str) and len(v) > 5,
    traversal_type="same_manager",
    count=lambda v: isinstance(v, int) and v >= 0,
)

s, b = _get("/chat", {"question": "Who shares skills with Chandana J?"})
check(
    "graph_traversal — shared_skills",
    s, b,
    success=True,
    intent="graph_traversal",
    message=lambda v: isinstance(v, str) and len(v) > 5,
    traversal_type="shared_skills",
    count=lambda v: isinstance(v, int) and v >= 0,
)


# ---------------------------------------------------------------------------
# Direct lookup endpoints (backward compat)
# ---------------------------------------------------------------------------
section("Direct lookup endpoints (backward compat)")

s, b = _get("/department/AiB & Automation")
check(
    "GET /department/AiB & Automation",
    s, b,
    employees=lambda v: isinstance(v, list),
)

s, b = _get("/skill/React")
check(
    "GET /skill/React",
    s, b,
    employees=lambda v: isinstance(v, list),
)

s, b = _get("/project/Bench")
check(
    "GET /project/Bench",
    s, b,
    employees=lambda v: isinstance(v, list),
)


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------
section("Edge cases")

s, b = _get("/chat", {"question": "?"})
check("question too short ->422", s, b, expect_status=422)

s, b = _get("/chat", {"question": "Who is xyz_nonexistent_employee_abc?"})
check_no_500("profile of nonexistent employee — no 500", s, b)

s, b = _get("/rank/department", {"limit": 0})
check("GET /rank/department?limit=0 ->422", s, b, expect_status=422)


# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------
total = PASS + FAIL
print(f"\n{'='*60}")
print(f"  Results: {PASS}/{total} passed  |  {FAIL} failed")
print("=" * 60)
if ERRORS:
    print("\nFailed tests:")
    for e in ERRORS:
        print(f"  {e}")

sys.exit(0 if FAIL == 0 else 1)
