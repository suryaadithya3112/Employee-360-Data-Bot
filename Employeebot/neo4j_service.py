import difflib
import logging
from typing import Optional, List, Tuple, Dict, Any

from neo4j import GraphDatabase
from neo4j.exceptions import Neo4jError
from fastapi import HTTPException

from config import settings

logger = logging.getLogger(__name__)

# Placeholder values found in Skill node properties that don't represent a real skill.
_SKILL_IGNORE_VALUES = {"na", "n/a", "null", "none", "-"}


def _clean_skill_tokens(raw_values: List[Optional[str]]) -> List[str]:
    """
    Split comma-separated Skill-node property strings (e.g. "Python, SQL, React")
    into individual skill tokens: trim whitespace, drop empty/placeholder values
    (NA, N/A, NULL, None, "-"), and dedupe case-insensitively (first-seen casing wins).
    """
    seen = set()
    cleaned: List[str] = []
    for raw in raw_values:
        if raw is None:
            continue
        for token in raw.split(","):
            token = token.strip()
            if not token or token.lower() in _SKILL_IGNORE_VALUES:
                continue
            key = token.lower()
            if key in seen:
                continue
            seen.add(key)
            cleaned.append(token)
    return cleaned


# ---------------------------------------------------------------------------
# Generic filter engine configuration
# ---------------------------------------------------------------------------

# Each entry maps a filter key (as the LLM produces it) to the Neo4j relationship,
# node label, property name, node alias used in generated Cypher, and match strategy.
# Adding a new filterable dimension requires only a new entry here — no other code change.
_FILTER_CONFIG: dict = {
    "department": {
        "alias": "d",
        "relationship": "WORKS_IN",
        "node_label": "Department",
        "property": "Department",
        "match_type": "exact",          # exact case-insensitive match
    },
    "manager": {
        "alias": "mgr",
        "relationship": "REPORTS_TO",
        "node_label": "Manager",
        "property": "Reporting To",
        "match_type": "exact",
    },
    "skill": {
        "alias": "s",
        "relationship": "HAS_SKILL",
        "node_label": "Skill",
        # A Skill node carries three distinct properties — a match on ANY of them
        # counts (e.g. "React" found in Secondary Skill must still match).
        "properties": ["Primary Skill", "Secondary Skill", "Trained Skill"],
        "match_type": "contains_any",   # case-insensitive CONTAINS across all properties
    },
    "project": {
        "alias": "p",
        "relationship": "WORKS_ON",
        "node_label": "CurrentProject",
        "property": "Current Project",
        "match_type": "exact",
    },
    "previous_project": {
        "alias": "pp",
        "relationship": "WORKED_ON",
        "node_label": "PreviousProject",
        "property": "Project Name",
        "match_type": "exact",
    },
    "role": {
        # Job Title lives directly on the Employee node — no Role node/relationship exists.
        "alias": "e",
        "relationship": None,
        "node_label": None,
        "property": "Job Title",
        "match_type": "contains",       # partial match — "Engineer" finds "Senior Engineer"
    },
    "location": {
        "alias": "l",
        "relationship": "LOCATED_IN",
        "node_label": "Location",
        "property": "Location",
        "match_type": "exact",
    },
}

# Numeric threshold filters on Employee.`Total Experience` — handled separately from
# _FILTER_CONFIG because they need a comparison operator, not exact/contains string
# matching, and the property lives directly on `e` (no relationship hop).
_NUMERIC_FILTER_CONFIG = {
    "min_experience": ">",   # "more than N years experience"
    "max_experience": "<",   # "less than N years experience"
}

# Phase 2 — relationship-COUNT and allocation filters ("more than one project",
# "multiple skills", "no current project", "allocation greater than 50%").
# These can't be expressed as a plain Cypher WHERE on a single matched node like
# _FILTER_CONFIG/_NUMERIC_FILTER_CONFIG: project/skill counts require deduplicating
# across possibly-multiple relationships (and, for skills, splitting comma-joined
# Skill-node properties — see _clean_skill_tokens), and allocation is a per-project
# WORKS_ON-relationship property stored as a string ("75%"), not a number. So instead
# of extending the Cypher filter engine, these are applied in Python against
# get_employee_profiles_batch() — the same, already-correct source of truth used
# everywhere else (profiles, attribute_search, employee_relationship) for skills/
# projects/allocation — after the *other* filters have narrowed the candidate set via
# the normal Cypher path. See search_employees_with_ids()/count_employees().
_RELATIONSHIP_COUNT_FILTER_KEYS = {
    "min_project_count", "max_project_count", "ne_project_count",
    "min_skill_count", "max_skill_count", "ne_skill_count",
    "min_allocation", "max_allocation", "ne_allocation",
}


def _parse_percent(value) -> Optional[float]:
    """Parse an Allocation % value ('75%', '75', 75) into a float. None if unparseable."""
    if value is None:
        return None
    try:
        return float(str(value).strip().rstrip("%"))
    except ValueError:
        return None


def _passes_relationship_count_filters(profile: Dict[str, Any], count_filters: dict) -> bool:
    """
    True if one employee profile (from get_employee_profiles_batch) satisfies every
    min_/max_/ne_ project_count, skill_count, and allocation filter present.

    Allocation is summed across the employee's current projects — the single number
    that best represents their overall current workload — then compared against the
    threshold(s). project_count/skill_count use the profile's already-deduplicated
    `projects`/`skills` lists (max_project_count: 0 naturally covers "no current
    project" / "not assigned to any project" since an employee with none has an
    empty `projects` list).
    """
    project_count = len(profile.get("projects") or [])
    skill_count = len(profile.get("skills") or [])
    allocation_values = [
        _parse_percent(d.get("allocation_pct"))
        for d in (profile.get("project_details") or [])
    ]
    total_allocation = sum(v for v in allocation_values if v is not None)

    checks = (
        ("min_project_count", project_count, lambda v, t: v >= t),
        ("max_project_count", project_count, lambda v, t: v <= t),
        ("ne_project_count", project_count, lambda v, t: v != t),
        ("min_skill_count", skill_count, lambda v, t: v >= t),
        ("max_skill_count", skill_count, lambda v, t: v <= t),
        ("ne_skill_count", skill_count, lambda v, t: v != t),
        ("min_allocation", total_allocation, lambda v, t: v >= t),
        ("max_allocation", total_allocation, lambda v, t: v <= t),
        ("ne_allocation", total_allocation, lambda v, t: v != t),
    )
    for key, actual, cmp in checks:
        if key in count_filters and not cmp(actual, count_filters[key]):
            return False
    return True


class Neo4jService:
    """Handles all Neo4j Aura database operations for the Employee Information Bot."""

    def __init__(self) -> None:
        """Establish and verify a driver connection to Neo4j Aura."""
        try:
            self.driver = GraphDatabase.driver(
                settings.neo4j_uri,
                auth=(settings.neo4j_username, settings.neo4j_password),
            )
            self.driver.verify_connectivity()
            logger.info("Connected to Neo4j successfully")
        except Exception as e:
            logger.critical("Failed to connect to Neo4j: %s", e)
            raise

    # -----------------------------------------------------------------------
    # Name resolution — partial / fuzzy employee name matching
    # -----------------------------------------------------------------------

    def _get_all_employee_names(self) -> List[str]:
        """Fetch all canonical Full Name values from the Employee graph."""
        try:
            with self.driver.session() as session:
                result = session.run(
                    "MATCH (e:Employee) RETURN e.`Full Name` AS name ORDER BY name"
                )
                return [r["name"] for r in result if r["name"]]
        except Neo4jError as e:
            logger.error("Neo4j error in _get_all_employee_names: %s", e)
            return []

    def resolve_employee_name(self, query: str) -> Optional[str]:
        """
        Resolve a partial or misspelled employee name to the canonical Full Name.

        Resolution order:
        1. Exact case-insensitive match  (fastest — always tried first)
        2. CONTAINS partial match         (handles first-name-only, abbreviated names like 'P Siva')
           - If exactly one result → return it
           - If multiple results → prefer the one where query matches a complete word token;
             if still ambiguous → fall through to fuzzy
        3. Per-token fuzzy match (difflib ≥ 0.82 on individual word tokens)
           Handles genuine spelling mistakes like 'chandna' → 'Chandana J'.

        Returns None when no confident match is found.
        """
        query = query.strip()
        if not query:
            return None

        query_lower = query.lower()

        # 1. Exact case-insensitive match
        try:
            with self.driver.session() as session:
                record = session.run(
                    "MATCH (e:Employee) WHERE toLower(e.`Full Name`) = toLower($name) "
                    "RETURN e.`Full Name` AS name LIMIT 1",
                    name=query,
                ).single()
                if record:
                    return record["name"]
        except Neo4jError:
            pass

        # 2. CONTAINS partial match
        try:
            with self.driver.session() as session:
                rows = list(session.run(
                    "MATCH (e:Employee) WHERE toLower(e.`Full Name`) CONTAINS toLower($name) "
                    "RETURN e.`Full Name` AS name ORDER BY e.`Full Name`",
                    name=query,
                ))
                matches = [r["name"] for r in rows if r["name"]]
                if len(matches) == 1:
                    return matches[0]
                if len(matches) > 1:
                    # Prefer where query is an exact word token inside the full name
                    word_exact = [
                        m for m in matches
                        if query_lower in [w.lower() for w in m.split()]
                    ]
                    if len(word_exact) == 1:
                        return word_exact[0]
                    logger.debug("Ambiguous CONTAINS match for %r: %s — falling through to fuzzy", query, matches)
        except Neo4jError:
            pass

        # 3. Per-token fuzzy match for spelling mistakes
        all_names = self._get_all_employee_names()
        if not all_names:
            return None

        best_score = 0.0
        best_name: Optional[str] = None
        for name in all_names:
            for token in name.split():
                score = difflib.SequenceMatcher(None, query_lower, token.lower()).ratio()
                if score > best_score:
                    best_score = score
                    best_name = name

        if best_score >= 0.82:
            logger.debug("Fuzzy-matched %r → %r (score=%.2f)", query, best_name, best_score)
            return best_name

        return None

    def get_all_departments(self) -> List[str]:
        """Fetch all canonical department names from the graph."""
        try:
            with self.driver.session() as session:
                result = session.run(
                    "MATCH (d:Department) RETURN d.Department AS name ORDER BY name"
                )
                return [r["name"] for r in result if r["name"]]
        except Neo4jError as e:
            logger.error("Neo4j error in get_all_departments: %s", e)
            return []

    def get_all_locations(self) -> List[str]:
        """Fetch all canonical location names from the graph."""
        try:
            with self.driver.session() as session:
                result = session.run(
                    "MATCH (l:Location) RETURN l.Location AS name ORDER BY name"
                )
                return [r["name"] for r in result if r["name"]]
        except Neo4jError as e:
            logger.error("Neo4j error in get_all_locations: %s", e)
            return []

    def get_all_managers(self) -> List[str]:
        """Fetch all canonical manager names from the graph."""
        try:
            with self.driver.session() as session:
                result = session.run(
                    "MATCH (m:Manager) RETURN m.`Reporting To` AS name ORDER BY name"
                )
                return [r["name"] for r in result if r["name"]]
        except Neo4jError as e:
            logger.error("Neo4j error in get_all_managers: %s", e)
            return []

    def get_all_roles(self) -> List[str]:
        """Fetch all canonical job-title (role) values from the Employee graph."""
        try:
            with self.driver.session() as session:
                result = session.run(
                    "MATCH (e:Employee) WHERE e.`Job Title` IS NOT NULL "
                    "RETURN DISTINCT e.`Job Title` AS name ORDER BY name"
                )
                return [r["name"] for r in result if r["name"]]
        except Neo4jError as e:
            logger.error("Neo4j error in get_all_roles: %s", e)
            return []

    def get_all_projects(self) -> List[str]:
        """Fetch all canonical current-project names from the graph."""
        try:
            with self.driver.session() as session:
                result = session.run(
                    "MATCH (p:CurrentProject) WHERE p.`Current Project` IS NOT NULL "
                    "RETURN DISTINCT p.`Current Project` AS name ORDER BY name"
                )
                return [r["name"] for r in result if r["name"]]
        except Neo4jError as e:
            logger.error("Neo4j error in get_all_projects: %s", e)
            return []

    # -----------------------------------------------------------------------
    # Generic filter engine — core private method
    # -----------------------------------------------------------------------

    def _build_filter_clauses(self, filters: dict) -> Tuple[List[str], List[str], dict]:
        """
        Translate an arbitrary filter dict into (match_clauses, where_conditions, params).

        Shared by _build_search_query and any other query builder that needs the same
        dimension-filtering logic (e.g. experience ranking) without duplicating it.

        Phase 2 — two orthogonal extensions on top of the Phase 1 exact/contains
        matching, composable with each other and with every other filter (AND):

          - A list value ("OR within one dimension"), e.g.
            {{"location": ["Hyderabad", "Bangalore"]}} -> LOCATED_IN Hyderabad OR Bangalore.
            "Who knows React or Angular?" belongs to skill_comparison (skills_or) —
            this is for a single non-skill dimension having multiple acceptable values.
          - A "not_" key prefix ("NOT for one dimension"), e.g. {{"not_location": "Hyderabad"}}
            -> employee has a Location relationship but it isn't Hyderabad. Composes with
            a list value too: {{"not_skill": ["Java", "C++"]}} excludes anyone who knows
            EITHER (De Morgan: NOT(A OR B) = NOT A AND NOT B, i.e. knows neither).
        """
        match_clauses: List[str] = []
        where_conditions: List[str] = []
        params: dict = {}

        filters = dict(filters)  # local copy — never mutate the caller's filters dict

        # Manager is always employee-level (REPORTS_TO -> Manager.`Reporting To`).
        # CurrentProject.`Reporting Manager` has been removed from the graph schema.

        for filter_key, filter_value in filters.items():
            if filter_key in _NUMERIC_FILTER_CONFIG:
                operator = _NUMERIC_FILTER_CONFIG[filter_key]
                param_key = f"param_{filter_key}"
                try:
                    params[param_key] = float(filter_value)
                except (TypeError, ValueError):
                    logger.warning("Non-numeric value for %r: %r — skipped", filter_key, filter_value)
                    continue
                where_conditions.append(f"e.`Total Experience` {operator} ${param_key}")
                continue

            negate = filter_key.startswith("not_")
            base_key = filter_key[4:] if negate else filter_key

            cfg = _FILTER_CONFIG.get(base_key)
            if cfg is None:
                logger.warning("Unknown filter key %r — skipped", filter_key)
                continue

            alias = cfg["alias"]
            rel = cfg["relationship"]
            node = cfg["node_label"]
            param_key = f"param_{filter_key}"
            values = filter_value if isinstance(filter_value, list) else [filter_value]
            if not values:
                logger.warning("Empty value list for %r — skipped", filter_key)
                continue

            # Some filters (e.g. role) live directly on the Employee node — no hop needed.
            if rel:
                match_clauses.append(f"MATCH (e)-[:{rel}]->({alias}:{node})")

            or_conds: List[str] = []
            for i, value in enumerate(values):
                vkey = f"{param_key}_{i}"
                params[vkey] = value
                if cfg["match_type"] == "contains_any":
                    or_conds.extend(
                        f"toLower({alias}.`{prop}`) CONTAINS toLower(${vkey})"
                        for prop in cfg["properties"]
                    )
                elif cfg["match_type"] == "contains":
                    or_conds.append(f"toLower({alias}.`{cfg['property']}`) CONTAINS toLower(${vkey})")
                else:
                    or_conds.append(f"toLower({alias}.`{cfg['property']}`) = toLower(${vkey})")

            condition = or_conds[0] if len(or_conds) == 1 else "(" + " OR ".join(or_conds) + ")"
            if negate:
                condition = f"NOT {condition}"
            where_conditions.append(condition)

        return match_clauses, where_conditions, params

    def _build_search_query(
        self,
        filters: dict,
        count_only: bool = False,
    ) -> Tuple[str, dict]:
        """
        Dynamically build a parameterized Cypher query from an arbitrary filter dict.

        Each filter adds one MATCH clause (inner join — employee must satisfy ALL filters)
        and one WHERE condition. The result set is always DISTINCT.

        count_only=False  →  RETURN DISTINCT e.`Full Name` AS employee, e.`Employee Number` AS employee_id
                             ORDER BY employee
        count_only=True   →  RETURN COUNT(DISTINCT e) AS count

        Supports 1-hop through N-hop queries with zero code duplication.

        `employee_id` (Neo4j `Employee Number`) is always included alongside the name so
        callers that batch-enrich these rows (get_employee_profiles_batch, etc.) can match
        on a real unique identity instead of re-matching by name — two employees who happen
        to share a Full Name would otherwise both come back for a single name lookup.

        Example for filters={"department": "AiB & Automation", "skill": "React"}:

            MATCH (e:Employee)
            MATCH (e)-[:WORKS_IN]->(d:Department)
            MATCH (e)-[:HAS_SKILL]->(s:Skill)
            WHERE toLower(d.`Department`) = toLower($param_department)
              AND toLower(s.`Primary Skill`) CONTAINS toLower($param_skill)
            RETURN DISTINCT e.`Full Name` AS employee, e.`Employee Number` AS employee_id
            ORDER BY employee
        """
        if not filters:
            raise ValueError("filters dict must not be empty")

        match_clauses = ["MATCH (e:Employee)"]
        extra_matches, where_conditions, params = self._build_filter_clauses(filters)
        match_clauses.extend(extra_matches)

        if not where_conditions:
            raise ValueError(
                f"No recognised filter keys in {list(filters.keys())}. "
                f"Supported: {list(_FILTER_CONFIG.keys())}"
            )

        cypher = "\n".join(match_clauses)
        cypher += "\nWHERE " + "\n  AND ".join(where_conditions)

        if count_only:
            cypher += "\nRETURN COUNT(DISTINCT e) AS count"
        else:
            cypher += (
                "\nRETURN DISTINCT e.`Full Name` AS employee, e.`Employee Number` AS employee_id"
                "\nORDER BY employee"
            )

        logger.debug(
            "Generated Cypher (%d-hop):\n%s\nParams: %s",
            len(where_conditions),
            cypher,
            {k: v for k, v in params.items()},
        )

        return cypher, params

    # -----------------------------------------------------------------------
    # Generic public methods (new)
    # -----------------------------------------------------------------------

    def search_employees(self, filters: dict) -> List[str]:
        """
        Return all employee names matching every filter in the dict (AND semantics).

        Supports any combination of: department, manager, skill, project, role, location.
        Single-hop and multi-hop queries use exactly the same code path.

        Examples:
            {"department": "AiB & Automation"}
            {"department": "AiB & Automation", "skill": "React"}
            {"department": "AiB & Automation", "skill": "React", "project": "Bench"}
            {"skill": "React", "location": "Hyderabad", "manager": "Anil Kumar Reddy Aduri"}
        """
        return [row["employee"] for row in self.search_employees_with_ids(filters)]

    def get_all_employees_with_ids(self) -> List[Dict[str, str]]:
        """All employees, name + employee_id, no filtering — the unfiltered candidate
        set for relationship-count-only searches (e.g. 'employees with no current
        project', no other filter given)."""
        try:
            with self.driver.session() as session:
                result = session.run(
                    "MATCH (e:Employee) "
                    "RETURN e.`Full Name` AS employee, e.`Employee Number` AS employee_id "
                    "ORDER BY employee"
                )
                return [
                    {"employee": r["employee"], "employee_id": r["employee_id"]}
                    for r in result
                ]
        except Neo4jError as e:
            logger.error("Neo4j error in get_all_employees_with_ids: %s", e)
            raise HTTPException(status_code=503, detail="Database query failed")

    def search_employees_with_ids(self, filters: dict) -> List[Dict[str, str]]:
        """
        Same matching semantics as search_employees(), but each row carries
        employee_id (Neo4j `Employee Number`) alongside the name.

        Callers that batch-enrich these results (e.g. get_employee_profiles_batch)
        should match on employee_id, not name — re-matching by name string would
        wrongly conflate or duplicate-fetch any two employees who share a Full Name.

        Transparently supports Phase 2 relationship-count/allocation filters
        (min/max/ne_project_count, min/max/ne_skill_count, min/max/ne_allocation) by
        splitting them out, running the remaining filters (if any) through the normal
        Cypher path, and applying the count filters in Python — see
        _passes_relationship_count_filters(). Callers never need to know which path
        ran; a filters dict with none of these keys behaves exactly as before.

        A completely empty filters dict means "all employees" (Phase 2's explicit
        "all_employees" flag on employee_search/count_query — see query_router.py) and
        returns get_all_employees_with_ids() directly; _build_search_query() requires
        at least one filter and would otherwise raise.
        """
        if not filters:
            return self.get_all_employees_with_ids()

        base_filters = {k: v for k, v in filters.items() if k not in _RELATIONSHIP_COUNT_FILTER_KEYS}
        count_filters = {k: v for k, v in filters.items() if k in _RELATIONSHIP_COUNT_FILTER_KEYS}

        if not count_filters:
            try:
                cypher, params = self._build_search_query(filters, count_only=False)
                with self.driver.session() as session:
                    result = session.run(cypher, **params)
                    return [
                        {"employee": record["employee"], "employee_id": record["employee_id"]}
                        for record in result
                    ]
            except Neo4jError as e:
                logger.error("Neo4j error in search_employees_with_ids: %s", e)
                raise HTTPException(status_code=503, detail="Database query failed")

        rows = self.search_employees_with_ids(base_filters) if base_filters else self.get_all_employees_with_ids()
        if not rows:
            return []
        profiles = self.get_employee_profiles_batch([r["employee_id"] for r in rows])
        return [
            {"employee": p["employee"], "employee_id": p["employee_id"]}
            for p in profiles
            if _passes_relationship_count_filters(p, count_filters)
        ]

    def count_employees(self, filters: dict) -> int:
        """
        Return the count of employees matching every filter in the dict.

        Reuses _build_search_query with count_only=True when no Phase 2 relationship-
        count/allocation filter is present — no duplicated logic. Otherwise (or for a
        completely empty "all_employees" filters dict) delegates to
        search_employees_with_ids() (which already handles both of those paths) and
        counts the rows.
        """
        if not filters or any(k in _RELATIONSHIP_COUNT_FILTER_KEYS for k in filters):
            return len(self.search_employees_with_ids(filters))
        try:
            cypher, params = self._build_search_query(filters, count_only=True)
            with self.driver.session() as session:
                result = session.run(cypher, **params)
                record = result.single()
                return record["count"] if record else 0
        except Neo4jError as e:
            logger.error("Neo4j error in count_employees: %s", e)
            raise HTTPException(status_code=503, detail="Database query failed")

    def get_employee_manager_for_project(
        self,
        employee_name: str,
        project_name: str,
    ) -> Optional[dict]:
        """
        Return the manager for one employee via REPORTS_TO.
        The project_name parameter is accepted for backward compatibility but ignored —
        CurrentProject.`Reporting Manager` has been removed from the graph schema.
        Manager is now always employee-level only.
        """
        try:
            with self.driver.session() as session:
                result = session.run(
                    """
                    MATCH (e:Employee)-[:REPORTS_TO]->(m:Manager)
                    WHERE toLower(e.`Full Name`) = toLower($employee_name)
                    RETURN e.`Full Name` AS employee, m.`Reporting To` AS manager
                    """,
                    employee_name=employee_name,
                )
                record = result.single()
                if not record:
                    return None
                return {
                    "employee": record["employee"],
                    "relationship": "manager",
                    "value": record["manager"],
                }
        except Neo4jError as e:
            logger.error("Neo4j error in get_employee_manager_for_project: %s", e)
            raise HTTPException(status_code=503, detail="Database query failed")

    def get_employee_relationship(
        self,
        employee_name: str,
        relationship: str,
        project_name: Optional[str] = None,
    ) -> Optional[dict]:
        """
        Return a specific attribute of one employee.

        Reuses get_employee_context (single DB round-trip) and extracts the
        requested field. Returns None if the employee does not exist.

        relationship must be one of:
            manager, department, skill, project, location, role, work_email,
            total_experience, internal_experience, experience (= both),
            previous_projects, project_role, project_pm, allocation

        project_name: accepted for backward compatibility but ignored for relationship="manager"
        since CurrentProject.`Reporting Manager` has been removed. Manager is always resolved
        via REPORTS_TO -> Manager.`Reporting To`. REQUIRED for relationship="project_role"
        (identifies which PreviousProject node to read the Role property from).
        """
        if relationship == "manager" and project_name:
            return self.get_employee_manager_for_project(employee_name, project_name)

        if relationship == "project_role":
            return self._get_employee_project_role(employee_name, project_name)

        if relationship == "previous_projects":
            rows = self.get_employees_previous_projects_batch([employee_name])
            if not rows:
                return None
            return {
                "employee": rows[0]["employee"],
                "relationship": relationship,
                "value": rows[0]["previous_projects"],
                "previous_project_details": rows[0]["previous_project_details"],
            }

        if relationship == "client":
            rows = self.get_employees_previous_projects_batch([employee_name])
            if not rows:
                return None
            clients = [
                d["client"] for d in rows[0]["previous_project_details"]
                if d.get("client")
            ]
            return {
                "employee": rows[0]["employee"],
                "relationship": relationship,
                "value": clients,
            }

        if relationship == "project":
            data = self.get_employee_current_projects(employee_name)
            if not data:
                return None
            project_names = [p["current_project"] for p in data["projects"]]
            return {
                "employee": data["employee"],
                "employee_id": data["employee_id"],
                "relationship": relationship,
                "value": project_names,
                "current_projects": data["projects"],
            }

        if relationship == "project_pm":
            data = self.get_employee_pm_projects(employee_name)
            if not data:
                return None
            return {
                "employee": data["employee"],
                "employee_id": data.get("employee_id"),
                "relationship": relationship,
                "value": data["projects"],
                "projects": data["projects"],
            }

        if relationship == "allocation":
            data = self.get_employee_allocation_projects(employee_name)
            if not data:
                return None
            return {
                "employee": data["employee"],
                "employee_id": data.get("employee_id"),
                "relationship": relationship,
                "value": data["projects"],
                "projects": data["projects"],
            }

        data = self.get_employee_context(employee_name)
        if not data:
            return None

        if relationship == "experience":
            value = {
                "total_experience": data.get("total_experience"),
                "internal_experience": data.get("internal_experience"),
            }
            return {"employee": data["employee"], "relationship": relationship, "value": value}

        field_map = {
            "manager": "manager",
            "department": "department",
            "skill": "skills",      # returns list
            "project": "project",
            "location": "location",
            "role": "role",
            "total_experience": "total_experience",
            "internal_experience": "internal_experience",
            "project_number": "project_number",
            # get_employee_context already applies the "Work Email, else Email"
            # fallback into this single "work_email" field — see get_employee_context.
            "work_email": "work_email",
        }

        field = field_map.get(relationship)
        if field is None:
            return None

        return {
            "employee": data["employee"],
            "relationship": relationship,
            "value": data.get(field),
        }

    def _get_employee_project_role(
        self, employee_name: str, project_name: Optional[str]
    ) -> Optional[dict]:
        """
        Return the Role an employee played on ONE SPECIFIC PreviousProject node
        (e.g. "Developer", "Technical Lead", "QA", "Business Analyst").

        This is deliberately NOT Employee.`Job Title` (see relationship="role") — the two
        live on different node types and must never be substituted for one another. Matches
        the named project case-insensitively first, then falls back to a fuzzy match (typo
        tolerance) against the employee's own previous project names only. Returns a dict
        with "project_matched": False (never a silent Job-Title fallback) when the employee
        exists but no previous project of theirs matches the given name.
        """
        rows = self.get_employees_previous_projects_batch([employee_name])
        if not rows:
            return None

        employee = rows[0]["employee"]
        details = rows[0]["previous_project_details"]
        available_projects = [d["project_name"] for d in details if d.get("project_name")]

        if not project_name or not project_name.strip():
            return {
                "employee": employee,
                "relationship": "project_role",
                "value": None,
                "project_matched": False,
                "project_name": None,
                "available_projects": available_projects,
            }

        target = project_name.strip().lower()
        match = next(
            (d for d in details if (d.get("project_name") or "").lower() == target), None
        )
        if match is None:
            best, best_score = None, 0.0
            for d in details:
                score = difflib.SequenceMatcher(None, target, (d.get("project_name") or "").lower()).ratio()
                if score > best_score:
                    best_score, best = score, d
            if best is not None and best_score >= 0.72:
                match = best

        if match is None:
            return {
                "employee": employee,
                "relationship": "project_role",
                "value": None,
                "project_matched": False,
                "project_name": project_name,
                "available_projects": available_projects,
            }

        return {
            "employee": employee,
            "relationship": "project_role",
            "value": match.get("role"),
            "project_matched": True,
            "project_name": match.get("project_name"),
        }

    # -----------------------------------------------------------------------
    # Single-entity lookup methods (existing — unchanged)
    # -----------------------------------------------------------------------

    def get_employee_context(self, employee_name: str) -> Optional[dict]:
        """Fetch the full structured profile for a single employee by name."""
        try:
            with self.driver.session() as session:
                result = session.run(
                    """
                    MATCH (e:Employee)
                    WHERE toLower(e.`Full Name`) = toLower($employee_name)

                    OPTIONAL MATCH (e)-[:WORKS_IN]->(d:Department)
                    OPTIONAL MATCH (e)-[:REPORTS_TO]->(m:Manager)
                    OPTIONAL MATCH (e)-[r:WORKS_ON]->(p:CurrentProject)
                    OPTIONAL MATCH (e)-[:HAS_SKILL]->(s:Skill)
                    OPTIONAL MATCH (e)-[:LOCATED_IN]->(l:Location)

                    RETURN
                        e.`Full Name`              AS employee,
                        e.`Employee Number`        AS employee_id,
                        d.Department               AS department,
                        m.`Reporting To`           AS manager,
                        e.`Job Title`              AS role,
                        l.`Location`               AS location,
                        p.`Current Project`        AS project,
                        p.`Project Number`         AS project_number,
                        r.`Allocation %`           AS project_allocation,
                        r.PM                       AS project_pm,
                        e.`Total Experience`       AS total_experience,
                        e.`Internal Experience`    AS internal_experience,
                        e.`Work Email`              AS work_email,
                        e.`Email`                   AS email,
                        collect(s.`Primary Skill`)   AS primary_skills,
                        collect(s.`Secondary Skill`) AS secondary_skills,
                        collect(s.`Trained Skill`)   AS trained_skills
                    """,
                    employee_name=employee_name,
                )

                record = result.single()
                if not record:
                    return None

                skills = _clean_skill_tokens(
                    record["primary_skills"] + record["secondary_skills"] + record["trained_skills"]
                )
                return {
                    "employee": record["employee"],
                    "employee_id": record["employee_id"],
                    "department": record["department"],
                    "manager": record["manager"],
                    "role": record["role"],
                    "location": record["location"],
                    "project": record["project"],
                    "project_number": record["project_number"],
                    "project_allocation": record["project_allocation"],
                    "project_pm": record["project_pm"],
                    "total_experience": record["total_experience"],
                    "internal_experience": record["internal_experience"],
                    "work_email": record["work_email"] or record["email"],
                    "skills": skills,
                }

        except Neo4jError as e:
            logger.error("Neo4j error in get_employee_context: %s", e)
            raise HTTPException(status_code=503, detail="Database query failed")

    def get_context_text(self, employee_name: str) -> Optional[str]:
        """Return a plain-text summary of an employee's profile for use as LLM context."""
        employee = self.get_employee_context(employee_name)
        if not employee:
            return None

        lines = [
            f"Employee: {employee['employee']}",
            f"Employee ID: {employee['employee_id']}",
            f"Department: {employee['department']}",
            f"Manager: {employee['manager']}",
            f"Role: {employee['role']}",
            f"Location: {employee['location']}",
            f"Project: {employee['project'] or 'None'}",
        ]
        if employee.get("project_number"):
            lines.append(f"Project Number: {employee['project_number']}")
        if employee.get("project_allocation") is not None:
            lines.append(f"Allocation: {employee['project_allocation']}%")
        if employee.get("project_pm"):
            lines.append(f"Project PM: {employee['project_pm']}")
        lines += [
            f"Total Experience: {employee['total_experience']} years",
            f"Internal Experience: {employee['internal_experience']} years",
            f"Skills: {', '.join(employee['skills']) if employee['skills'] else 'None'}",
            f"Work Email: {employee['work_email'] if employee.get('work_email') else 'Not available'}",
        ]
        return "\n".join(lines)

    def get_employees_by_department(self, department_name: str) -> List[str]:
        """Return all employee names in the given department, sorted alphabetically."""
        try:
            with self.driver.session() as session:
                result = session.run(
                    """
                    MATCH (e:Employee)-[:WORKS_IN]->(d:Department)
                    WHERE toLower(d.Department) = toLower($department_name)
                    RETURN e.`Full Name` AS employee
                    ORDER BY employee
                    """,
                    department_name=department_name,
                )
                return [record["employee"] for record in result]

        except Neo4jError as e:
            logger.error("Neo4j error in get_employees_by_department: %s", e)
            raise HTTPException(status_code=503, detail="Database query failed")

    def get_employees_by_manager(self, manager_name: str) -> List[str]:
        """Return all employee names who report to the given manager, sorted alphabetically."""
        try:
            with self.driver.session() as session:
                result = session.run(
                    """
                    MATCH (e:Employee)-[:REPORTS_TO]->(m:Manager)
                    WHERE toLower(m.`Reporting To`) = toLower($manager_name)
                    RETURN e.`Full Name` AS employee
                    ORDER BY employee
                    """,
                    manager_name=manager_name,
                )
                return [record["employee"] for record in result]

        except Neo4jError as e:
            logger.error("Neo4j error in get_employees_by_manager: %s", e)
            raise HTTPException(status_code=503, detail="Database query failed")

    def get_employees_by_skill(self, skill_name: str) -> List[str]:
        """Return all employee names who have the given skill (partial match), sorted alphabetically."""
        try:
            with self.driver.session() as session:
                result = session.run(
                    """
                    MATCH (e:Employee)-[:HAS_SKILL]->(s:Skill)
                    WHERE toLower(s.`Primary Skill`) CONTAINS toLower($skill_name)
                       OR toLower(s.`Secondary Skill`) CONTAINS toLower($skill_name)
                       OR toLower(s.`Trained Skill`) CONTAINS toLower($skill_name)
                    RETURN DISTINCT e.`Full Name` AS employee
                    ORDER BY employee
                    """,
                    skill_name=skill_name,
                )
                return [record["employee"] for record in result]

        except Neo4jError as e:
            logger.error("Neo4j error in get_employees_by_skill: %s", e)
            raise HTTPException(status_code=503, detail="Database query failed")

    def get_employees_by_skill_details(self, filters: dict) -> List[Dict[str, Any]]:
        """
        Return one summary card per employee matching a skill search (plus any
        optional department/manager/project/role/location filters in `filters`).

        Grouping is keyed on `e.Employee Number` (a real unique identity), not on
        `Full Name` — two employees who happen to share a name still get one card
        each. This is what `get_employee_profiles_batch` got wrong: it re-matches
        employees by name string, so two distinct nodes sharing a name produced
        two rows for what looked like "one" employee.

        Each card carries only employee_id/employee_name/role/department/location
        plus `matched_skill` (the actual skill token(s) that matched the search
        term) — never the employee's full skill list. Full skill lists remain the
        job of get_employee_context (used by employee profile lookups).
        """
        skill_name = filters.get("skill")
        if not skill_name:
            raise ValueError("filters must include 'skill'")

        # Same list-value normalization as get_employees_by_project_details() — a
        # caller may pass a list here (e.g. a cross-dimension "or" question), and
        # binding a Python list directly as a Cypher string parameter raises
        # neo4j.exceptions.CypherSyntaxError: "expected String but was List<String>".
        skill_names = skill_name if isinstance(skill_name, list) else [skill_name]

        other_filters = {k: v for k, v in filters.items() if k != "skill"}
        match_clauses = ["MATCH (e:Employee)-[:HAS_SKILL]->(s:Skill)"]
        params: dict = {}
        skill_or_conds = []
        for i, sname in enumerate(skill_names):
            skey = f"skill_name_{i}"
            skill_or_conds.append(
                f"(toLower(s.`Primary Skill`) CONTAINS toLower(${skey})"
                f" OR toLower(s.`Secondary Skill`) CONTAINS toLower(${skey})"
                f" OR toLower(s.`Trained Skill`) CONTAINS toLower(${skey}))"
            )
            params[skey] = sname
        where_conditions = ["(" + " OR ".join(skill_or_conds) + ")"]

        extra_matches, extra_where, extra_params = self._build_filter_clauses(other_filters)
        match_clauses.extend(extra_matches)
        where_conditions.extend(extra_where)
        params.update(extra_params)

        # WHERE must immediately follow the mandatory MATCH clauses above so it
        # filters the whole row set, not just whichever clause happens to sit
        # right before it. An OPTIONAL MATCH placed between a mandatory MATCH and
        # WHERE causes Cypher to bind the WHERE to that OPTIONAL MATCH instead —
        # it then only decides whether the optional pattern's variables get
        # nulled, never excludes a row — so the skill filter would silently stop
        # filtering anything and every employee would come back.
        cypher = "\n".join(match_clauses)
        cypher += "\nWHERE " + "\n  AND ".join(where_conditions)

        # Department/location are always shown on the card — add an OPTIONAL MATCH
        # (after WHERE, never before it) for whichever of the two wasn't already
        # pulled in as a mandatory filter above.
        optional_clauses = []
        if "department" not in other_filters:
            optional_clauses.append("OPTIONAL MATCH (e)-[:WORKS_IN]->(d:Department)")
        if "location" not in other_filters:
            optional_clauses.append("OPTIONAL MATCH (e)-[:LOCATED_IN]->(l:Location)")
        if optional_clauses:
            cypher += "\n" + "\n".join(optional_clauses)

        cypher += """
RETURN
    e.`Employee Number` AS employee_id,
    e.`Full Name`       AS employee_name,
    e.`Job Title`        AS role,
    d.Department         AS department,
    l.Location            AS location,
    collect(DISTINCT s.`Primary Skill`)   AS primary_skills,
    collect(DISTINCT s.`Secondary Skill`) AS secondary_skills,
    collect(DISTINCT s.`Trained Skill`)   AS trained_skills
ORDER BY employee_name
"""

        try:
            with self.driver.session() as session:
                result = session.run(cypher, **params)
                cards = []
                for record in result:
                    all_tokens = _clean_skill_tokens(
                        record["primary_skills"] + record["secondary_skills"] + record["trained_skills"]
                    )
                    matched = [
                        t for t in all_tokens
                        if any(sname.lower() in t.lower() for sname in skill_names)
                    ]
                    cards.append({
                        "employee_id": record["employee_id"],
                        "employee_name": record["employee_name"],
                        "role": record["role"],
                        "department": record["department"],
                        "location": record["location"],
                        "matched_skill": ", ".join(matched) if matched else ", ".join(skill_names),
                    })
                return cards
        except Neo4jError as e:
            logger.error("Neo4j error in get_employees_by_skill_details: %s", e)
            raise HTTPException(status_code=503, detail="Database query failed")

    def get_employees_by_project_details(self, filters: dict) -> List[Dict[str, Any]]:
        """
        Return one summary card per employee matching a project search (plus any
        optional department/manager/skill/role/location filters in `filters`).

        Mirrors get_employees_by_skill_details(): same slim shape (employee_id,
        employee_name, role, department), same employee_id-keyed grouping so an
        employee never appears twice, and the same WHERE-before-OPTIONAL-MATCH
        clause ordering so the filter actually restricts the row set.
        """
        project_name = filters.get("project")
        if not project_name:
            raise ValueError("filters must include 'project'")

        # A caller may pass a list here (e.g. a cross-dimension "or" question that also
        # produces a list-valued filter on another dimension) — normalize the same way
        # _build_filter_clauses() already does for every other filter, rather than
        # binding a Python list directly as a Cypher string parameter (which raises
        # neo4j.exceptions.CypherSyntaxError: "expected String but was List<String>").
        project_names = project_name if isinstance(project_name, list) else [project_name]

        other_filters = {k: v for k, v in filters.items() if k != "project"}

        # Manager filter now uses REPORTS_TO (CurrentProject.Reporting Manager removed).
        manager_name = other_filters.pop("manager", None)

        match_clauses = ["MATCH (e:Employee)-[r:WORKS_ON]->(p:CurrentProject)"]
        params: dict = {}
        project_or_conds = []
        for i, pname in enumerate(project_names):
            pkey = f"project_name_{i}"
            project_or_conds.append(f"toLower(p.`Current Project`) = toLower(${pkey})")
            params[pkey] = pname
        where_conditions = ["(" + " OR ".join(project_or_conds) + ")"]

        if manager_name is not None:
            match_clauses.append("MATCH (e)-[:REPORTS_TO]->(mgr_node:Manager)")
            where_conditions.append("toLower(mgr_node.`Reporting To`) = toLower($manager_name)")
            params["manager_name"] = manager_name

        extra_matches, extra_where, extra_params = self._build_filter_clauses(other_filters)
        match_clauses.extend(extra_matches)
        where_conditions.extend(extra_where)
        params.update(extra_params)

        cypher = "\n".join(match_clauses)
        cypher += "\nWHERE " + "\n  AND ".join(where_conditions)

        if "department" not in other_filters:
            cypher += "\nOPTIONAL MATCH (e)-[:WORKS_IN]->(d:Department)"

        cypher += """
RETURN DISTINCT
    e.`Employee Number`   AS employee_id,
    e.`Full Name`          AS employee_name,
    e.`Job Title`          AS role,
    d.Department           AS department,
    p.`Current Project`    AS current_project,
    p.`Project Number`     AS project_number,
    r.`Allocation %`       AS allocation_percentage,
    r.PM                   AS project_manager
ORDER BY employee_name
"""

        try:
            with self.driver.session() as session:
                result = session.run(cypher, **params)
                return [
                    {
                        "employee_id": record["employee_id"],
                        "employee_name": record["employee_name"],
                        "role": record["role"],
                        "department": record["department"],
                        "current_project": record["current_project"],
                        "project_number": record["project_number"],
                        "allocation_percentage": record["allocation_percentage"],
                        "project_manager": record["project_manager"],
                    }
                    for record in result
                ]
        except Neo4jError as e:
            logger.error("Neo4j error in get_employees_by_project_details: %s", e)
            raise HTTPException(status_code=503, detail="Database query failed")

    def get_employee_current_projects(self, employee_name: str) -> Optional[dict]:
        """
        Fetch ALL current project assignments for one employee.

        Uses collect() so every WORKS_ON → CurrentProject edge is returned,
        not just the first (unlike get_employee_context which uses result.single()).
        Returns None when the employee node is not found.
        """
        try:
            with self.driver.session() as session:
                result = session.run(
                    """
                    MATCH (e:Employee)
                    WHERE toLower(e.`Full Name`) = toLower($employee_name)
                    OPTIONAL MATCH (e)-[r:WORKS_ON]->(p:CurrentProject)
                    RETURN
                        e.`Full Name`        AS employee,
                        e.`Employee Number`  AS employee_id,
                        collect(CASE WHEN p IS NOT NULL THEN {
                            current_project:      p.`Current Project`,
                            project_number:       p.`Project Number`,
                            allocation_percentage: r.`Allocation %`,
                            project_manager:      r.PM
                        } END) AS projects
                    """,
                    employee_name=employee_name,
                )
                record = result.single()
                if not record or record["employee"] is None:
                    return None
                return {
                    "employee": record["employee"],
                    "employee_id": record["employee_id"],
                    "projects": [p for p in record["projects"] if p is not None],
                }
        except Neo4jError as e:
            logger.error("Neo4j error in get_employee_current_projects: %s", e)
            raise HTTPException(status_code=503, detail="Database query failed")

    def get_employee_pm_projects(self, employee_name: str) -> Optional[dict]:
        """
        Fetch ALL current projects with their PM for one employee.
        Returns None when the employee node is not found.
        """
        try:
            with self.driver.session() as session:
                result = session.run(
                    """
                    MATCH (e:Employee)
                    WHERE toLower(e.`Full Name`) = toLower($employee_name)
                    OPTIONAL MATCH (e)-[r:WORKS_ON]->(p:CurrentProject)
                    RETURN
                        e.`Full Name`        AS employee,
                        e.`Employee Number`  AS employee_id,
                        collect(CASE WHEN p IS NOT NULL THEN {
                            project_name:   p.`Current Project`,
                            project_number: p.`Project Number`,
                            pm:             r.PM
                        } END) AS projects
                    """,
                    employee_name=employee_name,
                )
                record = result.single()
                if not record or record["employee"] is None:
                    return None
                return {
                    "employee": record["employee"],
                    "employee_id": record["employee_id"],
                    "projects": [p for p in record["projects"] if p is not None],
                }
        except Neo4jError as e:
            logger.error("Neo4j error in get_employee_pm_projects: %s", e)
            raise HTTPException(status_code=503, detail="Database query failed")

    def get_employee_allocation_projects(self, employee_name: str) -> Optional[dict]:
        """
        Fetch ALL current projects with their Allocation % for one employee.
        Returns None when the employee node is not found.
        """
        try:
            with self.driver.session() as session:
                result = session.run(
                    """
                    MATCH (e:Employee)
                    WHERE toLower(e.`Full Name`) = toLower($employee_name)
                    OPTIONAL MATCH (e)-[r:WORKS_ON]->(p:CurrentProject)
                    RETURN
                        e.`Full Name`        AS employee,
                        e.`Employee Number`  AS employee_id,
                        collect(CASE WHEN p IS NOT NULL THEN {
                            project_name:   p.`Current Project`,
                            project_number: p.`Project Number`,
                            allocation:     r.`Allocation %`,
                            billable:       r.`Billable %`,
                            non_billable:   r.`Non-Billable %`,
                            pm:             r.PM
                        } END) AS projects
                    """,
                    employee_name=employee_name,
                )
                record = result.single()
                if not record or record["employee"] is None:
                    return None
                return {
                    "employee": record["employee"],
                    "employee_id": record["employee_id"],
                    "projects": [p for p in record["projects"] if p is not None],
                }
        except Neo4jError as e:
            logger.error("Neo4j error in get_employee_allocation_projects: %s", e)
            raise HTTPException(status_code=503, detail="Database query failed")

    def get_employees_by_project(self, project_name: str) -> List[str]:
        """Return all employee names working on the given project, sorted alphabetically."""
        try:
            with self.driver.session() as session:
                result = session.run(
                    """
                    MATCH (e:Employee)-[:WORKS_ON]->(p:CurrentProject)
                    WHERE toLower(p.`Current Project`) = toLower($project_name)
                    RETURN e.`Full Name` AS employee
                    ORDER BY employee
                    """,
                    project_name=project_name,
                )
                return [record["employee"] for record in result]

        except Neo4jError as e:
            logger.error("Neo4j error in get_employees_by_project: %s", e)
            raise HTTPException(status_code=503, detail="Database query failed")

    def get_employees_by_previous_project(self, previous_project_name: str) -> List[str]:
        """Return all employee names who previously worked on the given project, sorted alphabetically."""
        try:
            with self.driver.session() as session:
                result = session.run(
                    """
                    MATCH (e:Employee)-[:WORKED_ON]->(p:PreviousProject)
                    WHERE toLower(p.`Project Name`) = toLower($previous_project_name)
                    RETURN e.`Full Name` AS employee
                    ORDER BY employee
                    """,
                    previous_project_name=previous_project_name,
                )
                return [record["employee"] for record in result]

        except Neo4jError as e:
            logger.error("Neo4j error in get_employees_by_previous_project: %s", e)
            raise HTTPException(status_code=503, detail="Database query failed")

    def get_employee_summary_cards_by_ids(self, employee_ids: List[str]) -> List[Dict[str, Any]]:
        """
        Slim employee_id/employee_name/role/department cards for a batch of
        employee_ids — used for skill/project search-style result lists where a
        full profile (location, manager, skills, current projects) would be
        excessive (e.g. skill_comparison's AND/OR/NOT results).
        """
        if not employee_ids:
            return []
        try:
            with self.driver.session() as session:
                result = session.run(
                    """
                    UNWIND $employee_ids AS employee_id
                    MATCH (e:Employee)
                    WHERE e.`Employee Number` = employee_id
                    OPTIONAL MATCH (e)-[:WORKS_IN]->(d:Department)
                    RETURN
                        e.`Employee Number` AS employee_id,
                        e.`Full Name`        AS employee_name,
                        e.`Job Title`        AS role,
                        d.Department         AS department
                    ORDER BY employee_name
                    """,
                    employee_ids=employee_ids,
                )
                return [
                    {
                        "employee_id": record["employee_id"],
                        "employee_name": record["employee_name"],
                        "role": record["role"],
                        "department": record["department"],
                    }
                    for record in result
                ]
        except Neo4jError as e:
            logger.error("Neo4j error in get_employee_summary_cards_by_ids: %s", e)
            raise HTTPException(status_code=503, detail="Database query failed")

    # -----------------------------------------------------------------------
    # Phase 2: Batch employee profiles (no N+1)
    # -----------------------------------------------------------------------

    def get_employee_profiles_batch(self, employee_ids: List[str]) -> List[Dict[str, Any]]:
        """
        Fetch full profiles for multiple employees in a single Cypher round-trip.
        Uses UNWIND to avoid N+1 queries.

        Matches on employee_id (Neo4j `Employee Number`), not Full Name. Two
        employees can share a Full Name but never share an Employee Number, so
        matching by name here would return both nodes for what the caller thinks
        is a single employee — duplicate cards with only partial/diverging data.
        Callers should obtain employee_id from search_employees_with_ids() (or the
        equivalent skill-boolean/profile lookup) rather than re-deriving it from a
        plain name list.

        `projects` (plural) is a list, not a single value: an employee can
        legitimately have more than one concurrent CurrentProject (e.g. two
        50%-allocation rows). Returning it as a bare scalar field would put it in
        Cypher's implicit RETURN grouping key, splitting one employee into one row
        per project — the same kind of duplicate-card bug as the name-matching
        issue above, just from a different relationship.
        """
        if not employee_ids:
            return []
        try:
            with self.driver.session() as session:
                result = session.run(
                    """
                    UNWIND $employee_ids AS employee_id
                    MATCH (e:Employee)
                    WHERE e.`Employee Number` = employee_id
                    OPTIONAL MATCH (e)-[:WORKS_IN]->(d:Department)
                    OPTIONAL MATCH (e)-[:REPORTS_TO]->(m:Manager)
                    OPTIONAL MATCH (e)-[r:WORKS_ON]->(p:CurrentProject)
                    OPTIONAL MATCH (e)-[:HAS_SKILL]->(s:Skill)
                    OPTIONAL MATCH (e)-[:LOCATED_IN]->(l:Location)
                    RETURN
                        e.`Full Name`                            AS employee,
                        e.`Employee Number`                      AS employee_id,
                        d.Department                             AS department,
                        m.`Reporting To`                         AS manager,
                        e.`Job Title`                            AS role,
                        l.`Location`                             AS location,
                        collect(DISTINCT p.`Current Project`)    AS projects,
                        collect(DISTINCT CASE WHEN p IS NOT NULL THEN {
                            project_name: p.`Current Project`,
                            project_number: p.`Project Number`,
                            allocation_pct: r.`Allocation %`,
                            pm: r.PM
                        } END)                                   AS project_details,
                        e.`Total Experience`                     AS total_experience,
                        e.`Internal Experience`                  AS internal_experience,
                        collect(DISTINCT s.`Primary Skill`)      AS primary_skills,
                        collect(DISTINCT s.`Secondary Skill`)    AS secondary_skills,
                        collect(DISTINCT s.`Trained Skill`)      AS trained_skills
                    ORDER BY employee
                    """,
                    employee_ids=employee_ids,
                )
                profiles = []
                for record in result:
                    skills = _clean_skill_tokens(
                        record["primary_skills"] + record["secondary_skills"] + record["trained_skills"]
                    )
                    projects = [p for p in record["projects"] if p is not None]
                    project_details = [d for d in record["project_details"] if d is not None]
                    profiles.append({
                        "employee": record["employee"],
                        "employee_id": record["employee_id"],
                        "department": record["department"],
                        "manager": record["manager"],
                        "role": record["role"],
                        "location": record["location"],
                        "projects": projects,
                        "project_details": project_details,
                        "total_experience": record["total_experience"],
                        "internal_experience": record["internal_experience"],
                        "skills": skills,
                    })
                return profiles
        except Neo4jError as e:
            logger.error("Neo4j error in get_employee_profiles_batch: %s", e)
            raise HTTPException(status_code=503, detail="Database query failed")

    def get_employee_profiles_batch_by_names(self, names: List[str]) -> List[Dict[str, Any]]:
        """
        Same shape/fields as get_employee_profiles_batch, but matched by Full Name —
        for Phase 2 comparison(), where the caller (NLU pipeline) has already resolved
        each subject to one canonical name and there is no employee_id to key off yet.
        Name matching is intentional here (same rationale as
        get_employees_previous_projects_batch): the caller explicitly named these
        people, so returning every node with a matching name is correct.
        """
        if not names:
            return []
        try:
            with self.driver.session() as session:
                result = session.run(
                    """
                    UNWIND $names AS name
                    MATCH (e:Employee)
                    WHERE toLower(e.`Full Name`) = toLower(name)
                    OPTIONAL MATCH (e)-[:WORKS_IN]->(d:Department)
                    OPTIONAL MATCH (e)-[:REPORTS_TO]->(m:Manager)
                    OPTIONAL MATCH (e)-[r:WORKS_ON]->(p:CurrentProject)
                    OPTIONAL MATCH (e)-[:HAS_SKILL]->(s:Skill)
                    OPTIONAL MATCH (e)-[:LOCATED_IN]->(l:Location)
                    RETURN
                        e.`Full Name`                            AS employee,
                        e.`Employee Number`                      AS employee_id,
                        d.Department                             AS department,
                        m.`Reporting To`                         AS manager,
                        e.`Job Title`                            AS role,
                        l.`Location`                             AS location,
                        collect(DISTINCT p.`Current Project`)    AS projects,
                        collect(DISTINCT CASE WHEN p IS NOT NULL THEN {
                            project_name: p.`Current Project`,
                            project_number: p.`Project Number`,
                            allocation_pct: r.`Allocation %`,
                            pm: r.PM
                        } END)                                   AS project_details,
                        e.`Total Experience`                     AS total_experience,
                        e.`Internal Experience`                  AS internal_experience,
                        collect(DISTINCT s.`Primary Skill`)      AS primary_skills,
                        collect(DISTINCT s.`Secondary Skill`)    AS secondary_skills,
                        collect(DISTINCT s.`Trained Skill`)      AS trained_skills
                    ORDER BY employee
                    """,
                    names=names,
                )
                profiles = []
                for record in result:
                    skills = _clean_skill_tokens(
                        record["primary_skills"] + record["secondary_skills"] + record["trained_skills"]
                    )
                    projects = [p for p in record["projects"] if p is not None]
                    project_details = [d for d in record["project_details"] if d is not None]
                    profiles.append({
                        "employee": record["employee"],
                        "employee_id": record["employee_id"],
                        "department": record["department"],
                        "manager": record["manager"],
                        "role": record["role"],
                        "location": record["location"],
                        "projects": projects,
                        "project_details": project_details,
                        "total_experience": record["total_experience"],
                        "internal_experience": record["internal_experience"],
                        "skills": skills,
                    })
                return profiles
        except Neo4jError as e:
            logger.error("Neo4j error in get_employee_profiles_batch_by_names: %s", e)
            raise HTTPException(status_code=503, detail="Database query failed")

    def get_employees_previous_projects_batch(self, names: List[str]) -> List[Dict[str, Any]]:
        """
        Fetch each employee's previous projects (WORKED_ON -> PreviousProject), batched via
        UNWIND, matched by Full Name.

        Name matching is intentional here: this is used for employee_relationship lookups
        where the caller explicitly named these employees, so returning every node with a
        matching name is correct (not a duplicate-card bug). Callers enriching results from
        a *filtered group search* (e.g. attribute_search) should use
        get_employees_previous_projects_batch_by_ids() instead, to avoid re-matching by a
        non-unique name string.
        """
        if not names:
            return []
        try:
            with self.driver.session() as session:
                result = session.run(
                    """
                    UNWIND $names AS name
                    MATCH (e:Employee)
                    WHERE toLower(e.`Full Name`) = toLower(name)
                    OPTIONAL MATCH (e)-[:WORKED_ON]->(pp:PreviousProject)
                    RETURN e.`Full Name` AS employee,
                           e.`Employee Number` AS employee_id,
                           collect(DISTINCT pp.`Project Name`) AS previous_projects,
                           collect(DISTINCT CASE WHEN pp IS NOT NULL THEN {
                               project_name: pp.`Project Name`,
                               project_number: pp.`Project Number`,
                               client: pp.`Client`,
                               role: pp.`Role`,
                               start_date: pp.`Start Date`,
                               end_date: pp.`End Date`,
                               billable: pp.`Billable/Non-Billable`,
                               comments: pp.`Comments`
                           } END) AS previous_project_details
                    ORDER BY employee
                    """,
                    names=names,
                )
                return [
                    {
                        "employee": record["employee"],
                        "employee_id": record["employee_id"],
                        "previous_projects": [p for p in record["previous_projects"] if p is not None],
                        "previous_project_details": [d for d in record["previous_project_details"] if d is not None],
                    }
                    for record in result
                ]
        except Neo4jError as e:
            logger.error("Neo4j error in get_employees_previous_projects_batch: %s", e)
            raise HTTPException(status_code=503, detail="Database query failed")

    def get_employees_previous_projects_batch_by_ids(self, employee_ids: List[str]) -> List[Dict[str, Any]]:
        """
        Same as get_employees_previous_projects_batch(), but matched on employee_id
        (Neo4j `Employee Number`) instead of Full Name — for enriching results that
        already came from a filtered group search (search_employees_with_ids,
        search_employees_skill_boolean_with_ids), where re-matching by name could
        wrongly fan out into duplicate rows for two employees sharing a name.
        """
        if not employee_ids:
            return []
        try:
            with self.driver.session() as session:
                result = session.run(
                    """
                    UNWIND $employee_ids AS employee_id
                    MATCH (e:Employee)
                    WHERE e.`Employee Number` = employee_id
                    OPTIONAL MATCH (e)-[:WORKED_ON]->(pp:PreviousProject)
                    RETURN e.`Full Name` AS employee,
                           e.`Employee Number` AS employee_id,
                           collect(DISTINCT pp.`Project Name`) AS previous_projects,
                           collect(DISTINCT CASE WHEN pp IS NOT NULL THEN {
                               project_name: pp.`Project Name`,
                               project_number: pp.`Project Number`,
                               client: pp.`Client`,
                               role: pp.`Role`,
                               start_date: pp.`Start Date`,
                               end_date: pp.`End Date`,
                               billable: pp.`Billable/Non-Billable`,
                               comments: pp.`Comments`
                           } END) AS previous_project_details
                    ORDER BY employee
                    """,
                    employee_ids=employee_ids,
                )
                return [
                    {
                        "employee": record["employee"],
                        "employee_id": record["employee_id"],
                        "previous_projects": [p for p in record["previous_projects"] if p is not None],
                        "previous_project_details": [d for d in record["previous_project_details"] if d is not None],
                    }
                    for record in result
                ]
        except Neo4jError as e:
            logger.error("Neo4j error in get_employees_previous_projects_batch_by_ids: %s", e)
            raise HTTPException(status_code=503, detail="Database query failed")

    def get_employees_ranked_by_experience(
        self,
        filters: dict,
        order: str = "desc",
        limit: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """
        Return employees (optionally filtered by department/skill/role/manager/project/location),
        ranked by Employee.`Total Experience`.

        order="desc" → most experienced first (default). order="asc" → least experienced first.
        filters may be empty — ranks all employees in that case.
        """
        try:
            match_clauses = ["MATCH (e:Employee)"]
            extra_matches, where_conditions, params = self._build_filter_clauses(filters)
            match_clauses.extend(extra_matches)

            # Neo4j's default ORDER BY treats NULL as the largest possible value, so a
            # bare "ORDER BY total_experience DESC" would put employees with no recorded
            # Total Experience at rank #1 ("most experienced") instead of excluding them —
            # misleading regardless of direction. Excluding NULLs keeps the ranking
            # meaningful for both ASC ("least experience") and DESC ("most experience").
            where_conditions.append("e.`Total Experience` IS NOT NULL")

            cypher = "\n".join(match_clauses)
            if where_conditions:
                cypher += "\nWHERE " + "\n  AND ".join(where_conditions)

            direction = "ASC" if order == "asc" else "DESC"
            cypher += (
                "\nRETURN DISTINCT e.`Full Name`        AS employee,"
                "\n                e.`Employee Number`  AS employee_id,"
                "\n                e.`Job Title`        AS role,"
                "\n                e.`Total Experience` AS total_experience"
                f"\nORDER BY total_experience {direction}"
            )
            if limit:
                cypher += "\nLIMIT $limit"
                params["limit"] = limit

            with self.driver.session() as session:
                result = session.run(cypher, **params)
                return [
                    {
                        "employee": record["employee"],
                        "employee_id": record["employee_id"],
                        "role": record["role"],
                        "total_experience": record["total_experience"],
                    }
                    for record in result
                ]
        except Neo4jError as e:
            logger.error("Neo4j error in get_employees_ranked_by_experience: %s", e)
            raise HTTPException(status_code=503, detail="Database query failed")

    def get_employees_ranked_by_metric(
        self,
        filters: dict,
        metric: str,
        order: str = "desc",
        limit: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """
        Phase 2 — rank employees by "skill_count", "project_count", or "allocation"
        (use get_employees_ranked_by_experience for "experience", unchanged from Phase 1).

        Like _passes_relationship_count_filters, these metrics can't be expressed as a
        single Cypher ORDER BY property (skill_count needs the comma-split dedup that
        get_employee_profiles_batch already does; allocation is a summed, per-project
        relationship property) — so this fetches the filtered candidate set, then sorts
        in Python against the same profile data used everywhere else.

        filters may be empty — ranks all employees in that case, same as
        get_employees_ranked_by_experience.
        """
        rows = self.search_employees_with_ids(filters) if filters else self.get_all_employees_with_ids()
        if not rows:
            return []
        profiles = self.get_employee_profiles_batch([r["employee_id"] for r in rows])

        def _metric_value(p: Dict[str, Any]) -> float:
            """Compute the ranking metric's numeric value for one employee profile."""
            if metric == "skill_count":
                return len(p.get("skills") or [])
            if metric == "project_count":
                return len(p.get("projects") or [])
            if metric == "allocation":
                values = [_parse_percent(d.get("allocation_pct")) for d in (p.get("project_details") or [])]
                return sum(v for v in values if v is not None)
            raise ValueError(f"Unknown ranking metric {metric!r}")

        ranked = sorted(profiles, key=_metric_value, reverse=(order != "asc"))
        if limit:
            ranked = ranked[:limit]
        return [
            {
                "employee": p["employee"],
                "employee_id": p["employee_id"],
                "role": p["role"],
                metric: _metric_value(p),
            }
            for p in ranked
        ]

    # -----------------------------------------------------------------------
    # Phase 3: Skill boolean logic — AND / OR / NOT
    # -----------------------------------------------------------------------

    def _build_skill_boolean_query(
        self,
        skills_and: List[str],
        skills_or: List[str],
        skills_not: List[str],
        base_filters: Dict[str, str],
        count_only: bool = False,
    ) -> Tuple[str, dict]:
        """
        Build a Cypher query combining skill AND/OR/NOT logic with optional base filters.

        AND skills   → each requires a separate MATCH clause (inner join)
        OR  skills   → single MATCH with WHERE (cond1 OR cond2 OR ...)
        NOT skills   → WHERE NOT EXISTS { MATCH ... WHERE ... }
        base_filters → additional dimension filters (department, manager, etc.)
        """
        match_clauses = ["MATCH (e:Employee)"]
        where_conditions: List[str] = []
        params: dict = {}

        # Base dimension filters (department, manager, project, role, location)
        for filter_key, filter_value in base_filters.items():
            cfg = _FILTER_CONFIG.get(filter_key)
            if cfg is None:
                logger.warning("Unknown base filter key %r — skipped", filter_key)
                continue
            alias = cfg["alias"]
            rel = cfg["relationship"]
            node = cfg["node_label"]
            param_key = f"param_{filter_key}"
            # Some filters (e.g. role) live directly on the Employee node — no hop needed.
            if rel:
                match_clauses.append(f"MATCH (e)-[:{rel}]->({alias}:{node})")
            if cfg["match_type"] == "contains_any":
                or_conds = [
                    f"toLower({alias}.`{prop}`) CONTAINS toLower(${param_key})"
                    for prop in cfg["properties"]
                ]
                where_conditions.append("(" + " OR ".join(or_conds) + ")")
            elif cfg["match_type"] == "contains":
                where_conditions.append(f"toLower({alias}.`{cfg['property']}`) CONTAINS toLower(${param_key})")
            else:
                where_conditions.append(f"toLower({alias}.`{cfg['property']}`) = toLower(${param_key})")
            params[param_key] = filter_value

        # A Skill node carries three distinct properties — any one matching counts.
        skill_props = ("Primary Skill", "Secondary Skill", "Trained Skill")

        # AND skills — each must match (on any of the three skill properties)
        for i, skill in enumerate(skills_and):
            alias = f"s_and_{i}"
            param_key = f"param_skill_and_{i}"
            match_clauses.append(f"MATCH (e)-[:HAS_SKILL]->({alias}:Skill)")
            or_conds = [
                f"toLower({alias}.`{prop}`) CONTAINS toLower(${param_key})"
                for prop in skill_props
            ]
            where_conditions.append("(" + " OR ".join(or_conds) + ")")
            params[param_key] = skill

        # OR skills — any one must match (on any of the three skill properties)
        if skills_or:
            match_clauses.append("MATCH (e)-[:HAS_SKILL]->(s_or:Skill)")
            or_conds = []
            for i, skill in enumerate(skills_or):
                param_key = f"param_skill_or_{i}"
                or_conds.extend(
                    f"toLower(s_or.`{prop}`) CONTAINS toLower(${param_key})"
                    for prop in skill_props
                )
                params[param_key] = skill
            where_conditions.append("(" + " OR ".join(or_conds) + ")")

        cypher = "\n".join(match_clauses)

        # NOT skills — none must match on any of the three skill properties (subquery exists check)
        not_conditions: List[str] = []
        for i, skill in enumerate(skills_not):
            param_key = f"param_skill_not_{i}"
            inner_or = " OR ".join(
                f"toLower(s_not_{i}.`{prop}`) CONTAINS toLower(${param_key})"
                for prop in skill_props
            )
            not_conditions.append(
                f"NOT EXISTS {{ MATCH (e)-[:HAS_SKILL]->(s_not_{i}:Skill) "
                f"WHERE {inner_or} }}"
            )
            params[param_key] = skill

        all_conditions = where_conditions + not_conditions
        if all_conditions:
            cypher += "\nWHERE " + "\n  AND ".join(all_conditions)

        if count_only:
            cypher += "\nRETURN COUNT(DISTINCT e) AS count"
        else:
            cypher += (
                "\nRETURN DISTINCT e.`Full Name` AS employee, e.`Employee Number` AS employee_id"
                "\nORDER BY employee"
            )

        logger.debug("Skill-boolean Cypher:\n%s\nParams: %s", cypher, params)
        return cypher, params

    def search_employees_skill_boolean(
        self,
        skills_and: List[str],
        skills_or: List[str],
        skills_not: List[str],
        base_filters: Dict[str, str],
    ) -> List[str]:
        """Return employee names matching skill AND/OR/NOT logic plus optional base filters."""
        return [
            row["employee"]
            for row in self.search_employees_skill_boolean_with_ids(
                skills_and, skills_or, skills_not, base_filters
            )
        ]

    def search_employees_skill_boolean_with_ids(
        self,
        skills_and: List[str],
        skills_or: List[str],
        skills_not: List[str],
        base_filters: Dict[str, str],
    ) -> List[Dict[str, str]]:
        """
        Same matching semantics as search_employees_skill_boolean(), but each row
        carries employee_id (Neo4j `Employee Number`) alongside the name — use this
        when batch-enriching results (get_employee_profiles_batch) to avoid
        re-matching by a non-unique name string.
        """
        try:
            cypher, params = self._build_skill_boolean_query(
                skills_and, skills_or, skills_not, base_filters, count_only=False
            )
            with self.driver.session() as session:
                result = session.run(cypher, **params)
                return [
                    {"employee": record["employee"], "employee_id": record["employee_id"]}
                    for record in result
                ]
        except Neo4jError as e:
            logger.error("Neo4j error in search_employees_skill_boolean_with_ids: %s", e)
            raise HTTPException(status_code=503, detail="Database query failed")

    def count_employees_skill_boolean(
        self,
        skills_and: List[str],
        skills_or: List[str],
        skills_not: List[str],
        base_filters: Dict[str, str],
    ) -> int:
        """Count employees matching skill AND/OR/NOT logic plus optional base filters."""
        try:
            cypher, params = self._build_skill_boolean_query(
                skills_and, skills_or, skills_not, base_filters, count_only=True
            )
            with self.driver.session() as session:
                result = session.run(cypher, **params)
                record = result.single()
                return record["count"] if record else 0
        except Neo4jError as e:
            logger.error("Neo4j error in count_employees_skill_boolean: %s", e)
            raise HTTPException(status_code=503, detail="Database query failed")

    # -----------------------------------------------------------------------
    # Phase 4: Aggregation rankings
    # -----------------------------------------------------------------------

    _RANK_CONFIG: Dict[str, dict] = {
        "department": {
            "relationship": "WORKS_IN", "node_label": "Department",
            "node_alias": "n", "property": "Department",
        },
        "manager": {
            "relationship": "REPORTS_TO", "node_label": "Manager",
            "node_alias": "n", "property": "Reporting To",
        },
        "skill": {
            "relationship": "HAS_SKILL", "node_label": "Skill",
            "node_alias": "n",
            # Skill nodes have 3 properties — fall back through them for a display label.
            "label_expr": "coalesce(n.`Primary Skill`, n.`Secondary Skill`, n.`Trained Skill`)",
        },
        "project": {
            "relationship": "WORKS_ON", "node_label": "CurrentProject",
            "node_alias": "n", "property": "Current Project",
        },
        "previous_project": {
            "relationship": "WORKED_ON", "node_label": "PreviousProject",
            "node_alias": "n", "property": "Project Name",
        },
        "location": {
            "relationship": "LOCATED_IN", "node_label": "Location",
            "node_alias": "n", "property": "Location",
        },
        # Job Title lives directly on Employee — no relationship hop, handled by its
        # own branch below (same reason role has no hop in _FILTER_CONFIG).
        "role": {"relationship": None, "node_label": None, "node_alias": "e", "property": "Job Title"},
    }

    def rank_dimension(
        self, dimension: str, limit: Optional[int] = 10, order: str = "desc"
    ) -> List[Dict[str, Any]]:
        """
        Rank nodes of a given dimension by employee headcount.

        dimension: "department" | "manager" | "skill" | "project" | "location" | "role"
        order: "desc" (default — largest/most first) or "asc" (smallest/fewest first).
        limit: max rows to return, or None for every row (no LIMIT clause at all —
        used when the caller asked to rank/sort "all" projects with no explicit top-N).
        Returns: [{"label": str, "count": int}, ...].
        """
        cfg = self._RANK_CONFIG.get(dimension)
        if cfg is None:
            raise ValueError(
                f"Unknown ranking dimension {dimension!r}. "
                f"Supported: {sorted(self._RANK_CONFIG.keys())}"
            )
        direction = "ASC" if order == "asc" else "DESC"
        limit_clause = "\nLIMIT $limit" if limit is not None else ""

        if dimension == "role":
            cypher = (
                "MATCH (e:Employee) WHERE e.`Job Title` IS NOT NULL\n"
                "RETURN e.`Job Title` AS label, COUNT(DISTINCT e) AS count\n"
                f"ORDER BY count {direction}"
                f"{limit_clause}"
            )
            params = {"limit": limit} if limit is not None else {}
            try:
                with self.driver.session() as session:
                    result = session.run(cypher, **params)
                    return [
                        {"label": record["label"], "count": record["count"]}
                        for record in result
                    ]
            except Neo4jError as e:
                logger.error("Neo4j error in rank_dimension(%r): %s", dimension, e)
                raise HTTPException(status_code=503, detail="Database query failed")

        if dimension == "skill":
            # Skill node properties are comma-separated composite strings (e.g.
            # "Python, SQL, React") rather than one skill per node, so ranking by
            # the raw property would group by whole composites instead of by
            # individual skill. Split/clean/dedupe (case-insensitively) before counting.
            cypher = (
                "MATCH (e:Employee)-[:HAS_SKILL]->(s:Skill)\n"
                "UNWIND split(\n"
                "  coalesce(s.`Primary Skill`, '') + '||' +\n"
                "  coalesce(s.`Secondary Skill`, '') + '||' +\n"
                "  coalesce(s.`Trained Skill`, ''), '||'\n"
                ") AS skill_group\n"
                "UNWIND split(skill_group, ',') AS raw_skill\n"
                "WITH e, trim(raw_skill) AS skill\n"
                "WHERE skill <> '' AND NOT toLower(skill) IN $ignore_values\n"
                "WITH toLower(skill) AS skill_key, skill, e\n"
                "WITH skill_key, head(collect(skill)) AS label, COUNT(DISTINCT e) AS count\n"
                "RETURN label, count\n"
                f"ORDER BY count {direction}"
                f"{limit_clause}"
            )
            params = {"ignore_values": sorted(_SKILL_IGNORE_VALUES)}
            if limit is not None:
                params["limit"] = limit
            try:
                with self.driver.session() as session:
                    result = session.run(cypher, **params)
                    return [
                        {"label": record["label"], "count": record["count"]}
                        for record in result
                    ]
            except Neo4jError as e:
                logger.error("Neo4j error in rank_dimension(%r): %s", dimension, e)
                raise HTTPException(status_code=503, detail="Database query failed")

        rel = cfg["relationship"]
        node = cfg["node_label"]
        alias = cfg["node_alias"]
        label_expr = cfg.get("label_expr") or f"{alias}.`{cfg['property']}`"
        cypher = (
            f"MATCH (e:Employee)-[:{rel}]->({alias}:{node})\n"
            f"RETURN {label_expr} AS label, COUNT(DISTINCT e) AS count\n"
            f"ORDER BY count {direction}"
            f"{limit_clause}"
        )
        params = {"limit": limit} if limit is not None else {}
        try:
            with self.driver.session() as session:
                result = session.run(cypher, **params)
                return [
                    {"label": record["label"], "count": record["count"]}
                    for record in result
                ]
        except Neo4jError as e:
            logger.error("Neo4j error in rank_dimension(%r): %s", dimension, e)
            raise HTTPException(status_code=503, detail="Database query failed")

    def rank_dimension_extremum(self, dimension: str, order: str = "desc") -> List[Dict[str, Any]]:
        """
        Return ALL entities of the given dimension tied at the maximum
        (order="desc") or minimum (order="asc") employee count.

        Used for single-superlative questions like "Which department has the
        most employees?" — unlike rank_dimension's LIMIT-based top-N, this never
        arbitrarily drops a tied entity. Reuses rank_dimension (including its
        skill-tokenization branch) with a high limit, then filters down to the
        rows matching the extremum count.
        """
        rows = self.rank_dimension(dimension, limit=10_000, order=order)
        if not rows:
            return []
        extremum_count = rows[0]["count"]
        return [row for row in rows if row["count"] == extremum_count]

    def list_dimension_values(self, dimension: str) -> List[str]:
        """
        Return every DISTINCT stored value of a dimension property, sorted
        alphabetically (case-insensitive) — NO employee count, NO ranking,
        NO limit.

        This is the plain-LIST counterpart to rank_dimension(): a bare "list
        all X" / "show every X" question wants every unique X exactly once,
        never a Top-N-by-headcount slice. Currently only used for the two
        project dimensions (a bare "list previous/current projects" question
        was previously misrouted into rank_dimension's Top-10-by-employee-count
        behavior), but works for any dimension in _RANK_CONFIG with a plain
        node property (i.e. not "skill" or "role", which need their own
        tokenization/no-relationship handling and have no caller today).

        Preserves the exact stored property value — never normalizes, merges,
        or deduplicates beyond exact string equality, so "Bench", "Bench-India"
        and "Bench India" remain distinct entries if stored as such.
        """
        cfg = self._RANK_CONFIG.get(dimension)
        if cfg is None or cfg.get("relationship") is None:
            raise ValueError(
                f"Unknown list dimension {dimension!r}. "
                f"Supported: project, previous_project, department, manager, location"
            )
        rel = cfg["relationship"]
        node = cfg["node_label"]
        alias = cfg["node_alias"]
        prop = cfg["property"]
        cypher = (
            f"MATCH (:Employee)-[:{rel}]->({alias}:{node})\n"
            f"WHERE {alias}.`{prop}` IS NOT NULL\n"
            f"RETURN DISTINCT {alias}.`{prop}` AS name\n"
            f"ORDER BY toLower(name)"
        )
        try:
            with self.driver.session() as session:
                result = session.run(cypher)
                return [record["name"] for record in result if record["name"]]
        except Neo4jError as e:
            logger.error("Neo4j error in list_dimension_values(%r): %s", dimension, e)
            raise HTTPException(status_code=503, detail="Database query failed")

    def get_previous_project_employee_counts(self) -> List[Dict[str, Any]]:
        """
        Return EVERY distinct PreviousProject name paired with its own DISTINCT
        employee count — no LIMIT, no Top-N truncation, no ranking/ORDER BY count.

        This is the "list + count" counterpart to rank_dimension("previous_project")
        (Top-N by headcount, LIMIT applies) and list_dimension_values("previous_project")
        (names only, no counts): a bare "list all previous projects with employee
        count" question wants every project exactly once, each with its own true
        count, never a truncated ranked slice.

        Grouping is done entirely in Neo4j via native Cypher aggregation on the exact
        `Project Name` property value — no CONTAINS, no coalesce, no fuzzy matching, no
        Python-side re-grouping — so distinct project names (however similar-looking,
        e.g. "Bench" vs "Bench-India") are never merged. Sorted alphabetically
        (case-insensitive) for a stable, deterministic response.
        """
        try:
            with self.driver.session() as session:
                result = session.run(
                    """
                    MATCH (e:Employee)-[:WORKED_ON]->(p:PreviousProject)
                    WHERE p.`Project Name` IS NOT NULL
                    RETURN p.`Project Name` AS project, COUNT(DISTINCT e) AS employee_count
                    ORDER BY toLower(project)
                    """
                )
                return [
                    {"project": record["project"], "employee_count": record["employee_count"]}
                    for record in result
                ]
        except Neo4jError as e:
            logger.error("Neo4j error in get_previous_project_employee_counts: %s", e)
            raise HTTPException(status_code=503, detail="Database query failed")

    def get_current_project_employee_counts(self) -> List[Dict[str, Any]]:
        """
        Return EVERY distinct CurrentProject name paired with its own DISTINCT
        employee count — no LIMIT, no Top-N truncation, no ranking/ORDER BY count.

        Same rationale and grouping guarantees as get_previous_project_employee_counts()
        (see its docstring), for CurrentProject/WORKS_ON instead of PreviousProject/WORKED_ON.
        """
        try:
            with self.driver.session() as session:
                result = session.run(
                    """
                    MATCH (e:Employee)-[:WORKS_ON]->(p:CurrentProject)
                    WHERE p.`Current Project` IS NOT NULL
                    RETURN p.`Current Project` AS project, COUNT(DISTINCT e) AS employee_count
                    ORDER BY toLower(project)
                    """
                )
                return [
                    {"project": record["project"], "employee_count": record["employee_count"]}
                    for record in result
                ]
        except Neo4jError as e:
            logger.error("Neo4j error in get_current_project_employee_counts: %s", e)
            raise HTTPException(status_code=503, detail="Database query failed")

    # -----------------------------------------------------------------------
    # Phase 5: Graph traversal
    # -----------------------------------------------------------------------

    def find_coworkers_on_project(self, employee_name: str) -> Dict[str, Any]:
        """Find all employees sharing at least one project with the given employee."""
        try:
            with self.driver.session() as session:
                result = session.run(
                    """
                    MATCH (e:Employee)-[:WORKS_ON]->(p:CurrentProject)<-[:WORKS_ON]-(peer:Employee)
                    WHERE toLower(e.`Full Name`) = toLower($name)
                      AND e <> peer
                    RETURN DISTINCT peer.`Full Name` AS employee, peer.`Employee Number` AS employee_id,
                           p.`Current Project` AS project
                    ORDER BY employee
                    """,
                    name=employee_name,
                )
                rows = [
                    {"employee": r["employee"], "employee_id": r["employee_id"], "project": r["project"]}
                    for r in result
                ]
                return {
                    "employee": employee_name,
                    "traversal_type": "coworkers_project",
                    "related": rows,
                    "count": len(rows),
                }
        except Neo4jError as e:
            logger.error("Neo4j error in find_coworkers_on_project: %s", e)
            raise HTTPException(status_code=503, detail="Database query failed")

    def find_employees_same_manager(self, employee_name: str) -> Dict[str, Any]:
        """Find all employees who share the same manager as the given employee."""
        try:
            with self.driver.session() as session:
                result = session.run(
                    """
                    MATCH (e:Employee)-[:REPORTS_TO]->(m:Manager)<-[:REPORTS_TO]-(peer:Employee)
                    WHERE toLower(e.`Full Name`) = toLower($name)
                      AND e <> peer
                    RETURN DISTINCT peer.`Full Name` AS employee, peer.`Employee Number` AS employee_id,
                           m.`Reporting To` AS manager
                    ORDER BY employee
                    """,
                    name=employee_name,
                )
                rows = [
                    {"employee": r["employee"], "employee_id": r["employee_id"], "manager": r["manager"]}
                    for r in result
                ]
                return {
                    "employee": employee_name,
                    "traversal_type": "same_manager",
                    "related": rows,
                    "count": len(rows),
                }
        except Neo4jError as e:
            logger.error("Neo4j error in find_employees_same_manager: %s", e)
            raise HTTPException(status_code=503, detail="Database query failed")

    def find_employees_same_department(self, employee_name: str) -> Dict[str, Any]:
        """Find all employees who work in the same department as the given employee.

        Direct mirror of find_employees_same_manager() — same shape, walking
        WORKS_IN/Department instead of REPORTS_TO/Manager.
        """
        try:
            with self.driver.session() as session:
                result = session.run(
                    """
                    MATCH (e:Employee)-[:WORKS_IN]->(d:Department)<-[:WORKS_IN]-(peer:Employee)
                    WHERE toLower(e.`Full Name`) = toLower($name)
                      AND e <> peer
                    RETURN DISTINCT peer.`Full Name` AS employee, peer.`Employee Number` AS employee_id,
                           d.Department AS department
                    ORDER BY employee
                    """,
                    name=employee_name,
                )
                rows = [
                    {"employee": r["employee"], "employee_id": r["employee_id"], "department": r["department"]}
                    for r in result
                ]
                return {
                    "employee": employee_name,
                    "traversal_type": "same_department",
                    "related": rows,
                    "count": len(rows),
                }
        except Neo4jError as e:
            logger.error("Neo4j error in find_employees_same_department: %s", e)
            raise HTTPException(status_code=503, detail="Database query failed")

    def find_employees_shared_skills(self, employee_name: str) -> Dict[str, Any]:
        """
        Find all employees who share at least one skill with the given employee.

        Matches by skill VALUE (lowercased, comma-split token), not Skill-node identity.
        This graph gives most employees their own private Skill node even when their
        skill values overlap with someone else's (confirmed live: 175 of 178 Skill
        nodes have exactly one HAS_SKILL edge) — a node-identity match
        ("(e)-[:HAS_SKILL]->(s)<-[:HAS_SKILL]-(peer)") can therefore only ever find
        the rare handful of accidentally-shared nodes, silently returning zero
        results for the vast majority of employees regardless of real skill overlap.
        Uses the same comma-split/ignore-value tokenization already proven correct in
        rank_dimension()'s skill branch, applied per-side via list comprehension
        (not a UNWIND cross-join) to stay fast for a full employee-base scan.
        """
        try:
            with self.driver.session() as session:
                result = session.run(
                    """
                    MATCH (e:Employee)-[:HAS_SKILL]->(s:Skill)
                    WHERE toLower(e.`Full Name`) = toLower($name)
                    WITH [tok IN split(
                            coalesce(s.`Primary Skill`, '') + ',' +
                            coalesce(s.`Secondary Skill`, '') + ',' +
                            coalesce(s.`Trained Skill`, ''), ','
                          )
                          WHERE trim(tok) <> '' AND NOT toLower(trim(tok)) IN $ignore_values
                          | toLower(trim(tok))] AS my_skills
                    MATCH (peer:Employee)-[:HAS_SKILL]->(ps:Skill)
                    WHERE toLower(peer.`Full Name`) <> toLower($name)
                    WITH my_skills, peer, [tok IN split(
                            coalesce(ps.`Primary Skill`, '') + ',' +
                            coalesce(ps.`Secondary Skill`, '') + ',' +
                            coalesce(ps.`Trained Skill`, ''), ','
                          )
                          WHERE trim(tok) <> '' AND NOT toLower(trim(tok)) IN $ignore_values
                          | trim(tok)] AS peer_skills_raw
                    WITH peer, [sk IN peer_skills_raw WHERE toLower(sk) IN my_skills] AS shared
                    WHERE size(shared) > 0
                    RETURN DISTINCT peer.`Full Name` AS employee, peer.`Employee Number` AS employee_id,
                           shared AS shared_skills
                    ORDER BY employee
                    """,
                    name=employee_name,
                    ignore_values=sorted(_SKILL_IGNORE_VALUES),
                )
                rows = [
                    {
                        "employee": r["employee"],
                        "employee_id": r["employee_id"],
                        # A skill can appear in more than one property (e.g. both Primary
                        # and Trained) on the same peer, producing a duplicate token in
                        # `shared` — dedupe case-insensitively, first-seen casing wins,
                        # consistent with _clean_skill_tokens()'s convention elsewhere.
                        "shared_skills": _clean_skill_tokens(r["shared_skills"]),
                    }
                    for r in result
                ]
                return {
                    "employee": employee_name,
                    "traversal_type": "shared_skills",
                    "related": rows,
                    "count": len(rows),
                }
        except Neo4jError as e:
            logger.error("Neo4j error in find_employees_shared_skills: %s", e)
            raise HTTPException(status_code=503, detail="Database query failed")

    def find_connecting_projects(
        self, employee1: str, employee2: str
    ) -> Dict[str, Any]:
        """Find projects that two specific employees both work on."""
        try:
            with self.driver.session() as session:
                result = session.run(
                    """
                    MATCH (e1:Employee)-[:WORKS_ON]->(p:CurrentProject)<-[:WORKS_ON]-(e2:Employee)
                    WHERE toLower(e1.`Full Name`) = toLower($name1)
                      AND toLower(e2.`Full Name`) = toLower($name2)
                    RETURN DISTINCT p.`Current Project` AS project
                    ORDER BY project
                    """,
                    name1=employee1,
                    name2=employee2,
                )
                projects = [r["project"] for r in result]
                return {
                    "employee1": employee1,
                    "employee2": employee2,
                    "traversal_type": "connecting_projects",
                    "projects": projects,
                    "count": len(projects),
                }
        except Neo4jError as e:
            logger.error("Neo4j error in find_connecting_projects: %s", e)
            raise HTTPException(status_code=503, detail="Database query failed")

    # -----------------------------------------------------------------------
    # Phase 7: Extended count queries
    # -----------------------------------------------------------------------

    def count_projects_by_skill(self, skill_name: str) -> int:
        """Count distinct projects that have at least one employee with the given skill."""
        try:
            with self.driver.session() as session:
                result = session.run(
                    """
                    MATCH (e:Employee)-[:HAS_SKILL]->(s:Skill)
                    WHERE toLower(s.`Primary Skill`) CONTAINS toLower($skill_name)
                       OR toLower(s.`Secondary Skill`) CONTAINS toLower($skill_name)
                       OR toLower(s.`Trained Skill`) CONTAINS toLower($skill_name)
                    MATCH (e)-[:WORKS_ON]->(p:CurrentProject)
                    RETURN COUNT(DISTINCT p) AS count
                    """,
                    skill_name=skill_name,
                )
                record = result.single()
                return record["count"] if record else 0
        except Neo4jError as e:
            logger.error("Neo4j error in count_projects_by_skill: %s", e)
            raise HTTPException(status_code=503, detail="Database query failed")

    def close(self) -> None:
        """Close the Neo4j driver and release the connection pool."""
        self.driver.close()
        logger.info("Neo4j connection closed")
