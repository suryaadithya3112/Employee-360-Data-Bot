"""
graphrag_chat.py - standalone Neo4j GraphRAG smoke test for the existing Employee graph.

Independent of the rest of the Employeebot project: it reads only from `.env`, does not
import anything from this project's other modules, and does not create embeddings,
vector indexes, or change the Neo4j schema in any way.

Pipeline (uses ONLY public APIs from neo4j-graphrag==1.17.0):
  1. neo4j_graphrag.retrievers.Text2CypherRetriever
     - Auto-introspects the existing graph schema (labels, relationship types,
       properties) at startup via neo4j_graphrag.schema.get_schema(), so it already
       knows about Employee/Department/Skill/Manager/Location/CurrentProject/
       PreviousProject without any manual schema string or embeddings.
     - Asks the LLM to translate the natural-language question into a read-only
       Cypher query, runs it, and returns the matching records.
  2. neo4j_graphrag.generation.GraphRAG
     - Takes those records as context and asks the LLM to generate a final,
       grounded natural-language answer.

Every import below was verified to exist in the installed neo4j-graphrag==1.17.0
package, and the full pipeline was live-tested against a real Neo4j Aura instance
and a real Azure OpenAI deployment before this file was finalized.
"""

import os
import sys

import neo4j
from dotenv import load_dotenv

from neo4j_graphrag.exceptions import Neo4jGraphRagError
from neo4j_graphrag.generation import GraphRAG, RagTemplate
from neo4j_graphrag.llm import OpenAILLM
from neo4j_graphrag.retrievers import Text2CypherRetriever

# The only statement executed at module import time: populates os.environ from
# .env. Everything else (reading/validating those variables, connecting to
# Neo4j, building the LLM/retriever, the chat loop) happens inside functions,
# only when main() runs.
load_dotenv()


def load_config() -> dict:
    """
    Read required configuration from the environment (populated by load_dotenv()
    above) and validate it. Exits the process with a clear message if anything
    required is missing.
    """
    config = {
        "NEO4J_URI": os.getenv("NEO4J_URI"),
        "NEO4J_USERNAME": os.getenv("NEO4J_USERNAME"),
        "NEO4J_PASSWORD": os.getenv("NEO4J_PASSWORD"),
        "AZURE_OPENAI_API_KEY": os.getenv("AZURE_OPENAI_API_KEY"),
        "AZURE_OPENAI_ENDPOINT": os.getenv("AZURE_OPENAI_ENDPOINT"),
        "AZURE_OPENAI_DEPLOYMENT": os.getenv("AZURE_OPENAI_DEPLOYMENT"),
        # Loaded per spec but intentionally unused — see build_llm()'s docstring.
        "AZURE_OPENAI_API_VERSION": os.getenv("AZURE_OPENAI_API_VERSION"),
    }
    required = (
        "NEO4J_URI",
        "NEO4J_USERNAME",
        "NEO4J_PASSWORD",
        "AZURE_OPENAI_API_KEY",
        "AZURE_OPENAI_ENDPOINT",
        "AZURE_OPENAI_DEPLOYMENT",
    )
    missing = [name for name in required if not config[name]]
    if missing:
        print(f"Missing required .env variable(s): {', '.join(missing)}")
        sys.exit(1)
    return config


def build_driver(config: dict) -> neo4j.Driver:
    """Connect to Neo4j Aura and verify connectivity before returning the driver."""
    driver = neo4j.GraphDatabase.driver(
        config["NEO4J_URI"],
        auth=(config["NEO4J_USERNAME"], config["NEO4J_PASSWORD"]),
    )
    driver.verify_connectivity()
    return driver


def build_llm(config: dict) -> OpenAILLM:
    """
    Build the LLM client pointed at Azure OpenAI.

    NOTE: this uses neo4j_graphrag.llm.OpenAILLM (the plain OpenAI-protocol wrapper)
    rather than neo4j_graphrag.llm.AzureOpenAILLM. AZURE_OPENAI_ENDPOINT here is the
    newer Azure AI Foundry unified "v1" endpoint (".../openai/v1/"), which is
    OpenAI-API-compatible via plain `api_key` + `base_url` - it is NOT the classic
    "https://<resource>.openai.azure.com/" host that AzureOpenAILLM's underlying
    openai.AzureOpenAI client expects to build deployment URLs from. Using OpenAILLM
    with base_url=AZURE_OPENAI_ENDPOINT and model_name=<deployment name> is the
    correct way to call this specific Azure resource.

    AZURE_OPENAI_API_VERSION is still loaded in load_config() per the spec, but is
    deliberately NOT sent on this endpoint: passing it as a query/header parameter
    here returns "API version not supported" (HTTP 400) - confirmed by live testing.
    The v1 endpoint does not use Azure's classic api-version query-string scheme.
    """
    return OpenAILLM(
        model_name=config["AZURE_OPENAI_DEPLOYMENT"],
        model_params={"temperature": 0},
        api_key=config["AZURE_OPENAI_API_KEY"],
        base_url=config["AZURE_OPENAI_ENDPOINT"],
    )


def build_retriever(driver: neo4j.Driver, llm: OpenAILLM) -> Text2CypherRetriever:
    """
    Build the Text2Cypher retriever.

    neo4j_schema is left unset on purpose: Text2CypherRetriever calls
    neo4j_graphrag.schema.get_schema(driver) internally and auto-discovers the
    existing Employee/Department/Skill/Manager/Location/CurrentProject/
    PreviousProject graph - no embeddings, vector index, or schema changes.

    `examples` is needed for two reasons confirmed by live testing against this
    exact graph:

    1. This graph's property names contain spaces (e.g. "Full Name",
       "Employee Number", "Job Title"). The library's built-in extract_cypher()
       only auto-backtick-quotes multi-word names inside node labels, map
       literals, and relationship types - NOT plain dotted property access like
       `e.Full Name` in a RETURN/WHERE clause (that variant raises a Cypher
       syntax error).

    2. GraphRAG's generation step only ever sees the *retrieved rows* as text,
       never the Cypher that produced them. If a query filters on department but
       only RETURNs the employee name, each context row is just a bare name with
       no visible reason it matched - the LLM then (correctly, from its point of
       view) refuses to answer, saying the context doesn't specify the
       department. Returning the matched filter field(s) alongside the name
       makes every row self-describing and fixes this.

    Dedicated examples exist for every relationship in the schema (WORKS_IN,
    REPORTS_TO — both directions —, HAS_SKILL — forward filter, reverse
    full-profile lookup, AND/OR/NOT boolean combinations including OR-group+NOT
    and three-skill AND, and single-property restriction to just Trained
    Skill or just Primary/Secondary Skill —, WORKS_ON — both directions, plus
    same-project coworkers —, WORKED_ON — both directions —, LOCATED_IN —
    alone and combined with a skill filter), plus combined two-hop filters
    (Department+Skill, Department+Location, Department+Manager,
    Location+Skill, Manager+Skill), full employee-profile/summary lookups
    (every relationship in one query, with multiple lexical phrasings —
    "tell me about", "summary of", "who is"), COUNT(DISTINCT e) examples (by
    skill, department, manager), a distinctly-phrased project-membership
    example, and a ranked skill-similarity family:

    - "similar skills to X" / "similar to X": tokenizes X's own Primary/
      Secondary/Trained Skill values (each employee has their OWN private
      Skill node here — verified live that no Skill node is ever referenced
      by more than one employee, so a same-node join like
      (e)-[:HAS_SKILL]->(s)<-[:HAS_SKILL]-(peer), as used by
      neo4j_service.py's find_employees_shared_skills, always returns zero
      rows on this graph), intersects that token set against every other
      employee's own tokenized skills (each side deduplicated via
      UNWIND + collect(DISTINCT ...) so a skill repeated across two
      properties isn't double-counted), and orders by intersection size
      descending — so the most-similar employees come first, each with their
      actual shared_skills listed, not buried in one long unranked sentence.
    - "who shares the most skills with X" / "most similar to X": the same
      ranked shape, narrowed via max(shared_skill_count) (not a plain
      ORDER BY ... LIMIT 1, which would silently drop tied top scorers) to
      only the top-scoring employee(s).
    - "at least N skills in common with X": the same ranked shape with an
      explicit WHERE shared_skill_count >= N cutoff.
    - "who shares <skill> with X": a targeted, deduplicated colleague lookup
      that excludes X themselves — never a pairwise enumeration of every
      (A, B) combination.
    - "list colleagues who share <skill> skills" with no named employee: the
      same plain deduplicated skill lookup as "who knows <skill>?", not a
      pairwise list either.

    Also added: a Job Title+Skill combo (exact-equality on Job Title, since
    "Software Engineer" and "Senior Software Engineer" are distinct values
    here), a second Manager+Skill lexical phrasing, a two-skill-AND+NOT
    boolean shape, and a Location+Skill-OR combo.

    Allocation business logic (CurrentProject.`Allocation %`): re-verified
    live against the current graph snapshot via MATCH (p:CurrentProject)
    RETURN keys(r) - Allocation %, Billable %, Non-Billable %, and PM are
    stored on the WORKS_ON relationship (NOT on CurrentProject), reached only via
    (e:Employee)-[r:WORKS_ON]->(p:CurrentProject), as strings with a
    trailing '%' (e.g. '100%', '75%'). An earlier version of this file
    predates this property's addition to the graph and contained
    "not available" placeholder examples for allocation questions - those
    have been replaced with real, verified Cypher now that the data exists,
    since leaving the old placeholder examples in place would directly
    contradict the new ones for the same USER INPUT text and confuse the
    retriever. Every numeric comparison goes through
    toInteger(replace(r.`Allocation %`, '%', '')) first - comparing the raw
    string (e.g. r.`Allocation %` > '50%') would sort lexicographically and
    silently give wrong results. Business rule applied throughout:
    = 100 -> Fully Allocated, > 0 AND < 100 -> Partially Allocated,
    = 0 -> Unallocated. Dedicated examples cover: pure allocation status,
    numeric thresholds (less-than/greater-than N%), counts, plain
    employee+project+allocation display, sorting by allocation, allocation
    combined with Skill / Department / Location / Manager / the literal
    "Bench" project name, and 3+ condition combinations (e.g.
    Location+Skill+Allocation, Department+Skill+Allocation, two-skill-AND+
    Allocation) - each its own verified shape rather than relying on the
    LLM to generalize a percentage-comparison query it hasn't seen.

    Fixed a reproduced bug in the "unallocated employees" example: the
    original query required a WORKS_ON relationship to exist (since it
    matched (e)-[r:WORKS_ON]->(p:CurrentProject) and then checked
    r.`Allocation %` = 0), so it could never find employees with NO
    current project at all - there is no relationship for the WHERE
    clause to evaluate, even though such employees are unambiguously
    "unallocated" (confirmed live: 0 records returned via this pattern,
    vs. 88 employees found by the router's own min/max_allocation filter,
    which sums allocation in Python and correctly treats zero projects as
    0%). Replaced with a query that combines both cases - no WORKS_ON
    relationship at all, OR an explicit WORKS_ON with `Allocation %` = 0 -
    verified live to return the same 88 employees the router finds.

    A second, independent layer of the same bug was found after the Cypher
    fix above still failed end-to-end through GraphRAG.search() despite the
    retriever now correctly returning all 88 records (confirmed directly via
    return_context=True - the records WERE present in context). The RETURN
    clause only produced a bare `employee` column with no accompanying
    status/label field, unlike every other allocation example (which all
    return an explicit `allocation`/`allocation_status` value). With nothing
    in the row itself to point to as evidence of "unallocated" status, the
    generation-step LLM refused to assert it and answered "the context does
    not contain information about allocation status" - even though the very
    fact of appearing in this result set was the evidence. Adding an
    explicit `'Unallocated' AS allocation_status` literal to the RETURN
    clause (matching the pattern the working examples already use) fixed
    it - confirmed via rag.search() end-to-end, not just the raw retriever.

    Full schema re-audit (CALL db.labels()/db.relationshipTypes()/
    db.propertyKeys(), plus per-label keys(n) and sample nodes) confirmed:
    Employee/Department/Location/CurrentProject/PreviousProject/Skill/Manager
    are the only labels with data - a separate `Previous Project` label (with
    a space, distinct from `PreviousProject`) exists but has zero nodes and
    zero relationships; it is dead schema, not used by any example. Location
    currently has exactly ONE real value ("Hyderabad") and Department has
    exactly six ("AiB & Automation", "Data & Analytics", "Delivery",
    "Modern Workplace", "Testing", "UI") - any question about a location or
    department outside these real values will correctly return zero rows
    (not a bug). No property was found, anywhere in this schema, named or
    resembling Bench Start Date/Bench Joined Date/Bench Since Date, nor any
    separate Bench node or Bench status field - confirming the bench business
    rule below. Every property referenced by every example was checked
    against this live property-key list before being added.

    Bench business logic (live-confirmed, not assumed): "Bench" is just a
    regular value of CurrentProject.`Current Project` (one such node exists,
    100% allocation, reached only via (Employee)-[:WORKS_ON]->(CurrentProject)
    like any other project) - there is no separate Bench node, label, or
    status field. Every Bench-matching example in this file uses
    toLower(p.`Current Project`) CONTAINS 'bench' (not exact '='), so a
    future project merely containing "bench" in its name is still recognized.
    A dedicated example also fixes a live-reproduced bug where "bench start
    date" questions were incorrectly mapped to PreviousProject.`Start Date`
    (PreviousProject only holds historical project dates, never bench dates)
    - see the "Bench date correction" section below and build_rag()'s seventh
    system-instructions clause for the two-layer fix (correct Cypher example
    + a generation-time guard in case of future one-shot generalization).

    Multi-hop business questions (Location+Manager, Department+WorkedOn,
    Location+Skill+Bench, Department+Skill+Bench, Location+Skill+Manager,
    Location+WorkedOn+Skill) each get their own verified example for the same
    reason as every other combination in this file - live-tested first via
    return_context=True to confirm each one already worked through
    generalization from existing two-hop examples, then added explicitly
    anyway so behavior doesn't depend on the LLM continuing to generalize
    correctly. Two additional skill examples (Power Apps, Power BI) lock in
    multi-word skill names as their own verified shapes.

    Rather than relying on the LLM to generalize a shape it hasn't seen:
    one-shot generalization from a similar-but-different example is the
    most common source of intermittent wrong/empty Cypher for relationship
    hops, boolean logic, counts, and ranking, so each shape gets its own
    explicit, verified-correct example. Every example uses toLower() on both
    sides of name/department/location/manager comparisons so matching is
    case-insensitive regardless of how the user capitalizes their question.
    """
    return Text2CypherRetriever(
        driver=driver,
        llm=llm,
        examples=[
            # --- Department (WORKS_IN) ---
            "USER INPUT: 'Who works in AiB & Automation?' "
            "QUERY: MATCH (e:Employee)-[:WORKS_IN]->(d:Department) "
            "WHERE toLower(d.Department) = toLower('AiB & Automation') "
            "RETURN e.`Full Name` AS employee, d.Department AS department",
            # --- Role (plain Employee property, no relationship hop) ---
            "USER INPUT: \"What is Chandana J's role?\" "
            "QUERY: MATCH (e:Employee) WHERE toLower(e.`Full Name`) = toLower('Chandana J') "
            "RETURN e.`Full Name` AS employee, e.`Job Title` AS role, "
            "e.`Employee Number` AS employee_id",
            # --- Manager (REPORTS_TO), employee -> manager direction ---
            "USER INPUT: \"who is chandana j's manager\" "
            "QUERY: MATCH (e:Employee)-[:REPORTS_TO]->(m:Manager) "
            "WHERE toLower(e.`Full Name`) = toLower('chandana j') "
            "RETURN e.`Full Name` AS employee, m.`Reporting To` AS manager",
            # --- Manager (REPORTS_TO), manager -> employees direction ---
            "USER INPUT: 'who reports to anil kumar reddy aduri' "
            "QUERY: MATCH (e:Employee)-[:REPORTS_TO]->(m:Manager) "
            "WHERE toLower(m.`Reporting To`) = toLower('anil kumar reddy aduri') "
            "RETURN e.`Full Name` AS employee, m.`Reporting To` AS manager",
            # --- Skills (HAS_SKILL), employee -> full skill profile ---
            "USER INPUT: 'what skills does ora vaibhav have' "
            "QUERY: MATCH (e:Employee)-[:HAS_SKILL]->(s:Skill) "
            "WHERE toLower(e.`Full Name`) = toLower('ora vaibhav') "
            "RETURN e.`Full Name` AS employee, s.`Primary Skill` AS primary_skill, "
            "s.`Secondary Skill` AS secondary_skill, s.`Trained Skill` AS trained_skill",
            # --- Skills (HAS_SKILL), single skill -> employees (checks all 3 properties) ---
            "USER INPUT: 'Who knows Python?' "
            "QUERY: MATCH (e:Employee)-[:HAS_SKILL]->(s:Skill) "
            "WHERE toLower(s.`Primary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('Python') "
            "RETURN DISTINCT e.`Full Name` AS employee, 'Python' AS matched_skill",
            # --- Skills AND: two skills required together (same Skill node, AND of two OR-groups) ---
            "USER INPUT: 'Who knows React and Python?' "
            "QUERY: MATCH (e:Employee)-[:HAS_SKILL]->(s:Skill) "
            "WHERE (toLower(s.`Primary Skill`) CONTAINS toLower('React') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('React') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('React')) "
            "AND (toLower(s.`Primary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('Python')) "
            "RETURN DISTINCT e.`Full Name` AS employee, 'React and Python' AS matched_skills",
            # --- Skills OR: either skill matches ---
            "USER INPUT: 'Who knows Python or React?' "
            "QUERY: MATCH (e:Employee)-[:HAS_SKILL]->(s:Skill) "
            "WHERE toLower(s.`Primary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Primary Skill`) CONTAINS toLower('React') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('React') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('React') "
            "RETURN DISTINCT e.`Full Name` AS employee, 'Python or React' AS matched_skills",
            # --- Skills restricted to ONE property: Trained Skill only ---
            "USER INPUT: 'Who has Microsoft Copilot as a trained skill?' "
            "QUERY: MATCH (e:Employee)-[:HAS_SKILL]->(s:Skill) "
            "WHERE toLower(s.`Trained Skill`) CONTAINS toLower('Microsoft Copilot') "
            "RETURN e.`Full Name` AS employee, s.`Trained Skill` AS trained_skill",
            # --- Skills restricted to TWO properties, excluding Trained Skill ---
            "USER INPUT: 'Who has Python as a primary or secondary skill?' "
            "QUERY: MATCH (e:Employee)-[:HAS_SKILL]->(s:Skill) "
            "WHERE toLower(s.`Primary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('Python') "
            "RETURN e.`Full Name` AS employee, s.`Primary Skill` AS primary_skill, "
            "s.`Secondary Skill` AS secondary_skill",
            # --- Department + Skill combined (two relationship hops, AND'd) ---
            "USER INPUT: 'Who works in AiB & Automation and knows Python?' "
            "QUERY: MATCH (e:Employee)-[:WORKS_IN]->(d:Department) "
            "MATCH (e)-[:HAS_SKILL]->(s:Skill) "
            "WHERE toLower(d.Department) = toLower('AiB & Automation') "
            "AND (toLower(s.`Primary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('Python')) "
            "RETURN DISTINCT e.`Full Name` AS employee, d.Department AS department, "
            "'Python' AS matched_skill",
            # --- Location + Skill combined ---
            "USER INPUT: 'Who works in Hyderabad and knows React?' "
            "QUERY: MATCH (e:Employee)-[:LOCATED_IN]->(l:Location) "
            "MATCH (e)-[:HAS_SKILL]->(s:Skill) "
            "WHERE toLower(l.Location) = toLower('Hyderabad') "
            "AND (toLower(s.`Primary Skill`) CONTAINS toLower('React') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('React') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('React')) "
            "RETURN DISTINCT e.`Full Name` AS employee, l.Location AS location, "
            "'React' AS matched_skill",
            # --- Location alone (LOCATED_IN) ---
            "USER INPUT: 'Which employees are in Hyderabad?' "
            "QUERY: MATCH (e:Employee)-[:LOCATED_IN]->(l:Location) "
            "WHERE toLower(l.Location) = toLower('Hyderabad') "
            "RETURN e.`Full Name` AS employee, l.Location AS location",
            # --- Current project (WORKS_ON). Bench is identified via CurrentProject
            #     using CONTAINS, not exact equality - verified live that "Bench" is a
            #     real `Current Project` value reached only through
            #     (Employee)-[:WORKS_ON]->(CurrentProject), with NO separate Bench node
            #     or Bench status field anywhere in this schema (confirmed via
            #     db.propertyKeys()). CONTAINS is used instead of '=' so this also
            #     matches any future project name that merely contains "bench" (e.g.
            #     "Internal Bench Pool"), per the bench business rule. ---
            "USER INPUT: 'Who works on Bench?' "
            "QUERY: MATCH (e:Employee)-[:WORKS_ON]->(p:CurrentProject) "
            "WHERE toLower(p.`Current Project`) CONTAINS 'bench' "
            "RETURN e.`Full Name` AS employee, p.`Current Project` AS current_project",
            # --- Previous project (WORKED_ON), employee -> their history ---
            "USER INPUT: 'What previous projects has Chandana J worked on?' "
            "QUERY: MATCH (e:Employee)-[:WORKED_ON]->(p:PreviousProject) "
            "WHERE toLower(e.`Full Name`) = toLower('Chandana J') "
            "RETURN e.`Full Name` AS employee, p.`Project Name` AS previous_project, "
            "p.Client AS client, p.Role AS role_on_project",
            # --- Previous project (WORKED_ON), project -> employees who worked on it ---
            "USER INPUT: 'Which employees previously worked on FAB AIDA?' "
            "QUERY: MATCH (e:Employee)-[:WORKED_ON]->(p:PreviousProject) "
            "WHERE toLower(p.`Project Name`) = toLower('FAB AIDA') "
            "RETURN DISTINCT e.`Full Name` AS employee, p.`Project Name` AS previous_project",
            # --- Department + Location combined ---
            "USER INPUT: 'Who works in AiB & Automation and is located in Hyderabad?' "
            "QUERY: MATCH (e:Employee)-[:WORKS_IN]->(d:Department) "
            "MATCH (e)-[:LOCATED_IN]->(l:Location) "
            "WHERE toLower(d.Department) = toLower('AiB & Automation') "
            "AND toLower(l.Location) = toLower('Hyderabad') "
            "RETURN DISTINCT e.`Full Name` AS employee, d.Department AS department, "
            "l.Location AS location",
            # --- Department + Manager combined ---
            "USER INPUT: 'Who works in AiB & Automation and reports to Anil Kumar Reddy Aduri?' "
            "QUERY: MATCH (e:Employee)-[:WORKS_IN]->(d:Department) "
            "MATCH (e)-[:REPORTS_TO]->(m:Manager) "
            "WHERE toLower(d.Department) = toLower('AiB & Automation') "
            "AND toLower(m.`Reporting To`) = toLower('Anil Kumar Reddy Aduri') "
            "RETURN DISTINCT e.`Full Name` AS employee, d.Department AS department, "
            "m.`Reporting To` AS manager",
            # --- Employee profile: full structured profile across every relationship ---
            "USER INPUT: 'Tell me about Chandana J' "
            "QUERY: MATCH (e:Employee) WHERE toLower(e.`Full Name`) = toLower('Chandana J') "
            "OPTIONAL MATCH (e)-[:WORKS_IN]->(d:Department) "
            "OPTIONAL MATCH (e)-[:REPORTS_TO]->(m:Manager) "
            "OPTIONAL MATCH (e)-[:WORKS_ON]->(p:CurrentProject) "
            "OPTIONAL MATCH (e)-[:HAS_SKILL]->(s:Skill) "
            "OPTIONAL MATCH (e)-[:LOCATED_IN]->(l:Location) "
            "RETURN e.`Full Name` AS employee, e.`Employee Number` AS employee_id, "
            "e.`Job Title` AS role, d.Department AS department, m.`Reporting To` AS manager, "
            "l.Location AS location, p.`Current Project` AS current_project, "
            "e.`Total Experience` AS total_experience, e.`Internal Experience` AS internal_experience, "
            "e.`Work Email` AS work_email, "
            "collect(DISTINCT s.`Primary Skill`) AS primary_skills, "
            "collect(DISTINCT s.`Secondary Skill`) AS secondary_skills, "
            "collect(DISTINCT s.`Trained Skill`) AS trained_skills",
            # --- Employee summary: same full profile shape, phrased as a summary request ---
            "USER INPUT: 'Give me a summary of Ora Vaibhav' "
            "QUERY: MATCH (e:Employee) WHERE toLower(e.`Full Name`) = toLower('Ora Vaibhav') "
            "OPTIONAL MATCH (e)-[:WORKS_IN]->(d:Department) "
            "OPTIONAL MATCH (e)-[:REPORTS_TO]->(m:Manager) "
            "OPTIONAL MATCH (e)-[:WORKS_ON]->(p:CurrentProject) "
            "OPTIONAL MATCH (e)-[:HAS_SKILL]->(s:Skill) "
            "OPTIONAL MATCH (e)-[:LOCATED_IN]->(l:Location) "
            "RETURN e.`Full Name` AS employee, e.`Employee Number` AS employee_id, "
            "e.`Job Title` AS role, d.Department AS department, m.`Reporting To` AS manager, "
            "l.Location AS location, p.`Current Project` AS current_project, "
            "e.`Total Experience` AS total_experience, e.`Internal Experience` AS internal_experience, "
            "e.`Work Email` AS work_email, "
            "collect(DISTINCT s.`Primary Skill`) AS primary_skills, "
            "collect(DISTINCT s.`Secondary Skill`) AS secondary_skills, "
            "collect(DISTINCT s.`Trained Skill`) AS trained_skills",
            # --- Count: employees matching a skill (count paired with a label field —
            #     a bare COUNT with no other field isn't self-describing, same issue
            #     documented above for filtered name-only results) ---
            "USER INPUT: 'How many employees know Python?' "
            "QUERY: MATCH (e:Employee)-[:HAS_SKILL]->(s:Skill) "
            "WHERE toLower(s.`Primary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('Python') "
            "RETURN 'Python' AS skill, COUNT(DISTINCT e) AS count_of_employees",
            # --- Count: employees matching a department ---
            "USER INPUT: 'How many employees work in AiB & Automation?' "
            "QUERY: MATCH (e:Employee)-[:WORKS_IN]->(d:Department) "
            "WHERE toLower(d.Department) = toLower('AiB & Automation') "
            "RETURN d.Department AS department, COUNT(DISTINCT e) AS count_of_employees",
            # --- Count: employees reporting to a manager ---
            "USER INPUT: 'How many employees report to Anil Kumar Reddy Aduri?' "
            "QUERY: MATCH (e:Employee)-[:REPORTS_TO]->(m:Manager) "
            "WHERE toLower(m.`Reporting To`) = toLower('Anil Kumar Reddy Aduri') "
            "RETURN m.`Reporting To` AS manager, COUNT(DISTINCT e) AS count_of_employees",
            # --- Project membership: employees currently on a given project (distinct phrasing) ---
            "USER INPUT: 'Who is part of the Bench project?' "
            "QUERY: MATCH (e:Employee)-[:WORKS_ON]->(p:CurrentProject) "
            "WHERE toLower(p.`Current Project`) CONTAINS 'bench' "
            "RETURN e.`Full Name` AS employee, p.`Current Project` AS current_project",
            # --- Employee profile: "Who is X" phrasing (same full-profile shape, new
            #     lexical pattern so it isn't confused with a relationship question) ---
            "USER INPUT: 'Who is P Siva Krishna?' "
            "QUERY: MATCH (e:Employee) WHERE toLower(e.`Full Name`) = toLower('P Siva Krishna') "
            "OPTIONAL MATCH (e)-[:WORKS_IN]->(d:Department) "
            "OPTIONAL MATCH (e)-[:REPORTS_TO]->(m:Manager) "
            "OPTIONAL MATCH (e)-[:WORKS_ON]->(p:CurrentProject) "
            "OPTIONAL MATCH (e)-[:HAS_SKILL]->(s:Skill) "
            "OPTIONAL MATCH (e)-[:LOCATED_IN]->(l:Location) "
            "RETURN e.`Full Name` AS employee, e.`Employee Number` AS employee_id, "
            "e.`Job Title` AS role, d.Department AS department, m.`Reporting To` AS manager, "
            "l.Location AS location, p.`Current Project` AS current_project, "
            "e.`Total Experience` AS total_experience, e.`Internal Experience` AS internal_experience, "
            "e.`Work Email` AS work_email, "
            "collect(DISTINCT s.`Primary Skill`) AS primary_skills, "
            "collect(DISTINCT s.`Secondary Skill`) AS secondary_skills, "
            "collect(DISTINCT s.`Trained Skill`) AS trained_skills",
            # --- Manager team: "show X's team" phrasing (same reverse-REPORTS_TO shape
            #     as the existing "who reports to" example, new wording) ---
            "USER INPUT: \"Show Anil Kumar Reddy Aduri's team\" "
            "QUERY: MATCH (e:Employee)-[:REPORTS_TO]->(m:Manager) "
            "WHERE toLower(m.`Reporting To`) = toLower('Anil Kumar Reddy Aduri') "
            "RETURN e.`Full Name` AS employee, m.`Reporting To` AS manager",
            # --- Reporting manager / manager: ALWAYS uses REPORTS_TO -> Manager.`Reporting To`.
            #     CurrentProject.`Reporting Manager` has been removed from the graph.
            #     Questions about "reporting manager", "manager", "reports to" ALL
            #     use this shape — never read from CurrentProject for manager questions. ---
            "USER INPUT: \"Who is P Siva Krishna's reporting manager?\" "
            "QUERY: MATCH (e:Employee)-[:REPORTS_TO]->(m:Manager) "
            "WHERE toLower(e.`Full Name`) = toLower('P Siva Krishna') "
            "RETURN e.`Full Name` AS employee, m.`Reporting To` AS manager",
            "USER INPUT: \"Who is Shivani Mahapatra's manager?\" "
            "QUERY: MATCH (e:Employee)-[:REPORTS_TO]->(m:Manager) "
            "WHERE toLower(e.`Full Name`) = toLower('Shivani Mahapatra') "
            "RETURN e.`Full Name` AS employee, m.`Reporting To` AS manager",
            # --- Work email: "email" / "work email" / "official email" are ALL synonyms
            #     for Employee.`Work Email`. Never read Employee.`Email` here — that
            #     property is only a fallback used programmatically when Work Email
            #     itself is null, not part of the primary Cypher shape. ---
            "USER INPUT: \"What is Chandana J's work email?\" "
            "QUERY: MATCH (e:Employee) WHERE toLower(e.`Full Name`) = toLower('Chandana J') "
            "RETURN e.`Full Name` AS employee, e.`Work Email` AS work_email",
            "USER INPUT: \"What is Chandana J's email?\" "
            "QUERY: MATCH (e:Employee) WHERE toLower(e.`Full Name`) = toLower('Chandana J') "
            "RETURN e.`Full Name` AS employee, e.`Work Email` AS work_email",
            "USER INPUT: \"Show Ora Vaibhav's official email\" "
            "QUERY: MATCH (e:Employee) WHERE toLower(e.`Full Name`) = toLower('Ora Vaibhav') "
            "RETURN e.`Full Name` AS employee, e.`Work Email` AS work_email",
            # --- PM (Project Manager): ALWAYS uses WORKS_ON relationship variable r.
            #     PM is stored on the WORKS_ON relationship (r.PM), NOT on the
            #     CurrentProject node. An employee can have multiple current projects so
            #     collect() returns all projects with their PM. ---
            "USER INPUT: \"Who is P Siva Krishna's PM?\" "
            "QUERY: MATCH (e:Employee) "
            "WHERE toLower(e.`Full Name`) = toLower('P Siva Krishna') "
            "OPTIONAL MATCH (e)-[r:WORKS_ON]->(p:CurrentProject) "
            "RETURN e.`Full Name` AS employee, "
            "collect({project_name: p.`Current Project`, project_number: p.`Project Number`, pm: r.PM}) AS projects",
            "USER INPUT: \"Who is the project manager of Shivani Mahapatra?\" "
            "QUERY: MATCH (e:Employee) "
            "WHERE toLower(e.`Full Name`) = toLower('Shivani Mahapatra') "
            "OPTIONAL MATCH (e)-[r:WORKS_ON]->(p:CurrentProject) "
            "RETURN e.`Full Name` AS employee, "
            "collect({project_name: p.`Current Project`, project_number: p.`Project Number`, pm: r.PM}) AS projects",
            # --- PM filtered by project: r.PM from the WORKS_ON relationship ---
            "USER INPUT: 'Show PMs on Suntory-SunnyBot' "
            "QUERY: MATCH (e:Employee)-[r:WORKS_ON]->(p:CurrentProject) "
            "WHERE toLower(p.`Current Project`) = toLower('Suntory-SunnyBot') "
            "RETURN e.`Full Name` AS employee, p.`Current Project` AS project_name, "
            "p.`Project Number` AS project_number, r.PM AS pm "
            "ORDER BY employee",
            "USER INPUT: 'Show PMs on FAB AIDA' "
            "QUERY: MATCH (e:Employee)-[r:WORKS_ON]->(p:CurrentProject) "
            "WHERE toLower(p.`Current Project`) = toLower('FAB AIDA') "
            "RETURN e.`Full Name` AS employee, p.`Current Project` AS project_name, "
            "p.`Project Number` AS project_number, r.PM AS pm "
            "ORDER BY employee",
            "USER INPUT: 'Show project managers on Bench' "
            "QUERY: MATCH (e:Employee)-[r:WORKS_ON]->(p:CurrentProject) "
            "WHERE toLower(p.`Current Project`) CONTAINS 'bench' "
            "RETURN e.`Full Name` AS employee, p.`Current Project` AS project_name, "
            "p.`Project Number` AS project_number, r.PM AS pm "
            "ORDER BY employee",
            # --- Allocation for a specific employee: r.`Allocation %` from WORKS_ON ---
            "USER INPUT: \"What is P Siva Krishna's allocation?\" "
            "QUERY: MATCH (e:Employee) "
            "WHERE toLower(e.`Full Name`) = toLower('P Siva Krishna') "
            "OPTIONAL MATCH (e)-[r:WORKS_ON]->(p:CurrentProject) "
            "RETURN e.`Full Name` AS employee, "
            "collect({project_name: p.`Current Project`, project_number: p.`Project Number`, "
            "allocation: r.`Allocation %`, billable: r.`Billable %`, non_billable: r.`Non-Billable %`, pm: r.PM}) AS projects",
            "USER INPUT: \"What is Shivani Mahapatra's allocation?\" "
            "QUERY: MATCH (e:Employee) "
            "WHERE toLower(e.`Full Name`) = toLower('Shivani Mahapatra') "
            "OPTIONAL MATCH (e)-[r:WORKS_ON]->(p:CurrentProject) "
            "RETURN e.`Full Name` AS employee, "
            "collect({project_name: p.`Current Project`, project_number: p.`Project Number`, "
            "allocation: r.`Allocation %`, billable: r.`Billable %`, non_billable: r.`Non-Billable %`, pm: r.PM}) AS projects",
            # --- Allocation filtered by project: r.`Allocation %` from WORKS_ON ---
            "USER INPUT: 'Show allocation percentages on Suntory-SunnyBot' "
            "QUERY: MATCH (e:Employee)-[r:WORKS_ON]->(p:CurrentProject) "
            "WHERE toLower(p.`Current Project`) = toLower('Suntory-SunnyBot') "
            "RETURN e.`Full Name` AS employee, p.`Current Project` AS project_name, "
            "p.`Project Number` AS project_number, r.`Allocation %` AS allocation, "
            "r.`Billable %` AS billable, r.`Non-Billable %` AS non_billable, r.PM AS pm "
            "ORDER BY employee",
            # --- Department, reverse direction: employee -> their single department
            #     (distinct from the group "who works in X" lookup above) ---
            "USER INPUT: 'Which department does Chandana J belong to?' "
            "QUERY: MATCH (e:Employee)-[:WORKS_IN]->(d:Department) "
            "WHERE toLower(e.`Full Name`) = toLower('Chandana J') "
            "RETURN e.`Full Name` AS employee, d.Department AS department",
            # --- Current project, reverse direction: employee -> their single current
            #     project (distinct from the group "who works on X" lookup above) ---
            "USER INPUT: 'What project is Chandana J working on?' "
            "QUERY: MATCH (e:Employee)-[:WORKS_ON]->(p:CurrentProject) "
            "WHERE toLower(e.`Full Name`) = toLower('Chandana J') "
            "RETURN e.`Full Name` AS employee, p.`Current Project` AS current_project",
            # --- Coworkers on the same current project (self-join through the shared
            #     CurrentProject node, excluding the named employee) ---
            "USER INPUT: 'List employees working on the same project as Chandana J' "
            "QUERY: MATCH (e:Employee)-[:WORKS_ON]->(p:CurrentProject)<-[:WORKS_ON]-(peer:Employee) "
            "WHERE toLower(e.`Full Name`) = toLower('Chandana J') AND e <> peer "
            "RETURN DISTINCT peer.`Full Name` AS employee, p.`Current Project` AS current_project",
            # --- Skill boolean NOT: required skill present, excluded skill absent,
            #     each checked across all three skill properties ---
            "USER INPUT: 'Who knows Python but not Angular?' "
            "QUERY: MATCH (e:Employee)-[:HAS_SKILL]->(s:Skill) "
            "WHERE (toLower(s.`Primary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('Python')) "
            "AND NOT (toLower(s.`Primary Skill`) CONTAINS toLower('Angular') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('Angular') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('Angular')) "
            "RETURN DISTINCT e.`Full Name` AS employee, "
            "'Python but not Angular' AS matched_skills",
            # --- Skill boolean (OR-group) AND NOT: either of two skills required, a
            #     third skill excluded — distinct from the single-skill NOT example above
            #     because the required side is itself an OR, not a single skill ---
            "USER INPUT: 'Who knows Java or Spring but not Hibernate?' "
            "QUERY: MATCH (e:Employee)-[:HAS_SKILL]->(s:Skill) "
            "WHERE (toLower(s.`Primary Skill`) CONTAINS toLower('Java') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('Java') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('Java') "
            "OR toLower(s.`Primary Skill`) CONTAINS toLower('Spring') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('Spring') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('Spring')) "
            "AND NOT (toLower(s.`Primary Skill`) CONTAINS toLower('Hibernate') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('Hibernate') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('Hibernate')) "
            "RETURN DISTINCT e.`Full Name` AS employee, "
            "'Java or Spring but not Hibernate' AS matched_skills",
            # --- Skill boolean: three skills all required (AND of three OR-groups) —
            #     distinct from the existing two-skill AND example ---
            "USER INPUT: 'Who has Python, SQL, and JavaScript skills?' "
            "QUERY: MATCH (e:Employee)-[:HAS_SKILL]->(s:Skill) "
            "WHERE (toLower(s.`Primary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('Python')) "
            "AND (toLower(s.`Primary Skill`) CONTAINS toLower('SQL') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('SQL') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('SQL')) "
            "AND (toLower(s.`Primary Skill`) CONTAINS toLower('JavaScript') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('JavaScript') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('JavaScript')) "
            "RETURN DISTINCT e.`Full Name` AS employee, "
            "'Python, SQL, and JavaScript' AS matched_skills",
            # --- Manager + Skill combined (two relationship hops, AND'd — same pattern
            #     as the existing Department+Skill / Location+Skill combinations) ---
            "USER INPUT: 'Which employees under Anil Kumar Reddy Aduri know Python?' "
            "QUERY: MATCH (e:Employee)-[:REPORTS_TO]->(m:Manager) "
            "MATCH (e)-[:HAS_SKILL]->(s:Skill) "
            "WHERE toLower(m.`Reporting To`) = toLower('Anil Kumar Reddy Aduri') "
            "AND (toLower(s.`Primary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('Python')) "
            "RETURN DISTINCT e.`Full Name` AS employee, m.`Reporting To` AS manager, "
            "'Python' AS matched_skill",
            # --- Similar skills, RANKED by shared-skill count (highest first), with the
            #     actual shared skills listed per employee. NOTE: each employee has their
            #     OWN private Skill node in this graph (verified live — no Skill node is
            #     ever referenced by more than one employee), so a same-node join like
            #     (e)-[:HAS_SKILL]->(s)<-[:HAS_SKILL]-(peer) always returns zero rows here.
            #     Instead: split the target's and each peer's comma-separated Primary/
            #     Secondary/Trained Skill values into individual lower-cased tokens
            #     (dropping blanks and the 'NA' placeholder, deduplicating each side via
            #     UNWIND + collect(DISTINCT ...) so a skill repeated across two of the
            #     three properties isn't double-counted), intersect the two token lists,
            #     and order by the intersection size descending. This single shape covers
            #     both "show employees with similar skills to X" and "find employees
            #     similar to X" — they only differ in wording, not in the query needed. ---
            "USER INPUT: 'Show employees with similar skills to Chandana J' "
            "QUERY: MATCH (e:Employee)-[:HAS_SKILL]->(s:Skill) "
            "WHERE toLower(e.`Full Name`) = toLower('Chandana J') "
            "WITH e, [x IN split(toLower(coalesce(s.`Primary Skill`, '') + ',' "
            "+ coalesce(s.`Secondary Skill`, '') + ',' + coalesce(s.`Trained Skill`, '')), ',') "
            "| trim(x)] AS raw_target "
            "UNWIND raw_target AS rt "
            "WITH e, collect(DISTINCT rt) AS deduped_target "
            "WITH e, [x IN deduped_target WHERE x <> '' AND x <> 'na'] AS target_skills "
            "MATCH (peer:Employee)-[:HAS_SKILL]->(ps:Skill) WHERE peer <> e "
            "WITH target_skills, peer, [x IN split(toLower(coalesce(ps.`Primary Skill`, '') "
            "+ ',' + coalesce(ps.`Secondary Skill`, '') + ',' + coalesce(ps.`Trained Skill`, '')), "
            "',') | trim(x)] AS raw_peer "
            "UNWIND raw_peer AS rp "
            "WITH target_skills, peer, collect(DISTINCT rp) AS deduped_peer "
            "WITH peer, [skill IN target_skills WHERE skill IN deduped_peer] AS shared_skills "
            "WHERE size(shared_skills) > 0 "
            "RETURN 'Chandana J' AS compared_to, peer.`Full Name` AS employee, shared_skills, "
            "size(shared_skills) AS shared_skill_count "
            "ORDER BY shared_skill_count DESC",
            # --- Same ranked shared-skill shape, second lexical phrasing ("find employees
            #     similar to X" instead of "similar skills to X") to reinforce that both
            #     map to the identical query, not a different one. ---
            "USER INPUT: 'Find employees similar to Ora Vaibhav' "
            "QUERY: MATCH (e:Employee)-[:HAS_SKILL]->(s:Skill) "
            "WHERE toLower(e.`Full Name`) = toLower('Ora Vaibhav') "
            "WITH e, [x IN split(toLower(coalesce(s.`Primary Skill`, '') + ',' "
            "+ coalesce(s.`Secondary Skill`, '') + ',' + coalesce(s.`Trained Skill`, '')), ',') "
            "| trim(x)] AS raw_target "
            "UNWIND raw_target AS rt "
            "WITH e, collect(DISTINCT rt) AS deduped_target "
            "WITH e, [x IN deduped_target WHERE x <> '' AND x <> 'na'] AS target_skills "
            "MATCH (peer:Employee)-[:HAS_SKILL]->(ps:Skill) WHERE peer <> e "
            "WITH target_skills, peer, [x IN split(toLower(coalesce(ps.`Primary Skill`, '') "
            "+ ',' + coalesce(ps.`Secondary Skill`, '') + ',' + coalesce(ps.`Trained Skill`, '')), "
            "',') | trim(x)] AS raw_peer "
            "UNWIND raw_peer AS rp "
            "WITH target_skills, peer, collect(DISTINCT rp) AS deduped_peer "
            "WITH peer, [skill IN target_skills WHERE skill IN deduped_peer] AS shared_skills "
            "WHERE size(shared_skills) > 0 "
            "RETURN 'Ora Vaibhav' AS compared_to, peer.`Full Name` AS employee, shared_skills, "
            "size(shared_skills) AS shared_skill_count "
            "ORDER BY shared_skill_count DESC",
            # --- "Most similar" / "shares the most skills" — same ranked shape, but
            #     reduced to only the top shared_skill_count (computed via max(), so ties
            #     are all included rather than arbitrarily keeping just one row). ---
            "USER INPUT: 'Who shares the most skills with Chandana J?' "
            "QUERY: MATCH (e:Employee)-[:HAS_SKILL]->(s:Skill) "
            "WHERE toLower(e.`Full Name`) = toLower('Chandana J') "
            "WITH e, [x IN split(toLower(coalesce(s.`Primary Skill`, '') + ',' "
            "+ coalesce(s.`Secondary Skill`, '') + ',' + coalesce(s.`Trained Skill`, '')), ',') "
            "| trim(x)] AS raw_target "
            "UNWIND raw_target AS rt "
            "WITH e, collect(DISTINCT rt) AS deduped_target "
            "WITH e, [x IN deduped_target WHERE x <> '' AND x <> 'na'] AS target_skills "
            "MATCH (peer:Employee)-[:HAS_SKILL]->(ps:Skill) WHERE peer <> e "
            "WITH target_skills, peer, [x IN split(toLower(coalesce(ps.`Primary Skill`, '') "
            "+ ',' + coalesce(ps.`Secondary Skill`, '') + ',' + coalesce(ps.`Trained Skill`, '')), "
            "',') | trim(x)] AS raw_peer "
            "UNWIND raw_peer AS rp "
            "WITH target_skills, peer, collect(DISTINCT rp) AS deduped_peer "
            "WITH peer, [skill IN target_skills WHERE skill IN deduped_peer] AS shared_skills "
            "WITH peer, shared_skills, size(shared_skills) AS shared_skill_count "
            "WHERE shared_skill_count > 0 "
            "WITH collect({employee: peer.`Full Name`, shared_skills: shared_skills, "
            "shared_skill_count: shared_skill_count}) AS matches, max(shared_skill_count) AS top_count "
            "UNWIND matches AS match "
            "WITH match, top_count WHERE match.shared_skill_count = top_count "
            "RETURN 'Chandana J' AS compared_to, match.employee AS employee, "
            "match.shared_skills AS shared_skills, match.shared_skill_count AS shared_skill_count",
            # --- Threshold: only peers with at least N shared skills (N substituted from
            #     the question — same ranked shape with an explicit count cutoff). ---
            "USER INPUT: 'Who has at least 3 skills in common with Chandana J?' "
            "QUERY: MATCH (e:Employee)-[:HAS_SKILL]->(s:Skill) "
            "WHERE toLower(e.`Full Name`) = toLower('Chandana J') "
            "WITH e, [x IN split(toLower(coalesce(s.`Primary Skill`, '') + ',' "
            "+ coalesce(s.`Secondary Skill`, '') + ',' + coalesce(s.`Trained Skill`, '')), ',') "
            "| trim(x)] AS raw_target "
            "UNWIND raw_target AS rt "
            "WITH e, collect(DISTINCT rt) AS deduped_target "
            "WITH e, [x IN deduped_target WHERE x <> '' AND x <> 'na'] AS target_skills "
            "MATCH (peer:Employee)-[:HAS_SKILL]->(ps:Skill) WHERE peer <> e "
            "WITH target_skills, peer, [x IN split(toLower(coalesce(ps.`Primary Skill`, '') "
            "+ ',' + coalesce(ps.`Secondary Skill`, '') + ',' + coalesce(ps.`Trained Skill`, '')), "
            "',') | trim(x)] AS raw_peer "
            "UNWIND raw_peer AS rp "
            "WITH target_skills, peer, collect(DISTINCT rp) AS deduped_peer "
            "WITH peer, [skill IN target_skills WHERE skill IN deduped_peer] AS shared_skills "
            "WITH peer, shared_skills, size(shared_skills) AS shared_skill_count "
            "WHERE shared_skill_count >= 3 "
            "RETURN 'Chandana J' AS compared_to, peer.`Full Name` AS employee, "
            "shared_skills, shared_skill_count "
            "ORDER BY shared_skill_count DESC",
            # --- Targeted skill sharing: colleagues who have a specific named skill,
            #     excluding the named target employee themselves. This is the correct
            #     shape for "who shares Python skills WITH <name>" — a deduplicated list
            #     of OTHER people who also have that skill, never a pairwise enumeration
            #     of every (A, B) combination. ---
            "USER INPUT: 'Who shares Python skills with Chandana J?' "
            "QUERY: MATCH (target:Employee) WHERE toLower(target.`Full Name`) = toLower('Chandana J') "
            "MATCH (peer:Employee)-[:HAS_SKILL]->(s:Skill) "
            "WHERE peer <> target "
            "AND (toLower(s.`Primary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('Python')) "
            "RETURN DISTINCT peer.`Full Name` AS employee, 'Python' AS shared_skill",
            # --- Untargeted skill sharing: "list colleagues who share X skills" with no
            #     named employee is just the plain deduplicated skill lookup (same shape
            #     as the existing 'Who knows Python?' example) — NOT a pairwise list of
            #     every (A, B) combination of people who both have the skill. ---
            "USER INPUT: 'List colleagues who share Python skills' "
            "QUERY: MATCH (e:Employee)-[:HAS_SKILL]->(s:Skill) "
            "WHERE toLower(s.`Primary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('Python') "
            "RETURN DISTINCT e.`Full Name` AS employee, 'Python' AS shared_skill",
            # --- Exploratory: skill lookup with a multi-word skill name (same shape as
            #     the single-skill 'Who knows Python?' example, different skill value) ---
            "USER INPUT: 'Find employees with Generative AI skills' "
            "QUERY: MATCH (e:Employee)-[:HAS_SKILL]->(s:Skill) "
            "WHERE toLower(s.`Primary Skill`) CONTAINS toLower('Generative AI') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('Generative AI') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('Generative AI') "
            "RETURN DISTINCT e.`Full Name` AS employee, 'Generative AI' AS matched_skill",
            # --- Exploratory: same skill value required on BOTH Primary Skill and
            #     Secondary Skill of the same Skill node (distinct from the OR-restricted
            #     'primary or secondary' example above, which only requires either one) ---
            "USER INPUT: 'Which employees have both primary and secondary Python-related skills?' "
            "QUERY: MATCH (e:Employee)-[:HAS_SKILL]->(s:Skill) "
            "WHERE toLower(s.`Primary Skill`) CONTAINS toLower('Python') "
            "AND toLower(s.`Secondary Skill`) CONTAINS toLower('Python') "
            "RETURN e.`Full Name` AS employee, s.`Primary Skill` AS primary_skill, "
            "s.`Secondary Skill` AS secondary_skill",
            # --- Job Title + Skill combined (plain Employee property + relationship hop,
            #     same two-hop-AND pattern as Department+Skill/Location+Skill above).
            #     Job Title is matched with exact equality (not CONTAINS) so 'Software
            #     Engineer' does not also match 'Senior Software Engineer' — verified live
            #     that both are distinct values on this graph. ---
            "USER INPUT: 'Find Software Engineers with Generative AI skills' "
            "QUERY: MATCH (e:Employee)-[:HAS_SKILL]->(s:Skill) "
            "WHERE toLower(e.`Job Title`) = toLower('Software Engineer') "
            "AND (toLower(s.`Primary Skill`) CONTAINS toLower('Generative AI') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('Generative AI') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('Generative AI')) "
            "RETURN DISTINCT e.`Full Name` AS employee, e.`Job Title` AS role, "
            "'Generative AI' AS matched_skill",
            # --- Manager + Skill, alternate phrasing ("who reports to X and knows Y?")
            #     reinforcing the existing Manager+Skill example with a second lexical
            #     pattern, the same way Department+Skill questions are phrased two ways
            #     elsewhere in this file. ---
            "USER INPUT: 'Who reports to Anil Kumar Reddy Aduri and knows Python?' "
            "QUERY: MATCH (e:Employee)-[:REPORTS_TO]->(m:Manager) "
            "MATCH (e)-[:HAS_SKILL]->(s:Skill) "
            "WHERE toLower(m.`Reporting To`) = toLower('Anil Kumar Reddy Aduri') "
            "AND (toLower(s.`Primary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('Python')) "
            "RETURN DISTINCT e.`Full Name` AS employee, m.`Reporting To` AS manager, "
            "'Python' AS matched_skill",
            # --- Skill boolean: two-AND + NOT (two required skills, one excluded) —
            #     distinct from the existing single-skill-NOT and OR-group-NOT examples,
            #     because the required side is itself a two-skill AND, not one skill or
            #     an OR-group ---
            "USER INPUT: 'Who knows SQL and JavaScript but not React?' "
            "QUERY: MATCH (e:Employee)-[:HAS_SKILL]->(s:Skill) "
            "WHERE (toLower(s.`Primary Skill`) CONTAINS toLower('SQL') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('SQL') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('SQL')) "
            "AND (toLower(s.`Primary Skill`) CONTAINS toLower('JavaScript') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('JavaScript') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('JavaScript')) "
            "AND NOT (toLower(s.`Primary Skill`) CONTAINS toLower('React') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('React') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('React')) "
            "RETURN DISTINCT e.`Full Name` AS employee, "
            "'SQL and JavaScript but not React' AS matched_skills",
            # --- Location + Skill-OR combined: distinct from the existing Location+Skill
            #     example because the skill side is an OR of two skills, not one ---
            "USER INPUT: 'Find Hyderabad employees with Python or Generative AI' "
            "QUERY: MATCH (e:Employee)-[:LOCATED_IN]->(l:Location) "
            "MATCH (e)-[:HAS_SKILL]->(s:Skill) "
            "WHERE toLower(l.Location) = toLower('Hyderabad') "
            "AND (toLower(s.`Primary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Primary Skill`) CONTAINS toLower('Generative AI') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('Generative AI') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('Generative AI')) "
            "RETURN DISTINCT e.`Full Name` AS employee, l.Location AS location, "
            "'Python or Generative AI' AS matched_skill",
            # ===================================================================
            # Allocation business logic (CurrentProject.`Allocation %`)
            # ===================================================================
            # `Allocation %` is stored on the WORKS_ON relationship, NOT on the
            # CurrentProject node. Always use a named relationship variable:
            #   MATCH (e:Employee)-[r:WORKS_ON]->(p:CurrentProject)
            # and then read r.`Allocation %`, r.`Billable %`, r.`Non-Billable %`, r.PM.
            # Values are stored as strings with a trailing '%' (e.g. '100%', '75%'),
            # so every numeric comparison uses toInteger(replace(r.`Allocation %`, '%', '')).
            # Business rule applied identically in every example below:
            #   = 100            -> Fully Allocated
            #   > 0 AND < 100    -> Partially Allocated
            #   = 0              -> Unallocated
            # ---------------------------------------------------------------
            # Pure allocation status (no other filter)
            # ---------------------------------------------------------------
            "USER INPUT: 'Who are fully allocated employees?' "
            "QUERY: MATCH (e:Employee)-[r:WORKS_ON]->(p:CurrentProject) "
            "WHERE toInteger(replace(r.`Allocation %`, '%', '')) = 100 "
            "RETURN DISTINCT e.`Full Name` AS employee, p.`Current Project` AS project, "
            "r.`Allocation %` AS allocation "
            "ORDER BY employee",
            "USER INPUT: 'Who are partially allocated employees?' "
            "QUERY: MATCH (e:Employee)-[r:WORKS_ON]->(p:CurrentProject) "
            "WHERE toInteger(replace(r.`Allocation %`, '%', '')) > 0 "
            "AND toInteger(replace(r.`Allocation %`, '%', '')) < 100 "
            "RETURN DISTINCT e.`Full Name` AS employee, p.`Current Project` AS project, "
            "r.`Allocation %` AS allocation "
            "ORDER BY employee",
            "USER INPUT: 'Who are unallocated employees?' "
            "QUERY: CALL () { "
            "MATCH (e:Employee) WHERE NOT EXISTS { (e)-[:WORKS_ON]->(:CurrentProject) } "
            "RETURN e.`Full Name` AS employee "
            "UNION "
            "MATCH (e:Employee)-[r:WORKS_ON]->(:CurrentProject) "
            "WHERE toInteger(replace(r.`Allocation %`, '%', '')) = 0 "
            "RETURN e.`Full Name` AS employee "
            "} "
            "RETURN DISTINCT employee, 'Unallocated' AS allocation_status "
            "ORDER BY employee",
            # --- Numeric threshold comparisons (less than / greater than N%) ---
            "USER INPUT: 'Which employees are allocated less than 50%?' "
            "QUERY: MATCH (e:Employee)-[r:WORKS_ON]->(p:CurrentProject) "
            "WHERE toInteger(replace(r.`Allocation %`, '%', '')) < 50 "
            "RETURN DISTINCT e.`Full Name` AS employee, p.`Current Project` AS project, "
            "r.`Allocation %` AS allocation "
            "ORDER BY employee",
            "USER INPUT: 'Which employees are allocated greater than 75%?' "
            "QUERY: MATCH (e:Employee)-[r:WORKS_ON]->(p:CurrentProject) "
            "WHERE toInteger(replace(r.`Allocation %`, '%', '')) > 75 "
            "RETURN DISTINCT e.`Full Name` AS employee, p.`Current Project` AS project, "
            "r.`Allocation %` AS allocation "
            "ORDER BY employee",
            # --- Counts ---
            "USER INPUT: 'Count fully allocated employees' "
            "QUERY: MATCH (e:Employee)-[r:WORKS_ON]->(p:CurrentProject) "
            "WHERE toInteger(replace(r.`Allocation %`, '%', '')) = 100 "
            "RETURN 'Fully Allocated' AS allocation_status, COUNT(DISTINCT e) AS count_of_employees",
            "USER INPUT: 'Count partially allocated employees' "
            "QUERY: MATCH (e:Employee)-[r:WORKS_ON]->(p:CurrentProject) "
            "WHERE toInteger(replace(r.`Allocation %`, '%', '')) > 0 "
            "AND toInteger(replace(r.`Allocation %`, '%', '')) < 100 "
            "RETURN 'Partially Allocated' AS allocation_status, COUNT(DISTINCT e) AS count_of_employees",
            "USER INPUT: 'Count unallocated employees' "
            "QUERY: CALL () { "
            "MATCH (e:Employee) WHERE NOT EXISTS { (e)-[:WORKS_ON]->(:CurrentProject) } "
            "RETURN e.`Full Name` AS employee "
            "UNION "
            "MATCH (e:Employee)-[r:WORKS_ON]->(:CurrentProject) "
            "WHERE toInteger(replace(r.`Allocation %`, '%', '')) = 0 "
            "RETURN e.`Full Name` AS employee "
            "} "
            "RETURN 'Unallocated' AS allocation_status, COUNT(DISTINCT employee) AS count_of_employees",
            # --- Plain attribute display ---
            "USER INPUT: 'Show employee name, project name and allocation percentage' "
            "QUERY: MATCH (e:Employee)-[r:WORKS_ON]->(p:CurrentProject) "
            "RETURN DISTINCT e.`Full Name` AS employee, p.`Current Project` AS project, "
            "r.`Allocation %` AS allocation "
            "ORDER BY employee",
            # --- Sorted by allocation percentage ---
            "USER INPUT: 'List employees sorted by allocation percentage' "
            "QUERY: MATCH (e:Employee)-[r:WORKS_ON]->(p:CurrentProject) "
            "RETURN DISTINCT e.`Full Name` AS employee, p.`Current Project` AS project, "
            "r.`Allocation %` AS allocation "
            "ORDER BY toInteger(replace(r.`Allocation %`, '%', '')) DESC",
            # ---------------------------------------------------------------
            # Allocation + Skill
            # ---------------------------------------------------------------
            "USER INPUT: 'Which Python developers are partially allocated?' "
            "QUERY: MATCH (e:Employee)-[:HAS_SKILL]->(s:Skill) "
            "MATCH (e)-[r:WORKS_ON]->(p:CurrentProject) "
            "WHERE (toLower(s.`Primary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('Python')) "
            "AND toInteger(replace(r.`Allocation %`, '%', '')) > 0 "
            "AND toInteger(replace(r.`Allocation %`, '%', '')) < 100 "
            "RETURN DISTINCT e.`Full Name` AS employee, p.`Current Project` AS project, "
            "r.`Allocation %` AS allocation, 'Python' AS matched_skill",
            "USER INPUT: 'Which SQL developers are fully allocated?' "
            "QUERY: MATCH (e:Employee)-[:HAS_SKILL]->(s:Skill) "
            "MATCH (e)-[r:WORKS_ON]->(p:CurrentProject) "
            "WHERE (toLower(s.`Primary Skill`) CONTAINS toLower('SQL') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('SQL') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('SQL')) "
            "AND toInteger(replace(r.`Allocation %`, '%', '')) = 100 "
            "RETURN DISTINCT e.`Full Name` AS employee, p.`Current Project` AS project, "
            "r.`Allocation %` AS allocation, 'SQL' AS matched_skill",
            "USER INPUT: 'Show fully allocated employees with Generative AI skills' "
            "QUERY: MATCH (e:Employee)-[:HAS_SKILL]->(s:Skill) "
            "MATCH (e)-[r:WORKS_ON]->(p:CurrentProject) "
            "WHERE (toLower(s.`Primary Skill`) CONTAINS toLower('Generative AI') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('Generative AI') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('Generative AI')) "
            "AND toInteger(replace(r.`Allocation %`, '%', '')) = 100 "
            "RETURN DISTINCT e.`Full Name` AS employee, p.`Current Project` AS project, "
            "r.`Allocation %` AS allocation, 'Generative AI' AS matched_skill",
            # ---------------------------------------------------------------
            # Allocation + Department
            # ---------------------------------------------------------------
            "USER INPUT: 'Which employees in AiB & Automation are fully allocated?' "
            "QUERY: MATCH (e:Employee)-[:WORKS_IN]->(d:Department) "
            "MATCH (e)-[r:WORKS_ON]->(p:CurrentProject) "
            "WHERE toLower(d.Department) = toLower('AiB & Automation') "
            "AND toInteger(replace(r.`Allocation %`, '%', '')) = 100 "
            "RETURN DISTINCT e.`Full Name` AS employee, d.Department AS department, "
            "p.`Current Project` AS project, r.`Allocation %` AS allocation",
            "USER INPUT: 'Which employees in AiB & Automation are partially allocated?' "
            "QUERY: MATCH (e:Employee)-[:WORKS_IN]->(d:Department) "
            "MATCH (e)-[r:WORKS_ON]->(p:CurrentProject) "
            "WHERE toLower(d.Department) = toLower('AiB & Automation') "
            "AND toInteger(replace(r.`Allocation %`, '%', '')) > 0 "
            "AND toInteger(replace(r.`Allocation %`, '%', '')) < 100 "
            "RETURN DISTINCT e.`Full Name` AS employee, d.Department AS department, "
            "p.`Current Project` AS project, r.`Allocation %` AS allocation",
            # ---------------------------------------------------------------
            # Allocation + Location
            # ---------------------------------------------------------------
            "USER INPUT: 'Which employees in Hyderabad are partially allocated?' "
            "QUERY: MATCH (e:Employee)-[:LOCATED_IN]->(l:Location) "
            "MATCH (e)-[r:WORKS_ON]->(p:CurrentProject) "
            "WHERE toLower(l.Location) = toLower('Hyderabad') "
            "AND toInteger(replace(r.`Allocation %`, '%', '')) > 0 "
            "AND toInteger(replace(r.`Allocation %`, '%', '')) < 100 "
            "RETURN DISTINCT e.`Full Name` AS employee, l.Location AS location, "
            "p.`Current Project` AS project, r.`Allocation %` AS allocation",
            "USER INPUT: 'Which employees in Hyderabad are fully allocated?' "
            "QUERY: MATCH (e:Employee)-[:LOCATED_IN]->(l:Location) "
            "MATCH (e)-[r:WORKS_ON]->(p:CurrentProject) "
            "WHERE toLower(l.Location) = toLower('Hyderabad') "
            "AND toInteger(replace(r.`Allocation %`, '%', '')) = 100 "
            "RETURN DISTINCT e.`Full Name` AS employee, l.Location AS location, "
            "p.`Current Project` AS project, r.`Allocation %` AS allocation",
            # ---------------------------------------------------------------
            # Allocation + Bench
            # ---------------------------------------------------------------
            "USER INPUT: 'Which employees are on Bench and fully allocated?' "
            "QUERY: MATCH (e:Employee)-[r:WORKS_ON]->(p:CurrentProject) "
            "WHERE toLower(p.`Current Project`) CONTAINS 'bench' "
            "AND toInteger(replace(r.`Allocation %`, '%', '')) = 100 "
            "RETURN DISTINCT e.`Full Name` AS employee, p.`Current Project` AS project, "
            "r.`Allocation %` AS allocation",
            "USER INPUT: 'Which employees are on Bench and partially allocated?' "
            "QUERY: MATCH (e:Employee)-[r:WORKS_ON]->(p:CurrentProject) "
            "WHERE toLower(p.`Current Project`) CONTAINS 'bench' "
            "AND toInteger(replace(r.`Allocation %`, '%', '')) > 0 "
            "AND toInteger(replace(r.`Allocation %`, '%', '')) < 100 "
            "RETURN DISTINCT e.`Full Name` AS employee, p.`Current Project` AS project, "
            "r.`Allocation %` AS allocation",
            "USER INPUT: 'Which employees on Bench know Python?' "
            "QUERY: MATCH (e:Employee)-[r:WORKS_ON]->(p:CurrentProject) "
            "MATCH (e)-[:HAS_SKILL]->(s:Skill) "
            "WHERE toLower(p.`Current Project`) CONTAINS 'bench' "
            "AND (toLower(s.`Primary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('Python')) "
            "RETURN DISTINCT e.`Full Name` AS employee, p.`Current Project` AS project, "
            "'Python' AS matched_skill",
            # ---------------------------------------------------------------
            # Allocation + Manager
            # ---------------------------------------------------------------
            "USER INPUT: 'Show partially allocated employees reporting to Anil Kumar Reddy Aduri' "
            "QUERY: MATCH (e:Employee)-[:REPORTS_TO]->(m:Manager) "
            "MATCH (e)-[r:WORKS_ON]->(p:CurrentProject) "
            "WHERE toLower(m.`Reporting To`) = toLower('Anil Kumar Reddy Aduri') "
            "AND toInteger(replace(r.`Allocation %`, '%', '')) > 0 "
            "AND toInteger(replace(r.`Allocation %`, '%', '')) < 100 "
            "RETURN DISTINCT e.`Full Name` AS employee, m.`Reporting To` AS manager, "
            "p.`Current Project` AS project, r.`Allocation %` AS allocation",
            "USER INPUT: 'Count partially allocated employees under Anil Kumar Reddy Aduri' "
            "QUERY: MATCH (e:Employee)-[:REPORTS_TO]->(m:Manager) "
            "MATCH (e)-[r:WORKS_ON]->(p:CurrentProject) "
            "WHERE toLower(m.`Reporting To`) = toLower('Anil Kumar Reddy Aduri') "
            "AND toInteger(replace(r.`Allocation %`, '%', '')) > 0 "
            "AND toInteger(replace(r.`Allocation %`, '%', '')) < 100 "
            "RETURN m.`Reporting To` AS manager, 'Partially Allocated' AS allocation_status, "
            "COUNT(DISTINCT e) AS count_of_employees",
            # ---------------------------------------------------------------
            # Complex multi-filter (3+ conditions)
            # ---------------------------------------------------------------
            "USER INPUT: 'List employees in Hyderabad with Python skill who are partially allocated' "
            "QUERY: MATCH (e:Employee)-[:LOCATED_IN]->(l:Location) "
            "MATCH (e)-[:HAS_SKILL]->(s:Skill) "
            "MATCH (e)-[r:WORKS_ON]->(p:CurrentProject) "
            "WHERE toLower(l.Location) = toLower('Hyderabad') "
            "AND (toLower(s.`Primary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('Python')) "
            "AND toInteger(replace(r.`Allocation %`, '%', '')) > 0 "
            "AND toInteger(replace(r.`Allocation %`, '%', '')) < 100 "
            "RETURN DISTINCT e.`Full Name` AS employee, l.Location AS location, "
            "p.`Current Project` AS project, r.`Allocation %` AS allocation, "
            "'Python' AS matched_skill",
            "USER INPUT: 'Who in AiB & Automation know Python and are partially allocated?' "
            "QUERY: MATCH (e:Employee)-[:WORKS_IN]->(d:Department) "
            "MATCH (e)-[:HAS_SKILL]->(s:Skill) "
            "MATCH (e)-[r:WORKS_ON]->(p:CurrentProject) "
            "WHERE toLower(d.Department) = toLower('AiB & Automation') "
            "AND (toLower(s.`Primary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('Python')) "
            "AND toInteger(replace(r.`Allocation %`, '%', '')) > 0 "
            "AND toInteger(replace(r.`Allocation %`, '%', '')) < 100 "
            "RETURN DISTINCT e.`Full Name` AS employee, d.Department AS department, "
            "p.`Current Project` AS project, r.`Allocation %` AS allocation, "
            "'Python' AS matched_skill",
            "USER INPUT: 'Which employees in Hyderabad are fully allocated and know SQL?' "
            "QUERY: MATCH (e:Employee)-[:LOCATED_IN]->(l:Location) "
            "MATCH (e)-[:HAS_SKILL]->(s:Skill) "
            "MATCH (e)-[r:WORKS_ON]->(p:CurrentProject) "
            "WHERE toLower(l.Location) = toLower('Hyderabad') "
            "AND (toLower(s.`Primary Skill`) CONTAINS toLower('SQL') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('SQL') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('SQL')) "
            "AND toInteger(replace(r.`Allocation %`, '%', '')) = 100 "
            "RETURN DISTINCT e.`Full Name` AS employee, l.Location AS location, "
            "p.`Current Project` AS project, r.`Allocation %` AS allocation, "
            "'SQL' AS matched_skill",
            "USER INPUT: 'Which employees have Python and SQL skills and are partially allocated?' "
            "QUERY: MATCH (e:Employee)-[:HAS_SKILL]->(s:Skill) "
            "MATCH (e)-[r:WORKS_ON]->(p:CurrentProject) "
            "WHERE (toLower(s.`Primary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('Python')) "
            "AND (toLower(s.`Primary Skill`) CONTAINS toLower('SQL') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('SQL') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('SQL')) "
            "AND toInteger(replace(r.`Allocation %`, '%', '')) > 0 "
            "AND toInteger(replace(r.`Allocation %`, '%', '')) < 100 "
            "RETURN DISTINCT e.`Full Name` AS employee, p.`Current Project` AS project, "
            "r.`Allocation %` AS allocation, 'Python and SQL' AS matched_skills",
            "USER INPUT: 'Show employees with React skills who are fully allocated' "
            "QUERY: MATCH (e:Employee)-[:HAS_SKILL]->(s:Skill) "
            "MATCH (e)-[r:WORKS_ON]->(p:CurrentProject) "
            "WHERE (toLower(s.`Primary Skill`) CONTAINS toLower('React') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('React') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('React')) "
            "AND toInteger(replace(r.`Allocation %`, '%', '')) = 100 "
            "RETURN DISTINCT e.`Full Name` AS employee, p.`Current Project` AS project, "
            "r.`Allocation %` AS allocation, 'React' AS matched_skill",
            # ===================================================================
            # Bench date correction (fixes a real, reproduced bug)
            # ===================================================================
            # Live-tested: asking "What is Chandana J's bench start date?" caused the
            # retriever to generate MATCH (e)-[:WORKED_ON]->(p:PreviousProject) WHERE
            # p.`Project Name` = 'Bench' RETURN p.`Start Date` - treating "Bench" as if
            # it were a historical PreviousProject name and returning its Start Date as
            # the answer. This is wrong: verified live via db.propertyKeys() that NO
            # Bench Start Date / Bench Joined Date / Bench Since Date property exists
            # anywhere in this graph. The graph only has Start Date/End Date on
            # PreviousProject, and those are historical project dates, unrelated to
            # Bench. This example teaches the retriever to recognize "bench start/
            # joined/since date" questions and return a literal unavailability note
            # instead of querying PreviousProject - the same pattern already used
            # elsewhere in this file (see build_rag()'s `note` field handling) for
            # properties that don't exist. ---
            "USER INPUT: \"What is Chandana J's bench start date?\" "
            "QUERY: RETURN 'Bench start date information is not available in the "
            "graph. The graph only contains Start Date and End Date on "
            "PreviousProject nodes (historical project dates) - there is no Bench "
            "Start Date, Bench Joined Date, or Bench Since Date property anywhere "
            "in this knowledge graph, and PreviousProject dates must never be used "
            "as a substitute.' AS note",
            # ===================================================================
            # Additional verified Skill examples (Known Issue 2 follow-up)
            # ===================================================================
            # Live-tested: SharePoint/Power Apps/Power BI lookups already worked
            # correctly through the existing single-skill example shape (verified via
            # return_context=True - real matches were retrieved, not "no skill
            # information available"). These two examples are added anyway to lock in
            # multi-word skill names ("Power Apps", "Power BI") as explicit, verified
            # shapes rather than relying on generalization from "Generative AI". ---
            "USER INPUT: 'Who has Power Apps skills?' "
            "QUERY: MATCH (e:Employee)-[:HAS_SKILL]->(s:Skill) "
            "WHERE toLower(s.`Primary Skill`) CONTAINS toLower('Power Apps') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('Power Apps') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('Power Apps') "
            "RETURN DISTINCT e.`Full Name` AS employee, 'Power Apps' AS matched_skill",
            "USER INPUT: 'Who has Power BI skills?' "
            "QUERY: MATCH (e:Employee)-[:HAS_SKILL]->(s:Skill) "
            "WHERE toLower(s.`Primary Skill`) CONTAINS toLower('Power BI') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('Power BI') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('Power BI') "
            "RETURN DISTINCT e.`Full Name` AS employee, 'Power BI' AS matched_skill",
            # ===================================================================
            # Multi-hop business questions (Known Issue 3) - new combinations not
            # already covered by an explicit example elsewhere in this file. Each
            # was verified live before being added; all returned real, correct rows.
            # ===================================================================
            # --- Location + Manager (distinct from existing Department+Manager) ---
            "USER INPUT: 'Who in Hyderabad reports to Anil Kumar Reddy Aduri?' "
            "QUERY: MATCH (e:Employee)-[:LOCATED_IN]->(l:Location) "
            "MATCH (e)-[:REPORTS_TO]->(m:Manager) "
            "WHERE toLower(l.Location) = toLower('Hyderabad') "
            "AND toLower(m.`Reporting To`) = toLower('Anil Kumar Reddy Aduri') "
            "RETURN DISTINCT e.`Full Name` AS employee, l.Location AS location, "
            "m.`Reporting To` AS manager",
            # --- Department + WorkedOn (distinct from existing Location+WorkedOn-style
            #     previous-project examples, and from the plain Department+Skill combo) ---
            "USER INPUT: 'Who in AiB & Automation has worked on project FAB AIDA?' "
            "QUERY: MATCH (e:Employee)-[:WORKS_IN]->(d:Department) "
            "MATCH (e)-[:WORKED_ON]->(p:PreviousProject) "
            "WHERE toLower(d.Department) = toLower('AiB & Automation') "
            "AND toLower(p.`Project Name`) = toLower('FAB AIDA') "
            "RETURN DISTINCT e.`Full Name` AS employee, d.Department AS department, "
            "p.`Project Name` AS previous_project",
            # --- Location + Skill + Bench (three-hop combo: LOCATED_IN + HAS_SKILL +
            #     WORKS_ON, with the Bench filter using CONTAINS per the bench rule) ---
            "USER INPUT: 'Who in Hyderabad has Python skills and is on bench?' "
            "QUERY: MATCH (e:Employee)-[:LOCATED_IN]->(l:Location) "
            "MATCH (e)-[:HAS_SKILL]->(s:Skill) "
            "MATCH (e)-[:WORKS_ON]->(p:CurrentProject) "
            "WHERE toLower(l.Location) = toLower('Hyderabad') "
            "AND (toLower(s.`Primary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('Python')) "
            "AND toLower(p.`Current Project`) CONTAINS 'bench' "
            "RETURN DISTINCT e.`Full Name` AS employee, l.Location AS location, "
            "p.`Current Project` AS project, 'Python' AS matched_skill",
            # --- Department + Skill + Bench (same three-hop shape, WORKS_IN instead
            #     of LOCATED_IN as the first hop) ---
            "USER INPUT: 'Who in AiB & Automation has Python skills and is on bench?' "
            "QUERY: MATCH (e:Employee)-[:WORKS_IN]->(d:Department) "
            "MATCH (e)-[:HAS_SKILL]->(s:Skill) "
            "MATCH (e)-[:WORKS_ON]->(p:CurrentProject) "
            "WHERE toLower(d.Department) = toLower('AiB & Automation') "
            "AND (toLower(s.`Primary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('Python')) "
            "AND toLower(p.`Current Project`) CONTAINS 'bench' "
            "RETURN DISTINCT e.`Full Name` AS employee, d.Department AS department, "
            "p.`Current Project` AS project, 'Python' AS matched_skill",
            # --- Location + Skill + Manager (three-hop combo: LOCATED_IN + HAS_SKILL +
            #     REPORTS_TO, distinct from the two-hop Location+Skill and Manager+
            #     Skill examples elsewhere in this file) ---
            "USER INPUT: 'Who in Hyderabad has Python skills and reports to Anil Kumar Reddy Aduri?' "
            "QUERY: MATCH (e:Employee)-[:LOCATED_IN]->(l:Location) "
            "MATCH (e)-[:HAS_SKILL]->(s:Skill) "
            "MATCH (e)-[:REPORTS_TO]->(m:Manager) "
            "WHERE toLower(l.Location) = toLower('Hyderabad') "
            "AND (toLower(s.`Primary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('Python')) "
            "AND toLower(m.`Reporting To`) = toLower('Anil Kumar Reddy Aduri') "
            "RETURN DISTINCT e.`Full Name` AS employee, l.Location AS location, "
            "m.`Reporting To` AS manager, 'Python' AS matched_skill",
            # --- Location + WorkedOn + Skill (three-hop combo: LOCATED_IN + WORKED_ON +
            #     HAS_SKILL, distinct from the two-hop Location+Skill example and from
            #     the plain previous-project lookup examples) ---
            "USER INPUT: 'Who in Hyderabad has worked on project FAB AIDA and has Python skills?' "
            "QUERY: MATCH (e:Employee)-[:LOCATED_IN]->(l:Location) "
            "MATCH (e)-[:WORKED_ON]->(p:PreviousProject) "
            "MATCH (e)-[:HAS_SKILL]->(s:Skill) "
            "WHERE toLower(l.Location) = toLower('Hyderabad') "
            "AND toLower(p.`Project Name`) = toLower('FAB AIDA') "
            "AND (toLower(s.`Primary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Secondary Skill`) CONTAINS toLower('Python') "
            "OR toLower(s.`Trained Skill`) CONTAINS toLower('Python')) "
            "RETURN DISTINCT e.`Full Name` AS employee, l.Location AS location, "
            "p.`Project Name` AS previous_project, 'Python' AS matched_skill",
            # ===================================================================
            # Partial / misspelled name matching
            # ===================================================================
            # When the user provides only a first name, partial name, or slightly
            # misspelled name, use CONTAINS (not =) so the query still returns a
            # result. These examples teach the LLM to fall back to CONTAINS whenever
            # the supplied name is clearly shorter than a typical Full Name.
            # ===================================================================
            # --- Partial name: first name only (e.g. 'Chandana' → 'Chandana J') ---
            "USER INPUT: 'Tell me about Chandana' "
            "QUERY: MATCH (e:Employee) WHERE toLower(e.`Full Name`) CONTAINS toLower('Chandana') "
            "OPTIONAL MATCH (e)-[:WORKS_IN]->(d:Department) "
            "OPTIONAL MATCH (e)-[:REPORTS_TO]->(m:Manager) "
            "OPTIONAL MATCH (e)-[:WORKS_ON]->(p:CurrentProject) "
            "OPTIONAL MATCH (e)-[:HAS_SKILL]->(s:Skill) "
            "OPTIONAL MATCH (e)-[:LOCATED_IN]->(l:Location) "
            "RETURN e.`Full Name` AS employee, e.`Employee Number` AS employee_id, "
            "e.`Job Title` AS role, d.Department AS department, m.`Reporting To` AS manager, "
            "l.Location AS location, p.`Current Project` AS current_project, "
            "e.`Total Experience` AS total_experience, e.`Internal Experience` AS internal_experience, "
            "collect(DISTINCT s.`Primary Skill`) AS primary_skills, "
            "collect(DISTINCT s.`Secondary Skill`) AS secondary_skills, "
            "collect(DISTINCT s.`Trained Skill`) AS trained_skills",
            # --- Partial name: manager query with first name only ---
            "USER INPUT: 'Who is Shivani manager' "
            "QUERY: MATCH (e:Employee)-[:REPORTS_TO]->(m:Manager) "
            "WHERE toLower(e.`Full Name`) CONTAINS toLower('Shivani') "
            "RETURN e.`Full Name` AS employee, m.`Reporting To` AS manager",
            # --- Partial name: project query with first name only ---
            "USER INPUT: 'What project is Chandana working on' "
            "QUERY: MATCH (e:Employee)-[:WORKS_ON]->(p:CurrentProject) "
            "WHERE toLower(e.`Full Name`) CONTAINS toLower('Chandana') "
            "RETURN e.`Full Name` AS employee, p.`Current Project` AS current_project",
            # --- Synonym: 'lead' / 'supervisor' → REPORTS_TO manager ---
            "USER INPUT: 'Who is Chandana J lead?' "
            "QUERY: MATCH (e:Employee)-[:REPORTS_TO]->(m:Manager) "
            "WHERE toLower(e.`Full Name`) = toLower('Chandana J') "
            "RETURN e.`Full Name` AS employee, m.`Reporting To` AS manager",
            "USER INPUT: 'Who is Ora Vaibhav supervisor?' "
            "QUERY: MATCH (e:Employee)-[:REPORTS_TO]->(m:Manager) "
            "WHERE toLower(e.`Full Name`) = toLower('Ora Vaibhav') "
            "RETURN e.`Full Name` AS employee, m.`Reporting To` AS manager",
            # --- Synonym: 'team' / 'group' / 'business unit' → department ---
            "USER INPUT: 'Which team is Chandana J in?' "
            "QUERY: MATCH (e:Employee)-[:WORKS_IN]->(d:Department) "
            "WHERE toLower(e.`Full Name`) = toLower('Chandana J') "
            "RETURN e.`Full Name` AS employee, d.Department AS department",
            "USER INPUT: 'Which business unit does Ora Vaibhav belong to?' "
            "QUERY: MATCH (e:Employee)-[:WORKS_IN]->(d:Department) "
            "WHERE toLower(e.`Full Name`) = toLower('Ora Vaibhav') "
            "RETURN e.`Full Name` AS employee, d.Department AS department",
            # --- Synonym: 'designation' / 'title' / 'position' → Job Title ---
            "USER INPUT: 'What is Chandana J designation?' "
            "QUERY: MATCH (e:Employee) WHERE toLower(e.`Full Name`) = toLower('Chandana J') "
            "RETURN e.`Full Name` AS employee, e.`Job Title` AS role, "
            "e.`Employee Number` AS employee_id",
            # --- Synonym: 'active project' / 'assigned project' / 'working on' → current project ---
            "USER INPUT: 'What active project is Chandana J on?' "
            "QUERY: MATCH (e:Employee)-[:WORKS_ON]->(p:CurrentProject) "
            "WHERE toLower(e.`Full Name`) = toLower('Chandana J') "
            "RETURN e.`Full Name` AS employee, p.`Current Project` AS current_project",
            # --- Synonym: 'old project' / 'earlier project' / 'historical project' → WORKED_ON ---
            "USER INPUT: 'What old projects did Chandana J work on?' "
            "QUERY: MATCH (e:Employee)-[:WORKED_ON]->(p:PreviousProject) "
            "WHERE toLower(e.`Full Name`) = toLower('Chandana J') "
            "RETURN e.`Full Name` AS employee, p.`Project Name` AS previous_project, "
            "p.Client AS client, p.Role AS role_on_project",
            # --- Grammar/spelling tolerance: 'whos reporting manager of siva' ---
            "USER INPUT: 'whos reporting manager of siva' "
            "QUERY: MATCH (e:Employee)-[:REPORTS_TO]->(m:Manager) "
            "WHERE toLower(e.`Full Name`) CONTAINS toLower('siva') "
            "RETURN e.`Full Name` AS employee, m.`Reporting To` AS manager",
        ],
    )


def build_rag(retriever: Text2CypherRetriever, llm: OpenAILLM) -> GraphRAG:
    """
    Build the GraphRAG pipeline with a stricter-than-default system instruction.

    Fixes two issues confirmed by live testing:

    1. Omission: with the library's default system instruction ("Answer the user
       question using the provided context."), the LLM would sometimes silently
       drop one matching record when a question had multiple results (e.g. an
       employee with 2 previous projects would sometimes only get 1 listed in
       the final answer, even though both rows were present in context).
    2. Overcorrection: an earlier, more forceful version of this instruction
       ("include every single record, never omit any") fixed (1) but caused a
       new problem on longer result sets (10+ rows) - the LLM started dumping
       the raw "<Record field='value' ...>" context text verbatim instead of
       writing a natural-language answer. The phrasing below asks for
       completeness *and* explicitly forbids copying the raw record format, so
       both small (2-row) and large (30-row) result sets get an accurate,
       readable answer.

    A third clause (added without touching the two above) covers shared-skill
    /similarity context rows specifically: those rows carry a `shared_skills`
    or `shared_skill_count` field, and without explicit formatting guidance the
    LLM would either dump a long unranked sentence of names or invent pairwise
    "A and B, B and C" combinations that were never asked for. The added
    instruction tells it to keep the context's given order (already ranked by
    shared_skill_count descending in the retrieved rows) and use one
    "Employee: ... / Shared skills: ..." block per row instead.

    A fourth clause fixes a separate repetition problem confirmed by live
    testing: for plain boolean/skill-filter results (no shared_skills field —
    e.g. "Who knows Python but not Angular?"), the LLM would sometimes write
    one near-identical sentence per matching employee ("A knows Python but
    not Angular. B knows Python but not Angular. ...") instead of a single
    sentence followed by a name list. The added instruction tells it to
    collapse same-criterion rows into one bullet/comma list instead.

    A fifth clause is a general-purpose fallback: if some future example or
    one-shot generalization ever returns a literal `note` field explaining
    that a requested property is unavailable in the graph, that note must be
    surfaced as plain text rather than silently dropped or papered over with
    an invented value. (Earlier, `Allocation %` itself didn't exist on this
    graph and every allocation example used this `note` mechanism - it has
    since been added to CurrentProject and the real examples in
    build_retriever() were updated accordingly, but the fallback instruction
    is kept generically in case any other still-missing property comes up.)

    A sixth clause covers the now-real `allocation` field: rows carrying it
    contain the raw CurrentProject.`Allocation %` string (e.g. '100%',
    '75%'). The instruction tells the LLM it may translate that into the
    Fully Allocated (=100%) / Partially Allocated (1-99%) / Unallocated (0%)
    business label when useful, but must never alter, round, or invent the
    underlying percentage - it must always come verbatim from the row.

    A seventh clause is defense-in-depth for a real, reproduced bug: asking
    "What is X's bench start date?" caused the retriever to generate a query
    against PreviousProject.`Start Date` (treating "Bench" as a historical
    project name). build_retriever() now has an explicit example that returns
    a `note` instead, which fixes the Cypher-generation side - this clause
    additionally tells the generation step, independently, that
    PreviousProject's Start Date/End Date are historical project dates only
    and must NEVER be presented as a Bench Start/Joined/Since Date even if
    a row containing them is ever retrieved for such a question.

    An eighth section is answer-FORMATTING only (added without changing any
    retrieval/correctness clause above, and without touching build_retriever()
    or any Cypher): single-record answers stay a normal conversational
    sentence, but any multi-record answer (multiple employees, skills,
    projects, managers, departments, locations, or any other list-like
    result) must use plain '-' dash bullets instead of a long paragraph or a
    run of near-identical sentences. Dedicated sub-formats are spelled out
    for the shapes this graph's examples actually return: an employee block
    with Project/Allocation/Manager/Department/Location/Skill sub-bullets
    (generalizing the existing shared_skills block format below to any row
    with an employee plus descriptive fields), a Primary/Secondary/Trained
    Skills section layout for full-profile rows, an optional project-headed
    grouping when rows share one project value, and an allocation-status-
    headed grouping for Fully/Partially Allocated/Unallocated questions.
    Plain '-' bullets are used everywhere (never markdown tables, never
    JSON, never '*' or '•') because '-' is the one bullet form guaranteed to
    render correctly as plain text in Swagger's response viewer, raw API
    JSON strings, and any future frontend, with no markdown-table or
    JSON-escaping surprises.

    A reproduced hallucination was investigated here but NOT fixed in this
    function: asking a plural-framed question about a single field value
    that happens to contain '&' (e.g. "What projects is X working on?"
    against a CurrentProject value of "Customer 360 Agent & Royalty
    agent") caused the LLM to fabricate a split into two separate
    projects that do not exist - confirmed reproducible 100% of the time
    at temperature=0, confirmed NOT to happen with singular phrasing on
    the same data or with a '&'-containing department name under the same
    plural phrasing, and confirmed (via retriever.search() called
    directly) to NOT be a retrieval/Cypher problem - the context passed
    to generation is always the single correct record. Two attempts to
    fix this via system_instructions (appended at the end, then
    rewritten and moved to the very front) both failed to change the
    deterministic output. The fix that actually worked uses this
    library's separate, dedicated `examples` mechanism instead (a
    RagTemplate.DEFAULT_TEMPLATE slot distinct from system_instructions,
    populated via GraphRAG.search(examples=...)) - see the `_ATOMIC_VALUE_EXAMPLE`
    constant and its use in graphrag_service.py's ask_graphrag(), which is
    the actual fix. Documented here so system_instructions is not
    re-edited for the same issue in the future.
    """
    prompt_template = RagTemplate(
        system_instructions=(
            "Answer the user question using ONLY the provided context. "
            "The context is a list of retrieved database records. "
            "Mention every relevant record from the context - never silently omit "
            "or summarise away a matching row, even if there are many. "
            "NEVER copy the raw '<Record ...>' text format verbatim into your "
            "answer. NEVER return JSON. NEVER return a markdown table (no '|' "
            "pipe-delimited grid of any kind). "
            "If the context is empty or does not contain the answer, say so "
            "plainly instead of guessing. "
            "\n\n"
            "FORMATTING: "
            "If the context contains exactly one relevant record, answer with a "
            "normal conversational sentence - no bullets needed. "
            "If the context contains more than one relevant record - multiple "
            "employees, skills, projects, managers, departments, locations, or "
            "any other list-like result, including a count accompanied by "
            "per-item details - never write one long paragraph or a run of "
            "near-identical sentences; always use plain '-' dash bullets (never "
            "'*', never '•', never a markdown table, never JSON) using whichever "
            "of these shapes fits the row contents: "
            "\n"
            "(a) Plain list: if each record is ONLY a name or single value with "
            "NO other descriptive field alongside it, write one short "
            "introductory sentence naming what was searched for, then list each "
            "distinct item as its own '-' bullet, one per line, with no blank "
            "line between bullets and no duplicate names. "
            "\n"
            "(b) Employee block - use this whenever a record pairs an employee "
            "name with ANY other descriptive field (project, allocation, "
            "manager, department, location, or a matched/shared skill), even "
            "if that field's value is already implied by the question text - "
            "ALWAYS show it explicitly, never collapse it into a parenthetical "
            "next to the name and never fall back to shape (a) for these rows. "
            "Format each employee as its own block: '- <Employee Name>' as the "
            "top-level bullet, then one further-indented '-' sub-bullet per "
            "field actually present in that row, in this order when available: "
            "'  - Project: <value>', '  - Allocation: <value>', "
            "'  - Manager: <value>', '  - Department: <value>', "
            "'  - Location: <value>', '  - Skill: <value>' - only include "
            "sub-bullets for fields that exist in the row, and leave a blank "
            "line between employees. "
            "\n"
            "(c) Skill profile: if a record includes primary_skills, "
            "secondary_skills, and/or trained_skills fields, format each "
            "non-empty category as its own headed section followed by its "
            "skills as '-' bullets, e.g. a 'Primary Skills' heading followed by "
            "one '-' bullet per primary skill, then a blank line, then a "
            "'Secondary Skills' heading the same way - skip any category that "
            "is empty or contains only 'NA'. "
            "\n"
            "(d) Project grouping: if every row shares the same project value "
            "and differs only by employee, you may head the answer with that "
            "project name on its own line followed by one '-' bullet per "
            "employee instead of repeating the project name on every line. "
            "\n"
            "(e) Allocation grouping - use this whenever the question asks about "
            "allocation/bench/Fully-or-Partially-Allocated/Unallocated status: "
            "head the answer with the status as its own label line - exactly "
            "'Fully Allocated Employees', 'Partially Allocated Employees', or "
            "'Unallocated Employees' as appropriate - then list each employee "
            "using shape (b) below it, with '  - Allocation: <value>' and "
            "'  - Project: <value>' sub-bullets for every employee (never an "
            "inline parenthetical, never a flat list of names only). If the "
            "question or context spans more than one allocation status, repeat "
            "this label-plus-employee-blocks pattern once per status, in the "
            "order Fully Allocated, then Partially Allocated, then Unallocated. "
            "\n\n"
            "If a context record includes a shared_skills or shared_skill_count "
            "field, the rows are already ranked by shared-skill count, highest "
            "first - preserve that order and format each one as its own block "
            "using shape (b): '- <Employee Name>' as the top-level bullet, then "
            "'  - Shared skills: <comma-separated skills>' as its sub-bullet, "
            "with a blank line between employees. Never merge several "
            "employees into one pairwise sentence like 'A and B share...' or "
            "'A, B, and C know...' when this field is present, and never repeat "
            "the same employee name twice. "
            "When multiple rows share the same matched skill/filter value and "
            "only the employee name differs, never repeat one near-identical "
            "sentence per employee ('A knows X. B knows X.') - instead write one "
            "introductory sentence naming the matched criterion, followed by a "
            "'-' bullet list of the distinct employee names. "
            "If a context record includes a `note` field, that text is telling "
            "you some requested property is not available in this knowledge "
            "graph - state that plainly in your answer using that wording, "
            "still report any other genuinely matched data in the same row, "
            "and NEVER invent a value for whatever was just stated unavailable. "
            "If a context record includes an `allocation` field, it is the raw "
            "Allocation % string from CurrentProject (e.g. '100%', '75%'); you "
            "may describe it using the business labels Fully Allocated (100%), "
            "Partially Allocated (1-99%), or Unallocated (0%) when that reads "
            "more naturally, but the percentage itself must always be quoted "
            "exactly as given in the row - never rounded, changed, or guessed. "
            "PreviousProject's Start Date and End Date are historical project "
            "dates ONLY - never describe either one as a Bench Start Date, "
            "Bench Joined Date, or Bench Since Date under any circumstances; "
            "this graph has no such property, so a bench-date question must "
            "always be answered as unavailable, never from PreviousProject. "
            "SYNONYM HANDLING: treat 'lead', 'supervisor', 'reporting manager' "
            "as synonyms for 'manager' (REPORTS_TO); 'team', 'group', 'business "
            "unit' as synonyms for 'department'; 'designation', 'title', "
            "'position' as synonyms for 'role/job title'; 'active project', "
            "'assigned project', 'working on' as synonyms for 'current project' "
            "(WORKS_ON); 'old project', 'historical project', 'earlier project', "
            "'worked before' as synonyms for 'previous project' (WORKED_ON). "
            "PARTIAL NAME HANDLING: if the context contains an employee whose "
            "name includes the queried partial name as a substring, that is the "
            "correct match — present them by their full canonical name."
        )
    )
    return GraphRAG(retriever=retriever, llm=llm, prompt_template=prompt_template)


def main() -> None:
    # Some record values in this graph contain characters outside the Windows
    # console's default cp1252 codepage (confirmed by live testing - printing a
    # generated answer crashed with UnicodeEncodeError otherwise). Reconfiguring
    # stdout to UTF-8 with a safe fallback prevents that crash regardless of
    # which terminal/codepage this script is run from.
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass  # stdout doesn't support reconfigure() (e.g. some redirected streams)

    config = load_config()

    print("Connecting to Neo4j...")
    try:
        driver = build_driver(config)
    except Exception as e:
        print(f"Failed to connect to Neo4j: {e}")
        sys.exit(1)
    print("Connected to Neo4j successfully.")

    try:
        llm = build_llm(config)
    except Exception as e:
        print(f"Failed to initialise the Azure OpenAI client: {e}")
        driver.close()
        sys.exit(1)

    try:
        retriever = build_retriever(driver, llm)
    except Neo4jGraphRagError as e:
        print(f"Failed to initialise the Text2Cypher retriever: {e}")
        driver.close()
        sys.exit(1)

    rag = build_rag(retriever, llm)

    print("\nEmployee Information Bot - GraphRAG standalone chat")
    print("Type 'exit' or 'quit' to stop.\n")

    try:
        while True:
            try:
                question = input("Ask a question: ").strip()
            except (KeyboardInterrupt, EOFError):
                print("\nExiting.")
                break

            if not question:
                continue
            if question.lower() in ("exit", "quit"):
                print("Exiting.")
                break

            try:
                # return_context=False: we only need the final grounded answer here,
                # not the raw retrieved records/generated Cypher.
                result = rag.search(query_text=question, return_context=False)
                print(f"\n{result.answer}\n")
            except Neo4jGraphRagError as e:
                # Covers Text2CypherRetrievalError, SearchValidationError,
                # LLMGenerationError, SchemaFetchError, etc. - all subclass this.
                print(f"\nCould not answer that question: {e}\n")
            except Exception as e:
                print(f"\nUnexpected error while answering: {e}\n")
    finally:
        driver.close()
        print("Neo4j connection closed.")


if __name__ == "__main__":
    main()
