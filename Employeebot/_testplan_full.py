import json
import httpx

BASE = "http://127.0.0.1:8000"

# Placeholder substitutions using real entities confirmed to exist in this dataset.
MGR = "Anil Kumar Reddy Aduri"
PROJ = "Bench"
EMP = "Chandana J"
EMP1, EMP2 = "Chandana J", "Ora Vaibhav"

CHAT_QUESTIONS = {
    # ---- Single-hop Employee Search (1-50) ----
    "dept_filter": [
        "Who works in AiB & Automation?",
        "Who is in the Engineering department?",
        "List employees in HR",
        "Show me people in Sales",
        "Who belongs to the Finance team?",
        "Which employees are in AiB & Automation?",
        "People in Operations",
        "Staff in Marketing",
        "Who works in QA?",
        "Employees in the Support department",
    ],
    "skill_filter": [
        "Who knows React?",
        "Who has Python skills?",
        "Who knows Java?",
        "Which employees know .NET?",
        "Who has Angular experience?",
        "Who knows SQL?",
        "Who has Node.js skills?",
        "Who knows Power BI?",
        "Which employees have Azure skills?",
        "Who knows Machine Learning?",
    ],
    "manager_filter": [
        "Who reports to Anil Kumar Reddy Aduri?",
        f"Who is managed by {MGR}?",
        f"Employees under {MGR}",
        f"Who reports to {MGR}?",
        f"Direct reports of {MGR}",
    ],
    "project_filter": [
        "Who works on Bench?",
        "Which employees are on the Bench project?",
        f"Who is assigned to {PROJ}?",
        f"People working on {PROJ}",
        f"Employees on the {PROJ} project",
    ],
    "role_filter": [
        "Who are the Software Engineers?",
        "List all Senior Developers",
        "Who are the QA Engineers?",
        "Which employees are Architects?",
        "Who are the Project Managers?",
    ],
    "location_filter": [
        "Who is in Hyderabad?",
        "Employees in Bangalore",
        "Who works from Mumbai?",
        "People located in Chennai",
        "Staff in Delhi",
    ],
    "count_queries": [
        "How many employees are in AiB & Automation?",
        "How many employees know React?",
        "How many employees work on Bench?",
        f"How many people report to {MGR}?",
        "Count of employees in Hyderabad",
    ],
    "profile_relationship_1": [
        "Tell me about Chandana J",
        "Who is Chandana J?",
        "Who is Chandana J's manager?",
        "Which department does Chandana J belong to?",
        "What skills does Chandana J have?",
    ],
    # ---- Multi-hop Employee Search (51-100) ----
    "mh_dept_skill": [
        "Who in AiB & Automation knows React?",
        "Who in Engineering knows Python?",
        "AiB & Automation employees with Java skills",
        "Employees in HR who know Excel",
        "Who in Finance knows Power BI?",
    ],
    "mh_dept_project": [
        "Who in AiB & Automation works on Bench?",
        f"Engineering employees on {PROJ}",
        f"Who in Sales is on {PROJ}?",
    ],
    "mh_dept_manager": [
        f"Who in AiB & Automation reports to {MGR}?",
        f"Employees in Engineering under {MGR}",
    ],
    "mh_skill_location": [
        "Who knows React in Hyderabad?",
        "Python developers in Bangalore",
        "Who knows Java in Mumbai?",
        "SQL experts in Chennai",
    ],
    "mh_skill_project": [
        "Who knows React and works on Bench?",
        f"Python developers on {PROJ}",
        f"Who knows Java and is on {PROJ}?",
    ],
    "mh_manager_skill": [
        f"Who reports to {MGR} and knows React?",
        f"{MGR}'s team members who know Python",
    ],
    "mh_manager_project": [
        f"Who reports to {MGR} and works on Bench?",
        f"People under {MGR} on {PROJ}",
    ],
    "mh_role_skill": [
        "Which Software Engineers know React?",
        "Senior Developers who know Python",
        "QA Engineers with Selenium skills",
    ],
    "mh3_dept_skill_project": [
        "Who in AiB & Automation knows React and works on Bench?",
        f"Engineering employees who know Python and are on {PROJ}",
        f"Who in AiB & Automation knows Java and is on {PROJ}?",
    ],
    "mh3_dept_skill_location": [
        "Who in AiB & Automation knows React and is in Hyderabad?",
        "Employees in Engineering who know Python in Bangalore",
    ],
    "mh3_dept_skill_manager": [
        f"Who in AiB & Automation knows React and reports to {MGR}?",
        f"Engineering employees who know Python under {MGR}",
    ],
    "mh4": [
        "Who in AiB & Automation knows React, works on Bench and is in Hyderabad?",
        f"Who in Engineering knows Python, is on {PROJ}, and reports to {MGR}?",
        f"React developers in AiB & Automation under {MGR} on {PROJ}",
    ],
    "mh5": [
        "Who in AiB & Automation knows React, works on Bench, reports to Anil Kumar Reddy Aduri and is located in Hyderabad?",
    ],
    "mh_count": [
        "How many employees in AiB & Automation know React?",
        "How many React developers are in Hyderabad?",
        "How many employees in Engineering work on Bench?",
        f"Count of Python developers under {MGR}",
        "How many employees in AiB & Automation know React and work on Bench?",
    ],
    "relationship_multi": [
        "Which project is Chandana J working on?",
        "Where is Chandana J located?",
        "What role does Chandana J have?",
        "Who does Chandana J report to?",
        f"What is {EMP}'s department?",
        f"What skills does {EMP} have?",
        f"Tell me everything about {EMP}",
        f"Give me a summary of {EMP}",
        f"What does {EMP} do?",
        f"Profile of {EMP}",
    ],
    # ---- Aggregation (101-126) ----
    "agg_department": [
        "Which department has the most employees?",
        "Top 5 departments by headcount",
        "Rank departments by team size",
        "Which is the largest department?",
        "Department with the fewest employees",
    ],
    "agg_manager": [
        "Who are the top managers by team size?",
        "Which manager has the most direct reports?",
        "Top 5 managers by headcount",
        "Rank managers by team size",
        "Who manages the largest team?",
    ],
    "agg_skill": [
        "What are the most common skills?",
        "Which skill is most popular?",
        "Top 10 skills in the company",
        "Most used technologies",
        "Rank skills by number of employees",
    ],
    "agg_project": [
        "Which projects have the most employees?",
        "Largest projects by headcount",
        "Top 5 projects",
        "Rank projects by team size",
        "Which project has the biggest team?",
    ],
    "agg_location": [
        "Which city has the most employees?",
        "Top locations by headcount",
        "Rank offices by employee count",
    ],
    "agg_count_projects_by_skill": [
        "How many projects involve React developers?",
        "How many projects use Python?",
        "How many projects have Java developers?",
    ],
    # ---- Graph Traversal (127-146) ----
    "gt_coworkers": [
        "Who are Chandana J's coworkers on the same project?",
        "Who works with Chandana J?",
        f"Find colleagues of {EMP} on their project",
        f"Who else is on {EMP}'s project?",
        f"Team members of {EMP}",
    ],
    "gt_same_manager": [
        "Who has the same manager as Chandana J?",
        "Who else reports to Chandana J's manager?",
        f"Peers of {EMP} under the same manager",
        f"Who shares a manager with {EMP}?",
        f"Colleagues of {EMP} under the same reporting line",
    ],
    "gt_shared_skills": [
        "Who shares skills with Chandana J?",
        f"Who has similar skills to {EMP}?",
        f"Find employees with overlapping skills with {EMP}",
        f"Who else knows the same things as {EMP}?",
        f"Similar skill profile to {EMP}",
    ],
    "gt_connecting": [
        f"What projects do Chandana J and {EMP2} work on together?",
        f"Do {EMP1} and {EMP2} share a project?",
        f"Common projects between {EMP1} and {EMP2}",
        f"What connects {EMP1} and {EMP2}?",
        f"Projects linking {EMP1} and {EMP2}",
    ],
    # ---- Skill Boolean Logic (147-162) ----
    "skill_and": [
        "Who knows Python and React?",
        "Who knows Java and Spring Boot?",
        "Employees who know both Python and Machine Learning",
        "Who has both React and Angular skills?",
        "Who knows SQL and Python?",
    ],
    "skill_or": [
        "Who knows Python or Java?",
        "Who has React or Angular experience?",
        "Employees with Python or R skills",
        "Who knows Node.js or Django?",
    ],
    "skill_not": [
        "Who knows React but not Angular?",
        "Python developers who don't know Java",
        "Who knows JavaScript but not TypeScript?",
    ],
    "skill_and_not": [
        "Who knows Python and React but not Angular?",
        "Who knows Java and Spring but not Hibernate?",
    ],
    "skill_with_base_filters": [
        "Who in AiB & Automation knows Python and React but not Angular?",
        "React developers in Hyderabad who don't know Angular",
    ],
}

EDGE_CASES = [
    ("?", "too short, expect 422"),
    ("Who?", "ambiguous, expect 422 or graceful fallback"),
    ("Who works in AiB & Automation and knows React or Python?", "complex OR inside multi-hop"),
    ("Tell me about Zzzznonexistent Person Xyz", "non-existent employee, expect 404"),
]

results = {}
total = 0
with httpx.Client(base_url=BASE, timeout=60) as client:
    for cat, questions in CHAT_QUESTIONS.items():
        results[cat] = []
        for q in questions:
            total += 1
            entry = {"question": q}
            try:
                resp = client.get("/chat", params={"question": q})
                entry["status"] = resp.status_code
                try:
                    entry["body"] = resp.json()
                except Exception as je:
                    entry["body"] = {"_raw": resp.text[:300]}
            except Exception as e:
                entry["status"] = "EXCEPTION"
                entry["body"] = {"_error": str(e)}
            results[cat].append(entry)
            print(f"[{cat}] {q!r} -> {entry['status']}")

    # Edge cases
    results["edge_cases"] = []
    for q, note in EDGE_CASES:
        total += 1
        entry = {"question": q, "note": note}
        try:
            resp = client.get("/chat", params={"question": q})
            entry["status"] = resp.status_code
            try:
                entry["body"] = resp.json()
            except Exception:
                entry["body"] = {"_raw": resp.text[:300]}
        except Exception as e:
            entry["status"] = "EXCEPTION"
            entry["body"] = {"_error": str(e)}
        results["edge_cases"].append(entry)
        print(f"[edge_cases] {q!r} -> {entry['status']}")

    # GET /rank/unknown_dimension -> expect 422
    total += 1
    resp = client.get("/rank/unknown_dimension")
    results.setdefault("edge_cases_direct", []).append(
        {"endpoint": "/rank/unknown_dimension", "status": resp.status_code, "body": resp.json() if resp.status_code != 500 else resp.text}
    )
    print(f"[direct] GET /rank/unknown_dimension -> {resp.status_code}")

    # GET /rank/department?limit=0 -> expect 422
    total += 1
    resp = client.get("/rank/department", params={"limit": 0})
    results["edge_cases_direct"].append(
        {"endpoint": "/rank/department?limit=0", "status": resp.status_code, "body": resp.json() if resp.status_code != 500 else resp.text}
    )
    print(f"[direct] GET /rank/department?limit=0 -> {resp.status_code}")

    # profiles=true enrichment
    total += 1
    resp = client.get("/chat", params={"question": "Who knows React?", "profiles": "true"})
    results.setdefault("profiles_enrichment", []).append(
        {"endpoint": "/chat?question=Who knows React?&profiles=true", "status": resp.status_code, "body": resp.json()}
    )
    print(f"[direct] /chat profiles=true -> {resp.status_code}")

    # Direct Lookup Endpoints (171-180)
    direct_lookups = [
        ("/department/AiB%20%26%20Automation", None),
        ("/department/Engineering", None),
        ("/manager/Anil%20Kumar%20Reddy%20Aduri", None),
        ("/skill/React", None),
        ("/skill/Python", None),
        ("/project/Bench", None),
        ("/employee/Chandana%20J", None),
        ("/ask/Chandana%20J", None),
        ("/", None),
        ("/health", None),
    ]
    results["direct_lookups"] = []
    for path, _ in direct_lookups:
        total += 1
        resp = client.get(path)
        try:
            body = resp.json()
        except Exception:
            body = {"_raw": resp.text[:200]}
        results["direct_lookups"].append({"endpoint": path, "status": resp.status_code, "body": body})
        print(f"[direct_lookup] GET {path} -> {resp.status_code}")

    # Analytics endpoint (181-187)
    analytics = [
        "/rank/department",
        "/rank/department?limit=5",
        "/rank/manager",
        "/rank/skill",
        "/rank/project",
        "/rank/location",
        "/rank/skill?limit=20",
    ]
    results["analytics"] = []
    for path in analytics:
        total += 1
        resp = client.get(path)
        try:
            body = resp.json()
        except Exception:
            body = {"_raw": resp.text[:200]}
        results["analytics"].append({"endpoint": path, "status": resp.status_code, "body": body})
        print(f"[analytics] GET {path} -> {resp.status_code}")

with open("_testplan_full_results.json", "w", encoding="utf-8") as f:
    json.dump(results, f, indent=2, ensure_ascii=False)

print(f"\nDone. {total} requests executed. Results written to _testplan_full_results.json")
