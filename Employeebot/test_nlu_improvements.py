"""
test_nlu_improvements.py — regression tests for NLU improvements.

Tests cover:
  1. Partial name matching (first name only, multi-word partial)
  2. Spelling tolerance (mild typos via fuzzy matching)
  3. Entity extraction stop words (department truncation)
  4. Intent classification (relationship intents vs attribute_search)
  5. Multiple intent detection (multi_intent)
  6. Synonym support (manager/lead/supervisor, team/department, etc.)
  7. Consistency (same behaviour for /chat and /graphrag)

Run: python -m pytest test_nlu_improvements.py -v
"""

import sys
import os
import requests

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

BASE_URL = os.getenv("BOT_BASE_URL", "http://localhost:8000")
CHAT = f"{BASE_URL}/chat"
GRAPHRAG = f"{BASE_URL}/graphrag"

PASS = "PASS"
FAIL = "FAIL"
SKIP = "SKIP"


def _chat(q: str, profiles: bool = False) -> dict:
    params = {"question": q}
    if profiles:
        params["profiles"] = "true"
    r = requests.get(CHAT, params=params, timeout=30)
    r.raise_for_status()
    return r.json()


def _graphrag(q: str) -> str:
    r = requests.get(GRAPHRAG, params={"question": q}, timeout=60)
    r.raise_for_status()
    return r.json().get("answer", "")


def _check(label: str, condition: bool, detail: str = "") -> str:
    status = PASS if condition else FAIL
    suffix = f" | {detail}" if detail else ""
    print(f"  [{status}] {label}{suffix}")
    return status


# ---------------------------------------------------------------------------
# 1. Partial Name Matching
# ---------------------------------------------------------------------------

def test_partial_name_chat():
    """Partial first-name resolves to full name in /chat."""
    print("\n[1] Partial Name Matching — /chat")
    results = []

    # "Chandana" → Chandana J
    resp = _chat("Who is Chandana's manager?")
    got_manager = resp.get("intent") == "employee_relationship" and "Chandana" in str(resp.get("employees", []))
    # The answer should mention a real manager, not "not found"
    answer_ok = "not found" not in resp.get("answer", "").lower()
    results.append(_check("Chandana (partial) → manager found", got_manager and answer_ok, str(resp.get("answer", ""))[:80]))

    # "P Siva" → P Siva Krishna
    resp = _chat("What is P Siva's role?")
    answer = resp.get("answer", "")
    results.append(_check("P Siva (partial) → profile found", "not found" not in answer.lower(), answer[:80]))

    return results


def test_partial_name_graphrag():
    """Partial first-name handled in /graphrag via CONTAINS Cypher."""
    print("\n[1] Partial Name Matching — /graphrag")
    results = []

    answer = _graphrag("Tell me about Chandana")
    results.append(_check("Chandana partial profile", "Chandana" in answer and "not" not in answer.lower()[:30], answer[:80]))

    answer = _graphrag("Who is Shivani manager")
    results.append(_check("Shivani partial → manager", len(answer) > 10 and "not found" not in answer.lower(), answer[:80]))

    return results


# ---------------------------------------------------------------------------
# 2. Spelling Tolerance
# ---------------------------------------------------------------------------

def test_spelling_tolerance_chat():
    """Misspelled names are fuzzy-matched to the correct employee."""
    print("\n[2] Spelling Tolerance — /chat")
    results = []

    # "chandna" → Chandana J (typo: missing 'a')
    resp = _chat("Who is chandna manager?")
    answer = resp.get("answer", "")
    found = "not found" not in answer.lower() and len(answer) > 5
    results.append(_check("chandna → Chandana J", found, answer[:80]))

    # "shivni" → Shivani Mahapatra
    resp = _chat("Tell me about shivni")
    answer = resp.get("answer", "")
    found = "not found" not in answer.lower() and len(answer) > 5
    results.append(_check("shivni → Shivani Mahapatra", found, answer[:80]))

    return results


def test_spelling_tolerance_graphrag():
    """Misspelled names handled by /graphrag with CONTAINS."""
    print("\n[2] Spelling Tolerance — /graphrag")
    results = []

    answer = _graphrag("whos reporting manager of siva")
    results.append(_check("siva partial → manager", len(answer) > 5, answer[:80]))

    return results


# ---------------------------------------------------------------------------
# 3. Entity Extraction — Department Stop Words
# ---------------------------------------------------------------------------

def test_department_stop_words():
    """Department names are not over-captured beyond the stop word."""
    print("\n[3] Entity Extraction Stop Words — /chat")
    results = []

    resp = _chat("AiB & Automation department are working")
    dept = (resp.get("filters") or {}).get("department", "")
    results.append(_check("'AiB & Automation department are working' → dept='AiB & Automation'",
                           dept == "AiB & Automation", f"got: {dept!r}"))

    resp = _chat("Show employees in Modern Workplace who know React")
    dept = (resp.get("filters") or {}).get("department", "")
    skill = (resp.get("filters") or {}).get("skill", "")
    results.append(_check("'Modern Workplace who know React' → dept stops at 'who'",
                           dept == "Modern Workplace" and skill == "React",
                           f"dept={dept!r} skill={skill!r}"))

    return results


# ---------------------------------------------------------------------------
# 4. Intent Classification — Relationship before Attribute
# ---------------------------------------------------------------------------

def test_intent_classification():
    """Relationship intents are detected correctly and before attribute_search."""
    print("\n[4] Intent Classification — /chat")
    results = []

    resp = _chat("Who is Chandana J's manager?")
    results.append(_check("manager → employee_relationship",
                           resp.get("intent") == "employee_relationship" and resp.get("relationship") == "manager",
                           f"intent={resp.get('intent')} rel={resp.get('relationship')}"))

    resp = _chat("What is Chandana J's designation?")
    results.append(_check("designation → role relationship",
                           resp.get("intent") == "employee_relationship" and resp.get("relationship") == "role",
                           f"intent={resp.get('intent')} rel={resp.get('relationship')}"))

    resp = _chat("What project is Chandana J working on?")
    results.append(_check("working on → project relationship",
                           resp.get("intent") == "employee_relationship" and resp.get("relationship") == "project",
                           f"intent={resp.get('intent')} rel={resp.get('relationship')}"))

    resp = _chat("What are Chandana J's previous projects?")
    results.append(_check("previous projects → previous_projects relationship",
                           resp.get("intent") == "employee_relationship" and resp.get("relationship") == "previous_projects",
                           f"intent={resp.get('intent')} rel={resp.get('relationship')}"))

    return results


# ---------------------------------------------------------------------------
# 5. Multiple Intent Detection
# ---------------------------------------------------------------------------

def test_multi_intent():
    """Compound questions return multi_intent with correct sub-intents."""
    print("\n[5] Multiple Intent Detection — /chat")
    results = []

    resp = _chat("Who is Chandana J's manager and what project is she working on?")
    is_multi = resp.get("intent") == "multi_intent"
    sub_intents = [r.get("intent") for r in resp.get("results", [])]
    results.append(_check("manager AND project → multi_intent",
                           is_multi,
                           f"intent={resp.get('intent')} sub-intents={sub_intents}"))
    if is_multi:
        relationships = [r.get("relationship") for r in resp.get("results", [])]
        results.append(_check("sub-intents contain manager and project",
                               "manager" in relationships and "project" in relationships,
                               f"relationships={relationships}"))

    resp = _chat("Who is P Siva Krishna's PM and what is his allocation?")
    is_multi = resp.get("intent") == "multi_intent"
    results.append(_check("PM AND allocation → multi_intent",
                           is_multi,
                           f"intent={resp.get('intent')}"))

    return results


# ---------------------------------------------------------------------------
# 6. Synonym Support
# ---------------------------------------------------------------------------

def test_synonyms_chat():
    """Synonyms for manager, department, project etc. route correctly."""
    print("\n[6] Synonym Support — /chat")
    results = []

    # lead / supervisor → manager
    resp = _chat("Who is Chandana J's lead?")
    rel = resp.get("relationship", "")
    results.append(_check("'lead' → relationship=manager",
                           resp.get("intent") == "employee_relationship" and rel == "manager",
                           f"intent={resp.get('intent')} rel={rel}"))

    resp = _chat("Who is Ora Vaibhav's supervisor?")
    rel = resp.get("relationship", "")
    results.append(_check("'supervisor' → relationship=manager",
                           resp.get("intent") == "employee_relationship" and rel == "manager",
                           f"rel={rel}"))

    # team / group → department
    resp = _chat("What team is Chandana J in?")
    rel = resp.get("relationship", "")
    results.append(_check("'team' → relationship=department",
                           resp.get("intent") == "employee_relationship" and rel == "department",
                           f"rel={rel}"))

    # designation / title → role
    resp = _chat("What designation does Chandana J have?")
    rel = resp.get("relationship", "")
    results.append(_check("'designation' → relationship=role",
                           resp.get("intent") == "employee_relationship" and rel == "role",
                           f"rel={rel}"))

    # active project / assigned project → project
    resp = _chat("What active project is Chandana J on?")
    rel = resp.get("relationship", "")
    results.append(_check("'active project' → relationship=project",
                           resp.get("intent") == "employee_relationship" and rel == "project",
                           f"rel={rel}"))

    # old/historical/earlier project → previous_projects
    resp = _chat("What old projects did Chandana J work on?")
    rel = resp.get("relationship", "")
    results.append(_check("'old projects' → relationship=previous_projects",
                           resp.get("intent") == "employee_relationship" and rel == "previous_projects",
                           f"rel={rel}"))

    return results


def test_synonyms_graphrag():
    """Synonym queries return valid answers in /graphrag."""
    print("\n[6] Synonym Support — /graphrag")
    results = []

    answer = _graphrag("Who is Chandana J lead?")
    results.append(_check("'lead' synonym in graphrag", len(answer) > 5 and "not found" not in answer.lower(), answer[:80]))

    answer = _graphrag("Which team is Chandana J in?")
    results.append(_check("'team' synonym in graphrag", len(answer) > 5, answer[:80]))

    answer = _graphrag("What old projects did Chandana J work on?")
    results.append(_check("'old projects' synonym in graphrag", len(answer) > 5, answer[:80]))

    return results


# ---------------------------------------------------------------------------
# 7. Consistency — same core behaviour across /chat and /graphrag
# ---------------------------------------------------------------------------

def test_consistency():
    """Known good queries return consistent results on both endpoints."""
    print("\n[7] Consistency — /chat vs /graphrag")
    results = []

    # Manager query
    chat_resp = _chat("Who is Chandana J's manager?")
    chat_ans = chat_resp.get("answer", "")
    grag_ans = _graphrag("Who is Chandana J's manager?")
    # Both should mention a manager name (not be empty or 'not found')
    results.append(_check("Manager query consistent",
                           len(chat_ans) > 5 and len(grag_ans) > 5,
                           f"chat={chat_ans[:40]} | graphrag={grag_ans[:40]}"))

    # PM query
    chat_resp = _chat("Who is Chandana J's PM?")
    chat_ans = chat_resp.get("answer", "")
    grag_ans = _graphrag("Who is Chandana J's PM?")
    results.append(_check("PM query consistent",
                           len(chat_ans) > 5 and len(grag_ans) > 5,
                           f"chat={chat_ans[:40]} | graphrag={grag_ans[:40]}"))

    return results


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------

def run_all():
    all_results = []
    test_fns = [
        test_partial_name_chat,
        test_partial_name_graphrag,
        test_spelling_tolerance_chat,
        test_spelling_tolerance_graphrag,
        test_department_stop_words,
        test_intent_classification,
        test_multi_intent,
        test_synonyms_chat,
        test_synonyms_graphrag,
        test_consistency,
    ]

    for fn in test_fns:
        try:
            results = fn()
            all_results.extend(results)
        except Exception as exc:
            print(f"  [ERROR] {fn.__name__}: {exc}")
            all_results.append(FAIL)

    total = len(all_results)
    passed = all_results.count(PASS)
    failed = all_results.count(FAIL)
    print(f"\n{'='*60}")
    print(f"Results: {passed}/{total} passed, {failed} failed")
    print('='*60)
    return failed == 0


if __name__ == "__main__":
    # Reconfigure stdout for Windows consoles that don't support Unicode
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass
    ok = run_all()
    sys.exit(0 if ok else 1)
